import type { Layout, Preview } from "@/lib/api";
import { count } from "@/lib/session";
import type { TransactionType } from "@/lib/transaction-types";

type PatternEntry = Layout["type_patterns"][number];
type PatternUse = NonNullable<Preview["reading"]>["patterns"][number];

export type Fallback = Record<"money_out" | "money_in", TransactionType>;

/** A layout holds at most this many patterns. */
export const MOST_PATTERNS = 100;

/** What a new layout uses if the user changes nothing (Engine Design §4.1). */
export const FIRST_FALLBACK: Fallback = {
  money_out: "expense",
  money_in: "unknown",
};

/** One line of the list, as far as the user has filled it in. */
export interface PatternValues {
  /** Only for the page: keeps a line the same when it moves. */
  id: number;
  field: PatternEntry["field"];
  op: PatternEntry["op"];
  value: string;
  /** Empty: money out and money in. */
  direction: "" | "money_out" | "money_in";
  type: TransactionType | "";
}

/** The list with a new, empty line at its end. */
export function withNewPattern(patterns: PatternValues[]): PatternValues[] {
  const id = Math.max(0, ...patterns.map((one) => one.id)) + 1;
  return [
    ...patterns,
    {
      id,
      field: "original_description",
      op: "starts_with",
      value: "",
      direction: "",
      type: "",
    },
  ];
}

/** The list with a line moved up (-1) or down (1). The first pattern that fits decides. */
export function withMovedPattern(
  patterns: PatternValues[],
  id: number,
  by: -1 | 1,
): PatternValues[] {
  const from = patterns.findIndex((one) => one.id === id);
  const one = patterns[from];
  const other = patterns[from + by];
  if (!one || !other) return patterns;
  return patterns.map((old) =>
    old.id === id ? other : old.id === other.id ? one : old,
  );
}

/** What a line still needs before it can be tried, or null. */
export function whatPatternNeeds(
  pattern: PatternValues,
  hasCategory: boolean,
): string | null {
  if (pattern.field === "bank_category" && !hasCategory)
    return "No column has the bank's category. Choose one in the table, or change or remove this pattern.";
  if (!pattern.value.trim()) return "Type the words to look for.";
  if (!pattern.type) return "Choose the type.";
  return null;
}

/** The lines that can be tried, in their order. The program checks them again. */
export function readyPatterns(
  patterns: PatternValues[],
  hasCategory: boolean,
): PatternValues[] {
  return patterns.filter((one) => whatPatternNeeds(one, hasCategory) === null);
}

/** The lines as a layout has them. */
export function patternEntries(ready: PatternValues[]): PatternEntry[] {
  return ready.flatMap(({ field, op, value, type, direction }) =>
    type
      ? [{ field, op, value: value.trim(), type, direction: direction || null }]
      : [],
  );
}

/**
 * Says how many rows a pattern decides. If it decides none, it says whether nothing in the file
 * matches or an earlier pattern was first.
 */
export function whatPatternDoes({ fits, decides }: PatternUse): string {
  if (fits === 0) return "Decides no rows: nothing in the file matches it.";
  if (decides === 0)
    return `Decides no rows: an earlier pattern already decides ${
      fits === 1
        ? "the only row that matches"
        : `all ${count(fits, "row")} that match`
    }.`;
  const earlier = fits - decides;
  return `Decides ${count(decides, "row")}.${
    earlier === 0
      ? ""
      : ` An earlier pattern already decides ${count(earlier, "more row")} that ${earlier === 1 ? "matches" : "match"}.`
  }`;
}

/** Which pattern a problem of the draft is about, by its place among those sent, or null. */
export function patternOfProblem(field: string): number | null {
  const place = /^type_patterns\.(\d+)/.exec(field)?.[1];
  return place === undefined ? null : Number(place);
}
