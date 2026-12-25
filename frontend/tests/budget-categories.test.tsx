import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Category } from "@/lib/api";

import { categoryName, FakeProgram, openPage, refuse } from "./program";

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
const SNACKS = { ...FOOD, id: "snacks", name: "Snacks", parent_id: "food" };
const OLD = { ...FOOD, id: "old", name: "Old", is_active: false };

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.session.history_name = "budget.csv";
  program.categories = [FOOD, SNACKS, OLD];
});

async function open() {
  openPage(program, "#/budget/categories");
  await screen.findByRole("form", { name: "Category names" });
}

function select(name: string) {
  return screen.getByRole<HTMLSelectElement>("combobox", { name });
}

function options(name: string) {
  return within(select(name))
    .getAllByRole("option")
    .map((one) => one.textContent);
}

function save() {
  return userEvent.click(screen.getByRole("button", { name: "Save" }));
}

/** What the page sent last. */
function sent() {
  return program.nameChoices.at(-1)?.choices;
}

test("the next step is the payees", async () => {
  program.categoryNames = [categoryName("Shop")];
  await open();
  await userEvent.click(screen.getByRole("link", { name: /to the payees/ }));
  expect(
    await screen.findByRole("heading", { name: "Payees of your budget" }),
  ).toHaveFocus();
});

