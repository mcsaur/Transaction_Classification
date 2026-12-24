import { useId } from "react";

import { Button } from "@/components/ui/button";
import { useAccounts } from "@/lib/accounts";
import type { ReviewRow } from "@/lib/api";
import { showSigned, withParent } from "@/lib/review";
import { showDay } from "@/lib/session";

interface EarlierPurchasesProps {
  /** The refund, or what could be one. */
  row: ReviewRow;
  purchases: ReviewRow["earlier_purchases"];
  onChoose: (categoryId: string) => void;
}

/** Earlier purchases from the payee. A click takes over the category, and confirms nothing. */
export function EarlierPurchases({
  row,
  purchases,
  onChoose,
}: EarlierPurchasesProps) {
  const id = useId();
  const { data: accounts = [] } = useAccounts();
  return (
    <div className="flex flex-col gap-2 text-sm">
      <p id={id}>
        {row.type === "refund"
          ? "Which purchase was this refund for?"
          : "If this is a refund, which purchase was it for?"}{" "}
        No confirmed or ready purchase in this account has the same amount.
      </p>
      <ul aria-labelledby={id} className="flex flex-col gap-2">
        {purchases.map((one) => {
          const account = accounts.find(({ id }) => id === one.account_id);
          const category = withParent(one.category);
          return (
            <li
              key={one.row_id}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1"
            >
              <span className="min-w-0 break-words tabular-nums">
                {showDay(one.date)}, {showSigned(one)}, {category}
                {one.account_id !== row.account_id &&
                  account &&
                  ` (${account.name})`}
              </span>
              <Button
                size="sm"
                variant="outline"
                aria-label={`Use ${category} from ${showDay(one.date)}, ${showSigned(one)}`}
                onClick={() => {
                  onChoose(one.category.id);
                }}
              >
                Use {category}
              </Button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
