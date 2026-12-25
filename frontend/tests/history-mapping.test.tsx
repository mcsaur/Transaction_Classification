import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, HistoryPreview } from "@/lib/api";
import {
  FIRST_HISTORY_VALUES,
  invalidHistoryShare,
  placeInHistoryDraft,
  whatHistoryNeeds,
} from "@/lib/history-mapping";

import {
  exampleHistory,
  exampleHistoryPreview,
  FakeProgram,
  openPage,
  refuse,
} from "./program";

const CHECKING: Account = {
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
const SCREEN = "#/budget/layout";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [CHECKING];
  program.session.history_name = "other.csv";
  program.history = {
    ...exampleHistory(),
    layout_key: null,
    layout_name: null,
    entries: 0,
    accounts: [],
    matches: [],
  };
});

async function openScreen() {
  openPage(program, SCREEN);
  await waitFor(() => {
    expect(meaningOf("Payee")).toHaveValue("payee");
  });
}

function meaningOf(column: string) {
  return screen.getByLabelText(`Meaning of the column ${column}`);
}

function saveButton() {
  return screen.getByRole("button", { name: "Save and use for this file" });
}

function missing() {
  const list = screen.queryByRole("list", { name: "Still missing" });
  return list
    ? within(list)
        .getAllByRole("listitem")
        .map((item) => item.textContent)
    : [];
}

function cells(table: string) {
  return within(screen.getByRole("table", { name: table }))
    .getAllByRole("row")
    .slice(1)
    .map((row) =>
      [...row.children].map((cell) =>
        cell.textContent.replace(/\s+/g, " ").trim(),
      ),
    );
}

/** Chooses everything that the example export needs. */
async function chooseColumns() {
  await openScreen();
  await userEvent.selectOptions(meaningOf("Day"), "transaction_date");
  await userEvent.selectOptions(meaningOf("Sum"), "amount");
  await waitFor(() => {
    expect(screen.getByLabelText("Date format")).toBeEnabled();
  });
  await userEvent.selectOptions(
    screen.getByLabelText("Date format"),
    "MM/DD/YYYY",
  );
  await userEvent.selectOptions(
    screen.getByLabelText("Money out is"),
    "negative",
  );
}

async function complete() {
  await chooseColumns();
  await screen.findByRole("table", { name: "All entries" });
}

async function save() {
  await userEvent.type(
    screen.getByLabelText("Name of the layout"),
    "Example Budget",
  );
  await waitFor(() => {
    expect(saveButton()).not.toHaveAttribute("aria-disabled", "true");
  });
  await userEvent.click(saveButton());
}

/** Changes what the program reads with a complete draft. */
function read(changes: Partial<NonNullable<HistoryPreview["reading"]>>) {
  program.historyPreviewOf = (draft) => {
    const found = exampleHistoryPreview(draft);
    return {
      ...found,
      reading: found.reading && { ...found.reading, ...changes },
    };
  };
}

