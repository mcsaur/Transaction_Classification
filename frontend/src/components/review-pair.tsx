import { useState } from "react";

import { describePayeeOf, ReviewEntry } from "@/components/review-row";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { ReviewRow, TransferToSettle } from "@/lib/api";
import { payeeOf } from "@/lib/correction";
import { describeCategory, type RowAction } from "@/lib/review";
import { showAmount } from "@/lib/session";
import { inOrder, NOT_REMEMBERED } from "@/lib/transfers";

interface ReviewPairItemProps {
  /** The side that the program sent as the line. */
  row: ReviewRow;
  other: ReviewRow;
  nameOf: (accountId: string) => string;
  isSelected: boolean;
  onSelect: (isSelected: boolean) => void;
  isBusy: boolean;
  onDecide: (action: RowAction) => void;
  onCorrect: () => void;
  onSettle: (settling: TransferToSettle) => void;
}

/** A transfer between two own accounts as one line. Every decision is for both sides. */
export function ReviewPairItem({
  row,
  other,
  nameOf,
  onSettle,
  ...entry
}: ReviewPairItemProps) {
  const [isAsked, setIsAsked] = useState(false);
  const [from, to] = inOrder(row, other);
  const name = `${nameOf(from.account_id)} to ${nameOf(to.account_id)}`;
  const isSameDay = from.date === to.date;
  // Without a payee, the search for one says nothing that the user needs here.
  const payees = [from, to].map((one) =>
    payeeOf(one)
      ? describePayeeOf(one)
      : "No payee: a transfer between your accounts needs none.",
  );
  return (
    <ReviewEntry
      {...entry}
      row={row}
      name={name}
      amount={showAmount(to.amount, to.currency_code)}
      source={
        <div className="text-muted-foreground">
          <p>
            {isSameDay
              ? from.date
              : `Money out on ${from.date}, money in on ${to.date}`}
          </p>
          {[from, to].map((one) => (
            <p key={one.id} className="break-words">
              {nameOf(one.account_id)}: {one.original_text}
              {one.bank_category !== null &&
                `. The bank's category: ${one.bank_category}`}
            </p>
          ))}
        </div>
      }
      buttons={
        row.can_be_transfer && (
          <Button
            size="sm"
            variant="outline"
            aria-label={`Not one transfer: ${name}`}
            disabled={entry.isBusy}
            focusableWhenDisabled
            onClick={() => {
              setIsAsked(true);
            }}
          >
            Not one transfer
          </Button>
        )
      }
    >
      <ul className="flex flex-col gap-1">
        <li>
          <span className="font-medium">Transfer between your accounts.</span>{" "}
          {row.decision
            ? "You confirmed it."
            : "The amount and the date are the same, and both rows look like a transfer."}
        </li>
        <BothSides texts={payees} />
        <BothSides texts={[from, to].map(describeCategory)} />
      </ul>
      <ConfirmDialog
        open={isAsked}
        title="Are these two rows not one transfer?"
        confirm="Not one transfer"
        onConfirm={() => {
          setIsAsked(false);
          onSettle({ row_ids: [from.id, to.id], action: "separate" });
        }}
        onCancel={() => {
          setIsAsked(false);
        }}
      >
        {NOT_REMEMBERED}
      </ConfirmDialog>
    </ReviewEntry>
  );
}

/** What is the same for both sides is only there once. */
function BothSides({ texts: [from = "", to = ""] }: { texts: string[] }) {
  return from === to ? (
    <li>{from}</li>
  ) : (
    <>
      <li>Money out: {from}</li>
      <li>Money in: {to}</li>
    </>
  );
}
