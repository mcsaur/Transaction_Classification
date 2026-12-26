import type { Account, ReviewRow, TransferToSettle } from "@/lib/api";
import { count } from "@/lib/session";

export type Transfer = NonNullable<ReviewRow["transfer"]>;
export type TransferState = Transfer["state"];
export type OtherSide = Transfer["others"][number];

/** What the filter calls each state. A new state without a name does not compile. */
export const TRANSFER_NAMES: Record<TransferState, string> = {
  paired: "Both sides found",
  proposed: "Possible other side found",
  waiting: "Waits for its other side",
  written: "Written with one side",
  ordinary: "Other account not in this program",
};

/** Why the user should think twice before two rows become ordinary entries. */
export const NOT_REMEMBERED =
  "The program does not remember this after the files are closed. If you export the row as an ordinary entry now, and later open the files of both accounts again, it can become a transfer. Then your budget has it twice.";

/** Why money in is only written alone after a question. Money out keeps its number. */
export const NUMBER_CAN_CHANGE =
  "This is only safe if the money left the other account on the same day. Otherwise, if you open the file of that account later, the transfer gets another number, and your budget can have it twice.";

/** Says what is known about the other side of a row that is no pair. */
export function describeTransfer(
  { state, reason, others, may_be_exported, other_account_id }: Transfer,
  nameOf: (accountId: string) => string,
): string {
  switch (state) {
    case "paired":
      return "Both sides of this transfer are open.";
    case "proposed":
      return whyProposed(reason);
    case "waiting": {
      const waits = other_account_id
        ? `Waits for the file of ${nameOf(other_account_id)}, which has the other side of this transfer.`
        : "Waits for the other side of this transfer. No open file has it.";
      return may_be_exported
        ? `${waits} It is from the first days of the file, so you have probably exported it last time. If so, leave it out.`
        : waits;
    }
    case "written": {
      const name = other_account_id ? nameOf(other_account_id) : "not known";
      const written = `A transfer with only this side. The other account: ${name}.`;
      return others.length > 0
        ? `${written} Its other side may be open now.`
        : written;
    }
    case "ordinary":
      return "An ordinary entry, because you said that the other account is not in this program.";
  }
}

function whyProposed(reason: Transfer["reason"]): string {
  switch (reason) {
    case "several_ways":
      return "This may be a transfer between your accounts, but the rows fit together in several ways.";
    case "other_day":
      return "This may be a transfer between your accounts, but the other side has another date.";
    case "changeover":
      return "This is a transfer between your accounts, and only one of them is before its changeover date. If your budget has it already, leave it out. If not, choose its other side.";
    case "ask":
    case null:
      return "This may be a transfer between your accounts.";
  }
}

/** The accounts that can have the other side, except those with a possible one that is open. */
export function possibleAccounts(
  { account_id, currency_code, transfer }: ReviewRow,
  accounts: Account[],
): Account[] {
  if (transfer?.has_more) return [];
  const taken = new Set(transfer?.others.map((one) => one.account_id));
  return accounts.filter(
    (one) =>
      one.id !== account_id &&
      one.is_active &&
      one.currency_code === currency_code &&
      !taken.has(one.id),
  );
}

export function isMoneyIn({ amount }: Pick<ReviewRow, "amount">): boolean {
  return !amount.startsWith("-");
}

/** The two sides of a pair, the one that the money leaves first. */
export function inOrder(one: ReviewRow, other: ReviewRow) {
  return isMoneyIn(one) ? ([other, one] as const) : ([one, other] as const);
}

/** Says what became of the rows. */
export function whatWasSettled(
  { action, other_account_id }: TransferToSettle,
  nameOf: (accountId: string) => string,
): string {
  switch (action) {
    case "pair":
      return "Both rows are confirmed as one transfer.";
    case "separate":
      return "These two rows are not one transfer. Decide about each of them.";
    case "wait":
      return `The row waits for the file of ${nameOf(other_account_id ?? "")}.`;
    case "write":
      return "The transfer is confirmed with only this side.";
    case "ordinary":
      return "The row does not wait any more. It needs a payee and a category.";
    case "search":
      return "The program searches for the other side again.";
  }
}

/** Says how many rows wait. */
export function describeWaiting(rows: number): string {
  return `${count(rows, "row")} ${rows === 1 ? "waits" : "wait"} for the other side of a transfer. Open the files of all your accounts together, or say where the other side is.`;
}
