import { useEffect, useRef, useState } from "react";

import { AccountMatches } from "@/components/account-matches";
import { Field } from "@/components/field";
import { Fact } from "@/components/open-file-card";
import { Button, LinkButton } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { useAccounts } from "@/lib/accounts";
import type { History, Session } from "@/lib/api";
import { HISTORY_PROBLEMS, useHistory } from "@/lib/history";
import { BUDGET_PAGES } from "@/lib/navigation";
import {
  count,
  useChooseHistoryLayout,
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
  const revision = session?.revision ?? 0;
  const { data: history, isPending } = useHistory(revision, name != null);
  // What the user is asked to discard. Only this state, not a later one.
  const [asked, setAsked] = useState<History | null>(null);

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
        First see what matches, then decide about the category names, and then
        choose which payees the program learns.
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
              // Until then, nobody knows whether choices are lost.
              disabled={close.isPending || isPending}
              focusableWhenDisabled
              onClick={() => {
                open.reset();
                close.reset();
                if (history && history.category_names_decided > 0)
                  setAsked(history);
                else close.mutate(undefined);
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
      <ConfirmDialog
        open={asked !== null}
        title="Close the export?"
        confirm="Discard and close"
        onConfirm={() => {
          close.mutate(asked?.revision);
          setAsked(null);
        }}
        onCancel={() => {
          setAsked(null);
        }}
      >
        Your choices for{" "}
        {count(asked?.category_names_decided ?? 0, "category name")} are lost.
        Categories that you added stay.
      </ConfirmDialog>
    </>
  );
}

function OpenExport({ session }: { session: Session }) {
  // Here, because the reason for a refusal has to outlive the new state that comes with it.
  const choose = useChooseHistoryLayout();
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
  if (history.layout_key === null)
    return <WithoutLayout history={history} choose={choose} />;
  return (
    <>
      <Facts history={history} />
      <Names history={history} />
      {session.files.length > history.files_not_counted && (
        <div className="flex flex-col items-start gap-2">
          <LinkButton variant="outline" href={BUDGET_PAGES[2].address}>
            Choose the payees
          </LinkButton>
          <LinkButton variant="outline" href={BUDGET_PAGES[3].address}>
            Test with your past
          </LinkButton>
          <p className="text-sm">
            The test shows how often the program would have been right with
            these rows. It changes nothing.
          </p>
        </div>
      )}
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

/** Nothing is read until the program knows what the columns mean. */
function WithoutLayout({
  history,
  choose,
}: {
  history: History;
  choose: ReturnType<typeof useChooseHistoryLayout>;
}) {
  if (history.layout_choices.length === 0)
    return (
      <p className="rounded-md bg-review-background p-3 text-sm text-review">
        The program does not know the columns of this file, so it cannot read
        the entries. So far, it knows the CSV export of Money Manager Ex.
      </p>
    );
  return (
    <>
      <Field
        label="Layout"
        hint="Several layouts fit this file. Choose the one of your budget program."
        error={undefined}
      >
        {(input) => (
          <select
            {...input}
            value={choose.isPending ? choose.variables : ""}
            onChange={(event) => {
              choose.mutate(event.target.value);
            }}
          >
            <option value="">Choose</option>
            {history.layout_choices.map((layout) => (
              <option key={layout.key} value={layout.key}>
                {layout.name}
              </option>
            ))}
          </select>
        )}
      </Field>
      {choose.error && (
        <p role="alert" className="text-sm">
          {whyNothingChanged(choose.error)}
        </p>
      )}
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

/** The way to the next step. */
function Names({ history }: { history: History }) {
  const { category_names: all, category_names_decided: decided } = history;
  if (all === 0) return null;
  return (
    <div className="flex flex-col items-start gap-2">
      <LinkButton href={BUDGET_PAGES[1].address}>
        Decide about the category names
      </LinkButton>
      <p className="text-sm">
        {decided === 0
          ? `The export has ${count(all, "category name")}.`
          : `${decided.toLocaleString("en")} of ${count(all, "category name")} decided.`}
      </p>
    </div>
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
