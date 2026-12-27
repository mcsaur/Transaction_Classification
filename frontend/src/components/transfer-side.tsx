import { useState } from "react";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { Account, ReviewRow, TransferToSettle } from "@/lib/api";
import {
  describeTransfer,
  isMoneyIn,
  NOT_REMEMBERED,
  NUMBER_CAN_CHANGE,
  possibleAccounts,
} from "@/lib/transfers";

interface TransferSideProps {
  row: ReviewRow;
  accounts: Account[];
  nameOf: (accountId: string) => string;
  isBusy: boolean;
  onSettle: (settling: TransferToSettle) => void;
}

/** Says what is known about the other side of a row, and lets the user say what it is. */
export function TransferSide({
  row,
  accounts,
  nameOf,
  isBusy,
  onSettle,
}: TransferSideProps) {
  const { transfer } = row;
  // A row that was confirmed as something else needs no question about it.
  if (!transfer && (!row.can_be_transfer || row.decision)) return null;
  const isSaid =
    transfer !== null &&
    (["written", "ordinary"].includes(transfer.state) ||
      transfer.other_account_id !== null);
  const mayAsk =
    row.can_be_transfer &&
    !row.is_before_changeover &&
    !["written", "ordinary"].includes(transfer?.state ?? "");
  return (
    <div className="flex flex-col items-start gap-2 rounded-md border p-3">
      {transfer && (
        <p className="font-medium">{describeTransfer(transfer, nameOf)}</p>
      )}
      {transfer && transfer.others.length > 0 && (
        <ul
          aria-label="Possible other sides"
          className="flex w-full flex-col gap-2"
        >
          {transfer.others.map((other) => (
            <li key={other.row_id} className="flex flex-col items-start gap-2">
              <p className="max-w-full break-words">
                {other.date}, {nameOf(other.account_id)}: {other.original_text}
              </p>
              <div className="flex flex-wrap gap-2">
                {(
                  [
                    ["pair", "This is the other side"],
                    ["separate", "Not this one"],
                  ] as const
                ).map(([action, name]) => (
                  <Button
                    key={action}
                    size="sm"
                    variant="outline"
                    aria-label={`${name}: ${other.original_text}, ${other.date}`}
                    disabled={isBusy}
                    focusableWhenDisabled
                    onClick={() => {
                      onSettle({ row_ids: [row.id, other.row_id], action });
                    }}
                  >
                    {name}
                  </Button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
      {transfer?.has_more && (
        <p>More rows are possible. Only the nearest days are shown.</p>
      )}
      {mayAsk && (
        <OtherAccount
          // Another account that the user named is the new start.
          key={transfer?.other_account_id}
          row={row}
          accounts={possibleAccounts(row, accounts)}
          isBusy={isBusy}
          onSettle={onSettle}
        />
      )}
      {isSaid && row.can_be_transfer && (
        <Button
          size="sm"
          variant="outline"
          aria-label={`Search again: ${row.original_text}`}
          disabled={isBusy}
          focusableWhenDisabled
          onClick={() => {
            onSettle({ row_ids: [row.id], action: "search" });
          }}
        >
          Search again
        </Button>
      )}
    </div>
  );
}

interface OtherAccountProps {
  row: ReviewRow;
  accounts: Account[];
  isBusy: boolean;
  onSettle: (settling: TransferToSettle) => void;
}

/** Where the other side is, if it is in no open file. */
function OtherAccount({ row, accounts, isBusy, onSettle }: OtherAccountProps) {
  const [accountId, setAccountId] = useState(
    row.transfer?.other_account_id ?? "",
  );
  const [question, setQuestion] = useState<"write" | "ordinary" | null>(null);
  const chosen = accounts.find((one) => one.id === accountId);

  function settle(action: "wait" | "write" | "ordinary") {
    setQuestion(null);
    onSettle({
      row_ids: [row.id],
      action,
      ...(action !== "ordinary" && chosen && { other_account_id: chosen.id }),
    });
  }

  const label = row.transfer
    ? "Say where the other side is"
    : "Is this a transfer between your accounts?";
  return (
    <details className="w-full">
      <summary
        aria-label={`${label}: ${row.original_text}`}
        className="w-fit cursor-pointer rounded-md py-1 font-medium text-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
      >
        {label}
      </summary>
      <div className="flex flex-col items-start gap-3 pt-2">
        {accounts.length > 0 && (
          <>
            <div className="w-full max-w-sm">
              <Field
                label="The other account"
                hint={
                  chosen && !chosen.is_imported
                    ? "This account has no bank files, so the transfer is written with this side."
                    : undefined
                }
                error={undefined}
              >
                {(input) => (
                  <select
                    {...input}
                    value={chosen ? accountId : ""}
                    onChange={(event) => {
                      setAccountId(event.target.value);
                    }}
                  >
                    <option value="">Choose</option>
                    {accounts.map((one) => (
                      <option key={one.id} value={one.id}>
                        {one.name}
                      </option>
                    ))}
                  </select>
                )}
              </Field>
            </div>
            <div className="flex flex-wrap gap-2">
              {chosen?.is_imported !== false && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={
                    isBusy ||
                    !chosen ||
                    chosen.id === row.transfer?.other_account_id
                  }
                  focusableWhenDisabled
                  onClick={() => {
                    settle("wait");
                  }}
                >
                  Wait for its file
                </Button>
              )}
              <Button
                size="sm"
                variant="outline"
                disabled={isBusy || !chosen}
                focusableWhenDisabled
                onClick={() => {
                  // Without bank files, nothing can come later.
                  if (isMoneyIn(row) && chosen?.is_imported)
                    setQuestion("write");
                  else settle("write");
                }}
              >
                Confirm with only this side
              </Button>
            </div>
          </>
        )}
        <Button
          size="sm"
          variant="outline"
          className="h-auto min-h-9 max-w-full py-1 text-left whitespace-normal"
          disabled={isBusy}
          focusableWhenDisabled
          onClick={() => {
            setQuestion("ordinary");
          }}
        >
          The other account is not in this program
        </Button>
      </div>
      <ConfirmDialog
        open={question === "write"}
        title="Confirm with only this side?"
        confirm="Confirm with only this side"
        onConfirm={() => {
          settle("write");
        }}
        onCancel={() => {
          setQuestion(null);
        }}
      >
        {NUMBER_CAN_CHANGE}
      </ConfirmDialog>
      <ConfirmDialog
        open={question === "ordinary"}
        title="Make this an ordinary entry?"
        confirm="Make it an ordinary entry"
        onConfirm={() => {
          settle("ordinary");
        }}
        onCancel={() => {
          setQuestion(null);
        }}
      >
        {NOT_REMEMBERED}
      </ConfirmDialog>
    </details>
  );
}
