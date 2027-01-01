import { useId, type ReactNode, type Ref, type RefObject } from "react";

import { Button } from "@/components/ui/button";
import { ButtonWithHint } from "@/components/ui/tooltip";
import type { FoundRows, ReviewRow } from "@/lib/api";
import { useSpaceForBar } from "@/lib/keep-visible";
import {
  ACTION_NAMES,
  canBeCorrected,
  canBeDecided,
  canDo,
  describeSelection,
  isOtherPurchase,
  isOtherType,
  needsOwnLook,
  STATE_NAMES,
  type RowAction,
  type RowState,
} from "@/lib/review";
import type { Group } from "@/lib/review-filter";
import { count } from "@/lib/session";
import { cn } from "@/lib/utils";

/** A message up to this length fits beside the buttons. A longer one gets its own line. */
const SHORT = 60;

interface ReviewBarProps {
  ref: RefObject<HTMLDivElement | null>;
  /** To set the focus if no row is left. */
  groups: Ref<HTMLDivElement>;
  found: FoundRows;
  group: Group;
  onChooseGroup: (group: Group) => void;
  selected: ReviewRow[];
  /** How many rows of the bank these are. A transfer has two. */
  size: (rows: ReviewRow[]) => number;
  isBusy: boolean;
  onSelect: (rows: ReviewRow[], isSelected: boolean) => void;
  onDecide: (action: RowAction) => void;
  onCorrect: () => void;
  onUndo: () => void;
  /** What the last action did. */
  message: string;
  /** Errors and questions after an action. */
  children: ReactNode;
}

/**
 * The groups of rows, and what can be done with the selected ones. It stays at the top of the
 * window while the rows scroll, if the window is wide and high enough. Long explanations are below
 * it and scroll away.
 */
