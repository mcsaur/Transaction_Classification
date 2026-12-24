import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test } from "vitest";

import type { Category } from "@/lib/api";

import { FakeProgram, openPage, refuse } from "./program";

function category(
  name: string,
  parent: Category | null = null,
  rest: Partial<Category> = {},
): Category {
  return {
    id: name.toLowerCase(),
    name,
    description: "",
    kind: parent?.kind ?? "expense",
    parent_id: parent?.id ?? null,
    template_key: null,
    is_active: true,
    revision: 3,
    ...rest,
  };
}

const FOOD = category("Food");
const SNACKS = category("Snacks", FOOD, { description: "Between meals" });
const OLD = category("Old", FOOD, { is_active: false });
const HOME = category("Home");
const PAY = category("Pay", null, { kind: "income" });

const ELSEWHERE = /change it there too/;

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.categories = [FOOD, OLD, SNACKS, HOME, PAY];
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

async function openForm(name: string) {
  openPage(program, "#/categories");
  await press(name);
}

async function rename(name: string) {
  await userEvent.clear(field("Name"));
  await userEvent.type(field("Name"), name);
  await press("Save");
}

function places() {
  return within(field("Place"))
    .getAllByRole("option")
    .map((one) => one.textContent);
}

/** The answer to the next change, as if another tab had changed something first. */
function refuseWith(status: number, code: string) {
  program.onChange = () => Promise.resolve(refuse(status, code));
}

describe("the list", () => {
  test("shows categories by kind and in two levels, the archived ones last", async () => {
    program.categories = [
      { ...HOME, name: "A Home", is_active: false },
      ...program.categories.filter((one) => one !== HOME),
    ];
    openPage(program, "#/categories");

    const spending = await screen.findByRole("list", { name: "Spending" });
    expect(
      within(spending)
        .getAllByRole("button", { name: /^Change/ })
        .map((one) => one.getAttribute("aria-label")),
    ).toEqual([
      "Change Food",
      "Change Food: Snacks",
      "Change Food: Old",
      "Change A Home",
    ]);
    expect(
      within(screen.getByRole("list", { name: "Below Food" })).getByText(
        "Between meals",
      ),
    ).toBeVisible();
    expect(screen.getAllByText("Archived")).toHaveLength(2);
    expect(
      within(screen.getByRole("list", { name: "Income" })).getByText("Pay"),
    ).toBeVisible();
    // A kind without categories has no title.
    expect(screen.queryByText("Transfers")).toBeNull();
  });

  test("offers only what is possible", async () => {
    program.categories = [
      FOOD,
      SNACKS,
      category("Archive", null, { is_active: false }),
    ];
    openPage(program, "#/categories");
    await screen.findByText("Food");

    expect(screen.queryByRole("button", { name: "Delete Food" })).toBeNull();
    expect(button("Delete Food: Snacks")).toBeVisible();
    expect(button("Delete Archive")).toBeVisible();
    expect(button("Add below Food")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Add below Archive" }),
    ).toBeNull();
  });

  test("shows names and descriptions only as text", async () => {
    program.categories = [{ ...FOOD, name: "<img src=x>", description: "<b>" }];
    openPage(program, "#/categories");

    expect(await screen.findByText("<img src=x>")).toBeVisible();
    expect(screen.getByText("<b>")).toBeVisible();
    expect(document.querySelector("main img, main b")).toBeNull();
  });

  test("says if the categories cannot be shown", async () => {
    program.onReadCategories = () => Promise.reject(new TypeError("Failed"));
    openPage(program, "#/categories");

    expect(await screen.findByText(/cannot be shown/)).toBeVisible();
    expect(screen.queryByText("No categories yet.")).toBeNull();
    expect(screen.queryByText("Starter list")).toBeNull();
  });
});

