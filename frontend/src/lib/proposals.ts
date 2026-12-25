import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  ApiError,
  approveProposals,
  getProposals,
  type Learned,
  type LeftOut,
  type PayeeToApprove,
  type Proposal,
  type Proposals,
} from "@/lib/api";
import { countChoices, whatRowsDid } from "@/lib/payee-defaults";
import { asksEachTime } from "@/lib/payees";
import { explain } from "@/lib/problems";
import { count, forgetSession } from "@/lib/session";

type Text = Proposal["texts"][number];
type Choice = Proposal["choices"][number];
type Direction = Choice["direction"];

/** The payee that the next opened list of proposals shows, by its name in the budget. */
let wanted: string | null = null;

/**
 * Remembers which payee the user wants to see on the page with the proposals. Not in the address,
 * because the browser saves the addresses, and names must not be saved.
 */
export function lookForPayee(budgetName: string) {
  wanted = budgetName;
}

/** Returns the payee that the user wanted to see when the page opened, or null. */
export function useWantedPayee(): string | null {
  const [name] = useState(() => wanted);
  useEffect(() => {
    wanted = null; // only once
  }, []);
  return name;
}

/** Returns what could be learned from the open export. */
export function useProposals() {
  return useQuery({
    queryKey: ["proposals"],
    queryFn: getProposals,
    gcTime: 0, // they come from the export and the bank files
  });
}

/** Saves the approved payees together, and remembers what was left out. The list is new when it is done. */
export function useApprove() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      payees,
      leftOut,
      revision,
    }: {
      payees: PayeeToApprove[];
      leftOut: LeftOut[];
      revision: number;
    }) => approveProposals(payees, leftOut, revision),
    onSettled: () => {
      forgetSession(client);
      return Promise.all(
        [
          "proposals",
          "payees",
          "names-without-payee",
          "try-text",
          "categories",
          "payee-defaults",
          "rows",
        ].map((one) => client.invalidateQueries({ queryKey: [one] })),
      );
    },
  });
}

/** What the user changed for one payee. */
export interface PayeeChanges {
  isTicked?: boolean;
  /** As it was typed. Only for a new payee. */
  name?: string;
  kind?: Proposal["kind"];
  /** Undefined: as usual for the kind. */
  asks?: boolean | undefined;
  /** Whether a text (by its key) or a possible category (by its ID) is ticked. */
  parts?: ReadonlyMap<string, boolean>;
  /** The category of the "always" choice for a direction. Empty: no choice. */
  picked?: Partial<Record<Direction, string>>;
}

/** A payee with what is selected for it now. */
export interface ChosenPayee {
  one: Proposal;
  isTicked: boolean;
  /** Whether what is selected can be saved: a payee needs a text that finds it. */
  canSave: boolean;
  /** Another name than in the budget, which can be empty while the user types. Null: the same. */
  newName: string | null;
  kind: Proposal["kind"];
  asks: boolean;
  texts: Text[];
  /** Empty for a payee that is asked about each time. */
  choices: { direction: Direction; category_id: string }[];
  categories: string[];
  /** What is not suggested again until the export is closed. Null: nothing, also not before. */
  leftOut: LeftOut | null;
}

/** Names a text on the page. */
export function keyOf({ text }: Text): string {
  return JSON.stringify([text.match, text.institution, text.text]);
}

/** Whether a shared start would also fit names that nobody has looked at. */
export function fitsOthers({ texts }: Proposal): boolean {
  return texts.some((text) => text.also_fits.length > 0);
}

/** Whether the user can choose a category for all later rows in this direction. */
export function canChoose({ reason }: Choice): boolean {
  return reason === null || reason === "decide";
}

