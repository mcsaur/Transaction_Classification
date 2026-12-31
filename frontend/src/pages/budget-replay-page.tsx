import { LinkButton } from "@/components/ui/button";
import type { Replay } from "@/lib/api";
import { whyNothingToLearn } from "@/lib/history";
import { BUDGET_PAGES } from "@/lib/navigation";
import { lookForPayee } from "@/lib/proposals";
import {
  OUTCOMES,
  shareOf,
  totalOf,
  useReplay,
  WHY_NOT_COMPARED,
} from "@/lib/replay";
import { count } from "@/lib/session";

/** Shows how good the program would have been with the past rows. */
export function BudgetReplayPage() {
  const { data: replay, error } = useReplay();
  const nothing = whyNothingToLearn(error);
  return (
    <>
      <p className="text-muted-foreground">
        The test goes through your past day by day. Each day, the program knows
        only what the days before could teach it. Your saved payees and choices
        do not count, but your rules do, as they are now. Nothing is saved or
        changed.
      </p>
      {nothing !== null ? (
        <p>{nothing}</p>
      ) : replay ? (
        <Result replay={replay} />
      ) : error !== null ? (
        <p role="alert">
          The test cannot be shown. The program may have stopped.
        </p>
      ) : (
        <p role="status" className="text-sm">
          Testing … This can take some seconds.
        </p>
      )}
      <LinkButton variant="outline" href={BUDGET_PAGES[0].address}>
        Back to the export
      </LinkButton>
    </>
  );
}

function Result({ replay }: { replay: Replay }) {
  const { months, not_compared: others } = replay;
  if (months.length === 0 && others.length === 0)
    return (
      <>
        <p className="rounded-md bg-review-background p-3 text-sm text-review">
          There are no bank rows to test. Open the bank files of the same months
          and choose their accounts on the page{" "}
          <a href="#/" className="font-medium underline">
            Start
          </a>
          .
        </p>
        <NotCounted files={replay.files_not_counted} />
      </>
    );
  return (
    <>
      <NotDecided replay={replay} />
      {months.length === 0 ? (
        <p>No row could be compared with your budget.</p>
      ) : (
        <>
          <Total months={months}>
            <WrongPayees replay={replay} />
            <WrongRules rules={replay.wrong_rules} />
          </Total>
          <ByMonth months={months} />
        </>
      )}
      {others.length > 0 && <NotCompared rows={others} />}
      <NotCounted files={replay.files_not_counted} />
    </>
  );
}

/** Without these decisions, the result says little. */
function NotDecided({ replay }: { replay: Replay }) {
  const open = replay.not_compared.find(
    ({ reason }) => reason === "name_not_decided",
  );
  if (!open) return null;
  return (
    <p className="rounded-md bg-review-background p-3 text-sm text-review">
      {count(open.rows, "row")} cannot be compared, because you have not decided
      about the category name yet.{" "}
      <a href={BUDGET_PAGES[1].address} className="font-medium underline">
        Decide about the category names
      </a>
    </p>
  );
}

function NotCounted({ files }: { files: number }) {
  if (files === 0) return null;
  return (
    <p className="text-sm">
      {count(files, "bank file")} {files === 1 ? "is" : "are"} not tested,
      because the account or the layout is not chosen yet.
    </p>
  );
}

const HEAD = "font-medium align-bottom";
const GROUP = "pt-1 pl-1 text-right font-medium";
const NUMBER = "text-right tabular-nums";

