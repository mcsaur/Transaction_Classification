"""Transfers between own accounts: FIN-21, 24 and 34 (Export Design, section 4). All invented."""

import time
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.core.review import RowState
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.transfers import (
    MOST_CANDIDATES,
    OWN_ACCOUNTS,
    ChangeoverAnswer,
    FoundTransfer,
    ProposalReason,
    Role,
    SettledTransfer,
    Side,
    TransferState,
    across_changeover,
    find_transfers,
    role_of,
    transfer_numbers,
)
from transaction_classification.core.types import (
    Direction,
    PatternField,
    PatternTest,
    SuggestedKind,
    TransactionType,
    TypeDecision,
    TypeFallback,
    TypePattern,
    TypeSource,
    decide_type,
)

FIRST = date(2026, 12, 1)
DAY = date(2026, 12, 8)
FIRST_DAYS = {"checking": FIRST, "savings": FIRST, "travel": FIRST}


def side(
    row_id: str,
    account_id: str,
    amount: str,
    day: date = DAY,
    *,
    text: str = "EXAMPLE FUNDS TRANSFER",
    currency: str = "USD",
    is_certain: bool = True,
) -> Side:
    exact = Decimal(amount)
    decision = decide_type(exact, text, None, (), TypeFallback())
    row = BankTransaction(2, day, exact, currency, text, cleaned_text="", type_decision=decision)
    return Side(row_id, account_id, row, is_certain)


def find(*sides: Side) -> dict[str, FoundTransfer]:
    return find_transfers(sides, FIRST_DAYS)


def paired(found: dict[str, FoundTransfer]) -> dict[str, str]:
    return {
        row_id: one.other_row_ids[0]
        for row_id, one in found.items()
        if one.state is TransferState.PAIRED
    }


def proposed(reason: ProposalReason, *others: str) -> FoundTransfer:
    return FoundTransfer(TransferState.PROPOSED, others, reason=reason)


WAITING = FoundTransfer(TransferState.WAITING)


# --- FIN-24: which rows are paired


def test_the_same_day_is_paired() -> None:
    found = find(side("out", "checking", "-200.00"), side("in", "savings", "200.00"))
    assert paired(found) == {"out": "in", "in": "out"}


@pytest.mark.parametrize(
    "other",
    [
        side("other", "checking", "200.00"),
        side("other", "savings", "-200.00"),
        side("other", "savings", "200.01"),
        side("other", "savings", "200.00", currency="CAD"),
        side("other", "savings", "200.00", DAY + timedelta(days=4)),
        side("other", "savings", "200.00", DAY - timedelta(days=4)),
    ],
    ids=["same account", "same direction", "amount", "currency", "four days later", "earlier"],
)
def test_what_does_not_fit_waits(other: Side) -> None:
    assert find(side("one", "checking", "-200.00"), other) == {"one": WAITING, "other": WAITING}


@pytest.mark.parametrize("days", [-3, -1, 1, 3])
def test_up_to_three_days_apart_is_only_proposed(days: int) -> None:
    found = find(
        side("out", "checking", "-200.00"),
        side("in", "savings", "200.00", DAY + timedelta(days=days)),
    )
    assert found == {
        "out": proposed(ProposalReason.OTHER_DAY, "in"),
        "in": proposed(ProposalReason.OTHER_DAY, "out"),
    }


def test_the_same_day_comes_before_another_day() -> None:
    found = find(
        side("out", "checking", "-200.00"),
        side("day before", "savings", "200.00", DAY - timedelta(days=1)),
        side("in", "savings", "200.00"),
    )
    assert paired(found) == {"out": "in", "in": "out"}
    assert found["day before"] == WAITING


def test_two_equal_transfers_are_two_pairs() -> None:
    found = find(
        side("out 1", "checking", "-200.00", text="A"),
        side("out 2", "checking", "-200.00", text="B"),
        side("in 1", "savings", "200.00"),
        side("in 2", "savings", "200.00"),
    )
    assert paired(found) == {"out 1": "in 1", "in 1": "out 1", "out 2": "in 2", "in 2": "out 2"}


def test_one_of_two_equal_rows_is_left_over() -> None:
    found = find(
        side("out 1", "checking", "-200.00", text="A  B"),
        side("out 2", "checking", "-200.00", text=" A B"),
        side("in", "savings", "200.00"),
    )
    assert paired(found) == {"out 1": "in", "in": "out 1"}
    assert found["out 2"] == WAITING


