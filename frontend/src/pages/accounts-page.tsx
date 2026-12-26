import { useRef, useState } from "react";

import {
  ChangeAccountForm,
  NewAccountForm,
  type SavedAccount,
} from "@/components/account-form";
import { LeftCategories, LeftTexts, textsAnd } from "@/components/rename-bank";
import { SameDate } from "@/components/same-date";
import { Button } from "@/components/ui/button";
import { useAccounts, withOtherDate } from "@/lib/accounts";
import type { Account } from "@/lib/api";

/** Lists the accounts, and adds and changes them. One form is open at a time. */
export function AccountsPage() {
  const { data: accounts, isError } = useAccounts();
  const [open, setOpen] = useState<Account | "new" | null>(null);
  const [saved, setSaved] = useState<SavedAccount | null>(null);
  const [sameDate, setSameDate] = useState("");
  const opener = useRef<HTMLElement>(null);

  function openForm(what: Account | "new", button: HTMLElement) {
    opener.current = button;
    setSaved(null);
    setSameDate("");
    setOpen(what);
  }

  function close() {
    setOpen(null);
    opener.current?.focus();
  }

  function closeOffer(done = "") {
    setSaved(
      (before) =>
        before && {
          name: before.name,
          ...(before.moved && { moved: before.moved }),
        },
    );
    setSameDate(done);
    opener.current?.focus();
  }

  const newDate = saved?.newDate;
  const others = newDate ? withOtherDate(accounts ?? [], newDate) : [];
  const form = {
    onCancel: close,
    onSaved: (account: SavedAccount) => {
      close();
      setSaved(account);
    },
  };

  return (
    <>
      <p className="text-muted-foreground">
        Add every account whose bank files you want to open, and the accounts
        that you transfer money to or from.
      </p>
      <div className="flex flex-wrap items-center gap-4">
        <Button
          disabled={open !== null}
          focusableWhenDisabled
          onClick={(event) => {
            openForm("new", event.currentTarget);
          }}
        >
          Add account
        </Button>
        <p role="status" className="text-sm">
          {sameDate || (saved && describeSaved(saved))}
        </p>
      </div>
      {saved?.moved && (
        <>
          <LeftTexts {...saved.moved} left={saved.moved.texts.left} />
          <LeftCategories
            {...saved.moved}
            left={saved.moved.texts.categories_left}
          />
        </>
      )}
      {newDate && others.length > 0 && (
        <SameDate
          day={newDate}
          name={saved.name}
          others={others}
          onSaved={closeOffer}
          onCancel={() => {
            closeOffer();
          }}
        />
      )}
      {open === "new" && <NewAccountForm {...form} />}
      {!accounts && isError && (
        <p role="alert">
          The accounts cannot be shown. The program may have stopped.
        </p>
      )}
      {accounts?.length === 0 && open === null && <p>No accounts yet.</p>}
      {accounts && accounts.length > 0 && (
        <ul aria-label="Accounts" className="flex flex-col gap-3">
          {accounts.map((account) => (
            <li key={account.id} className="flex flex-col gap-3">
              <div className="flex items-start justify-between gap-4 rounded-lg border bg-card p-4">
                <Details account={account} />
                <Button
                  variant="outline"
                  size="sm"
                  aria-label={`Change ${account.name}`}
                  disabled={open !== null}
                  focusableWhenDisabled
                  onClick={(event) => {
                    openForm(account, event.currentTarget);
                  }}
                >
                  Change
                </Button>
              </div>
              {open !== null && open !== "new" && open.id === account.id && (
                <ChangeAccountForm account={open} {...form} />
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function describeSaved({ name, moved }: SavedAccount): string {
  const { taken = 0, categories_taken: categories = 0 } = moved?.texts ?? {};
  const left = moved?.texts.left.length ?? 0;
  const categoriesLeft = moved?.texts.categories_left.length ?? 0;
  return [
    `${name} was saved.`,
    moved &&
      taken + categories > 0 &&
      `${textsAnd(taken, categories)} taken to ${moved.newBank}.`,
    moved &&
      left + categoriesLeft > 0 &&
      `${textsAnd(left, categoriesLeft)} left at ${moved.oldBank}.`,
  ]
    .filter(Boolean)
    .join(" ");
}

function Details({ account }: { account: Account }) {
  const notes = [
    account.changeover_date && `Exported from ${account.changeover_date}`,
    !account.is_imported && "Only in the budget program",
    !account.is_active && "Switched off",
  ].filter(Boolean);
  return (
    <div className="min-w-0 break-words">
      <p className="font-semibold">{account.name}</p>
      <p className="text-sm text-muted-foreground">
        {[account.institution, account.currency_code]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <p className="font-mono text-sm text-muted-foreground">
        {account.reference_key}
      </p>
      {notes.length > 0 && <p className="text-sm">{notes.join(" · ")}</p>}
    </div>
  );
}
