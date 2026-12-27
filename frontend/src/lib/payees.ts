import {
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useState } from "react";

import {
  addPayee,
  addText,
  ApiError,
  changePayee,
  changeText,
  deleteCopies,
  deletePayee,
  getCopies,
  getNamesWithoutPayee,
  getPayees,
  removeText,
  tryText,
  type Account,
  type NewText,
  type Payee,
  type PayeeChange,
  type PayeeText,
  type TextToTry,
} from "@/lib/api";
import { explain } from "@/lib/problems";

/** The program refuses a shorter start, because it would fit too many names. */
export const SHORTEST_START = 2;

/** From this length on, a start can end inside a word. The page never proposes a shorter one. */
export const SHORTEST_OPEN_START = 5;

/** The program refuses a shorter text that a name contains. */
const SHORTEST_CONTAINED = 5;

/** The program refuses a longer name. */
export const LONGEST_NAME = 80;

/** What a new payee for cash is called at first. */
export const CASH = "Cash";

/**
 * What a new payee could be called. The bank's own name is usually nicer than the cleaned text. The
 * program gives none for people.
 */
export function suggestedName(
  bankName: string | null,
  cleanedText: string,
): string {
  const name = Array.from(bankName ?? withCapitals(cleanedText));
  return name.slice(0, LONGEST_NAME).join("").trim();
}

/** Not after an apostrophe or a dot, so "example's" and "example.com" get only one capital. */
function withCapitals(text: string): string {
  return text.replace(/(?<![\p{L}\p{M}\p{N}'’.])\p{L}/gu, (letter) =>
    letter.toUpperCase(),
  );
}

/** Waits this long after the last key before it tries a text. */
const TYPING_PAUSE_MS = 300;

/** What a payee can be. A new kind without a name does not compile. */
export const KIND_NAMES: Record<Payee["kind"], string> = {
  merchant: "Store or other company",
  person: "Person",
  payment_service: "Payment service",
  own_account: "Own account",
  cash: "Cash",
  other: "Other, for example a bank or an employer",
};

/** Says which kind the bank's layout suggests for a new payee, or null. */
export function whichKindSuggested(kind: Payee["kind"] | null): string | null {
  return kind && `The bank's layout suggests: ${KIND_NAMES[kind]}.`;
}

/** Says why "ask each time" is selected already, or what it is for. */
export function whyAskEachTime(layoutAsks: boolean): string {
  return layoutAsks
    ? "Suggested by the bank's layout: such a payment can be for something else each time."
    : "Every payment can be for something else, for example with friends.";
}

/** Whether a new payee starts with "ask each time". The user can change it. */
export function asksEachTime(
  kind: Payee["kind"],
  /** Whether the bank's layout suggests it for its rows. */
  layoutAsks: boolean,
): boolean {
  return layoutAsks || kind === "person" || kind === "payment_service";
}

const payees = queryOptions({ queryKey: ["payees"], queryFn: getPayees });

const names = queryOptions({
  queryKey: ["names-without-payee"],
  queryFn: getNamesWithoutPayee,
  gcTime: 0, // they come from the bank files
});

/** Returns the names in the open files that no payee has. Without open files, it does not ask. */
export function useNamesWithoutPayee(hasFiles: boolean) {
  return useQuery({ ...names, enabled: hasFiles });
}

const copies = queryOptions({ queryKey: ["copies"], queryFn: getCopies });

/** Returns the copies of the settings from before upgrades. */
export function useCopies() {
  return useQuery(copies);
}

/** Deletes all copies. The result names those that are left. */
export function useDeleteCopies() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: deleteCopies,
    onSettled: () => client.invalidateQueries(copies),
  });
}

/** Returns all payees, sorted by name. */
export function usePayees() {
  return useQuery(payees);
}

export function useAddPayee() {
  return usePayeeChange(addPayee);
}

/** Changes a payee, based on the state in which the user saw it. */
export function useChangePayee(payee: Payee) {
  return usePayeeChange((change: PayeeChange) => changePayee(payee, change));
}

