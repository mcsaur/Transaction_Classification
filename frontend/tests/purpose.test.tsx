import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, expect, test } from "vitest";

import type { Category, Payee, ReviewRow } from "@/lib/api";

import { FakeProgram, incompleteRow, openPage, reviewRow } from "./program";

// FIN-27: what a payment from or to a person was for. All names are invented.

function category(
  id: string,
  kind: Category["kind"],
  template_key: string | null = null,
): Category {
  return {
    id,
    name: id,
    kind,
    description: "",
    parent_id: null,
    template_key,
    is_active: true,
    revision: 1,
  };
}

const CATEGORIES = [
  category("Food", "expense"),
  category("Presents", "expense", "gifts.gifts"),
  category("Pay", "income"),
  category("Other income", "income", "income.other"),
  category("Friends", "transfer", "transfer.friends"),
];

const FRIEND: Payee = {
  id: "friend",
  name: "Example Friend",
  kind: "person",
  merchant_type: null,
  ask_each_time: true,
  is_active: true,
  revision: 1,
  aliases: [],
  category_ids: [],
};
const STORE: Payee = {
  ...FRIEND,
  id: "store",
  name: "Example Shop",
  kind: "merchant",
  ask_each_time: false,
};

/** A payment from or to the friend. The program does not know what it was for. */
function payment(
  direction: "money_in" | "money_out",
  other: Partial<ReviewRow> = {},
): ReviewRow {
  const isIn = direction === "money_in";
  const row = incompleteRow("1");
  return {
    ...row,
    amount: isIn ? "20.00" : "-20.00",
    type: isIn ? "unknown" : "expense",
    type_reason: { ...row.type_reason, direction },
    payee: {
      reason: "text",
      candidates: [{ id: "friend", name: "Example Friend" }],
      match: null,
      text: null,
    } as unknown as ReviewRow["payee"],
    type_with_category: {
      expense: isIn ? "refund" : "expense",
      income: isIn ? "income" : null,
      transfer: "transfer_candidate",
      neutral: isIn ? "transfer_candidate" : "expense",
    },
    suitable_types: {
      expense: isIn ? ["expense", "fee", "refund"] : ["expense", "fee"],
      income: isIn ? ["income"] : [],
      transfer: ["transfer_candidate"],
      neutral: ["expense", "transfer_candidate"],
    },
    ...other,
  };
}

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.categories = CATEGORIES;
  program.payees = [FRIEND, STORE];
  program.accounts = [
    {
      id: "id-1",
      reference_key: "example-checking",
      name: "Checking",
      institution: "Example Bank",
      currency_code: "CAD",
      changeover_date: null,
      is_imported: true,
      is_active: true,
      revision: 1,
    },
  ];
});

const QUESTION = "What was this for?";
const REPAYS = "Repays something I bought";
const SHARE = "My share of something";
const FRIENDS = "Help or a loan, or paying it back";
const GIFT = "A gift";

function chosen(name: string) {
  return within(screen.getByLabelText(name)).getByRole("option", {
    selected: true,
  }).textContent;
}

/** The answer that is shown, or null. */
function answer() {
  const [first] = within(screen.getByRole("group", { name: QUESTION }))
    .getAllByRole("radio")
    .filter((one) => (one as HTMLInputElement).checked);
  return first ? (first as HTMLInputElement).labels?.[0]?.textContent : null;
}

function choose(name: string, option: string) {
  return userEvent.selectOptions(screen.getByLabelText(name), option);
}

async function correct(row: ReviewRow) {
  program.review = [row];
  openPage(program, "#/review");
  await screen.findByText(row.original_text);
  await userEvent.click(screen.getByRole("button", { name: /^Correct: / }));
  await waitFor(() => {
    expect(
      within(screen.getByLabelText("Category")).getAllByRole("option").length,
    ).toBeGreaterThan(3);
  });
}

async function confirm() {
  await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
  await screen.findByText(/^1 row (corrected and )?confirmed\./);
  const [first] = program.decisions;
  return first?.decision;
}

const ASKED = { row_ids: ["1"], action: "correct" };

test.each([
  ["money_in", FRIENDS, "Friends", "transfer_candidate"],
  ["money_in", GIFT, "Other income", "income"],
  ["money_out", FRIENDS, "Friends", "transfer_candidate"],
  ["money_out", GIFT, "Presents", "expense"],
] as const)(
  "%s: %s sets category and type, and the user still confirms",
  async (direction, label, category_id, type) => {
    await correct(payment(direction));
    expect(answer()).toBeNull();
    await userEvent.click(screen.getByLabelText(label));
    expect(answer()).toBe(label);
    expect(chosen("Category")).toBe(category_id);
    expect(program.decisions).toEqual([]);
    // The answer itself is not sent.
    expect(await confirm()).toEqual({ ...ASKED, category_id, type });
  },
);