function Total({
  months,
  children,
}: {
  months: Replay["months"];
  children: React.ReactNode;
}) {
  const wrong = totalOf(months, "ready_wrong");
  const ready = wrong + totalOf(months, "ready_right");
  const all = OUTCOMES.reduce((sum, { key }) => sum + totalOf(months, key), 0);
  return (
    <section aria-labelledby="total" className="flex flex-col gap-4">
      <h2 id="total" className="text-xl font-semibold">
        All months
      </h2>
      <div className="rounded-lg border bg-card p-4">
        <p className="text-2xl font-semibold tabular-nums">
          {wrong.toLocaleString("en")} ready and wrong
        </p>
        <p className="text-sm">
          {ready === 0
            ? "No row would have been ready."
            : wrong === 0
              ? `No ready row would have been wrong (${count(ready, "row")}).`
              : `Of ${count(ready, "ready row")}, this is ${shareOf(wrong, ready)}. It is the most important number, because you would not have looked at these rows.`}
        </p>
        {children}
      </div>
      <table className="w-full max-w-reading text-left text-sm">
        <caption className="sr-only">All months together</caption>
        <thead>
          <tr className="border-b">
            <td className="py-1 pr-3" />
            <th scope="col" className={`py-1 pl-3 text-right ${HEAD}`}>
              Rows
            </th>
          </tr>
        </thead>
        <tbody>
          {OUTCOMES.map(({ key, name }) => (
            <tr key={key} className="border-b">
              <th scope="row" className="py-1 pr-3 font-normal">
                {name}
              </th>
              <td className={`py-1 pl-3 ${NUMBER}`}>
                {totalOf(months, key).toLocaleString("en")}
              </td>
            </tr>
          ))}
          <tr>
            <th scope="row" className="py-1 pr-3 font-medium">
              Compared
            </th>
            <td className={`py-1 pl-3 font-medium ${NUMBER}`}>
              {all.toLocaleString("en")}
            </td>
          </tr>
        </tbody>
      </table>
      <p className="text-sm">
        &ldquo;Ready&rdquo; rows need nothing from you. &ldquo;Suggested&rdquo;
        rows have one category that you would check. For rows left to you, there
        is no suggestion, or there are several.
      </p>
      <p className="text-sm">
        The test assumes that you never correct an &ldquo;always&rdquo; choice:
        once it is made, it stays, also when later rows have another category.
        So real use can be somewhat better.
      </p>
      <p className="text-sm">
        Rules count from the first day, although you may have made them because
        of later rows. So for rows with a rule, the result can look better than
        real use.
      </p>
    </section>
  );
}

const WHERE_NOW: Record<Replay["wrong_payees"][number]["place"], string> = {
  always:
    "An \u201calways\u201d choice is still proposed. You can take it away there.",
  proposed: "No \u201calways\u201d choice is proposed for it any more.",
  saved: "Saved already, so change it on the page Payees.",
  nowhere: "Nothing is proposed for it now.",
};

/** The payees whose choice was wrong. Closed at first. No dates, amounts or texts of the bank. */
function WrongPayees({ replay }: { replay: Replay }) {
  const { wrong_payees: payees, wrong_payees_not_shown: more } = replay;
  if (payees.length === 0) return null;
  return (
    <details className="pt-3 text-sm">
      <summary className="cursor-pointer font-medium">
        {count(payees.length + more, "payee")} caused this
      </summary>
      <ul className="flex list-disc flex-col gap-1 pt-2 pl-5">
        {payees.map((one) => (
          <li key={one.budget_name} className="break-words">
            <PayeeLink one={one} /> ({count(one.rows, "row")}).{" "}
            {WHERE_NOW[one.place]}
          </li>
        ))}
      </ul>
      {more > 0 && <p>and {count(more, "more payee")}</p>}
    </details>
  );
}

/** The rules that made rows ready with another category than the budget has. */
function WrongRules({ rules }: { rules: Replay["wrong_rules"] }) {
  if (rules.length === 0) return null;
  return (
    <details className="pt-3 text-sm">
      <summary className="cursor-pointer font-medium">
        {count(rules.length, "rule")} caused this
      </summary>
      <ul className="flex list-disc flex-col gap-1 pt-2 pl-5">
        {rules.map((one) => (
          <li key={one.id} className="break-words">
            {one.name} ({count(one.rows, "row")})
          </li>
        ))}
      </ul>
    </details>
  );
}

