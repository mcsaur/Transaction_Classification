import { useEffect, useRef, useState } from "react";

import { CorrectForm } from "@/components/correct-form";
import {
  NO_FILTER,
  ReviewFilter,
  type FilterValues,
} from "@/components/review-filter";
import { ReviewRowItem } from "@/components/review-row";
import { Button } from "@/components/ui/button";
import { useAccounts } from "@/lib/accounts";
import type { FoundRows, ReviewRow, RowsToFind } from "@/lib/api";
import { useCategories } from "@/lib/categories";
import { usePayees } from "@/lib/payees";
import {
  ACTION_NAMES,
  canBeCorrected,
  canBeDecided,
  canDo,
  PAGE_SIZE,
  STATE_NAMES,
  useDecide,
  useRows,
  useTyped,
  useUndo,
  whatWasDone,
  whatWasUndone,
  whyNotDecided,
  type RowAction,
  type RowState,
} from "@/lib/review";
import { count } from "@/lib/session";
import { cn } from "@/lib/utils";

/** A group of rows that the user can look at. Rows that are not exported are one of their own. */
type Group = "all" | "not_exported" | RowState;

/** Shows the open rows with what the program found and why, and takes the user's decisions. */
export function ReviewPage() {
  const [group, setGroup] = useState<Group>("needs_review");
  const [filter, setFilter] = useState(NO_FILTER);
  const [offset, setOffset] = useState(0);
  const [selection, setSelection] = useState<ReadonlySet<string>>(new Set());
  // The form replaces the list while it is open.
  const [correcting, setCorrecting] = useState<ReviewRow[] | null>(null);
  const [message, setMessage] = useState("");
  // Counts the finished decisions, so that the focus is set after the new list is there.
  const [finished, setFinished] = useState(0);
  const text = useTyped(filter.text);
  const bankCategory = useTyped(filter.bank_category);

  const { data, isError, isPlaceholderData } = useRows({
    ...inWords(group, { ...filter, text, bank_category: bankCategory }),
    offset,
    limit: PAGE_SIZE,
  });
  const { data: accounts = [] } = useAccounts();
  const { data: payees = [] } = usePayees();
  const { data: categories = [] } = useCategories();
  const decide = useDecide();
  const undo = useUndo();
  const list = useRef<HTMLUListElement>(null);
  const groups = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const place = useRef(0);

  useEffect(() => {
    // A decided row can leave the list with its button. Continue with the row that follows.
    if (finished === 0 || document.activeElement !== document.body) return;
    const rows = list.current?.children;
    const next = rows?.[Math.min(place.current, rows.length - 1)];
    const target =
      next?.querySelector<HTMLElement>("input, button") ??
      groups.current?.querySelector<HTMLElement>("[aria-pressed=true]");
    target?.focus();
  }, [finished]);

  if (!data)
    return isError ? (
      <p role="alert">
        The rows cannot be shown. The program may have stopped.
      </p>
    ) : null;

  // The last rows of a page can leave the list.
  if (!isPlaceholderData && offset > 0 && offset >= data.found)
    setOffset(Math.floor(Math.max(data.found - 1, 0) / PAGE_SIZE) * PAGE_SIZE);

  // What this page changed itself is no surprise, even before the new list is there.
  const revision = Math.max(
    data.revision,
    decide.data?.revision ?? 0,
    undo.data?.revision ?? 0,
  );
  const isBusy = decide.isPending || undo.isPending || isPlaceholderData;
  const error = decide.error ?? undo.error;
  const selected = data.rows.filter((row) => selection.has(row.id));

  function show(change: () => void) {
    change();
    setOffset(0);
    startAnew();
  }

  /** Only rows that are shown can be selected, so nobody confirms what they do not see. */
  function startAnew() {
    setSelection(new Set());
    clearMessages();
  }

  function clearMessages() {
    setMessage("");
    decide.reset();
    undo.reset();
  }

  function select(rows: ReviewRow[], isSelected: boolean) {
    setSelection((before) => {
      const changed = new Set(before);
      for (const { id } of rows)
        if (isSelected) changed.add(id);
        else changed.delete(id);
      return changed;
    });
  }

  function decideAbout(rows: ReviewRow[], action: RowAction) {
    const concerned = rows.filter((row) => canDo(row, action));
    if (concerned.length === 0) return;
    clearMessages();
    decide.mutate(
      {
        decision: { row_ids: concerned.map((row) => row.id), action },
        revision,
      },
      {
        onSuccess: (done) => {
          select(concerned, false);
          setMessage(whatWasDone(action, done.rows));
        },
        onSettled: () => {
          setFinished((before) => before + 1);
        },
      },
    );
  }

  function correct(rows: ReviewRow[]) {
    clearMessages();
    place.current = data?.rows.findIndex((row) => row === rows[0]) ?? 0;
    setCorrecting(rows);
  }

  function closeForm() {
    setCorrecting(null);
    setFinished((before) => before + 1);
  }

  function undoLast() {
    clearMessages();
    undo.mutate(revision, {
      onSuccess: (done) => {
        setMessage(whatWasUndone(done.rows, done.returned));
      },
    });
  }

  if (correcting)
    return (
      <CorrectForm
        rows={correcting}
        revision={revision}
        onSaved={(rows) => {
          select(correcting, false);
          setMessage(`${count(rows, "row")} corrected and confirmed.`);
          closeForm();
        }}
        onCancel={closeForm}
      />
    );

  if (data.states.length === 0)
    return (
      <p>
        There are no rows to review.{" "}
        <a href="#/" className="font-medium text-primary underline">
          Open bank files
        </a>{" "}
        and choose their accounts first.
      </p>
    );

  return (
    <>
      <p className="text-muted-foreground">
        Check what the program found, and confirm or correct it. The program
        knows a payee again next month if you add it on the page{" "}
        <a href="#/payees" className="font-medium text-primary underline">
          Payees
        </a>
        . If your bank sends categories, you can match them to yours on the page{" "}
        <a href="#/categories" className="font-medium text-primary underline">
          Categories
        </a>
        . Your decisions are kept only in memory, until the files are closed.
      </p>
      <Groups
        ref={groups}
        found={data}
        current={group}
        onChoose={(next) => {
          show(() => {
            setGroup(next);
          });
        }}
      />
      <ReviewFilter
        values={filter}
        onChange={(values) => {
          show(() => {
            setFilter(values);
          });
        }}
        accounts={accounts}
        payees={payees}
        categories={categories}
      />
      <Selection
        rows={data.rows}
        selected={selected}
        isBusy={isBusy}
        onSelect={select}
        onDecide={(action) => {
          decideAbout(selected, action);
        }}
        onCorrect={() => {
          correct(selected.filter(canBeCorrected));
        }}
      >
        <Button
          size="sm"
          variant="outline"
          disabled={isBusy || data.undo_steps === 0}
          focusableWhenDisabled
          onClick={undoLast}
        >
          Undo
        </Button>
      </Selection>
      <p role="status" className="text-sm font-medium">
        {message}
      </p>
      {error && (
        <p role="alert" className="text-sm font-medium text-error">
          {whyNotDecided(error)}
        </p>
      )}
      {isError && (
        <p role="alert">
          The list may be old, because the program does not answer.
        </p>
      )}
      <section aria-labelledby="rows" className="flex flex-col gap-3">
        <h2
          id="rows"
          ref={heading}
          tabIndex={-1}
          className="text-xl font-semibold outline-none"
        >
          {data.found > data.rows.length && data.rows.length > 0
            ? `Rows ${(offset + 1).toLocaleString("en")} to ${(offset + data.rows.length).toLocaleString("en")} of ${data.found.toLocaleString("en")}`
            : count(data.found, "row")}
        </h2>
        {data.found === 0 && <p>No row fits.</p>}
        <ul ref={list} aria-labelledby="rows" className="flex flex-col gap-3">
          {data.rows.map((row, index) => (
            <ReviewRowItem
              key={row.id}
              row={row}
              accountName={
                accounts.find((one) => one.id === row.account_id)?.name ??
                "Unknown account"
              }
              isSelected={selection.has(row.id)}
              onSelect={(isSelected) => {
                select([row], isSelected);
              }}
              isBusy={isBusy}
              onDecide={(action) => {
                place.current = index;
                decideAbout([row], action);
              }}
              onCorrect={() => {
                correct([row]);
              }}
            />
          ))}
        </ul>
        {data.found > PAGE_SIZE && (
          <nav aria-label="Parts of the list" className="flex gap-2">
            {(
              [
                ["Previous rows", offset - PAGE_SIZE],
                ["Next rows", offset + PAGE_SIZE],
              ] as const
            ).map(([name, start]) => (
              <Button
                key={name}
                variant="outline"
                disabled={isBusy || start < 0 || start >= data.found}
                focusableWhenDisabled
                onClick={() => {
                  setOffset(start);
                  startAnew();
                  heading.current?.focus(); // the new part starts there
                }}
              >
                {name}
              </Button>
            ))}
          </nav>
        )}
      </section>
    </>
  );
}

