import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { Category, Payee, ReviewRow } from "@/lib/api";
import { kindToStartWith, whatChanged } from "@/lib/correction";

import { FakeProgram, newFile, openPage, refuse, reviewRow } from "./program";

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

function payee(id: string, name: string): Payee {
  return {
    id,
    name,
    kind: "merchant",
    merchant_type: null,
    ask_each_time: false,
    is_active: true,
    aliases: [],
    category_ids: [],
    revision: 1,
  };
}

/** A row for which nothing is known yet. */
function unknownRow(id: string, other: Partial<ReviewRow> = {}): ReviewRow {
  return reviewRow(id, {
    payee: { reason: "no_match", candidates: [], text: null },
    category: {
      reason: "none_chosen",
      candidates: [],
      archived_match: null,
      day: null,
    },
    can_be_confirmed: false,
    ...other,
  });
}

/** Money in, which suits income and refunds. */
const MONEY_IN: Partial<ReviewRow> = {
  amount: "20.00",
  type: "income",
  type_with_category: {
    expense: "refund",
    income: "income",
    transfer: null,
    neutral: null,
  },
  suitable_types: {
    expense: ["refund"],
    income: ["income"],
    transfer: ["transfer_candidate"],
    neutral: ["income", "transfer_candidate"],
  },
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.categories = [
    category("food", "Food"),
    category("drinks", "Drinks", { parent_id: "food" }),
    category("toys", "Toys", { is_active: false }),
    category("pay", "Pay", { kind: "income" }),
  ];
  program.payees = [
    payee("payee-1", "Example Store"),
    payee("payee-2", "Example Bakery"),
  ];
});

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const press = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole("button", { name }));
const field = (name: string) => screen.getByLabelText<HTMLSelectElement>(name);
const dialog = () => screen.getByRole("dialog", { name: "New category" });
const inDialog = (name: string) =>
  within(dialog()).getByLabelText<HTMLInputElement>(name);
const pressInDialog = (name: string) =>
  userEvent.click(within(dialog()).getByRole("button", { name }));
const chosen = (name: string) => field(name).selectedOptions[0]?.textContent;
const isClosed = () =>
  waitFor(() => {
    expect(screen.queryByRole("dialog")).toBeNull();
  });

