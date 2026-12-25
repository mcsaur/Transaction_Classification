import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  ApiError,
  approveProposals,
  getProposals,
  type Learned,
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

/** Returns what could be learned from the open export. */
export function useProposals() {
  return useQuery({
    queryKey: ["proposals"],
    queryFn: getProposals,
    gcTime: 0, // they come from the export and the bank files
  });
}

/** Saves the approved payees together. The list is new when it is done. */
export function useApprove() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      payees,
      revision,
    }: {
      payees: PayeeToApprove[];
      revision: number;
    }) => approveProposals(payees, revision),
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
  kind?: Proposal["kind"];
  /** Undefined: as usual for the kind. */
  asks?: boolean | undefined;
  /** The texts (by their key) and possible categories (by their ID) that are left out. */
  leftOut?: ReadonlySet<string>;
  /** The category of the "always" choice for a direction. Empty: no choice. */
  picked?: Partial<Record<Direction, string>>;
}

/** A payee with what is selected for it now. */
export interface ChosenPayee {
  one: Proposal;
  isTicked: boolean;
  /** Whether what is selected can be saved: a payee needs a text that finds it. */
  canSave: boolean;
  kind: Proposal["kind"];
  asks: boolean;
  texts: Text[];
  /** Empty for a payee that is asked about each time. */
  choices: { direction: Direction; category_id: string }[];
  categories: string[];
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

/** What is selected for a payee. `isSaved`: something was left out when it was saved here. */
export function withChanges(
  one: Proposal,
  changes: PayeeChanges = {},
  isSaved = false,
): ChosenPayee {
  const kind = changes.kind ?? one.kind;
  const asks =
    changes.asks ??
    (changes.kind
      ? asksEachTime(changes.kind, one.ask_each_time)
      : one.ask_each_time);
  const isIn = (key: string) => !changes.leftOut?.has(key);
  const texts = one.texts.filter((text) => isIn(keyOf(text)));
  const choices = one.choices.flatMap((choice) => {
    const { direction } = choice;
    const category_id = changes.picked?.[direction] ?? choice.category_id ?? "";
    return asks || !canChoose(choice) || category_id === ""
      ? []
      : [{ direction, category_id }];
  });
  const categories =
    asks || kind === "person"
      ? []
      : one.categories.map((some) => some.category_id).filter(isIn);
  const canSave =
    texts.length > 0 ||
    (one.is_recognized && choices.length + categories.length > 0);
  const isTicked =
    canSave && (changes.isTicked ?? (!isSaved && !fitsOthers(one)));
  return {
    one,
    isTicked,
    canSave,
    kind,
    asks,
    texts,
    choices,
    categories,
  };
}

/** Whether leaving the page would lose something that the user did. */
export function isChanged(now: ChosenPayee, isSaved: boolean): boolean {
  const first = withChanges(now.one, {}, isSaved);
  return JSON.stringify(now) !== JSON.stringify(first);
}

/** What is sent for a payee. */
export function toApprove(chosen: ChosenPayee): PayeeToApprove {
  const { one, kind, asks, texts, choices, categories } = chosen;
  return {
    name: one.name,
    ...(one.payee_id === null && { kind, ask_each_time: asks }),
    texts: texts.map(({ text }) => text),
    choices,
    category_ids: categories,
  };
}

/** The payees in the order in which they are shown. The program puts the most rows first. */
export function inGroups(payees: Proposal[], saved: ReadonlySet<string>) {
  const groups = {
    look: [] as Proposal[],
    always: [] as Proposal[],
    others: [] as Proposal[],
    leftOut: [] as Proposal[],
  };
  for (const one of payees) groups[groupOf(one, saved.has(one.name))].push(one);
  return groups;
}

function groupOf(one: Proposal, isSaved: boolean) {
  if (isSaved) return "leftOut";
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
export function describeSaved(payees: number, done: Learned): string {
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
  const saved = `${count(payees, "payee was", "payees were")} saved: ${parts.join(", ")}.`;
  return [saved, whatRowsDid(done)].filter(Boolean).join(" ");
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

/** Says why nothing was saved. */
export function whyNotApproved(error: unknown): string {
  switch (error instanceof ApiError && error.code) {
    case "NOT_FOUND":
      return "Nothing was saved, because the export was closed in another tab.";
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