/** Translates what the user chose into what the program understands. */
function inWords(
  group: Group,
  { missing, ...filter }: FilterValues,
): RowsToFind {
  const wanted = Object.fromEntries(
    Object.entries(filter)
      .map(([name, value]) => [name, value.trim()])
      .filter(([, value]) => value !== ""),
  ) as RowsToFind;
  if (missing === "payee") wanted.has_payee = false;
  if (missing === "category") wanted.has_category = false;
  if (group === "not_exported" || group === "confirmed") {
    wanted.state = "confirmed";
    wanted.is_before_changeover = group === "not_exported";
  } else if (group !== "all") wanted.state = group;
  return wanted;
}

interface GroupsProps {
  ref: React.Ref<HTMLDivElement>;
  found: FoundRows;
  current: Group;
  onChoose: (group: Group) => void;
}

/** The number of rows in each state, whatever the filter says. Each number shows its rows. */
function Groups({ ref, found, current, onChoose }: GroupsProps) {
  const rowsIn = (state: RowState) =>
    found.states.find((one) => one.state === state)?.rows ?? 0;
  const late = found.confirmed_before_changeover;
  const groups: [Group, string, number][] = [
    ["needs_review", STATE_NAMES.needs_review, rowsIn("needs_review")],
    ["confirmed", STATE_NAMES.confirmed, rowsIn("confirmed") - late],
    ["not_exported", "Confirmed, but won't be exported", late],
    ["marked_unknown", STATE_NAMES.marked_unknown, rowsIn("marked_unknown")],
    ["left_out", STATE_NAMES.left_out, rowsIn("left_out")],
    [
      "before_changeover",
      STATE_NAMES.before_changeover,
      rowsIn("before_changeover"),
    ],
    ["all", "All", found.states.reduce((sum, { rows }) => sum + rows, 0)],
  ];
  return (
    <div
      ref={ref}
      role="group"
      aria-label="Show rows"
      className="flex flex-wrap gap-2"
    >
      {groups
        .filter(
          ([group, , rows]) =>
            rows > 0 || group === current || group === "needs_review",
        )
        .map(([group, name, rows]) => (
          <Button
            key={group}
            size="sm"
            variant="outline"
            aria-pressed={group === current}
            className={cn(
              // A thicker border as well, because color is never the only signal.
              group === current && "border-2 border-primary text-primary",
            )}
            onClick={() => {
              onChoose(group);
            }}
          >
            {name}: {rows.toLocaleString("en")}
          </Button>
        ))}
    </div>
  );
}

