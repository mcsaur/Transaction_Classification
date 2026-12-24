import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, Category, Payee, PayeeDefault } from "@/lib/api";
import { whatSwitchingDid } from "@/lib/payee-defaults";

import { FakeProgram, openPage, payeeDefault, refuse } from "./program";

const CHECKING: Account = {
  id: "id-1",
  reference_key: "example-checking",
  name: "Checking",
  institution: "Example Bank",
  currency_code: "CAD",
  changeover_date: null,
  is_imported: true,
  is_active: true,
  revision: 1,
};
const STORE: Payee = {
  id: "store",
  name: "Example Store",
  kind: "merchant",
  ask_each_time: false,
  is_active: true,
  revision: 1,
  aliases: [],
  category_ids: [],
};
const FOOD: Category = {
  id: "food",
  name: "Food",
  kind: "expense",
  description: "",
  parent_id: null,
  template_key: null,
  is_active: true,
  revision: 1,
};
const GENERAL = "Money out, all accounts: Spending, Food";
const REFUND: PayeeDefault = {
  ...payeeDefault("store", "food"),
  id: "refund",
  direction: "money_in",
  account_id: "id-1",
  type: "refund",
  suitable_types: {
    expense: ["expense", "fee", "refund"],
    income: ["income"],
    transfer: ["transfer_candidate"],
    neutral: ["expense", "transfer_candidate"],
  },
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [CHECKING];
  program.payees = [STORE, { ...STORE, id: "other", name: "Other Store" }];
  program.categories = [
    FOOD,
    { ...FOOD, id: "fun", name: "Fun" },
    { ...FOOD, id: "pay", name: "Salary", kind: "income" },
    { ...FOOD, id: "move", name: "Savings", kind: "transfer" },
    { ...FOOD, id: "old", name: "Old", is_active: false },
  ];
  program.payeeDefaults = [payeeDefault("store", "food")];
});

const field = (name: string) => screen.getByLabelText(name);
const button = (name: string) => screen.getByRole("button", { name });
const press = async (name: string) =>
  userEvent.click(await screen.findByRole("button", { name }));
const choices = (name = "Always for this payee") =>
  within(screen.getByRole("list", { name }))
    .getAllByRole("listitem")
    .map((one) => one.textContent);
const options = (name: string) =>
  within(field(name))
    .getAllByRole("option")
    .map((one) => one.textContent);

async function open() {
  openPage(program, "#/payees");
  await screen.findByRole("button", { name: `Change choice: ${GENERAL}` });
}

describe("the list", () => {
  test("shows each choice with its place, day and exception", async () => {
    program.payeeDefaults = [
      {
        ...payeeDefault("store", "food"),
        layout_type: "transfer_candidate",
        created_on: "2025-12-15",
      },
      { ...REFUND, is_active: false, created_on: "2025-12-15" },
    ];
    await open();
    const [first, second, ...others] = choices();
    expect(first).toContain(
      `${GENERAL}Chosen on 15 December 2025. Also for rows that the bank's layout calls "Possible transfer".`,
    );
    expect(second).toContain(
      "Money in, only Checking: Refund, FoodChosen on 15 December 2025.",
    );
    expect(second).toContain("Switched off.");
    expect(others).toEqual([]);
    // The other payee has none.
    expect(screen.getAllByText("Always for this payee")).toHaveLength(1);
  });

  test("of a payee that asks each time says that rows are only filled in", async () => {
    program.payees = [{ ...STORE, ask_each_time: true }];
    await open();
    expect(choices("Filled in, and you check each row")).toHaveLength(1);
    expect(screen.queryByText("Always for this payee")).toBeNull();
  });

  test("says why a choice with an archived category does nothing", async () => {
    program.payeeDefaults = [
      payeeDefault("store", "food"),
      { ...REFUND, category_id: "old" },
    ];
    await open();
    expect(screen.getAllByText(/Its category is archived/)).toHaveLength(1);
    expect(choices()[1]).toContain("Refund, Old (archived)");
  });
});

