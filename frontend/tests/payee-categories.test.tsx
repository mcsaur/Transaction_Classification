import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test } from "vitest";

import type { Category, Payee } from "@/lib/api";

import { FakeProgram, openPage, refuse } from "./program";

function category(
  id: string,
  name: string,
  rest: Partial<Category> = {},
): Category {
  return {
    id,
    name,
    description: "",
    kind: "expense",
    parent_id: null,
    template_key: null,
    is_active: true,
    revision: 3,
    ...rest,
  };
}

const FOOD = category("food", "Food");
const SNACKS = category("snacks", "Snacks", { parent_id: "food" });
const TOYS = category("toys", "Toys");
const PAY = category("pay", "Pay", { kind: "income" });

const STORE: Payee = {
  id: "store",
  name: "Example Store",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  aliases: [],
  category_ids: ["snacks"],
  revision: 4,
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.categories = [FOOD, SNACKS, TOYS, PAY];
  program.payees = [STORE];
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

function field(name: string) {
  return screen.getByLabelText(name);
}

async function press(name: string) {
  await userEvent.click(await screen.findByRole("button", { name }));
}

async function choose(name: string) {
  await userEvent.selectOptions(field("Possible categories"), name);
  await press("Add to list");
}

function options(name: string) {
  return within(field(name))
    .getAllByRole("option")
    .map((one) => one.textContent);
}

function chosen() {
  return within(screen.getByRole("list", { name: "Chosen categories" }))
    .getAllByRole("listitem")
    .map((one) => one.textContent.replace(/Remove$/, ""));
}

describe("the possible categories of a payee", () => {
  async function openForm(name: string) {
    openPage(program, "#/payees");
    await screen.findByText("Possible categories: Food: Snacks");
    await press(name);
  }

  test("are shown and changed", async () => {
    await openForm("Change Example Store");
    expect(chosen()).toEqual(["Food: Snacks"]);
    // What is chosen already is not offered again.
    expect(options("Possible categories")).toEqual([
      "None",
      "Food",
      "Toys",
      "Pay",
    ]);

    await choose("Toys");
    expect(chosen()).toEqual(["Food: Snacks", "Toys"]);
    expect(field("Possible categories")).toHaveFocus();
    expect(field("Possible categories")).toHaveValue("");
    await press("Remove category: Food: Snacks");
    expect(field("Possible categories")).toHaveFocus();
    await press("Save");

    expect(await screen.findByText("Possible categories: Toys")).toBeVisible();
    expect(program.changes).toEqual([
      {
        change: {
          name: "Example Store",
          kind: "merchant",
          merchant_type: null,
          ask_each_time: false,
          is_active: true,
          category_ids: ["toys"],
        },
        revision: '"4"',
      },
    ]);
  });

  test("can be chosen for a new payee", async () => {
    await openForm("Add payee");
    await userEvent.type(field("Name"), "Example Job");
    await choose("Pay");
    await press("Save");

    expect(await screen.findByText("Example Job was saved.")).toBeVisible();
    expect(program.payees[1]?.category_ids).toEqual(["pay"]);
  });

  test("are not lost if the user forgets to add one", async () => {
    await openForm("Change Example Store");
    await userEvent.selectOptions(field("Possible categories"), "Toys");
    await press("Save");

    expect(await screen.findByText(/^Press "Add to list"/)).toBeVisible();
    expect(field("Possible categories")).toHaveFocus();
    expect(program.changes).toEqual([]);

    await press("Add to list");
    expect(screen.queryByText(/^Press "Add to list"/)).toBeNull();
    await press("Save");
    await screen.findByText("Example Store was saved.");
    expect(program.payees[0]?.category_ids).toEqual(["snacks", "toys"]);
  });

  test("adding none does nothing", async () => {
    await openForm("Change Example Store");
    await press("Add to list");

    expect(chosen()).toEqual(["Food: Snacks"]);
  });

  test("keep an archived one, but do not offer others", async () => {
    program.categories = [
      FOOD,
      { ...SNACKS, is_active: false },
      { ...TOYS, is_active: false },
    ];
    await openForm("Change Example Store");

    expect(chosen()).toEqual(["Food: Snacks (archived)"]);
    expect(options("Possible categories")).toEqual(["None", "Food"]);
  });

  test("say if there are no categories yet", async () => {
    program.categories = [];
    program.payees = [];
    openPage(program, "#/payees");
    await press("Add payee");

    expect(screen.getByText(/There are no categories yet/)).toBeVisible();
  });

  test.each([
    ["UNKNOWN_CATEGORY", /deleted in another tab/],
    ["ARCHIVED_CATEGORY", /archived in another tab/],
  ])("say what is wrong: %s", async (code, problem) => {
    program.onChange = () => Promise.resolve(refuse(409, code));
    await openForm("Change Example Store");
    program.categories = [FOOD];
    await choose("Toys");
    await press("Save");

    expect(await screen.findByText(problem)).toBeVisible();
    expect(field("Possible categories")).toHaveFocus();
    // Another tab deleted both. They can still be removed.
    expect(chosen()).toEqual([
      "A category that was deleted",
      "A category that was deleted",
    ]);
  });
});

describe("merging", () => {
  async function openMerge() {
    openPage(program, "#/categories");
    await press("Merge Food: Snacks");
  }

  test("is offered instead of deleting if a category is used", async () => {
    program.payees.push({ ...STORE, id: "two", category_ids: ["food", "pay"] });
    openPage(program, "#/categories");
    await screen.findByRole("button", { name: "Merge Food: Snacks" });

    expect(screen.queryByRole("button", { name: "Delete Food: Snacks" })).toBe(
      null,
    );
    expect(button("Delete Toys")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Merge Toys" })).toBeNull();
    // It has a category below it.
    expect(screen.queryByRole("button", { name: /^\w+ Food$/ })).toBe(
      button("Change Food"),
    );
    expect(screen.getAllByText("Used by 1 payee")).toHaveLength(3);
  });

  test("says so if nothing has the category any more", async () => {
    await openMerge();
    await userEvent.selectOptions(field("Into"), "Toys");
    program.payees = []; // in another tab
    await press("Merge");
    await userEvent.click(
      within(await screen.findByRole("alertdialog")).getByRole("button", {
        name: "Merge",
      }),
    );
    expect(await screen.findByText(/and 0 payees changed\./)).toBeVisible();
  });

  test("asks first, with the number of payees", async () => {
    program.payees.push({ ...STORE, id: "two", name: "Two" });
    program.payees.push({ ...STORE, id: "three", category_ids: ["toys"] });
    await openMerge();
    expect(field("Into")).toHaveFocus();
    await userEvent.selectOptions(field("Into"), "Toys");
    await press("Merge");

    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent("Merge Snacks into Toys?");
    expect(question).toHaveTextContent("2 payees will have Toys instead");
    expect(question).toHaveTextContent("cannot be undone");
    expect(program.changes).toEqual([]);
    await userEvent.click(
      within(question).getByRole("button", { name: "Merge" }),
    );

    expect(
      await screen.findByText(
        /^Snacks was merged into Toys, and 2 payees changed\. .* merge it there too/,
      ),
    ).toBeVisible();
    expect(program.changes).toEqual([
      { change: { into_id: "toys" }, revision: '"3"' },
    ]);
    expect(screen.queryByText("Snacks")).toBeNull();
    expect(screen.getByText("Used by 3 payees")).toBeVisible();
    expect(button("Change Toys")).toHaveFocus();
  });

  test("changes nothing on Cancel", async () => {
    await openMerge();
    await userEvent.selectOptions(field("Into"), "Food");
    await press("Merge");
    await screen.findByRole("alertdialog");
    await userEvent.keyboard("{Escape}");
    await press("Cancel");

    expect(program.changes).toEqual([]);
    expect(button("Change Food: Snacks")).toHaveFocus();
  });

  test("needs another category of the same kind that is in use", async () => {
    program.categories.push(category("old", "Old", { is_active: false }));
    await openMerge();
    expect(options("Into")).toEqual(["Choose", "Food", "Toys"]);
    await press("Merge");

    expect(await screen.findByText("Choose a category.")).toBeVisible();
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  test("says if there is no such category", async () => {
    program.payees = [{ ...STORE, category_ids: ["pay"] }];
    openPage(program, "#/categories");
    await press("Merge Pay");

    expect(screen.getByText(/no other category of this kind/)).toBeVisible();
  });

  test.each([
    [409, "CANNOT_MERGE", /Choose another category/],
    [409, "ARCHIVED_CATEGORY", /Choose another category/],
    [412, "OLD_REVISION", /Cancel to see the current state/],
    [404, "NOT_FOUND", /Cancel to see the current state/],
  ])("says why it was not possible: %i %s", async (status, code, reason) => {
    program.onChange = () => Promise.resolve(refuse(status, code));
    await openMerge();
    await userEvent.selectOptions(field("Into"), "Toys");
    await press("Merge");
    await userEvent.click(
      within(await screen.findByRole("alertdialog")).getByRole("button", {
        name: "Merge",
      }),
    );

    expect(await screen.findByText(reason)).toBeVisible();
    expect(field("Into")).toHaveValue("toys");
  });
});
