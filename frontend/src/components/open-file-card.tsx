import { useId, useState } from "react";

import { Field } from "@/components/field";
import { Button, LinkButton } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { Account, FileRows, OpenFile } from "@/lib/api";
import { layoutAddress } from "@/lib/navigation";
import { describePayee } from "@/lib/row-payees";
import { TYPE_NAMES, whyThisType } from "@/lib/transaction-types";
import {
  count,
  ROW_PROBLEMS,
  showAmount,
  useChooseAccount,
  useChooseLayout,
  useCloseFile,
  useFileRows,
  whyNothingChanged,
} from "@/lib/session";

/** A damaged file can have thousands of invalid lines. The count is always complete. */
const LINES_SHOWN = 100;

interface OpenFileCardProps {
  file: OpenFile;
  /** The state of the open files that is shown. */
  revision: number;
  /** The accounts to choose from. */
  accounts: Account[];
  nameOf: (accountId: string) => string;
}

/** An open file: its account, and what the program has read. */
export function OpenFileCard({
  file,
  revision,
  accounts,
  nameOf,
}: OpenFileCardProps) {
  const title = useId();
  const choose = useChooseAccount(file.id);
  const chooseLayout = useChooseLayout(file.id);
  const close = useCloseFile(file.id);
  const error = choose.error ?? chooseLayout.error ?? close.error;
  const chosen = choose.isPending
    ? choose.variables.accountId
    : file.account_id;
  // What the user is asked to agree to, because decisions are lost. Only this state.
  const [asked, setAsked] = useState<{
    accountId: string | null;
    revision: number;
    decisions: number;
  } | null>(null);

  function askOr(accountId: string | null, change: () => void) {
    choose.reset();
    close.reset();
    if (file.own_decisions === 0) change();
    else setAsked({ accountId, revision, decisions: file.own_decisions });
  }

  return (
    <li
      aria-labelledby={title}
      className="flex flex-col gap-4 rounded-lg border bg-card p-4"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 id={title} className="font-semibold break-words">
            {file.name}
          </h2>
          {file.profile_name !== null && (
            <p className="text-sm text-muted-foreground">
              Layout: {file.profile_name}
            </p>
          )}
        </div>
        <Button
          variant="outline"
          size="sm"
          aria-label={`Close ${file.name}`}
          disabled={close.isPending}
          focusableWhenDisabled
          onClick={() => {
            askOr(null, () => {
              close.mutate(undefined);
            });
          }}
        >
          Close
        </Button>
      </div>
      {file.profile_key === null && file.layout_choices.length === 0 && (
        <div className="flex flex-col items-start gap-3 rounded-md bg-review-background p-3 text-sm text-review">
          <p>
            The program does not know the layout of this file yet, so it cannot
            read the rows. Describe it once, and the next file of this bank is
            recognized.
          </p>
          <LinkButton variant="outline" size="sm" href={layoutAddress(file.id)}>
            Describe this layout
          </LinkButton>
        </div>
      )}
      {file.profile_key === null && file.layout_choices.length > 0 && (
        <Field
          label="Bank layout"
          hint="Several layouts fit this file. Choose the one of its bank."
          error={undefined}
        >
          {(input) => (
            <select
              {...input}
              value={chooseLayout.isPending ? chooseLayout.variables : ""}
              onChange={(event) => {
                chooseLayout.mutate(event.target.value);
              }}
            >
              <option value="">Choose</option>
              {file.layout_choices.map((layout) => (
                <option key={layout.key} value={layout.key}>
                  {layout.name}
                </option>
              ))}
            </select>
          )}
        </Field>
      )}
      <Field
        label="Account"
        {...(!chosen && {
          hint: "The file does not say which account it is from. Choose the right one.",
        })}
        error={undefined}
      >
        {(input) => (
          <select
            {...input}
            value={chosen ?? ""}
            onChange={(event) => {
              const accountId = event.target.value;
              askOr(accountId, () => {
                choose.mutate({ accountId });
              });
            }}
          >
            {!chosen && <option value="">Choose</option>}
            {accounts.map((account) => (
              <option key={account.id} value={account.id}>
                {account.name} ({account.currency_code})
              </option>
            ))}
          </select>
        )}
      </Field>
      {error && (
        <p role="alert" className="text-sm">
          {whyNothingChanged(error)}
        </p>
      )}
      {file.also_open_for.length > 0 && (
        <p
          role="alert"
          className="rounded-md bg-review-background p-3 text-sm font-medium text-review"
        >
          Warning: the same content is also open for{" "}
          {file.also_open_for.map(nameOf).join(", ")}. One of the accounts is
          probably wrong.
        </p>
      )}
      {file.reading && <Reading file={file} reading={file.reading} />}
      <ConfirmDialog
        open={asked !== null}
        title={`Discard ${count(asked?.decisions ?? 0, "decision")}?`}
        confirm={
          asked?.accountId === null ? "Discard and close" : "Discard and change"
        }
        onConfirm={() => {
          if (asked?.accountId === null) close.mutate(asked.revision);
          else if (asked)
            choose.mutate({
              accountId: asked.accountId,
              agreed: asked.revision,
            });
          setAsked(null);
        }}
        onCancel={() => {
          setAsked(null);
        }}
      >
        You decided about rows that are only in this file.{" "}
        {asked?.accountId === null
          ? "Closing it discards these decisions."
          : "With another account, they are other transactions, so these decisions are discarded."}{" "}
        This cannot be undone.
      </ConfirmDialog>
    </li>
  );
}