test.each([
  ["money_in", REPAYS, "refund"],
  ["money_out", SHARE, "expense"],
] as const)(
  "%s: after %s, the user chooses the category",
  async (direction, label, type) => {
    await correct(payment(direction));
    await userEvent.click(screen.getByLabelText(label));
    expect(answer()).toBe(label);
    expect(chosen("Category")).toBe("Choose");
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("Choose a category.")).toBeVisible();
    await choose("Category", "Food");
    expect(answer()).toBe(label);
    expect(await confirm()).toEqual({ ...ASKED, category_id: "Food", type });
  },
);

test("a category without an answer is enough, and shows the answer", async () => {
  await correct(payment("money_in"));
  await choose("Category", "Food");
  expect(answer()).toBe(REPAYS);
  await choose("Category", "Friends");
  expect(answer()).toBe(FRIENDS);
  await choose("Category", "Pay");
  expect(answer()).toBeNull(); // such as wages: none of the answers
  expect(await confirm()).toEqual({ ...ASKED, category_id: "Pay" });
});

test("another answer does not keep the category of a gift", async () => {
  await correct(payment("money_out"));
  await userEvent.click(screen.getByLabelText(GIFT));
  await userEvent.click(screen.getByLabelText(SHARE));
  expect(chosen("Category")).toBe("Choose");
  await choose("Category", "Food");
  // The same answer again keeps what the user chose.
  await userEvent.click(screen.getByLabelText(SHARE));
  expect(chosen("Category")).toBe("Food");
});

test("a default is shown as the answer and accepted with one click", async () => {
  const friends = { id: "Friends", name: "Friends", parent_name: null };
  await correct(
    payment("money_out", {
      asks_each_time: true,
      can_be_confirmed: true,
      category: {
        reason: "payee_default",
        candidates: [friends],
        archived_match: null,
        day: null,
      },
      choice: {
        id: "choice",
        type: "transfer_candidate",
        category: friends,
        is_for_account: false,
        created_on: "2026-10-01",
        effect: "asks_each_time",
      },
    }),
  );
  expect(answer()).toBe(FRIENDS);
  expect(await confirm()).toEqual({ row_ids: ["1"], action: "confirm" });
});

test.each([
  ["missing", CATEGORIES.filter((one) => !one.template_key)],
  [
    "archived",
    CATEGORIES.map((one) => ({
      ...one,
      is_active: one.name === "Food" || one.name === "Pay",
    })),
  ],
])(
  "a usual category that is %s is not added; the user chooses",
  async (_, categories) => {
    const own = category("Own gifts", "expense");
    program.categories = [...categories, own, category("Loans", "transfer")];
    await correct(payment("money_out"));
    const missing =
      "Your usual category for this is missing or archived. Choose another one.";
    await userEvent.click(screen.getByLabelText(FRIENDS));
    expect(screen.getByText(missing)).toBeVisible();
    await userEvent.click(screen.getByLabelText(SHARE));
    expect(answer()).toBe(SHARE);
    await userEvent.click(screen.getByLabelText(GIFT));
    expect([answer(), chosen("Category")]).toEqual([GIFT, "Choose"]);
    expect(screen.getByText(missing)).toBeVisible();
    await choose("Category", "Own gifts");
    expect(answer()).toBe(GIFT);
    expect(screen.queryByText(missing)).toBeNull();
    // Both are spending, so a category that the user chose can stay.
    await userEvent.click(screen.getByLabelText(SHARE));
    expect([answer(), chosen("Category")]).toEqual([SHARE, "Own gifts"]);
    await userEvent.click(screen.getByLabelText(GIFT));
    await choose("Category", "Own gifts");
    expect(await confirm()).toEqual({
      ...ASKED,
      category_id: "Own gifts",
      type: "expense",
    });
  },
);

test("only a person who is asked about gets the question", async () => {
  await correct(payment("money_in"));
  expect(screen.getByRole("group", { name: QUESTION })).toBeVisible();
  await choose("Payee", "Example Shop");
  expect(screen.queryByRole("group", { name: QUESTION })).toBeNull();
});

test.each([
  ["money_in", ["Presents"], "Choose", []],
  // The type is not known, so it is only offered, as in the list.
  ["money_in", ["Presents", "Food"], "Choose", ["Refund to Food"]],
  ["money_out", ["Presents"], "Presents", []],
] as const)(
  "choosing the friend for %s with the categories %s suggests: %s, offers: %s",
  async (direction, category_ids, suggested, offered) => {
    program.payees = [{ ...FRIEND, category_ids: [...category_ids] }, STORE];
    await correct(payment(direction, { payee: incompleteRow("1").payee }));
    await choose("Payee", "Example Friend");
    await waitFor(() => {
      expect(chosen("Category")).toBe(suggested);
      expect(
        screen
          .queryAllByRole("button", { name: /^Refund to/ })
          .map((one) => one.textContent),
      ).toEqual(offered);
    });
    // The user can choose it.
    await choose("Category", "Presents");
    expect(chosen("Category")).toBe("Presents");
  },
);

