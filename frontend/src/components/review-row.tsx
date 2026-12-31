import {
  Check,
  CheckCheck,
  CircleAlert,
  CircleHelp,
  CircleSlash,
} from "lucide-react";

import type { ReactNode } from "react";

import { LookUp } from "@/components/look-up";
import { TransferSide } from "@/components/transfer-side";
import { Button } from "@/components/ui/button";
import type { Account, Payee, ReviewRow, TransferToSettle } from "@/lib/api";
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
import { newNameOf, suggestedPayee, typeOf } from "@/lib/correction";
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

interface EntryProps {
  row: ReviewRow;
  /** What the checkbox and the buttons call it. */
  name: string;
  amount: string;
  isSelected: boolean;
  onSelect: (isSelected: boolean) => void;
  isBusy: boolean;
  onDecide: (action: RowAction) => void;
  onCorrect: () => void;
  /** The dates and what the bank wrote. */
  source: ReactNode;
  /** What the program makes of it, and why. */
  children: ReactNode;
  /** More buttons. */
  buttons?: ReactNode;
}

/** One line of the review: a row, or a transfer with both sides. */
export function ReviewEntry({
  row,
  name,
  amount,
  isSelected,
  onSelect,
  isBusy,
  onDecide,
  onCorrect,
  source,
  children,
  buttons,
}: EntryProps) {
  const { Icon, colors } = LOOKS[row.state];
  const notExported = whyNotExported(row);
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
          aria-label={`Select ${name}, ${row.date}, ${amount}`}
          checked={isSelected}
          onChange={(event) => {
            onSelect(event.currentTarget.checked);
          }}
          className="mt-0.5 size-5 shrink-0 scroll-mb-64 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
        />
      )}
      <div className="flex min-w-0 grow flex-col gap-2 text-sm">
        <div className="flex items-start justify-between gap-4">
          <p className="min-w-0 text-base font-medium break-words">{name}</p>
          <p className="text-base font-medium whitespace-nowrap tabular-nums">
            {amount}
          </p>
        </div>
        {source}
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
        {children}
        {(actions.length > 0 || buttons) && (
          <div className="flex flex-wrap gap-2 empty:hidden">
            {actions.map((action) => (
              <Button
                key={action}
                size="sm"
                variant={action === "confirm" ? "default" : "outline"}
                aria-label={`${ACTION_NAMES[action]}: ${name}`}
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
                aria-label={`Correct: ${name}`}
                disabled={isBusy}
                focusableWhenDisabled
                onClick={onCorrect}
              >
                Correct
              </Button>
            )}
            {buttons}
          </div>
        )}
      </div>
    </li>
  );
}

interface ReviewRowItemProps {
  row: ReviewRow;
  accounts: Account[];
  payees: Payee[];
  nameOf: (accountId: string) => string;
  onSettle: (settling: TransferToSettle) => void;
  isSelected: boolean;
  onSelect: (isSelected: boolean) => void;
  isBusy: boolean;
  onDecide: (action: RowAction) => void;
  onCorrect: () => void;
  /** Opens the same form for a new payee. */
  onAddPayee: () => void;
}

/** One transaction: what the bank wrote, what the program makes of it and why. */
export function ReviewRowItem({
  row,
  accounts,
  payees,
  nameOf,
  onSettle,
  onAddPayee,
  ...entry
}: ReviewRowItemProps) {
  const isOther = !row.decision && isOtherType(row);
  const saved = suggestedPayee([row], payees);
  const isOffered =
    canBeCorrected(row) &&
    row.payee?.reason === "no_match" &&
    !row.decision &&
    row.type !== "transfer_candidate"; // it may need no payee
  const offer = saved ? `Use ${saved.name}` : `Add ${newNameOf([row])}`;
  return (
    <ReviewEntry
      {...entry}
      row={row}
      name={row.original_text}
      amount={showSigned(row)}
      source={
        <p className="text-muted-foreground">
          {row.date}, {nameOf(row.account_id)}. Cleaned up: {row.cleaned_text}
          {row.bank_category !== null &&
            `. The bank's category: ${row.bank_category}`}
        </p>
      }
      buttons={
        <>
          {isOffered && (
            <Button
              size="sm"
              variant="outline"
              className="h-auto min-h-9 max-w-full py-1 text-left break-words whitespace-normal"
              aria-label={`${offer}: ${row.original_text}`}
              disabled={entry.isBusy}
              focusableWhenDisabled
              onClick={onAddPayee}
            >
              {offer}
            </Button>
          )}
          <LookUp rows={[row]} payees={payees} name={row.original_text} />
        </>
      }
    >
      <ul className="flex flex-col gap-1">
        <li>
          <span className="font-medium">
            {isOther
              ? `Your choice: ${TYPE_NAMES[typeOf(row)].toLowerCase()}.`
              : `${TYPE_NAMES[typeOf(row)]}.`}
          </span>{" "}
          {whyType(row, isOther)}
        </li>
        <li>{describePayeeOf(row, saved)}</li>
        <li>{describeCategory(row)}</li>
      </ul>
      <TransferSide
        row={row}
        accounts={accounts}
        nameOf={nameOf}
        isBusy={entry.isBusy}
        onSettle={onSettle}
      />
    </ReviewEntry>
  );
}

/** Says which payee a row has or could have, and why. */
export function describePayeeOf(
  row: ReviewRow,
  /** The saved payee that has the name of the row, although no text fits. */
  saved: Payee | null = null,
): string {
  const { decision, payee, suggested_payee: called } = row;
  const asked = row.asks_each_time
    ? " You are asked about this payee each time."
    : "";
  if (!decision && payee?.reason === "no_match") {
    const ofBank = called === null ? "" : ` The bank calls it ${called}.`;
    const known = saved ? ` Your payee ${saved.name} has this name.` : "";
    return `${describePayee(payee)}${ofBank}${known}${asked}`;
  }
  if (!decision) return `${payee ? describePayee(payee) : ""}${asked}`;
  if (!decision.payee)
    return "No payee: a transfer between your accounts needs none.";
  const { id, name } = decision.payee;
  return `Payee: ${name}${id === null ? " (only for this row)" : ""}.${asked}`;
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
