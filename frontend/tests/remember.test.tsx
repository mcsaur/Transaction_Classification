import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, Category, Payee, ReviewRow } from "@/lib/api";
import {
  describeLayoutTypes,
  firstKind,
  nameToRecognize,
  whatWasRemembered,
} from "@/lib/remember";

import {
  FakeProgram,
  incompleteRow,
  NO_ROWS,
  openPage,
  payeeDefault,
  refuse,
  reviewRow,
} from "./program";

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
const SAVINGS: Account = {
  ...CHECKING,
  id: "id-2",
  reference_key: "example-savings",
  name: "Savings",
};
const STORE: Payee = {
  id: "payee-1",
  name: "Example Store",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  revision: 1,
  aliases: [],
  category_ids: ["food"],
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
const JUST = "Just this one";
const ALWAYS = "Always for this payee";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [CHECKING, SAVINGS];
  program.payees = [STORE, { ...STORE, id: "books", name: "Example Books" }];
  program.categories = [FOOD, { ...FOOD, id: "fun", name: "Fun" }];
});

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const field = (name: string) => screen.getByLabelText(name);
const choose = (name: string, option: string) =>
  userEvent.selectOptions(field(name), option);
const always = (name = ALWAYS) => userEvent.click(field(name));
const confirm = () => userEvent.click(button("Confirm"));
const lastSent = () => program.decisions.at(-1)?.decision;

/** Writes over the name that the form suggests. */
async function enterName(name: string) {
  await userEvent.clear(field("Name"));
  await userEvent.type(field("Name"), name);
}

