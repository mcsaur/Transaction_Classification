import type { Account, Category, Decision, Payee, ReviewRow } from "@/lib/api";
import {
  categoryOf,
  KEEP,
  payeeOf,
  typeOf,
  type CorrectionValues,
} from "@/lib/correction";
import { count } from "@/lib/session";
import type { TransactionType } from "@/lib/transaction-types";
import {
  describeTransfer,
  isMoneyIn,
  NOT_REMEMBERED,
  NUMBER_CAN_CHANGE,
  possibleAccounts,
} from "@/lib/transfers";

/** What the form contains about the other side of a possible transfer. */
export interface OtherSideValues {
  /** ELSEWHERE, the id of an account, or "" as long as the user has not said it. */
  other_side: string;
}

/** The other account is not in this program. */
export const ELSEWHERE = "elsewhere";

/** Money for friends and cash have no other side in an account (Export Design §4). */
const NOT_BETWEEN_ACCOUNTS = ["transfer.friends", "transfer.cash"];

/** What the form has to ask before the rows can be confirmed as transfers. */
export type OtherSideQuestion =
  | { accounts: Account[] }
  /** Why one answer is not possible here. */
  | { problem: string };

/** The rows that stay possible transfers between own accounts with these values. */
function transfersOf(
  rows: ReviewRow[],
  { payee, category }: CorrectionValues,
  /** The types that the rows get. Empty as long as something is missing. */
  types: TransactionType[],
  categories: Category[],
  payees: Payee[],
): ReviewRow[] {
  return rows.filter((row, index) => {
    if (types[index] !== "transfer_candidate") return false;
    const categoryId = category === KEEP ? categoryOf(row)?.id : category;
    const key = categories.find((one) => one.id === categoryId)?.template_key;
    if (key && NOT_BETWEEN_ACCOUNTS.includes(key)) return false;
    const payeeId = payee === KEEP ? payeeOf(row)?.id : payee;
    return payees.find((one) => one.id === payeeId)?.kind !== "cash";
  });
}

/** Returns what to ask about the other side, or null if no row waits for an answer. */
export function questionFor(
  rows: ReviewRow[],
  values: CorrectionValues,
  types: TransactionType[],
  categories: Category[],
  payees: Payee[],
  accounts: Account[],
): OtherSideQuestion | null {
  const waiting = transfersOf(rows, values, types, categories, payees).filter(
    (row) => row.transfer?.must_be_settled,
  );
  if (waiting.length === 0) return null;
  if (waiting.length < rows.length)
    return {
      problem: `Only ${count(waiting.length, "row")} of ${rows.length.toLocaleString("en")} ${waiting.length === 1 ? "waits" : "wait"} for the other side of a transfer, so one answer cannot be for all of them. Correct the others separately.`,
    };
  const isOpen = waiting.some(
    ({ transfer }) =>
      transfer && (transfer.others.length > 0 || transfer.has_more),
  );
  if (isOpen)
    return {
      problem: `${rows.length === 1 ? "The other side of this transfer" : "The other side of some of these transfers"} may be in your open files. Cancel, and compare the rows in the list.`,
    };
  return {
    accounts: accounts.filter((one) =>
      rows.every((row) => possibleAccounts(row, [one]).length > 0),
    ),
  };
}

/** Whether a category can lead to the question. Only as long as one is missing. */
export function mayBeAsked(
  rows: ReviewRow[],
  values: CorrectionValues,
  categories: Category[],
  payees: Payee[],
): boolean {
  const types = rows.map((row) =>
    values.type === KEEP ? typeOf(row) : values.type,
  );
  return transfersOf(rows, values, types, categories, payees).some(
    (row) => row.transfer?.must_be_settled,
  );
}

/** Whether later rows like these are asked about again, also with an "always" choice. */
export function isAskedAgain(
  rows: ReviewRow[],
  values: CorrectionValues,
  types: TransactionType[],
  categories: Category[],
  payees: Payee[],
): boolean {
  return transfersOf(rows, values, types, categories, payees).some(
    ({ transfer, type_reason }) =>
      transfer &&
      // What the user already said in the list was asked too.
      (transfer.must_be_settled ||
        ["written", "ordinary"].includes(transfer.state)) &&
      // Payments to people never wait.
      !type_reason.pattern?.ask_each_time,
  );
}

/** Says why the program asks. */
export function whyAsked(
  rows: ReviewRow[],
  nameOf: (accountId: string) => string,
): string {
  const [first] = rows;
  if (rows.length === 1 && first?.transfer)
    return describeTransfer(first.transfer, nameOf);
  const start =
    "These rows wait for the other sides of transfers. No open file has them.";
  return rows.some((row) => row.transfer?.may_be_exported)
    ? `${start} Some are from the first days of a file, so you have probably exported them last time. If so, leave them out.`
    : start;
}

/** What the user should know about the answer before saving, or undefined. */
export function warningFor(
  otherSide: string,
  rows: ReviewRow[],
  accounts: Account[],
): string | undefined {
  if (otherSide === ELSEWHERE) return NOT_REMEMBERED;
  const account = accounts.find((one) => one.id === otherSide);
  // Without bank files, nothing can come later.
  return account?.is_imported && rows.some(isMoneyIn)
    ? NUMBER_CAN_CHANGE
    : undefined;
}

/** What the program is told about the other side. */
export function asOtherSide(
  otherSide: string,
): NonNullable<Decision["other_side"]> {
  return otherSide === ELSEWHERE
    ? { action: "ordinary" }
    : { action: "write", other_account_id: otherSide };
}
