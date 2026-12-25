import { useQuery } from "@tanstack/react-query";

import { getReplay, type Replay } from "@/lib/api";

type Month = Replay["months"][number];
export type Outcome = Exclude<keyof Month, "month">;

/**
 * Tests the program with the past rows each time the page opens, so also after saving something on
 * another page. Not when the user only comes back to the browser tab.
 */
export function useReplay() {
  return useQuery({
    queryKey: ["replay"],
    queryFn: getReplay,
    staleTime: Infinity,
    refetchOnMount: "always",
    gcTime: 0, // it comes from the export and the bank files
  });
}

/** What can happen to a row. The rows that nobody would have looked at come first. */
export const OUTCOMES: readonly { key: Outcome; name: string }[] = [
  { key: "ready_wrong", name: "Ready and wrong" },
  { key: "ready_right", name: "Ready and right" },
  { key: "suggested_wrong", name: "Suggested and wrong" },
  { key: "suggested_right", name: "Suggested and right" },
  { key: "left_to_user", name: "Left to you" },
];

/** The rows of all months together. */
export function totalOf(months: readonly Month[], outcome: Outcome): number {
  return months.reduce((sum, month) => sum + month[outcome], 0);
}

/** A share in whole percent. It never says 0% or 100% if that is not exactly true. */
export function shareOf(part: number, all: number): string {
  if (part === 0 || part === all) return part === 0 ? "0%" : "100%";
  const percent = Math.round((part * 100) / all);
  if (percent === 0) return "under 1%";
  return percent === 100 ? "over 99%" : `${percent.toLocaleString("en")}%`;
}

/** Why a row is not compared. A new reason without a text does not compile. */
export const WHY_NOT_COMPARED: Record<
  Replay["not_compared"][number]["reason"],
  string
> = {
  transfer: "Transfers in the budget",
  split: "Entries with several categories",
  not_clear: "Not clear which entry belongs to the row",
  no_entry: "No entry in the budget",
  no_category: "Entries without a category",
  ignored_name: "Category names that you ignore",
  vague_name: "Category names to decide for each payee",
  name_not_decided: "Category names that are not decided yet",
  archived: "Archived categories",
  cash: "Cash: the test does not know your payee for it",
};
