import { LinkButton } from "@/components/ui/button";
import { WideTable } from "@/components/wide-table";
import type { ExportCheck, Session, Target } from "@/lib/api";
import { accountsWith, hintOf, rowsIn, type Part } from "@/lib/export";
import { MOST_ROWS } from "@/lib/review";
import { NO_FILTER, type FilterValues, type Group } from "@/lib/review-filter";
import { usePlaceKeeper } from "@/lib/review-place";
import { count, showAmount } from "@/lib/session";

type NameOf = (accountId: string) => string;

/** Leads to the review, which then shows only these rows. */
export function ShowRows({
  name,
  place,
  rows = 0,
}: {
  name: string;
  place: { group?: Group; filter: Partial<FilterValues> };
  /** How many there are. The program names only the first ones. */
  rows?: number;
}) {
  const keeper = usePlaceKeeper();
  return (
    <LinkButton
      variant="outline"
      size="sm"
      href="#/review"
      onClick={() => {
        keeper.save({
          group: place.group ?? "all",
          filter: { ...NO_FILTER, ...place.filter },
          offset: 0,
          rowId: null,
        });
      }}
    >
      {rows > MOST_ROWS
        ? `${name} (the first ${MOST_ROWS.toLocaleString("en")})`
        : name}
    </LinkButton>
  );
}

/** The number of rows and their total for each account, because currencies never mix. */
export function AccountRows({
  check,
  part,
  nameOf,
}: {
  check: ExportCheck;
  part: Part;
  nameOf: NameOf;
}) {
  return (
    <ul className="list-disc pl-5 break-words">
      {accountsWith(check, part).map(({ id, totals }) => (
        <li key={id}>
          {nameOf(id)}: {count(totals.transactions, "row")},{" "}
          {showAmount(totals.total, totals.currency_code)}
        </li>
      ))}
    </ul>
  );
}

