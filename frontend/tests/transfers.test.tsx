import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { describe, expect, test } from "vitest";

import type { Account, Category, ReviewRow } from "@/lib/api";
import {
  describeTransfer,
  possibleAccounts,
  type Transfer,
} from "@/lib/transfers";

import {
  FakeProgram,
  openPage,
  pairedRows,
  refuse,
  reviewRow,
  transferRow,
} from "./program";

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

const ACCOUNTS: Account[] = [
  account("id-1", "Main"),
  account("id-2", "Savings"),
  account("id-3", "Card", { is_imported: false }),
  account("id-4", "Dollars", { currency_code: "USD" }),
  account("id-5", "Old", { is_active: false }),
];

function category(id: string, name: string, kind: Category["kind"]): Category {
  return {
    id,
    name,
    description: "",
    kind,
    parent_id: null,
    template_key: null,
    is_active: true,
    revision: 1,
  };
}

function open(...rows: ReviewRow[]): FakeProgram {
  const program = new FakeProgram();
  program.accounts = ACCOUNTS;
  program.categories = [
    category("own", "Own Accounts", "transfer"),
    category("food", "Food", "expense"),
  ];
  program.review = rows;
  openPage(program, "#/review");
  return program;
}

function button(name: string | RegExp) {
  return screen.getByRole("button", { name });
}

async function press(name: string | RegExp) {
  await userEvent.click(await screen.findByRole("button", { name }));
}

/** Answers the question that is open. */
async function answer(name: string) {
  const question = screen.getByRole("alertdialog");
  await userEvent.click(within(question).getByRole("button", { name }));
}

async function openChoices() {
  await userEvent.click(await screen.findByText("Say where the other side is"));
}

async function choose(name: string) {
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "The other account" }),
    name,
  );
}

const PAIR = "Main to Savings";

