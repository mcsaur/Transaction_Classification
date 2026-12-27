import { useId } from "react";

import type { HistoryMatches } from "@/lib/api";
import { hasOpenEnds } from "@/lib/history";
import { count, showAmount } from "@/lib/session";

type BankRow = HistoryMatches["rows"][number];
type Entry = HistoryMatches["entries"][number];

interface AccountMatchesProps {
  name: string;
  currency: string;
  matches: HistoryMatches;
}

/** What matches for one account, and the lists of what does not. */
export function AccountMatches({
  name,
  currency,
  matches,
}: AccountMatchesProps) {
  const title = useId();
  const numbers = [
    ["Matched", matches.matched, matches.matched],
    ["Without a match", matches.rows_not_matched, matches.entries_not_matched],
    ["Not clear", matches.rows_not_clear, matches.entries_not_clear],
    [
      "On days that the other side does not have",
      matches.rows_outside,
      matches.entries_outside,
    ],
  ] as const;
  return (
    <section
      aria-labelledby={title}
      className="flex flex-col gap-2 border-t pt-4"
    >
      <h3 id={title} className="font-semibold break-words">
        {name}
      </h3>
      <table className="w-full max-w-reading text-left text-sm">
        <thead>
          <tr className="border-b">
            <td className="py-1 pr-3" />
            <th scope="col" className="px-3 py-1 text-right font-medium">
              Bank rows
            </th>
            <th scope="col" className="py-1 pl-3 text-right font-medium">
              Budget entries
            </th>
          </tr>
        </thead>
        <tbody>
          {numbers.map(([what, rows, entries]) => (
            <tr key={what} className="border-b">
              <th scope="row" className="py-1 pr-3 font-normal">
                {what}
              </th>
              <td className="px-3 py-1 text-right tabular-nums">
                {rows.toLocaleString("en")}
              </td>
              <td className="py-1 pl-3 text-right tabular-nums">
                {entries.toLocaleString("en")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!hasOpenEnds(matches) && matches.matched > 0 && (
        <p className="text-sm">Everything on the days of both sides matches.</p>
      )}
      {matches.rows_not_matched > 0 && (
        <Folded
          title={`${count(matches.rows_not_matched, "bank row")} without a match`}
        >
          <Rows rows={matches.rows} currency={currency} />
          <Missing all={matches.rows_not_matched} shown={matches.rows.length} />
        </Folded>
      )}
      {matches.entries_not_matched > 0 && (
        <Folded
          title={`${count(matches.entries_not_matched, "budget entry", "budget entries")} without a match`}
        >
          <Entries entries={matches.entries} currency={currency} />
          <Missing
            all={matches.entries_not_matched}
            shown={matches.entries.length}
          />
        </Folded>
      )}
      {matches.not_clear.length > 0 && (
        <NotClear matches={matches} currency={currency} />
      )}
    </section>
  );
}

function NotClear({
  matches,
  currency,
}: Pick<AccountMatchesProps, "matches" | "currency">) {
  const { not_clear: groups, rows_not_clear, entries_not_clear } = matches;
  const shown = groups.reduce(
    (sum, { rows, entries }) => sum + rows.length + entries.length,
    0,
  );
  return (
    <Folded
      title={`${count(rows_not_clear, "bank row")} and ${count(entries_not_clear, "budget entry", "budget entries")} that are not clear`}
    >
      <p>
        They have the same day and amount, but nobody can tell which belongs to
        which. The program does not guess and learns nothing from them.
      </p>
      <ul className="flex flex-col gap-4">
        {groups.map(({ rows, entries }, index) => (
          <li key={index} className="flex flex-col gap-1">
            <Rows rows={rows} currency={currency} />
            <Entries entries={entries} currency={currency} />
          </li>
        ))}
      </ul>
      <Missing all={rows_not_clear + entries_not_clear} shown={shown} />
    </Folded>
  );
}

/** Closed at first, so that the counts of all accounts are seen together. */
function Folded({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <details>
      <summary className="w-fit cursor-pointer rounded-md py-2 text-sm font-medium text-primary outline-none focus-visible:ring-3 focus-visible:ring-ring">
        {title}
      </summary>
      <div className="flex flex-col gap-3 pt-1 text-sm">{children}</div>
    </details>
  );
}

function Rows({ rows, currency }: { rows: BankRow[]; currency: string }) {
  return (
    <Lines
      caption="Bank rows"
      what="Text from the bank"
      currency={currency}
      lines={rows.map((row) => ({ ...row, text: row.original_text }))}
    />
  );
}

function Entries({
  entries,
  currency,
}: {
  entries: Entry[];
  currency: string;
}) {
  return (
    <Lines
      caption="Budget entries"
      what="Payee and category"
      currency={currency}
      lines={entries.map((entry) => ({
        ...entry,
        text: entry.payee ?? "No payee",
        more: `${describeCategory(entry)}. Line ${String(entry.line)}`,
      }))}
    />
  );
}

function describeCategory({ kind, category }: Entry): string {
  if (kind === "split") return "Several categories";
  return category ?? "No category";
}

function Lines({
  caption,
  what,
  currency,
  lines,
}: {
  caption: string;
  what: string;
  currency: string;
  lines: { date: string; amount: string; text: string; more?: string }[];
}) {
  if (lines.length === 0) return null;
  return (
    <table className="w-full text-left">
      <caption className="pb-1 text-left font-medium">{caption}</caption>
      <thead>
        <tr className="border-b">
          <th scope="col" className="py-1 pr-3 font-medium">
            Date
          </th>
          <th scope="col" className="px-3 py-1 font-medium">
            {what}
          </th>
          <th scope="col" className="py-1 pl-3 text-right font-medium">
            Amount
          </th>
        </tr>
      </thead>
      <tbody>
        {lines.map(({ date, amount, text, more }, index) => (
          <tr key={index} className="border-b align-top">
            <td className="py-1 pr-3 whitespace-nowrap tabular-nums">{date}</td>
            <td className="px-3 py-1 break-words">
              {text}
              {more !== undefined && (
                <span className="block text-muted-foreground">{more}</span>
              )}
            </td>
            <td className="py-1 pl-3 text-right whitespace-nowrap tabular-nums">
              {showAmount(amount, currency)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Says how many are not listed, so that none is missing silently. */
function Missing({ all, shown }: { all: number; shown: number }) {
  if (all <= shown) return null;
  return (
    <p>
      The first {shown} of {all.toLocaleString("en")} are shown.
    </p>
  );
}
