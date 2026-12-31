import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, expect, test } from "vitest";

import type { Account, Category, Payee, ReviewRow } from "@/lib/api";

import {
  FakeProgram,
  openPage,
  refuse,
  reviewRow,
  transferRow,
} from "./program";

const AGAIN =
  "The payee and category are remembered. Whether the other account is in this program is asked again each time.";
const ONE = "Where is the other side?";
const ELSEWHERE = "The other account is not in this program";

function account(id: string, name: string, other: Partial<Account> = {}) {
  return {
    id,
    reference_key: `example-${id}`,
    name,
    institution: "Example Bank",
    currency_code: "CAD",
    changeover_date: null,
    is_imported: true,
    is_active: true,
    revision: 1,
    ...other,
  };
}

function category(
  id: string,
  name: string,
  kind: Category["kind"],
  template_key: string | null = null,
): Category {
  return {
    id,
    name,
    description: "",
    kind,
    parent_id: null,
    template_key,
    is_active: true,
    revision: 1,
  };
}

/** A transfer whose payee and category are known already. */
function known(id: string, other: Partial<ReviewRow> = {}): ReviewRow {
  return transferRow(
    id,
    {},
    {
      payee: reviewRow(id).payee,
      category: {
        reason: "payee_default",
        candidates: [{ id: "card", name: "Card Payment", parent_name: null }],
        archived_match: null,
        day: null,
      },
      ...other,
    },
  );
}

const STORE: Payee = {
  id: "payee-1",
  name: "Example Store",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  revision: 1,
  aliases: [],
  category_ids: [],
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [
    account("id-1", "Main"),
    account("id-2", "Savings"),
    account("id-3", "Card", { is_imported: false }),
    account("id-4", "Dollars", { currency_code: "USD" }),
  ];
  program.categories = [
    category("card", "Card Payment", "transfer"),
    category("friends", "Friends", "transfer", "transfer.friends"),
    category("cash", "Cash", "transfer", "transfer.cash"),
    category("food", "Food", "expense"),
  ];
});

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const field = (name: string) => screen.getByLabelText<HTMLSelectElement>(name);
const choose = (name: string, value: string) =>
  userEvent.selectOptions(field(name), value);
const sent = () => program.decisions.map((one) => one.decision);

