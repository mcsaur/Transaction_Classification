import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Category, Proposal } from "@/lib/api";

import { withChanges } from "@/lib/proposals";
import {
  FakeProgram,
  newFile,
  openPage,
  proposal,
  proposedText,
  refuse,
} from "./program";

const FOOD: Category = {
  id: "food",
  name: "Food",
  description: "",
  kind: "expense",
  parent_id: null,
  template_key: null,
  is_active: true,
  revision: 1,
};
const TOYS = { ...FOOD, id: "toys", name: "Toys" };
const WAGES: Category = { ...FOOD, id: "wages", name: "Wages", kind: "income" };
const OLD = { ...FOOD, id: "old", name: "Old", is_active: false };

type Choice = Proposal["choices"][number];

/** Money out that is always for food. */
function always(changes: Partial<Choice> = {}): Choice {
  return {
    direction: "money_out",
    entries: 5,
    type: "expense",
    category_id: "food",
    reason: null,
    suitable_kinds: ["expense", "neutral"],
    is_left_out: false,
    ...changes,
  };
}

const VAGUE = always({ type: null, category_id: null, reason: "decide" });

/** A shared start that would fit one more name. */
const START = proposedText("game", {
  text: { match: "prefix", text: "game", institution: "Example Bank" },
  names: ["game one", "game two"],
  also_fits: ["game over"],
});

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.session.history_name = "budget.csv";
  program.categories = [FOOD, TOYS, WAGES, OLD];
});

async function open(...payees: Proposal[]) {
  program.proposals.payees = payees;
  openPage(program, "#/budget/payees");
  await screen.findByRole("form", { name: "Payees" });
}

function tick(name: string) {
  return screen.getByRole<HTMLInputElement>("checkbox", { name });
}

function select(name: string) {
  return screen.getByRole<HTMLSelectElement>("combobox", { name });
}

function saveButton() {
  return screen.getByRole("button", { name: /^Save/ });
}

function change(name: string) {
  return userEvent.click(
    screen.getByRole("button", { name: `Change ${name}` }),
  );
}

/** The payees that the page sent last. */
function sent() {
  return program.approvals.at(-1)?.payees;
}