def test_it_is_asked_which_one_is_left_over_if_the_texts_differ() -> None:
    found = find(
        side("out 1", "checking", "-200.00", text="A"),
        side("out 2", "checking", "-200.00", text="B"),
        side("in", "savings", "200.00"),
    )
    assert found == {
        "out 1": proposed(ProposalReason.SEVERAL_WAYS, "in"),
        "out 2": proposed(ProposalReason.SEVERAL_WAYS, "in"),
        "in": proposed(ProposalReason.SEVERAL_WAYS, "out 1", "out 2"),
    }


def test_a_third_account_makes_it_a_question() -> None:
    found = find(
        side("out", "checking", "-200.00"),
        side("in 1", "savings", "200.00"),
        side("in 2", "travel", "200.00"),
    )
    assert found["out"] == proposed(ProposalReason.SEVERAL_WAYS, "in 1", "in 2")
    assert found["in 1"] == proposed(ProposalReason.SEVERAL_WAYS, "out")


def test_there_and_back_on_one_day_are_two_pairs() -> None:
    found = find(
        side("there out", "checking", "-200.00"),
        side("back in", "checking", "200.00"),
        side("there in", "savings", "200.00"),
        side("back out", "savings", "-200.00"),
    )
    assert paired(found) == {
        "there out": "there in",
        "there in": "there out",
        "back out": "back in",
        "back in": "back out",
    }


def test_the_nearest_day_comes_first() -> None:
    found = find(
        side("out", "checking", "-200.00"),
        side("far", "savings", "200.00", DAY - timedelta(days=3)),
        side("near", "travel", "200.00", DAY + timedelta(days=1)),
    )
    assert found["out"].other_row_ids == ("near", "far")


def test_only_the_nearest_ones_are_named() -> None:
    accounts = [f"account {number}" for number in range(MOST_CANDIDATES + 1)]
    others = [side(one, one, "200.00") for one in accounts]
    found = find_transfers([side("out", "checking", "-200.00"), *others], FIRST_DAYS)
    assert found["out"].other_row_ids == tuple(accounts[:MOST_CANDIDATES])
    assert found["out"].has_more
    found = find_transfers([side("out", "checking", "-200.00"), *others[1:]], FIRST_DAYS)
    assert not found["out"].has_more


def test_an_offer_is_never_paired_by_itself_and_never_waits() -> None:
    offer = side("offer", "checking", "-200.00", is_certain=False)
    assert find(offer) == {}
    assert find(offer, side("in", "savings", "200.00")) == {
        "offer": proposed(ProposalReason.ASK, "in"),
        "in": proposed(ProposalReason.ASK, "offer"),
    }


def test_an_offer_does_not_stop_a_pair() -> None:
    found = find(
        side("offer", "checking", "-200.00", is_certain=False),
        side("out", "checking", "-200.00"),
        side("in", "savings", "200.00"),
    )
    assert found.keys() == {"out", "in"}
    assert paired(found) == {"out": "in", "in": "out"}


def test_nothing_is_no_transfer() -> None:
    assert find(side("one", "checking", "0.00"), side("two", "savings", "0.00")) == {}


def test_the_last_possible_day_is_no_problem() -> None:
    assert find(side("out", "checking", "-200.00", date.max)) == {"out": WAITING}


# Few values, so that most rows have several possible other sides.
SIDES = st.lists(
    st.tuples(
        st.sampled_from(["checking", "savings", "travel"]),
        st.sampled_from(["-5.00", "5.00", "-7.00", "7.00"]),
        st.integers(0, 5),
        st.sampled_from(["A", "B"]),
        st.booleans(),
    ),
    max_size=12,
).map(
    lambda rows: [
        side(str(number), account, amount, DAY + timedelta(days=days), text=text, is_certain=sure)
        for number, (account, amount, days, text, sure) in enumerate(rows)
    ]
)


@given(SIDES)
def test_whatever_is_open_no_amount_counts_twice(sides: Sequence[Side]) -> None:
    by_id = {one.row_id: one for one in sides}
    found = find(*sides)
    for row_id, one in found.items():
        this = by_id[row_id]
        for other_id in one.other_row_ids:
            other = by_id[other_id]
            assert other.account_id != this.account_id
            assert other.transaction.amount == -this.transaction.amount
            assert abs((other.transaction.date - this.transaction.date).days) <= 3
        if one.state is TransferState.PAIRED:
            (other_id,) = one.other_row_ids
            assert found[other_id].other_row_ids == (row_id,)
            assert found[other_id].state is TransferState.PAIRED
            assert this.is_certain
            assert by_id[other_id].transaction.date == this.transaction.date
    # No row that looks like a transfer is forgotten.
    assert {one.row_id for one in sides if one.is_certain} <= found.keys()


