import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Category, Payee, ReviewRow, RowWithPayee } from "@/lib/api";
import { KEEP, refundOf, startValues, typesWith } from "@/lib/correction";
import { whyNoPurchases } from "@/lib/review";

import {
  FakeProgram,
  incompleteRow,
  openPage,
  refuse,
  reviewRow,
} from "./program";

function category(
  id: string,
  name: string,
  kind: Category["kind"],
  other: Partial<Category> = {},
): Category {
  return {
    id,
    name,
    kind,
    description: "",
    parent_id: null,
    template_key: null,
    is_active: true,
    revision: 1,
    ...other,
  };
}

function payee(
  id: string,
  name: string,
  category_ids: string[],
  other: Partial<Payee> = {},
): Payee {
  return {
    id,
    name,
    kind: "merchant",
    merchant_type: null,
    ask_each_time: false,
    is_active: true,
    revision: 1,
    aliases: [],
    category_ids,
    ...other,
  };
}

const CATEGORIES = [
  category("food", "Food", "expense"),
  category("fun", "Fun", "expense"),
  category("old", "Old things", "expense", { is_active: false }),
  category("pay", "Pay", "income"),
  category("friends", "Friends", "transfer"),
  category("none", "Neither", "neutral"),
];

/** Money that came in and could be a transfer, for example from a friend. */
function moneyIn(id: string, other: Partial<ReviewRow> = {}): ReviewRow {
  return {
    ...incompleteRow(id),
    amount: "20.00",
    type: "transfer_candidate",
    type_with_category: {
      expense: "refund",
      income: "income",
      transfer: "transfer_candidate",
      neutral: "transfer_candidate",
    },
    suitable_types: {
      expense: ["expense", "fee", "refund"],
      income: ["income"],
      transfer: ["transfer_candidate"],
      neutral: ["expense", "transfer_candidate"],
    },
    fitting_type: {
      expense: "refund",
      income: "income",
      transfer: "transfer_candidate",
      neutral: null,
    },
    ...other,
  };
}

/** A row whose type was found by a pattern, so a category does not change it. */
function strict(
  row: ReviewRow,
  type: "expense" | "refund" | "income",
): ReviewRow {
  const kinds = {
    expense: {
      expense: "expense",
      income: null,
      transfer: null,
      neutral: "expense",
    },
    refund: { expense: "refund", income: null, transfer: null, neutral: null },
    income: { expense: null, income: "income", transfer: null, neutral: null },
  } as const;
  return { ...row, type, type_with_category: kinds[type] };
}

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.categories = CATEGORIES;
  program.payees = [
    payee("payee-1", "Example Store", ["food"]),
    payee("books", "Example Books", ["fun"]),
    payee("both", "Example Both", ["food", "fun"]),
    payee("off", "Example Closed", ["fun"], { is_active: false }),
  ];
});

function button(name: string | RegExp) {
  return screen.getByRole("button", { name });
}

function field(name: string) {
  return screen.getByLabelText(name);
}

function choose(name: string, option: string) {
  return userEvent.selectOptions(field(name), option);
}

function chosen(name: string) {
  return within(field(name)).getByRole("option", { selected: true })
    .textContent;
}

function confirm() {
  return userEvent.click(button("Confirm"));
}

/** Writes over the name that the form suggests. */
async function enterName(name: string) {
  await userEvent.clear(field("Name"));
  await userEvent.type(field("Name"), name);
}

