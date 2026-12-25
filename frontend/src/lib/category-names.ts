import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  ApiError,
  chooseCategoryNames,
  getCategoryNames,
  type Category,
  type CategoryName,
  type NameToChoose,
} from "@/lib/api";
import { KINDS } from "@/lib/categories";
import { simpleText } from "@/lib/payees";
import { explain } from "@/lib/problems";
import { count, forgetSession } from "@/lib/session";

/** What the user chose for a name: one of these, the ID of a category, or empty for nothing yet. */
export const ADD = "add";
export const IGNORE = "ignore";
export const PER_PAYEE = "per_payee";

type Kind = Category["kind"];

/** Returns the category names of the open export with the choices so far. */
export function useCategoryNames() {
  return useQuery({
    queryKey: ["category-names"],
    queryFn: getCategoryNames,
    gcTime: 0, // they come from the export
  });
}

/** Saves all choices together. The new categories are there when it is done. */
export function useChooseCategoryNames() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      choices,
      revision,
    }: {
      choices: NameToChoose[];
      revision: number;
    }) => chooseCategoryNames(choices, revision),
    onSettled: () => {
      forgetSession(client);
      return Promise.all([
        client.invalidateQueries({ queryKey: ["category-names"] }),
        client.invalidateQueries({ queryKey: ["categories"] }),
      ]);
    },
  });
}

/** What was saved, or empty. */
export function savedChoice({ choice }: CategoryName): string {
  return choice === null ? "" : (choice.category_id ?? choice.action);
}

/** What is selected before the user changes anything. */
export function firstChoice(one: CategoryName): string {
  if (one.choice !== null) return savedChoice(one);
  return one.suggested?.category_id ?? one.suggested?.action ?? "";
}

/** The category names below one main category belong together, because they have one kind. */
export function mainOf(name: string): string {
  return simpleText(name.split(":")[0] ?? "");
}

/**
 * What the user changed on the page: a choice for a name, and a kind for a main category and all
 * below it, with the name at which it was changed.
 */
export interface NameChanges {
  choices: ReadonlyMap<string, string>;
  kinds: ReadonlyMap<string, { kind: Kind; changedAt: string }>;
}

export const NO_CHANGES: NameChanges = {
  choices: new Map(),
  kinds: new Map(),
};

/** A name with what is selected for it now. */
export interface ChosenName {
  one: CategoryName;
  chosen: string;
  /** The kind that a new category gets. Null: the user has to choose it. */
  kind: Kind | null;
}

export function withChanges(
  names: CategoryName[],
  { choices, kinds }: NameChanges,
): ChosenName[] {
  return names.map((one) => {
    const wanted = choices.get(one.name) ?? firstChoice(one);
    // Another tab may have added the category in the meantime.
    const chosen =
      wanted === ADD && one.cannot_add !== null ? firstChoice(one) : wanted;
    const kind = one.kind_is_fixed ? null : kinds.get(mainOf(one.name))?.kind;
    return { one, chosen, kind: kind ?? one.kind };
  });
}

/** Whether leaving the page would lose something that the user did. */
export function isChanged(names: ChosenName[]): boolean {
  return names.some(({ one, chosen }) => chosen !== firstChoice(one));
}

/** Whether there is something to save. What is only suggested is not saved yet. */
export function isNew(names: ChosenName[]): boolean {
  return names.some(({ one, chosen }) => chosen !== savedChoice(one));
}

/**
 * Counts the categories that are added, with the main ones that are missing, by their kind. The key
 * null is for those whose kind is not chosen yet.
 */
export function countNew(
  names: ChosenName[],
): ReadonlyMap<Kind | null, number> {
  const kinds = new Map<string, Kind | null>();
  for (const { one, chosen, kind } of names) {
    if (chosen !== ADD) continue;
    kinds.set(one.name.split(":").map(simpleText).join(":"), kind);
    if (one.also_adds !== null) kinds.set(simpleText(one.also_adds), kind);
  }
  const counts = new Map<Kind | null, number>();
  for (const kind of kinds.values())
    counts.set(kind, (counts.get(kind) ?? 0) + 1);
  return counts;
}

const SHORT_KINDS: Record<Kind, string> = {
  expense: "spending",
  income: "income",
  transfer: "transfer",
  neutral: "neither spending nor income",
};

/** Writes for example "9 categories: 6 spending, 1 income, 2 transfer". */
export function describeNew(counts: ReadonlyMap<Kind | null, number>): string {
  const all = [...counts.values()].reduce((sum, some) => sum + some, 0);
  const parts = [...KINDS, null].flatMap((kind) => {
    const some = counts.get(kind);
    const what = kind === null ? "without a kind yet" : SHORT_KINDS[kind];
    return some === undefined ? [] : [`${some.toLocaleString("en")} ${what}`];
  });
  return `${count(all, "category", "categories")}: ${parts.join(", ")}`;
}

/** The other new names whose kind the user changed together with the one of this name. */
export function alsoChanged(
  names: ChosenName[],
  { kinds }: NameChanges,
  name: string,
): string[] {
  const main = mainOf(name);
  if (kinds.get(main)?.changedAt !== name) return [];
  return names
    .filter(
      ({ one, chosen }) =>
        chosen === ADD && one.name !== name && mainOf(one.name) === main,
    )
    .map(({ one }) => one.name);
}

/** What is sent. A name without a choice is left out. */
export function toSend(names: ChosenName[]): NameToChoose[] {
  return names.flatMap(({ one: { name }, chosen, kind }): NameToChoose[] => {
    switch (chosen) {
      case "":
        return [];
      case ADD:
        return [{ name, action: ADD, kind }];
      case IGNORE:
      case PER_PAYEE:
        return [{ name, action: chosen }];
      default:
        return [{ name, action: "use", category_id: chosen }];
    }
  });
}

/** Why a name cannot be added. A new reason without a text does not compile. */
export const WHY_NOT_ADDED: Record<
  NonNullable<CategoryName["cannot_add"]>,
  string | null
> = {
  exists: null, // the category itself can be chosen
  archived:
    "You have this category or the one above it already, but it is archived. Use it again on the page Categories, or choose another one.",
  misplaced_colon: "It cannot be added, because a colon is in the wrong place.",
  too_many_levels: "It cannot be added, because it has more than two levels.",
  forbidden_character:
    "It cannot be added, because it has square brackets or unusual characters.",
  too_long: "It cannot be added, because it is too long.",
};

/** Says why the choices were not saved. */
export function whyNotChosen(error: unknown): string {
  switch (error instanceof ApiError && error.code) {
    case "NOT_FOUND":
      return "Nothing was saved, because the export was closed in another tab.";
    case "UNKNOWN_CATEGORY":
    case "ARCHIVED_CATEGORY":
      return "Nothing was saved, because one of these categories was deleted or archived in another tab. Choose another one.";
    default:
      return explain(
        error as Error,
        "Your choice",
        "something was changed in another tab. The list shows the current state, and what you chose is kept. Check it, and save again.",
      );
  }
}
