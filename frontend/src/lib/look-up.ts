import type { Payee, ReviewRow } from "@/lib/api";
import { payeeOf, suggestedPayee } from "@/lib/correction";

/** The only place that names a search engine (Security Design, section 5.1). */
export const SEARCH_ENGINE = {
  name: "DuckDuckGo",
  address: "https://duckduckgo.com/",
};

export const LONGEST_SEARCH = 100;

/**
 * Four or more digits, also with signs between them, such as a reference or a phone number, and
 * anything that looks like an amount.
 */
const NUMBERS = /[#*]*(?:\d(?:[-.,/]?\d){3,}|\d[.,]\d\d(?!\d))/g;

/** The words to look up the store of these rows with, or null if there is no store to look up. */
export function wordsToLookUp(
  rows: ReviewRow[],
  payees: Payee[],
): string | null {
  const [first] = rows;
  if (
    !first ||
    !rows.every(mayBeUnknownStore) ||
    rows.some((row) => row.cleaned_text !== first.cleaned_text) ||
    suggestedPayee(rows, payees)
  )
    return null;
  return first.cleaned_text
    .replace(NUMBERS, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, LONGEST_SEARCH);
}

/** People, payees that are asked about each time, cash and possible transfers are never looked up. */
function mayBeUnknownStore(row: ReviewRow): boolean {
  const { pattern } = row.type_reason;
  return (
    (row.state === "needs_review" || row.state === "marked_unknown") &&
    row.payee?.reason === "no_match" &&
    !payeeOf(row) &&
    row.type !== "transfer_candidate" &&
    !row.asks_each_time &&
    !pattern?.ask_each_time &&
    pattern?.suggested_kind !== "person"
  );
}

/**
 * Opens the search in a new tab, which cannot reach this page and does not learn where it was
 * opened. Not a link: a browser may contact the search engine before a click on one.
 */
export function openSearch(words: string) {
  const address = new URL(SEARCH_ENGINE.address);
  address.searchParams.set("q", words);
  window.open(address, "_blank", "noopener,noreferrer");
}