test.each([
  ["Presents", "Choose"],
  ["Food", "As shown: Food"],
])(
  "the bank's category %s becomes this for money from the friend: %s",
  async (name, shown) => {
    await correct(
      payment("money_in", {
        payee: incompleteRow("1").payee,
        type: "refund",
        category: {
          reason: "bank_category",
          candidates: [{ id: name, name, parent_name: null }],
          archived_match: null,
          day: null,
        },
      }),
    );
    await choose("Payee", "Example Friend");
    expect(chosen("Category")).toBe(shown);
  },
);

test("switched off for the person, it does not come up", async () => {
  program.payees = [{ ...FRIEND, ask_each_time: false }];
  await correct(payment("money_in"));
  expect(screen.queryByRole("group", { name: QUESTION })).toBeNull();
});

test("a new payee that is saved as a person gets it too", async () => {
  await correct(payment("money_in", { payee: incompleteRow("1").payee }));
  await choose("Payee", "Another name, only for this");
  await userEvent.clear(screen.getByLabelText("Name"));
  await userEvent.type(screen.getByLabelText("Name"), "New Friend");
  expect(screen.queryByRole("group", { name: QUESTION })).toBeNull();
  await userEvent.click(screen.getByLabelText("Always for this payee"));
  expect(screen.queryByRole("group", { name: QUESTION })).toBeNull();
  await choose("Kind", "Person");
  expect(screen.getByRole("group", { name: QUESTION })).toBeVisible();
  await userEvent.click(screen.getByLabelText("Just this one"));
  expect(screen.queryByRole("group", { name: QUESTION })).toBeNull();
  await userEvent.click(screen.getByLabelText("Use as default"));
  await userEvent.click(screen.getByLabelText(FRIENDS));
  expect(answer()).toBe(FRIENDS);
  expect(await confirm()).toMatchObject({
    category_id: "Friends",
    type: "transfer_candidate",
    payee: { name: "New Friend" },
    remember: { kind: "person" },
  });
});

test("a new person gets no question if 'ask each time' is turned off", async () => {
  await correct(payment("money_in", { payee: incompleteRow("1").payee }));
  await choose("Payee", "Another name, only for this");
  await userEvent.clear(screen.getByLabelText("Name"));
  await userEvent.type(screen.getByLabelText("Name"), "New Friend");
  await userEvent.click(screen.getByLabelText("Always for this payee"));
  await choose("Kind", "Payment service");
  expect(screen.getByLabelText("Ask each time")).toBeChecked();
  expect(screen.queryByRole("group", { name: QUESTION })).toBeNull();
  await choose("Kind", "Person");
  expect(screen.getByLabelText("Ask each time")).toBeChecked();
  expect(screen.getByRole("group", { name: QUESTION })).toBeVisible();
  await userEvent.click(screen.getByLabelText("Ask each time"));
  expect(screen.queryByRole("group", { name: QUESTION })).toBeNull();
});

test("the arrow keys choose, and axe finds no problem", async () => {
  await correct(payment("money_in"));
  await userEvent.click(screen.getByLabelText(REPAYS));
  await userEvent.keyboard("{ArrowDown}");
  expect(screen.getByLabelText(FRIENDS)).toHaveFocus();
  expect(answer()).toBe(FRIENDS);
  expect((await axe.run(document.body)).violations).toEqual([]);
});

test("several rows show an answer only if it is the same for all", async () => {
  const suggested = (id: string, name: string): Partial<ReviewRow> => ({
    id,
    category: {
      reason: "payee_default",
      candidates: [{ id: name, name, parent_name: null }],
      archived_match: null,
      day: null,
    },
  });
  program.review = [
    payment("money_out", suggested("1", "Food")),
    payment("money_out", suggested("2", "Friends")),
  ];
  openPage(program, "#/review");
  await userEvent.click(await screen.findByLabelText(/Select all/));
  await userEvent.click(screen.getByRole("button", { name: "Correct (2)" }));
  const question = await screen.findByRole("group", {
    name: "What were these for?",
  });
  const checked = () =>
    within(question)
      .getAllByRole("radio")
      .filter((one) => (one as HTMLInputElement).checked);
  await screen.findByText(/^Type: Spending for 1 row/);
  expect(checked()).toEqual([]);
  await userEvent.click(screen.getByLabelText(FRIENDS));
  expect(checked()).toHaveLength(1);
});

test("money in and money out have different answers", async () => {
  program.review = [payment("money_out"), { ...payment("money_in"), id: "2" }];
  openPage(program, "#/review");
  await userEvent.click(await screen.findByLabelText(/Select all/));
  await userEvent.click(screen.getByRole("button", { name: "Correct (2)" }));
  await screen.findByRole("button", { name: "Confirm" });
  expect(screen.queryByRole("group", { name: /for\?$/ })).toBeNull();
});

test("a store does not get the question", async () => {
  await correct(reviewRow("1"));
  expect(screen.queryByRole("group", { name: QUESTION })).toBeNull();
});
