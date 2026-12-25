import { useQuery } from "@tanstack/react-query";

import {
  ApiError,
  getHistory,
  type History,
  type HistoryMatches,
} from "@/lib/api";
import { ROW_PROBLEMS } from "@/lib/session";

type InvalidRow = History["invalid"][number];

/**
 * Returns the open export and what matches the bank files. It is asked for again when they change
 * and each time the page opens, because an account can have another name by then.
 */
export function useHistory(revision: number, isOpen = true) {
  return useQuery({
    enabled: isOpen,
    queryKey: ["history", revision],
    queryFn: getHistory,
    gcTime: 0, // it comes from the export
  });
}

/** Says why there is nothing to learn from yet, or returns null for any other error. */
export function whyNothingToLearn(error: unknown): string | null {
  switch (error instanceof ApiError && error.code) {
    case "NOT_FOUND":
      return "No export of a budget is open.";
    case "HISTORY_WITHOUT_LAYOUT":
      return "The program cannot read the open export yet, because it has no layout.";
    default:
      return null;
  }
}

/** What is wrong with an invalid row. A new reason without a text does not compile. */
export const HISTORY_PROBLEMS: Record<InvalidRow["problem"], string> = {
  ...ROW_PROBLEMS,
  no_account: "It names no account.",
  incomplete_entry:
    "Another line of the same split entry cannot be read, so the total is not known.",
};

/** Whether the budget has entries, or the bank rows, that found no partner. */
export function hasOpenEnds(one: HistoryMatches): boolean {
  return (
    one.rows_not_matched +
      one.entries_not_matched +
      one.rows_not_clear +
      one.entries_not_clear >
    0
  );
}
