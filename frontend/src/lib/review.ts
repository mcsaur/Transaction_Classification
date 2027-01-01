import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useState } from "react";

import {
  ApiError,
  decideRows,
  findRows,
  type Account,
  settleTransfers,
  undoChoice,
  undoDecision,
  type Decision,
  type ReviewRow,
  type RowsToFind,
  type TransferToSettle,
  type UndoneChoice,
} from "@/lib/api";
import { quoted } from "@/lib/problems";
import { count, showAmount, showDay } from "@/lib/session";
import { TYPE_NAMES } from "@/lib/transaction-types";

export type RowState = ReviewRow["state"];
/** The decisions that need no values. */
export type RowAction = Exclude<Decision["action"], "correct">;

/** How many rows the page shows at once. */
export const PAGE_SIZE = 100;
/** How many rows the program sends at once. */
export const MOST_ROWS = 200;
const TYPING_PAUSE_MS = 300;

/** What the page calls each state. A new state without a name does not compile. */
export const STATE_NAMES: Record<RowState, string> = {
  needs_review: "Needs review",
  ready: "Ready",
  confirmed: "Confirmed",
  marked_unknown: "Marked as unknown",
  left_out: "Left out",
  before_changeover: "Before the changeover date",
};

export const ACTION_NAMES: Record<RowAction, string> = {
  confirm: "Confirm",
  unknown: "Mark as unknown",
  leave_out: "Leave out",
  put_back: "Put back",
};

const DONE: Record<RowAction, string> = {
  confirm: "confirmed",
  unknown: "marked as unknown",
  leave_out: "left out",
  put_back: "put back",
};

/**
 * Returns the open rows that the filter describes. Until they are there, the ones before stay.
 * The browser forgets them as soon as they are not shown, so an old state never comes back.
 */
export function useRows(wanted: RowsToFind) {
  return useQuery({
    queryKey: ["rows", wanted],
    queryFn: ({ signal }) => findRows(wanted, signal),
    placeholderData: keepPreviousData,
    gcTime: 0,
  });
}

/**
 * Loads the open rows again after a setting was changed, because decisions need their new
 * revision. Says whether all of them were loaded.
 */
export function useLoadRowsAgain() {
  const client = useQueryClient();
  return async () => {
    try {
      await client.invalidateQueries(
        { queryKey: ["rows"] },
        { throwOnError: true },
      );
      return true;
    } catch {
      return false;
    }
  };
}

/**
 * Counts the open rows of an account that another changeover date takes out of the export:
 * those from its date so far, if it has one, to the day before the new one. An earlier date
 * takes out none.
 */
export function useRowsTakenOut(
  { id, changeover_date: before }: Account,
  day: string,
): number {
  const wanted: RowsToFind = {
    account_id: id,
    ...(before !== null && { first_date: before }),
    last_date: dayBefore(day),
    limit: 1,
  };
  const { data } = useQuery({
    queryKey: ["rows", "taken-out", wanted],
    queryFn: ({ signal }) => findRows(wanted, signal),
    enabled: before === null || before < day,
    gcTime: 0,
  });
  return data?.found ?? 0;
}

/** Returns the day before, for example "2026-11-30" for "2026-12-01". */
function dayBefore(day: string): string {
  const date = new Date(day); // midnight in UTC, so no change of the clock matters
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
}

/**
 * Finds a row in a list, or the one that follows if it is not in the list any more.
 * Null: its file was closed, or the program does not answer.
 */
export async function findFrom(wanted: RowsToFind, rowId: string) {
  try {
    const answer = await findRows({ ...wanted, from_row_id: rowId, limit: 1 });
    return {
      /** Null: no other row follows. */
      row: answer.rows[0] ?? null,
      /** The row, and the other side if it is a transfer. */
      rows: [...answer.rows, ...answer.other_sides],
      number: answer.offset + 1,
      all: answer.found,
      revision: answer.revision,
    };
  } catch {
    return null;
  }
}

