import { useEffect, useRef, useState } from "react";

import { ProposedPayee } from "@/components/proposed-payee";
import { SaveBar } from "@/components/save-bar";
import { LinkButton } from "@/components/ui/button";
import { UnsavedChanges } from "@/components/unsaved-changes";
import { ApiError, type Category, type Proposals } from "@/lib/api";
import { useCategories } from "@/lib/categories";
import { BUDGET_PAGES } from "@/lib/navigation";
import {
  describeSave,
  describeSaved,
  inGroups,
  isChanged,
  toApprove,
  useApprove,
  useProposals,
  whyNotApproved,
  WHY_NO_TEXT,
  withChanges,
  type PayeeChanges,
} from "@/lib/proposals";
import { count } from "@/lib/session";

/** Chooses which payees, texts and choices the program learns from the budget. */
export function BudgetPayeesPage() {
  const { data: proposals, error } = useProposals();
  const { data: categories, isError: noCategories } = useCategories();
  const isClosed = error instanceof ApiError && error.code === "NOT_FOUND";
  return (
    <>
      {isClosed ? (
        <p>No export of a budget is open.</p>
      ) : proposals && categories ? (
        <>
          <Notes proposals={proposals} />
          <PayeesForm answer={proposals} categories={categories} />
          <NotUsed proposals={proposals} />
        </>
      ) : error !== null || noCategories ? (
        <p role="alert">
          The payees cannot be shown. The program may have stopped.
        </p>
      ) : (
        <p role="status" className="text-sm">
          Comparing …
        </p>
      )}
      <LinkButton variant="outline" href={BUDGET_PAGES[0].address}>
        Back to the export
      </LinkButton>
    </>
  );
}

const TITLES = {
  look: "Look at these first",
  always: "With an \u201calways\u201d choice",
  others: "Others",
  leftOut: "Saved, but something was left out",
};

const GROUPS = ["look", "always", "others", "leftOut"] as const;

function PayeesForm({
  answer,
  categories,
}: {
  answer: Proposals;
  categories: Category[];
}) {
  const { mutateAsync: approve, isPending } = useApprove();
  const { refetch } = useProposals();
  // Only what the user changed here, by the name of the payee.
  const [changes, setChanges] = useState<ReadonlyMap<string, PayeeChanges>>(
    new Map(),
  );
  // Those that were saved here. If something was left out, they stay, but are not ticked again.
  const [saved, setSaved] = useState<ReadonlySet<string>>(new Set());
  // Not the newest one: it can arrive without a click, and must not be overwritten unseen.
  const [revision, setRevision] = useState(answer.revision);
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");
  const chosen = new Map(
    answer.payees.map((one) => [
      one.name,
      withChanges(one, changes.get(one.name), saved.has(one.name)),
    ]),
  );
  const isEmpty = answer.payees.length === 0;
  const status = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    // After the last payee, the button is gone. Do not leave keyboard users at the top.
    if (message !== "" && document.activeElement === document.body)
      status.current?.focus();
  }, [message, isEmpty]);
  const ticked = [...chosen.values()].filter((one) => one.isTicked);
  const groups = inGroups(answer.payees, saved);

  async function save() {
    setMessage("");
    setProblem("");
    if (ticked.length === 0) {
      setProblem("No payee is ticked, so nothing was saved.");
      return;
    }
    const names = ticked.map(({ one }) => one.name);
    try {
      const done = await approve({ payees: ticked.map(toApprove), revision });
      setRevision(done.revision);
      setSaved(new Set([...saved, ...names]));
      setChanges(
        new Map([...changes].filter(([name]) => !names.includes(name))),
      );
      setMessage(describeSaved(names.length, done));
    } catch (error) {
      if (error instanceof ApiError && error.code === "OLD_REVISION")
        setRevision((await refetch()).data?.revision ?? revision);
      setProblem(whyNotApproved(error));
    }
  }

  return (
    <>
      <p className="text-sm text-muted-foreground">
        Untick what you do not want. Nothing is saved before you click Save, and
        you can save some payees now and the others later. What you have saved
        already is never replaced.
      </p>
      <form
        noValidate
        aria-label="Payees"
        className="flex flex-col gap-6 rounded-lg border bg-card p-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (!isPending) void save();
        }}
      >
        {isEmpty && <p>There is nothing to learn from the open files.</p>}
        {GROUPS.map(
          (group) =>
            groups[group].length > 0 && (
              <section
                key={group}
                aria-labelledby={`group-${group}`}
                className="flex flex-col gap-4"
              >
                <h2 id={`group-${group}`} className="font-semibold">
                  {TITLES[group]} ({groups[group].length.toLocaleString("en")})
                </h2>
                <ul className="flex flex-col gap-4">
                  {groups[group].map((one) => (
                    <li key={one.name} className="border-b pb-4">
                      <ProposedPayee
                        chosen={chosen.get(one.name) ?? withChanges(one)}
                        categories={categories}
                        changes={changes.get(one.name) ?? {}}
                        onChange={(change) => {
                          setMessage("");
                          setProblem("");
                          setChanges(new Map(changes).set(one.name, change));
                        }}
                      />
                    </li>
                  ))}
                </ul>
              </section>
            ),
        )}
        {answer.payees_not_shown > 0 && (
          <p className="text-sm">
            {count(answer.payees_not_shown, "more payee")} will be shown after
            you save these.
          </p>
        )}
        <SaveBar
          label={isEmpty ? null : describeSave(ticked)}
          isPending={isPending}
          message={message}
          problem={problem}
          status={status}
        />
      </form>
      {[...chosen.values()].some((now) =>
        isChanged(now, saved.has(now.one.name)),
      ) && <UnsavedChanges />}
    </>
  );
}

/** What the user should do first, because more can be learned then. */
function Notes({ proposals }: { proposals: Proposals }) {
  const {
    category_names_not_decided: open,
    cash_rows: cash,
    cash_payee_missing: isMissing,
  } = proposals;
  if (open === 0 && !isMissing) return null;
  return (
    <div className="flex flex-col gap-2 rounded-md bg-review-background p-3 text-sm text-review">
      {open > 0 && (
        <p>
          {count(open, "category name")} {open === 1 ? "is" : "are"} not decided
          yet. The payees with {open === 1 ? "it" : "them"} may get no category.{" "}
          <a href={BUDGET_PAGES[1].address} className="font-medium underline">
            Decide about the category names
          </a>
        </p>
      )}
      {isMissing && (
        <p>
          {count(cash, "row")} {cash === 1 ? "is" : "are"} about cash, but you
          have no payee of the kind Cash yet. Add it on the page{" "}
          <a href="#/payees" className="font-medium underline">
            Payees
          </a>
          .
        </p>
      )}
    </div>
  );
}

/** The names of the bank that teach nothing. Closed at first, because nothing has to be done. */
function NotUsed({ proposals }: { proposals: Proposals }) {
  const { names_not_used: names, names_not_used_not_shown: more } = proposals;
  if (names.length === 0) return null;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">
        {count(names.length + more, "name")} of your banks without a proposal
      </summary>
      <ul className="list-disc pt-2 pl-5">
        {names.map(({ name, institution, rows, reason, payees }) => (
          <li key={`${institution} ${name}`} className="break-words">
            {name || "(empty)"} ({count(rows, "row")}): {WHY_NO_TEXT[reason]}
            {payees.some(Boolean) &&
              ` In the budget: ${payees.filter(Boolean).join(", ")}.`}
          </li>
        ))}
      </ul>
      {more > 0 && <p>and {count(more, "more name")}</p>}
    </details>
  );
}
