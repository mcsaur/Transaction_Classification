import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, NameWithoutPayee, Payee } from "@/lib/api";

import { FakeProgram, newFile, openPage, refuse } from "./program";

const ACCOUNT: Account = {
  id: "id-1",
  reference_key: "example-bank-checking",
  name: "Checking",
  institution: "Example Bank",
  currency_code: "CAD",
  changeover_date: null,
  is_imported: true,
  is_active: true,
  revision: 1,
};

const STORE: NameWithoutPayee = {
  name: "example store 12",
  rows: 3,
  institutions: ["Example Bank"],
  suggested_payee: "Example Store",
  possible_transfers: 0,
  ask_each_time: false,
  suggested_kind: null,
};

const PETS: Payee = {
  id: "pets",
  name: "Example Pets",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  category_ids: [],
  aliases: [],
  revision: 4,
};

const CASH: Payee = { ...PETS, id: "cash", name: "Money", kind: "cash" };

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [
    ACCOUNT,
    { ...ACCOUNT, id: "id-2", institution: "Another Bank" },
  ];
  program.payees = [PETS];
  program.names.names = [STORE];
  program.session.files = [
    {
      ...newFile("file-1", "a.csv"),
      account_id: "id-1",
      reading: program.reading,
    },
  ];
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

const NEW = "New payee for example store 12";
const ADD = "Add to an existing payee: example store 12";

describe("names without a payee", () => {
  test("are listed with their rows and banks", async () => {
    program.names.names = [
      { ...STORE, institutions: [null, "Another Bank"] },
      { ...STORE, name: "<b>sam</b>", rows: 1 },
    ];
    program.names.names_not_shown = 4;
    program.names.files_not_counted = 1;
    openPage(program, "#/payees");

    expect(
      await screen.findByText(
        "3 rows · Account without a bank name · Another Bank",
      ),
    ).toBeVisible();
    expect(screen.getByText("<b>sam</b>")).toBeVisible();
    expect(screen.getByText(/^4 more names not listed/)).toBeVisible();
    expect(screen.getByText(/^1 open file not counted/)).toBeVisible();
    expect(screen.queryByText(/could be/)).toBeNull();
  });

  test("are not asked for without open files", async () => {
    program.session.files = [];
    openPage(program, "#/payees");

    await screen.findByText("Example Pets");
    expect(screen.queryByText("Names without a payee")).toBeNull();
    expect(
      program.fetch.mock.calls.filter(([path]) =>
        (path as string).endsWith("names-without-payee"),
      ),
    ).toEqual([]);
  });

  test("say so if there are none", async () => {
    program.names.names = [];
    openPage(program, "#/payees");
    expect(
      await screen.findByText("There are no names without a payee."),
    ).toBeVisible();
  });

  test.each([
    [1, "1 row could be a transfer. It needs no payee if both"],
    [2, "2 rows could be transfers. They need no payee if both"],
  ])("say that %i could be transfers, and when", async (rows, start) => {
    program.names.names = [{ ...STORE, possible_transfers: rows }];
    openPage(program, "#/payees");
    expect(
      await screen.findByText(
        `${start} accounts are in this program and have the same currency.`,
      ),
    ).toBeVisible();
  });

  test("beyond ten are shown on request, and the focus goes on there", async () => {
    program.names.names = Array.from({ length: 13 }, (_, n) => ({
      ...STORE,
      name: `name ${String(n + 1)}`,
    }));
    openPage(program, "#/payees");

    await screen.findByText("name 10");
    expect(screen.queryByText("name 11")).toBeNull();
    await press("Show 3 more names");
    expect(screen.getByText("name 13")).toBeVisible();
    expect(button("New payee for name 11")).toHaveFocus();
  });
});