/** Finds the part of the list that shows a row. Without a row, it is the end of the list. */
export async function placeOf(wanted: RowsToFind, rowId: string) {
  const place = await findFrom(wanted, rowId);
  if (!place) return null;
  const { row, number } = place;
  return {
    offset: Math.floor((number - 1) / PAGE_SIZE) * PAGE_SIZE,
    rowId: row?.id ?? null,
  };
}

/** Says why "Save and next" opens no other row. */
export function whyNoNext(waiting: number | null): string {
  if (waiting === null) return "The next row could not be opened.";
  if (waiting === 0) return "No other row of this list needs review.";
  return `That was the last row of this list. ${count(waiting, "row")} before it still ${waiting === 1 ? "needs" : "need"} review.`;
}

export function useDecide() {
  return useRowChange(
    ({ decision, revision }: { decision: Decision; revision: number }) =>
      decideRows(decision, revision),
    ({ decision }) =>
      decision.remember
        ? ["payees", "payee-defaults", "names-without-payee"]
        : [],
  );
}

export function useSettle() {
  return useRowChange(
    ({
      settling,
      revision,
    }: {
      settling: TransferToSettle;
      revision: number;
    }) => settleTransfers(settling, revision),
  );
}

export function useUndo() {
  return useRowChange(undoDecision);
}

export function useUndoChoice() {
  return useRowChange(undoChoice, () => ["payees", "payee-defaults"]);
}

/**
 * Asks for the rows again after each change, also a refused one. The change is only finished when
 * they are there, so the user never decides about an old state. It is never sent again by itself.
 */
function useRowChange<What, Answer>(
  change: (what: What) => Promise<Answer>,
  alsoChanged: (what: What) => string[] = () => [],
) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSettled: (_, error, what) => {
      // After a refusal, another tab may have changed what the user can choose from.
      const changed = error
        ? ["rows", "payees", "categories", "payee-defaults"]
        : ["rows", ...alsoChanged(what)];
      return Promise.all(
        changed.map((name) => client.invalidateQueries({ queryKey: [name] })),
      );
    },
  });
}