describe("changing a choice", () => {
  test("saves another category and type", async () => {
    await open();
    await press(`Change choice: ${GENERAL}`);
    expect(field("Category")).toHaveFocus();
    expect(screen.getByText(/Rows that you confirmed do not/)).toBeVisible();
    await userEvent.selectOptions(field("Category"), "Fun");
    await userEvent.selectOptions(field("Type"), "Fee");
    await press("Save");

    expect(
      await screen.findByText("The choice for Example Store was saved."),
    ).toBeVisible();
    expect(program.changes).toEqual([
      { change: { category_id: "fun", type: "fee" }, revision: '"1"' },
    ]);
    const changed = "Money out, all accounts: Fee, Fun";
    expect(choices()[0]).toContain(changed);
  });

  test("offers only what suits the direction and the category", async () => {
    await open();
    await press(`Change choice: ${GENERAL}`);
    // No income for money out, and nothing that is archived.
    expect(options("Category")).toEqual(["Food", "Fun", "Savings"]);
    expect(options("Type")).toEqual(["Spending", "Fee", "Refund"]);
  });

  test("never changes the type by itself", async () => {
    program.payeeDefaults = [payeeDefault("store", "food"), REFUND];
    await open();
    await press("Change choice: Money in, only Checking: Refund, Food");
    await userEvent.selectOptions(field("Category"), "Salary");
    expect(field("Type")).toHaveDisplayValue("Choose");
    await press("Save");
    expect(await screen.findByText("Choose the type.")).toBeVisible();
    expect(program.changes).toEqual([]);

    await userEvent.selectOptions(field("Type"), "Income");
    await press("Save");
    await screen.findByText("The choice for Example Store was saved.");
    expect(program.changes[0]?.change).toEqual({
      category_id: "pay",
      type: "income",
    });
  });

  test("keeps an archived category until the user chooses another one", async () => {
    program.payeeDefaults = [
      payeeDefault("store", "food"),
      { ...REFUND, category_id: "old" },
    ];
    await open();
    await press(
      "Change choice: Money in, only Checking: Refund, Old (archived)",
    );
    expect(field("Category")).toHaveDisplayValue("Old (archived)");
    expect(field("Type")).toHaveDisplayValue("Refund");
    await userEvent.selectOptions(field("Category"), "Food");
    expect(options("Category")).not.toContain("Old (archived)");
  });

  test("shows a refusal at the category, and keeps the form", async () => {
    await open();
    await press(`Change choice: ${GENERAL}`);
    await userEvent.selectOptions(field("Category"), "Fun");
    program.onChangeChoice = () => refuse(409, "ARCHIVED_CATEGORY");
    await press("Save");
    expect(
      await screen.findByText(/deleted or archived in another tab/),
    ).toBeVisible();
    expect(field("Category")).toHaveDisplayValue("Fun");
  });

  test("stays open if another tab deleted the choice", async () => {
    await open();
    await press(`Change choice: ${GENERAL}`);
    program.payeeDefaults = [];
    await press("Save");
    expect(
      await screen.findByText(/because it was deleted in another tab/),
    ).toBeVisible();
    await press("Cancel");
    await waitFor(() => {
      expect(screen.queryByText("Always for this payee")).toBeNull();
    });
  });
});

test("switching says how many open rows it changed", async () => {
  program.rowsOfChoice = 3;
  await open();
  await press(`Switch off choice: ${GENERAL}`);
  expect(
    await screen.findByText(
      "The choice for Example Store was switched off. 3 open rows went back to review.",
    ),
  ).toBeVisible();
  await press(`Switch on choice: ${GENERAL}`);
  expect(
    await screen.findByText(
      "The choice for Example Store was switched on. 3 open rows became ready.",
    ),
  ).toBeVisible();
  const said = (is_active: boolean, back: number, ready: number) =>
    whatSwitchingDid(
      {
        is_active,
        category_id: "food",
        rows_back_to_review: back,
        became_ready: ready,
      },
      [FOOD],
    );
  expect(said(false, 0, 0)).toBe("No open rows went back to review.");
  expect(said(true, 0, 0)).toBe("No open rows became ready.");
  expect(said(false, 0, 1)).toBe(
    "No open rows went back to review. 1 open row became ready.",
  );
  expect(said(true, 1, 2)).toBe(
    "2 open rows became ready. 1 open row went back to review, because the bank's layout gives it another type than this choice.",
  );
});

