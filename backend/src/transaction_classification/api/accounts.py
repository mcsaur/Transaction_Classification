"""Reads, adds and changes the accounts of the user."""

import re
from datetime import date
from typing import Annotated, TypedDict, cast

from fastapi import APIRouter, Header, Response
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    WithJsonSchema,
)
from pydantic import StringConstraints as Text
from pydantic_core import PydanticCustomError

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.bank_names import BankRename
from transaction_classification.application.settings import (
    Account,
    AccountChange,
    Currency,
    NewAccount,
    Settings,
    contains_long_number,
)
from transaction_classification.core.payees import TextMatch

ONE_LINE = r"^[^\x00-\x1f\x7f]*$"
EARLIEST_YEAR = 2000  # finds a year that was typed as 26 or 0026
LARGEST_REVISION = 2**53 - 1  # what JavaScript can write exactly


def _only_a_day(value: object) -> object:
    # Pydantic would also take a number of seconds or a date with a time.
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise PydanticCustomError("not_a_date", "A date looks like 2026-12-01.")
    return value


def _no_account_number(value: str) -> str:
    if contains_long_number(value):
        raise PydanticCustomError("looks_like_a_number", "A real account number must not be here.")
    return value


Name = Annotated[str, Text(strip_whitespace=True, min_length=1, max_length=80, pattern=ONE_LINE)]
Institution = Annotated[str, Text(strip_whitespace=True, max_length=80, pattern=ONE_LINE)]
ReferenceKey = Annotated[
    str,
    Text(min_length=3, max_length=60, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$"),
    AfterValidator(_no_account_number),
]
EARLIEST_DAY = date(EARLIEST_YEAR, 1, 1)
ChangeoverDate = Annotated[
    date,
    BeforeValidator(_only_a_day),
    Field(ge=EARLIEST_DAY),
    # JSON Schema has no smallest date, and Pydantic would write "ge", which is not part of it.
    WithJsonSchema({"type": "string", "format": "date", "description": f"{EARLIEST_DAY} or later"}),
]


class AccountAnswer(BaseModel):
    """A saved account."""

    id: str
    reference_key: str
    name: str
    institution: str
    # A text: a later version can have saved a currency that this one does not offer.
    currency_code: str
    changeover_date: date | None
    is_imported: bool
    is_active: bool
    revision: int


class LeftTextAnswer(BaseModel):
    """A text that stays at the old bank, because another payee has it at the new one."""

    payee_name: str
    match: TextMatch
    text: str
    owner_name: str
    owner_is_active: bool


class LeftCategoryAnswer(BaseModel):
    """A mapped category that stays at the old bank, because the new one has another for it."""

    bank_category: str
    category_id: str
    new_category_id: str


class BankRenameAnswer(BaseModel):
    """What another bank name means for the texts of the old bank. All zero: nothing."""

    # Texts that are at the new bank if they are taken along, also those that were there already.
    taken: int
    # Whether they also stay at the old bank, because another account still uses its name.
    is_copied: bool
    left: list[LeftTextAnswer]
    # Texts that the account loses, because it has no bank any more. They cannot be taken along.
    unused: int
    # The same for the mapped categories of the bank. "left" have another category at the new one.
    categories_taken: int
    categories_left: list[LeftCategoryAnswer]
    categories_unused: int


class ChangedAccountAnswer(AccountAnswer):
    """An account after a change."""

    # What happened to the texts of the old bank. Left out if they should not be taken along.
    texts: BankRenameAnswer | None = None


class BankToTry(BaseModel):
    """A bank name that is not saved."""

    model_config = ConfigDict(extra="forbid")

    institution: Institution


class AccountToAdd(BaseModel):
    """A new account. The reference key and the currency can never be changed."""

    model_config = ConfigDict(extra="forbid")

    reference_key: ReferenceKey
    name: Name
    institution: Institution = ""
    currency_code: Currency
    changeover_date: ChangeoverDate | None = None
    is_imported: Annotated[bool, Field(strict=True)] = True


class AccountToChange(TypedDict, total=False):
    """What to change. Whatever is left out stays as it is."""

    __pydantic_config__ = ConfigDict(extra="forbid")  # type: ignore[misc]

    name: Name
    institution: Institution
    changeover_date: ChangeoverDate | None
    is_imported: Annotated[bool, Field(strict=True)]
    is_active: Annotated[bool, Field(strict=True)]
    # Also give the texts and the mapped categories of the old bank to the new one.
    take_texts: Annotated[bool, Field(strict=True)]


class DateForAccounts(BaseModel):
    """One changeover date for several accounts."""

    model_config = ConfigDict(extra="forbid")

    changeover_date: ChangeoverDate
    # The id of each account with the revision that the user saw.
    revisions: Annotated[
        dict[
            Annotated[str, Text(min_length=1, max_length=100)],
            Annotated[int, Field(strict=True, ge=1, le=LARGEST_REVISION)],
        ],
        Field(min_length=1, max_length=200),
    ]


def accounts_routes(settings: Settings) -> APIRouter:
    """Return the addresses for the accounts of one user."""
    routes = APIRouter()

    # No "async": reading the file would stop all other requests for that time.
    @routes.get("/accounts")
    def get_accounts() -> list[AccountAnswer]:
        return [_answer(account) for account in settings.accounts()]

    @routes.post("/accounts", status_code=201)
    def add_account(account: AccountToAdd, response: Response) -> AccountAnswer:
        saved = settings.add_account(
            NewAccount(
                reference_key=account.reference_key,
                name=account.name,
                institution=account.institution,
                currency_code=account.currency_code,
                changeover_date=account.changeover_date,
                is_imported=account.is_imported,
            )
        )
        response.headers["ETag"] = revision_out(saved.revision)
        return _answer(saved)

    @routes.post("/accounts/changeover-date")
    def set_changeover_date(wanted: DateForAccounts) -> list[AccountAnswer]:
        """Use one changeover date for several accounts: all of them, or none."""
        saved = settings.set_changeover_date(wanted.changeover_date, wanted.revisions)
        return [_answer(account) for account in saved]

    @routes.patch("/accounts/{account_id}", response_model_exclude_unset=True)
    def change_account(
        account_id: str,
        change: AccountToChange,
        if_match: Annotated[str, Header()],
        response: Response,
    ) -> ChangedAccountAnswer:
        values = {key: value for key, value in change.items() if key != "take_texts"}
        what = account_id, revision_in(if_match), cast("AccountChange", values)
        if change.get("take_texts"):
            saved, rename = settings.change_account_with_texts(*what)
            answer = ChangedAccountAnswer(
                **_answer(saved).model_dump(), texts=_rename_answer(rename)
            )
        else:
            saved = settings.change_account(*what)
            answer = ChangedAccountAnswer(**_answer(saved).model_dump())
        response.headers["ETag"] = revision_out(saved.revision)
        return answer

    @routes.post("/accounts/{account_id}/try-bank")
    def try_bank(account_id: str, bank: BankToTry) -> BankRenameAnswer:
        """Say what another bank name means for the texts of the old bank. Saves nothing."""
        return _rename_answer(settings.try_bank(account_id, bank.institution))

    return routes


def _answer(account: Account) -> AccountAnswer:
    return AccountAnswer.model_validate(account, from_attributes=True)


def _rename_answer(rename: BankRename) -> BankRenameAnswer:
    return BankRenameAnswer(
        taken=len(rename.taken) + len(rename.doubles),
        is_copied=rename.is_copied,
        left=[
            LeftTextAnswer(
                payee_name=one.payee_name,
                match=one.alias.match,
                text=one.alias.text,
                owner_name=one.owner_name,
                owner_is_active=one.owner_is_active,
            )
            for one in rename.left
        ],
        unused=rename.unused,
        categories_taken=rename.categories_taken,
        categories_left=[
            LeftCategoryAnswer.model_validate(one, from_attributes=True)
            for one in rename.categories_left
        ],
        categories_unused=rename.categories_unused,
    )