/** What is selected for a payee. Without changes: what is suggested, except what was left out. */
export function withChanges(
  one: Proposal,
  changes: PayeeChanges = {},
): ChosenPayee {
  const name = changes.name?.trim() ?? one.budget_name;
  const kind = changes.kind ?? one.kind;
  const asks =
    changes.asks ??
    (changes.kind
      ? asksEachTime(changes.kind, one.ask_each_time)
      : one.ask_each_time);
  const isIn = (key: string, wasLeftOut: boolean) =>
    changes.parts?.get(key) ?? !wasLeftOut;
  const texts = one.texts.filter((text) => isIn(keyOf(text), text.is_left_out));
  const possible = one.categories.filter((some) =>
    isIn(some.category_id, some.is_left_out),
  );
  const picked = one.choices.filter(canChoose).map((choice) => ({
    choice,
    category_id:
      changes.picked?.[choice.direction] ??
      (choice.is_left_out ? "" : (choice.category_id ?? "")),
  }));
  const choices = asks
    ? []
    : picked
        .filter(({ category_id }) => category_id !== "")
        .map(({ choice: { direction }, category_id }) => ({
          direction,
          category_id,
        }));
  const categories =
    asks || kind === "person" ? [] : possible.map((some) => some.category_id);
  const canSave =
    texts.length > 0 ||
    (one.is_recognized && choices.length + categories.length > 0);
  const isTicked = canSave && (changes.isTicked ?? one.is_ticked_at_first);
  const leftOut: LeftOut = {
    name: one.budget_name,
    // Who never ticked a payee whose start fits others has not decided about it yet.
    is_left_out:
      changes.isTicked === undefined
        ? one.is_left_out
        : !changes.isTicked && !fitsOthers(one),
    texts: one.texts
      .filter((text) => !texts.includes(text))
      .map(({ text }) => text),
    // A choice that is not possible at the moment stays as it was. A category for a vague name is missing at first. Saving the payee without it decides that.
    directions: picked
      .filter(
        ({ choice, category_id }) =>
          category_id === "" &&
          (choice.reason === null || choice.is_left_out || isTicked),
      )
      .map(({ choice }) => choice.direction)
      .concat(
        one.choices
          .filter((choice) => choice.is_left_out && !canChoose(choice))
          .map(({ direction }) => direction),
      ),
    category_ids: one.categories
      .filter((some) => !possible.includes(some))
      .map((some) => some.category_id),
  };
  const wasAllIn =
    !one.is_left_out &&
    ![...one.texts, ...one.choices, ...one.categories].some(
      (part) => part.is_left_out,
    );
  const isAllIn =
    !leftOut.is_left_out &&
    leftOut.texts.length +
      leftOut.directions.length +
      leftOut.category_ids.length ===
      0;
  return {
    one,
    isTicked,
    canSave,
    newName: one.payee_id !== null || name === one.budget_name ? null : name,
    kind,
    asks,
    texts,
    choices,
    categories,
    leftOut: isAllIn && wasAllIn ? null : leftOut,
  };
}

/** Whether leaving the page would lose something that the user did. */
export function isChanged(now: ChosenPayee): boolean {
  return JSON.stringify(now) !== JSON.stringify(withChanges(now.one));
}

/** Whether saving would remember something new about what was left out, also without a payee. */
export function leavesOutMore({ one, leftOut }: ChosenPayee): boolean {
  return JSON.stringify(leftOut) !== JSON.stringify(withChanges(one).leftOut);
}

/** What is sent for a payee. */
export function toApprove(chosen: ChosenPayee): PayeeToApprove {
  const { one, newName, kind, asks, texts, choices, categories } = chosen;
  return {
    name: one.budget_name,
    ...(one.payee_id === null && { kind, ask_each_time: asks }),
    ...(newName !== null && { new_name: newName }),
    texts: texts.map(({ text }) => text),
    choices,
    category_ids: categories,
  };
}

/** The payees in the order in which they are shown. The program puts the most rows first. */
export function inGroups(payees: Proposal[]) {
  const groups = {
    look: [] as Proposal[],
    always: [] as Proposal[],
    others: [] as Proposal[],
    leftOut: [] as Proposal[],
  };
  for (const one of payees) groups[groupOf(one)].push(one);
  return groups;
}

function groupOf(one: Proposal) {
  const first = withChanges(one);
  if (!first.isTicked && first.leftOut !== null) return "leftOut";
  if (needsLook(one)) return "look";
  return one.choices.some(({ reason }) => reason === null)
    ? "always"
    : "others";
}