describe("a new payee for a name", () => {
  test("is filled in, saved, and leaves the list", async () => {
    openPage(program, "#/payees");
    await press(NEW);

    expect(field("Name")).toHaveValue("Example Store");
    expect(field("Name")).toHaveFocus();
    expect(field("Text (optional)")).toHaveValue("example store 12");
    expect(field("Compare")).toHaveValue("exact");
    expect(field("Bank")).toHaveDisplayValue("Example Bank");
    expect(program.changes).toEqual([]);
    await press("Save");

    await screen.findByText("Example Store was saved.");
    expect(program.changes[0]?.change).toMatchObject({
      name: "Example Store",
      aliases: [
        {
          match: "exact",
          text: "example store 12",
          institution: "example bank",
        },
      ],
    });
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: NEW })).toBeNull();
    });
    expect(button("Add payee")).toHaveFocus();
  });

  test("starts with 'ask each time' if the bank's layout suggests it", async () => {
    program.names.names = [{ ...STORE, ask_each_time: true }];
    openPage(program, "#/payees");
    await press(NEW);
    expect(field("Ask each time")).toBeChecked();
    expect(screen.getByText(/Suggested by the bank's layout/)).toBeVisible();
    // Another kind does not take it away, but the user can.
    await userEvent.selectOptions(field("Kind"), "Person");
    await userEvent.selectOptions(field("Kind"), "Cash");
    expect(field("Ask each time")).toBeChecked();
    await userEvent.click(field("Ask each time"));
    await userEvent.selectOptions(field("Kind"), "Person");
    expect(field("Ask each time")).not.toBeChecked();
    await press("Save");
    await screen.findByText("Example Store was saved.");
    expect(program.changes[0]?.change).toMatchObject({ ask_each_time: false });
  });

  test("starts with the kind that the bank's layout suggests", async () => {
    // Also without "ask each time" in the layout: a person is asked about anyway.
    program.names.names = [{ ...STORE, suggested_kind: "person" }];
    openPage(program, "#/payees");
    await press(NEW);
    expect(field("Kind")).toHaveDisplayValue("Person");
    expect(
      screen.getByText("The bank's layout suggests: Person."),
    ).toBeVisible();
    expect(field("Ask each time")).toBeChecked();
    await userEvent.selectOptions(field("Kind"), "Store or other company");
    expect(field("Ask each time")).not.toBeChecked();
    await press("Save");
    await screen.findByText("Example Store was saved.");
    expect(program.changes[0]?.change).toMatchObject({ kind: "merchant" });
  });

  test("gets the cleaned text as its name if the bank has none", async () => {
    program.names.names = [{ ...STORE, suggested_payee: null }];
    openPage(program, "#/payees");
    await press(NEW);
    expect(field("Name")).toHaveValue("Example Store 12");
  });

  test.each([
    [["Another Bank", "Example Bank"], "Another Bank, Example Bank"],
    [[null, "Example Bank"], "an account without a bank name, Example Bank"],
    [[null], "an account without a bank name"],
  ])("never chooses a bank for %j", async (institutions, banks) => {
    program.names.names = [{ ...STORE, institutions }];
    openPage(program, "#/payees");
    await press(NEW);

    expect(field("Bank")).toHaveValue("");
    expect(screen.getByText(`This name comes from ${banks}.`)).toBeVisible();
    await press("Save");
    expect(
      await screen.findByText("Choose the bank, or all banks."),
    ).toBeVisible();
    expect(program.changes).toEqual([]);
  });

  test("uses the start of a name that is too long to save", async () => {
    program.names.names = [
      { ...STORE, name: "a".repeat(201), suggested_payee: null },
    ];
    openPage(program, "#/payees");
    await press(`New payee for ${"a".repeat(201)}`);
    expect(field("Text (optional)")).toHaveValue("a".repeat(200));
    expect(field("Compare")).toHaveValue("prefix");
    expect(field("Name")).toHaveValue(`A${"a".repeat(79)}`);
  });

  test("can be cancelled, and the focus goes back", async () => {
    openPage(program, "#/payees");
    await press(NEW);
    await press("Cancel");
    expect(button(NEW)).toHaveFocus();
    expect(program.changes).toEqual([]);
  });
});

describe("adding a name to an existing payee", () => {
  test("finds the payee, with the keyboard only", async () => {
    program.payees = [PETS, { ...PETS, id: "toys", name: "Example Toys" }];
    openPage(program, "#/payees");
    (await screen.findByRole("button", { name: ADD })).focus();
    await userEvent.keyboard("{Enter}");
    expect(field("Find a payee")).toHaveFocus();
    await userEvent.keyboard("toys");
    await userEvent.tab();
    expect(button("Example Toys")).toHaveFocus();
    await userEvent.keyboard("{Enter}");

    expect(field("Text")).toHaveFocus();
    expect(field("Text")).toHaveValue("example store 12");
    expect(field("Bank")).toHaveDisplayValue("Example Bank");
    await userEvent.keyboard("{Enter}");

    await screen.findByText("The text of Example Toys was saved.");
    expect(program.payees[1]?.aliases).toHaveLength(1);
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: ADD })).toBeNull();
    });
    expect(button("Add payee")).toHaveFocus();
  });

  test("offers some payees at once and says that there are more", async () => {
    program.payees = Array.from({ length: 9 }, (_, n) => ({
      ...PETS,
      id: `id-${String(n)}`,
      name: `Payee ${String(n)}`,
    }));
    openPage(program, "#/payees");
    await press(ADD);

    const found = screen.getByRole("list", { name: "Payees found" });
    expect(within(found).getAllByRole("button")).toHaveLength(8);
    expect(screen.getByText(/The first 8 of 9 payees/)).toBeVisible();
    await userEvent.type(field("Find a payee"), "nobody");
    expect(screen.getByText("No payee found.")).toBeVisible();
    await press("Cancel");
    expect(button(ADD)).toHaveFocus();
  });

  test("is not offered if there is no payee", async () => {
    program.payees = [];
    openPage(program, "#/payees");
    await screen.findByRole("button", { name: NEW });
    expect(screen.queryByRole("button", { name: ADD })).toBeNull();
  });

  test("warns about a payee that is switched off, and switches it on only if asked", async () => {
    program.payees = [{ ...PETS, is_active: false }];
    openPage(program, "#/payees");
    await press(ADD);
    await press("Example Pets (switched off)");

    expect(screen.getByText(/Its texts fit no rows until/)).toBeVisible();
    expect(program.changes).toEqual([]);
    await userEvent.type(field("Text"), "3");
    await press("Switch on Example Pets");
    await waitFor(() => {
      expect(screen.queryByText(/Its texts fit no rows until/)).toBeNull();
    });
    // What was typed is still there, and the text is saved for the new state of the payee.
    expect(field("Text")).toHaveValue("example store 123");
    expect(field("Text")).toHaveFocus();
    await press("Save");
    await screen.findByText("The text of Example Pets was saved.");
    expect(
      program.changes.map(({ change, revision }) => [change, revision]),
    ).toEqual([
      [{ is_active: true }, '"4"'],
      [
        {
          match: "exact",
          text: "example store 123",
          institution: "example bank",
        },
        '"5"',
      ],
    ]);
  });

  test("saves the text also if the payee stays switched off", async () => {
    program.payees = [{ ...PETS, is_active: false }];
    openPage(program, "#/payees");
    await press(ADD);
    await press("Example Pets (switched off)");
    await press("Save");
    await screen.findByText("The text of Example Pets was saved.");
    expect(program.payees[0]).toMatchObject({ is_active: false });
  });

  test("says why a payee was not switched on", async () => {
    program.payees = [{ ...PETS, is_active: false }];
    openPage(program, "#/payees");
    await press(ADD);
    await press("Example Pets (switched off)");
    program.onChange = () => Promise.resolve(refuse(412, "OLD_REVISION"));
    await press("Switch on Example Pets");
    expect(await screen.findByText(/payee was not switched on/)).toBeVisible();
  });
});