async function openForm(...rows: ReviewRow[]) {
  program.review = rows;
  openPage(program, "#/review");
  await screen.findByText(rows[0]?.original_text ?? "");
  if (rows.length === 1) await press(/^Correct: /);
  else {
    await userEvent.click(screen.getByLabelText(/Select all/));
    await press(/^Correct \(/);
  }
  await screen.findByLabelText("Payee");
}

/** Opens the dialog and saves a category with this name. */
async function add(name: string) {
  await press("New category");
  await userEvent.type(inDialog("Name"), name);
  await pressInDialog("Save");
}

describe("in the review", () => {
  test("a new category is chosen, and everything entered stays", async () => {
    await openForm(unknownRow("1"));
    await userEvent.selectOptions(
      field("Payee"),
      "Another name, only for this",
    );
    await userEvent.clear(field("Name"));
    await userEvent.type(field("Name"), "Example Kiosk");
    await add("Snacks");
    await isClosed();

    expect(field("Category")).toHaveFocus();
    expect(chosen("Category")).toBe("Snacks");
    expect(field("Name")).toHaveValue("Example Kiosk");
    expect(screen.getByText("Type: Spending.")).toBeVisible();
    // Saving the category did not send the row.
    expect(program.decisions).toEqual([]);
    expect(program.changes).toEqual([
      {
        change: { name: "Snacks", description: "", kind: "expense" },
        revision: null,
      },
    ]);

    // The new category made the revision higher, and the form knows it.
    await press("Confirm");
    await screen.findByText("1 row corrected and confirmed.");
    expect(program.decisions).toEqual([
      {
        decision: {
          row_ids: ["1"],
          action: "correct",
          payee: { name: "Example Kiosk" },
          category_id: "category-5",
        },
        revision: `"${String(program.session.revision - 1)}"`,
      },
    ]);
  });

  test("a wrong category in the form does not stop the new one", async () => {
    await openForm(unknownRow("1"));
    await userEvent.selectOptions(field("Payee"), "Example Store");
    await press("Confirm");
    await screen.findByText("Choose a category.");
    await add("Snacks");
    await isClosed();
    expect(screen.queryByText("Choose a category.")).toBeNull();
  });

  test("another payee does not replace the new category", async () => {
    const [store] = program.payees;
    if (store) store.category_ids = ["drinks"];
    await openForm(unknownRow("1"));
    await add("Snacks");
    await isClosed();
    await userEvent.selectOptions(field("Payee"), "Example Store");
    expect(chosen("Category")).toBe("Snacks");
  });

  test("the row list behind the form has the new revision too", async () => {
    await openForm(unknownRow("1"), unknownRow("2"));
    await add("Snacks");
    await isClosed();
    await press("Cancel");
    await press(/^Leave out \(/); // both are still selected
    await waitFor(() => {
      expect(program.review.map((row) => row.state)).toEqual([
        "left_out",
        "left_out",
      ]);
    });
  });

  test("the start page does not show the state before it", async () => {
    program.session = {
      ...program.session,
      files: [newFile("file-1", "example.csv")],
    };
    program.review = [unknownRow("1")];
    openPage(program);
    await screen.findByText("example.csv");
    window.location.hash = "#/review";
    await press(/^Correct: /);
    const asked = vi.fn(() => new Promise<Response>(() => {}));
    program.onReadSession = asked;
    await add("Snacks");
    await isClosed();
    window.location.hash = "#/";
    await waitFor(() => {
      expect(asked).toHaveBeenCalled();
    });
    expect(screen.queryByText("example.csv")).toBeNull();
  });

  test.each([
    ["Escape", () => userEvent.keyboard("{Escape}")],
    ["Cancel", () => pressInDialog("Cancel")],
  ])("%s closes only the dialog", async (_, leave) => {
    await openForm(unknownRow("1"));
    await userEvent.selectOptions(field("Payee"), "Example Store");
    await press("New category");
    await userEvent.type(inDialog("Name"), "Snacks");
    await leave();
    await isClosed();

    await waitFor(() => {
      expect(button("New category")).toHaveFocus();
    });
    expect(chosen("Payee")).toBe("Example Store");
    expect(field("Category")).toHaveValue("");
    expect(program.changes).toEqual([]);

    // It starts empty again.
    await press("New category");
    expect(inDialog("Name")).toHaveValue("");
  });

  test("leaving the dialog after an earlier category goes back to the button", async () => {
    await openForm(unknownRow("1"));
    await add("Snacks");
    await isClosed();
    await press("New category");
    await pressInDialog("Cancel");
    await isClosed();
    await waitFor(() => {
      expect(button("New category")).toHaveFocus();
    });
    expect(chosen("Category")).toBe("Snacks");
  });

  test("works with the keyboard alone, and a click beside it closes nothing", async () => {
    await openForm(unknownRow("1"));
    button("New category").focus();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(inDialog("Name")).toHaveFocus();
    });
    expect((await axe.run(dialog())).violations).toEqual([]);

    await userEvent.click(document.body);
    expect(dialog()).toBeVisible();
    inDialog("Name").focus();
    await userEvent.keyboard("Snacks{Enter}");
    await isClosed();
    expect(field("Category")).toHaveFocus();
    expect(chosen("Category")).toBe("Snacks");
    expect(program.decisions).toEqual([]);
  });

  test("says what is saved, and to which kind a refund belongs", async () => {
    await openForm(unknownRow("1"));
    await press("New category");
    expect(dialog()).toHaveTextContent(
      'The category is saved right away, even if you do not confirm the row. "Undo" does not remove it.',
    );
    expect(dialog()).toHaveTextContent(
      "A refund belongs to a spending category. The kind cannot be changed later.",
    );
  });

  test("the kind starts with the direction, and can be changed", async () => {
    await openForm(unknownRow("1", MONEY_IN));
    await press("New category");
    expect(inDialog("Kind")).toHaveValue("income");
    await userEvent.selectOptions(inDialog("Kind"), "Spending");
    await userEvent.selectOptions(inDialog("Place"), "Below Food");
    await userEvent.type(inDialog("Name"), "Snacks");
    await pressInDialog("Save");
    await isClosed();
    expect(chosen("Category")).toBe("Food: Snacks");
    expect(
      screen.getByText("The category sets the type: Refund."),
    ).toBeVisible();
  });

  test("the kind follows the type that is chosen in the form", async () => {
    await openForm(unknownRow("1", MONEY_IN));
    await userEvent.selectOptions(field("Type"), "Refund");
    await press("New category");
    expect(inDialog("Kind")).toHaveValue("expense");
  });

  test.each([
    ["money out", [unknownRow("1")], "expense"],
    ["money in", [unknownRow("1", MONEY_IN)], "income"],
    ["both", [unknownRow("1", MONEY_IN), unknownRow("2")], "expense"],
    ["a refund", [unknownRow("1", { ...MONEY_IN, type: "refund" })], "expense"],
  ] as const)("the kind for %s", (_, rows, kind) => {
    expect(kindToStartWith([...rows], "keep")).toBe(kind);
  });

  test("a name that exists is offered instead, with its kind", async () => {
    await openForm(unknownRow("1"));
    await press("New category");
    await userEvent.type(inDialog("Name"), "pay");
    // Not while typing: it could become a longer name.
    expect(screen.queryByRole("button", { name: "Choose Pay" })).toBeNull();
    await pressInDialog("Save"); // of another kind, but main categories share their names
    expect(
      await screen.findByText('You already have Pay, of the kind "Income".'),
    ).toBeVisible();
    expect(inDialog("Name")).toHaveFocus();

    // Only for this name.
    await userEvent.type(inDialog("Name"), "x");
    expect(screen.queryByRole("button", { name: "Choose Pay" })).toBeNull();
    await userEvent.type(inDialog("Name"), "{Backspace}");
    await pressInDialog("Choose Pay");
    await isClosed();
    expect(chosen("Category")).toBe("Pay");
    expect(field("Category")).toHaveFocus();
    expect(program.changes).toHaveLength(1); // only the refused one
  });

  test("a name below a main category is only taken there", async () => {
    await openForm(unknownRow("1"));
    await press("New category");
    await userEvent.type(inDialog("Name"), "Drinks");
    await userEvent.selectOptions(inDialog("Place"), "Below Food");
    await pressInDialog("Save");
    expect(
      await screen.findByText(
        'You already have Food: Drinks, of the kind "Spending".',
      ),
    ).toBeVisible();
    await userEvent.selectOptions(inDialog("Place"), "Main category");
    expect(screen.queryByRole("button", { name: "Choose Drinks" })).toBeNull();
    await pressInDialog("Save");
    await isClosed();
    expect(chosen("Category")).toBe("Drinks");
  });

  test("an archived one is used again only after a click", async () => {
    await openForm(unknownRow("1"));
    await userEvent.selectOptions(field("Payee"), "Example Store");
    await add("Toys");
    await screen.findByText(
      'You already have Toys, of the kind "Spending", but it is archived.',
    );
    expect(program.categories[2]?.is_active).toBe(false);
    await pressInDialog("Use Toys again");
    await isClosed();
    expect(program.categories[2]?.is_active).toBe(true);
    expect(chosen("Category")).toBe("Toys");

    await press("Confirm");
    await screen.findByText("1 row corrected and confirmed.");
  });

  test("says why an archived one cannot be used again", async () => {
    await openForm(unknownRow("1"));
    await add("Toys");
    await screen.findByRole("button", { name: "Use Toys again" });
    program.onChange = () => Promise.resolve(refuse(412, "OLD_REVISION"));
    await pressInDialog("Use Toys again");
    expect(
      await screen.findByText(/^The category was not saved, because it was/),
    ).toBeVisible();
    expect(button("Use Toys again")).not.toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  test("without categories, it points to the starter list first", async () => {
    program.categories = [];
    await openForm(unknownRow("1"));
    expect(
      screen.getByText(/^There are no categories yet\. The Categories page/),
    ).toBeVisible();
    await add("Snacks");
    await isClosed();
    expect(chosen("Category")).toBe("Snacks");
    expect(screen.queryByText(/^There are no categories yet/)).toBeNull();
  });
});

describe("if a row changed in the meantime", () => {
  /** What another tab does between opening the dialog and saving the category. */
  async function addWhile(change: (row: ReviewRow) => ReviewRow) {
    await press("New category");
    program.review = program.review.map((row) =>
      row.id === "1" ? change(row) : row,
    );
    await userEvent.type(inDialog("Name"), "Snacks");
    await pressInDialog("Save");
    await isClosed();
  }

  test("the user has to look at it before the row is confirmed", async () => {
    await openForm(unknownRow("1"));
    await userEvent.selectOptions(field("Payee"), "Example Bakery");
    await addWhile((row) => ({
      ...row,
      state: "confirmed",
      decision: {
        type: "fee",
        payee: { id: "payee-1", name: "Example Store" },
        category: { id: "food", name: "Food", parent_name: null },
      },
    }));

    expect(screen.getByText(/^This row was changed/)).toBeVisible();
    expect(screen.getByRole("list", { name: "Changes" })).toHaveTextContent(
      "2026-10-02 EXAMPLE STORE 1. State: now Confirmed, before Needs review. Payee: now Example Store, before none. Category: now Food, before none. Type: now Fee, before Spending.",
    );
    // What was entered is kept.
    expect(chosen("Payee")).toBe("Example Bakery");
    expect(chosen("Category")).toBe("Snacks");
    // Opening the dialog again does not count as looking at it.
    await press("New category");
    await pressInDialog("Cancel");
    await isClosed();
    expect(screen.getByText(/^This row was changed/)).toBeVisible();

    await press("Confirm");
    expect(await screen.findByText(/first\.$/)).toBeVisible();
    expect(button("I've looked at it")).toHaveFocus();
    expect(program.decisions).toEqual([]);

    await press("I've looked at it");
    expect(field("Payee")).toHaveFocus();
    expect(screen.queryByText(/changed in the meantime/)).toBeNull();
    await press("Confirm");
    await screen.findByText("1 row corrected and confirmed.");
    expect(program.decisions).toHaveLength(1);
  });

  test("also if one of several cannot be corrected any more", async () => {
    await openForm(unknownRow("1"), unknownRow("2"));
    await userEvent.selectOptions(field("Payee"), "Example Store");
    await addWhile((row) => ({ ...row, state: "left_out" }));
    expect(
      screen.getByText(/^1 row cannot be corrected any more/),
    ).toBeVisible();
    expect(screen.getByText(/^These rows were changed/)).toBeVisible();
    await press("Confirm");
    expect(program.decisions).toEqual([]);
    await press("I've looked at it");
    await press("Confirm");
    await waitFor(() => {
      expect(program.decisions[0]?.decision.row_ids).toEqual(["2"]);
    });
  });

  test("nothing is said if only something else about it changed", async () => {
    await openForm(unknownRow("1"));
    await addWhile((row) => ({ ...row, purchases_in_review: null, line: 9 }));
    expect(screen.queryByText(/changed in the meantime/)).toBeNull();
  });

  test("only the rows that are different are named", () => {
    const rows = [reviewRow("1"), reviewRow("2")];
    expect(whatChanged(rows, rows)).toEqual([]);
    const other = reviewRow("2", { type: "fee" });
    expect(whatChanged(rows, [reviewRow("1"), other])).toEqual([
      { row: other, parts: ["Type: now Fee, before Spending."] },
    ]);
  });
});

describe("if the rows cannot be loaded after saving", () => {
  async function addWithoutRows() {
    await openForm(unknownRow("1"));
    await userEvent.selectOptions(field("Payee"), "Example Store");
    await press("New category");
    await userEvent.type(inDialog("Name"), "Snacks");
    program.onReadRows = () => Promise.resolve(refuse(500, "UNEXPECTED_ERROR"));
    await pressInDialog("Save");
    await screen.findByRole("heading", { name: "Snacks is saved" });
  }

  test("trying again does not save the category twice", async () => {
    await addWithoutRows();
    expect(within(dialog()).getByRole("alert")).toHaveTextContent(
      "But the rows could not be loaded again, so you cannot confirm them yet. What you entered is kept.",
    );
    expect(button("Try again")).toHaveFocus();
    expect((await axe.run(dialog())).violations).toEqual([]);
    let answer = () => {};
    program.onReadRows = () =>
      new Promise((resolve) => {
        answer = () => {
          resolve(refuse(500, "UNEXPECTED_ERROR"));
        };
      });
    await pressInDialog("Try again");
    // Empty in between, so that screen readers announce the second failure too.
    expect(within(dialog()).getByRole("alert")).toBeEmptyDOMElement();
    program.onReadRows = () => Promise.resolve(refuse(500, "UNEXPECTED_ERROR"));
    answer();
    await waitFor(() => {
      expect(button("Try again")).not.toHaveAttribute("aria-disabled", "true");
    });
    expect(dialog()).toHaveTextContent("But the rows could not be loaded");

    program.onReadRows = null;
    await pressInDialog("Try again");
    await isClosed();
    expect(program.changes).toHaveLength(1);
    expect(
      program.categories.filter((one) => one.name === "Snacks"),
    ).toHaveLength(1);
    expect(chosen("Payee")).toBe("Example Store");
    expect(chosen("Category")).toBe("Snacks");
    expect(field("Category")).toHaveFocus();
    await press("Confirm");
    await screen.findByText("1 row corrected and confirmed.");
  });

  test("closing chooses it too, and nothing is confirmed with old rows", async () => {
    await addWithoutRows();
    await userEvent.keyboard("{Escape}");
    await isClosed();
    expect(chosen("Category")).toBe("Snacks");
    expect(chosen("Payee")).toBe("Example Store");

    program.onReadRows = null;
    program.review = program.review.map((row) => ({ ...row, type: "fee" }));
    await press("Confirm"); // refused, and the rows are loaded
    await screen.findByText(/^This row was changed/);
    expect(program.review[0]?.state).toBe("needs_review");
    await press("I've looked at it");
    await press("Confirm");
    await screen.findByText("1 row corrected and confirmed.");
  });

  test("the first Confirm loads the rows, and the second one works", async () => {
    await addWithoutRows();
    await pressInDialog("Close");
    await isClosed();
    program.onReadRows = null;
    await press("Confirm");
    expect(
      await screen.findByText(
        "Nothing was confirmed yet. The rows were loaded again, and what you entered is kept. Please check them and confirm once more.",
      ),
    ).toBeVisible();
    expect(screen.queryByText(/^This row was changed/)).toBeNull();
    expect(chosen("Payee")).toBe("Example Store");
    expect(chosen("Category")).toBe("Snacks");
    expect(program.review[0]?.state).toBe("needs_review");

    await press("Confirm");
    await screen.findByText("1 row corrected and confirmed.");
    expect(
      program.decisions.map(({ decision }) => decision.category_id),
    ).toEqual(["category-5", "category-5"]);
    expect(program.changes).toHaveLength(1); // the category was saved once
  });

  test("says so if the rows still cannot be loaded, or nothing answers", async () => {
    await addWithoutRows();
    await pressInDialog("Close");
    await isClosed();
    await press("Confirm");
    expect(
      await screen.findByText(
        "Nothing was confirmed yet, because the rows could not be loaded again. The program may have stopped. What you entered is kept. Try to confirm again in a moment.",
      ),
    ).toBeVisible();

    vi.stubGlobal("fetch", () => Promise.reject(new TypeError()));
    await press("Confirm");
    expect(
      await screen.findByText(
        /^Nothing was changed\. The program does not answer/,
      ),
    ).toBeVisible();
    expect(chosen("Payee")).toBe("Example Store");
    expect(chosen("Category")).toBe("Snacks");

    vi.stubGlobal("fetch", program.fetch);
    program.onReadRows = null;
    await press("Confirm");
    await screen.findByText(/confirm once more/);
    await press("Confirm");
    await screen.findByText("1 row corrected and confirmed.");
  });

  test("the category is chosen even if no list can be loaded", async () => {
    await openForm(unknownRow("1"));
    await press("New category");
    await userEvent.type(inDialog("Name"), "Snacks");
    const none = () => Promise.resolve(refuse(500, "UNEXPECTED_ERROR"));
    program.onReadRows = none;
    program.onReadCategories = none;
    await pressInDialog("Save");
    await screen.findByRole("heading", { name: "Snacks is saved" });
    await pressInDialog("Close");
    await isClosed();
    expect(chosen("Category")).toBe("Snacks");

    // The next time, the dialog starts with the form.
    await press("New category");
    expect(inDialog("Name")).toHaveValue("");
  });

  test("the same for an archived one that is used again", async () => {
    await openForm(unknownRow("1"));
    await add("Toys");
    await screen.findByRole("button", { name: "Use Toys again" });
    const none = () => Promise.resolve(refuse(500, "UNEXPECTED_ERROR"));
    program.onReadRows = none;
    program.onReadCategories = none;
    await pressInDialog("Use Toys again");
    await screen.findByRole("heading", { name: "Toys is saved" });
    await pressInDialog("Close");
    await isClosed();
    expect(chosen("Category")).toBe("Toys");
    expect(screen.getAllByRole("option", { name: "Toys" })).toHaveLength(1);
  });

  test("an answer after the dialog was closed chooses nothing", async () => {
    await openForm(unknownRow("1"));
    await press("New category");
    await userEvent.type(inDialog("Name"), "Snacks");
    let answer = () => {};
    const { onReadCategories } = program;
    program.onReadCategories = () =>
      new Promise((resolve) => {
        answer = () => {
          program.onReadCategories = onReadCategories;
          void onReadCategories().then(resolve);
        };
      });
    await pressInDialog("Save");
    await pressInDialog("Cancel");
    await isClosed();
    answer();
    await screen.findByRole("option", { name: "Snacks" });
    expect(field("Category")).toHaveValue("");
    expect(button("New category")).toHaveFocus();
    // The rows were loaded again all the same.
    await userEvent.selectOptions(field("Payee"), "Example Store");
    await userEvent.selectOptions(field("Category"), "Snacks");
    await press("Confirm");
    await screen.findByText("1 row corrected and confirmed.");
  });
});

describe("for a payee", () => {
  const list = () =>
    within(screen.getByRole("list", { name: "Chosen categories" }))
      .getAllByRole("listitem")
      .map((one) => one.textContent.replace(/Remove$/, ""));

  test("a new category goes into the list of the payee", async () => {
    openPage(program, "#/payees");
    await press("Change Example Store");
    await userEvent.type(field("Name"), " Two");
    await press("New category");
    expect(dialog()).toHaveTextContent(
      "The category is saved right away, even if you do not save the payee.",
    );
    expect(inDialog("Kind")).toHaveValue("expense");
    await userEvent.type(inDialog("Name"), "Snacks");
    await pressInDialog("Save");
    await isClosed();

    expect(list()).toEqual(["Snacks"]);
    expect(field("Possible categories")).toHaveFocus();
    expect(field("Name")).toHaveValue("Example Store Two");
    expect(program.payees[0]?.category_ids).toEqual([]); // not saved yet
    await press("Save");
    await screen.findByText("Example Store Two was saved.");
    expect(program.payees[0]?.category_ids).toEqual(["category-5"]);
  });

  test("an archived one is listed once, also if the categories cannot be loaded", async () => {
    openPage(program, "#/payees");
    await press("Change Example Store");
    await add("Toys");
    await screen.findByRole("button", { name: "Use Toys again" });
    program.onReadCategories = () =>
      Promise.resolve(refuse(500, "UNEXPECTED_ERROR"));
    await pressInDialog("Use Toys again");
    await isClosed();
    expect(list()).toEqual(["Toys"]);
  });

  test("the Categories page does not offer to choose one", async () => {
    openPage(program, "#/categories");
    await press("Add category");
    await userEvent.type(field("Name"), "Food");
    await press("Save");
    await screen.findByText(/^Another category in the same place/);
    expect(screen.queryByRole("button", { name: "Choose Food" })).toBeNull();
  });

  test("one that it has already is not added twice", async () => {
    const [store] = program.payees;
    if (store) store.category_ids = ["food"];
    openPage(program, "#/payees");
    await press("Change Example Store");
    await add("Food");
    await screen.findByText(/^You already have Food,/);
    await pressInDialog("Choose Food");
    await isClosed();
    expect(list()).toEqual(["Food"]);
    await press("Save");
    await screen.findByText("Example Store was saved.");
    expect(program.payees[0]?.category_ids).toEqual(["food"]);
  });
});