describe("a pair", () => {
  test("is one line with both accounts, dates and texts", async () => {
    open(...pairedRows(), reviewRow("1"));
    const line = (await screen.findByText(PAIR)).closest("li");
    expect(line).toHaveTextContent("200.00 CAD");
    expect(line).not.toHaveTextContent("-200.00");
    expect(line).toHaveTextContent(
      "Money out on 2026-10-02, money in on 2026-10-04",
    );
    expect(line).toHaveTextContent("Main: EXAMPLE TRANSFER out");
    expect(line).toHaveTextContent("Savings: EXAMPLE TRANSFER in");
    expect(line).toHaveTextContent("Transfer between your accounts.");
    // What is the same for both is only there once.
    expect(line).toHaveTextContent(/No payee: a transfer .* needs none\./);
    expect(line).not.toHaveTextContent("Money out:");
    expect(
      screen.getAllByText(/Suggested category: Transfer: Own Accounts\./),
    ).toHaveLength(1);

    expect(screen.getByRole("heading", { name: "2 lines" })).toBeVisible();
    expect(
      screen.getByText("3 rows. Both sides of a transfer are one line."),
    ).toBeVisible();
    expect(button("Needs review: 3")).toBeVisible();
  });

  test("has one date if both are the same", async () => {
    open(...pairedRows({ date: "2026-10-02" }));
    const line = (await screen.findByText(PAIR)).closest("li");
    expect(line).toHaveTextContent("2026-10-02");
    expect(line).not.toHaveTextContent("Money out on");
  });

  test("shows what differs for each side", async () => {
    const [out, into] = pairedRows();
    if (!out || !into) throw new Error("no pair");
    const category = {
      ...into.category,
      candidates: [{ id: "x", name: "Savings plan", parent_name: null }],
    };
    open(out, { ...into, category });
    const line = (await screen.findByText(PAIR)).closest("li");
    expect(line).toHaveTextContent(
      "Money out: Suggested category: Transfer: Own Accounts.",
    );
    expect(line).toHaveTextContent(
      "Money in: Suggested category: Savings plan.",
    );
  });

  test("is confirmed with one click, and counts as two rows", async () => {
    const program = open(...pairedRows(), reviewRow("1"));
    await screen.findByText(PAIR);
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Select all on this page" }),
    );
    expect(screen.getByText("3 rows selected")).toBeVisible();
    expect(button("Confirm (3)")).toBeVisible();
    await press(`Confirm: ${PAIR}`);
    await waitFor(() => {
      expect(program.decisions).toHaveLength(1);
    });
    // The program decides about the other side too.
    expect(program.decisions[0]?.decision).toEqual({
      row_ids: ["out"],
      action: "confirm",
    });
  });

  test("is only taken apart after a warning", async () => {
    const program = open(...pairedRows());
    program.afterSettling = [transferRow("out", {}), transferRow("in", {})];
    await press(`Not one transfer: ${PAIR}`);
    expect(screen.getByRole("alertdialog")).toHaveTextContent(
      /does not remember this.*your budget has it twice/,
    );
    await answer("Cancel");
    expect(program.settled).toEqual([]);

    await press(`Not one transfer: ${PAIR}`);
    await answer("Not one transfer");
    expect(
      await screen.findByText(/These two rows are not one transfer\./),
    ).toBeVisible();
    expect(program.settled).toEqual([
      {
        settling: { row_ids: ["out", "in"], action: "separate" },
        revision: '"1"',
      },
    ]);
    expect(await screen.findByText("EXAMPLE TRANSFER in")).toBeVisible();
    // The focus stays in the list.
    await waitFor(() => {
      expect(document.activeElement).not.toBe(document.body);
    });
  });

  test("shows both sides also if the filter finds only money in", async () => {
    const [out, into] = pairedRows();
    if (!out || !into) throw new Error("no pair");
    open(out, { ...into, original_text: "ONLY HERE" });
    await userEvent.type(
      await screen.findByRole("searchbox", { name: /Search in texts/ }),
      "ONLY",
    );
    // Before, the filter found both sides.
    await waitFor(() => {
      expect(screen.queryByText(/Both sides of a transfer are one/)).toBeNull();
    });
    expect(screen.getByRole("heading", { name: "1 line" })).toBeVisible();
    expect(screen.getByText(PAIR)).toBeVisible();
    expect(screen.getByText("Main: EXAMPLE TRANSFER out")).toBeVisible();
  });

  test("is corrected with both sides, and needs no payee", async () => {
    const program = open(...pairedRows());
    await press(`Correct: ${PAIR}`);
    expect(
      await screen.findByRole("heading", {
        name: "Correct both sides of a transfer",
      }),
    ).toBeVisible();
    const payee = screen.getByRole("combobox", { name: "Payee" });
    expect(payee).toHaveDisplayValue("No payee: a transfer needs none");

    // Nothing about it can be saved for next time.
    expect(
      screen.getByText(
        "A transfer between your accounts needs no payee, so there is nothing to remember.",
      ),
    ).toBeVisible();
    expect(screen.queryByRole("radio")).toBeNull();

    // As spending, it is no transfer any more.
    const chosen = screen.getByRole("combobox", { name: "Category" });
    await userEvent.selectOptions(chosen, "food");
    expect(screen.getByText(/will not be one any more/)).toHaveTextContent(
      "twice",
    );
    expect(screen.queryByText(/nothing to remember/)).toBeNull();
    expect(
      screen.getByText(/only for money out or only for money in\.$/),
    ).toBeVisible();
    expect(screen.queryByRole("radio")).toBeNull();
    await press("Confirm");
    expect(
      await screen.findByText(/Only a transfer between your accounts needs/),
    ).toBeVisible();
    expect(program.decisions).toEqual([]);

    await userEvent.selectOptions(chosen, "own");
    expect(screen.queryByText(/will not be one any more/)).toBeNull();
    await press("Confirm");
    await waitFor(() => {
      expect(program.decisions[0]?.decision).toEqual({
        row_ids: ["out", "in"],
        action: "correct",
        category_id: "own",
      });
    });
  });

  test("can become something else if both sides have a payee", async () => {
    const { payee } = reviewRow("1");
    const program = open(...pairedRows({ payee }));
    await press(`Correct: ${PAIR}`);
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Category" }),
      "food",
    );
    await press("Confirm");
    await waitFor(() => {
      expect(program.decisions).toHaveLength(1);
    });
  });

  test("is opened with both sides by Save and next", async () => {
    const program = open(reviewRow("1"), ...pairedRows());
    await press("Correct: EXAMPLE STORE 1");
    await press("Save and next");
    expect(
      await screen.findByRole("heading", {
        name: "Correct both sides of a transfer",
      }),
    ).toBeVisible();
    expect(screen.getByText("Row 2 of 2 that need review")).toBeVisible();
    await press("Save and next");
    await waitFor(() => {
      expect(program.decisions[1]?.decision.row_ids).toEqual(["out", "in"]);
    });
    expect(await screen.findByText(/No other row of this list/)).toBeVisible();
  });
});

