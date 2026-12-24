import type { Category, Payee, ReviewRow } from "@/lib/api";
import { categoryOf, KEEP, type CorrectionValues } from "@/lib/correction";
import type { ChoiceOwner } from "@/lib/remember";
import type { TransactionType } from "@/lib/transaction-types";

/** What a payment from or to a person was for (Taxonomy Design §6.3). Only this page knows it. */
export type Purpose = "repays" | "share" | "friends" | "gift";

interface Answer {
  purpose: Purpose;
  label: string;
  hint: string;
  type: TransactionType;
  /** The key of the category that belongs to it. Without one, the user chooses. */
  key: string | null;
}

/** The key of the category for gifts to others in the starter list. */
const GIFTS = "gifts.gifts";

const FRIENDS: Answer = {
  purpose: "friends",
  label: "Help or a loan, or paying it back",
  hint: "Neither income nor spending.",
  type: "transfer_candidate",
  key: "transfer.friends",
};

const ANSWERS: Record<"money_in" | "money_out", Answer[]> = {
  money_in: [
    {
      purpose: "repays",
      label: "Repays something I bought",
      hint: "Like a refund: choose the category of that purchase.",
      type: "refund",
      key: null,
    },
    FRIENDS,
    {
      purpose: "gift",
      label: "A gift",
      hint: "Counts as income.",
      type: "income",
      key: "income.other",
    },
  ],
  money_out: [
    {
      purpose: "share",
      label: "My share of something",
      hint: "Counts as spending: choose the category of what it was for.",
      type: "expense",
      key: null,
    },
    FRIENDS,
    {
      purpose: "gift",
      label: "A gift",
      hint: "Counts as spending.",
      type: "expense",
      key: GIFTS,
    },
  ],
};

/** The answers to choose from. Empty: the payee is no person, or the user does not want to be asked. */
export function answersFor(
  rows: ReviewRow[],
  { saved }: ChoiceOwner,
  /** The kind of a new payee, if one is saved and asked about each time. */
  newKind: Payee["kind"] | null,
): Answer[] {
  const isAsked = saved
    ? saved.kind === "person" && saved.ask_each_time
    : newKind === "person";
  const directions = new Set(rows.map((row) => row.type_reason.direction));
  const [direction] = directions;
  if (!isAsked || directions.size !== 1 || !direction) return [];
  return ANSWERS[direction];
}

/**
 * Whether the program may suggest the category. A person who is asked about repays something, and
 * that was no gift. The user can still choose it.
 */
export function maySuggest(
  { template_key }: Category,
  rows: ReviewRow[],
  owner: ChoiceOwner,
): boolean {
  const isIn = rows.some((row) => row.type_reason.direction === "money_in");
  const isAsked = answersFor(rows, owner, null).length > 0;
  return !(isIn && isAsked && template_key === GIFTS);
}

function inUse(categories: Category[], key: string | null) {
  return categories.find(
    (one) => key !== null && one.is_active && one.template_key === key,
  );
}

/** The category that all rows get, or undefined. */
function chosenCategory(
  rows: ReviewRow[],
  { category }: CorrectionValues,
  categories: Category[],
) {
  const ids = new Set(
    category === KEEP ? rows.map((row) => categoryOf(row)?.id) : [category],
  );
  const [id] = ids;
  return ids.size === 1 ? categories.find((one) => one.id === id) : undefined;
}

/**
 * The answer that suits the type and category of now, or null. So a default and a category that
 * the user chooses without an answer show it too. `last` is what the user answered.
 */
export function answerOf(
  answers: Answer[],
  rows: ReviewRow[],
  values: CorrectionValues,
  /** The types that the rows get. Empty as long as something is missing. */
  types: TransactionType[],
  categories: Category[],
  last: Purpose | null,
): Answer | null {
  const all = new Set(
    types.length === 0 && values.type !== KEEP ? [values.type] : types,
  );
  const [type] = all;
  if (all.size !== 1) return null;
  const suitable = answers.filter((one) => one.type === type);
  const key = chosenCategory(rows, values, categories)?.template_key;
  return (
    suitable.find((one) => one.purpose === "gift" && one.key === key) ??
    // Without the usual category for gifts, the user can take another one.
    suitable.find(
      (one) =>
        one.purpose === "gift" &&
        last === "gift" &&
        !inUse(categories, one.key),
    ) ??
    suitable.find((one) => one.purpose !== "gift") ??
    null
  );
}

/** The type and category for an answer. An empty category means that the user has to choose. */
export function valuesFor(
  answer: Answer,
  rows: ReviewRow[],
  values: CorrectionValues,
  categories: Category[],
): Pick<CorrectionValues, "type" | "category"> {
  const { type, key } = answer;
  const usual = inUse(categories, key);
  if (usual) return { type, category: usual.id };
  const now = chosenCategory(rows, values, categories);
  // What the user bought or shared can be chosen already, but it was no gift then.
  const canStay =
    key === null &&
    now?.is_active &&
    now.kind === "expense" &&
    now.template_key !== GIFTS;
  return { type, category: canStay ? values.category : "" };
}

/** Whether the category for this answer is missing or archived. The program never adds it. */
export function isMissing({ key }: Answer, categories: Category[]): boolean {
  return key !== null && !inUse(categories, key);
}