describe("the list", () => {
  test("is reached from the export, in the order of the program", async () => {
    program.history.category_names = 2;
    program.categoryNames = [
      categoryName("Shop", { rows: 1200 }),
      categoryName("Gifts", { rows: 1 }),
    ];
    openPage(program, "#/budget");
    expect(
      await screen.findByText("The export has 2 category names."),
    ).toBeVisible();

    await userEvent.click(
      screen.getByRole("link", { name: "Decide about the category names" }),
    );

    expect(
      await screen.findByRole("heading", {
        name: "Category names of your budget",
      }),
    ).toHaveFocus();
    await screen.findByRole("form");
    expect(
      screen
        .getAllByRole("combobox")
        .map((one) => one.closest("li")?.textContent),
    ).toEqual([
      expect.stringContaining("1,200 rows"),
      expect.stringContaining("1 row"),
    ]);
  });

  test("only suggestions are selected, never adding", async () => {
    program.categoryNames = [
      categoryName("food:snacks", {
        cannot_add: "exists",
        suggested: { action: "use", category_id: "snacks" },
      }),
      categoryName("Unknown", {
        suggested: { action: "ignore", category_id: null },
      }),
      categoryName("Shop"),
    ];
    await open();

    expect(select("food:snacks")).toHaveDisplayValue("Food: Snacks");
    expect(select("Unknown")).toHaveDisplayValue("Ignore");
    expect(select("Shop")).toHaveDisplayValue("Not decided yet");
    expect(screen.getByText("1 name is still open.")).toBeVisible();
    // An archived category is not offered, and an existing one cannot be added again.
    expect(options("Shop")).toEqual([
      "Not decided yet",
      "Add as a new category",
      "Decide for each payee",
      "Ignore",
      "Food",
      "Food: Snacks",
    ]);
    expect(options("food:snacks")).not.toContain("Add as a new category");
  });

  test.each([
    ["misplaced_colon", /colon is in the wrong place/],
    ["too_many_levels", /more than two levels/],
    ["forbidden_character", /square brackets/],
    ["too_long", /too long/],
    ["archived", /archived/],
  ] as const)("says why a name cannot be added: %s", async (why, text) => {
    program.categoryNames = [categoryName("Wrong", { cannot_add: why })];
    await open();

    expect(select("Wrong")).toHaveAccessibleDescription(text);
    expect(options("Wrong")).not.toContain("Add as a new category");
    expect(options("Wrong")).toContain("Ignore");
  });

  test("offers the starter list first if there are no categories", async () => {
    program.categories = [];
    program.categoryNames = [categoryName("Shop")];
    await open();

    expect(screen.getByText(/You have no categories yet/)).toBeVisible();
  });

  test("says that there are no names", async () => {
    await open().catch(() => undefined);
    expect(
      await screen.findByText("The export has no category names."),
    ).toBeVisible();
  });

  test("without an export, it leads back", async () => {
    program.session.history_name = null;
    openPage(program, "#/budget/categories");

    expect(
      await screen.findByText("No export of a budget is open."),
    ).toBeVisible();
    expect(
      screen.getByRole("link", { name: "Back to the export" }),
    ).toHaveAttribute("href", "#/budget");
  });

  test("says how many names are not shown", async () => {
    program.categoryNames = [categoryName("Shop")];
    program.namesNotShown = 3;
    await open();

    expect(screen.getByText(/3 more names cannot be decided/)).toBeVisible();
  });

  test("axe-core finds no problem", async () => {
    program.categoryNames = [
      categoryName("Home:Garden", { also_adds: "Home", kind: null }),
      categoryName("Wrong", { cannot_add: "too_long" }),
    ];
    await open();
    await userEvent.selectOptions(select("Home:Garden"), "add");
    await save();

    const { violations } = await axe.run(document, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  });
});

describe("saving", () => {
  test("sends all four choices together, and leaves out what is open", async () => {
    program.categoryNames = [
      categoryName("Snacks"),
      categoryName("Shop", { kind: "income" }),
      categoryName("Miscellaneous"),
      categoryName("Unknown", {
        suggested: { action: "ignore", category_id: null },
      }),
      categoryName("Later"),
    ];
    await open();
    await userEvent.selectOptions(select("Snacks"), "Food: Snacks");
    await userEvent.selectOptions(select("Shop"), "add");
    await userEvent.selectOptions(select("Miscellaneous"), "per_payee");
    expect(select("Kind of Shop")).toHaveDisplayValue("Income");
    expect(
      screen.getByText(
        /Adds 1 category: 1 income\. The kind cannot be changed later\. 1 name/,
      ),
    ).toBeVisible();

    await save();

    expect(
      await screen.findByText(
        "Your choices were saved, and 1 category was added.",
      ),
    ).toHaveRole("status");
    expect(program.nameChoices).toEqual([
      {
        choices: [
          { name: "Snacks", action: "use", category_id: "snacks" },
          { name: "Shop", action: "add", kind: "income" },
          { name: "Miscellaneous", action: "per_payee" },
          { name: "Unknown", action: "ignore" },
        ],
        revision: '"1"',
      },
    ]);
    // The new category is there, and it is what the name uses now.
    expect(select("Shop")).toHaveDisplayValue("Shop");
    expect(screen.queryByRole("combobox", { name: "Kind of Shop" })).toBeNull();
    expect(select("Later")).toHaveDisplayValue("Not decided yet");
  });

  test("goes on later with the new state, without a refusal", async () => {
    program.categoryNames = [categoryName("Shop"), categoryName("Later")];
    await open();
    await userEvent.selectOptions(select("Shop"), "ignore");
    await save();
    await screen.findByText("Your choices were saved.");

    await userEvent.selectOptions(select("Later"), "ignore");
    expect(screen.queryByText("Your choices were saved.")).toBeNull();
    await save();

    await screen.findByText("Your choices were saved.");
    expect(sent()).toHaveLength(2);
    expect(program.nameChoices.map(({ revision }) => revision)).toEqual([
      '"1"',
      '"2"',
    ]);
  });

  test("suggestions alone can be saved, but nothing twice", async () => {
    program.categoryNames = [
      categoryName("Unknown", {
        suggested: { action: "ignore", category_id: null },
      }),
    ];
    await open();
    await save();
    await screen.findByText("Your choices were saved.");

    await save();

    expect(await screen.findByText(/Nothing is different yet/)).toHaveRole(
      "alert",
    );
    expect(program.nameChoices).toHaveLength(1);
  });

  test("a choice can be taken back", async () => {
    program.categoryNames = [
      categoryName("Shop", { choice: { action: "ignore", category_id: null } }),
    ];
    await open();
    await userEvent.selectOptions(select("Shop"), "");
    await save();

    await screen.findByText("Your choices were saved.");
    expect(sent()).toEqual([]);
  });

  test("a kind that nobody knows has to be chosen", async () => {
    program.categoryNames = [
      categoryName("Clear"),
      categoryName("Shop", { kind: null }),
    ];
    await open();
    await userEvent.selectOptions(select("Clear"), "add");
    await userEvent.selectOptions(select("Shop"), "add");
    expect(
      screen.getByText(/Adds 2 categories: 1 spending, 1 without a kind yet\./),
    ).toBeVisible();
    await save();

    expect(select("Kind of Shop")).toHaveFocus();
    expect(select("Kind of Shop")).toHaveAccessibleDescription(/Choose a kind/);
    expect(program.nameChoices).toEqual([]);

    await userEvent.selectOptions(select("Kind of Shop"), "transfer");
    await save();
    await screen.findByText(/2 categories were added/);
    expect(sent()).toContainEqual({
      name: "Shop",
      action: "add",
      kind: "transfer",
    });
  });

  test("a main category and those below it get the same kind", async () => {
    program.categoryNames = [
      categoryName("Home:Garden", { also_adds: "Home" }),
      categoryName("home : Tools", { also_adds: "home" }),
      categoryName("Shop"),
    ];
    await open();
    for (const name of ["Home:Garden", "home : Tools", "Shop"])
      await userEvent.selectOptions(select(name), "add");
    expect(select("Home:Garden")).toHaveAccessibleDescription(
      /Also adds the main category Home/,
    );
    // Home itself counts once.
    expect(screen.getByText(/Adds 4 categories: 4 spending\./)).toBeVisible();

    await userEvent.selectOptions(select("Kind of Home:Garden"), "income");

    expect(select("Kind of home : Tools")).toHaveDisplayValue("Income");
    expect(select("Kind of Shop")).toHaveDisplayValue("Spending");
    expect(
      screen.getByText(/Adds 4 categories: 1 spending, 3 income\./),
    ).toBeVisible();
    // Said where it was changed, and only there.
    const said = screen.getByText(/Also changed/);
    expect(said).toHaveRole("status");
    expect(said).toHaveTextContent("Also changed: home : Tools.");
    expect(said.closest("li")).toBe(select("Home:Garden").closest("li"));

    await userEvent.selectOptions(select("Kind of home : Tools"), "transfer");
    expect(screen.getByText(/Also changed/)).toHaveTextContent(
      "Also changed: Home:Garden.",
    );

    // Alone, a name changes nothing else.
    await userEvent.selectOptions(select("Kind of Shop"), "neutral");
    await userEvent.selectOptions(select("Home:Garden"), "ignore");
    expect(screen.queryByText(/Also changed/)).toBeNull();
    expect(
      screen.getByText(/2 transfer, 1 neither spending nor income\./),
    ).toBeVisible();
  });

  test("the kind of an existing main category cannot be chosen", async () => {
    program.categoryNames = [
      categoryName("Food:Fruit", { kind_is_fixed: true }),
    ];
    await open();
    await userEvent.selectOptions(select("Food:Fruit"), "add");

    expect(screen.getByText(/Kind: Spending, as its main/)).toBeVisible();
    await save();
    expect(sent()).toEqual([
      { name: "Food:Fruit", action: "add", kind: "expense" },
    ]);
  });

  test("a category that was archived later is still named", async () => {
    program.categoryNames = [
      categoryName("Shop", { choice: { action: "use", category_id: "old" } }),
    ];
    await open();

    expect(select("Shop")).toHaveDisplayValue("Old (archived)");
  });
});

describe("another tab", () => {
  test("after a refusal, what was chosen stays and can be saved again", async () => {
    program.categoryNames = [categoryName("Shop"), categoryName("Gifts")];
    await open();
    await userEvent.selectOptions(select("Shop"), "ignore");
    program.categoryNames = [
      categoryName("Shop"),
      categoryName("Gifts", {
        choice: { action: "per_payee", category_id: null },
      }),
    ];
    program.somethingChanged();
    await save();

    expect(await screen.findByText(/changed in another tab/)).toHaveRole(
      "alert",
    );
    expect(select("Shop")).toHaveDisplayValue("Ignore");
    expect(select("Gifts")).toHaveDisplayValue("Decide for each payee");
    expect(program.nameChoices).toHaveLength(1);

    await save();
    await screen.findByText("Your choices were saved.");
    expect(sent()).toHaveLength(2);
  });

  test("adding is not possible any more if the category exists now", async () => {
    program.categoryNames = [categoryName("Shop")];
    await open();
    await userEvent.selectOptions(select("Shop"), "add");
    program.categoryNames = [categoryName("Shop", { cannot_add: "exists" })];
    program.somethingChanged();
    await save();

    await screen.findByText(/changed in another tab/);
    expect(select("Shop")).toHaveDisplayValue("Not decided yet");
    await save();
    expect(await screen.findByText(/Nothing is different yet/)).toBeVisible();
    expect(program.nameChoices).toHaveLength(1);
  });

  test("a later choice there is shown, also for a name that was saved here", async () => {
    program.categoryNames = [categoryName("Shop"), categoryName("Gifts")];
    await open();
    await userEvent.selectOptions(select("Shop"), "ignore");
    await save();
    await screen.findByText("Your choices were saved.");
    program.categoryNames = [
      categoryName("Shop", {
        choice: { action: "per_payee", category_id: null },
      }),
      categoryName("Gifts"),
    ];
    program.somethingChanged();
    await userEvent.selectOptions(select("Gifts"), "ignore");
    await save();

    await screen.findByText(/changed in another tab/);
    expect(select("Shop")).toHaveDisplayValue("Decide for each payee");
  });

  test.each([
    [409, "ARCHIVED_CATEGORY", /deleted or archived/],
    [404, "NOT_FOUND", /closed in another tab/],
    [500, "UNEXPECTED_ERROR", /was not saved/],
  ])("says why nothing was saved: %i %s", async (status, code, text) => {
    program.categoryNames = [categoryName("Shop")];
    await open();
    await userEvent.selectOptions(select("Shop"), "ignore");
    program.onChooseNames = () => refuse(status, code);
    await save();

    expect(await screen.findByText(text)).toHaveRole("alert");
    expect(select("Shop")).toHaveDisplayValue("Ignore");
  });
});

describe("leaving", () => {
  /** Whether the browser would ask before the tab is closed or loaded again. */
  function browserAsks() {
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    return event.defaultPrevented;
  }

  beforeEach(() => {
    program.categoryNames = [
      categoryName("Shop"),
      categoryName("Unknown", {
        suggested: { action: "ignore", category_id: null },
      }),
    ];
  });

  test("without a change, nothing asks", async () => {
    await open();
    expect(browserAsks()).toBe(false);

    await userEvent.click(screen.getByRole("link", { name: "Accounts" }));

    expect(
      await screen.findByRole("heading", { name: "Accounts", level: 1 }),
    ).toBeVisible();
  });

  test("asks first, and Cancel keeps the page with its choices", async () => {
    await open();
    await userEvent.selectOptions(select("Shop"), "add");
    expect(browserAsks()).toBe(true);

    await userEvent.click(screen.getByRole("link", { name: "Accounts" }));
    await screen.findByRole("alertdialog", { name: "Leave without saving?" });
    expect(window.location.hash).toBe("#/budget/categories");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      expect(screen.queryByRole("alertdialog")).toBeNull();
    });
    expect(select("Shop")).toHaveDisplayValue("Add as a new category");
    // It asks again the next time.
    await userEvent.click(screen.getByRole("link", { name: "Accounts" }));
    await userEvent.click(await screen.findByRole("button", { name: "Leave" }));
    expect(
      await screen.findByRole("heading", { name: "Accounts", level: 1 }),
    ).toBeVisible();
    expect(window.location.hash).toBe("#/accounts");
    expect(browserAsks()).toBe(false);
  });

  test("Back asks too", async () => {
    openPage(program, "#/budget");
    act(() => {
      window.location.hash = "#/budget/categories";
    });
    await screen.findByRole("form", { name: "Category names" });
    await userEvent.selectOptions(select("Shop"), "ignore");

    act(() => {
      window.history.back();
    });

    await screen.findByRole("alertdialog", { name: "Leave without saving?" });
    await userEvent.click(screen.getByRole("button", { name: "Leave" }));
    expect(
      await screen.findByRole("heading", { name: "Learn from a budget" }),
    ).toBeVisible();
  });

  test("a change that was taken back or saved does not ask", async () => {
    await open();
    await userEvent.selectOptions(select("Shop"), "ignore");
    await userEvent.selectOptions(select("Shop"), "");
    expect(browserAsks()).toBe(false);

    await userEvent.selectOptions(select("Shop"), "ignore");
    expect(browserAsks()).toBe(true);
    await save();
    await screen.findByText("Your choices were saved.");
    expect(browserAsks()).toBe(false);
  });

  test("Quit asks only its own question", async () => {
    await open();
    await userEvent.selectOptions(select("Shop"), "ignore");
    await userEvent.click(screen.getByRole("button", { name: "Quit" }));
    await userEvent.click(
      await screen.findByRole("button", { name: "Discard and quit" }),
    );

    await screen.findByRole("heading", { name: "The program has stopped" });
    expect(browserAsks()).toBe(false);
  });
});