/** Opens the form for one row, or for all rows if there are several. */
async function correct(...rows: ReviewRow[]) {
  program.review = rows;
  openPage(program, "#/review");
  await screen.findByText(rows[0]?.original_text ?? "");
  if (rows.length === 1) await userEvent.click(button(/^Correct: /));
  else {
    await userEvent.click(screen.getByLabelText(/Select all/));
    await userEvent.click(button(/^Correct \(/));
  }
  await waitFor(() => {
    expect(
      within(field("Category")).getAllByRole("option").length,
    ).toBeGreaterThan(2);
  });
}

/** Fills in a new payee for rows without one. */
async function newPayee(name = "Invented Shop") {
  await choose("Payee", "Another name, only for this");
  await enterName(name);
  await choose("Category", "Food");
}

describe("one row", () => {
  test("saves nothing unless the user chooses it", async () => {
    await correct(reviewRow("1"));
    expect(field(JUST)).toBeChecked();
    expect(screen.queryByLabelText("Only for Checking")).toBeNull();
    await always();
    await userEvent.click(field(JUST));
    await confirm();
    await screen.findByText("1 row confirmed.");
    expect(lastSent()).toEqual({ row_ids: ["1"], action: "confirm" });
  });

  test("of a known payee needs no text", async () => {
    program.becameReady = 2;
    await correct(reviewRow("1"));
    await always();
    expect(screen.queryByLabelText("Text")).toBeNull();
    expect(screen.queryByLabelText("Kind")).toBeNull();
    expect(screen.getByText(/one category may not fit/)).toBeVisible();
    await confirm();
    expect(
      await screen.findByText(
        "1 row corrected and confirmed. Your choice for Example Store was saved. 2 other rows are ready now.",
      ),
    ).toBeVisible();
    expect(lastSent()).toEqual({
      row_ids: ["1"],
      action: "correct",
      remember: {
        kind: null,
        ask_each_time: null,
        text: null,
        only_this_account: false,
      },
    });
  });

  test("of a new payee saves its kind and text in the same step", async () => {
    await correct(incompleteRow("1"));
    await newPayee();
    await always();
    expect(field("Kind")).toHaveDisplayValue("Store or other company");
    expect(field("Text")).toHaveValue("example store");
    expect(field("Compare")).toHaveDisplayValue("The whole name");
    expect(field("Bank")).toHaveDisplayValue("Example Bank");
    expect(
      screen.getByText("This name is saved as a new payee."),
    ).toBeVisible();
    await confirm();
    await screen.findByText(/Your choice for Invented Shop was saved/);
    expect(lastSent()).toEqual({
      row_ids: ["1"],
      action: "correct",
      payee: { name: "Invented Shop" },
      category_id: "food",
      remember: {
        kind: "merchant",
        text: {
          match: "exact",
          text: "example store",
          institution: "example bank",
        },
        ask_each_time: false,
        only_this_account: false,
      },
    });
  });

  test("offers the start that other names share, as on the Payees page", async () => {
    program.onTry = () =>
      Promise.resolve(
        Response.json({
          ...NO_ROWS,
          shared_start: { text: "example", other_names: 3 },
        }),
      );
    await correct(incompleteRow("1"));
    await newPayee();
    await always();
    await userEvent.click(
      await screen.findByRole("button", {
        name: "Use this start for all of them",
      }),
    );
    expect(field("Text")).toHaveValue("example");
    expect(field("Compare")).toHaveDisplayValue("The start of the name");
  });

  test("can use a text that the name contains", async () => {
    await correct({ ...incompleteRow("1"), cleaned_text: "paypal *lender" });
    await newPayee("Lender");
    await always();
    expect(field("Compare")).toHaveDisplayValue("The whole name"); // never proposed
    await choose("Compare", "Contains");
    await userEvent.clear(field("Text"));
    await userEvent.type(field("Text"), "lender");
    expect(
      screen.getByText(
        /matches whole words only.*always.*ready without review/,
      ),
    ).toBeVisible();
    await confirm();
    await screen.findByText(/Your choice for Lender was saved/);
    expect(lastSent()?.remember?.text).toEqual({
      match: "contains",
      text: "lender",
      institution: "example bank",
    });
  });

  test("can use a short start, with the same notes as on the Payees page", async () => {
    program.payees = [
      {
        ...STORE,
        aliases: [
          { id: "1", match: "prefix", text: "mac hardware", institution: null },
        ],
      },
    ];
    await correct({ ...incompleteRow("1"), cleaned_text: "mac windsor" });
    await newPayee("Mac");
    await always();
    await choose("Compare", "The start of the name");
    await userEvent.clear(field("Text"));
    await userEvent.type(field("Text"), "mac");
    expect(
      screen.getByText("Short texts match whole words only."),
    ).toBeVisible();
    expect(
      screen.getByText(/"mac" would also win over "mac hardware"/),
    ).toBeVisible();
    await confirm();
    await screen.findByText(/Your choice for Mac was saved/);
    expect(lastSent()?.remember?.text).toEqual({
      match: "prefix",
      text: "mac",
      institution: "example bank",
    });
  });

  test.each(["Person", "Payment service"])(
    "of a new payee of the kind %s gets only a default",
    async (kind) => {
      await correct(incompleteRow("1"));
      await newPayee();
      await always();
      await choose("Kind", kind);
      expect(screen.queryByLabelText(ALWAYS)).toBeNull();
      expect(field("Use as default")).toBeChecked();
      expect(screen.getByText(/you still check each one/)).toBeVisible();
      await confirm();
      expect(
        await screen.findByText(/Your default for Invented Shop was saved/),
      ).toBeVisible();
    },
  );

  /** A check deposited by phone, as the bank's layout sees it. */
  const deposit = (payee = incompleteRow("1").payee) => {
    const row = { ...incompleteRow("1"), payee };
    row.type_reason = {
      ...row.type_reason,
      source: "profile_pattern",
      pattern: {
        field: "original_description",
        op: "starts_with",
        value: "INVENTED DEPOSIT",
        direction: null,
        ask_each_time: true,
        suggested_kind: null,
      },
    };
    return row;
  };
  /** A payment to a person, for which the layout also suggests the kind. */
  const transfer = () => {
    const row = deposit();
    if (row.type_reason.pattern)
      row.type_reason.pattern.suggested_kind = "person";
    return row;
  };
  const SUGGESTED = /The bank's layout suggests: Person\./;

  test("starts with the kind that the bank's layout suggests", async () => {
    await correct(transfer());
    await newPayee("Sam Sample");
    await always("Use as default");
    expect(field("Kind")).toHaveDisplayValue("Person");
    expect(screen.getByText(SUGGESTED)).toBeVisible();
    expect(
      screen.getByRole("group", { name: "What was this for?" }),
    ).toBeVisible();
    await confirm();
    await screen.findByText(/Your default for Sam Sample was saved/);
    expect(lastSent()?.remember).toMatchObject({
      kind: "person",
      ask_each_time: true,
    });
  });

  test("can be for a landlord: another kind, and not asked about", async () => {
    await correct(transfer());
    await newPayee("Example Rentals");
    await always("Use as default");
    await choose("Kind", "Store or other company");
    // The layout suggests both separately, so the user turns this off too.
    expect(field("Ask each time")).toBeChecked();
    await userEvent.click(field("Ask each time"));
    await confirm();
    await screen.findByText(/Your choice for Example Rentals was saved/);
    expect(lastSent()?.remember).toMatchObject({
      kind: "merchant",
      ask_each_time: false,
    });
  });

  test("without a suggested kind starts as a store", async () => {
    await correct(deposit());
    await newPayee("Checks");
    await always("Use as default");
    expect(field("Kind")).toHaveDisplayValue("Store or other company");
    expect(screen.queryByText(/The bank's layout suggests:/)).toBeNull();
  });

  test("starts with 'ask each time' if the bank's layout suggests it", async () => {
    await correct(deposit());
    await newPayee("Checks");
    await always("Use as default");
    expect(field("Ask each time")).toBeChecked();
    expect(screen.getByText(/Suggested by the bank's layout/)).toBeVisible();
    await choose("Kind", "Other, for example a bank or an employer");
    expect(field("Ask each time")).toBeChecked();
    await confirm();
    await screen.findByText(/Your default for Checks was saved/);
    expect(lastSent()?.remember).toMatchObject({
      kind: "other",
      ask_each_time: true,
    });
  });

  test("becomes an 'always' choice if the user turns 'ask each time' off", async () => {
    await correct(deposit());
    await newPayee("Checks");
    await always("Use as default");
    await userEvent.click(field("Ask each time"));
    expect(field(ALWAYS)).toBeChecked();
    // The user decided, so another kind does not turn it on again.
    await choose("Kind", "Payment service");
    expect(field("Ask each time")).not.toBeChecked();
    await confirm();
    await screen.findByText(/Your choice for Checks was saved/);
    expect(lastSent()?.remember).toMatchObject({ ask_each_time: false });
  });

  test("of a saved payee does not follow the layout", async () => {
    await correct(deposit(reviewRow("1").payee));
    await always();
    expect(screen.queryByLabelText("Ask each time")).toBeNull();
  });

  test("of a saved payee that asks each time gets only a default", async () => {
    program.payees = [{ ...STORE, ask_each_time: true }];
    await correct(reviewRow("1"));
    expect(field("Use as default")).not.toBeChecked();
  });

  test("another saved payee gets the text that it lacks", async () => {
    await correct(reviewRow("1"));
    await choose("Payee", "Example Books");
    await always();
    expect(field("Text")).toHaveValue("example store");
    expect(screen.queryByLabelText("Kind")).toBeNull();
    await confirm();
    await screen.findByText(/Your choice for Example Books was saved/);
    expect(lastSent()).toMatchObject({
      payee: { id: "books" },
      remember: {
        kind: null,
        ask_each_time: null,
        text: { text: "example store" },
      },
    });
  });

  test("about cash needs no text", async () => {
    await correct({
      ...incompleteRow("1"),
      payee: { reason: "no_cash_payee", candidates: [], text: null },
    });
    await newPayee("Purse");
    await always();
    expect(field("Kind")).toHaveDisplayValue("Cash");
    expect(screen.queryByLabelText("Text")).toBeNull();
    await confirm();
    await screen.findByText(/Your choice for Purse was saved/);
    expect(lastSent()).toMatchObject({
      remember: { kind: "cash", text: null },
    });
  });

  test("about cash that gets a store as its payee needs the text", async () => {
    await correct({
      ...incompleteRow("1"),
      payee: { reason: "no_cash_payee", candidates: [], text: null },
    });
    await newPayee();
    await always();
    await choose("Kind", "Store or other company");
    expect(field("Text")).toHaveValue("example store");
  });

  test("of a saved payee for cash needs no text", async () => {
    program.payees = [{ ...STORE, kind: "cash" }];
    await correct(
      reviewRow("1", {
        payee: {
          reason: "cash",
          candidates: [{ id: "payee-1", name: "Example Store" }],
          text: null,
        },
      }),
    );
    await always();
    expect(screen.queryByLabelText("Text")).toBeNull();
  });

  test("keeps a text that was changed after 'just this one'", async () => {
    await correct(incompleteRow("1"));
    await newPayee();
    await always();
    await userEvent.clear(field("Text"));
    await userEvent.type(field("Text"), "my own text");
    await userEvent.click(field(JUST));
    await always();
    expect(field("Text")).toHaveValue("my own text");
  });

  test("in which no money moved has nothing to remember", async () => {
    await correct(
      reviewRow("1", {
        amount: "0.00",
        type_reason: { source: "zero_amount", direction: null, pattern: null },
      }),
    );
    await always();
    expect(screen.getByText(/No money moved/)).toBeVisible();
  });

  test("can be only for its account, and says what it replaces", async () => {
    program.payeeDefaults = [
      { ...payeeDefault("books", "food"), id: "of-other" },
      {
        ...payeeDefault("payee-1", "food"),
        id: "money-in",
        direction: "money_in",
      },
      { ...payeeDefault("payee-1", "fun"), type: "fee" },
      {
        ...payeeDefault("payee-1", "food"),
        id: "of-account",
        account_id: "id-1",
        is_active: false,
      },
    ];
    await correct(reviewRow("1"));
    await always();
    expect(
      await screen.findByText("This replaces your former choice: fee, Fun."),
    ).toBeVisible();
    await userEvent.click(field("Only for Checking"));
    expect(
      screen.getByText(
        "This replaces your former choice: spending, Food (switched off).",
      ),
    ).toBeVisible();
    await confirm();
    await screen.findByText(/was saved/);
    expect(lastSent()).toMatchObject({ remember: { only_this_account: true } });
  });

  test("of a payee that is switched off waits until the user switches it on", async () => {
    program.payees = [{ ...STORE, is_active: false }];
    await correct(incompleteRow("1"));
    await choose("Payee", "Example Store (switched off)");
    await choose("Category", "Food");
    await always();
    expect(
      screen.getByText(
        "Example Store is switched off, so the program does not recognize it.",
      ),
    ).toBeVisible();
    await confirm();
    expect(program.decisions).toEqual([]);

    await userEvent.click(button("Switch on Example Store"));
    await waitFor(() => {
      expect(
        screen.queryByRole("button", { name: "Switch on Example Store" }),
      ).toBeNull();
    });
    expect(field(ALWAYS)).toBeChecked();
    expect(field("Text")).toHaveValue("example store");
    await confirm();
    await screen.findByText(/Your choice for Example Store was saved/);
  });
});

describe("several rows", () => {
  test("can only have one choice if they are alike", async () => {
    await correct(
      reviewRow("1"),
      reviewRow("2", {
        amount: "3.50",
        type_reason: {
          source: "fallback",
          direction: "money_in",
          pattern: null,
        },
      }),
    );
    expect(field("Just these")).toBeChecked();
    await always();
    expect(
      screen.getByText(/A choice is only for one direction/),
    ).toBeVisible();
    await confirm();
    expect(program.decisions).toEqual([]);

    await userEvent.click(button("Confirm just these instead"));
    await screen.findByText("2 rows confirmed.");
    expect(lastSent()).toEqual({ row_ids: ["1", "2"], action: "confirm" });
  });

  test("need one payee and one category", async () => {
    const books = {
      reason: "text" as const,
      candidates: [{ id: "books", name: "Example Books" }],
      text: null,
    };
    const fun = {
      reason: "one_possible" as const,
      candidates: [{ id: "fun", name: "Fun", parent_name: null }],
      archived_match: null,
      day: null,
    };
    await correct(
      reviewRow("1"),
      reviewRow("2", { payee: books, category: fun }),
    );
    await always();
    expect(screen.getByText(/These rows have different payees/)).toBeVisible();
    await choose("Payee", "Example Store");
    await waitFor(() => {
      expect(screen.queryByText(/These rows have different/)).toBeNull();
    });
    await choose("Category", "As each row shows");
    expect(
      await screen.findByText(/These rows have different categories/),
    ).toBeVisible();
  });

  test("need one type", async () => {
    await correct(
      reviewRow("1"),
      reviewRow("2", {
        type: "fee",
        type_with_category: {
          expense: "fee",
          income: null,
          transfer: null,
          neutral: "fee",
        },
      }),
    );
    await always();
    expect(screen.getByText(/These rows get different types/)).toBeVisible();
    await choose("Type", "Spending");
    await waitFor(() => {
      expect(screen.queryByText(/These rows get different/)).toBeNull();
    });
  });

  test("start with the text that all names share", async () => {
    const named = (id: string) => ({
      ...incompleteRow(id),
      cleaned_text: `store ${id}`,
    });
    await correct(named("1"), named("2"));
    await newPayee();
    await always();
    expect(field("Text")).toHaveValue("store");
    expect(field("Compare")).toHaveDisplayValue("The start of the name");
  });

  test("show which other rows the start would match, before saving", async () => {
    program.onTry = () =>
      Promise.resolve(
        Response.json({
          ...NO_ROWS,
          fits: 3,
          decides: 1,
          names: [
            { name: "store 3", rows: 1, payees: [] },
            { name: "store of books", rows: 2, payees: ["Example Books"] },
          ],
        }),
      );
    const named = (id: string) => ({
      ...incompleteRow(id),
      cleaned_text: `store ${id}`,
    });
    await correct(named("1"), named("2"));
    await newPayee();
    await always();

    expect(await screen.findByText(/^3 other open rows fit\./)).toBeVisible();
    const names = within(screen.getByRole("list", { name: "Names that fit" }));
    expect(
      names.getAllByRole("listitem").map((one) => one.textContent),
    ).toEqual([
      "store 3 (1 row)",
      "store of books (2 rows) already belongs to Example Books",
    ]);
    expect(program.tried.at(-1)).toMatchObject({
      match: "prefix",
      text: "store",
      row_ids: ["1", "2"],
    });
    expect(program.decisions).toEqual([]);
  });

  test("say before saving which would not be recognized", async () => {
    program.onTry = () =>
      Promise.resolve(Response.json({ ...NO_ROWS, chosen_not_recognized: 1 }));
    await correct(incompleteRow("1"), incompleteRow("2"));
    await newPayee();
    await always();
    expect(
      await screen.findByText(
        "1 of the 2 rows above would not be recognized by this text.",
      ),
    ).toBeVisible();
    expect(screen.getByText("This text fits no other open row.")).toBeVisible();
  });

  test("of one store at two banks need a text for each bank", async () => {
    program.accounts = [CHECKING, { ...SAVINGS, institution: "Second Bank" }];
    const cut = { ...incompleteRow("1"), cleaned_text: "invented hardwa" };
    const whole = {
      ...incompleteRow("2"),
      cleaned_text: "invented hardware",
      account_id: "id-2",
    };
    await correct(cut, whole);
    await newPayee();
    await always();

    expect(
      screen.getByText(
        /different banks: Example Bank, Second Bank\. .* each bank needs its own text/,
      ),
    ).toBeVisible();
    expect(screen.queryByLabelText("Text")).toBeNull();
    await confirm();
    expect(program.decisions).toEqual([]);
    expect(program.tried).toEqual([]);

    await userEvent.click(button("Confirm just these instead"));
    await screen.findByText("2 rows corrected and confirmed.");
    expect(lastSent()).not.toHaveProperty("remember");
  });

  test("need a text only for the bank that the payee does not know", async () => {
    program.accounts = [CHECKING, { ...SAVINGS, institution: "Second Bank" }];
    await correct(reviewRow("1", { cleaned_text: "invented hardwa" }), {
      ...incompleteRow("2"),
      cleaned_text: "invented hardware",
      account_id: "id-2",
    });
    await always();
    expect(screen.getByText(/different banks/)).toBeVisible();
    await choose("Payee", "Example Store");
    await choose("Category", "Food");
    expect(screen.queryByText(/different banks/)).toBeNull();
    expect(await screen.findByLabelText("Text")).toHaveValue(
      "invented hardware",
    );
    expect(field("Compare")).toHaveDisplayValue("The whole name");
    expect(field("Bank")).toHaveDisplayValue("Second Bank");
    await confirm();
    await screen.findByText(/Your choice for Example Store was saved/);
    expect(lastSent()).toMatchObject({
      row_ids: ["1", "2"],
      remember: {
        text: { text: "invented hardware", institution: "second bank" },
      },
    });
  });

  test("with the same name at two banks let the user choose the bank", async () => {
    program.accounts = [CHECKING, { ...SAVINGS, institution: "Second Bank" }];
    await correct(incompleteRow("1"), {
      ...incompleteRow("2"),
      account_id: "id-2",
    });
    await newPayee();
    await always();
    expect(field("Text")).toHaveValue("example store");
    expect(field("Compare")).toHaveDisplayValue("The whole name");
    expect(field("Bank")).toHaveDisplayValue("Choose");
  });

  test("of two accounts cannot be for one account only", async () => {
    await correct(reviewRow("1"), reviewRow("2", { account_id: "id-2" }));
    await always();
    expect(screen.queryByLabelText(/^Only for/)).toBeNull();
  });

  test("with different types of the layout say which one counts", async () => {
    const pattern = {
      source: "profile_pattern" as const,
      direction: "money_out" as const,
      pattern: null,
    };
    await correct(
      reviewRow("1", { type: "fee", type_reason: pattern }),
      reviewRow("2", { type: "transfer_candidate", type_reason: pattern }),
    );
    await choose("Type", "Spending");
    await always();
    expect(
      await screen.findByText(
        "The bank's layout gives these rows different types. The choice is for the first of them in the list: fee. Later rows of another type stay in review (possible transfer).",
      ),
    ).toBeVisible();
  });
});

test("a default says nothing about types, because all later rows stay in review", async () => {
  program.payees = [{ ...STORE, ask_each_time: true }];
  const source = "profile_pattern";
  const type_reason = {
    source,
    direction: "money_out",
    pattern: null,
  } as const;
  await correct(
    reviewRow("1", { type: "fee", type_reason }),
    reviewRow("2", { type: "transfer_candidate", type_reason }),
  );
  await choose("Type", "Spending");
  await always("Use as default");
  expect(screen.queryByText(/gives these rows different types/)).toBeNull();
});

describe("a refusal", () => {
  test("keeps everything, names the rows and offers to save no choice", async () => {
    program.onDecide = ({ remember }) =>
      remember
        ? Response.json(
            { status: 409, code: "PAYEE_NOT_RECOGNIZED", row_ids: ["2"] },
            { status: 409 },
          )
        : undefined;
    const second = { ...incompleteRow("2"), cleaned_text: "elsewhere" };
    await correct(incompleteRow("1"), second);
    await newPayee();
    await always();
    await choose("Kind", "Other, for example a bank or an employer");
    await userEvent.clear(field("Text"));
    await userEvent.type(field("Text"), "my own text");
    await confirm();

    expect(
      await screen.findByText(/would not recognize the payee of some rows/),
    ).toHaveRole("alert");
    expect(screen.getByText("1 row would not be recognized:")).toBeVisible();
    const list = screen.getByRole("list", {
      name: "Rows that would not be recognized",
    });
    expect(within(list).getAllByRole("listitem")).toHaveLength(1);
    expect(list).toHaveTextContent("EXAMPLE STORE 2. Cleaned up: elsewhere");
    expect(field("Name")).toHaveValue("Invented Shop");
    expect(field("Category")).toHaveDisplayValue("Food");
    expect(field("Kind")).toHaveDisplayValue(/^Other/);
    expect(field("Text")).toHaveValue("my own text");
    expect(field(ALWAYS)).toBeChecked();

    await userEvent.click(button("Confirm just these instead"));
    await screen.findByText("2 rows corrected and confirmed.");
    expect(lastSent()).toEqual({
      row_ids: ["1", "2"],
      action: "correct",
      payee: { name: "Invented Shop" },
      category_id: "food",
    });
  });

  test("the reason goes when the next try fails for another one", async () => {
    program.onDecide = () => refuse(409, "PAYEE_NOT_RECOGNIZED");
    await correct(incompleteRow("1"));
    await newPayee();
    await always();
    await confirm();
    await screen.findByRole("button", { name: /instead$/ });
    program.somethingChanged();
    await confirm();
    await screen.findByText(/what you entered is kept/);
    expect(screen.queryByRole("button", { name: /instead$/ })).toBeNull();
  });

  test("the offer also works while the text is not valid", async () => {
    program.onDecide = ({ remember }) =>
      remember ? refuse(409, "TEXT_TAKEN") : undefined;
    await correct(incompleteRow("1"));
    await newPayee();
    await always();
    await confirm();
    expect(
      await screen.findByText("A payee has this text already."),
    ).toBeVisible();
    expect(field("Text")).toHaveFocus();
    await userEvent.clear(field("Text"));
    await userEvent.click(button("Confirm just this one instead"));
    await screen.findByText("1 row corrected and confirmed.");
    expect(lastSent()).not.toHaveProperty("remember");
  });

  test("after 'Save and next' the offer also opens the next row", async () => {
    program.onDecide = ({ remember }) =>
      remember ? refuse(409, "PAYEE_NOT_RECOGNIZED") : undefined;
    program.review = [reviewRow("1"), reviewRow("2")];
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", {
        name: "Correct: EXAMPLE STORE 1",
      }),
    );
    await always();
    await userEvent.click(button("Save and next"));
    await userEvent.click(
      await screen.findByRole("button", {
        name: "Confirm just this one instead",
      }),
    );
    expect(
      await screen.findByRole("heading", { name: "Correct EXAMPLE STORE 2" }),
    ).toBeVisible();
    expect(field(JUST)).toBeChecked();
  });

  test("because of another tab does not offer it, and keeps the choice", async () => {
    await correct(incompleteRow("1"));
    await newPayee();
    await always();
    program.somethingChanged();
    await confirm();
    await screen.findByText(/what you entered is kept/);
    expect(field("Text")).toHaveValue("example store");
    expect(screen.queryByRole("button", { name: /instead$/ })).toBeNull();
    await confirm();
    await screen.findByText(/Your choice for Invented Shop was saved/);
  });
});

test("several choices for one payee in a row are never refused", async () => {
  // Each saved choice changes the payee, as in the program.
  program.onDecide = ({ remember }) => {
    if (remember) program.payeeDefaults = [payeeDefault("payee-1", "fun")];
    if (remember)
      program.payees = program.payees.map((one) =>
        one.id === "payee-1" ? { ...one, revision: one.revision + 1 } : one,
      );
    return undefined;
  };
  program.review = ["1", "2", "3"].map((id) => reviewRow(id));
  openPage(program, "#/review");
  for (const id of ["1", "2", "3"]) {
    await userEvent.click(
      await screen.findByRole("button", {
        name: `Correct: EXAMPLE STORE ${id}`,
      }),
    );
    await always();
    if (id !== "1") await screen.findByText(/This replaces your former/);
    await confirm();
    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: /^Correct / })).toBeNull();
    });
  }
  expect(program.decisions.map((one) => one.revision)).toEqual([
    '"1"',
    '"2"',
    '"3"',
  ]);
  expect(program.review.every((row) => row.state === "confirmed")).toBe(true);
});