/** Opens the form for one row, or for all rows if there are several. */
async function correct(...rows: ReviewRow[]) {
  program.review = rows;
  openPage(program, "#/review");
  if (rows[0]?.state !== "needs_review")
    await userEvent.click(
      await screen.findByRole("button", { name: /^All: / }),
    );
  await screen.findByText(rows[0]?.original_text ?? "");
  if (rows.length === 1) await userEvent.click(button(/^Correct: /));
  else {
    await userEvent.click(screen.getByLabelText(/Select all/));
    await userEvent.click(button(/^Correct \(/));
  }
  await waitFor(() => {
    expect(
      within(field("Category")).getAllByRole("option").length,
    ).toBeGreaterThan(4);
  });
}

function sent() {
  return program.decisions.map((one) => one.decision);
}

/** An "always" choice for the payee, as the program sends it. */
function always(
  category: string,
  type: "expense" | "fee" | "refund",
): Partial<RowWithPayee> {
  const found = {
    id: category.toLowerCase(),
    name: category,
    parent_name: null,
  };
  return {
    category: {
      reason: "payee_default",
      candidates: [found],
      archived_match: null,
      day: null,
    },
    choice: {
      id: "choice-1",
      type,
      category: found,
      is_for_account: false,
      created_on: "2020-12-24",
      effect: "ready",
    },
    type_with_category: {
      expense: type,
      income: null,
      transfer: null,
      neutral: null,
    },
  };
}

describe("a chosen payee fills in", () => {
  const ONLY_ONE =
    "Suggested category: Fun. It is the only one of this payee that suits the type.";
  const CHOSEN = (category: string, name: string) =>
    `You chose ${category} for ${name} on 24 December 2020.`;

  test("the category that the list would show, and says why", async () => {
    await correct(incompleteRow("1"));
    await choose("Payee", "Example Books");
    expect(await screen.findByText(ONLY_ONE)).toHaveRole("status");
    expect(chosen("Category")).toBe("Fun");

    await choose("Payee", "Example Store");
    expect(await screen.findByText(/^Suggested category: Food/)).toBeVisible();
    expect(chosen("Category")).toBe("Food");
    expect(screen.queryByText(ONLY_ONE)).toBeNull();

    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()).toEqual([
      {
        row_ids: ["1"],
        action: "correct",
        payee: { id: "payee-1" },
        category_id: "food",
      },
    ]);
  });

  test("nothing if several are possible, and the user chooses", async () => {
    await correct(incompleteRow("1"));
    await choose("Payee", "Example Books");
    await screen.findByText(ONLY_ONE);
    await choose("Payee", "Example Both");
    expect(
      await screen.findByText(
        "No category yet: several of this payee suit the type (Food, Fun).",
      ),
    ).toBeVisible();
    expect(chosen("Category")).toBe("Choose");
  });

  test("nothing over the user's own category, and says nothing about it", async () => {
    await correct(incompleteRow("1"));
    await choose("Category", "Food");
    await choose("Payee", "Example Books");
    await waitFor(() => {
      expect(program.triedPayees).toEqual(["books"]);
    });
    expect(chosen("Category")).toBe("Food");
    expect(screen.queryByText(ONLY_ONE)).toBeNull();
  });

  test('the type of an "always" choice, which changes with the payee', async () => {
    program.withPayee = {
      books: always("Fun", "fee"),
      both: always("Food", "refund"),
    };
    await correct(incompleteRow("1"));
    await choose("Payee", "Example Books");
    expect(
      await screen.findByText(
        `${CHOSEN("Fun", "Example Books")} Type: Fee, because of your choice for this payee.`,
      ),
    ).toBeVisible();
    expect(chosen("Type")).toBe("As shown: Fee");

    await choose("Payee", "Example Both");
    await screen.findByText(/Type: Refund, because of your choice/);
    expect(chosen("Type")).toBe("As shown: Refund");

    await choose("Payee", "Example Store");
    await screen.findByText(/^Suggested category: Food/);
    expect(chosen("Type")).toBe("As shown: Spending");
    expect(screen.queryByText(/because of/)).toBeNull();

    await choose("Payee", "Example Books");
    await screen.findByText(/Type: Fee, because of your choice/);
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()).toEqual([
      {
        row_ids: ["1"],
        action: "correct",
        payee: { id: "books" },
        category_id: "fun",
        type: "fee",
      },
    ]);
  });

  test("no type over the one that the user chose", async () => {
    program.withPayee = { books: always("Fun", "fee") };
    await correct(incompleteRow("1"));
    await choose("Type", "Spending");
    await choose("Payee", "Example Books");
    expect(
      await screen.findByText(CHOSEN("Fun", "Example Books")),
    ).toBeVisible();
    expect(chosen("Type")).toBe("Spending");
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()[0]).toMatchObject({ category_id: "fun", type: "expense" });
  });

  test.each(["Example Store", "Another name, only for this"])(
    "the bank's type again if the old payee had a choice: %s",
    async (name) => {
      const { category, choice, type_with_category } = always("Fun", "fee");
      await correct(
        reviewRow("1", {
          ...(category && { category }),
          ...(choice && { choice }),
          ...(type_with_category && { type_with_category }),
        }),
      );
      expect(chosen("Type")).toBe("As shown: Fee");
      await choose("Payee", "Example Books");
      program.bankType = { ...reviewRow("1").type_with_category };
      await choose("Payee", name);
      expect(
        await screen.findByText(
          /Type: Spending, because of the bank's layout\.$/,
        ),
      ).toBeVisible();
      expect(chosen("Type")).toBe("As shown: Spending");
      if (name !== "Example Store") await enterName("Example Stand");
      await choose("Category", "Food");
      await confirm();
      await screen.findByText("1 row corrected and confirmed.");
      // The program still knows the row with the old choice.
      expect(sent()[0]).toMatchObject({ category_id: "food", type: "expense" });
    },
  );

  test("only what all rows would get", async () => {
    await correct(incompleteRow("1"), incompleteRow("2"));
    await choose("Payee", "Example Books");
    await screen.findByText(ONLY_ONE);
    expect(chosen("Category")).toBe("Fun");

    program.onTryPayee = () =>
      Promise.resolve(
        Response.json(
          ["Food", "Fun"].map((name, index) => ({
            ...incompleteRow(String(index + 1)),
            row_id: String(index + 1),
            ...always(name, "expense"),
          })),
        ),
      );
    await choose("Payee", "Example Both");
    expect(
      await screen.findByText(
        "No category yet: these rows would get different ones with this payee.",
      ),
    ).toBeVisible();
    expect(chosen("Category")).toBe("Choose");
  });

  test("the offer for a refund, with one click", async () => {
    const row = incompleteRow("1");
    await correct({
      ...moneyIn("1"),
      type: "unknown",
      type_reason: { ...row.type_reason, direction: "money_in" },
    });
    await choose("Payee", "Example Books");
    const offer = await screen.findByRole("button", { name: "Refund to Fun" });
    // The line above does not say it again.
    expect(screen.queryByText(/If it is a refund/)).toBeNull();
    await userEvent.click(offer);
    expect(chosen("Category")).toBe("Fun");
  });

  test("nothing for a new payee, and does not say so", async () => {
    await correct(incompleteRow("1"));
    await choose("Payee", "Another name, only for this");
    await waitFor(() => {
      expect(program.triedPayees).toEqual([null]);
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(chosen("Category")).toBe("Choose");
    expect(screen.queryByText(/No category yet/)).toBeNull();
  });

  test("nothing if a row that the user confirmed has another category", async () => {
    await correct(
      incompleteRow("1"),
      reviewRow("2", {
        decision: {
          type: "expense",
          payee: { id: null, name: "Someone" },
          category: { id: "food", name: "Food", parent_name: null },
        },
      }),
    );
    await choose("Payee", "Example Books");
    await screen.findByText(/these rows would get different ones/);
    expect(chosen("Category")).toBe("Choose");
  });

  test("no type if the rows would get different ones", async () => {
    program.onTryPayee = () =>
      Promise.resolve(
        Response.json(
          (["fee", "refund"] as const).map((type, index) => ({
            ...incompleteRow(String(index + 1)),
            row_id: String(index + 1),
            ...always("Fun", type),
          })),
        ),
      );
    await correct(incompleteRow("1"), incompleteRow("2"));
    await choose("Payee", "Example Books");
    await screen.findByText(/The types follow your choice for this payee\./);
    await confirm();
    expect(
      await screen.findByText(/these rows get different types\. Choose one/),
    ).toBeVisible();
    expect(sent()).toEqual([]);
    await choose("Type", "Fee");
    await confirm();
    await screen.findByText("2 rows corrected and confirmed.");
    expect(sent()[0]).toMatchObject({ category_id: "fun", type: "fee" });
  });

  test("nothing until the answer is there, and then the message goes", async () => {
    let answerNow: () => void = () => undefined;
    program.onTryPayee = (id) =>
      id === "books"
        ? new Promise((resolve) => {
            answerNow = () => {
              resolve(
                Response.json([
                  {
                    ...incompleteRow("1"),
                    row_id: "1",
                    ...always("Fun", "expense"),
                  },
                ]),
              );
            };
          })
        : null;
    await correct(incompleteRow("1"));
    await choose("Payee", "Example Store");
    await screen.findByText(/^Suggested category: Food/);
    await choose("Payee", "Example Books");
    // Not the category of the payee before.
    expect(chosen("Category")).toBe("Choose");
    await confirm();
    expect(await screen.findByText("Choose a category.")).toBeVisible();
    answerNow();
    await waitFor(() => {
      expect(chosen("Category")).toBe("Fun");
    });
    expect(screen.queryByText("Choose a category.")).toBeNull();
  });

  test("nothing from a late answer for an earlier payee", async () => {
    let answerLate: (answer: Response) => void = () => undefined;
    program.onTryPayee = (id) =>
      id === "books"
        ? new Promise((resolve) => {
            answerLate = resolve;
          })
        : null;
    await correct(incompleteRow("1"));
    await choose("Payee", "Example Books");
    expect(chosen("Category")).toBe("Choose");
    await choose("Payee", "Example Store");
    await screen.findByText(/^Suggested category: Food/);
    answerLate(
      Response.json([
        { ...incompleteRow("1"), row_id: "1", ...always("Fun", "fee") },
      ]),
    );
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(chosen("Category")).toBe("Food");
    expect(chosen("Type")).toBe("As shown: Spending");
  });

  test("nothing if the program does not answer, and the user can still choose", async () => {
    program.onTryPayee = () => Promise.resolve(refuse(500, "INTERNAL_ERROR"));
    await correct(incompleteRow("1"));
    await choose("Payee", "Example Books");
    const message =
      "The program could not find out which category fits this payee. Choose one.";
    expect(await screen.findByText(message)).toBeVisible();
    expect(chosen("Category")).toBe("Choose");
    await choose("Category", "Food");
    expect(screen.queryByText(message)).toBeNull();
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()).toHaveLength(1);
  });

  test("the category for a payee that the form itself preselects", async () => {
    await correct({
      ...incompleteRow("1"),
      suggested_payee: "Example Books",
    });
    expect(chosen("Payee")).toBe("Example Books");
    expect(await screen.findByText(ONLY_ONE)).toBeVisible();
    expect(chosen("Category")).toBe("Fun");
  });
});