describe("the starter list", () => {
  beforeEach(() => {
    program.categories = [];
    program.starter = [
      {
        name: "Food",
        description: "",
        kind: "expense",
        children: [
          {
            name: "Groceries",
            description: "To cook",
            kind: "expense",
            children: [],
          },
          { name: "Snacks", description: "", kind: "expense", children: [] },
        ],
      },
      { name: "Income", description: "", kind: "income", children: [] },
    ];
  });

  test("is shown first and added only when the user asks", async () => {
    openPage(program, "#/categories");
    expect(await screen.findByText(/with 4 common categories/)).toBeVisible();
    expect(screen.getByText("No categories yet.")).toBeVisible();
    await userEvent.click(screen.getByText("Show the list"));
    expect(screen.getByText(/Groceries, Snacks/)).toBeVisible();
    expect(program.changes).toEqual([]);

    await press("Add the starter list");

    expect(await screen.findByText("4 categories were added.")).toBeVisible();
    expect(screen.getByText("To cook")).toBeVisible();
    expect(screen.queryByText("Starter list")).toBeNull();
    expect(button("Add category")).toHaveFocus();
  });

  test("is not offered or asked for if there are categories", async () => {
    program.categories = [{ ...FOOD, is_active: false }];
    openPage(program, "#/categories");
    await screen.findByText("Food");

    expect(screen.queryByText("Starter list")).toBeNull();
    expect(program.fetch.mock.calls.map(([path]) => path)).not.toContain(
      "/api/v1/starter-categories",
    );
  });

  test("says why it was not added, and shows what is there", async () => {
    openPage(program, "#/categories");
    await screen.findByText("Starter list");
    program.categories = [PAY]; // another tab
    await press("Add the starter list");

    expect(
      await screen.findByText(/not added, because there are categories/),
    ).toBeVisible();
    expect(screen.getByText("Pay")).toBeVisible();
  });
});

describe("a new category", () => {
  test("is added with the keyboard only", async () => {
    program.categories = [];
    openPage(program, "#/categories");
    await screen.findByText("No categories yet.");
    button("Add category").focus();
    await userEvent.keyboard("{Enter}");

    expect(field("Name")).toHaveFocus();
    await userEvent.keyboard(" Gifts ");
    await userEvent.tab();
    await userEvent.keyboard(" For others ");
    await userEvent.tab();
    expect(field("Kind")).toHaveValue("expense");
    await userEvent.tab();
    expect(field("Place")).toHaveValue("");
    field("Name").focus();
    await userEvent.keyboard("{Enter}");

    expect(await screen.findByText("Gifts was saved.")).toBeVisible();
    expect(program.changes).toEqual([
      {
        change: { name: "Gifts", description: "For others", kind: "expense" },
        revision: null,
      },
    ]);
    expect(button("Add category")).toHaveFocus();
    expect(screen.queryByText(ELSEWHERE)).toBeNull();
  });

  test("gets a place of its kind", async () => {
    program.categories.push(category("Closed", null, { is_active: false }));
    await openForm("Add category");
    expect(places()).toEqual(["Main category", "Below Food", "Below Home"]);
    await userEvent.selectOptions(field("Place"), "Below Food");

    await userEvent.selectOptions(field("Kind"), "Income");
    expect(field("Place")).toHaveValue("");
    expect(places()).toEqual(["Main category", "Below Pay"]);
    await userEvent.selectOptions(field("Place"), "Below Pay");
    await userEvent.type(field("Name"), "Bonus");
    await press("Save");

    await screen.findByText("Bonus was saved.");
    expect(program.changes[0]?.change).toEqual({
      name: "Bonus",
      description: "",
      parent_id: "pay",
    });
  });

  test("of another kind leaves the place that was chosen before", async () => {
    await openForm("Add category");
    await userEvent.type(field("Name"), "Gifts");
    await userEvent.selectOptions(field("Place"), "Below Food");
    await userEvent.selectOptions(field("Kind"), "Income");
    await press("Save");

    await screen.findByText("Gifts was saved.");
    expect(program.changes[0]?.change).toEqual({
      name: "Gifts",
      description: "",
      kind: "income",
    });
  });

  test("can be added below a main category", async () => {
    await openForm("Add below Pay");
    expect(
      screen.getByRole("form", { name: "New category below Pay" }),
    ).toBeVisible();
    expect(screen.queryByLabelText("Kind")).toBeNull();
    expect(field("Place")).toHaveValue("pay");
    await userEvent.type(field("Name"), "Bonus");
    await press("Save");

    await screen.findByText("Bonus was saved.");
    expect(program.changes[0]?.change).toMatchObject({ parent_id: "pay" });
    expect(button("Add below Pay")).toHaveFocus();
  });

  test.each([
    ["  ", "Enter a name."],
    ["Food:Snacks", "A name cannot contain a colon or square brackets."],
    ["[[Card", "A name cannot contain a colon or square brackets."],
    ["Card]", "A name cannot contain a colon or square brackets."],
  ])("is not sent with the name %j", async (name, problem) => {
    await openForm("Add category");
    await userEvent.type(field("Name"), name);
    await press("Save");

    expect(await screen.findByText(problem)).toBeVisible();
    expect(field("Name")).toHaveFocus();
    expect(program.changes).toEqual([]);
  });
});