describe("the screen", () => {
  test("opens from the export and leads back", async () => {
    openPage(program, "#/budget");

    await userEvent.click(
      await screen.findByRole("link", { name: "Describe this export" }),
    );

    const title = "Describe the export of your budget";
    expect(await screen.findByRole("heading", { name: title })).toHaveFocus();
    expect(screen.getByText("other.csv")).toBeVisible();
    await userEvent.click(
      screen.getByRole("link", { name: "Back to the export" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Learn from a budget" }),
    ).toBeVisible();
  });

  test("suggests roles and says what is missing", async () => {
    await openScreen();

    expect(meaningOf("Account")).toHaveValue("account");
    expect(meaningOf("Group")).toHaveValue("");
    expect(missing()).toEqual([
      "Choose the column with the date.",
      "Choose one amount column, or one column each for money out and money in.",
    ]);
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");
    // Not for exports: these belong to bank files.
    expect(screen.queryByRole("heading", { name: "Types" })).toBeNull();
    expect(screen.queryByRole("option", { name: "Status" })).toBeNull();
  });

  test("shows what the program reads", async () => {
    await complete();

    expect(screen.getByText("1 of 2 entries")).toBeVisible();
    expect(screen.getByText(/Not recognized, because no column/)).toBeVisible();
    expect(cells("Accounts that were found")).toEqual([
      ["Checking", "2", "0.00 CAD", "-103.50 CAD"],
    ]);
    expect(cells("All entries")).toEqual([
      ["2026-10-05", "Corner Shop Checking", "Food", "-3.50 CAD"],
      ["2026-10-06", "Vacation Checking", "Transfer", "-100.00 CAD"],
    ]);
    expect(screen.getByText("Vacation (1 line)")).toBeVisible();
    expect((await axe.run(document.body)).violations).toEqual([]);
  });

  test("with an ID, split entries are counted", async () => {
    read({ splits: 1 });
    await complete();
    await userEvent.selectOptions(meaningOf("Kind"), "entry_id");

    expect(
      await screen.findByText("1 entry", { selector: "dd" }),
    ).toBeVisible();
    expect(screen.queryByText(/Not recognized/)).toBeNull();
  });

  test("lists the invalid lines and says how many entries are shown", async () => {
    read({
      entries: 30,
      invalid: [{ line: 9, problem: "not_an_amount", column: "Sum" }],
    });
    await chooseColumns();

    expect(await screen.findByText(/^Line 9:/)).toBeVisible();
    expect(
      screen.getByRole("table", { name: "The first 2 of 30 entries" }),
    ).toBeVisible();
  });
});

test("the result waits for the answer to the current settings", async () => {
  await complete();
  program.onHistoryPreview = () => new Promise(() => undefined); // never answers

  await userEvent.selectOptions(
    screen.getByLabelText("Money out is"),
    "positive",
  );

  expect(await screen.findByText("Updating the result…")).toBeVisible();
  expect(screen.queryByRole("table", { name: "All entries" })).toBeNull();
});

describe("transfers and categories", () => {
  test("words before a transfer are sent, but only without a type", async () => {
    await openScreen();
    const input = screen.getByLabelText(
      "Words before the name of the other account",
    );
    // Payees can be names of people, so none is suggested.
    const list = document.getElementById(input.getAttribute("list") ?? "");
    expect(list?.children).toHaveLength(0);
    await userEvent.type(input, "Transfer :{Enter}");

    await waitFor(() => {
      expect(program.historyPreviews.at(-1)?.columns?.payee).toEqual({
        name: "Payee",
        transfer_starts: ["Transfer :"],
      });
    });

    await userEvent.selectOptions(meaningOf("Kind"), "entry_type");
    await waitFor(() => {
      expect(program.historyPreviews.at(-1)?.columns).toMatchObject({
        payee: { name: "Payee" },
        entry_type: { name: "Kind", transfer: [] },
      });
    });
    expect(program.historyPreviews.at(-1)?.columns?.payee).toEqual({
      name: "Payee",
    });
    expect(
      screen.queryByLabelText("Words before the name of the other account"),
    ).toBeNull();
  });

  test("the types that mean a transfer are marked", async () => {
    await openScreen();
    await userEvent.selectOptions(meaningOf("Kind"), "entry_type");
    expect(missing().at(-1)).toMatch(/Mark at least one type/);

    await userEvent.click(
      await screen.findByRole("checkbox", { name: "Move" }),
    );
    await userEvent.click(screen.getByRole("checkbox", { name: "Payment" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Payment" }));

    expect(missing().at(-1)).not.toMatch(/Mark at least one type/);
    await waitFor(() => {
      expect(program.historyPreviews.at(-1)?.columns?.entry_type).toEqual({
        name: "Kind",
        transfer: ["Move"],
      });
    });

    // Another column has other types.
    await userEvent.selectOptions(meaningOf("Group"), "entry_type");
    await waitFor(() => {
      expect(program.historyPreviews.at(-1)?.columns?.entry_type).toEqual({
        name: "Group",
        transfer: [],
      });
    });
  });

  test("names that mean no category follow the columns", async () => {
    await openScreen();
    const input = screen.getByLabelText("Names that mean no category", {
      selector: "input",
    });
    await userEvent.type(input, "Unknown{Enter}");
    await waitFor(() => {
      expect(program.historyPreviews.at(-1)?.columns?.category).toEqual({
        name: "Category",
        placeholders: ["Unknown"],
      });
    });

    await userEvent.selectOptions(meaningOf("Group"), "main_category");
    await waitFor(() => {
      expect(program.historyPreviews.at(-1)?.columns).toMatchObject({
        main_category: { name: "Group" },
        category: { name: "Category", placeholders: [] },
      });
    });
    const list = document.getElementById(input.getAttribute("list") ?? "");
    await waitFor(() => {
      expect(
        [...(list?.querySelectorAll("option") ?? [])].map((one) => one.value),
      ).toEqual(["Home:Food", "Unknown"]);
    });
  });

  test("a word that the program refuses is named", async () => {
    program.historyPreviewOf = (draft) => {
      const found = exampleHistoryPreview(draft);
      return found.reading
        ? {
            ...found,
            reading: null,
            layout_problems: [
              {
                field: "columns.payee.transfer_starts.0",
                code: "value_error",
                message: "Value error",
              },
            ],
          }
        : found;
    };
    await chooseColumns();

    expect(
      await screen.findByText(/Check: the words before a transfer\./),
    ).toBeVisible();
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");
  });
});

describe("saving", () => {
  test("saves the layout, uses it and goes on with what matches", async () => {
    await complete();
    await save();

    expect(
      await screen.findByRole("heading", { name: "Learn from a budget" }),
    ).toBeVisible();
    expect(await screen.findByText("Example Budget")).toBeVisible();
    expect(program.historyLayouts).toEqual([
      {
        schema_version: 1,
        key: "example-budget",
        name: "Example Budget",
        format_key: "csv",
        encoding: "utf-8",
        delimiter: ",",
        decimal_character: ".",
        lines_before_header: 0,
        header: ["Day", "Account", "Payee", "Group", "Category", "Sum", "Kind"],
        columns: {
          transaction_date: { name: "Day", format: "MM/DD/YYYY" },
          account: { name: "Account" },
          payee: { name: "Payee", transfer_starts: [] },
          category: { name: "Category", placeholders: [] },
          amount: { name: "Sum", money_out: "negative" },
        },
      },
    ]);
    // Not as a layout for bank files.
    expect(program.layouts).toEqual([]);
  });

  test("a layout that was saved is not saved twice", async () => {
    await complete();
    program.session = { ...program.session, revision: 9 };
    await save();

    expect(
      await screen.findByText(
        /The layout was saved, but the export did not get it/,
      ),
    ).toBeVisible();
    await userEvent.click(saveButton());

    expect(await screen.findByText("Period")).toBeVisible();
    expect(program.historyLayouts).toHaveLength(1);
  });

  test("a name that a bank layout has is refused", async () => {
    program.onSaveHistoryLayout = () => refuse(409, "LAYOUT_NAME_TAKEN");
    await complete();
    await save();

    expect(
      await screen.findByText(/Another layout has this name already/),
    ).toBeVisible();
  });

  test("needs an account that is known here, and names those that are not", async () => {
    read({
      entries: 0,
      transfers: 0,
      first_entries: [],
      totals: [],
      accounts: [{ name: "Everyday", account_id: null, rows: 3 }],
    });
    await chooseColumns();
    await userEvent.type(screen.getByLabelText("Name of the layout"), "Mine");

    expect(
      await screen.findByText(/At least one account of the export must/),
    ).toBeVisible();
    expect(screen.getByText("Everyday (3 lines)")).toBeVisible();
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");

    // The user renames an account, and everything is still there.
    program.historyPreviewOf = exampleHistoryPreview;
    window.location.hash = "#/accounts";
    await screen.findByRole("heading", { name: "Accounts" });
    window.location.hash = SCREEN;
    await screen.findByRole("table", { name: "All entries" });
    expect(meaningOf("Day")).toHaveValue("transaction_date");
    expect(screen.getByLabelText("Money out is")).toHaveValue("negative");
    expect(screen.getByLabelText("Name of the layout")).toHaveValue("Mine");
    await waitFor(() => {
      expect(saveButton()).not.toHaveAttribute("aria-disabled", "true");
    });
  });

  test("asks first if many lines are invalid", async () => {
    read({ invalid: [{ line: 4, problem: "no_account", column: "Account" }] });
    await complete();
    await save();

    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(
      "33% of the rows cannot be read. The column with the account may be wrong.",
    );
    expect(program.historyLayouts).toEqual([]);
  });
});

describe("another state", () => {
  test("what was chosen is forgotten when the export is closed", async () => {
    await openScreen();
    await userEvent.selectOptions(meaningOf("Group"), "main_category");
    window.location.hash = "#/budget";
    await userEvent.click(
      await screen.findByRole("button", { name: "Close other.csv" }),
    );
    await screen.findByRole("button", { name: "Open the export" });
    program.session = {
      ...program.session,
      revision: 7,
      history_name: "other.csv",
    };
    window.location.hash = SCREEN;

    // The page still knows that the export was closed, until it asks again.
    await waitFor(() => {
      expect(meaningOf("Payee")).toHaveValue("payee");
    });
    expect(meaningOf("Group")).toHaveValue("");
  });

  test.each([
    ["LAYOUT_ALREADY_CHOSEN", 409, "This export has a layout already."],
    ["NOT_FOUND", 404, "No export of a budget is open."],
  ])(
    "says why there is nothing to describe: %s",
    async (code, status, text) => {
      program.onHistoryPreview = () => Promise.resolve(refuse(status, code));
      openPage(program, SCREEN);

      expect(await screen.findByText(text)).toBeVisible();
      expect(screen.queryByRole("button", { name: /Save/ })).toBeNull();
    },
  );

  test("without an export, it leads back", async () => {
    program.session.history_name = null;
    openPage(program, SCREEN);

    expect(
      await screen.findByText("No export of a budget is open."),
    ).toBeVisible();
    expect(program.historyPreviews).toEqual([]);
  });
});

describe("helpers", () => {
  const columns = {
    transaction_date: "A",
    account: "B",
    payee: "C",
    category: "D",
    money_out: "E",
    money_in: "F",
  };
  const ready = {
    ...FIRST_HISTORY_VALUES,
    columns,
    date_format: "YYYY-MM-DD" as const,
  };

  test("name every column that is missing", () => {
    expect(whatHistoryNeeds(ready)).toEqual([]);
    expect(whatHistoryNeeds(FIRST_HISTORY_VALUES)).toEqual([
      "Choose the column with the date.",
      "Choose the column with the account.",
      "Choose the column with the payee.",
      "Choose the column with the category.",
      "Choose one amount column, or one column each for money out and money in.",
    ]);
    expect(
      whatHistoryNeeds({ ...ready, columns: { ...columns, amount: "G" } }),
    ).toEqual(["Choose either one amount column or two, not both."]);
  });

  test("only words that are used can be too many", () => {
    const many = Array.from({ length: 11 }, (_, n) => `W${String(n)}`);
    const typed = { ...columns, entry_type: "G" };
    expect(whatHistoryNeeds({ ...ready, transfer_starts: many })).toHaveLength(
      1,
    );
    expect(whatHistoryNeeds({ ...ready, transfer_types: many })).toEqual([]);
    expect(whatHistoryNeeds({ ...ready, placeholders: many })).toHaveLength(1);
    expect(
      whatHistoryNeeds({
        ...ready,
        columns: typed,
        transfer_types: many,
        transfer_starts: many,
      }),
    ).toEqual(["At most 10 types can mean a transfer."]);
  });

  test.each([
    ["columns.category.placeholders.1", "the names that mean no category"],
    ["columns.entry_type.transfer.0", "the types that mean a transfer"],
    ["columns.entry_id.name", 'the column "ID of the entry"'],
    ["header.2", "the names of the columns"],
  ])("name the place of a problem: %s", (field, place) => {
    expect(placeInHistoryDraft(field)).toBe(place);
  });

  test("without entries, no share is invalid", () => {
    expect(invalidHistoryShare(null)).toBe(0);
  });
});