function Reading({
  file,
  reading,
}: {
  file: OpenFile;
  reading: NonNullable<OpenFile["reading"]>;
}) {
  const { data: rows, isError } = useFileRows(file);
  const { totals } = reading;
  const currency = totals.currency_code;
  return (
    <>
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
        <Fact name="Period">
          {reading.first_date === null
            ? "No transactions"
            : `${reading.first_date} to ${reading.last_date ?? ""}`}
        </Fact>
        <Fact name="Money in">{showAmount(totals.money_in, currency)}</Fact>
        <Fact name="Money out">{showAmount(totals.money_out, currency)}</Fact>
        <Fact name="Transactions">
          {totals.transactions.toLocaleString("en")}
          {reading.already_open > 0 &&
            ` (${reading.already_open.toLocaleString("en")} already in another open file)`}
        </Fact>
        <Fact name="Skipped">
          {reading.skipped === 0
            ? "None"
            : `${count(reading.skipped, "line")}, still pending at the bank`}
        </Fact>
        <Fact name="Invalid">
          {reading.invalid === 0 ? "None" : count(reading.invalid, "line")}
        </Fact>
      </dl>
      {isError && <p role="alert">The rows cannot be shown.</p>}
      {rows && <Rows rows={rows} transactions={totals.transactions} />}
    </>
  );
}

export function Fact({
  name,
  children,
}: {
  name: string;
  children: React.ReactNode;
}) {
  return (
    <>
      <dt className="text-muted-foreground">{name}</dt>
      <dd className="tabular-nums">{children}</dd>
    </>
  );
}

export function Rows({
  rows,
  transactions,
}: {
  rows: FileRows;
  transactions: number;
}) {
  const shown = rows.first_transactions;
  return (
    <>
      {rows.invalid.length > 0 && (
        <div className="rounded-md bg-error-background p-3 text-sm text-error">
          <h3 className="font-medium">
            Invalid lines. They are not used; everything else is.
          </h3>
          <ul className="list-disc pl-5">
            {rows.invalid
              .slice(0, LINES_SHOWN)
              .map(({ line, problem, column }) => (
                <li key={line}>
                  Line {line}: {ROW_PROBLEMS[problem]}
                  {column !== null && ` Column: ${column}.`}
                </li>
              ))}
          </ul>
          <More all={rows.invalid.length} />
        </div>
      )}
      {rows.skipped.length > 0 && (
        <p className="text-sm">
          Skipped lines: {rows.skipped.slice(0, LINES_SHOWN).join(", ")}
          <More all={rows.skipped.length} />
        </p>
      )}
      {shown.length > 0 && (
        <table className="w-full text-left text-sm">
          <caption className="pb-1 text-left font-medium">
            {shown.length < transactions
              ? `The first ${String(shown.length)} of ${transactions.toLocaleString("en")} transactions`
              : "All transactions"}
          </caption>
          <thead>
            <tr className="border-b">
              <th scope="col" className="py-1 pr-3 font-medium">
                Date
              </th>
              <th scope="col" className="px-3 font-medium">
                Text from the bank
              </th>
              <th scope="col" className="px-3 font-medium">
                Type
              </th>
              <th scope="col" className="pl-3 text-right font-medium">
                Amount
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((row) => (
              <tr key={row.line} className="border-b align-top">
                <td className="py-1 pr-3 whitespace-nowrap tabular-nums">
                  {row.date}
                </td>
                <td className="px-3 py-1 break-words">
                  {row.original_text}{" "}
                  <span className="block text-muted-foreground">
                    Cleaned up: {row.cleaned_text}
                  </span>{" "}
                  {row.payee && (
                    <span className="block text-muted-foreground">
                      {describePayee(row.payee)}
                    </span>
                  )}
                </td>
                <td className="px-3 py-1">
                  <span className="font-medium">{TYPE_NAMES[row.type]}</span>
                  <span className="block text-muted-foreground">
                    {whyThisType(row.type, row.type_reason)}
                  </span>
                </td>
                <td className="py-1 pl-3 text-right whitespace-nowrap tabular-nums">
                  {showAmount(row.amount, row.currency_code)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

/** Says how many lines are not listed, so that none is missing silently. */
function More({ all }: { all: number }) {
  if (all <= LINES_SHOWN) return null;
  return <span> and {count(all - LINES_SHOWN, "more line")}</span>;
}