/** Whether the user has to check a shared start, or can choose a category for a vague name. */
export function needsLook(one: Proposal): boolean {
  return (
    fitsOthers(one) || one.choices.some(({ reason }) => reason === "decide")
  );
}

/** Writes on the button what it saves, for example "Save 9 payees, 3 with an "always" choice". */
export function describeSave(ticked: ChosenPayee[]): string {
  if (ticked.length === 0) return "Save";
  const always = ticked.filter(({ choices }) => choices.length > 0).length;
  const payees = `Save ${count(ticked.length, "payee")}`;
  return always === 0
    ? payees
    : `${payees}, ${always.toLocaleString("en")} with an "always" choice`;
}

/** Says what was saved, and what that did to the open rows. */
export function describeSaved(ticked: ChosenPayee[], done: Learned): string {
  if (ticked.length === 0)
    return "What you left out is remembered until you close the export.";
  const renamed = ticked.filter(({ newName }) => newName !== null).length;
  const parts = [
    done.new_payees > 0 && count(done.new_payees, "new payee"),
    done.texts > 0 && count(done.texts, "text"),
    done.choices > 0 && countChoices(done.choices),
    done.possible_categories > 0 &&
      count(
        done.possible_categories,
        "possible category",
        "possible categories",
      ),
  ].filter(Boolean);
  const saved = `${count(ticked.length, "payee was", "payees were")} saved: ${parts.join(", ")}.`;
  const names =
    renamed > 0 &&
    `${count(renamed, "payee")} got another name. The list is at the top of the page.`;
  return [saved, names, whatRowsDid(done)].filter(Boolean).join(" ");
}

export const MOVED: Record<Direction, string> = {
  money_out: "Money out",
  money_in: "Money in",
};

/** Why no "always" choice is proposed. A new reason without a text does not compile. */
export const WHY_NO_CHOICE: Record<NonNullable<Choice["reason"]>, string> = {
  decide: "its category in the budget is vague, so you can choose one",
  asks_each_time: "you are asked about this payee each time",
  exists: "you have one already, and it stays",
  no_bank_row: "only the budget has such rows, not the open bank files",
  name_not_decided: "a category name of its rows is not decided yet",
  no_category: "its rows have no category that is used",
  several_categories: "its rows have several categories",
  too_few: "the budget has only one row with a category",
  archived: "its category is archived",
  does_not_suit: "the category does not suit what the bank calls these rows",
};

/** Why a name of the bank is not used. A new reason without a text does not compile. */
export const WHY_NO_TEXT: Record<
  Proposals["names_not_used"][number]["reason"],
  string
> = {
  several_payees: "The budget has several payees for it.",
  other_payee: "Your texts give it another payee, or several.",
  switched_off: "Its payee is switched off.",
  empty: "Nothing is left of this name after the cleanup.",
  wrong_name:
    "The name in the budget is empty, too long, or has unusual characters.",
};

/** Returns the places of the payees whose new names the program refused. */
export function placesOfTakenNames(error: unknown): number[] {
  if (!(error instanceof ApiError) || error.code !== "PAYEE_NAME_TAKEN")
    return [];
  return error.fields.flatMap((field) => {
    const place = /^body\.payees\.(\d+)\.new_name$/.exec(field)?.[1];
    return place === undefined ? [] : [Number(place)];
  });
}

/** Says why nothing was saved. */
export function whyNotApproved(error: unknown): string {
  switch (error instanceof ApiError && error.code) {
    case "NOT_FOUND":
      return "Nothing was saved, because the export was closed in another tab.";
    case "PAYEE_NAME_TAKEN":
      return "Nothing was saved, because other payees have some of the new names already. Choose other names.";
    case "UNKNOWN_CATEGORY":
    case "ARCHIVED_CATEGORY":
    case "CATEGORY_DOES_NOT_SUIT":
      return "Nothing was saved, because one of the categories was deleted, archived or changed in another tab. Choose another one.";
    default:
      return explain(
        error as Error,
        "Your choice",
        "something was changed in another tab. The list shows the current state, and what you chose is kept. Check it, and save again.",
      );
  }
}
