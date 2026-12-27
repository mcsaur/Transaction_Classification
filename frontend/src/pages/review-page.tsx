import { useEffect, useMemo, useRef, useState } from "react";

import { CorrectForm } from "@/components/correct-form";
import { ReviewBar } from "@/components/review-bar";
import { ReviewFilter } from "@/components/review-filter";
import { ReviewPairItem } from "@/components/review-pair";
import { ReviewRowItem } from "@/components/review-row";
import { Button } from "@/components/ui/button";
import { UndoneChoiceQuestion } from "@/components/undone-choice";
import { useAccounts } from "@/lib/accounts";
import {
  ApiError,
  type ReviewRow,
  type TransferToSettle,
  type UndoneChoice,
} from "@/lib/api";
import { useCategories } from "@/lib/categories";
import { usePayees } from "@/lib/payees";
import {
  canBeCorrected,
  canDo,
  findFrom,
  isOnePair,
  isPaired,
  PAGE_SIZE,
  placeOf,
  useDecide,
  useRows,
  useSettle,
  useTyped,
  useUndo,
  useUndoChoice,
  whatWasDone,
  whatWasUndone,
  whatWentBack,
  whyNoNext,
  whyNotDecided,
  type RowAction,
} from "@/lib/review";
import {
  inWords,
  NO_FILTER,
  onlyKnown,
  waitingIn,
  type Group,
} from "@/lib/review-filter";
import { usePlaceKeeper } from "@/lib/review-place";
import { count } from "@/lib/session";
import { describeWaiting, whatWasSettled } from "@/lib/transfers";

/** The rows in the form. Both sides of a transfer are there together. */
interface Correcting {
  rows: ReviewRow[];
  revision: number;
  /** Where the row is among those that need a review. Null: it is not one of them. */
  position: { number: number; all: number } | null;
  /** Whether the user asked for a new payee. */
  isNewPayee?: boolean;
  /** How many rows "Save and next" has finished since the form was opened. */
  done: number;
}