function PayeeLink({ one }: { one: Replay["wrong_payees"][number] }) {
  if (one.place === "nowhere") return one.name;
  const isSaved = one.place === "saved";
  return (
    <a
      href={isSaved ? "#/payees" : BUDGET_PAGES[2].address}
      className="font-medium underline"
      onClick={() => {
        if (!isSaved) lookForPayee(one.budget_name);
      }}
    >
      {one.name}
    </a>
  );
}

/** Shows whether it gets better the longer the program learns. */
function ByMonth({ months }: { months: Replay["months"] }) {
  return (
    <section aria-labelledby="by-month" className="flex flex-col gap-2">
      <h2 id="by-month" className="text-xl font-semibold">
        By month
      </h2>
      <p className="text-sm">
        At first, the program knows nothing, so most rows are left to you.
      </p>
      <table className="w-full max-w-reading text-left text-sm">
        <caption className="sr-only">Rows by month</caption>
        {/* Two lines, so that it fits into a narrow window. */}
        <colgroup span={1} />
        <colgroup span={2} />
        <colgroup span={2} />
        <colgroup span={1} />
        <thead>
          <tr>
            <th rowSpan={2} scope="col" className={`py-1 pr-1 ${HEAD}`}>
              Month
            </th>
            <th colSpan={2} scope="colgroup" className={GROUP}>
              Ready
            </th>
            <th colSpan={2} scope="colgroup" className={GROUP}>
              Suggested
            </th>
            <th
              rowSpan={2}
              scope="col"
              className={`py-1 pl-1 text-right ${HEAD}`}
            >
              Left to you
            </th>
          </tr>
          <tr className="border-b">
            {["wrong", "right", "wrong", "right"].map((name, position) => (
              <th
                key={position}
                scope="col"
                className={`py-1 pl-1 text-right ${HEAD}`}
              >
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {months.map((one) => (
            <tr key={one.month} className="border-b">
              <th
                scope="row"
                className="py-1 pr-1 font-normal whitespace-nowrap tabular-nums"
              >
                {one.month}
              </th>
              {OUTCOMES.map(({ key }) => (
                <td key={key} className={`py-1 pl-1 ${NUMBER}`}>
                  {one[key].toLocaleString("en")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function NotCompared({ rows }: { rows: Replay["not_compared"] }) {
  const all = rows.reduce((sum, one) => sum + one.rows, 0);
  const ready = rows.reduce((sum, one) => sum + one.ready, 0);
  return (
    <section aria-labelledby="not-compared" className="flex flex-col gap-2">
      <h2 id="not-compared" className="text-xl font-semibold">
        Not compared
      </h2>
      <p className="text-sm">
        For {count(all, "row")}, the test cannot say what is right.{" "}
        {ready === 0
          ? "None of them would have been ready."
          : `${ready.toLocaleString("en")} of them would have been ready, so you would not have looked at them either.`}
      </p>
      <table className="w-full max-w-reading text-left text-sm">
        <caption className="sr-only">Rows that are not compared</caption>
        <thead>
          <tr className="border-b">
            <th scope="col" className={`py-1 pr-3 ${HEAD}`}>
              Reason
            </th>
            <th scope="col" className={`px-3 py-1 text-right ${HEAD}`}>
              Rows
            </th>
            <th scope="col" className={`py-1 pl-3 text-right ${HEAD}`}>
              Would have been ready
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((one) => (
            <tr key={one.reason} className="border-b">
              <th scope="row" className="py-1 pr-3 font-normal">
                {WHY_NOT_COMPARED[one.reason]}
              </th>
              <td className={`px-3 py-1 ${NUMBER}`}>
                {one.rows.toLocaleString("en")}
              </td>
              <td className={`py-1 pl-3 ${NUMBER}`}>
                {one.ready.toLocaleString("en")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