def test_many_equal_rows_are_no_problem() -> None:
    # Different texts and one row more, so that nothing is paired and every row has many others.
    sides = [side(f"out {one}", "checking", "-1.00", text=str(one)) for one in range(10_001)]
    sides += [side(f"in {one}", "savings", "1.00") for one in range(10_000)]
    start = time.perf_counter()
    found = find(*sides)
    assert time.perf_counter() - start < 5
    assert len(found) == 20_001


# --- FIN-34: the edges of the files and the changeover date


@pytest.mark.parametrize(("days", "expected"), [(0, True), (2, True), (3, False)])
def test_money_in_during_the_first_days_was_probably_exported(days: int, expected: bool) -> None:
    found = find(side("in", "savings", "200.00", FIRST + timedelta(days=days)))
    assert found["in"] == FoundTransfer(TransferState.WAITING, may_be_exported=expected)


def test_money_out_during_the_first_days_was_not_exported() -> None:
    # Suggesting to leave it out would lose the transfer.
    assert find(side("out", "checking", "-200.00", FIRST)) == {"out": WAITING}


@pytest.mark.parametrize(
    ("changeovers", "expected"),
    [
        ([None, None], ChangeoverAnswer.EXPORTED),
        ([DAY, DAY], ChangeoverAnswer.EXPORTED),
        ([DAY + timedelta(days=1), DAY + timedelta(days=9)], ChangeoverAnswer.BEFORE),
        ([DAY, DAY + timedelta(days=1)], ChangeoverAnswer.ASK),
        ([DAY + timedelta(days=1), DAY], ChangeoverAnswer.ASK),
        ([None, DAY + timedelta(days=1)], ChangeoverAnswer.ASK),
        ([DAY + timedelta(days=1)], ChangeoverAnswer.BEFORE),
        ([DAY], ChangeoverAnswer.EXPORTED),
    ],
)
def test_the_changeover_dates_of_both_accounts_count(
    changeovers: list[date | None], expected: ChangeoverAnswer
) -> None:
    assert across_changeover(DAY, changeovers) is expected


# --- FIN-21 and people: which rows take part


def role(
    row_type: TransactionType = TransactionType.TRANSFER_CANDIDATE,
    state: RowState = RowState.NEEDS_REVIEW,
    category_key: str | None = None,
    *,
    pattern: TypePattern | None = None,
    is_chosen: bool = False,
    payee_is_cash: bool = False,
    asks_each_time: bool = False,
) -> Role:
    return role_of(
        row_type,
        state,
        category_key,
        TypeDecision(row_type, TypeSource.PROFILE_PATTERN, Direction.MONEY_OUT, pattern),
        is_chosen=is_chosen,
        payee_is_cash=payee_is_cash,
        asks_each_time=asks_each_time,
    )


@pytest.mark.parametrize("row_type", TransactionType)
def test_only_a_possible_transfer_takes_part(row_type: TransactionType) -> None:
    is_transfer = row_type is TransactionType.TRANSFER_CANDIDATE
    assert role(row_type) is (Role.TRANSFER if is_transfer else Role.NONE)


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (RowState.NEEDS_REVIEW, Role.TRANSFER),
        (RowState.READY, Role.TRANSFER),
        (RowState.BEFORE_CHANGEOVER, Role.TRANSFER),
        (RowState.CONFIRMED, Role.OFFER),
        (RowState.LEFT_OUT, Role.NONE),
        (RowState.MARKED_UNKNOWN, Role.NONE),
    ],
)
def test_what_the_user_decided_counts(state: RowState, expected: Role) -> None:
    assert role(state=state) is expected


def says(text: str, *, is_cash: bool = False) -> TypePattern:
    """Return a pattern of an invented layout for a possible transfer."""
    kind = TransactionType.TRANSFER_CANDIDATE
    return TypePattern(
        PatternField.ORIGINAL_DESCRIPTION, PatternTest.STARTS_WITH, text, kind, is_cash=is_cash
    )


