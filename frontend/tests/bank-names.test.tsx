import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import type { Account, LeftText } from "@/lib/api";

import { FakeProgram, NO_TEXTS, openPage, refuse } from "./program";

const CHECKING: Account = {
  id: "id-1",
  reference_key: "example-checking",
  name: "Checking",
  institution: "Example Bank",
  currency_code: "CAD",
  changeover_date: null,
  is_imported: true,
  is_active: true,
  revision: 4,
};
const SHOP: LeftText = {
  payee_name: "Example Pets",
  match: "exact",
  text: "example shop",
  owner_name: "Example Shop",
  owner_is_active: true,
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [CHECKING];
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

/** Opens the form, types another bank name and perhaps a changeover date, and saves. */
async function changeBank(bank: string, day?: string) {
  openPage(program, "#/accounts");
  await userEvent.click(
    await screen.findByRole("button", { name: "Change Checking" }),
  );
  await userEvent.clear(screen.getByLabelText("Bank"));
  if (bank) await userEvent.type(screen.getByLabelText("Bank"), bank);
  if (day) await userEvent.type(screen.getByLabelText("Changeover date"), day);
  await userEvent.click(button("Save"));
}

async function question() {
  return within(await screen.findByRole("alertdialog"));
}

function sentTexts() {
  return program.changes.map(
    ({ change }) => (change as { take_texts?: boolean }).take_texts,
  );
}

function suggested(): (string | undefined)[] {
  const list = screen.getByLabelText("Bank").getAttribute("list") ?? "";
  return [
    ...(document.getElementById(list) as HTMLDataListElement).options,
  ].map((one) => one.value);
}

test("suggests the banks of the other accounts, each once", async () => {
  program.accounts = [
    { ...CHECKING, institution: "Own Bank" },
    { ...CHECKING, id: "id-2", name: "Card", institution: "Example Union" },
    { ...CHECKING, id: "id-3", name: "Loan", institution: "example  union" },
    { ...CHECKING, id: "id-4", name: "Cash", institution: "" },
  ];
  openPage(program, "#/accounts");
  await userEvent.click(
    await screen.findByRole("button", { name: "Change Checking" }),
  );
  expect(suggested()).toEqual(["Example Union"]);

  await userEvent.click(button("Cancel"));
  await userEvent.click(button("Add account"));
  expect(suggested()).toEqual(["Own Bank", "Example Union"]);
});

test("moves the texts unless the user says no", async () => {
  program.rename = { ...NO_TEXTS, taken: 2 };
  await changeBank("Example Union");

  const dialog = await question();
  expect(dialog.getByText("Change the bank to Example Union?")).toBeVisible();
  expect(dialog.getByText(/have 2 texts for Example Bank/)).toBeVisible();
  const choice = dialog.getByLabelText("Take 2 texts along");
  expect(choice).toBeChecked();
  expect(choice).toHaveAccessibleDescription(
    "Moves them from Example Bank to Example Union.",
  );
  expect(dialog.getByRole("button", { name: "Cancel" })).toHaveFocus();
  expect(program.changes).toEqual([]);

  await userEvent.click(dialog.getByRole("button", { name: "Save" }));

  expect(await screen.findByRole("status")).toHaveTextContent(
    "Checking was saved. 2 texts taken to Example Union.",
  );
  expect(program.banksTried).toEqual(["Example Union"]);
  expect(sentTexts()).toEqual([true]);
  expect(program.changes[0]?.revision).toBe('"4"');
  expect(button("Change Checking")).toHaveFocus();
});

test("says that the texts are copied if another account uses the old bank", async () => {
  program.rename = { ...NO_TEXTS, taken: 1, is_copied: true };
  await changeBank("Example Union");

  expect(
    (await question()).getByLabelText("Take 1 text along"),
  ).toHaveAccessibleDescription(/also stay at Example Bank/);
});

test("without the choice only the account changes", async () => {
  program.rename = { ...NO_TEXTS, taken: 2 };
  await changeBank("Example Union");
  const dialog = await question();
  await userEvent.click(dialog.getByLabelText("Take 2 texts along"));
  await userEvent.click(dialog.getByRole("button", { name: "Save" }));

  const status = await screen.findByText("Checking was saved.");
  expect(status).toBeVisible();
  expect(program.accounts[0]?.institution).toBe("Example Union");
  expect(sentTexts()).toEqual([undefined]);
});

test("Cancel saves nothing and keeps what was typed", async () => {
  program.rename = { ...NO_TEXTS, taken: 2 };
  await changeBank("Example Union");
  await question();
  await userEvent.keyboard("{Escape}");

  await waitFor(() => {
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });
  expect(program.changes).toEqual([]);
  expect(screen.getByLabelText("Bank")).toHaveValue("Example Union");
  await waitFor(() => {
    expect(button("Save")).toHaveFocus();
  });

  // The next try asks again.
  await userEvent.keyboard("{Enter}");
  await userEvent.click(
    (await question()).getByRole("button", { name: "Save" }),
  );
  expect(await screen.findByText(/Checking was saved/)).toBeVisible();
});

test("names the texts that stay, in the question and after saving", async () => {
  const left = [
    SHOP,
    {
      ...SHOP,
      text: "books",
      match: "prefix" as const,
      owner_is_active: false,
    },
  ];
  program.rename = { ...NO_TEXTS, taken: 1, left };
  await changeBank("Example Union");

  const dialog = await question();
  const [first, second] = dialog.getAllByRole("listitem");
  expect(dialog.getByText(/have 3 texts/)).toBeVisible();
  expect(first).toHaveTextContent(
    'Is "example shop" of Example Pets. Example Shop has it at Example Union already.',
  );
  expect(second).toHaveTextContent(
    'Starts with "books" of Example Pets. Example Shop (switched off) has it',
  );

  // Another tab took the last text in the meantime. The program found it while saving.
  program.rename = { ...NO_TEXTS, left: [SHOP] };
  await userEvent.click(dialog.getByRole("button", { name: "Save" }));

  expect(await screen.findByRole("status")).toHaveTextContent(
    /^Checking was saved. 1 text left at Example Bank.$/,
  );
  expect(screen.getByText(/1 text stays at Example Bank/)).toBeVisible();
  expect(screen.getByText(/Example Shop has it/)).toBeVisible();

  // The next form starts without the old message.
  await userEvent.click(button("Add account"));
  expect(screen.getByRole("status")).toBeEmptyDOMElement();
  expect(screen.queryByText(/Example Shop has it/)).toBeNull();
});

test("the texts that stayed are still listed after the offer of the date", async () => {
  program.rename = { ...NO_TEXTS, taken: 1, left: [SHOP] };
  program.accounts = [CHECKING, { ...CHECKING, id: "id-2", name: "Card" }];
  await changeBank("Example Union", "2026-12-05");
  const dialog = await question();
  await userEvent.click(dialog.getByRole("button", { name: "Save" }));

  expect(await screen.findByText(/1 text stays at Example Bank/)).toBeVisible();
  await userEvent.click(button("Use this date"));

  expect(await screen.findByText(/2026-12-05 was saved for/)).toBeVisible();
  expect(screen.getByText(/1 text stays at Example Bank/)).toBeVisible();
});

test("offers no choice if every text has to stay", async () => {
  program.rename = { ...NO_TEXTS, left: [SHOP] };
  await changeBank("Example Union");

  const dialog = await question();
  expect(dialog.queryByRole("checkbox")).toBeNull();
  await userEvent.click(dialog.getByRole("button", { name: "Save" }));
  await screen.findByText("Checking was saved.");
  expect(sentTexts()).toEqual([undefined]);
});

test("only warns if the bank is cleared", async () => {
  program.rename = { ...NO_TEXTS, unused: 2 };
  await changeBank("");

  const dialog = await question();
  expect(dialog.getByText("Remove the bank?")).toBeVisible();
  expect(
    dialog.getByText(/2 texts for Example Bank will no longer be used/),
  ).toBeVisible();
  expect(dialog.queryByRole("checkbox")).toBeNull();
  await userEvent.click(dialog.getByRole("button", { name: "Save" }));

  await screen.findByText("Checking was saved.");
  expect(program.accounts[0]?.institution).toBe("");
  expect(sentTexts()).toEqual([undefined]);
});

test.each([
  ["only capitals and spaces change", "EXAMPLE  bank ", []],
  ["the old bank has no texts", "Example Union", ["Example Union"]],
])("asks nothing if %s", async (_, bank, tried) => {
  await changeBank(bank);

  expect(await screen.findByText("Checking was saved.")).toBeVisible();
  expect(program.banksTried).toEqual(tried);
});

test("asks nothing if there was no bank before", async () => {
  program.accounts = [{ ...CHECKING, institution: "" }];
  await changeBank("Example Union");

  expect(await screen.findByText("Checking was saved.")).toBeVisible();
  expect(program.banksTried).toEqual([]);
});

test("saves nothing if the program cannot say what happens to the texts", async () => {
  program.onTryBank = () => Promise.resolve(refuse(500, "UNEXPECTED_ERROR"));
  await changeBank("Example Union");

  expect(await screen.findByText(/was not saved/)).toBeVisible();
  expect(program.changes).toEqual([]);
  expect(screen.getByLabelText("Bank")).toHaveValue("Example Union");
});

test("keeps the form if saving fails after the question", async () => {
  program.rename = { ...NO_TEXTS, taken: 1 };
  await changeBank("Example Union");
  const dialog = await question();
  program.onChange = () => Promise.resolve(refuse(412, "OLD_REVISION"));
  await userEvent.click(dialog.getByRole("button", { name: "Save" }));

  expect(await screen.findByText(/in another tab/)).toBeVisible();
  expect(screen.queryByRole("alertdialog")).toBeNull();
  expect(screen.getByLabelText("Bank")).toHaveValue("Example Union");
});

test("the Payees page shows the texts at their new bank", async () => {
  const text = { id: "t", match: "exact" as const, text: "example pets" };
  const payee = {
    id: "p",
    name: "Example Pets",
    kind: "merchant" as const,
    merchant_type: null,
    ask_each_time: false,
    category_ids: [],
    is_active: true,
    revision: 1,
    aliases: [{ ...text, institution: "example bank" }],
  };
  program.payees = [payee];
  program.rename = { ...NO_TEXTS, taken: 1 };
  openPage(program, "#/payees");
  expect(
    await screen.findByText(/"example pets" · Example Bank/),
  ).toBeVisible();

  window.location.hash = "#/accounts";
  await userEvent.click(
    await screen.findByRole("button", { name: "Change Checking" }),
  );
  await userEvent.clear(screen.getByLabelText("Bank"));
  await userEvent.type(screen.getByLabelText("Bank"), "Example Union");
  await userEvent.click(button("Save"));
  program.payees = [
    { ...payee, aliases: [{ ...text, institution: "example union" }] },
  ];
  await userEvent.click(
    (await question()).getByRole("button", { name: "Save" }),
  );
  await screen.findByText(/Checking was saved/);

  window.location.hash = "#/payees";
  expect(
    await screen.findByText(/"example pets" · Example Union/),
  ).toBeVisible();
});