/** Adds a text, or replaces the one that is given. */
export function useSaveText(payee: Payee, replaced?: PayeeText) {
  return usePayeeChange((text: NewText) =>
    replaced ? changeText(payee, replaced.id, text) : addText(payee, text),
  );
}

/** Uses the texts of a payee again. Returns the payee with its new revision. */
export function useSwitchOn() {
  return usePayeeChange((payee: Payee) =>
    changePayee(payee, { is_active: true }),
  );
}

export function useDeletePayee() {
  return usePayeeChange(deletePayee);
}

export function useRemoveText() {
  return usePayeeChange(({ payee, text }: { payee: Payee; text: PayeeText }) =>
    removeText(payee, text.id),
  );
}

/** Asks for the list again after each change, also a failed one: another tab may be the reason. */
export function usePayeeChange<What, Answer>(
  change: (what: What) => Promise<Answer>,
) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSettled: () =>
      Promise.all(
        [
          payees,
          names,
          { queryKey: ["try-text"] },
          { queryKey: ["categories"] },
          { queryKey: ["payee-defaults"] },
          { queryKey: ["rows"] }, // with the new revision, also in an open form
        ].map((one) => client.invalidateQueries(one)),
      ),
  });
}

/**
 * Says what a text would do to the open rows, shortly after the last key. Without a text, or
 * while the answer is not there yet, `trial` is undefined: an older answer is never shown.
 */