def test_cash_is_never_paired() -> None:
    assert role(payee_is_cash=True) is Role.NONE
    # Also without a payee, or with another one that the user chose.
    assert role(pattern=says("CASH", is_cash=True)) is Role.NONE
    assert role(pattern=says("CARD")) is Role.TRANSFER


def test_only_the_card_payment_of_a_month_waits() -> None:
    patterns = [
        says("CASH MACHINE", is_cash=True),
        says("FEE REBATE", is_cash=True),
        says("CARD PAYMENT"),
        says("OWN TRANSFER"),
    ]
    month = [
        ("cash out", "checking", "-100.00", 2, "CASH MACHINE EXAMPLE STREET"),
        ("cash out again", "checking", "-100.00", 16, "CASH MACHINE EXAMPLE SQUARE"),
        # As much as was taken out: this must not become a pair either.
        ("cash in", "savings", "100.00", 16, "CASH MACHINE DEPOSIT"),
        ("rebate", "checking", "3.50", 17, "FEE REBATE"),
        ("card", "checking", "-75.00", 20, "CARD PAYMENT EXAMPLE CARD"),
        ("out", "checking", "-200.00", 24, "OWN TRANSFER"),
        ("in", "savings", "200.00", 24, "OWN TRANSFER"),
    ]
    for state in (RowState.NEEDS_REVIEW, RowState.READY):
        sides = []
        for row_id, account_id, amount, day, text in month:
            one = side(row_id, account_id, amount, date(2026, 12, day), text=text)
            from_layout = decide_type(Decimal(amount), text, None, patterns, TypeFallback())
            # The cash payee is not known, so only the layout says that it is cash.
            role = role_of(
                from_layout.type,
                state,
                None,
                from_layout,
                is_chosen=state is RowState.READY,
                payee_is_cash=False,
                asks_each_time=False,
            )
            if role is not Role.NONE:
                sides.append(replace(one, is_certain=role is Role.TRANSFER))
        found = find(*sides)
        assert paired(found) == {"out": "in", "in": "out"}
        assert found.keys() == {"card", "out", "in"}
        assert found["card"] == WAITING


@pytest.mark.parametrize("state", [RowState.CONFIRMED, RowState.READY])
@pytest.mark.parametrize("key", ["transfer.friends", "transfer.cash"])
def test_money_for_friends_and_cash_are_never_paired(key: str, state: RowState) -> None:
    assert role(state=state, category_key=key, is_chosen=True) is Role.NONE


def test_a_suggested_category_decides_nothing() -> None:
    assert role(category_key="transfer.friends") is Role.TRANSFER


def test_own_accounts_and_own_categories_are_paired() -> None:
    assert role(state=RowState.READY, category_key=OWN_ACCOUNTS, is_chosen=True) is Role.TRANSFER
    assert role(state=RowState.READY, is_chosen=True) is Role.TRANSFER


def test_people_are_only_asked_about() -> None:
    assert role(asks_each_time=True) is Role.OFFER
    assert role(pattern=replace(says("TO"), asks_each_time=True)) is Role.OFFER
    assert role(pattern=replace(says("TO"), suggested_kind=SuggestedKind.PERSON)) is Role.OFFER


# --- The number of a transfer


def test_the_number_in_the_document_and_equal_transfers() -> None:
    one = SettledTransfer("example-us-checking", "example-us-savings", DAY, Decimal("-200.00"))
    back = SettledTransfer("example-us-savings", "example-us-checking", DAY, Decimal("200.00"))
    first, second, third, other_way = transfer_numbers([one, one, one, back])
    assert first == "TC1-276J6QRVUMLUHB3N"
    assert len({first, second, third, other_way}) == 4
    assert transfer_numbers([back, one]) == (other_way, first)


def test_the_number_is_the_same_from_both_sides() -> None:
    money_out = SettledTransfer("a", "b", DAY, Decimal("-200.00"))
    money_in = SettledTransfer("a", "b", DAY, Decimal("200.00"))
    assert transfer_numbers([money_out]) == transfer_numbers([money_in])
    # Two equal transfers stay two, also if each is known from another side.
    assert len(set(transfer_numbers([money_out, money_in]))) == 2


def test_an_error_message_cannot_contain_a_bank_row() -> None:
    one = side("row", "checking", "-200.00", text="MARKER")
    settled = SettledTransfer("a", "b", DAY, Decimal("-200.00"))
    assert "MARKER" not in repr(one)
    assert "200" not in repr(one) + repr(settled)