describe("one row", () => {
  test("starts with what the row shows, and sends only what is different", async () => {
    await correct(reviewRow("1"));
    expect(
      screen.getByRole("heading", { name: "Correct EXAMPLE STORE 1" }),
    ).toBeVisible();
    expect(field("Payee")).toHaveFocus();
    expect(chosen("Payee")).toBe("As shown: Example Store");
    expect(chosen("Category")).toBe("As shown: Food: Snacks");
    expect(chosen("Type")).toBe("As shown: Spending");
    // The other categories do not contain archived ones.
    expect(within(field("Category")).queryByText(/Old things/)).toBeNull();

    await choose("Category", "Fun");
    await confirm();
    expect(
      await screen.findByText("1 row corrected and confirmed."),
    ).toBeVisible();
    expect(sent()).toEqual([
      { row_ids: ["1"], action: "correct", category_id: "fun" },
    ]);
  });

  test("a complete row can be confirmed as it is", async () => {
    await correct(reviewRow("1"));
    await confirm();
    expect(await screen.findByText("1 row confirmed.")).toBeVisible();
    expect(sent()).toEqual([{ row_ids: ["1"], action: "confirm" }]);
  });

  test("a row that is confirmed already needs a change", async () => {
    await correct(
      reviewRow("1", { state: "confirmed", can_be_confirmed: false }),
    );
    await confirm();
    expect(await screen.findByText(/Nothing is different yet/)).toBeVisible();
    expect(sent()).toEqual([]);
  });

  test("a row without payee and category needs both", async () => {
    await correct(incompleteRow("1"));
    await confirm();
    expect(await screen.findByText("Choose a payee.")).toBeVisible();
    expect(screen.getByText("Choose a category.")).toBeVisible();
    expect(field("Payee")).toHaveFocus();
    expect(sent()).toEqual([]);

    // The only category of the new payee is chosen, and the user sees it.
    await choose("Payee", "Example Books");
    expect(chosen("Category")).toBe("Fun");
    await waitFor(() => {
      expect(screen.queryByText("Choose a payee.")).toBeNull();
    });
    expect(screen.queryByText("Choose a category.")).toBeNull();
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()).toEqual([
      {
        row_ids: ["1"],
        action: "correct",
        payee: { id: "books" },
        category_id: "fun",
      },
    ]);
  });

  test("a message goes away as soon as the user chooses", async () => {
    await correct(incompleteRow("1"));
    await confirm();
    await screen.findByText("Choose a category.");
    await choose("Category", "Fun");
    await waitFor(() => {
      expect(screen.queryByText("Choose a category.")).toBeNull();
    });
    expect(screen.getByText("Choose a payee.")).toBeVisible();
  });

  test("another payee takes the old suggestion away, but not the user's choice", async () => {
    await correct(reviewRow("1"));
    await choose("Payee", "Example Both");
    expect(chosen("Category")).toBe("Choose");
    // It can still be chosen again.
    await choose("Category", "As shown: Food: Snacks");
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()).toEqual([
      { row_ids: ["1"], action: "correct", payee: { id: "both" } },
    ]);
  });

  test("the user's own category stays with another payee", async () => {
    await correct(reviewRow("1"));
    await choose("Category", "Food");
    await choose("Payee", "Example Books");
    expect(chosen("Category")).toBe("Food");
  });

  test("a confirmed category stays with another payee", async () => {
    await correct(
      reviewRow("1", {
        decision: {
          type: "expense",
          payee: { id: null, name: "Someone" },
          category: { id: "food", name: "Food", parent_name: null },
        },
      }),
    );
    expect(chosen("Payee")).toBe("As shown: Someone");
    await choose("Payee", "Example Books");
    expect(chosen("Category")).toBe("As shown: Food");
    expect(program.triedPayees).toEqual([]);
  });

  test("the categories of the payee come first, without archived ones", async () => {
    program.payees = program.payees.map((one) =>
      one.id === "both"
        ? { ...one, category_ids: ["food", "fun", "old"] }
        : one,
    );
    await correct(incompleteRow("1"));
    await choose("Payee", "Example Both");
    const group = screen.getByRole("group", {
      name: "Possible categories of this payee",
    });
    expect(
      within(group)
        .getAllByRole("option")
        .map((one) => one.textContent),
    ).toEqual(["Food", "Fun"]);
    expect(field("Category")).toHaveValue("");
  });

  test("Cancel changes nothing and returns to the row", async () => {
    await correct(reviewRow("1"));
    await choose("Category", "Fun");
    await userEvent.click(button("Cancel"));
    expect(sent()).toEqual([]);
    expect(
      await screen.findByRole("checkbox", { name: /Select EXAMPLE STORE 1/ }),
    ).toHaveFocus();
  });

  test("a row that is left out must be put back first", async () => {
    program.review = [reviewRow("1", { state: "left_out" })];
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: "All: 1" }),
    );
    await screen.findByText("EXAMPLE STORE 1");
    expect(screen.queryByRole("button", { name: /^Correct: / })).toBeNull();
  });
});