test("another tab can give the name a payee during the search", async () => {
  openPage(program, "#/payees");
  await press(ADD);
  program.names.names = [];
  act(() => {
    window.dispatchEvent(new Event("visibilitychange"));
  });
  await act(() => new Promise((done) => setTimeout(done, 50)));

  expect(field("Find a payee")).toBeVisible();
  await press("Cancel");
  expect(screen.getByText("There are no names without a payee.")).toBeVisible();
  expect(button("Add payee")).toHaveFocus();
  expect(button("Add payee")).not.toHaveAttribute("aria-disabled", "true");
});

test("a payee that was switched on in the form is shown like that", async () => {
  program.payees = [{ ...PETS, is_active: false }];
  openPage(program, "#/payees");
  await press(ADD);
  await press("Example Pets (switched off)");
  expect(screen.getByText(/Switched off$/)).toBeVisible();
  await press("Switch on Example Pets");

  await waitFor(() => {
    expect(screen.queryByText(/Switched off$/)).toBeNull();
  });
});

test("another tab can change the payee before it is switched on", async () => {
  program.payees = [{ ...PETS, is_active: false }];
  openPage(program, "#/payees");
  await press(ADD);
  await press("Example Pets (switched off)");
  program.payees = [{ ...PETS, is_active: false, revision: 9 }];
  await press("Switch on Example Pets");

  expect(
    await screen.findByText(/not switched on.*Cancel to see the current state/),
  ).toBeVisible();
});

describe("cash", () => {
  beforeEach(() => {
    program.names.names = [];
  });

  test("gets a payee, but only if the user saves it", async () => {
    program.names.reasons = [{ reason: "no_cash_payee", rows: 2 }];
    openPage(program, "#/payees");
    expect(
      await screen.findByText(/^2 cash rows without a payee/),
    ).toBeVisible();
    await press("New payee for cash");

    expect(field("Name")).toHaveValue("Cash");
    expect(field("Kind")).toHaveValue("cash");
    expect(field("Text (optional)")).toHaveValue("");
    expect(program.changes).toEqual([]);
    await press("Save");
    await screen.findByText("Cash was saved.");
    expect(program.changes[0]?.change).toMatchObject({
      kind: "cash",
      aliases: [],
    });
  });

  test("can use a payee that is switched off", async () => {
    program.payees = [PETS, { ...CASH, is_active: false }];
    program.names.reasons = [{ reason: "no_cash_payee", rows: 1 }];
    openPage(program, "#/payees");
    await press("Switch on Money");
    await waitFor(() => {
      expect(program.payees[1]).toMatchObject({ is_active: true });
    });
    expect(
      screen.queryByRole("button", { name: "Switch on Example Pets" }),
    ).toBeNull();
  });

  test("names the payees if several are in use", async () => {
    program.payees = [
      CASH,
      { ...CASH, id: "wallet", name: "Wallet" },
      { ...CASH, id: "old", name: "Old", is_active: false },
    ];
    program.names.reasons = [{ reason: "several_cash_payees", rows: 2 }];
    openPage(program, "#/payees");
    expect(
      await screen.findByText(/are in use: Money, Wallet\. Keep only one/),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "New payee for cash" }),
    ).toBeNull();
  });

  test("with its payee needs nothing", async () => {
    program.names.reasons = [{ reason: "cash", rows: 2 }];
    openPage(program, "#/payees");
    await screen.findByText("There are no names without a payee.");
    expect(screen.queryByText(/cash row/)).toBeNull();
  });
});