describe("a waiting row", () => {
  test("says that it waits, and cannot be confirmed", async () => {
    open(transferRow("1", { may_be_exported: true }));
    expect(
      await screen.findByText(
        /No open file has it\. .* exported it last time\. If so, leave it out\./,
      ),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Confirm:/ })).toBeNull();
    expect(button("Leave out: EXAMPLE TRANSFER 1")).toBeVisible();
  });

  test("waits for the file of an account that the user names", async () => {
    const program = open(transferRow("1", {}));
    program.afterSettling = [transferRow("1", { other_account_id: "id-2" })];
    await openChoices();
    const select = screen.getByRole("combobox", { name: "The other account" });
    // Only accounts that can have the other side.
    expect(
      within(select)
        .getAllByRole("option")
        .map((one) => one.textContent),
    ).toEqual(["Choose", "Savings", "Card"]);
    expect(button("Wait for its file")).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await choose("Savings");
    await press("Wait for its file");
    expect(
      await screen.findByText("The row waits for the file of Savings."),
    ).toBeVisible();
    expect(program.settled[0]?.settling).toEqual({
      row_ids: ["1"],
      action: "wait",
      other_account_id: "id-2",
    });
    expect(
      await screen.findByText(/^Waits for the file of Savings,/),
    ).toBeVisible();

    // It waits for this file already.
    await openChoices();
    expect(
      screen.getByRole("combobox", { name: "The other account" }),
    ).toHaveDisplayValue("Savings");
    expect(button("Wait for its file")).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(button("Confirm with only this side")).not.toHaveAttribute(
      "aria-disabled",
      "true",
    );

    await press("Search again: EXAMPLE TRANSFER 1");
    expect(program.settled[1]?.settling).toEqual({
      row_ids: ["1"],
      action: "search",
    });
  });

  test("is written without a warning if the money left", async () => {
    const program = open(transferRow("1", {}));
    await openChoices();
    await choose("Savings");
    await press("Confirm with only this side");
    expect(screen.queryByRole("alertdialog")).toBeNull();
    await waitFor(() => {
      expect(program.settled[0]?.settling.action).toBe("write");
    });
  });

  test("is written after a warning if only money in is open", async () => {
    const program = open(transferRow("1", {}, { amount: "200.00" }));
    await openChoices();
    await choose("Savings");
    await press("Confirm with only this side");
    expect(screen.getByRole("alertdialog")).toHaveTextContent(
      /only safe if the money left the other account on the same day/,
    );
    await answer("Cancel");
    expect(program.settled).toEqual([]);
    await press("Confirm with only this side");
    await answer("Confirm with only this side");
    await waitFor(() => {
      expect(program.settled[0]?.settling).toEqual({
        row_ids: ["1"],
        action: "write",
        other_account_id: "id-2",
      });
    });
  });

  test("does not wait for an account without bank files", async () => {
    const program = open(transferRow("1", {}, { amount: "200.00" }));
    await openChoices();
    await choose("Card");
    expect(
      screen.queryByRole("button", { name: "Wait for its file" }),
    ).toBeNull();
    // Nothing can come later, so there is nothing to warn about.
    await press("Confirm with only this side");
    await waitFor(() => {
      expect(program.settled[0]?.settling.other_account_id).toBe("id-3");
    });
  });

  test("becomes an ordinary entry after a warning", async () => {
    const program = open(transferRow("1", {}));
    await openChoices();
    await press("The other account is not in this program");
    expect(screen.getByRole("alertdialog")).toHaveTextContent(/twice/);
    await answer("Make it an ordinary entry");
    expect(
      await screen.findByText(/It needs a payee and a category\./),
    ).toBeVisible();
    expect(program.settled[0]?.settling).toEqual({
      row_ids: ["1"],
      action: "ordinary",
    });
  });

  test("is never overlooked", async () => {
    const program = open(
      reviewRow("1"),
      transferRow("2", {}),
      transferRow("3", {}, { state: "marked_unknown" }),
    );
    expect(
      await screen.findByText(/^2 rows wait for the other side/),
    ).toBeVisible();
    await press("Show the rows that wait");
    expect(
      await screen.findByRole("heading", { name: "2 rows" }),
    ).toHaveFocus();
    expect(program.searches.at(-1)).toMatchObject({ transfer: "waiting" });
    expect(program.searches.at(-1)?.state).toBeUndefined();
    expect(
      screen.queryByText(/wait for the other side of a transfer/),
    ).toBeNull();
    expect(
      screen.getByRole("combobox", { name: "Transfer" }),
    ).toHaveDisplayValue("Waits for its other side");
  });

  test("keeps its choices if the program refuses", async () => {
    const program = open(transferRow("1", {}));
    program.onSettle = () => refuse(409, "NOT_A_TRANSFER");
    await openChoices();
    await choose("Savings");
    await press("Wait for its file");
    expect(
      await screen.findByText(
        /cannot be one transfer, or a row that could be the other side is open/,
      ),
    ).toHaveRole("alert");
    expect(
      screen.getByRole("combobox", { name: "The other account" }),
    ).toHaveDisplayValue("Savings");
  });
});