export function useTrial(text: TextToTry | null) {
  const wanted = JSON.stringify(text);
  const [sent, setSent] = useState("null");
  useEffect(() => {
    const timer = setTimeout(() => {
      setSent(wanted);
    }, TYPING_PAUSE_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [wanted]);
  const isCurrent = text !== null && sent === wanted;
  const { data, isError } = useQuery({
    queryKey: ["try-text", sent],
    queryFn: ({ signal }) => tryText(JSON.parse(sent) as TextToTry, signal),
    enabled: isCurrent,
    gcTime: 0,
  });
  return {
    trial: isCurrent ? data : undefined,
    isError: isCurrent && isError,
  };
}

/** Writes a text as the program compares it: without case and extra spaces. */
export function simpleText(text: string): string {
  return text
    .normalize("NFKC")
    .toLowerCase()
    .normalize("NFKC")
    .trim()
    .replace(/\s+/g, " ");
}

/**
 * Returns the banks of the accounts by their simplified name, each in the spelling of the first
 * account that has it.
 */
export function banksOf(accounts: Account[]): Map<string, string> {
  const banks = new Map<string, string>();
  for (const { institution } of accounts) {
    const simple = simpleText(institution);
    if (simple !== "" && !banks.has(simple)) banks.set(simple, institution);
  }
  return banks;
}

/** Writes a saved text, for example 'Starts with "example store" · Example Bank'. */
export function describeText(
  { match, text, institution }: PayeeText,
  banks: Map<string, string>,
): string {
  const bank =
    institution === null
      ? "All banks"
      : (banks.get(simpleText(institution)) ?? institution);
  return `${MATCH_NAMES[match]} "${text}" · ${bank}`;
}

/** How a text is compared, before the text itself. */
export const MATCH_NAMES: Record<PayeeText["match"], string> = {
  exact: "Is",
  prefix: "Starts with",
  contains: "Contains",
};

/** Returns the payees whose name or texts contain the words, whatever the case and accents. */
export function searchPayees(all: Payee[], words: string): Payee[] {
  const wanted = withoutAccents(words);
  return all.filter((payee) =>
    [payee.name, ...payee.aliases.map((one) => one.text)].some((text) =>
      withoutAccents(text).includes(wanted),
    ),
  );
}

function withoutAccents(text: string): string {
  return simpleText(text).normalize("NFD").replace(/\p{M}/gu, "");
}

/** Says what is wrong with a text that the program refused, or null if it was something else. */
export function whyNoText(
  error: unknown,
  tried: NewText,
  all: Payee[],
): string | null {
  const owner = all.find((payee) =>
    payee.aliases.some(
      (one) =>
        one.match === tried.match &&
        one.text === simpleText(tried.text) &&
        simpleText(one.institution ?? "") ===
          simpleText(tried.institution ?? ""),
    ),
  )?.name;
  switch (error instanceof ApiError && error.code) {
    case "TEXT_TAKEN":
      return `${owner ?? "A payee"} has this text already.`;
    case "TEXT_TAKEN_BY_SWITCHED_OFF":
      return `${owner ?? "Another payee"} has this text already, but is switched off. Switch it on, or remove the text there.`;
    case "TEXT_TOO_SHORT":
      return whyTooShort(tried) ?? TOO_SHORT;
    default:
      return null;
  }
}

/** Says that a text is too short for how it is compared, or null. */
export function whyTooShort({
  match,
  text,
}: Pick<NewText, "match" | "text">): string | null {
  // Characters as the program counts them, not halves of rare ones.
  const { length } = Array.from(simpleText(text));
  if (match === "prefix" && length < SHORTEST_START) return TOO_SHORT;
  if (match === "contains" && length < SHORTEST_CONTAINED)
    return `A text for "Contains" needs at least ${String(SHORTEST_CONTAINED)} characters.`;
  return null;
}

/** Whether this start matches whole words only. */
export function isShortStart({ match, text }: NewText): boolean {
  // Characters as the program counts them, not halves of rare ones.
  const { length } = Array.from(simpleText(text));
  return (
    match === "prefix" &&
    length >= SHORTEST_START &&
    length < SHORTEST_OPEN_START
  );
}

/** A text of another payee that a short start for one bank wins over. */
export interface OutrankedText {
  id: string;
  text: string;
  payee: string;
  /** Whether it can be saved for the bank too. The same text cannot, because it would be taken. */
  canBeKept: boolean;
}

/**
 * Returns the longer texts for all banks that begin with the words of this short start, because
 * a text for one bank comes first. A payee that has its own text for that bank keeps its rows.
 */
export function outrankedBy(
  short: NewText,
  ownerId: string | undefined,
  all: Payee[],
): OutrankedText[] {
  // Without a bank, it is for all banks, or the bank is not chosen yet.
  if (!isShortStart(short) || !short.institution) return [];
  const start = simpleText(short.text);
  const bank = simpleText(short.institution);
  return all
    .filter((payee) => payee.is_active && payee.id !== ownerId)
    .flatMap((payee) =>
      payee.aliases
        .filter(
          (one) =>
            one.institution === null &&
            // Any start wins over these, so a text for the bank would not keep them.
            one.match !== "contains" &&
            `${one.text} `.startsWith(`${start} `) &&
            !payee.aliases.some(
              (own) =>
                simpleText(own.institution ?? "") === bank &&
                keepsRowsOf(own, one, start),
            ),
        )
        .map(({ id, text, match }) => ({
          id,
          text,
          payee: payee.name,
          canBeKept: match === "exact" || text !== start,
        })),
    );
}

/** Whether a text for the bank keeps all rows of one for all banks, in spite of the short start. */
function keepsRowsOf(
  own: PayeeText,
  general: PayeeText,
  start: string,
): boolean {
  if (own.match === "exact")
    return general.match === "exact" && own.text === general.text;
  if (own.match === "contains") return false; // any start wins
  if (own.text.length <= start.length) return false; // the longer start wins
  return isShortStart(own)
    ? `${general.text} `.startsWith(`${own.text} `)
    : general.text.startsWith(own.text);
}

/** Says what is wrong with a category that the program refused, or null for something else. */
export function whyNoCategory(error: unknown): string | null {
  switch (error instanceof ApiError && error.code) {
    case "UNKNOWN_CATEGORY":
      return "One of the categories was deleted in another tab. Remove it below.";
    case "ARCHIVED_CATEGORY":
      return "One of the new categories was archived in another tab. Remove it below.";
    default:
      return null;
  }
}

const TOO_SHORT = `The start of a name needs at least ${String(SHORTEST_START)} characters.`;

/** Says why a payee or a text was not saved. */
export function whyNotSaved(error: unknown, what: string): string {
  if (error instanceof ApiError && error.code === "NOT_FOUND")
    return `${what} was not saved, because it was deleted in another tab.`;
  return explain(
    error as Error,
    what,
    "the payee was changed in another tab. Cancel to see the current state, and try again.",
  );
}