test("a confirmed row starts with the type that the user confirmed", async () => {
  await correct(
    moneyIn("1", {
      state: "confirmed",
      decision: {
        type: "refund",
        payee: { id: "books", name: "Example Books" },
        category: { id: "fun", name: "Fun", parent_name: null },
      },
    }),
  );
  expect(chosen("Type")).toBe("As shown: Refund");
});

describe("a typed name", () => {
  test("is only for these rows", async () => {
    await correct(incompleteRow("1"));
    program.payees = [];
    await choose("Payee", "Another name, only for this");
    expect(field("Name")).toHaveAttribute("maxlength", "80");
    expect(screen.getByText(/This name is not saved/)).toBeVisible();
    await choose("Category", "Fun");
    await userEvent.clear(field("Name"));
    await confirm();
    expect(await screen.findByText("Enter a name.")).toBeVisible();
    await enterName(" Invented Shop ");
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()[0]?.payee).toEqual({ name: "Invented Shop" });
    expect(program.payees).toHaveLength(0); // it was not saved
  });

  test("of a saved payee is offered as this payee", async () => {
    await correct(incompleteRow("1"));
    await choose("Payee", "Another name, only for this");
    await enterName("example  BOOKS");
    expect(
      screen.getByText("Example Books is one of your payees."),
    ).toBeVisible();
    await choose("Category", "Food");
    await confirm();
    expect(
      await screen.findByText(/Use it, or enter another name/),
    ).toBeVisible();
    expect(sent()).toEqual([]);

    await userEvent.click(button("Use Example Books"));
    expect(field("Payee")).toHaveFocus();
    expect(chosen("Payee")).toBe("Example Books");
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()[0]?.payee).toEqual({ id: "books" });
  });

  test("says if that payee is switched off", async () => {
    await correct(incompleteRow("1"));
    await choose("Payee", "Another name, only for this");
    await enterName("Example Closed");
    expect(screen.getByText(/but it is switched off/)).toBeVisible();
    await userEvent.click(button("Use Example Closed"));
    expect(chosen("Payee")).toBe("Example Closed (switched off)");
    expect(chosen("Category")).toBe("Fun");
  });
});

