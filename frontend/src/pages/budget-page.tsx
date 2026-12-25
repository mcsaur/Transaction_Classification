import { useEffect, useRef } from "react";

import { AccountMatches } from "@/components/account-matches";
import { Fact } from "@/components/open-file-card";
import { Button, LinkButton } from "@/components/ui/button";
import { useAccounts } from "@/lib/accounts";
import type { History, Session } from "@/lib/api";
import { HISTORY_PROBLEMS, useHistory } from "@/lib/history";
import {
  count,
  useCloseHistory,
  useOpenHistory,
  useSession,
  whyNoHistory,
  whyNothingChanged,
} from "@/lib/session";

/** A damaged file can have thousands of invalid lines. The count is always complete. */
const LINES_SHOWN = 100;

/** Opens the export of a budget program and shows what matches the bank files. */
export function BudgetPage() {
  const { data: session, isError } = useSession();
  const open = useOpenHistory();
  const close = useCloseHistory();
  const picker = useRef<HTMLInputElement>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const name = session?.history_name;
  const before = useRef(name);

  useEffect(() => {
    // Opening and closing take their own button away. Do not leave keyboard users at the top.
    const changed = before.current !== undefined && before.current !== name;
    before.current = name;
    if (changed && document.activeElement === document.body)
      (openButton.current ?? title.current)?.focus();
  }, [name]);

  return (
    <>
      <p className="text-muted-foreground">
        If you have already sorted some months in a budget program, export them
        there as a CSV file. Open it here together with the bank files of the
        same months. It is kept only in memory, and your file is never changed.
      </p>
      <p className="text-sm">
        So far, this page only shows what matches. Learning your categories and
        payees from it follows in the next versions.
      </p>
      {!session && isError && (
        <p role="alert">
          The open files cannot be shown. The program may have stopped.
        </p>
      )}
      {name === null && (
        <div className="flex flex-wrap items-center gap-4">
          <Button
            ref={openButton}
            disabled={open.isPending}
            focusableWhenDisabled
            onClick={() => picker.current?.click()}
          >
            Open the export
          </Button>
          <input
            ref={picker}
            type="file"
            accept=".csv,text/csv"
            hidden
            aria-label="Export of your budget"
            onChange={({ currentTarget: input }) => {
              const file = input.files?.[0];
              input.value = ""; // so that the same file can be chosen again
              if (!file) return;
              close.reset();
              open.mutate(file);
            }}
          />
          <p role="status" className="text-sm">
            {open.isPending && "Opening …"}
          </p>
        </div>
      )}
      {open.error && (
        <p role="alert" className="text-sm font-medium break-words text-error">
          {open.variables.name}: {whyNoHistory(open.error)}
        </p>
      )}
      {session && name != null && (
        <section
          aria-labelledby="export"
          className="flex flex-col gap-4 rounded-lg border bg-card p-4"
        >
          <div className="flex items-start justify-between gap-4">
            <h2
              id="export"
              ref={title}
              tabIndex={-1}
              className="min-w-0 font-semibold break-words outline-none"
            >
              {name}
            </h2>
            <Button
              variant="outline"
              size="sm"
              aria-label={`Close ${name}`}
              disabled={close.isPending}
              focusableWhenDisabled
              onClick={() => {
                open.reset();
                close.mutate(undefined);
              }}
            >
              Close
            </Button>
          </div>
          <OpenExport session={session} />
        </section>
      )}
      {close.error && (
        <p role="alert" className="text-sm">
          {whyNothingChanged(close.error)}
        </p>
      )}
      <LinkButton variant="outline" href="#/">
        Back to the bank files
      </LinkButton>
    </>
  );
}

function OpenExport({ session }: { session: Session }) {
  const { data: history, isError } = useHistory(session.revision);
  const { data: accounts, isError: noAccounts } = useAccounts();
  if (isError || (!accounts && noAccounts))
    return (
      <p role="alert">
        The export cannot be shown. It may have been closed in another tab.
      </p>
    );
  if (!history || !accounts)
    return (
      <p role="status" className="text-sm">
        Comparing …
      </p>
    );
  return (
    <>
      <Facts history={history} />
      <Invalid history={history} />
      <NotFound history={history} />
      {session.files.length === 0 ? (
        <p className="rounded-md bg-review-background p-3 text-sm text-review">
          No bank files are open, so there is nothing to compare. Open the files
          of the same months on the page{" "}
          <a href="#/" className="font-medium underline">
            Start
          </a>
          .
        </p>
      ) : (
        history.files_not_counted > 0 && (
          <p className="text-sm">
            {count(history.files_not_counted, "bank file")}{" "}
            {history.files_not_counted === 1 ? "is" : "are"} not compared,
            because the account or the layout is not chosen yet.
          </p>
        )
      )}
      {session.files.length > history.files_not_counted &&
        history.matches.map((one) => {
          const account = accounts.find(({ id }) => id === one.account_id);
          return (
            <AccountMatches
              key={one.account_id}
              name={account?.name ?? "Unknown"}
              currency={account?.currency_code ?? ""}
              matches={one}
            />
          );
        })}
    </>
  );
}

function Facts({ history }: { history: History }) {
  const { transfers, splits, invalid } = history;
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
      <Fact name="Layout">{history.layout_name}</Fact>
      <Fact name="Period">
        {history.first_date === null
          ? "No entries"
          : `${history.first_date} to ${history.last_date ?? ""}`}
      </Fact>
      <Fact name="Entries">{history.entries.toLocaleString("en")}</Fact>
      <Fact name="Of these">
        {count(transfers, "transfer")} and {count(splits, "entry", "entries")}{" "}
        with several categories. They are compared too, but teach nothing.
      </Fact>
      <Fact name="Invalid">
        {invalid.length === 0 ? "None" : count(invalid.length, "line")}
      </Fact>
    </dl>
  );
}

function Invalid({ history: { invalid } }: { history: History }) {
  if (invalid.length === 0) return null;
  return (
    <div className="rounded-md bg-error-background p-3 text-sm text-error">
      <h3 className="font-medium">Invalid lines. They are not used.</h3>
      <ul className="list-disc pl-5">
        {invalid.slice(0, LINES_SHOWN).map(({ line, problem, column }) => (
          <li key={line}>
            Line {line}: {HISTORY_PROBLEMS[problem]}
            {column !== null && ` Column: ${column}.`}
          </li>
        ))}
      </ul>
      {invalid.length > LINES_SHOWN && (
        <p>and {count(invalid.length - LINES_SHOWN, "more line")}</p>
      )}
    </div>
  );
}

/** The accounts of the budget that have no partner here. Their entries are not used. */
function NotFound({ history }: { history: History }) {
  const missing = history.accounts.filter((one) => one.account_id === null);
  if (missing.length === 0) return null;
  return (
    <div className="rounded-md bg-review-background p-3 text-sm text-review">
      <h3 className="font-medium">Accounts that were not found</h3>
      <ul className="list-disc pl-5">
        {missing.map(({ name, rows }) => (
          <li key={name} className="break-words">
            {name} ({count(rows, "line")})
          </li>
        ))}
      </ul>
      <p className="pt-2">
        No account here has this name, so these lines are not used. If you want
        them, give your account the same name as in the budget on the page{" "}
        <a href="#/accounts" className="font-medium underline">
          Accounts
        </a>
        . If two accounts differ only in capital letters, the name has to be
        exactly the same.
      </p>
    </div>
  );
}