describe("a possible other side", () => {
  const proposed: Partial<Transfer> = {
    state: "proposed",
    reason: "other_day",
    others: [
      {
        row_id: "in",
        account_id: "id-2",
        date: "2026-10-04",
        original_text: "EXAMPLE TRANSFER in",
      },
    ],
  };

  test("is accepted or refused", async () => {
    const program = open(transferRow("out", proposed));
    expect(
      await screen.findByText(/the other side has another date/),
    ).toBeVisible();
    expect(
      screen.getByText("2026-10-04, Savings: EXAMPLE TRANSFER in"),
    ).toBeVisible();
    await press("Not this one: EXAMPLE TRANSFER in, 2026-10-04");
    await waitFor(() => {
      expect(program.settled).toHaveLength(1);
    });
    await press("This is the other side: EXAMPLE TRANSFER in, 2026-10-04");
    await waitFor(() => {
      expect(program.settled.map((one) => one.settling)).toEqual([
        { row_ids: ["out", "in"], action: "separate" },
        { row_ids: ["out", "in"], action: "pair" },
      ]);
    });
  });

  test("ends the selection of its rows, because they changed", async () => {
    const program = open(transferRow("out", proposed), reviewRow("1"));
    const [first, second] = [/TRANSFER out/, /STORE 1/].map(
      (name) => () => screen.getByRole("checkbox", { name }),
    );
    await screen.findByText("EXAMPLE STORE 1");
    if (!first || !second) throw new Error("no rows");
    await userEvent.click(first());
    await userEvent.click(second());
    await press(/^Not this one/);
    await waitFor(() => {
      expect(program.settled).toHaveLength(1);
      expect(first()).not.toBeChecked();
    });
    expect(second()).toBeChecked();
  });

  test("can be decided again although the new list is missing", async () => {
    const program = open(transferRow("out", proposed));
    await screen.findByText("EXAMPLE TRANSFER out");
    program.onReadRows = () => Promise.resolve(refuse(500, "INTERNAL_ERROR"));
    await press(/^Not this one/);
    await screen.findByText(/These two rows are not one transfer\./);
    await press(/^This is the other side/);
    await waitFor(() => {
      expect(program.settled.map((one) => one.revision)).toEqual([
        '"1"',
        '"2"',
      ]);
    });
  });

  test("before the changeover date is the only choice", async () => {
    open(
      transferRow("out", proposed, {
        is_before_changeover: true,
        state: "before_changeover",
      }),
    );
    await press("Before the changeover date: 1");
    expect(
      await screen.findByRole("button", { name: /^This is the other side/ }),
    ).toBeVisible();
    // The program would refuse everything else.
    expect(screen.queryByText("Say where the other side is")).toBeNull();
  });

  test("is offered for a transfer that was written alone", async () => {
    open(
      transferRow("out", {
        ...proposed,
        state: "written",
        other_account_id: "id-2",
      }),
    );
    expect(
      await screen.findByText(/^A transfer with only this side\./),
    ).toHaveTextContent(
      "The other account: Savings. Its other side may be open",
    );
    expect(button(/^This is the other side/)).toBeVisible();
    expect(button("Search again: EXAMPLE TRANSFER out")).toBeVisible();
    expect(screen.queryByText("Say where the other side is")).toBeNull();
  });
});