describe("a refund of an unknown type", () => {
  const asRefund = (id: string, name: string): ReviewRow["as_refund"] => ({
    reason: "purchase_choice",
    candidates: [{ id, name, parent_name: null }],
    archived_match: null,
    day: null,
  });
  const unknown = (id: string, other: Partial<ReviewRow> = {}) => ({
    ...moneyIn(id),
    type: "unknown" as const,
    payee: reviewRow(id).payee,
    as_refund: asRefund("food", "Food"),
    ...other,
  });

  test("FIN-28: one button takes the category, and the user still confirms", async () => {
    await correct(unknown("1"));
    expect(screen.getByText("You chose it for purchases here.")).toBeVisible();
    expect(chosen("Category")).toBe("Choose");
    await userEvent.click(button("Refund to Food"));
    expect(chosen("Category")).toBe("Food");
    expect(field("Category")).toHaveFocus();
    expect(
      screen.getByText("The category sets the type: Refund."),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Refund to/ })).toBeNull();
    expect(sent()).toEqual([]);
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()).toEqual([
      { row_ids: ["1"], action: "correct", category_id: "food" },
    ]);
  });

  test("another payee or a category of the user ends the offer", async () => {
    await correct(unknown("1"));
    await choose("Payee", "Another name, only for this");
    expect(screen.queryByRole("button", { name: /^Refund to/ })).toBeNull();
  });

  test("several rows need the same category", () => {
    const [a, b] = [unknown("1"), unknown("2")];
    const other = unknown("3", { as_refund: asRefund("fun", "Fun") });
    expect(refundOf([a, b])?.category.id).toBe("food");
    expect(refundOf([a, other])).toBeNull();
    expect(refundOf([a, unknown("4", { as_refund: null })])).toBeNull();
  });
});