describe("the text to start with", () => {
  const named = (...names: string[]) =>
    names.map((cleaned_text, index) =>
      reviewRow(String(index), { cleaned_text }),
    );

  test.each([
    [["store one", "store two"], "store", true],
    [["store 12", "store 13"], "store", true],
    [["storefront", "storehouse"], "storefront", false],
    [["shop a", "shop b"], "shop a", false], // too short
    [["store", "store two"], "store", true],
    [["store"], "store", false],
    // Ends at a whole word. Fewer than five characters are no shared start.
    [["the bistro", "the body shop"], "the bistro", false],
    [["sample bistro", "sample body shop"], "sample", true],
    [["store #12", "store #34"], "store", true],
    [["sample's", "sample'x"], "sample", true],
    [["shope\u0301s north", "shope\u0302s south"], "shope\u0301s north", false],
    // Cut by the bank at 15 characters, beside the complete name, in both orders.
    [["invented hardwa", "invented hardware"], "invented", true],
    [["invented hardware", "invented hardwa"], "invented", true],
    [["sample garden c", "sample garden centre"], "sample garden", true],
    // Without a whole word that is long enough, there is no shared start.
    [["my hardwarestor", "my hardwarestore"], "my hardwarestor", false],
    // The cut is between two words, so the last word is whole.
    [["invented garden", "invented garden tools"], "invented garden", true],
  ])("of %j is %j", (names, text, isStart) => {
    const { found, isStart: is } = nameToRecognize(named(...names), [CHECKING]);
    expect([found.name, is]).toEqual([text, isStart]);
  });

  test("names each bank once", () => {
    const rows = ["id-1", "id-2", "id-3"].map((account_id) =>
      reviewRow(account_id, { account_id }),
    );
    const { found } = nameToRecognize(rows, [CHECKING, SAVINGS]);
    expect(found.institutions).toEqual(["Example Bank", null]);
  });
});