async function openForm(...rows: ReviewRow[]) {
  program.review = rows;
  openPage(program, "#/review");
  await screen.findByText(rows[0]?.original_text ?? "");
  if (rows.length === 1) await userEvent.click(button(/^Correct: /));
  else {
    await userEvent.click(screen.getByLabelText(/Select all/));
    await userEvent.click(button(/^Correct \(/));
  }
  await screen.findByLabelText("Payee");
}

test("the form asks where the other side is, before anything is sent", async () => {
  await openForm(known("1"));
  expect([...field(ONE).options].map((one) => one.textContent)).toEqual([
    "Choose",
    "Savings",
    "Card",
    ELSEWHERE,
  ]);
  expect(
    screen.getByText(
      "Waits for the other side of this transfer. No open file has it.",
    ),
  ).toBeVisible();

  await userEvent.click(button("Confirm"));
  expect(
    await screen.findByText(/^Say where the other side is, or choose a/),
  ).toBeVisible();
  expect(field(ONE)).toHaveFocus();
  expect(field(ONE)).toBeInvalid();
  expect(sent()).toEqual([]);

  await choose(ONE, "Card");
  expect(screen.queryByText(/^Say where the other side is, or/)).toBeNull();
  await userEvent.click(button("Confirm"));
  await screen.findByText("1 row corrected and confirmed.");
  expect(sent()).toEqual([
    {
      row_ids: ["1"],
      action: "correct",
      other_side: { action: "write", other_account_id: "id-3" },
    },
  ]);
  expect(program.settled).toEqual([]); // one step, not two
});

test("Save and next saves the answer, and asks again for the next row", async () => {
  program.review = [known("1"), known("2")];
  openPage(program, "#/review");
  await screen.findByText("EXAMPLE TRANSFER 1");
  await userEvent.click(button("Correct: EXAMPLE TRANSFER 1"));
  await choose(ONE, ELSEWHERE);
  expect(screen.getByText(/does not remember this after/)).toHaveTextContent(
    "twice",
  );
  await userEvent.click(button("Save and next"));
  await screen.findByRole("heading", { name: "Correct EXAMPLE TRANSFER 2" });
  expect(sent()).toEqual([
    { row_ids: ["1"], action: "correct", other_side: { action: "ordinary" } },
  ]);
  expect(field(ONE)).toHaveValue("");
});

test("the warning is announced, close to the buttons", async () => {
  await openForm(known("1"));
  // It is there before it says something, otherwise screen readers can miss it.
  const [warning] = screen.getAllByRole("status").slice(-1);
  expect(warning).toBeEmptyDOMElement();

  await choose(ONE, ELSEWHERE);
  expect(warning).toHaveTextContent(
    /^About the other account: The program does not remember this/,
  );
  // Only the place for what went wrong is between it and the buttons.
  expect(warning?.nextElementSibling).toHaveAttribute("role", "alert");
  expect(warning?.nextElementSibling?.nextElementSibling).toContainElement(
    button("Confirm"),
  );

  // Nothing is asked for spending, so nothing is warned about either.
  await choose("Category", "Food");
  expect(warning).toBeEmptyDOMElement();
});

const NEXT =
  "After you choose a category, the program may ask about the other account.";

test("without a category, the form says what comes next", async () => {
  await openForm(transferRow("1", {}));
  expect(screen.getByText(NEXT)).toBeVisible();
  expect(screen.queryByLabelText(ONE)).toBeNull();
  await choose("Type", "Spending");
  expect(screen.queryByText(NEXT)).toBeNull();
  await choose("Type", "As shown: Possible transfer");
  expect(screen.getByText(NEXT)).toBeVisible();

  await choose("Category", "Card Payment");
  expect(screen.queryByText(NEXT)).toBeNull();
  expect(field(ONE)).toBeVisible();
  await choose("Category", "Food");
  expect(screen.queryByText(NEXT)).toBeNull();
});

test.each([
  ["a store", reviewRow("1")],
  ["a payment to a person", transferRow("1", { must_be_settled: false })],
  ["a row that never waits", transferRow("1", null)],
])("nothing comes next for %s", async (_, row) => {
  await openForm({
    ...row,
    category: { ...row.category, reason: "no_payee", candidates: [] },
  });
  expect(field("Category")).toHaveValue("");
  expect(screen.queryByText(NEXT)).toBeNull();
});

test("what is no transfer between accounts is not asked", async () => {
  await openForm(known("1"));
  await choose(ONE, "Savings");
  for (const other of ["Food", "Friends", "Cash"]) {
    await choose("Category", other);
    expect(screen.queryByLabelText(ONE)).toBeNull();
  }
  await choose("Category", "Food");
  await userEvent.click(button("Confirm"));
  await waitFor(() => {
    expect(sent()).toEqual([
      { row_ids: ["1"], action: "correct", category_id: "food" },
    ]);
  });
});

test("cash is not asked, also if only the payee says so", async () => {
  program.payees = [{ ...STORE, kind: "cash" }];
  await openForm(known("1"));
  await waitFor(() => {
    expect(screen.queryByLabelText(ONE)).toBeNull();
  });
});

test("a payment to a person is not asked, and an ordinary store neither", async () => {
  const row = known("1");
  await openForm({
    ...row,
    transfer: row.transfer && {
      ...row.transfer,
      must_be_settled: false,
    },
  });
  expect(screen.queryByLabelText(ONE)).toBeNull();
  expect(screen.queryByText(AGAIN)).toBeNull();
  expect(screen.getByText(/are ready without a review/)).toBeVisible();
});

test("only a transfer to an own account needs no payee", async () => {
  await openForm(known("1", { payee: transferRow("1", {}).payee }));
  const none = "No payee: a transfer needs none";
  expect(field("Payee")).toHaveDisplayValue("Choose");
  await choose(ONE, ELSEWHERE);
  await userEvent.click(button("Confirm"));
  expect(await screen.findByText("Choose a payee.")).toBeVisible();

  await choose(ONE, "Card");
  expect(screen.queryByText("Choose a payee.")).toBeNull();
  expect(field("Payee")).toHaveDisplayValue(none);
  // A choice is for a payee.
  await userEvent.click(field("Always for this payee"));
  expect(field("Payee")).toHaveDisplayValue("Choose");
  await userEvent.click(field("Just this one"));
  await userEvent.click(button("Confirm"));
  await waitFor(() => {
    expect(sent()).toEqual([
      {
        row_ids: ["1"],
        action: "correct",
        other_side: { action: "write", other_account_id: "id-3" },
      },
    ]);
  });
});

test("'always' says that the other account is asked again, and saves both", async () => {
  await openForm(known("1"));
  expect(screen.getByText(AGAIN)).toBeVisible();
  expect(screen.queryByText(/are ready without a review/)).toBeNull();
  await userEvent.click(field("Always for this payee"));
  await choose(ONE, "Savings");
  await userEvent.click(button("Confirm"));
  await waitFor(() => {
    expect(sent()[0]).toMatchObject({
      other_side: { action: "write", other_account_id: "id-2" },
      remember: { only_this_account: false },
    });
  });
});

test("the note is gone as soon as it is spending", async () => {
  await openForm(known("1"));
  await choose("Category", "Food");
  expect(screen.queryByText(AGAIN)).toBeNull();
  expect(screen.getByText(/are ready without a review/)).toBeVisible();
});

test.each(["written", "ordinary"] as const)(
  "the note stays if the list has the answer already (%s)",
  async (state) => {
    const row = known("1");
    await openForm({
      ...row,
      transfer: row.transfer && {
        ...row.transfer,
        state,
        must_be_settled: false,
      },
    });
    expect(screen.queryByLabelText(ONE)).toBeNull();
    expect(screen.getByText(AGAIN)).toBeVisible();
  },
);

test("a person is asked about each time, so the note is not for them", async () => {
  program.payees = [STORE]; // so only the layout says it
  const row = known("1");
  await openForm({
    ...row,
    type_reason: {
      ...row.type_reason,
      pattern: {
        field: "original_description",
        op: "starts_with",
        value: "example",
        direction: null,
        ask_each_time: true,
        suggested_kind: null,
      },
    },
    transfer: row.transfer && {
      ...row.transfer,
      state: "ordinary",
      must_be_settled: false,
    },
  });
  expect(await screen.findByText(/are ready without a review/)).toBeVisible();
  expect(screen.queryByText(AGAIN)).toBeNull();
});

test("money in can get another number, so the form warns", async () => {
  await openForm(known("1", { amount: "200.00" }));
  await choose(ONE, "Card"); // it has no bank files, so nothing can come later
  expect(screen.queryByText(/This is only safe if/)).toBeNull();
  await choose(ONE, "Savings");
  expect(screen.getByText(/This is only safe if/)).toBeVisible();
});

test("money out keeps its number, so nothing warns", async () => {
  await openForm(known("1"));
  await choose(ONE, "Savings");
  expect(screen.queryByText(/This is only safe if/)).toBeNull();
  expect(screen.getByText(/^Confirmed with only this side\./)).toBeVisible();
});

test("one answer is for all rows, and only accounts that suit all", async () => {
  await openForm(known("1"), known("2", { account_id: "id-2" }));
  const question = "Where are the other sides?";
  expect([...field(question).options].map((one) => one.textContent)).toEqual([
    "Choose",
    "Card",
    ELSEWHERE,
  ]);
  await choose(question, "Card");
  await userEvent.click(button("Confirm"));
  await waitFor(() => {
    expect(sent()).toEqual([
      {
        row_ids: ["1", "2"],
        action: "correct",
        other_side: { action: "write", other_account_id: "id-3" },
      },
    ]);
  });
});

test("one answer is not possible if some rows are no transfers", async () => {
  await openForm(known("1"), reviewRow("2"), known("3"));
  await choose("Category", "Card Payment");
  await choose("Type", "Possible transfer");
  expect(
    screen.getByText(
      "Only 2 rows of 3 wait for the other side of a transfer, so one answer cannot be for all of them. Correct the others separately.",
    ),
  ).toBeVisible();
  expect(screen.queryByLabelText("Where are the other sides?")).toBeNull();
  await userEvent.click(button("Confirm"));
  expect(field("Type")).toBeInvalid();
  expect(field("Type")).toHaveFocus();
  expect(sent()).toEqual([]);

  await choose("Type", "Spending");
  await choose("Category", "Food");
  await userEvent.click(button("Confirm"));
  await waitFor(() => {
    expect(sent()).toHaveLength(1);
  });
});

test.each([
  { others: true, has_more: false },
  { others: false, has_more: true },
])("a possible other side is compared in the list (%o)", async (found) => {
  const row = known("1");
  await openForm({
    ...row,
    transfer: row.transfer && {
      ...row.transfer,
      state: "proposed",
      has_more: found.has_more,
      others: found.others
        ? [
            {
              row_id: "x",
              account_id: "id-2",
              date: "2026-10-04",
              original_text: "EXAMPLE OTHER",
            },
          ]
        : [],
    },
  });
  expect(
    screen.getByText(
      "The other side of this transfer may be in your open files. Cancel, and compare the rows in the list.",
    ),
  ).toBeVisible();
  expect(screen.queryByLabelText(ONE)).toBeNull();
  await userEvent.click(button("Confirm"));
  expect(sent()).toEqual([]);
});

test("rows from the first days of a file may be exported already", async () => {
  const [one, two] = [known("1"), known("2")];
  await openForm(one, {
    ...two,
    transfer: two.transfer && { ...two.transfer, may_be_exported: true },
  });
  expect(screen.getByText(/^These rows wait for/)).toHaveTextContent(
    /exported them last time\. If so, leave them out\.$/,
  );
});

test("an account that another tab switches off has to be chosen again", async () => {
  await openForm(known("1"));
  await choose(ONE, "Savings");
  program.accounts = program.accounts.map((one) =>
    one.id === "id-2" ? { ...one, is_active: false } : one,
  );
  program.onDecide = () => refuse(409, "NOT_A_TRANSFER");
  await userEvent.click(button("Confirm"));
  expect(
    await screen.findByText(/^Nothing was changed\. These rows cannot be one/),
  ).toBeVisible();
});

test("the refusal names the place in the form", async () => {
  await openForm(known("1"));
  await choose(ONE, "Savings");
  program.onDecide = () => refuse(409, "TRANSFER_NOT_SETTLED");
  await userEvent.click(button("Confirm"));
  expect(
    await screen.findByText(/Say below "Type" where it is, or choose/),
  ).toBeVisible();
});

test("has no accessibility problems", async () => {
  await openForm(known("1"));
  await choose(ONE, ELSEWHERE);
  const { violations } = await axe.run(document.body, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations.map((one) => one.id)).toEqual([]);
});
