import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test } from "vitest";

import { isReferenceKey, suggestReferenceKey } from "@/lib/accounts";
import type { Account } from "@/lib/api";

import { FakeProgram, openPage, refuse } from "./program";

const CHECKING: Account = {
  id: "id-1",
  reference_key: "example-bank-checking",
  name: "Checking",
  institution: "Example Bank",
  currency_code: "CAD",
  changeover_date: "2026-12-01",
  is_imported: true,
  is_active: true,
  revision: 4,
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

function field(name: string) {
  return screen.getByLabelText(name);
}

async function openNewForm() {
  openPage(program, "#/accounts");
  await userEvent.click(button("Add account"));
}

async function openChangeForm() {
  program.accounts = [CHECKING];
  openPage(program, "#/accounts");
  await userEvent.click(
    await screen.findByRole("button", { name: "Change Checking" }),
  );
}

async function retype(name: string, text: string) {
  await userEvent.clear(field(name));
  await userEvent.type(field(name), text);
}

test("shows the accounts", async () => {
  program.accounts = [
    CHECKING,
    {
      ...CHECKING,
      id: "id-2",
      name: "Old card",
      reference_key: "old-card",
      changeover_date: null,
      is_imported: false,
      is_active: false,
    },
  ];
  openPage(program, "#/accounts");

  const [first, second] = await screen.findAllByRole("listitem", {
    name: (_, item) => item.closest("[aria-label=Accounts]") !== null,
  });
  expect(first).toHaveTextContent("Example Bank · CAD");
  expect(first).toHaveTextContent("example-bank-checking");
  expect(first).toHaveTextContent("Exported from 2026-12-01");
  expect(first).not.toHaveTextContent("Switched off");
  expect(second).toHaveTextContent("Only in the budget program · Switched off");
});

test("says if there are no accounts", async () => {
  openPage(program, "#/accounts");
  expect(await screen.findByText("No accounts yet.")).toBeVisible();
});

test("says if the accounts cannot be shown", async () => {
  program.onReadAccounts = () => Promise.reject(new TypeError("Failed"));
  openPage(program, "#/accounts");

  expect(await screen.findByText(/cannot be shown/)).toBeVisible();
  expect(screen.queryByText("No accounts yet.")).toBeNull();
});

test("adds an account with the keyboard only", async () => {
  openPage(program, "#/accounts");
  button("Add account").focus();
  await userEvent.keyboard("{Enter}");

  expect(field("Name")).toHaveFocus();
  await userEvent.keyboard("  Épargne ");
  await userEvent.tab();
  await userEvent.keyboard("Example Bank");
  await userEvent.tab();
  await userEvent.selectOptions(field("Currency"), "EUR");
  await userEvent.tab();
  expect(field("Reference key")).toHaveFocus();
  expect(field("Reference key")).toHaveValue("example-bank-epargne");
  await userEvent.keyboard("{Enter}");

  expect(await screen.findByText("Épargne was saved.")).toBeVisible();
  expect(program.changes).toEqual([
    {
      change: {
        name: "Épargne",
        institution: "Example Bank",
        currency_code: "EUR",
        reference_key: "example-bank-epargne",
        changeover_date: null,
        is_imported: true,
      },
      revision: null,
    },
  ]);
  expect(await screen.findByText("example-bank-epargne")).toBeVisible();
  expect(screen.queryByLabelText("Name")).toBeNull();
  expect(button("Add account")).toHaveFocus();
});

test("sends the date and that an account exists only in the budget program", async () => {
  await openNewForm();
  await userEvent.type(field("Name"), "Card");
  await userEvent.selectOptions(field("Currency"), "USD");
  await userEvent.type(field("Changeover date"), "2026-12-01");
  await userEvent.click(field("This account exists only in my budget program"));
  await userEvent.click(button("Save"));

  await screen.findByText("Card was saved.");
  expect(program.accounts[0]).toMatchObject({
    reference_key: "card",
    changeover_date: "2026-12-01",
    is_imported: false,
  });
});

test("the suggested key does not replace one that the user typed", async () => {
  await openNewForm();
  await userEvent.type(field("Name"), "Card");
  await retype("Reference key", "my-card");
  await userEvent.type(field("Bank"), "Example Bank");

  expect(field("Reference key")).toHaveValue("my-card");
});

test("says what is missing and saves nothing", async () => {
  await openNewForm();
  await userEvent.type(field("Name"), "   ");
  await userEvent.click(button("Save"));

  expect(await screen.findByText("Enter a name.")).toBeVisible();
  expect(field("Name")).toHaveFocus();
  expect(field("Name")).toBeInvalid();
  expect(field("Name")).toHaveAccessibleDescription(/Enter a name/);
  expect(screen.getByText("Choose the currency.")).toBeVisible();
  expect(screen.getByText(/Use 3 to 60 small letters/)).toBeVisible();
  expect(program.changes).toEqual([]);

  // The new suggestion is right, so its error goes away at once.
  await userEvent.type(field("Name"), "Card");
  expect(screen.queryByText(/Use 3 to 60 small letters/)).toBeNull();
});

test("refuses a date that is not finished or too early", async () => {
  await openChangeForm();
  await retype("Changeover date", "1999-12-31");
  await userEvent.click(button("Save"));
  expect(await screen.findByText(/Enter a complete date/)).toBeVisible();

  // An unfinished date has an empty value and is only marked as invalid.
  await userEvent.clear(field("Changeover date"));
  (field("Changeover date") as HTMLInputElement).setCustomValidity("bad");
  await userEvent.click(button("Save"));
  expect(await screen.findByText(/Enter a complete date/)).toBeVisible();
  expect(program.changes).toEqual([]);
});

test("changes an account, but not its key and currency", async () => {
  await openChangeForm();
  expect(screen.queryByLabelText("Reference key")).toBeNull();
  expect(screen.queryByLabelText("Currency")).toBeNull();
  expect(field("Changeover date")).toHaveValue("2026-12-01");

  await retype("Name", "Everyday");
  await userEvent.clear(field("Changeover date"));
  await userEvent.click(field("In use"));
  await userEvent.click(button("Save"));

  await screen.findByText("Everyday was saved.");
  expect(program.changes).toEqual([
    {
      change: {
        name: "Everyday",
        institution: "Example Bank",
        changeover_date: null,
        is_imported: true,
        is_active: false,
      },
      revision: '"4"',
    },
  ]);
  expect(button("Change Everyday")).toHaveFocus();
  expect(screen.getByText("Switched off")).toBeVisible();
});

test("Cancel saves nothing and forgets what was typed", async () => {
  await openChangeForm();
  await retype("Name", "Everyday");
  await userEvent.click(button("Cancel"));

  expect(button("Change Checking")).toHaveFocus();
  expect(program.changes).toEqual([]);
  await userEvent.click(button("Change Checking"));
  expect(field("Name")).toHaveValue("Checking");
});

test("only one form is open at a time", async () => {
  await openChangeForm();
  await userEvent.click(button("Add account"));

  expect(screen.getAllByRole("form")).toHaveLength(1);
  expect(field("Name")).toHaveValue("Checking");
});

test.each([
  ["Name", "NAME_TAKEN", /this name already/],
  ["Reference key", "REFERENCE_KEY_TAKEN", /this reference key already/],
])("shows at the field %s that it is taken", async (name, code, text) => {
  await openNewForm();
  await userEvent.type(field("Name"), "Card");
  await userEvent.selectOptions(field("Currency"), "USD");
  program.onChange = () => Promise.resolve(refuse(409, code));
  await userEvent.click(button("Save"));

  await waitFor(() => {
    expect(field(name)).toHaveAccessibleDescription(text);
  });
  expect(field(name)).toHaveFocus();

  program.onChange = null;
  await retype(name, "other-card");
  await userEvent.click(button("Save"));
  expect(await screen.findByText(/ was saved\./)).toBeVisible();
});

test.each([
  ["does not answer", () => Promise.reject(new TypeError("Failed to fetch"))],
  ["one of the values", () => Promise.resolve(refuse(422, "INVALID_INPUT"))],
  ["Start the program", () => Promise.resolve(refuse(401, "START_AGAIN"))],
])("keeps the form if saving fails: %s", async (reason, onChange) => {
  await openChangeForm();
  await retype("Name", "Everyday");
  program.onChange = onChange;
  await userEvent.click(button("Save"));

  expect(await screen.findByText(/was not saved/)).toHaveTextContent(reason);
  expect(field("Name")).toHaveValue("Everyday");

  program.onChange = null;
  await userEvent.click(button("Save"));
  expect(await screen.findByText("Everyday was saved.")).toBeVisible();
});

test("does not overwrite what another tab saved while the form was open", async () => {
  await openChangeForm();
  await retype("Name", "Everyday");
  program.accounts = [{ ...CHECKING, name: "Other tab", revision: 5 }];
  // Coming back to this tab loads the list again. The form stays based on the old state.
  window.dispatchEvent(new Event("visibilitychange"));
  await screen.findByText("Other tab");

  await userEvent.click(button("Save"));

  expect(await screen.findByText(/in another tab/)).toBeVisible();
  expect(program.accounts[0]?.name).toBe("Other tab");
  await userEvent.click(button("Cancel"));
  await userEvent.click(button("Change Other tab"));
  expect(field("Name")).toHaveValue("Other tab");
});

test("a second click while saving does not send the account twice", async () => {
  await openNewForm();
  await userEvent.type(field("Name"), "Card");
  await userEvent.selectOptions(field("Currency"), "USD");
  let answer: (response: Response) => void = () => undefined;
  program.onChange = () =>
    new Promise((resolve) => {
      answer = resolve;
    });

  await userEvent.click(button("Save"));
  await waitFor(() => {
    expect(program.changes).toHaveLength(1);
  });
  await userEvent.click(button("Save"));
  await userEvent.type(field("Name"), "{Enter}");

  expect(program.changes).toHaveLength(1);
  answer(refuse(500, "UNEXPECTED_ERROR"));
  expect(await screen.findByText(/was not saved/)).toBeVisible();
});

describe("reference keys", () => {
  test.each([
    ["Example Bank", "Checking", "example-bank-checking"],
    ["Example Bank", "Example Bank Savings", "example-bank-savings"],
    ["Example", "Examples", "example-examples"],
    ["", "Cash", "cash"],
    ["Crédit Été", "Carte n° 1", "credit-ete-carte-n-1"],
    ["Example Bank", "Visa 4111 1111 1111 1111", "example-bank-visa"],
    ["Example Bank", "Visa 12345 b", "example-bank-visa-b"],
    ["", "一", ""],
    ["", "a".repeat(59) + " b", "a".repeat(59)],
  ])("%s, %s: %s", (bank, name, key) => {
    expect(suggestReferenceKey(bank, name)).toBe(key);
  });

  // The same examples as in backend/tests/test_accounts.py.
  test.each(["abc", "visa-1234", "a1b2c3d4e5", "12-34", "1234-a-5678"])(
    "%s is accepted",
    (key) => {
      expect(isReferenceKey(key)).toBe(true);
    },
  );
  test.each([
    ...["ab", "Checking", "é-bank", "a b", "-ab", "ab-", "a--b", "abc\n", ""],
    ...["a".repeat(61), "visa-12345", "4111-1111", "1-2-3-4-5"],
  ])("%j is refused", (key) => {
    expect(isReferenceKey(key)).toBe(false);
  });
});
