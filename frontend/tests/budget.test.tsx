import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, HistoryMatches } from "@/lib/api";

import {
  exampleHistory,
  FakeProgram,
  newFile,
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

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [CHECKING];
  program.session.files = [
    { ...newFile("file-1", "october.csv"), account_id: "id-1" },
  ];
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

async function openExport(name = "Mein Büdget.csv") {
  await userEvent.upload(
    await screen.findByLabelText("Export of your budget"),
    new File(["invented"], name, { type: "text/csv" }),
  );
}

/** Starts with an export that the program has open already. */
async function openPageWith(changes: Partial<HistoryMatches> = {}) {
  program.session.history_name = "budget.csv";
  program.history.matches = program.history.matches.map((one) => ({
    ...one,
    ...changes,
  }));
  openPage(program, "#/budget");
  return within(await screen.findByRole("region", { name: "Checking" }));
}

function cells(row: HTMLElement) {
  return within(row)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
}

describe("opening", () => {
  test("is reached from the Start page, and the bytes are sent as they are", async () => {
    openPage(program);
    await userEvent.click(
      await screen.findByRole("link", { name: "Learn from a budget" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Learn from a budget" }),
    ).toHaveFocus();
    expect(document.title).toContain("Learn from a budget");

    button("Open the export").focus();
    await openExport();

    const title = await screen.findByRole("heading", {
      name: "Mein Büdget.csv",
    });
    expect(program.uploads).toEqual([
      {
        name: "Mein%20B%C3%BCdget.csv",
        type: "text/csv",
        body: expect.any(File) as File,
      },
    ]);
    // The button is gone. Keyboard users continue at what it opened.
    await waitFor(() => {
      expect(title).toHaveFocus();
    });
    expect(
      screen.queryByRole("button", { name: "Open the export" }),
    ).toBeNull();
  });

  test.each([
    ["HISTORY_ALREADY_OPEN", /opened in another tab/],
    ["NOT_UTF8", /Export it again as CSV in UTF-8/],
    ["NOT_A_TEXT_FILE", /not a CSV file/],
    ["TOO_MANY_ROWS", /50,000 rows/],
    ["EMPTY_FILE", /is empty/],
  ])("says why a file is refused: %s", async (code, text) => {
    program.onOpenHistory = () => refuse(422, code);
    openPage(program, "#/budget");

    await openExport("other.csv");

    const message = await screen.findByText(text);
    expect(message).toHaveRole("alert");
    expect(message).toHaveTextContent("other.csv:");
    expect(button("Open the export")).toBeEnabled();
  });

  test("a file that the browser cannot read is not sent", async () => {
    openPage(program, "#/budget");
    const file = new File(["invented"], "gone.csv");
    file.slice = () => {
      throw new DOMException("", "NotReadableError");
    };

    await userEvent.upload(
      await screen.findByLabelText("Export of your budget"),
      file,
    );

    expect(await screen.findByText(/browser cannot read/)).toBeVisible();
    expect(program.uploads).toEqual([]);
  });
});

describe("without a layout", () => {
  const TWO = [
    { key: "first", name: "First Budget" },
    { key: "second", name: "Second Budget" },
  ];

  beforeEach(() => {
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

  test("the export stays open, and the page says why it shows nothing", async () => {
    openPage(program, "#/budget");

    await screen.findByText(/does not know the columns of this file/);
    expect(screen.queryByText("Period")).toBeNull();
    expect(screen.queryByRole("link", { name: /payees|past/ })).toBeNull();
    expect(
      screen.getByRole("link", { name: "Describe this export" }),
    ).toHaveAttribute("href", "#/budget/layout");
    expect((await axe.run(document.body)).violations).toEqual([]);

    await userEvent.click(button("Close other.csv"));
    expect(
      await screen.findByRole("button", { name: "Open the export" }),
    ).toBeVisible();
  });

  test("the user chooses if several fit", async () => {
    program.history.layout_choices = TWO;
    openPage(program, "#/budget");

    const choice = await screen.findByRole("combobox", { name: "Layout" });
    expect(choice).toHaveAccessibleDescription(/Several layouts fit/);
    await userEvent.selectOptions(choice, "Second Budget");

    expect(await screen.findByText("Period")).toBeVisible();
    expect(screen.getByText("Second Budget")).toBeVisible();
  });

  test("a choice in an old state is refused with the reason", async () => {
    program.history.layout_choices = TWO;
    openPage(program, "#/budget");
    const choice = await screen.findByRole("combobox", { name: "Layout" });
    program.session = { ...program.session, revision: 9 };

    await userEvent.selectOptions(choice, "First Budget");
    expect(await screen.findByText(/changed in another tab/)).toBeVisible();

    // The page has the new state now.
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Layout" }),
      "First Budget",
    );
    expect(await screen.findByText("First Budget")).toBeVisible();
  });

  test.each(["categories", "payees", "replay"])(
    "the page %s says so too",
    async (name) => {
      openPage(program, `#/budget/${name}`);

      expect(await screen.findByText(/because it has no layout/)).toBeVisible();
      expect(screen.queryByText(/The program may have stopped/)).toBeNull();
    },
  );
});

describe("what matches", () => {
  test("the counts are shown for the file and for each account", async () => {
    const account = await openPageWith({
      matched: 34,
      rows_not_matched: 3,
      entries_not_matched: 4,
      rows_not_clear: 5,
      entries_not_clear: 6,
      rows_outside: 7,
      entries_outside: 1200,
    });

    const file = screen.getByRole("region", { name: "budget.csv" });
    expect(file).toHaveTextContent("Entries1,234");
    expect(file).toHaveTextContent("2026-10-02 to 2026-11-09");
    expect(file).toHaveTextContent(
      "1 transfer and 2 entries with several categories",
    );
    const rows = account.getAllByRole("row").slice(1, 5);
    expect(rows.map(cells)).toEqual([
      ["34", "34"],
      ["3", "4"],
      ["5", "6"],
      ["7", "1,200"],
    ]);
    expect(account.queryByText(/Everything/)).toBeNull();
  });

  test("says when everything matches, and lists nothing then", async () => {
    const account = await openPageWith();

    expect(account.getByText(/Everything on the days/)).toBeVisible();
    expect(account.queryByRole("group")).toBeNull();
  });

  test("the lists are closed at first and say how many are missing", async () => {
    const account = await openPageWith({
      rows_not_matched: 250,
      rows: [
        {
          date: "2026-10-05",
          amount: "-1234.50",
          original_text: "SAMPLE CAFE",
        },
      ],
      entries_not_matched: 2,
      entries: [
        {
          line: 7,
          date: "2026-10-06",
          amount: "-5.00",
          kind: "ordinary",
          payee: null,
          category: null,
        },
        {
          line: 8,
          date: "2026-10-07",
          amount: "-6.00",
          kind: "split",
          payee: "Example Store",
          category: null,
        },
      ],
    });

    const text = account.getByText("SAMPLE CAFE");
    expect(text).not.toBeVisible();
    await userEvent.click(account.getByText("250 bank rows without a match"));
    expect(text).toBeVisible();
    expect(account.getByText("-1,234.50 CAD")).toBeVisible();
    expect(account.getByText("The first 1 of 250 are shown.")).toBeVisible();

    await userEvent.click(
      account.getByText("2 budget entries without a match"),
    );
    expect(account.getByText("No payee")).toBeVisible();
    expect(account.getByText("No category. Line 7")).toBeVisible();
    expect(account.getByText("Several categories. Line 8")).toBeVisible();
    expect(account.queryByText(/of 2 are shown/)).toBeNull();
  });

  test("what is not clear is shown in groups", async () => {
    const entry = {
      line: 3,
      date: "2026-10-05",
      amount: "-2.00",
      kind: "ordinary",
      category: "Food",
    } as const;
    const row = { date: "2026-10-05", amount: "-2.00" };
    const account = await openPageWith({
      rows_not_clear: 2,
      entries_not_clear: 2,
      not_clear: [
        {
          rows: [
            { ...row, original_text: "SAMPLE CAFE" },
            { ...row, original_text: "EXAMPLE STORE" },
          ],
          entries: [
            { ...entry, payee: "Sample Café" },
            { ...entry, line: 4, payee: "Example Store" },
          ],
        },
      ],
    });

    await userEvent.click(
      account.getByText("2 bank rows and 2 budget entries that are not clear"),
    );

    const group = within(account.getByRole("listitem"));
    expect(group.getByRole("table", { name: "Bank rows" })).toHaveTextContent(
      /SAMPLE CAFE.*EXAMPLE STORE/,
    );
    expect(
      group.getByRole("table", { name: "Budget entries" }),
    ).toHaveTextContent(/Sample Café.*Example Store/);
    expect(account.queryByText(/The first/)).toBeNull();
  });

  test("names the accounts that were not found, with the way to them", async () => {
    program.history.accounts = [
      { name: "Checking", account_id: "id-1", rows: 4 },
      { name: "Old Savings", account_id: null, rows: 1 },
    ];
    await openPageWith();

    expect(screen.getByText("Old Savings (1 line)")).toBeVisible();
    expect(screen.queryByText("Checking (4 lines)")).toBeNull();
    const main = within(screen.getByRole("main"));
    expect(main.getByRole("link", { name: "Accounts" })).toHaveAttribute(
      "href",
      "#/accounts",
    );
  });

  test("lists the invalid lines, at most 100", async () => {
    program.history.invalid = Array.from({ length: 101 }, (_, index) => ({
      line: index + 2,
      problem: index === 0 ? "no_account" : "not_a_date",
      column: index === 0 ? null : "Date",
    }));
    await openPageWith();

    expect(screen.getByText("Line 2: It names no account.")).toBeVisible();
    expect(
      screen.getByText("Line 3: The date cannot be read. Column: Date."),
    ).toBeVisible();
    expect(screen.queryByText(/Line 102:/)).toBeNull();
    expect(screen.getByText("and 1 more line")).toBeVisible();
  });

  test("says which bank files are not compared", async () => {
    program.session.files.push(newFile("file-2", "november.csv"));
    program.history.files_not_counted = 1;
    await openPageWith();

    expect(screen.getByText(/1 bank file is not compared/)).toBeVisible();
  });

  test("without bank files, it says so instead of showing empty counts", async () => {
    program.session.files = [];
    program.session.history_name = "budget.csv";
    openPage(program, "#/budget");

    expect(await screen.findByText(/nothing to compare/)).toBeVisible();
    expect(screen.queryByRole("table")).toBeNull();
  });

  test("an account that was renamed is found when the page opens again", async () => {
    program.history.accounts = [
      { name: "Old Savings", account_id: null, rows: 1 },
    ];
    await openPageWith();
    expect(screen.getByText("Old Savings (1 line)")).toBeVisible();

    window.location.hash = "#/accounts";
    await screen.findByRole("heading", { name: "Accounts", level: 1 });
    program.history = exampleHistory();
    window.location.hash = "#/budget";

    await screen.findByRole("region", { name: "Checking" });
    expect(screen.queryByText("Old Savings (1 line)")).toBeNull();
  });

  test("axe-core finds no problem", async () => {
    program.history.accounts.push({
      name: "Old Savings",
      account_id: null,
      rows: 1,
    });
    program.history.invalid = [
      { line: 2, problem: "no_account", column: null },
    ];
    await openPageWith({
      rows_not_matched: 1,
      rows: [{ date: "2026-10-05", amount: "-1.50", original_text: "CAFE" }],
    });
    for (const one of document.querySelectorAll("details")) one.open = true;

    const { violations } = await axe.run(document, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  });
});

describe("closing", () => {
  test("Close leaves the bank files open", async () => {
    await openPageWith();
    button("Close budget.csv").focus();

    await userEvent.keyboard("{Enter}");

    await waitFor(() => {
      expect(button("Open the export")).toHaveFocus();
    });
    expect(program.session.files).toHaveLength(1);
    expect(program.session.history_name).toBeNull();
  });

  test("asks first if choices for category names would be lost", async () => {
    program.history.category_names = 55;
    program.history.category_names_decided = 1;
    await openPageWith();
    expect(screen.getByText("1 of 55 category names decided.")).toBeVisible();

    await userEvent.click(button("Close budget.csv"));
    const dialog = await screen.findByRole("alertdialog", {
      name: "Close the export?",
    });
    expect(dialog).toHaveTextContent("choices for 1 category name are lost");
    await userEvent.click(button("Cancel"));
    expect(program.session.history_name).toBe("budget.csv");

    await userEvent.click(button("Close budget.csv"));
    await screen.findByRole("alertdialog");
    // Another tab decides more in the meantime. The user did not agree to lose that.
    program.somethingChanged();
    const asks = () =>
      program.fetch.mock.calls.filter(([path]) => path === "/api/v1/session")
        .length;
    const before = asks();
    window.dispatchEvent(new Event("visibilitychange"));
    await waitFor(() => {
      expect(asks()).toBeGreaterThan(before);
    });
    await userEvent.click(button("Discard and close"));
    await screen.findByText(/were changed in another tab/);
    expect(program.session.history_name).toBe("budget.csv");

    await userEvent.click(button("Close budget.csv"));
    await userEvent.click(
      await screen.findByRole("button", { name: "Discard and close" }),
    );
    await waitFor(() => {
      expect(program.session.history_name).toBeNull();
    });
  });

  test("an old state is not closed, and the page says why", async () => {
    await openPageWith();
    program.somethingChanged();

    await userEvent.click(button("Close budget.csv"));

    expect(await screen.findByText(/were changed in another tab/)).toHaveRole(
      "alert",
    );
    expect(program.session.history_name).toBe("budget.csv");
  });

  test("an export that another tab closed cannot be shown", async () => {
    program.session.history_name = "budget.csv";
    const { session } = program;
    program.onReadSession = () => Promise.resolve(Response.json(session));
    program.session = { ...session, history_name: null };
    openPage(program, "#/budget");

    expect(await screen.findByText(/closed in another tab/)).toHaveRole(
      "alert",
    );
  });

  test.each([
    [1, "1 open file plus the budget export"],
    [0, "the budget export"],
  ])(
    "Finish and Quit name the export next to %i bank files",
    async (files, what) => {
      program.session.files = program.session.files.slice(0, files);
      program.session.history_name = "budget.csv";
      openPage(program);
      expect(
        await screen.findByRole("link", { name: "Go to the export" }),
      ).toHaveAttribute("href", "#/budget");
      expect(screen.getByText("The export budget.csv is open.")).toBeVisible();

      await userEvent.click(button("Quit"));
      await screen.findByRole("alertdialog", {
        name: `Discard ${what} and quit?`,
      });
      await userEvent.click(button("Cancel"));

      await userEvent.click(
        await screen.findByRole("button", { name: "Finish" }),
      );
      await screen.findByRole("alertdialog", { name: `Discard ${what}?` });
      await userEvent.click(button("Discard"));

      expect(
        await screen.findByRole("heading", { name: "Open your bank files" }),
      ).toBeVisible();
      expect(program.session.history_name).toBeNull();
      await waitFor(() => {
        expect(button("Open bank files")).toHaveFocus();
      });
    },
  );

  test("without bank files, the Start page says that only those are missing", async () => {
    program.session.files = [];
    program.session.history_name = "budget.csv";
    openPage(program);

    expect(await screen.findByText(/^Open the CSV files/)).toBeVisible();
    expect(screen.getByText("The export budget.csv is open.")).toBeVisible();
  });
});