describe("earlier purchases of another amount", () => {
  const CARD = {
    reference_key: "example-card",
    institution: "",
    currency_code: "CAD",
    changeover_date: null,
    is_imported: false,
    is_active: true,
    revision: 1,
  };
  const purchase = (
    id: string,
    amount: string,
    category: string,
    account_id = reviewRow("1").account_id,
  ) => ({
    row_id: id,
    account_id,
    date: "2025-10-02",
    amount,
    currency_code: "CAD",
    category: { id: category.toLowerCase(), name: category, parent_name: null },
  });
  const refund = (id = "1"): ReviewRow => ({
    ...moneyIn(id),
    type: "unknown",
    payee: reviewRow(id).payee,
    earlier_purchases: [
      purchase("a", "-60.00", "Food"),
      purchase("b", "-20.00", "Fun", "other-account"),
    ],
  });

  test("FIN-28: one click takes the category, and the user still confirms", async () => {
    program.accounts = [
      { ...CARD, id: reviewRow("1").account_id, name: "Example Checking" },
      { ...CARD, id: "other-account", name: "Example Card" },
    ];
    await correct(refund());
    const list = screen.getByRole("list", {
      name: "If this is a refund: which purchase was it for? No confirmed or ready purchase in this account has the same amount.",
    });
    const [first, second] = within(list).getAllByRole("listitem");
    expect(first).toHaveTextContent("2 October 2025, -60.00 CAD, Food");
    expect(first).not.toHaveTextContent("(");
    expect(second).toHaveTextContent("-20.00 CAD, Fun (Example Card)");
    await userEvent.click(button("Use Fun from 2 October 2025, -20.00 CAD"));
    expect(chosen("Category")).toBe("Fun");
    expect(field("Category")).toHaveFocus();
    expect(
      screen.getByText("The category sets the type: Refund."),
    ).toBeVisible();
    // The list stays, so that the user can take another one.
    expect(list).toBeVisible();
    expect(sent()).toEqual([]);
    expect((await axe.run(document.body)).violations).toEqual([]);
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()).toEqual([
      { row_ids: ["1"], action: "correct", category_id: "fun" },
    ]);
  });

  test("another payee has other purchases", async () => {
    await correct(refund());
    await choose("Payee", "Another name, only for this");
    expect(screen.queryByText(/which purchase/)).toBeNull();
  });

  test("a row that the bank calls a refund is not doubted", async () => {
    await correct({ ...refund(), type: "refund" });
    expect(
      screen.getByText(/^Which purchase was this refund for\?/),
    ).toBeVisible();
  });

  test("without any, the form says why", async () => {
    const waiting = { earlier_purchases: [], purchases_in_review: 2 };
    await correct({ ...refund(), ...waiting });
    const why =
      "If this is a refund: 2 purchases from this payee still need review.";
    expect(screen.getByText(why)).toBeVisible();
    await choose("Payee", "Another name, only for this");
    expect(screen.queryByText(why)).toBeNull();
  });

  test("a single one and none are said in words", () => {
    const said = (purchases_in_review: number | null) =>
      whyNoPurchases({ ...refund(), type: "refund", purchases_in_review });
    expect(said(1)).toBe("1 purchase from this payee still needs review.");
    expect(said(0)).toBe(
      "The open files have no earlier purchase from this payee to choose from.",
    );
    expect(said(null)).toBeNull();
    // It can be anything, such as wages, so that would only be noise.
    expect(whyNoPurchases({ ...refund(), purchases_in_review: 0 })).toBeNull();
  });

  test("several rows show none", async () => {
    await correct(refund("1"), refund("2"));
    expect(screen.queryByText(/which purchase/)).toBeNull();
  });
});

test("the form says that refunds go back to review", async () => {
  program.refundsBack = 1;
  await correct(moneyIn("1", { payee: reviewRow("1").payee }));
  await choose("Category", "Food");
  await confirm();
  expect(
    await screen.findByText(
      "1 row corrected and confirmed. 1 refund goes back to review, because its purchase now has another category than your choice or rule gives.",
    ),
  ).toBeVisible();
});

describe("the type", () => {
  test("FIN-27: a repayment becomes a refund, and the form says so before", async () => {
    await correct(moneyIn("1"));
    await choose("Payee", "Example Store");
    // As in the list: a possible transfer does not become spending by itself.
    expect(
      await screen.findByText(
        "No category yet: no possible category of this payee suits the type.",
      ),
    ).toBeVisible();
    expect(chosen("Category")).toBe("Choose");
    await choose("Category", "Food");
    expect(
      screen.getByText("The category sets the type: Refund."),
    ).toBeVisible();
    await choose("Category", "Friends");
    expect(screen.getByText("Type: Possible transfer.")).toBeVisible();
    await choose("Category", "Food");
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    // The type is not sent, so it follows another category later.
    expect(sent()[0]).not.toHaveProperty("type");
  });

  test("a category that does not suit says why, and the type changes only with a click", async () => {
    await correct(reviewRow("1"));
    await choose("Category", "Friends");
    expect(
      screen.getByText('"Friends" does not suit the type Spending.'),
    ).toBeVisible();
    expect(field("Type")).toBeInvalid();
    await confirm();
    expect(sent()).toEqual([]);
    expect(field("Type")).toHaveFocus();
    expect(chosen("Type")).toBe("As shown: Spending");

    await userEvent.click(button("Change to possible transfer"));
    expect(chosen("Type")).toBe("Possible transfer");
    expect(field("Type")).toHaveFocus();
    expect(screen.getByText("Type: Possible transfer.")).toBeVisible();
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()).toEqual([
      {
        row_ids: ["1"],
        action: "correct",
        category_id: "friends",
        type: "transfer_candidate",
      },
    ]);
  });

  test("income is not offered for a refund, but the user can choose it", async () => {
    await correct(strict(moneyIn("1"), "refund"));
    await choose("Payee", "Example Store");
    await choose("Category", "Pay");
    expect(
      screen.getByText(
        '"Pay" does not suit the type Refund. Choose another category or type.',
      ),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Change to/ })).toBeNull();
    await choose("Type", "Income");
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent()[0]?.type).toBe("income");
  });

  test("a refund that the user chose is not offered income either", async () => {
    await correct(moneyIn("1"));
    await choose("Type", "Refund");
    await choose("Category", "Pay");
    expect(screen.getByText(/does not suit the type Refund/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Change to/ })).toBeNull();
  });

  test("money that went out is never income", async () => {
    await correct(reviewRow("1"));
    await choose("Category", "Pay");
    expect(
      screen.getByText(/it is for income and money went out/),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Change to/ })).toBeNull();
  });

  test("an unknown type must be chosen for a category that does not say it", async () => {
    await correct(
      moneyIn("1", {
        type: "unknown",
        type_with_category: {
          expense: "refund",
          income: "income",
          transfer: "transfer_candidate",
          neutral: "unknown",
        },
      }),
    );
    expect(
      within(field("Type")).queryByRole("option", { name: "Unknown" }),
    ).toBeNull();
    await choose("Payee", "Example Store");
    await choose("Category", "Neither");
    expect(screen.getByText("The type is not known. Choose it.")).toBeVisible();
    await confirm();
    expect(sent()).toEqual([]);
  });
});