describe("switching on a stronger choice that makes nothing ready", () => {
  const refund = "Money in, only Checking: Refund, Food";

  async function switchOn() {
    program.rowsOfChoice = 3;
    program.isSwitchingOnWorse = true;
    program.payeeDefaults = [
      payeeDefault("store", "food"),
      { ...REFUND, is_active: false },
    ];
    await open();
  }

  test("says that its category is archived, also since a moment ago", async () => {
    await switchOn();
    // In another tab. This page still shows the category as it was.
    program.categories = [{ ...FOOD, is_active: false }];
    await press(`Switch on choice: ${refund}`);
    expect(
      await screen.findByText(
        "The choice for Example Store was switched on. 3 open rows went back to review, because the category of this choice is archived. Choose another category to make them ready.",
      ),
    ).toBeVisible();
  });

  test("says that the bank's layout gives another type", async () => {
    await switchOn();
    await press(`Switch on choice: ${refund}`);
    expect(
      await screen.findByText(
        "The choice for Example Store was switched on. 3 open rows went back to review, because the bank's layout gives them another type than this choice.",
      ),
    ).toBeVisible();
  });
});

test("a choice is switched off and on again", async () => {
  await open();
  await press(`Switch off choice: ${GENERAL}`);
  expect(
    await screen.findByText(/^The choice for Example Store was switched off\./),
  ).toBeVisible();
  expect(choices()[0]).toContain("Switched off.");
  expect(choices()[0]).not.toContain("Also for rows");
  expect(button(`Switch on choice: ${GENERAL}`)).toHaveFocus();
  await press(`Switch on choice: ${GENERAL}`);
  await screen.findByText(/^The choice for Example Store was switched on\./);
  expect(program.changes.map((one) => one.change)).toEqual([
    { is_active: false },
    { is_active: true },
  ]);
});

test("a deleted choice is gone, and the payee stays", async () => {
  await open();
  await press(`Delete choice: ${GENERAL}`);
  expect(
    await screen.findByText(/^The choice for Example Store was deleted\./),
  ).toBeVisible();
  expect(screen.queryByText("Always for this payee")).toBeNull();
  expect(button("Add text to Example Store")).toHaveFocus();
  expect(program.payees).toHaveLength(2);
});

describe("bringing back a deleted choice", () => {
  const back = `Bring back choice: ${GENERAL}`;
  const OFF = "2025-12-15";

  test("restores it, and says what happened to the rows", async () => {
    program.rowsOfChoice = 3;
    program.payeeDefaults = [
      { ...payeeDefault("store", "food"), is_active: false, created_on: OFF },
    ];
    await open();
    await press(`Delete choice: ${GENERAL}`);
    expect(
      await screen.findByText(
        "The choice for Example Store was deleted. 3 open rows went back to review.",
      ),
    ).toBeVisible();
    const offer = screen.getByRole("list", {
      name: "Deleted choices for Example Store",
    });
    expect(offer).toHaveTextContent(
      `Deleted: ${GENERAL}It was switched off. 3 open rows went back to review. You can bring it back until you leave this page.`,
    );

    await press(back);
    expect(
      await screen.findByText(
        "The choice for Example Store is back as it was. 3 open rows ready again.",
      ),
    ).toBeVisible();
    expect(choices()[0]).toContain("Chosen on 15 December 2025. Switched off.");
    expect(offer).not.toBeInTheDocument();
    expect(button("Add text to Example Store")).toHaveFocus();
  });

  test("stays possible after other changes, for each of several", async () => {
    program.payeeDefaults = [payeeDefault("store", "food"), REFUND];
    await open();
    const refund = "Money in, only Checking: Refund, Food";
    await press(`Delete choice: ${GENERAL}`);
    await screen.findByText(/No open rows went back to review\.$/);
    await press(`Switch off choice: ${refund}`);
    await screen.findByText(/^The choice for Example Store was switched off\./);
    await press(`Delete choice: ${refund}`);
    await press(back);
    await screen.findByText("The choice for Example Store is back as it was.");
    await press(`Bring back choice: ${refund}`);
    await waitFor(() => {
      expect(choices()).toHaveLength(2);
    });
    expect(screen.queryByText(/^Deleted: /)).toBeNull();
    // The page has the new revision each time.
    await press(`Switch off choice: ${GENERAL}`);
    await screen.findByText(/^The choice for Example Store was switched off\./);
  });

  test("never overwrites a newer choice, and says so", async () => {
    await open();
    await press(`Delete choice: ${GENERAL}`);
    await screen.findByRole("button", { name: back });
    program.payeeDefaults = [payeeDefault("store", "fun")];
    await press(back);
    expect(
      await screen.findByText(
        "The choice was not brought back, because there is a newer choice for the same payee, direction and account. The newer one was not changed.",
      ),
    ).toHaveAttribute("role", "alert");
    expect(choices()).toHaveLength(1);
    expect(choices()[0]).toContain("Spending, Fun");
    expect(button(back)).toBeVisible();
  });

  test("says if the category was deleted", async () => {
    await open();
    await press(`Delete choice: ${GENERAL}`);
    await screen.findByRole("button", { name: back });
    program.categories = [];
    await press(back);
    expect(
      await screen.findByText(
        "The choice was not brought back, because its category was deleted.",
      ),
    ).toBeVisible();
  });

  test("says if the payee no longer exists", async () => {
    await open();
    await press(`Delete choice: ${GENERAL}`);
    await screen.findByRole("button", { name: back });
    program.payees = program.payees.filter((one) => one.id !== "store");
    await press(back);
    expect(
      await screen.findByText(
        "The choice was not brought back, because the payee no longer exists.",
      ),
    ).toHaveAttribute("role", "alert");
    await waitFor(() => {
      expect(screen.queryByText("Example Store")).toBeNull();
    });
  });

  test("ends when the user leaves the page", async () => {
    await open();
    await press(`Delete choice: ${GENERAL}`);
    await screen.findByRole("button", { name: back });
    await userEvent.click(screen.getByRole("link", { name: "Categories" }));
    await screen.findByRole("heading", { name: "Categories", level: 1 });
    await userEvent.click(screen.getByRole("link", { name: "Payees" }));
    await screen.findByText("Example Store");
    expect(screen.queryByRole("button", { name: back })).toBeNull();
  });

  test("has no problem for axe-core", async () => {
    await open();
    await press(`Delete choice: ${GENERAL}`);
    await screen.findByRole("button", { name: back });
    const { violations } = await axe.run(document, {
      rules: { "color-contrast": { enabled: false } }, // needs a real browser
    });
    expect(violations.map(({ id }) => id)).toEqual([]);
  });
});