test("one row is enough for the suggested kind, wherever it is in the list", () => {
  const plain = incompleteRow("1");
  const person: ReviewRow = {
    ...incompleteRow("2"),
    type_reason: {
      source: "profile_pattern",
      direction: "money_out",
      pattern: {
        field: "original_description",
        op: "starts_with",
        value: "INVENTED TRANSFER",
        direction: null,
        ask_each_time: false,
        suggested_kind: "person",
      },
    },
  };
  expect(firstKind([plain, person])).toBe("person");
  expect(firstKind([person, plain])).toBe("person");
  expect(firstKind([plain])).toBe("merchant");
});

test("the chosen type is not one that later rows need", () => {
  const found = (id: string, type: ReviewRow["type"]) =>
    reviewRow(id, {
      type,
      type_reason: {
        source: "profile_pattern",
        direction: "money_out",
        pattern: null,
      },
    });
  expect(
    describeLayoutTypes([found("1", "expense"), found("2", "fee")], "expense"),
  ).toMatch(/for all of them/);
  expect(
    describeLayoutTypes(
      [reviewRow("0"), found("1", "fee"), found("2", "transfer_candidate")],
      "refund",
    ),
  ).toMatch(/in the list: fee\. .*\(possible transfer\)/);
});

test("types that say nothing are not named", () => {
  const assumed = reviewRow("1");
  const fee = reviewRow("2", {
    type: "fee",
    type_reason: {
      source: "profile_pattern",
      direction: "money_out",
      pattern: null,
    },
  });
  expect(describeLayoutTypes([assumed], "expense")).toBeNull();
  expect(describeLayoutTypes([assumed, fee], "expense")).toBe(
    "The bank's layout gives these rows different types. The choice is for all of them.",
  );
});

test("the message counts the rows that are ready", () => {
  expect(whatWasRemembered("Store", false, 0)).toBe(
    "Your choice for Store was saved.",
  );
  expect(whatWasRemembered("Store", true, 1)).toBe(
    "Your default for Store was saved. 1 other row is ready now.",
  );
});

test("axe-core finds no problem with everything open", async () => {
  await correct(incompleteRow("1"));
  await newPayee();
  await always();
  const { violations } = await axe.run(document, {
    rules: { "color-contrast": { enabled: false } }, // needs a real browser
  });
  expect(violations.map(({ id, nodes }) => [id, nodes[0]?.html])).toEqual([]);
});