/** What changes in the budget, for each account. */
export function WhatIsWritten({
  check,
  nameOf,
}: {
  check: ExportCheck;
  nameOf: NameOf;
}) {
  const { entries, linked_transfers: transfers } = check;
  if (entries === 0) return null;
  const others = check.accounts.filter((one) => !one.is_chosen);
  const names = new Intl.ListFormat("en").format(
    others.map((one) => nameOf(one.account_id)),
  );
  return (
    <section aria-labelledby="written" className="flex flex-col gap-2">
      <h2 id="written" className="text-xl font-semibold">
        What would be written
      </h2>
      <p className="text-sm">
        {count(entries, "entry", "entries")}
        {transfers > 0 &&
          `, among them ${count(transfers, "transfer")} between your accounts. A transfer is one entry, and counts in the totals of both accounts`}
        .
      </p>
      <WideTable
        title="What would be written"
        hideTitle
        className="max-w-reading"
      >
        <thead>
          <tr className="border-b">
            <th scope="col" className="py-2 pr-3 font-medium">
              Account
            </th>
            {["Entries", "Money in", "Money out", "Total"].map((name) => (
              <th
                key={name}
                scope="col"
                className="pl-3 text-right font-medium"
              >
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {check.accounts.map(({ account_id, written }) => (
            <tr key={account_id} className="border-b">
              <th scope="row" className="py-2 pr-3 font-normal break-words">
                {nameOf(account_id)}
              </th>
              <td className="pl-3 text-right tabular-nums">
                {written.transactions.toLocaleString("en")}
              </td>
              {[written.money_in, written.money_out, written.total].map(
                (amount, index) => (
                  <td key={index} className="pl-3 text-right tabular-nums">
                    {showAmount(amount, written.currency_code)}
                  </td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </WideTable>
      {others.length > 0 && (
        <p className="text-sm">
          You did not choose {names}. Transfers with your chosen accounts change{" "}
          {others.length === 1 ? "it" : "them"} too.
        </p>
      )}
    </section>
  );
}

const KINDS = {
  account: { one: "a new account", many: "new accounts" },
  payee: { one: "a new payee", many: "new payees" },
  category: { one: "a new category", many: "new categories" },
};

/** Names that are different in the file, with what that leads to and what to do. */
export function ChangedNames({ check }: { check: ExportCheck }) {
  const { changed_names: names, changed_notes: notes } = check;
  if (names.length + notes === 0) return null;
  return (
    <section aria-labelledby="changed" className="flex flex-col gap-4 text-sm">
      <h2 id="changed" className="text-xl font-semibold">
        What is different in the file
      </h2>
      {(["account", "payee", "category"] as const).map((kind) => {
        const found = names.filter((one) => one.kind === kind);
        if (found.length === 0) return null;
        return (
          <div key={kind}>
            <ul className="list-disc pl-5 break-words">
              {found.map(({ name, written, below }) => (
                <li key={name}>
                  {name} becomes {written}
                  {below > 0 &&
                    `, also for ${count(below, "category", "categories")} below it`}
                  .
                </li>
              ))}
            </ul>
            <p>
              {found.length === 1
                ? `Your budget program may add this as ${KINDS[kind].one}. Rename it here and there to avoid that.`
                : `Your budget program may add these as ${KINDS[kind].many}. Rename them here and there to avoid that.`}
            </p>
          </div>
        );
      })}
      {notes > 0 && (
        <p>
          {count(notes, "note")} {notes === 1 ? "is" : "are"} not exactly the
          text of your bank, so that it is safe in other programs.
        </p>
      )}
    </section>
  );
}

const LOSSES: Record<ExportCheck["losses"][number], string> = {
  categories:
    "It does not read categories from this file, so your categories are lost.",
  linked_transfers:
    "It does not link transfers. Each one becomes two ordinary entries, one in each account.",
  duplicate_check:
    "It does not notice entries that it has already. Choose only days that you have not exported before, or you get them twice.",
};

/** What the user should know about the program before the file is used. */
export function Losses({
  check,
  target,
}: {
  check: ExportCheck;
  target: Target;
}) {
  const { losses, entries_alike: alike, without_category: without } = check;
  const isTested = target.tested_versions.length > 0;
  if (losses.length + alike + without.rows === 0 && isTested) return null;
  return (
    <section aria-labelledby="losses" className="flex flex-col gap-2 text-sm">
      <h2 id="losses" className="text-xl font-semibold">
        What to know about this budget program
      </h2>
      <ul className="flex list-disc flex-col gap-1 pl-5">
        {losses.map((loss) => (
          <li key={loss}>{LOSSES[loss]}</li>
        ))}
        {alike > 0 && (
          <li>
            {count(alike, "entry", "entries")} have the same account, day,
            amount and payee as another one. It may take them for the same
            entry. Check them after the import.
          </li>
        )}
        {without.rows > 0 && (
          <li>
            {count(without.rows, "row")} {without.rows === 1 ? "is" : "are"}{" "}
            written without a category.
            {target.hints.without_category &&
              ` ${hintOf(target, target.hints.without_category)}`}
          </li>
        )}
        {!isTested && (
          <li>
            Not tested yet: nobody has recorded an import into this program. Try
            it with a copy of your budget first.
          </li>
        )}
      </ul>
      {without.rows > 0 && (
        <p>
          <ShowRows
            name="Show the rows without a category"
            place={{ filter: { row_ids: without.row_ids } }}
            rows={without.rows}
          />
        </p>
      )}
    </section>
  );
}

/** Rows that are not in the file, so that nothing is missing without a word. */
export function NotExported({
  check,
  session,
  nameOf,
}: {
  check: ExportCheck;
  session: Session;
  nameOf: NameOf;
}) {
  const { waiting_transfers: waiting, unread_rows: unread } = check;
  const early = rowsIn(check, "before_changeover");
  const leftOut = rowsIn(check, "left_out");
  if (waiting.rows + early + leftOut + check.not_chosen + unread.length === 0)
    return null;
  return (
    <section aria-labelledby="missing" className="flex flex-col gap-4 text-sm">
      <h2 id="missing" className="text-xl font-semibold">
        What is not in the file
      </h2>
      {waiting.rows > 0 && (
        <div className="flex flex-col items-start gap-2">
          <p>
            <strong className="font-medium">
              {count(waiting.rows, "row")} in all open files{" "}
              {waiting.rows === 1 ? "waits" : "wait"} for the other side of a
              transfer:
            </strong>{" "}
            {new Intl.ListFormat("en").format(
              waiting.totals.map((one) =>
                showAmount(one.total, one.currency_code),
              ),
            )}
            . Open the files of all your accounts together, or say where the
            other side is.
          </p>
          <ShowRows
            name="Show the rows that wait"
            place={{ filter: { transfer: "waiting" } }}
          />
        </div>
      )}
      {early > 0 && (
        <div>
          <p>{count(early, "row")} before the changeover date:</p>
          <AccountRows check={check} part="before_changeover" nameOf={nameOf} />
        </div>
      )}
      {leftOut > 0 && (
        <div>
          <p>{count(leftOut, "row")} that you left out:</p>
          <AccountRows check={check} part="left_out" nameOf={nameOf} />
        </div>
      )}
      {check.not_chosen > 0 && (
        <p>{count(check.not_chosen, "row")} of other accounts or days.</p>
      )}
      {unread.length > 0 && (
        <div>
          <p>Rows that the program did not use:</p>
          <ul className="list-disc pl-5 break-words">
            {unread.map(({ file_id, pending, invalid }) => (
              <li key={file_id}>
                {session.files.find((one) => one.id === file_id)?.name ??
                  "A file from another tab"}
                :{" "}
                {[
                  pending > 0 && `${pending.toLocaleString("en")} pending`,
                  invalid > 0 &&
                    `${invalid.toLocaleString("en")} that cannot be read`,
                ]
                  .filter(Boolean)
                  .join(", ")}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