test("a change in another tab is not overwritten", async () => {
  await open();
  program.payees = program.payees.map((one) => ({ ...one, revision: 7 }));
  program.payeeDefaults = [
    { ...payeeDefault("store", "fun"), payee_revision: 7 },
  ];
  await press(`Delete choice: ${GENERAL}`);
  const refusal = await screen.findByText(
    "The choice was not deleted, because the payee was changed in another tab. The list shows the current state.",
  );
  expect(refusal).toHaveAttribute("role", "alert");
  expect(choices()[0]).toContain("Spending, Fun");

  // The next change takes the message away.
  await press("Switch off choice: Money out, all accounts: Spending, Fun");
  await screen.findByText(/^The choice for Example Store was switched off\./);
  expect(refusal).not.toBeInTheDocument();
});

test("several changes of one payee in a row are never refused", async () => {
  program.payeeDefaults = [payeeDefault("store", "food"), REFUND];
  await open();
  const refund = "Money in, only Checking: Refund, Food";

  await press(`Switch off choice: ${GENERAL}`);
  await screen.findByText(/^The choice for Example Store was switched off\./);
  await press(`Change choice: ${refund}`);
  await userEvent.selectOptions(field("Category"), "Fun");
  await press("Save");
  await screen.findByText("The choice for Example Store was saved.");
  await press(`Delete choice: ${GENERAL}`);
  await screen.findByText(/^The choice for Example Store was deleted\./);
  await press("Change Example Store");
  await userEvent.click(field("Ask each time"));
  await press("Save");
  await screen.findByText("Example Store was saved.");
  await press("Delete choice: Money in, only Checking: Refund, Fun");
  await screen.findByText(/^The choice for Example Store was deleted\./);

  expect(program.changes.map((one) => one.revision)).toEqual([
    '"1"',
    '"2"',
    '"3"',
    '"4"',
    '"5"',
  ]);
  expect(screen.queryByText(/changed in another tab/)).toBeNull();
});

test("axe-core finds no problem in the list and the form", async () => {
  program.payeeDefaults = [
    payeeDefault("store", "food"),
    { ...REFUND, category_id: "old" },
  ];
  await open();
  await press(`Change choice: ${GENERAL}`);
  const { violations } = await axe.run(document, {
    rules: { "color-contrast": { enabled: false } }, // needs a real browser
  });
  expect(violations.map(({ id, nodes }) => [id, nodes[0]?.html])).toEqual([]);
});