test("an e-transfer to a person only offers the question", async () => {
  const { payee, category } = reviewRow("3");
  const [chosen] = category.candidates;
  const [name] = payee?.candidates ?? [];
  if (!chosen || !name) throw new Error("no values");
  open(
    transferRow("1", null),
    reviewRow("2"),
    // The user has decided about this one.
    transferRow("3", null, {
      state: "confirmed",
      decision: { type: "transfer_candidate", payee: name, category: chosen },
    }),
  );
  await press("All: 3");
  await screen.findByText("EXAMPLE TRANSFER 3");
  expect(
    await screen.findByText("Is this a transfer between your accounts?"),
  ).toBeVisible();
  // What is read aloud starts with what is shown, and names the row.
  expect(screen.getByText(/Is this a transfer/)).toHaveAccessibleName(
    "Is this a transfer between your accounts?: EXAMPLE TRANSFER 1",
  );
  // Not for a store.
  expect(screen.getAllByText(/Is this a transfer/)).toHaveLength(1);
});

test("each state has its own words", () => {
  const start = transferRow("1", {}).transfer;
  if (!start) throw new Error("no transfer");
  const nameOf = () => "Savings";
  const say = (other: Partial<Transfer>) =>
    describeTransfer({ ...start, ...other }, nameOf);
  expect(say({ state: "ordinary" })).toMatch(/not in this program/);
  expect(say({ state: "proposed", reason: "several_ways" })).toMatch(/several/);
  expect(say({ state: "proposed", reason: "changeover" })).toMatch(
    /If your budget has it already, leave it out\./,
  );
  expect(say({ state: "proposed", reason: "ask" })).toMatch(
    /may be a transfer/,
  );
});

test("accounts with an open possible other side cannot be named", () => {
  const other = {
    row_id: "x",
    account_id: "id-2",
    date: "",
    original_text: "",
  };
  const names = (transfer: Partial<Transfer>) =>
    possibleAccounts(transferRow("1", transfer), ACCOUNTS).map((one) => one.id);
  expect(names({})).toEqual(["id-2", "id-3"]);
  expect(names({ others: [other] })).toEqual(["id-3"]);
  expect(names({ others: [other], has_more: true })).toEqual([]);
});

test("has no accessibility problems", async () => {
  open(...pairedRows(), transferRow("1", {}), transferRow("2", null));
  await openChoices();
  const { violations } = await axe.run(document.body, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations.map((one) => one.id)).toEqual([]);
});