describe("a change", () => {
  test("sends what the user saw, and reminds of the budget program", async () => {
    await openForm("Change Food: Snacks");
    expect(field("Description")).toHaveValue("Between meals");
    expect(screen.queryByLabelText("Kind")).toBeNull();
    await rename("Sweets");

    expect(await screen.findByText(ELSEWHERE)).toBeVisible();
    expect(program.changes).toEqual([
      {
        change: {
          name: "Sweets",
          description: "Between meals",
          parent_id: "food",
          is_active: true,
        },
        revision: '"3"',
      },
    ]);
    expect(button("Change Food: Sweets")).toHaveFocus();
    // The list is long: the message stays in view until the next form opens.
    const bar = screen.getByRole("status").closest(".sticky");
    expect(bar).not.toBeNull();
    await press("Change Home");
    expect(bar).not.toHaveClass("sticky");
  });

  test("to another place also reminds, and keeps the focus on the category", async () => {
    await openForm("Change Food: Snacks");
    await userEvent.selectOptions(field("Place"), "Below Home");
    await press("Save");

    expect(await screen.findByText(ELSEWHERE)).toBeVisible();
    expect(button("Change Home: Snacks")).toHaveFocus();
  });

  test("can make it a main category", async () => {
    await openForm("Change Food: Snacks");
    await userEvent.selectOptions(field("Place"), "Main category");
    await press("Save");

    await screen.findByText(ELSEWHERE);
    expect(program.changes[0]?.change).toMatchObject({ parent_id: null });
  });

  test("of the description alone reminds of nothing", async () => {
    await openForm("Change Home");
    await userEvent.type(field("Description"), "Rent");
    await press("Save");

    expect(await screen.findByText("Home was saved.")).toBeVisible();
    expect(screen.queryByText(ELSEWHERE)).toBeNull();
  });

  test("of a main category in use says nothing about archived ones below", async () => {
    await openForm("Change Food");
    await userEvent.type(field("Description"), "To eat");
    await press("Save");

    expect(await screen.findByText("Food was saved.")).toBeVisible();
  });

  test("offers no place that is not possible", async () => {
    await openForm("Change Home");
    expect(places()).toEqual(["Main category", "Below Food"]); // not itself
    await press("Cancel");
    expect(button("Change Home")).toHaveFocus();

    await press("Change Food");
    expect(screen.queryByLabelText("Place")).toBeNull();
    expect(screen.getByText(/stays a main category/)).toBeVisible();
    await rename("Meals");
    await screen.findByText(ELSEWHERE);
    expect(program.changes[0]?.change).toMatchObject({ parent_id: null });
  });

  test("allows one form at a time", async () => {
    await openForm("Change Home");

    for (const name of ["Add category", "Change Food", "Delete Pay"])
      expect(button(name)).toHaveAttribute("aria-disabled", "true");
  });

  test.each([
    [409, "CATEGORY_NAME_TAKEN", "Name", /in the same place has this name al/],
    [409, "CATEGORY_NAME_TAKEN_BY_ARCHIVED", "Name", /^An archived category/],
    [409, "WRONG_PARENT", "Place", /cannot be placed there/],
    [409, "ARCHIVED_PARENT", "Place", /main category is archived/],
  ])("says at the input: %i %s", async (status, code, input, problem) => {
    refuseWith(status, code);
    await openForm("Change Food: Snacks");
    await rename("Sweets");

    expect(await screen.findByText(problem)).toBeVisible();
    expect(field(input)).toHaveFocus();
    expect(field(input)).toBeInvalid();
    expect(field("Name")).toHaveValue("Sweets");
  });

  test("keeps the form if another tab moved the category", async () => {
    await openForm("Change Food: Snacks");
    program.categories = program.categories.map((one) =>
      one === SNACKS ? { ...SNACKS, parent_id: "home", revision: 4 } : one,
    );
    await rename("Sweets");

    expect(await screen.findByText(/changed in another tab/)).toBeVisible();
    expect(field("Name")).toHaveValue("Sweets");
    await press("Cancel");
    expect(button("Change Home: Snacks")).toHaveFocus();
  });

  test("keeps the form if another tab deleted the category", async () => {
    await openForm("Change Home");
    program.categories = program.categories.filter((one) => one !== HOME);
    await rename("House");

    expect(await screen.findByText(/deleted in another tab/)).toBeVisible();
    await press("Cancel");
    expect(screen.queryByText("Home")).toBeNull();
    // Its button is gone, and the page can still be used.
    expect(button("Add category")).toHaveFocus();
    expect(button("Add category")).not.toHaveAttribute("aria-disabled", "true");
  });
});