describe("several rows", () => {
  test.each([
    [true, [{ row_ids: ["1", "2"], action: "confirm" }]],
    [false, []],
  ])("without a change: all complete is %s", async (isComplete, expected) => {
    await correct(
      reviewRow("1"),
      reviewRow("2", { can_be_confirmed: isComplete }),
    );
    await confirm();
    await screen.findByText(
      isComplete ? "2 rows confirmed." : /Nothing is different yet/,
    );
    expect(sent()).toEqual(expected);
  });

  test("keep what each of them shows, and are one decision", async () => {
    await correct(reviewRow("1"), reviewRow("2"));
    expect(
      screen.getByRole("heading", { name: "Correct 2 rows" }),
    ).toBeVisible();
    expect(chosen("Payee")).toBe("As each row shows");
    await choose("Category", "Fun");
    expect(screen.getByText("Type: Spending for 2 rows.")).toBeVisible();
    await confirm();
    expect(
      await screen.findByText("2 rows corrected and confirmed."),
    ).toBeVisible();
    expect(sent()).toEqual([
      { row_ids: ["1", "2"], action: "correct", category_id: "fun" },
    ]);
    expect(button("Confirmed: 2")).toBeVisible();
  });

  test("need a choice if one of them has none, and only a few are listed", async () => {
    await correct(
      incompleteRow("1"),
      ...["2", "3", "4", "5", "6", "7"].map((id) => reviewRow(id)),
    );
    expect(chosen("Payee")).toBe("Choose");
    expect(chosen("Category")).toBe("Choose");
    expect(screen.getByText("and 2 more rows")).toBeVisible();
  });

  test("the types follow the category for each row", async () => {
    await correct(moneyIn("1"), reviewRow("2"));
    await choose("Category", "Food");
    expect(
      screen.getByText("Type: Refund for 1 row, Spending for 1 row."),
    ).toBeVisible();
  });
});

test("only those that can be corrected are taken, and then the selection ends", async () => {
  program.review = [
    reviewRow("1"),
    reviewRow("2", { state: "left_out" }),
    reviewRow("3"),
  ];
  openPage(program, "#/review");
  await userEvent.click(await screen.findByRole("button", { name: "All: 3" }));
  await screen.findByText("EXAMPLE STORE 2");
  await userEvent.click(screen.getByLabelText(/Select all/));
  await userEvent.click(button("Correct (2)"));
  expect(screen.getByRole("heading", { name: "Correct 2 rows" })).toBeVisible();
  await waitFor(() => {
    expect(within(field("Category")).getByText("Fun")).toBeInTheDocument();
  });
  await choose("Category", "Fun");
  await confirm();
  await screen.findByText("2 rows corrected and confirmed.");
  // The row that is left out was not corrected, so it is still selected.
  expect(screen.getByText("1 row selected")).toBeVisible();
});

describe("one type for several rows", () => {
  const offered = (category: string, ...rows: ReviewRow[]) => {
    const values = { ...startValues(rows), category };
    const result = typesWith(rows, values, CATEGORIES);
    return result && "problem" in result ? result : null;
  };

  test("is only offered if it suits all of them", () => {
    const out = reviewRow("1");
    expect(offered("friends", out, reviewRow("2"))).toEqual({
      problem: '"Friends" does not suit the type Spending for 2 rows.',
      offer: "transfer_candidate",
    });
    // The possible transfer has the offered type already.
    expect(offered("friends", out, moneyIn("2"))?.offer).toBe(
      "transfer_candidate",
    );
    // Spending is right for the first row, so it must not become a refund.
    const income = strict(moneyIn("2"), "income");
    expect(offered("food", out, income)).toEqual({
      problem:
        '"Food" does not suit the type Income for 1 row. Choose another category or type, or correct these rows separately.',
      offer: null,
    });
    expect(offered("food", income)?.offer).toBe("refund");
  });

  test("nothing is said as long as a category is missing", () => {
    const rows = [incompleteRow("1")];
    expect(typesWith(rows, startValues(rows), CATEGORIES)).toBeNull();
    const shown = [reviewRow("1")];
    expect(
      typesWith(shown, { ...startValues(shown), category: KEEP }, CATEGORIES),
    ).toEqual({ types: ["expense"] });
  });
});