describe("the list", () => {
  test("is reached from the export", async () => {
    program.session.files = [
      {
        ...newFile("file-1", "bank.csv"),
        account_id: "account-1",
      },
    ];
    openPage(program, "#/budget");
    await userEvent.click(
      await screen.findByRole("link", { name: "Choose the payees" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Payees of your budget" }),
    ).toHaveFocus();
  });

  test("without bank files, there is no way to it", async () => {
    program.session.files = [];
    openPage(program, "#/budget");
    await screen.findByText(/nothing to compare/);
    expect(
      screen.queryByRole("link", { name: "Choose the payees" }),
    ).toBeNull();
  });

  test("shows first what needs a look, then the choices, then the rest", async () => {
    await open(
      proposal("Plain", { rows: 90 }),
      proposal("Always A", { rows: 80, choices: [always()] }),
      proposal("Vague", { rows: 7, choices: [VAGUE] }),
      proposal("Always B", { rows: 6, choices: [always()] }),
      proposal("Games", { rows: 5, texts: [START] }),
    );

    expect(
      screen
        .getAllByRole("heading", { level: 2 })
        .map((one) => one.textContent),
    ).toEqual([
      "Look at these first (2)",
      "With an \u201calways\u201d choice (2)",
      "Others (1)",
    ]);
    expect(
      screen
        .getAllByRole("button", { name: /^Change/ })
        .map((one) => one.getAttribute("aria-label")),
    ).toEqual([
      "Change Vague",
      "Change Games",
      "Change Always A",
      "Change Always B",
      "Change Plain",
    ]);
  });

  test("everything is ticked, except a start that fits other names too", async () => {
    await open(
      proposal("Shop", { choices: [always()] }),
      proposal("Plain"),
      proposal("Games", { texts: [START] }),
    );

    expect(tick("Shop")).toBeChecked();
    expect(tick("Plain")).toBeChecked();
    expect(tick("Games")).not.toBeChecked();
    expect(screen.getByText(/would also fit 1 other name/)).toHaveTextContent(
      "without a payee: game over. Tick this payee only if they belong to it.",
    );
    expect(saveButton()).toHaveTextContent(
      'Save 2 payees, 1 with an "always" choice',
    );
    expect(
      screen.getByText("Money out: always Food (5 rows in the budget)"),
    ).toBeVisible();
    expect(screen.getByText('"plain", Example Bank')).toBeVisible();

    await userEvent.click(tick("Games"));
    await userEvent.click(tick("Shop"));
    expect(saveButton()).toHaveTextContent(/^Save 2 payees$/);
  });

  test("says what is missing before it, and where to add it", async () => {
    program.proposals.category_names_not_decided = 2;
    program.proposals.cash_rows = 4;
    program.proposals.cash_payee_missing = true;
    await open();

    expect(screen.getByText(/2 category names are not/)).toBeVisible();
    expect(
      screen.getByRole("link", { name: "Decide about the category names" }),
    ).toHaveAttribute("href", "#/budget/categories");
    const cash = screen.getByText(/4 rows are about cash/);
    expect(within(cash).getByRole("link")).toHaveAttribute("href", "#/payees");
    expect(screen.getByText(/There is nothing to learn/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Save/ })).toBeNull();
  });

  test("a missing payee for cash is named also if all names are decided", async () => {
    program.proposals.cash_rows = 1;
    program.proposals.cash_payee_missing = true;
    await open(proposal("Shop"));
    expect(screen.getByText(/1 row is about cash/)).toBeVisible();
    expect(screen.queryByText(/not decided/)).toBeNull();
    expect(screen.queryByText(/would also fit/)).toBeNull();
  });

  test("cash rows with a payee need no note", async () => {
    program.proposals.cash_rows = 4;
    await open(proposal("Shop"));
    expect(screen.queryByText(/about cash/)).toBeNull();
    expect(screen.queryByText(/not decided/)).toBeNull();
  });

  test("names without a proposal are named with the reason", async () => {
    program.proposals.names_not_used = [
      {
        name: "corner",
        institution: "Example Bank",
        rows: 2,
        reason: "several_payees",
        payees: ["Baker", "Butcher"],
      },
    ];
    program.proposals.names_not_used_not_shown = 1;
    program.proposals.payees_not_shown = 3;
    await open(proposal("Shop"));

    expect(screen.getByText(/3 more payees/)).toBeVisible();
    await userEvent.click(screen.getByText(/2 names of your banks/));
    expect(screen.getByText(/^corner/)).toHaveTextContent(
      "corner (2 rows): The budget has several payees for it. In the budget: Baker, Butcher.",
    );
    expect(screen.getByText("and 1 more name")).toBeVisible();
  });

  test("axe-core finds no problem", async () => {
    await open(
      proposal("Shop", {
        choices: [always()],
        categories: [{ category_id: "toys", entries: 2, is_left_out: false }],
      }),
      proposal("Games", { texts: [START], choices: [VAGUE] }),
    );
    await change("Shop");
    const { violations } = await axe.run(document.body, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  });
});

describe("saving", () => {
  test("sends what is ticked as it was proposed", async () => {
    program.learned = { became_ready: 8 };
    await open(
      proposal("Shop", {
        choices: [always()],
        categories: [
          { category_id: "toys", entries: 2, is_left_out: false },
          { category_id: "food", entries: 1, is_left_out: false },
        ],
      }),
      proposal("Known", { payee_id: "payee-1", ask_each_time: true }),
      proposal("Later"),
    );
    await userEvent.click(tick("Later"));
    await userEvent.click(tick("Food (1 row)"));
    await userEvent.click(saveButton());

    expect(await screen.findByText(/were saved/)).toHaveTextContent(
      '2 payees were saved: 1 new payee, 2 texts, 1 "always" choice, 1 possible category. 8 open rows became ready.',
    );
    expect(program.approvals[0]?.revision).toBe('"1"');
    const text = { match: "exact", institution: "Example Bank" };
    expect(sent()).toEqual([
      {
        name: "Shop",
        kind: "merchant",
        ask_each_time: false,
        texts: [{ ...text, text: "shop" }],
        choices: [{ direction: "money_out", category_id: "food" }],
        category_ids: ["toys"],
      },
      // What is saved already keeps its kind.
      {
        name: "Known",
        texts: [{ ...text, text: "known" }],
        choices: [],
        category_ids: [],
      },
    ]);

    // The others wait, and are saved with the new state.
    expect(screen.queryByRole("checkbox", { name: "Shop" })).toBeNull();
    expect(tick("Later")).not.toBeChecked();
    await userEvent.click(tick("Later"));
    await userEvent.click(saveButton());
    // The button is gone with the last payee, so the focus goes to the message.
    expect(await screen.findByText(/^1 payee was saved/)).toHaveFocus();
    expect(program.approvals[1]?.revision).toBe('"2"');
  });

  test("what was left out stays in the list, but is not ticked again", async () => {
    const some = { category_id: "toys", entries: 2, is_left_out: false };
    program.stays = [
      proposal("Shop", {
        payee_id: "payee-1",
        texts: [],
        categories: [some],
        is_recognized: true,
      }),
    ];
    await open(proposal("Shop", { categories: [some] }));
    await userEvent.click(tick("Toys (2 rows)"));
    await userEvent.click(saveButton());

    expect(
      await screen.findByRole("heading", {
        name: "What you left out (1)",
      }),
    ).toBeVisible();
    expect(tick("Shop")).not.toBeChecked();
    expect(saveButton()).toHaveTextContent(/^Save$/);
    await userEvent.click(saveButton());
    expect(screen.getByText(/No payee is ticked/)).toHaveRole("alert");
    expect(program.approvals).toHaveLength(1);

    // Nothing is unsaved, so leaving asks nothing.
    await userEvent.click(screen.getByRole("link", { name: "Payees" }));
    await screen.findByRole("heading", { name: "Payees" });
  });

  test("a category for a vague name can be chosen, among those that suit", async () => {
    await open(
      proposal("Games", {
        payee_id: "payee-1",
        texts: [],
        is_recognized: true,
        choices: [VAGUE],
      }),
    );
    // Without a category, there is nothing to save.
    expect(tick("Games")).not.toBeChecked();
    expect(tick("Games")).toBeDisabled();
    expect(tick("Games")).toHaveAccessibleDescription(/Nothing is selected/);

    const category = select("Money out of Games: always");
    expect(
      within(category)
        .getAllByRole("option")
        .map((one) => one.textContent),
    ).toEqual(["No \u201calways\u201d choice", "Food", "Toys"]);
    await userEvent.selectOptions(category, "toys");

    expect(tick("Games")).toBeChecked();
    expect(saveButton()).toHaveTextContent('1 with an "always" choice');
    await userEvent.click(saveButton());
    await screen.findByText(/was saved/);
    expect(sent()?.[0]?.choices).toEqual([
      { direction: "money_out", category_id: "toys" },
    ]);
  });

  test("a category does not tick a payee whose start fits others", async () => {
    await open(proposal("Games", { texts: [START], choices: [VAGUE] }));
    await userEvent.selectOptions(select("Money out of Games: always"), "toys");
    expect(tick("Games")).not.toBeChecked();
    expect(tick("Games")).toBeEnabled();
  });

  test("the proposed choice can be changed or left out", async () => {
    await open(proposal("Shop", { choices: [always()] }));
    await change("Shop");
    const category = select("Money out of Shop: always");
    expect(category).toHaveDisplayValue("Food");
    await userEvent.selectOptions(category, "");
    expect(saveButton()).toHaveTextContent(/^Save 1 payee$/);
    await userEvent.selectOptions(category, "toys");
    await change("Shop");
    expect(screen.getByText(/Money out: always Toys/)).toBeVisible();
  });

  test("a new payee needs a text, and a person gets no categories", async () => {
    await open(
      proposal("Alex", {
        texts: [proposedText("alex"), proposedText("alex e")],
        choices: [always()],
        categories: [{ category_id: "toys", entries: 2, is_left_out: false }],
      }),
    );
    await change("Alex");
    await userEvent.selectOptions(select("Kind of Alex"), "person");
    expect(tick("Ask each time")).toBeChecked();
    expect(screen.queryByRole("checkbox", { name: /Toys/ })).toBeNull();
    expect(screen.getByText(/you are asked about this payee/)).toBeVisible();
    await userEvent.click(tick('"alex", Example Bank'));
    await userEvent.click(saveButton());
    await screen.findByText(/was saved/);
    expect(sent()).toEqual([
      {
        name: "Alex",
        kind: "person",
        ask_each_time: true,
        texts: [
          { match: "exact", text: "alex e", institution: "Example Bank" },
        ],
        choices: [],
        category_ids: [],
      },
    ]);
  });

  test("without its last text, a new payee cannot be saved", async () => {
    await open(proposal("Shop", { choices: [always()] }));
    await change("Shop");
    await userEvent.click(tick('"shop", Example Bank'));
    expect(tick("Shop")).toBeDisabled();
    expect(tick("Shop")).not.toBeChecked();
    expect(tick("Shop")).toHaveAccessibleDescription(/without a text/);
  });

  test("the kind decides whether to ask, and the user can change it", async () => {
    await open(proposal("Alex", { choices: [always()] }));
    await change("Alex");
    await userEvent.selectOptions(select("Kind of Alex"), "person");
    await userEvent.click(tick("Ask each time"));
    expect(select("Money out of Alex: always")).toHaveDisplayValue("Food");
    // Another kind starts with what is usual for it.
    await userEvent.selectOptions(select("Kind of Alex"), "payment_service");
    expect(tick("Ask each time")).toBeChecked();
    await userEvent.selectOptions(select("Kind of Alex"), "merchant");
    expect(tick("Ask each time")).not.toBeChecked();
  });

  test("says why there is no choice", async () => {
    await open(
      proposal("Shop", {
        choices: [always({ reason: "too_few", category_id: null, type: null })],
      }),
    );
    await change("Shop");
    expect(screen.getByText(/only one row with a category/)).toBeVisible();
  });
});

describe("what is ticked at first", () => {
  test("is what the program says", async () => {
    await open(
      proposal("Shop", { is_ticked_at_first: false }),
      proposal("Games", { texts: [START], is_ticked_at_first: true }),
    );
    expect(tick("Shop")).not.toBeChecked();
    expect(tick("Games")).toBeChecked();
  });

  test("the first part that is wanted ticks the payee", async () => {
    const some = { category_id: "toys", entries: 2, is_left_out: true };
    const saved = {
      payee_id: "payee-1",
      texts: [],
      categories: [some],
      is_recognized: true,
      is_ticked_at_first: false,
    };
    await open(
      proposal("Shop", saved),
      proposal("Later", { ...saved, is_left_out: true }),
    );
    const [ofShop, ofLater] = screen.getAllByRole("checkbox", { name: /Toys/ });
    expect(tick("Shop")).toBeDisabled();
    if (!ofShop || !ofLater) throw new Error("Both have the category.");
    await userEvent.click(ofShop);
    await userEvent.click(ofLater);
    expect(tick("Shop")).toBeChecked();
    // The user left out this payee itself.
    expect(tick("Later")).not.toBeChecked();
  });
});

describe("another name", () => {
  const nameOf = (name: string) =>
    screen.getByRole<HTMLInputElement>("textbox", { name: `Name of ${name}` });

  async function rename(name: string, next: string) {
    await userEvent.clear(nameOf(name));
    if (next) await userEvent.type(nameOf(name), next);
  }

  test("is saved, and the page reminds of it", async () => {
    await open(proposal("SHOP 1 INC"), proposal("Later"));
    await change("SHOP 1 INC");
    await rename("SHOP 1 INC", " Shop ");
    expect(tick("Shop")).toHaveAccessibleDescription(
      /^In the budget: SHOP 1 INC\. 3 rows/,
    );
    await userEvent.click(tick("Later"));
    await userEvent.click(saveButton());

    expect(await screen.findByText(/was saved/)).toHaveTextContent(
      "1 payee got another name. The list is at the top of the page.",
    );
    expect(sent()?.[0]).toMatchObject({
      name: "SHOP 1 INC",
      new_name: "Shop",
    });
    const list = screen.getByRole("region", {
      name: "Rename this payee in your budget program too",
    });
    expect(within(list).getByRole("listitem")).toHaveTextContent(
      "SHOP 1 INC is now Shop",
    );
  });

  test("the same name is no change, and a saved payee keeps its name", async () => {
    await open(
      proposal("Shop"),
      proposal("KNOWN", { name: "Known", payee_id: "payee-1" }),
    );
    await change("Shop");
    await rename("Shop", "Shop");
    await change("Known");
    expect(screen.queryByRole("textbox", { name: /known/i })).toBeNull();
    await userEvent.click(saveButton());
    await screen.findByText(/were saved/);
    expect(sent()?.[0]).not.toHaveProperty("new_name");
    expect(sent()?.[1]?.name).toBe("KNOWN");
    expect(screen.queryByRole("region", { name: /Rename/ })).toBeNull();
  });

  test("a name that is taken is refused at its payee", async () => {
    program.onApprove = () =>
      Response.json(
        {
          code: "PAYEE_NAME_TAKEN",
          errors: [{ field: "body.payees.1.new_name", code: "name_taken" }],
        },
        { status: 409 },
      );
    await open(proposal("First"), proposal("SHOP"), proposal("Third"));
    await change("SHOP");
    await rename("SHOP", "Third");
    await change("SHOP"); // closed, so it has to open again
    await userEvent.click(saveButton());

    expect(await screen.findByText(/have some of the new names/)).toHaveRole(
      "alert",
    );
    expect(nameOf("SHOP")).toHaveFocus();
    expect(nameOf("SHOP")).toBeInvalid();
    expect(nameOf("SHOP")).toHaveAccessibleDescription(/cannot be joined yet/);
    await userEvent.type(nameOf("SHOP"), "s");
    expect(nameOf("SHOP")).toBeValid();
    program.onApprove = null;
    await userEvent.click(saveButton());
    await screen.findByText(/were saved/);
  });

  test("an empty name is not sent", async () => {
    await open(proposal("Shop"));
    await change("Shop");
    await rename("Shop", "");
    await userEvent.click(saveButton());
    expect(screen.getByText(/needs a name/)).toHaveRole("alert");
    expect(nameOf("Shop")).toHaveFocus();
    expect(nameOf("Shop")).toHaveAccessibleDescription(/Enter a name/);
    expect(program.approvals).toEqual([]);
  });
});

describe("what was left out", () => {
  test("is sent for all payees, also those that are not saved now", async () => {
    await open(
      proposal("Shop", {
        choices: [always()],
        categories: [
          { category_id: "toys", entries: 2, is_left_out: false },
          { category_id: "food", entries: 1, is_left_out: false },
        ],
      }),
      proposal("Kiosk", {
        texts: [proposedText("kiosk"), proposedText("kiosk b")],
      }),
      proposal("Later"),
      proposal("Games", { texts: [START], choices: [VAGUE] }),
    );
    await change("Shop");
    await userEvent.selectOptions(select("Money out of Shop: always"), "");
    await userEvent.click(tick("Food (1 row)"));
    await change("Kiosk");
    await userEvent.click(tick('"kiosk b", Example Bank'));
    await userEvent.click(tick("Later"));
    await userEvent.click(saveButton());
    await screen.findByText(/were saved/);

    const nothing = {
      is_left_out: false,
      texts: [],
      directions: [],
      category_ids: [],
    };
    // Nobody has decided about "Games" yet.
    expect(program.approvals[0]?.left_out).toEqual([
      {
        ...nothing,
        name: "Shop",
        directions: ["money_out"],
        category_ids: ["food"],
      },
      {
        ...nothing,
        name: "Kiosk",
        texts: [
          { match: "exact", text: "kiosk b", institution: "Example Bank" },
        ],
      },
      { ...nothing, name: "Later", is_left_out: true },
    ]);
  });

  test("is not ticked on the next visit, and can be ticked again", async () => {
    await open(proposal("Shop"), proposal("Later"));
    await userEvent.click(tick("Later"));
    await userEvent.click(saveButton());
    await screen.findByText(/was saved/);
    await userEvent.click(
      screen.getByRole("link", { name: "Back to the export" }),
    );
    await screen.findByRole("heading", { name: "Learn from a budget" });
    expect(screen.queryByRole("alertdialog")).toBeNull();
    window.location.hash = "#/budget/payees";

    await screen.findByRole("heading", { name: "What you left out (1)" });
    expect(tick("Later")).not.toBeChecked();
    await userEvent.click(tick("Later"));
    await userEvent.click(saveButton());
    await screen.findByText(/was saved/);
    expect(program.approvals[1]).toMatchObject({
      payees: [{ name: "Later" }],
      // Said explicitly, because it was left out before.
      left_out: [{ name: "Later", is_left_out: false }],
    });
  });

  test("can be remembered without saving a payee", async () => {
    await open(proposal("Shop"));
    await userEvent.click(tick("Shop"));
    expect(saveButton()).toHaveTextContent(/^Save$/);
    await userEvent.click(saveButton());
    expect(
      await screen.findByText(/remembered until you close the export/),
    ).toBeVisible();
    expect(program.approvals[0]).toMatchObject({
      payees: [],
      left_out: [{ name: "Shop", is_left_out: true }],
    });
    // A second time, there is nothing new.
    await userEvent.click(saveButton());
    expect(screen.getByText(/No payee is ticked/)).toBeVisible();
    expect(program.approvals).toHaveLength(1);
  });

  test("each part stays as it was left", async () => {
    await open(
      proposal("Shop", {
        texts: [
          proposedText("shop"),
          proposedText("shop b", { is_left_out: true }),
        ],
        choices: [always({ is_left_out: true })],
        categories: [
          { category_id: "toys", entries: 2, is_left_out: true },
          { category_id: "food", entries: 1, is_left_out: false },
        ],
      }),
    );
    // There is something else to save, so it is not in the last group.
    expect(screen.queryByRole("heading", { name: /left out/ })).toBeNull();
    expect(tick("Shop")).toBeChecked();
    await change("Shop");
    expect(tick('"shop b", Example Bank')).not.toBeChecked();
    expect(select("Money out of Shop: always")).toHaveDisplayValue(/^No/);
    expect(tick("Toys (2 rows)")).not.toBeChecked();
    expect(tick("Food (1 row)")).toBeChecked();
    await userEvent.click(tick("Toys (2 rows)"));
    await userEvent.click(saveButton());
    await screen.findByText(/was saved/);
    expect(program.approvals[0]?.left_out[0]?.category_ids).toEqual([]);
    expect(sent()?.[0]?.category_ids).toEqual(["toys", "food"]);
  });

  test("a payee that was never ticked is not left out", async () => {
    await open(proposal("Games", { texts: [START] }));
    await userEvent.click(tick("Games"));
    await userEvent.click(tick("Games"));
    await userEvent.click(saveButton());
    expect(screen.getByText(/No payee is ticked/)).toBeVisible();
    expect(program.approvals).toEqual([]);
  });

  test("a payee that another tab saved keeps its name", () => {
    const typed = { name: "Shop" };
    const saved = proposal("SHOP", { payee_id: "payee-1" });
    expect(withChanges(proposal("SHOP"), typed).newName).toBe("Shop");
    expect(withChanges(saved, typed).newName).toBeNull();
  });

  test("a choice that is not possible at the moment stays left out", async () => {
    await open(
      proposal("Shop", {
        choices: [always({ reason: "no_bank_row", is_left_out: true })],
      }),
    );
    await userEvent.click(saveButton());
    await screen.findByText(/was saved/);
    expect(program.approvals[0]?.left_out).toMatchObject([
      { name: "Shop", directions: ["money_out"] },
    ]);
  });

  test("a vague category that was not chosen counts once the payee is saved", async () => {
    await open(proposal("Games", { choices: [VAGUE] }));
    await userEvent.click(saveButton());
    await screen.findByText(/was saved/);
    expect(program.approvals[0]?.left_out).toMatchObject([
      { name: "Games", directions: ["money_out"] },
    ]);
  });
});

describe("another tab", () => {
  test("after a refusal, the changes stay and can be saved", async () => {
    await open(proposal("Shop"), proposal("Later"));
    await userEvent.click(tick("Later"));
    program.somethingChanged();
    await userEvent.click(saveButton());

    expect(await screen.findByText(/changed in another tab/)).toHaveRole(
      "alert",
    );
    expect(tick("Later")).not.toBeChecked();
    await userEvent.click(saveButton());
    await screen.findByText(/was saved/);
    expect(program.approvals).toHaveLength(2);
    expect(sent()).toHaveLength(1);
  });

  test("a category that is archived by now is named", async () => {
    program.onApprove = () => refuse(409, "ARCHIVED_CATEGORY");
    await open(proposal("Shop", { choices: [always()] }));
    await change("Shop");
    program.categories = [{ ...FOOD, is_active: false }, TOYS];
    await userEvent.click(saveButton());

    expect(await screen.findByText(/deleted, archived/)).toHaveRole("alert");
    expect(select("Money out of Shop: always")).toHaveDisplayValue(
      "Food (archived)",
    );
  });

  test("an export that was closed says so", async () => {
    program.session.history_name = null;
    openPage(program, "#/budget/payees");
    expect(
      await screen.findByText("No export of a budget is open."),
    ).toBeVisible();
  });
});

describe("leaving", () => {
  function leave() {
    return userEvent.click(screen.getByRole("link", { name: "Payees" }));
  }

  test("asks only if something is changed", async () => {
    await open(proposal("Shop"), proposal("Games", { texts: [START] }));
    await change("Shop"); // only looking
    await userEvent.click(tick("Shop"));
    await leave();
    const question = await screen.findByRole("alertdialog");
    await userEvent.click(
      within(question).getByRole("button", { name: "Cancel" }),
    );
    expect(tick("Shop")).not.toBeChecked();

    // As it was at first again.
    await userEvent.click(tick("Shop"));
    await leave();
    await screen.findByRole("heading", { name: "Payees" });
    await waitFor(() => {
      expect(screen.queryByRole("alertdialog")).toBeNull();
    });
  });

  test("asks for each kind of change", async () => {
    await open(proposal("Shop"));
    await change("Shop");
    await userEvent.selectOptions(select("Kind of Shop"), "other");
    await leave();
    expect(await screen.findByRole("alertdialog")).toBeVisible();
  });
});