describe("archiving", () => {
  test("a main category asks first, and says how many are below it", async () => {
    await openForm("Change Food");
    await userEvent.click(field("In use"));
    await press("Save");

    const question = await screen.findByRole("alertdialog");
    // The one that is archived already does not count.
    expect(question).toHaveTextContent("also archives 1 category below it");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("alertdialog")).toBeNull();
    });
    expect(program.changes).toEqual([]);
    expect(field("In use")).not.toBeChecked();

    await press("Save");
    await press("Archive");

    expect(await screen.findByText("Food was saved.")).toBeVisible();
    expect(program.changes).toHaveLength(1);
    expect(program.changes[0]?.change).toMatchObject({ is_active: false });
    expect(screen.getAllByText(/Archived$/)).toHaveLength(3);
    await waitFor(() => {
      expect(button("Change Food")).toHaveFocus();
    });
  });

  test.each(["Home", "Food: Snacks"])("%s needs no question", async (path) => {
    await openForm(`Change ${path}`);
    await userEvent.click(field("In use"));
    await press("Save");

    expect(await screen.findByText(/was saved\.$/)).toBeVisible();
    expect(program.changes).toHaveLength(1);
  });

  test("using a main category again leaves the others archived, and says so", async () => {
    program.categories = [{ ...FOOD, is_active: false }, OLD];
    await openForm("Change Food");
    await userEvent.click(field("In use"));
    await press("Save");

    expect(
      await screen.findByText(
        "Food was saved. The categories below it are still archived.",
      ),
    ).toBeVisible();
  });

  test("a category whose main category is archived still shows its place", async () => {
    program.categories = [{ ...FOOD, is_active: false }, OLD, HOME];
    await openForm("Change Food: Old");

    expect(field("Place")).toHaveValue("food");
    expect(places()).toEqual([
      "Main category",
      "Below Home",
      "Below Food (archived)",
    ]);
  });
});

describe("deleting", () => {
  test("asks first and changes nothing on Cancel", async () => {
    await openForm("Delete Home");
    expect(await screen.findByRole("alertdialog")).toHaveTextContent(
      "Delete Home?",
    );
    await press("Cancel");

    expect(program.changes).toEqual([]);
    expect(button("Delete Home")).toBeVisible();
  });

  test.each([
    ["Home", "home", "Add category"],
    ["Food: Snacks", "snacks", "Add below Food"],
  ])("%s keeps the focus nearby", async (path, id, next) => {
    await openForm(`Delete ${path}`);
    await press("Delete");

    expect(await screen.findByText(/was deleted\.$/)).toBeVisible();
    expect(program.changes).toEqual([{ change: null, revision: '"3"' }]);
    expect(program.categories.map((one) => one.id)).not.toContain(id);
    await waitFor(() => {
      expect(button(next)).toHaveFocus();
    });
  });

  test.each([
    [409, "CATEGORY_IN_USE", /something uses it\. Archive or merge it instead/],
    [409, "CONFIRMED_ROWS_USE_IT", /a row that you confirmed has it/],
    [412, "OLD_REVISION", /because the category was changed in another tab/],
  ])("says why it was not possible: %i %s", async (status, code, reason) => {
    refuseWith(status, code);
    await openForm("Delete Home");
    await press("Delete");

    expect(await screen.findByText(reason)).toBeVisible();
    expect(screen.getByText("Home")).toBeVisible();
    await press("Change Home");
    expect(screen.queryByText(reason)).toBeNull();
  });
});