interface SelectionProps {
  rows: ReviewRow[];
  selected: ReviewRow[];
  isBusy: boolean;
  onSelect: (rows: ReviewRow[], isSelected: boolean) => void;
  onDecide: (action: RowAction) => void;
  onCorrect: () => void;
  children: React.ReactNode;
}

/** Decides about several rows at once. This is one step for Undo. */
function Selection({
  rows,
  selected,
  isBusy,
  onSelect,
  onDecide,
  onCorrect,
  children,
}: SelectionProps) {
  const possible = rows.filter(canBeDecided);
  const toSelect = possible.filter((row) => !row.asks_each_time);
  const asked = possible.length - toSelect.length;
  const correctable = selected.filter(canBeCorrected).length;
  const incomplete = selected.filter((row) => !canDo(row, "confirm")).length;
  const actions = (Object.keys(ACTION_NAMES) as RowAction[]).filter(
    (action) =>
      action !== "put_back" || selected.some((row) => canDo(row, action)),
  );
  return (
    <div
      role="group"
      aria-label="Selected rows"
      className="flex flex-col gap-3 rounded-lg border bg-card p-4"
    >
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
        <label className="flex items-center gap-3 font-medium">
          <input
            type="checkbox"
            checked={
              toSelect.length > 0 &&
              toSelect.every((row) => selected.includes(row))
            }
            disabled={toSelect.length === 0}
            onChange={(event) => {
              const isSelected = event.currentTarget.checked;
              onSelect(isSelected ? toSelect : rows, isSelected);
            }}
            className="size-5 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
          />
          Select all on this page
        </label>
        <p>{count(selected.length, "row")} selected</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {actions.map((action) => {
          const concerned = selected.filter((row) => canDo(row, action)).length;
          return (
            <Button
              key={action}
              size="sm"
              variant={action === "confirm" ? "default" : "outline"}
              disabled={isBusy || concerned === 0}
              focusableWhenDisabled
              onClick={() => {
                onDecide(action);
              }}
            >
              {ACTION_NAMES[action]}
              {concerned > 0 && ` (${concerned.toLocaleString("en")})`}
            </Button>
          );
        })}
        <Button
          size="sm"
          variant="outline"
          disabled={isBusy || correctable === 0}
          focusableWhenDisabled
          onClick={onCorrect}
        >
          Correct
          {correctable > 0 && ` (${correctable.toLocaleString("en")})`}
        </Button>
        {children}
      </div>
      {incomplete > 0 && (
        <p className="text-sm">
          {count(incomplete, "selected row")} cannot be confirmed: something is
          missing, or it was decided already.
        </p>
      )}
      {asked > 0 && (
        <p className="text-sm text-muted-foreground">
          {count(asked, "row")} with a payee that you are asked about each time.
          "Select all" leaves {asked === 1 ? "it" : "them"} out.
        </p>
      )}
    </div>
  );
}