describe("something changed", () => {
  const CHANGED =
    /what you entered is kept\. Please check them and confirm once more/;

  test("in another tab: everything that was entered stays, and nothing is repeated", async () => {
    await correct(incompleteRow("1"));
    await choose("Payee", "Another name, only for this");
    await enterName("Invented Shop");
    await choose("Category", "Fun");
    await choose("Type", "Fee");

    program.review = [reviewRow("1", { amount: "-9.99" })];
    program.somethingChanged();
    await confirm();

    expect(await screen.findByText(CHANGED)).toHaveRole("alert");
    expect(screen.getByText("-9.99 CAD")).toBeVisible();
    expect(field("Name")).toHaveValue("Invented Shop");
    expect(chosen("Category")).toBe("Fun");
    expect(chosen("Type")).toBe("Fee");
    expect(sent()).toHaveLength(1);
    expect(program.review[0]?.state).toBe("needs_review");

    await confirm();
    expect(
      await screen.findByText("1 row corrected and confirmed."),
    ).toBeVisible();
    expect(sent()).toHaveLength(2);
    expect(sent()[1]).toEqual(sent()[0]);
  });

  test("in another tab: a payee and a category that are gone must be chosen again", async () => {
    await correct(reviewRow("1"));
    await choose("Payee", "Example Books");
    await choose("Category", "Fun");
    program.payees = program.payees.filter((one) => one.id !== "books");
    program.categories = CATEGORIES.map((one) =>
      one.id === "fun" ? { ...one, is_active: false } : one,
    );
    program.somethingChanged();
    await confirm();
    await screen.findByText(CHANGED);
    expect(chosen("Payee")).toBe("Not there any more");
    expect(chosen("Category")).toBe("Not there any more");
    await confirm();
    expect(await screen.findByText(/This payee was deleted/)).toBeVisible();
    expect(screen.getByText(/deleted or archived/)).toBeVisible();
    expect(sent()).toHaveLength(1);
  });

  test("in another tab: a row that lost its payee needs one", async () => {
    await correct(reviewRow("1"));
    await choose("Category", "Fun");
    program.review = [incompleteRow("1")];
    program.somethingChanged();
    await confirm();
    await screen.findByText(CHANGED);
    await confirm();
    expect(await screen.findByText("Choose a payee.")).toBeVisible();
    expect(sent()).toHaveLength(1);
  });

  test("in another tab: a row that lost its category needs one", async () => {
    await correct(reviewRow("1"));
    await choose("Type", "Fee");
    program.review = [
      reviewRow("1", {
        category: {
          reason: "none_chosen",
          candidates: [],
          archived_match: null,
          day: null,
        },
      }),
    ];
    program.somethingChanged();
    await confirm();
    await screen.findByText(CHANGED);
    await confirm();
    expect(await screen.findByText("Choose a category.")).toBeVisible();
    expect(sent()).toHaveLength(1);
  });

  test("in another tab: rows that are left out or closed are not corrected", async () => {
    await correct(reviewRow("1"), reviewRow("2"), reviewRow("3"));
    await choose("Category", "Fun");
    program.review = [reviewRow("1"), reviewRow("2", { state: "left_out" })];
    program.somethingChanged();
    await confirm();
    expect(
      await screen.findByText(/^2 rows cannot be corrected any more/),
    ).toBeVisible();
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    expect(sent().at(-1)?.row_ids).toEqual(["1"]);
  });

  test("in another tab: without any row, nothing is sent", async () => {
    await correct(reviewRow("1"));
    await choose("Category", "Fun");
    program.review = [];
    program.somethingChanged();
    await confirm();
    expect(
      await screen.findByText(/None of these rows can be corrected/),
    ).toBeVisible();
    await confirm();
    expect(sent()).toHaveLength(1);
  });

  test("on this page: the next click works", async () => {
    await correct(reviewRow("1"));
    await choose("Category", "Fun");
    await confirm();
    await screen.findByText("1 row corrected and confirmed.");
    await userEvent.click(button("Undo"));
    expect(await screen.findByText("Undone for 1 row.")).toBeVisible();
    await userEvent.click(button(/^Correct: /));
    await choose("Category", "Food");
    await confirm();
    expect(
      await screen.findByText("1 row corrected and confirmed."),
    ).toBeVisible();
    expect(program.decisions.map((one) => one.revision)).toEqual([
      '"1"',
      '"3"',
    ]);
  });
});

test("axe-core finds no problem in the form", async () => {
  await correct(reviewRow("1"));
  await choose("Payee", "Another name, only for this");
  await enterName("Example Closed");
  await choose("Category", "Friends");
  const { violations } = await axe.run(document, {
    rules: { "color-contrast": { enabled: false } }, // needs a real browser
  });
  expect(violations.map(({ id, nodes }) => [id, nodes[0]?.html])).toEqual([]);
});