/** Shows the open rows with what the program found and why, and takes the user's decisions. */
export function ReviewPage() {
  const keeper = usePlaceKeeper();
  const [group, setGroup] = useState<Group>(() => keeper.load().group);
  const [filter, setFilter] = useState(() => keeper.load().filter);
  const [offset, setOffset] = useState(() => keeper.load().offset);
  // The row that the user worked with last. The page returns to it after the form or another page.
  const [lastRow, setLastRow] = useState(() => keeper.load().rowId);
  const [returnTo, setReturnTo] = useState(() => keeper.load().rowId);
  const [selection, setSelection] = useState<ReadonlySet<string>>(new Set());
  // The form replaces the list while it is open.
  const [correcting, setCorrecting] = useState<Correcting | null>(null);
  const [message, setMessage] = useState("");
  // Counts the finished decisions, so that the focus is set after the new list is there.
  const [finished, setFinished] = useState(0);
  // The row that gets the focus as soon as it is shown. Null: the last one of the list.
  const [goal, setGoal] = useState<{ rowId: string | null } | null>(null);
  const text = useTyped(filter.text);
  const bankCategory = useTyped(filter.bank_category);

  const wanted = useMemo(
    () => inWords(group, { ...filter, text, bank_category: bankCategory }),
    [group, filter, text, bankCategory],
  );
  const { data, isError, isPlaceholderData } = useRows({
    ...wanted,
    offset,
    limit: PAGE_SIZE,
  });
  const { data: accounts } = useAccounts();
  const { data: payees } = usePayees();
  const { data: categories } = useCategories();
  const decide = useDecide();
  const settle = useSettle();
  const undo = useUndo();
  // Saved with the step that was just undone. It stays until the user takes it back too.
  const [undone, setUndone] = useState<UndoneChoice | null>(null);
  const undoChoice = useUndoChoice();
  const list = useRef<HTMLUListElement>(null);
  const groups = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const section = useRef<HTMLElement>(null);
  const place = useRef(0);
  const reached = useRef<typeof goal>(null);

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

  const isEmpty = data?.states.length === 0;
  useEffect(() => {
    keeper.save(isEmpty ? null : { group, filter, offset, rowId: lastRow });
  }, [keeper, isEmpty, group, filter, offset, lastRow]);

  useEffect(() => {
    if (returnTo === null) return;
    let isOver = false;
    void placeOf(wanted, returnTo).then((place) => {
      if (isOver) return;
      setReturnTo(null);
      if (place) setOffset(place.offset);
      setGoal({ rowId: place ? place.rowId : returnTo });
    });
    return () => {
      isOver = true;
    };
  }, [returnTo, wanted]);

  useEffect(() => {
    if (!goal || !data || isPlaceholderData || goal === reached.current) return;
    reached.current = goal; // only once, not after each new list
    // Never away from something that the user went to in the meantime.
    const { activeElement } = document;
    if (activeElement !== document.body && activeElement?.tagName !== "H1")
      return;
    const index = data.rows.findIndex((row) => row.id === goal.rowId);
    const rows = list.current?.children;
    const row = goal.rowId === null ? rows?.[rows.length - 1] : rows?.[index];
    const target =
      row?.querySelector<HTMLElement>("input, button") ??
      groups.current?.querySelector<HTMLElement>("[aria-pressed=true]");
    target?.focus();
  }, [goal, data, isPlaceholderData]);

  // What was deleted on another page would hide every row.
  const known = onlyKnown(filter, { accounts, payees, categories });
  if (known !== filter) setFilter(known);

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
    settle.data?.revision ?? 0,
    undo.data?.revision ?? 0,
  );
  const isBusy =
    decide.isPending ||
    settle.isPending ||
    undo.isPending ||
    undoChoice.isPending ||
    isPlaceholderData;
  const error = decide.error ?? settle.error ?? undo.error ?? undoChoice.error;
  const selected = data.rows.filter((row) => selection.has(row.id));

  const waiting = waitingIn(group, filter);

  const nameOf = (accountId: string) =>
    accounts?.find((one) => one.id === accountId)?.name ?? "Unknown account";
  const otherSides = new Map(data.other_sides.map((one) => [one.id, one]));
  const otherSideOf = (row: ReviewRow) =>
    isPaired(row)
      ? otherSides.get(row.transfer?.others[0]?.row_id ?? "")
      : undefined;
  /** The number of bank rows. A transfer has two. */
  const size = (rows: ReviewRow[]) =>
    rows.reduce((sum, row) => sum + (otherSideOf(row) ? 2 : 1), 0);
  const hasPairs = data.rows_found > data.found || otherSides.size > 0;
  const waitingSides =
    data.transfers.find((one) => one.state === "waiting")?.rows ?? 0;

  function show(change: () => void) {
    change();
    setOffset(0);
    setLastRow(null);
    setReturnTo(null);
    startAnew();
  }

  /** Not in the middle of the new list, if the user is far down in the old one. */
  function showFirstRow() {
    const covered = bar.current?.getBoundingClientRect().bottom ?? 0;
    const top = section.current?.getBoundingClientRect().top ?? 0;
    if (top < covered) section.current?.scrollIntoView({ block: "start" });
  }

  /** Only rows that are shown can be selected, so nobody confirms what they do not see. */
  function startAnew() {
    setSelection(new Set());
    // An error stays until the next action, or until the user closes it.
    setMessage("");
    setUndone(null);
  }

  /** After a button in the bar is gone. The page does not scroll away, as it would to the rows. */
  function stayInBar() {
    groups.current?.querySelector<HTMLElement>("[aria-pressed=true]")?.focus();
  }

  function clearMessages() {
    setMessage("");
    decide.reset();
    settle.reset();
    undo.reset();
    undoChoice.reset();
    setUndone(null);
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
          setMessage(
            whatWasDone(action, done.rows) + whatWentBack(done.refunds_back),
          );
        },
        onSettled: () => {
          setFinished((before) => before + 1);
        },
      },
    );
  }

  function settleTransfer(settling: TransferToSettle) {
    clearMessages();
    settle.mutate(
      { settling, revision },
      {
        onSuccess: (done) => {
          setSelection((before) => without(before, settling.row_ids));
          setMessage(
            whatWasSettled(settling, nameOf) + whatWentBack(done.refunds_back),
          );
        },
        onSettled: () => {
          setFinished((before) => before + 1);
        },
      },
    );
  }

  async function correct(lines: ReviewRow[], isNewPayee = false) {
    clearMessages();
    const rows = lines.flatMap((one) => [one, otherSideOf(one) ?? []].flat());
    const [row] = lines;
    if (!row) return;
    setLastRow(row.id);
    setCorrecting({ rows, revision, position: null, done: 0, isNewPayee });
    if (lines.length > 1 || !waiting) return;
    const place = await findFrom(waiting, row.id);
    if (place?.row?.id !== row.id) return;
    const { number, all } = place;
    setCorrecting((now) =>
      now?.rows === rows ? { ...now, position: { number, all } } : now,
    );
  }

  function closeForm() {
    setCorrecting(null);
    setReturnTo(lastRow);
  }

  /** Opens the row that needs a review after the one that was saved. */
  async function correctNext({ rows, done: before }: Correcting, what: string) {
    const [saved] = rows;
    if (!saved || !waiting) return;
    const place = await findFrom(waiting, saved.id);
    if (!place?.row) {
      setMessage(`${what} ${whyNoNext(place?.all ?? null)}`);
      closeForm();
      return;
    }
    // The rows that are finished still count, so that the numbers go up and the total stays.
    const done = before + (saved.state === "needs_review" ? 1 : 0);
    setLastRow(place.row.id);
    setCorrecting({
      rows: place.rows,
      revision: place.revision,
      position: { number: place.number + done, all: place.all + done },
      done,
    });
  }

  function undoLast() {
    clearMessages();
    undo.mutate(revision, {
      onSuccess: (done) => {
        setMessage(
          whatWasUndone(done.rows, done.returned) +
            whatWentBack(done.refunds_back),
        );
        setUndone(done.choice);
      },
    });
  }

  function takeBackChoice(choice: UndoneChoice) {
    undoChoice.mutate(revision, {
      onSuccess: () => {
        clearMessages();
        setMessage(
          choice.replaced
            ? "Your former choice is back."
            : "Your choice was removed.",
        );
        stayInBar();
      },
      onError: (error) => {
        // It was removed in another tab, so there is nothing left to ask.
        if (error instanceof ApiError && error.code === "NOTHING_TO_UNDO")
          setUndone(null);
      },
    });
  }

  if (correcting)
    return (
      <CorrectForm
        key={correcting.rows[0]?.id}
        rows={correcting.rows}
        revision={correcting.revision}
        position={correcting.position}
        isNewPayee={correcting.isNewPayee ?? false}
        hasNext={
          waiting !== null &&
          (correcting.rows.length === 1 || isOnePair(correcting.rows))
        }
        onSaved={async (what, isNext) => {
          select(correcting.rows, false);
          if (isNext) {
            await correctNext(correcting, what);
            return;
          }
          setMessage(what);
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
        knows a payee again next month if you choose "Always for this payee"
        when you correct a row, or add it on the page{" "}
        <a href="#/payees" className="font-medium text-primary underline">
          Payees
        </a>
        . If your bank sends categories, you can match them to yours on the page{" "}
        <a href="#/categories" className="font-medium text-primary underline">
          Categories
        </a>
        . Your decisions are kept only in memory, until the files are closed.
      </p>

      {filter.row_ids.length > 0 && (
        <div className="flex flex-col items-start gap-2 rounded-lg border bg-card p-4 text-sm">
          <p>
            The list shows only rows from the page{" "}
            <a href="#/export" className="font-medium text-primary underline">
              Export
            </a>
            . Go back there when you are done.
          </p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              show(() => {
                setFilter({ ...filter, row_ids: [] });
              });
              heading.current?.focus(); // this button disappears
            }}
          >
            Show the other rows too
          </Button>
        </div>
      )}
      <ReviewFilter
        values={filter}
        onChange={(values) => {
          show(() => {
            setFilter(values);
          });
        }}
        accounts={accounts ?? []}
        payees={payees ?? []}
        categories={categories ?? []}
      />
      {waitingSides > 0 && filter.transfer !== "waiting" && (
        <div className="flex flex-col items-start gap-2 rounded-lg border bg-card p-4 text-sm">
          <p>{describeWaiting(waitingSides)}</p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              show(() => {
                setGroup("all");
                setFilter({ ...NO_FILTER, transfer: "waiting" });
              });
              heading.current?.focus(); // this button disappears
            }}
          >
            Show the rows that wait
          </Button>
        </div>
      )}
      <ReviewBar
        ref={bar}
        groups={groups}
        found={data}
        group={group}
        onChooseGroup={(next) => {
          show(() => {
            setGroup(next);
          });
          showFirstRow();
        }}
        selected={selected}
        size={size}
        isBusy={isBusy}
        onSelect={(rows, isSelected) => {
          setMessage("");
          select(rows, isSelected);
        }}
        onDecide={(action) => {
          decideAbout(selected, action);
        }}
        onCorrect={() => {
          void correct(selected.filter(canBeCorrected));
        }}
        onUndo={undoLast}
        message={message}
      >
        {undone && (
          <UndoneChoiceQuestion
            choice={undone}
            isBusy={isBusy}
            onTakeBack={() => {
              takeBackChoice(undone);
            }}
            onKeep={() => {
              clearMessages();
              stayInBar();
            }}
          />
        )}
        {error && (
          <div className="flex items-center gap-4">
            <p
              role="alert"
              className="max-w-none text-sm font-medium text-error"
            >
              {whyNotDecided(error)}
            </p>
            <Button
              size="sm"
              variant="outline"
              aria-label="Close message"
              onClick={() => {
                clearMessages();
                stayInBar();
              }}
            >
              Close
            </Button>
          </div>
        )}
        {isError && (
          <p role="alert" className="text-sm">
            The list may be old, because the program does not answer.
          </p>
        )}
      </ReviewBar>

      {/* Whatever the page scrolls to is below the bar. */}
      <section
        ref={section}
        aria-labelledby="rows"
        className="flex scroll-mt-(--bar-space) flex-col gap-3 [&_*]:scroll-mt-[calc(var(--bar-space,0px)+1rem)] [&_li]:scroll-mt-[var(--bar-space,0px)]"
      >
        <h2
          id="rows"
          ref={heading}
          tabIndex={-1}
          className="text-xl font-semibold outline-none"
        >
          {data.found > data.rows.length && data.rows.length > 0
            ? `${hasPairs ? "Lines" : "Rows"} ${(offset + 1).toLocaleString("en")} to ${(offset + data.rows.length).toLocaleString("en")} of ${data.found.toLocaleString("en")}`
            : count(data.found, hasPairs ? "line" : "row")}
        </h2>
        {data.rows_found > data.found && (
          <p className="text-sm">
            {count(data.rows_found, "row")}. Both sides of a transfer are one
            line.
          </p>
        )}
        {data.found === 0 && <p>No row fits.</p>}
        <ul ref={list} aria-labelledby="rows" className="flex flex-col gap-3">
          {data.rows.map((row, index) => {
            const other = otherSideOf(row);
            /** Continue here if the row leaves the list. */
            function keepPlace() {
              place.current = index;
              setLastRow(row.id);
            }
            const entry = {
              row,
              nameOf,
              isSelected: selection.has(row.id),
              onSelect: (isSelected: boolean) => {
                setLastRow(row.id);
                setMessage("");
                select([row], isSelected);
              },
              isBusy,
              onDecide: (action: RowAction) => {
                keepPlace();
                decideAbout([row], action);
              },
              onCorrect: () => {
                void correct([row]);
              },
              onSettle: (settling: TransferToSettle) => {
                keepPlace();
                settleTransfer(settling);
              },
            };
            return other ? (
              <ReviewPairItem key={row.id} {...entry} other={other} />
            ) : (
              <ReviewRowItem
                key={row.id}
                {...entry}
                accounts={accounts ?? []}
                payees={payees ?? []}
                onAddPayee={() => {
                  void correct([row], true);
                }}
              />
            );
          })}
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
                  setLastRow(null);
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

function without(ids: ReadonlySet<string>, gone: string[]) {
  return new Set([...ids].filter((one) => !gone.includes(one)));
}