/** Returns a text shortly after the last key, so that not every key asks the program. */
export function useTyped(text: string): string {
  const [typed, setTyped] = useState(text);
  useEffect(() => {
    const timer = setTimeout(() => {
      setTyped(text);
    }, TYPING_PAUSE_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [text]);
  return typed;
}

/** Whether the program would accept this decision about the row. */
export function canDo(row: ReviewRow, action: RowAction): boolean {
  switch (action) {
    case "confirm":
      return row.can_be_confirmed;
    case "put_back":
      return row.state === "left_out";
    case "unknown":
      return ["needs_review", "ready", "confirmed"].includes(row.state);
    case "leave_out":
      return canBeDecided(row) && row.state !== "left_out";
  }
}

/** Whether the row and its other side in another own account are one transfer. */
export function isPaired({ transfer }: ReviewRow): boolean {
  return transfer?.state === "paired";
}

/** Whether these rows are the two sides of one transfer. */
export function isOnePair(rows: ReviewRow[]): boolean {
  const [first, second] = rows;
  return (
    rows.length === 2 &&
    first !== undefined &&
    isPaired(first) &&
    first.transfer?.others[0]?.row_id === second?.id
  );
}

/** Whether the user can decide anything about the row. */
export function canBeDecided(row: ReviewRow): boolean {
  return row.state !== "before_changeover";
}

/** Whether the user can choose payee, category and type. A row that is left out comes back first. */
export function canBeCorrected(row: ReviewRow): boolean {
  return canDo(row, "leave_out");
}

/** Says why a row is not exported because of its date, or null. */
export function whyNotExported(row: ReviewRow): string | null {
  return row.is_before_changeover
    ? "Won't be exported: before the changeover date"
    : null;
}

/** The "always" choice that filled in the row, or null. An archived category does nothing. */
export function filledIn({ choice }: ReviewRow) {
  return choice?.effect === "archived" ? null : choice;
}

/** The type that the choice gives the row. If a purchase is stronger, the row is a refund. */
export function filledInType(row: ReviewRow) {
  return isOtherPurchase(row) ? "refund" : filledIn(row)?.type;
}

/** Whether "Select all" leaves the row out. The user can still select it. */
export function needsOwnLook(row: ReviewRow): boolean {
  return row.asks_each_time || isOtherType(row) || isOtherPurchase(row);
}

/** Whether the bank's layout says that the row is something else than the user chose. */
export function isOtherType({ choice }: ReviewRow): boolean {
  return choice?.effect === "other_type";
}

/** Whether the row pays back a purchase with another category than the choice or rule gives. */
export function isOtherPurchase({ choice, rule }: ReviewRow): boolean {
  return [choice?.effect, rule?.effect].includes("other_purchase");
}

/** Says which rules decided about the category, and what they gave. */
function describeRules(
  { effect, rules }: NonNullable<ReviewRow["rule"]>,
  found: ReviewRow["category"],
): string {
  const [first] = rules;
  const names = quoted(rules.map(({ name }) => name));
  const yours = `our ${rules.length === 1 ? "rule" : "rules"}`;
  const gives = rules.length === 1 ? "gives" : "give";
  const category = first ? withParent(first.category) : "";
  const each = rules
    .map((one) => `"${one.name}" gives ${withParent(one.category)}`)
    .join(", ");
  switch (effect) {
    case "ready":
      return `Category: ${category}. Y${yours} ${names} ${gives} it.`;
    case "suggested":
      return `Suggested category: ${category}. Y${yours} ${names} ${gives} it.`;
    case "asks_each_time":
      return `Filled in: ${category}. Y${yours} ${names} ${gives} it.`;
    case "disagree":
      return `No category yet: your rules disagree. ${each}.`;
    case "archived":
      return `No category yet: y${yours} ${names} ${gives} ${category}, but it is archived.`;
    case "other_purchase":
      return `${describeFound(found)} Y${yours} ${rules.length === 1 ? "is" : "are"} different: ${each}.`;
  }
}

/** Says what the user chose for the payee and when. */
function describeChoice(
  { category, is_for_account, created_on }: NonNullable<ReviewRow["choice"]>,
  { payee }: ReviewRow,
): string {
  const name = payee?.candidates[0]?.name ?? "this payee";
  const where = is_for_account ? " in this account" : "";
  return `chose ${withParent(category)} for ${name}${where} on ${showDay(created_on)}`;
}

/** Says which category a row has or could have, and why. */
export function describeCategory(row: ReviewRow): string {
  const { decision, category, choice, rule } = row;
  if (decision)
    return decision.category
      ? `Category: ${withParent(decision.category)}.`
      : "No category.";
  if (rule) return describeRules(rule, category);
  if (choice?.effect === "archived")
    return `${describeFound(category)} You ${describeChoice(choice, row)}, but it is archived, so your choice is not used.`;
  if (choice && isOtherPurchase(row))
    return `${describeFound(category)} Your choice is different: you ${describeChoice(choice, row)}.`;
  if (choice)
    return choice.effect === "ready"
      ? `You ${describeChoice(choice, row)}.`
      : `Filled in: you ${describeChoice(choice, row)}.`;
  const { archived_match: archived, candidates } = category;
  const found = [describeFound(category), describeAsRefund(row)]
    .filter(Boolean)
    .join(" ");
  return archived && candidates.length === 0
    ? `${found} ${describeArchived(archived)}`
    : found;
}

/** Says why the match of the bank's category gives no suggestion. */
export function describeArchived(category: RowCategory): string {
  return `You matched the bank's category to ${withParent(category)}, but it is archived, so it is not suggested.`;
}

function describeFound(category: ReviewRow["category"]): string {
  const names = category.candidates.map(withParent).join(", ");
  switch (category.reason) {
    case "one_possible":
      return `Suggested category: ${names}. It is the only one of this payee that suits the type.`;
    case "rule":
    case "payee_default":
      return `Category: ${names}.`;
    case "bank_category":
      return `Suggested category: ${names}. You matched it to the bank's category.`;
    case "same_purchase":
    case "purchase_choice":
      return `Suggested category: ${names}. ${whyOriginal(category)}`;
    case "own_transfer":
      return names
        ? `Suggested category: ${names}. The other side is in another of your accounts.`
        : "No category: the other side is in another of your accounts.";
    case "several_purchases":
      return `No category yet: you bought something for the same amount here in several categories (${names}).`;
    case "several_possible":
      return `No category yet: several of this payee suit the type (${names}).`;
    case "several_rules":
      return `No category yet: your rules disagree (${names}).`;
    case "rule_archived":
      return "No category yet: the category of your rule is archived.";
    case "no_payee":
      return "No category yet, because the payee is not known.";
    case "type_unknown":
      return "No category yet, because the type is not known.";
    case "none_chosen":
      return "No category yet: this payee has no possible categories.";
    case "none_suitable":
      return "No category yet: no possible category of this payee suits the type.";
  }
}

/** Says what the row would be as a refund, or nothing. Its type stays unknown until then. */
function describeAsRefund({ as_refund: refund }: ReviewRow): string {
  const category = refund?.candidates[0];
  return refund && category
    ? `If it is a refund: ${withParent(category)}. ${whyOriginal(refund)}`
    : "";
}

/** Says why a refund could belong to this category. */
export function whyOriginal({ reason, day }: ReviewRow["category"]): string {
  const on = day === null ? "" : ` on ${showDay(day)}`;
  switch (reason) {
    case "same_purchase":
      return `You bought something for the same amount here${on}.`;
    case "purchase_choice":
      return `You chose it for purchases here${on}.`;
    case "bank_category":
      return "You matched it to the bank's category.";
    default:
      return "It is the only one of this payee that suits a refund.";
  }
}

/** Says what is still saved after undoing, and what the user can do about it. */
export function describeUndoneChoice(undone: UndoneChoice): string {
  const { payee, category, type, is_for_account, replaced } = undone;
  const where = is_for_account ? " in this account" : "";
  const now = `Your choice for ${payee.name}${where} is still saved: ${TYPE_NAMES[type].toLowerCase()}, ${withParent(category)}.`;
  if (!replaced) return now;
  const off = replaced.is_active ? "" : " It was switched off.";
  return `${now} It replaced this one: ${TYPE_NAMES[replaced.type].toLowerCase()}, ${withParent(replaced.category)}.${off}`;
}

/** Says what stays, whatever the user does with the choice, or null. */
export function whatStays({
  is_new_payee,
  has_new_text,
}: UndoneChoice): string | null {
  if (is_new_payee)
    return has_new_text
      ? "The new payee and its text stay on the page Payees."
      : "The new payee stays on the page Payees.";
  return has_new_text
    ? "The new text of the payee stays on the page Payees."
    : null;
}

type RowCategory = ReviewRow["category"]["candidates"][number];

export function withParent({ name, parent_name }: RowCategory): string {
  return parent_name === null ? name : `${parent_name}: ${name}`;
}

/** Writes the amount of a row. Money in has a plus sign. */
export function showSigned({
  amount,
  currency_code,
}: Pick<ReviewRow, "amount" | "currency_code">): string {
  const isIn = !amount.startsWith("-") && /[1-9]/.test(amount);
  return `${isIn ? "+" : ""}${showAmount(amount, currency_code)}`;
}

/** Says how many rows are selected, and briefly which of them a button leaves out. */
export function describeSelection(
  rows: number,
  missing: { confirm: number; leftOut: number; unknown: number },
): string {
  const facts = [`${count(rows, "row")} selected`];
  if (missing.confirm > 0)
    facts.push(`${missing.confirm.toLocaleString("en")} can't be confirmed`);
  // If it is so for all of them, the group and the buttons say it already.
  for (const [number, what] of [
    [missing.leftOut, "already left out"],
    [missing.unknown, "already unknown"],
  ] as const)
    if (number > 0 && number < rows)
      facts.push(`${number.toLocaleString("en")} ${what}`);
  return facts.join(", ");
}

export function whatWasDone(action: RowAction, rows: number): string {
  return `${count(rows, "row")} ${DONE[action]}.`;
}

/** Says why a refund has no purchases to choose from, or null. */
export function whyNoPurchases({
  type,
  purchases_in_review: waiting,
}: ReviewRow): string | null {
  const isRefund = type === "refund";
  // Money in of an unknown type can be anything, such as wages.
  if (waiting === null || (waiting === 0 && !isRefund)) return null;
  const why =
    waiting === 0
      ? "The open files have no earlier purchase from this payee to choose from."
      : `${count(waiting, "purchase")} from this payee still ${waiting === 1 ? "needs" : "need"} review.`;
  return isRefund ? why : `If this is a refund: ${why}`;
}

/** Says after a decision which refunds need a look again, or nothing. */
export function whatWentBack(refunds: number): string {
  if (refunds === 0) return "";
  const [go, purchase] =
    refunds === 1
      ? ["goes", "its purchase now has"]
      : ["go", "their purchases now have"];
  return ` ${count(refunds, "refund")} ${go} back to review, because ${purchase} another category than your choice or rule gives.`;
}

/** Says what undoing did, also for rows that could not get their decision back. */
export function whatWasUndone(rows: number, returned: number): string {
  const undone = `Undone for ${count(rows, "row")}.`;
  return returned === 0
    ? undone
    : `${undone} ${count(returned, "row")} went back to review, because the payee or the category was deleted.`;
}

/** What stays after a refusal, so that the user can decide again. */
const KEPT = {
  list: "The list shows the current state, and your selection is kept. Check it, and decide again.",
  form: "The form shows the current state, and what you entered is kept. Check it, and confirm again.",
};

/** Says what to do after the form was based on old rows, and whether the new ones are there. */
export function whatNowWithRows(areLoaded: boolean): string {
  return areLoaded
    ? "Nothing was confirmed yet. The rows were loaded again, and what you entered is kept. Please check them and confirm once more."
    : "Nothing was confirmed yet, because the rows could not be loaded again. The program may have stopped. What you entered is kept. Try to confirm again in a moment.";
}

/** Says why a decision was not taken over. Nothing was changed. */
export function whyNotDecided(
  error: unknown,
  where: keyof typeof KEPT = "list",
): string {
  switch (error instanceof ApiError && error.code) {
    case "NO_ANSWER":
      return "Nothing was changed. The program does not answer. It may have stopped.";
    case "START_AGAIN":
      return "Nothing was changed. Start the program again to open a new page.";
    case "OLD_REVISION":
    case "NOT_FOUND":
      return `Nothing was changed, because something else changed in the meantime. ${KEPT[where]}`;
    case "NOTHING_TO_UNDO":
      return "There is nothing to undo.";
    case "TRANSFER_NOT_SETTLED":
      return `Nothing was changed. This looks like a transfer between your accounts, and its other side is not known yet. ${where === "form" ? 'Say below "Type" where it is' : "Say in the list where it is"}, or choose a category that is not for transfers.`;
    case "NOT_A_TRANSFER":
      return `Nothing was changed. These rows cannot be one transfer, or a row that could be the other side is open already. ${KEPT[where]}`;
    default:
      return "Nothing was changed. The window of the program shows where the problem is.";
  }
}
