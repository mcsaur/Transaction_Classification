import { Check, CircleAlert } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { Field } from "@/components/field";
import { Button, LinkButton } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { ButtonWithHint } from "@/components/ui/tooltip";
import { WideTable } from "@/components/wide-table";
import type { Account, FileRows, OpenFile } from "@/lib/api";
import { layoutAddress } from "@/lib/navigation";
import { describePayee } from "@/lib/row-payees";
import { TYPE_NAMES, whyThisType } from "@/lib/transaction-types";
import {
  count,
  ROW_PROBLEMS,
  showAmount,
  showDay,
  useChooseAccount,
  useChooseLayout,
  useCloseFile,
  useFileRows,
  whyNothingChanged,
} from "@/lib/session";
import { cn } from "@/lib/utils";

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

/** So many invalid lines are shown without the details, so that nobody misses why. */
const LINES_AT_FIRST = 3;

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

  const { reading } = file;
  const card = useRef<HTMLLIElement>(null);
  const [showsDetails, setShowsDetails] = useState(false);
  const wasRead = useRef(reading !== null);
  useEffect(() => {
    // The field for the account moves to the details. Do not leave keyboard users at the top.
    if (reading && !wasRead.current && document.activeElement === document.body)
      card.current?.querySelector<HTMLElement>("[aria-expanded]")?.focus();
    wasRead.current = reading !== null;
  }, [reading]);

  function askOr(accountId: string | null, change: () => void) {
    choose.reset();
    close.reset();
    if (file.own_decisions === 0) change();
    else setAsked({ accountId, revision, decisions: file.own_decisions });
  }

  const accountField = (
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
  );

  return (
    <li
      ref={card}
      aria-labelledby={title}
      className="flex flex-col gap-4 rounded-lg border bg-card p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 sm:flex-nowrap">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 id={title} className="font-semibold break-words">
            {file.name}
          </h2>
          {reading ? (
            <Summary
              reading={reading}
              account={file.account_id && nameOf(file.account_id)}
            />
          ) : (
            <LayoutName file={file} />
          )}
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 sm:shrink-0">
          {reading && reading.totals.transactions > 0 && (
            <LeftToDo rows={reading.undecided} />
          )}
          {reading && (
            <Button
              variant="outline"
              size="sm"
              aria-label={`Details of ${file.name}`}
              aria-expanded={showsDetails}
              onClick={() => {
                setShowsDetails(!showsDetails);
              }}
            >
              Details
            </Button>
          )}
          <ButtonWithHint
            hint="Takes this file out of the program. Your download is not changed."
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
          </ButtonWithHint>
        </div>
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
      {!reading && accountField}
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
      {reading && reading.invalid > 0 && (
        <InvalidLinesOf
          file={file}
          number={reading.invalid}
          showsAll={showsDetails}
        />
      )}
      {reading && showsDetails && (
        <>
          <LayoutName file={file} />
          {accountField}
          <Reading file={file} reading={reading} />
        </>
      )}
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

function LayoutName({ file }: { file: OpenFile }) {
  if (file.profile_name === null) return null;
  return (
    <p className="text-sm break-words text-muted-foreground">
      Layout: {file.profile_name}
    </p>
  );
}

/** What the file contains, in one line. */
function Summary({
  reading,
  account,
}: {
  reading: NonNullable<OpenFile["reading"]>;
  account: string | null;
}) {
  const { totals, first_date: first, last_date: last } = reading;
  const facts = [
    account,
    first !== null && last !== null
      ? first === last
        ? showDay(first)
        : `${showDay(first)} to ${showDay(last)}`
      : null,
    count(totals.transactions, "row"),
    totals.currency_code,
    // They are not read yet, so nobody should miss them.
    reading.skipped > 0
      ? `${count(reading.skipped, "row")} still pending`
      : null,
  ];
  return (
    <p className="min-w-0 text-sm break-words text-muted-foreground">
      {facts.filter((one) => one !== null).join(" · ")}
    </p>
  );
}

function LeftToDo({ rows }: { rows: number }) {
  const isOpen = rows > 0;
  const Icon = isOpen ? CircleAlert : Check;
  return (
    <p
      className={cn(
        "flex items-center gap-1.5 text-sm font-medium",
        isOpen ? "text-review" : "text-ready",
      )}
    >
      <Icon aria-hidden className="size-4 shrink-0" />
      {isOpen
        ? `${count(rows, "row")} ${rows === 1 ? "needs" : "need"} you`
        : "All ready"}
    </p>
  );
}

function InvalidLinesOf({
  file,
  number,
  showsAll,
}: {
  file: OpenFile;
  number: number;
  showsAll: boolean;
}) {
  const { data } = useFileRows(file);
  return (
    <InvalidLines lines={data?.invalid} number={number} showsAll={showsAll} />
  );
}

/** The number is always right, even while the lines themselves are not there. */
export function InvalidLines({
  lines,
  number,
  showsAll,
}: {
  lines: FileRows["invalid"] | undefined;
  number: number;
  showsAll: boolean;
}) {
  const limit = showsAll ? LINES_SHOWN : LINES_AT_FIRST;
  return (
    <div className="rounded-md bg-error-background p-3 text-sm text-error">
      <p className="font-medium">
        {count(number, "invalid line")}, not used. Everything else is.
      </p>
      {lines && (
        <ul className="list-disc pl-5">
          {lines.slice(0, limit).map(({ line, problem, column }) => (
            <li key={line}>
              Line {line}: {ROW_PROBLEMS[problem]}
              {column !== null && ` Column: ${column}.`}
            </li>
          ))}
        </ul>
      )}
      {lines && number > limit && (
        <p>
          and {count(number - limit, "more line")}
          {!showsAll && " in the details"}
        </p>
      )}
    </div>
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
  rows: Pick<FileRows, "first_transactions" | "skipped">;
  transactions: number;
}) {
  const shown = rows.first_transactions;
  return (
    <>
      {rows.skipped.length > 0 && (
        <p className="text-sm">
          Skipped lines: {rows.skipped.slice(0, LINES_SHOWN).join(", ")}
          <More all={rows.skipped.length} />
        </p>
      )}
      {shown.length > 0 && (
        <WideTable
          title={
            shown.length < transactions
              ? `The first ${String(shown.length)} of ${transactions.toLocaleString("en")} transactions`
              : "All transactions"
          }
        >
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
        </WideTable>
      )}
    </>
  );
}

/** Says how many lines are not listed, so that none is missing silently. */
function More({ all }: { all: number }) {
  if (all <= LINES_SHOWN) return null;
  return <span> and {count(all - LINES_SHOWN, "more line")}</span>;
}