export function ReviewBar({
  ref,
  groups,
  found,
  group,
  onChooseGroup,
  selected,
  size,
  isBusy,
  onSelect,
  onDecide,
  onCorrect,
  onUndo,
  message,
  children,
}: ReviewBarProps) {
  const id = useId();
  useSpaceForBar(ref, "top", "main");
  const possible = found.rows.filter(canBeDecided);
  const toSelect = possible.filter((row) => !needsOwnLook(row));
  const others = possible.filter(isOtherType).length;
  const differ = possible.filter(isOtherPurchase).length;
  const asked = possible.length - toSelect.length - others - differ;

  const all = size(selected);
  const missing = {
    confirm: size(selected.filter((row) => !canDo(row, "confirm"))),
    leftOut: size(selected.filter((row) => row.state === "left_out")),
    unknown: size(selected.filter((row) => row.state === "marked_unknown")),
  };
  const notes: [string, string | false][] = [
    [
      "confirm",
      missing.confirm > 0 &&
        `${count(missing.confirm, "selected row")} cannot be confirmed: something is missing, it waits for the other side of a transfer, or it is ready or decided already.`,
    ],
    [
      "left-out",
      missing.leftOut > 0 &&
        `${count(missing.leftOut, "selected row")} ${missing.leftOut === 1 ? "is" : "are"} left out already. Put ${missing.leftOut === 1 ? "it" : "them"} back first to correct or mark ${missing.leftOut === 1 ? "it" : "them"}.`,
    ],
    [
      "unknown",
      missing.unknown > 0 &&
        `${count(missing.unknown, "selected row")} ${missing.unknown === 1 ? "is" : "are"} marked as unknown already.`,
    ],
    [
      "others",
      others > 0 &&
        `${count(others, "row")} with another type than you chose for the payee. "Select all" leaves ${others === 1 ? "it" : "them"} out.`,
    ],
    [
      "differ",
      differ > 0 &&
        `${count(differ, "refund")} of a purchase with another category than your choice or rule gives. "Select all" leaves ${differ === 1 ? "it" : "them"} out.`,
    ],
    [
      "asked",
      asked > 0 &&
        `${count(asked, "row")} with a payee that you are asked about each time. "Select all" leaves ${asked === 1 ? "it" : "them"} out.`,
    ],
  ];
  /** Connects the explanations with what they are about, for screen readers. */
  function explainedBy(...names: string[]) {
    const ids = notes
      .filter(([name, text]) => names.includes(name) && text !== false)
      .map(([name]) => `${id}-${name}`);
    return ids.length > 0 ? ids.join(" ") : undefined;
  }
  const NOTES_OF: Record<RowAction, string[]> = {
    confirm: ["confirm"],
    unknown: ["left-out", "unknown"],
    leave_out: ["left-out"],
    put_back: [],
  };

  const HINTS: Record<RowAction, string | null> = {
    confirm: null,
    unknown: "For rows you can't decide about yet.",
    leave_out: "These rows are not exported. You can put them back.",
    put_back: null,
  };

  const actions = (Object.keys(ACTION_NAMES) as RowAction[]).filter(
    (action) =>
      action !== "put_back" || selected.some((row) => canDo(row, action)),
  );
  const correctable = size(selected.filter(canBeCorrected));
  return (
    <>
      <div
        ref={ref}
        className="flex flex-col gap-2 border-b bg-background py-2 [@media(min-width:64rem)_and_(min-height:37.5rem)]:sticky [@media(min-width:64rem)_and_(min-height:37.5rem)]:top-0 [@media(min-width:64rem)_and_(min-height:37.5rem)]:z-10"
      >
        <Groups
          ref={groups}
          found={found}
          current={group}
          onChoose={onChooseGroup}
        />
        <div
          role="group"
          aria-label="Selected rows"
          className="flex flex-wrap items-center gap-2"
        >
          <label className="mr-2 flex h-9 items-center gap-2 text-sm font-medium">
            <input
              type="checkbox"
              aria-label="Select all on this page"
              aria-describedby={explainedBy("others", "differ", "asked")}
              checked={
                toSelect.length > 0 &&
                toSelect.every((row) => selected.includes(row))
              }
              disabled={toSelect.length === 0}
              onChange={(event) => {
                const isSelected = event.currentTarget.checked;
                onSelect(isSelected ? toSelect : found.rows, isSelected);
              }}
              className="size-5 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
            />
            Select all
          </label>
          <div
            className={cn(
              // Two short lines are as high as a button.
              "min-w-0 text-sm leading-tight",
              message.length > SHORT
                ? "order-last basis-full"
                : "flex-1 basis-32",
            )}
          >
            <p role="status" className="max-w-none font-medium">
              {message}
            </p>
            {(message === "" || selected.length > 0) && (
              <p>{describeSelection(all, missing)}</p>
            )}
          </div>
          {actions.map((action) => {
            const concerned = size(
              selected.filter((row) => canDo(row, action)),
            );
            return (
              <ButtonWithHint
                key={action}
                hint={HINTS[action]}
                size="sm"
                variant={action === "confirm" ? "default" : "outline"}
                disabled={isBusy || concerned === 0}
                focusableWhenDisabled
                aria-describedby={explainedBy(...NOTES_OF[action])}
                onClick={() => {
                  onDecide(action);
                }}
              >
                {ACTION_NAMES[action]}
                {concerned > 0 && ` (${concerned.toLocaleString("en")})`}
              </ButtonWithHint>
            );
          })}
          <Button
            size="sm"
            variant="outline"
            disabled={isBusy || correctable === 0}
            focusableWhenDisabled
            aria-describedby={explainedBy("left-out")}
            onClick={onCorrect}
          >
            Correct
            {correctable > 0 && ` (${correctable.toLocaleString("en")})`}
          </Button>
          <ButtonWithHint
            hint="Takes back your last step, also if it was about several rows."
            size="sm"
            variant="outline"
            disabled={isBusy || found.undo_steps === 0}
            focusableWhenDisabled
            onClick={onUndo}
          >
            Undo
          </ButtonWithHint>
        </div>
        {children}
      </div>
      {notes.map(
        ([name, text]) =>
          text !== false && (
            <p key={name} id={`${id}-${name}`} className="text-sm">
              {text}
            </p>
          ),
      )}
    </>
  );
}

interface GroupsProps {
  ref: Ref<HTMLDivElement>;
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
    ["ready", STATE_NAMES.ready, rowsIn("ready")],
    ["confirmed", STATE_NAMES.confirmed, rowsIn("confirmed") - late],
    // Short names, so that all groups fit on one line.
    ["not_exported", "Confirmed, not exported", late],
    ["marked_unknown", STATE_NAMES.marked_unknown, rowsIn("marked_unknown")],
    ["left_out", STATE_NAMES.left_out, rowsIn("left_out")],
    ["before_changeover", "Before changeover", rowsIn("before_changeover")],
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
              "px-2.5",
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
