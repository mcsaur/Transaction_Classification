import {
  Check,
  CheckCheck,
  CircleAlert,
  CircleHelp,
  CircleSlash,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import type { ReviewRow } from "@/lib/api";
import {
  ACTION_NAMES,
  canBeCorrected,
  canBeDecided,
  canDo,
  describeCategory,
  filledIn,
  isOtherPurchase,
  isOtherType,
  showSigned,
  STATE_NAMES,
  whyNotExported,
  type RowAction,
  type RowState,
} from "@/lib/review";
import { typeOf } from "@/lib/correction";
import { describePayee } from "@/lib/row-payees";
import { TYPE_NAMES, whyOtherType, whyThisType } from "@/lib/transaction-types";
import { cn } from "@/lib/utils";

const ACTIONS = Object.keys(ACTION_NAMES) as RowAction[];

/** The icon of each state. Color is never the only signal. */
const LOOKS: Record<RowState, { Icon: typeof Check; colors: string }> = {
  needs_review: {
    Icon: CircleAlert,
    colors: "bg-review-background text-review",
  },
  ready: { Icon: Check, colors: "bg-ready-background text-ready" },
  confirmed: { Icon: CheckCheck, colors: "bg-ready-background text-ready" },
  marked_unknown: {
    Icon: CircleHelp,
    colors: "bg-review-background text-review",
  },
  left_out: { Icon: CircleSlash, colors: "bg-accent" },
  before_changeover: { Icon: CircleSlash, colors: "bg-accent" },
};

interface ReviewRowItemProps {
  row: ReviewRow;
  accountName: string;
  isSelected: boolean;
  onSelect: (isSelected: boolean) => void;
  isBusy: boolean;
  onDecide: (action: RowAction) => void;
  onCorrect: () => void;
}

/** One transaction: what the bank wrote, what the program makes of it and why. */
export function ReviewRowItem({
  row,
  accountName,
  isSelected,
  onSelect,
  isBusy,
  onDecide,
  onCorrect,
}: ReviewRowItemProps) {
  const { decision } = row;
  const { Icon, colors } = LOOKS[row.state];
  const notExported = whyNotExported(row);
  const isOther = !decision && isOtherType(row);
  const actions = ACTIONS.filter((action) => canDo(row, action));
  return (
    <li
      className={cn(
        "flex gap-3 rounded-lg border bg-card p-4",
        isSelected && "border-primary",
      )}
    >
      {/* The scroll margin shows the whole row when the focus returns to it. */}
      {canBeDecided(row) && (
        <input
          type="checkbox"
          aria-label={`Select ${row.original_text}, ${row.date}, ${showSigned(row)}`}
          checked={isSelected}
          onChange={(event) => {
            onSelect(event.currentTarget.checked);
          }}
          className="mt-0.5 size-5 shrink-0 scroll-my-64 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
        />
      )}
      <div className="flex min-w-0 grow flex-col gap-2 text-sm">
        <div className="flex items-start justify-between gap-4">
          <p className="min-w-0 text-base font-medium break-words">
            {row.original_text}
          </p>
          <p className="text-base font-medium whitespace-nowrap tabular-nums">
            {showSigned(row)}
          </p>
        </div>
        <p className="text-muted-foreground">
          {row.date}, {accountName}. Cleaned up: {row.cleaned_text}
          {row.bank_category !== null &&
            `. The bank's category: ${row.bank_category}`}
        </p>
        <p>
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 font-medium",
              colors,
            )}
          >
            <Icon aria-hidden className="size-4" />
            {STATE_NAMES[row.state]}
          </span>
        </p>
        {notExported && <p className="font-medium">{notExported}</p>}
        {row.returned_because && (
          <p className="font-medium">
            {row.returned_because === "payee_deleted"
              ? "Back in review, because its payee was deleted."
              : "Back in review, because its category was deleted."}
          </p>
        )}
        <ul className="flex flex-col gap-1">
          <li>
            <span className="font-medium">
              {isOther
                ? `Your choice: ${TYPE_NAMES[typeOf(row)].toLowerCase()}.`
                : `${TYPE_NAMES[typeOf(row)]}.`}
            </span>{" "}
            {whyType(row, isOther)}
          </li>
          <li>
            {decision
              ? decision.payee
                ? `Payee: ${decision.payee.name}${decision.payee.id === null ? " (only for this row)" : ""}.`
                : "No payee: a transfer between your accounts needs none."
              : row.payee && describePayee(row.payee)}
            {row.asks_each_time && " You are asked about this payee each time."}
          </li>
          <li>{describeCategory(row)}</li>
        </ul>
        {actions.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {actions.map((action) => (
              <Button
                key={action}
                size="sm"
                variant={action === "confirm" ? "default" : "outline"}
                aria-label={`${ACTION_NAMES[action]}: ${row.original_text}`}
                disabled={isBusy}
                focusableWhenDisabled
                onClick={() => {
                  onDecide(action);
                }}
              >
                {ACTION_NAMES[action]}
              </Button>
            ))}
            {canBeCorrected(row) && (
              <Button
                size="sm"
                variant="outline"
                aria-label={`Correct: ${row.original_text}`}
                disabled={isBusy}
                focusableWhenDisabled
                onClick={onCorrect}
              >
                Correct
              </Button>
            )}
          </div>
        )}
      </div>
    </li>
  );
}

function whyType(row: ReviewRow, isOther: boolean): string {
  if (row.decision) return "You confirmed it.";
  if (isOther) return whyOtherType(row.type, row.type_reason);
  // The type that the bank gave a refund is the reason, whatever the user chose for the payee.
  const isFound = typeOf(row) === row.type && row.type === "refund";
  return filledIn(row) && !(isFound && isOtherPurchase(row))
    ? "You chose it for this payee."
    : whyThisType(row.type, row.type_reason);
}
