import type { components } from "@/lib/contract";

export type TransactionType = components["schemas"]["TransactionType"];
type TypeReason = components["schemas"]["TypeReasonAnswer"];

/** What the page calls each type. A new type without a name does not compile. */
export const TYPE_NAMES: Record<TransactionType, string> = {
  expense: "Spending",
  fee: "Fee",
  refund: "Refund",
  income: "Income",
  transfer_candidate: "Possible transfer",
  unknown: "Unknown",
};

const SO: Record<TransactionType, string> = {
  expense: "it is spending",
  fee: "it is a fee",
  refund: "it is a refund",
  income: "it is income",
  transfer_candidate: "it may be a transfer",
  unknown: "its type is unknown",
};

const LOOKS_LIKE: Record<TransactionType, string> = {
  expense: "spending",
  fee: "a fee",
  refund: "a refund",
  income: "income",
  transfer_candidate: "a transfer",
  unknown: "something unknown",
};

const ASSUMED: Record<TransactionType, string> = {
  expense: "Assumed to be spending",
  fee: "Assumed to be a fee",
  refund: "Assumed to be a refund",
  income: "Assumed to be income",
  transfer_candidate: "Assumed to be a possible transfer",
  unknown: "The type is unknown",
};

const MOVED = { money_out: "money went out", money_in: "money came in" };

/** Says that the bank's layout finds something else than the user chose for the payee. */
export function whyOtherType(
  type: TransactionType,
  { pattern }: TypeReason,
): string {
  const what =
    pattern?.field === "bank_category"
      ? "The bank's category"
      : "The bank's text";
  return `${what} looks like ${LOOKS_LIKE[type]}.`;
}

/**
 * Says in one sentence why a row has its type (Engine Design §10), for example "The text starts
 * with "POS REFUND", so it is a refund." Never a probability.
 */
export function whyThisType(type: TransactionType, reason: TypeReason): string {
  const { pattern, direction } = reason;
  if (reason.source === "zero_amount")
    return "No money moved, so the type is unknown.";
  if (reason.source === "fallback" || !pattern)
    return `${ASSUMED[type]}, because ${direction ? MOVED[direction] : "nothing else fits"}.`;
  const what =
    pattern.field === "original_description"
      ? "The text"
      : "The bank's category";
  const test = pattern.op === "starts_with" ? "starts with" : "is";
  const moved = pattern.direction ? ` and ${MOVED[pattern.direction]}` : "";
  return `${what} ${test} "${pattern.value}"${moved}, so ${SO[type]}.`;
}
