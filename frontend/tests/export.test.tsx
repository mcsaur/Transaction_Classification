import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, ExportCheck, ExportToCheck } from "@/lib/api";

import {
  accountExport,
  exportCheck,
  exportTotals,
  FakeProgram,
  newFile,
  openPage,
  refuse,
  reviewRow,
} from "./program";

function account(id: string, name: string, currency_code: "CAD" | "USD") {
  return {
    id,
    reference_key: `example-${id}`,
    name,
    institution: "Example Bank",
    currency_code,
    changeover_date: null,
    is_imported: true,
    is_active: true,
    revision: 1,
  } satisfies Account;
}

const NO_TOTALS = {
  currency_code: "CAD",
  transactions: 0,
  money_in: "0.00",
  money_out: "0.00",
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [
    account("id-1", "Example main", "CAD"),
    account("id-2", "Example dollars", "USD"),
  ];
  program.session.files = [
    { ...newFile("file-1", "october.csv"), account_id: "id-1" },
    { ...newFile("file-2", "dollars.csv"), account_id: "id-2" },
  ];
  program.session.accounts = ["id-1", "id-2"].map((account_id) => ({
    account_id,
    totals: NO_TOTALS,
  }));
});

/** Opens the page and chooses a program that keeps everything. */
async function open(
  changes: Partial<ExportCheck> | FakeProgram["onExport"] = {},
  target = "full-qif",
) {
  program.onExport =
    typeof changes === "function" ? changes : () => exportCheck(changes);
  openPage(program, "#/export");
  await userEvent.selectOptions(
    await screen.findByRole("combobox", { name: "Budget program" }),
    target,
  );
  await screen.findByRole("heading", { name: /^The export is/ });
}

function region(name: string | RegExp) {
  return screen.getByRole("region", { name });
}

function lastWanted(): ExportToCheck | undefined {
  return program.exports.at(-1);
}

const UNDECIDED: Partial<ExportCheck> = {
  stopped_by: ["undecided"],
  accounts: [
    accountExport("id-1", { undecided: exportTotals(2, "-1007.00") }),
    accountExport("id-2", { undecided: exportTotals(1, "20.00", "USD") }),
  ],
  undecided: [
    { reason: "needs_review", rows: 2, row_ids: ["1", "2"] },
    { reason: "marked_unknown", rows: 1, row_ids: ["3"] },
  ],
};

/** Plays rows that are undecided until the user agrees to leave them out. */
function untilAgreed({ leave_out_undecided }: ExportToCheck) {
  return exportCheck({
    ...UNDECIDED,
    stopped_by: leave_out_undecided ? [] : ["undecided"],
  });
}

describe("the choices", () => {
  test("needs open files", async () => {
    program.session.files = [];
    openPage(program, "#/export");
    expect(await screen.findByText(/nothing to export/)).toBeVisible();
    expect(program.exports).toEqual([]);
  });

  test("asks for the program first, those that keep the most at the top", async () => {
    openPage(program, "#/export");
    const choice = await screen.findByRole("combobox", {
      name: "Budget program",
    });
    expect(
      within(choice)
        .getAllByRole("option")
        .map((one) => one.textContent),
    ).toEqual(["Choose", "Full Budget (QIF)", "Simple Budget (CSV)"]);
    expect(screen.getByText(/Choose your budget program to/)).toBeVisible();
    expect(program.exports).toEqual([]);
  });

  test("starts with all accounts and days", async () => {
    await open();
    expect(program.exports).toEqual([
      {
        target_profile: "full-qif",
        account_ids: ["id-1", "id-2"],
        leave_out_undecided: false,
      },
    ]);
  });

  test("checks only the chosen accounts and days", async () => {
    await open();
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Example dollars" }),
    );
    await userEvent.type(screen.getByLabelText("From"), "2026-10-01");
    await userEvent.type(screen.getByLabelText("To"), "2026-10-31");
    await waitFor(() => {
      expect(lastWanted()).toEqual({
        target_profile: "full-qif",
        account_ids: ["id-1"],
        from_date: "2026-10-01",
        to_date: "2026-10-31",
        leave_out_undecided: false,
      });
    });
  });

  test("does not ask without an account", async () => {
    await open();
    for (const name of ["Example main", "Example dollars"])
      await userEvent.click(screen.getByRole("checkbox", { name }));
    expect(screen.getByText("Choose at least one account.")).toBeVisible();
    expect(screen.queryByRole("heading", { name: /^The export is/ })).toBe(
      null,
    );
    expect(program.exports.every((one) => one.account_ids?.length)).toBe(true);
  });

  test("does not ask for days in the wrong order", async () => {
    await open();
    await userEvent.type(screen.getByLabelText("To"), "2026-10-01");
    await waitFor(() => {
      expect(lastWanted()?.to_date).toBe("2026-10-01");
    });
    const asked = program.exports.length;
    await userEvent.type(screen.getByLabelText("From"), "2026-10-02");
    expect(
      await screen.findByText("This day is before the first one."),
    ).toBeVisible();
    expect(screen.queryByRole("heading", { name: /^The export is/ })).toBe(
      null,
    );
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(program.exports.length).toBe(asked);
  });

  test("shows no result if the program does not answer", async () => {
    program.onExport = () => refuse(500, "UNEXPECTED_ERROR");
    openPage(program, "#/export");
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Budget program" }),
      "full-qif",
    );
    expect(await screen.findByText(/cannot be checked/)).toBeVisible();
    expect(screen.queryByRole("heading", { name: /^The export is/ })).toBe(
      null,
    );
  });

  test("shows no old result if the program stops answering", async () => {
    await open();
    program.onExport = () => refuse(500, "UNEXPECTED_ERROR");
    act(() => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
    });
    expect(await screen.findByText(/cannot be checked/)).toBeVisible();
    expect(screen.queryByRole("heading", { name: /^The export is/ })).toBe(
      null,
    );
    focusManager.setFocused(undefined);
  });

  test("are still there after a visit to another page, with a new answer", async () => {
    await open();
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Example dollars" }),
    );
    await userEvent.click(screen.getByRole("link", { name: "Settings" }));
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    const asked = program.exports.length;
    await userEvent.click(screen.getByRole("link", { name: "Export" }));

    expect(
      await screen.findByRole("combobox", { name: "Budget program" }),
    ).toHaveValue("full-qif");
    expect(
      screen.getByRole("checkbox", { name: "Example dollars" }),
    ).not.toBeChecked();
    await waitFor(() => {
      expect(program.exports.length).toBe(asked + 1);
    });
    expect(lastWanted()?.account_ids).toEqual(["id-1"]);
  });
});

describe("what is written", () => {
  test("says that the file cannot be saved yet", async () => {
    await open();
    expect(
      screen.getByRole("heading", { name: "The export is ready" }),
    ).toBeVisible();
    expect(screen.getByText(/cannot save the file yet/)).toBeVisible();
  });

  test("shows totals per account, never across currencies", async () => {
    await open({
      entries: 4,
      linked_transfers: 1,
      accounts: [
        accountExport("id-1", { written: exportTotals(3, "-1234.50") }),
        accountExport("id-2", {
          is_chosen: false,
          written: exportTotals(1, "20.00", "USD"),
        }),
      ],
    });
    const written = region("What would be written");
    expect(written).toHaveTextContent("4 entries, among them 1 transfer");
    expect(
      within(written)
        .getAllByRole("row")
        .map((row) => [...row.children].map((cell) => cell.textContent)),
    ).toEqual([
      ["Account", "Entries", "Money in", "Money out", "Total"],
      ["Example main", "3", "0.00 CAD", "-1,234.50 CAD", "-1,234.50 CAD"],
      ["Example dollars", "1", "20.00 USD", "0.00 USD", "20.00 USD"],
    ]);
    expect(written).toHaveTextContent("You did not choose Example dollars.");
  });

  test("lists what is not in the file", async () => {
    await open({
      accounts: [
        accountExport("id-1", {
          written: exportTotals(3, "-1.00"),
          left_out: exportTotals(1, "-9.00"),
          before_changeover: exportTotals(4, "-40.00"),
        }),
        accountExport("id-2"),
      ],
      not_chosen: 6,
      unread_rows: [
        { file_id: "file-1", pending: 2, invalid: 0 },
        { file_id: "file-2", pending: 0, invalid: 1 },
      ],
      waiting_transfers: {
        rows: 3,
        row_ids: ["7", "8", "9"],
        totals: [exportTotals(2, "-300.00"), exportTotals(1, "5.00", "USD")],
      },
    });
    const missing = region("What is not in the file");
    for (const text of [
      "3 rows in all open files wait for the other side of a transfer: -300.00 CAD and 5.00 USD.",
      "4 rows before the changeover date:Example main: 4 rows, -40.00 CAD",
      "1 row that you left out:Example main: 1 row, -9.00 CAD",
      "6 rows of other accounts or days.",
      "october.csv: 2 pending",
      "dollars.csv: 1 that cannot be read",
    ])
      expect(missing).toHaveTextContent(text);
    // An account without such rows is not worth a line.
    expect(missing).not.toHaveTextContent("Example dollars");
  });

  test("says nothing about rows if none is missing", async () => {
    await open();
    expect(
      screen.queryByRole("region", { name: "What is not in the file" }),
    ).toBe(null);
  });
});

describe("what stops the export", () => {
  test("undecided rows, with their total per account", async () => {
    await open(UNDECIDED);
    expect(
      screen.getByRole("heading", { name: "The export is not ready" }),
    ).toBeVisible();
    expect(screen.queryByText(/Nothing stops/)).toBe(null);
    const undecided = region("3 rows not decided");
    expect(undecided).toHaveTextContent("2 rows need review.");
    expect(undecided).toHaveTextContent(
      "1 row is marked as unknown. If you want it in your budget anyway, give it a category, for example one under Unallocated.",
    );
    expect(undecided).toHaveTextContent("Example main: 2 rows, -1,007.00 CAD");
    expect(undecided).toHaveTextContent("Example dollars: 1 row, 20.00 USD");
    expect(undecided).toHaveTextContent(
      "the balance in your budget differs from your bank by these totals",
    );
    expect(undecided).toHaveTextContent("open the same bank files again");
  });

  test("the user can export without the undecided rows", async () => {
    await open(untilAgreed);
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Export without these 3 rows" }),
    );
    expect(
      await screen.findByRole("heading", { name: "The export is ready" }),
    ).toBeVisible();
    expect(lastWanted()?.leave_out_undecided).toBe(true);
    // They are not forgotten.
    expect(region("3 rows not decided")).toHaveTextContent("-1,007.00 CAD");
  });

  test("an agreement does not count for other rows", async () => {
    await open((wanted) =>
      exportCheck({
        ...untilAgreed(wanted),
        ...(wanted.to_date && {
          undecided: [{ reason: "needs_review", rows: 3, row_ids: ["4"] }],
        }),
      }),
    );
    const name = "Export without these 3 rows";
    await userEvent.click(screen.getByRole("checkbox", { name }));
    await screen.findByRole("heading", { name: "The export is ready" });

    await userEvent.type(screen.getByLabelText("To"), "2026-10-31");

    expect(
      await screen.findByRole("heading", { name: "The export is not ready" }),
    ).toBeVisible();
    expect(screen.getByRole("checkbox", { name })).not.toBeChecked();
    expect(lastWanted()?.leave_out_undecided).toBe(false);
  });

  test("an agreement stays after a visit to another page", async () => {
    await open(untilAgreed);
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Export without these 3 rows" }),
    );
    await screen.findByRole("heading", { name: "The export is ready" });
    await userEvent.click(screen.getByRole("link", { name: "Settings" }));
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    await userEvent.click(screen.getByRole("link", { name: "Export" }));
    expect(
      await screen.findByRole("heading", { name: "The export is ready" }),
    ).toBeVisible();
  });

  test("entries with the same number, each with date, amount and payee", async () => {
    const entry = {
      account_id: "id-1",
      date: "2020-10-05",
      amount: "-12.50",
      currency_code: "CAD",
      payee: "Example Store",
    };
    await open({
      stopped_by: ["same_number"],
      same_numbers: [
        [
          { ...entry, row_ids: ["1"] },
          { ...entry, row_ids: ["2"], amount: "-8.00", payee: "Example Café" },
        ],
      ],
    });
    expect(
      screen.getByText(
        "5 October 2020, -12.50 CAD, Example Store (Example main)",
      ),
    ).toBeVisible();
    expect(
      screen.getByText(
        "5 October 2020, -8.00 CAD, Example Café (Example main)",
      ),
    ).toBeVisible();
    expect(screen.getByText(/Leave out all but one/)).toBeVisible();
  });

  test("categories that would become one, by their names", async () => {
    await open({
      stopped_by: ["same_category"],
      same_categories: [
        { written: "Example-A", names: ["Example-A", "Example/A"] },
      ],
    });
    const problem = screen.getByText(/would have the same name in the file/);
    expect(problem).toHaveTextContent("in the file, Example-A.");
    const names = screen
      .getAllByRole("listitem")
      .filter((one) => problem.parentElement?.contains(one));
    expect(names.map((one) => one.textContent)).toEqual([
      "Example-A",
      "Example/A",
    ]);
  });

  test("accounts that a transfer cannot name", async () => {
    await open({
      stopped_by: ["account_name"],
      accounts_not_writable: ["id-1"],
    });
    const problem = screen.getByText(/have a square bracket in their name/);
    expect(problem.parentElement).toHaveTextContent("Example main");
  });

  test("files without an account or a layout, by their names", async () => {
    await open({
      stopped_by: ["file_not_ready"],
      files_not_ready: ["file-2"],
    });
    const problem = screen.getByText(/^1 open file has no account/);
    expect(problem.parentElement).toHaveTextContent("dollars.csv");
  });

  test("several accounts, or nothing to write", async () => {
    await open({
      stopped_by: ["several_accounts", "nothing_to_export"],
      entries: 0,
    });
    expect(screen.getByText(/reads only one account/)).toBeVisible();
    expect(screen.getByText(/None of the rows/)).toBeVisible();
    expect(
      screen.queryByRole("region", { name: "What would be written" }),
    ).toBe(null);
  });
});

describe("the links to the rows", () => {
  beforeEach(() => {
    program.review = [
      reviewRow("1"),
      reviewRow("2"),
      reviewRow("3", { state: "marked_unknown" }),
      reviewRow("4"),
    ];
  });

  function shownRows() {
    return screen
      .queryAllByRole("checkbox", { name: /^Select EXAMPLE/ })
      .map(
        (one) => /STORE (\w+)/.exec(one.getAttribute("aria-label") ?? "")?.[1],
      );
  }

  test("show exactly these rows, until the user wants the others too", async () => {
    await open(UNDECIDED);
    await userEvent.click(
      screen.getByRole("link", { name: "Show the rows that need review" }),
    );
    await screen.findByText(/only rows from the page/);
    await waitFor(() => {
      expect(shownRows()).toEqual(["1", "2"]);
    });

    await userEvent.click(
      screen.getByRole("button", { name: "Show the other rows too" }),
    );
    await waitFor(() => {
      expect(shownRows()).toEqual(["1", "2", "4"]);
    });
    expect(screen.queryByText(/only rows from the page/)).toBe(null);
  });

  test("open the group of the rows", async () => {
    await open(UNDECIDED);
    await userEvent.click(
      screen.getByRole("link", { name: "Show the rows marked as unknown" }),
    );
    await waitFor(() => {
      expect(shownRows()).toEqual(["3"]);
    });
    expect(
      screen.getByRole("button", { name: "Marked as unknown: 1" }),
    ).toHaveAttribute("aria-pressed", "true");
  });

  test("replace a filter that was there before", async () => {
    openPage(program, "#/review");
    await userEvent.type(
      await screen.findByRole("searchbox", {
        name: "Search in texts and payees",
      }),
      "4",
    );
    program.onExport = () => exportCheck(UNDECIDED);
    await userEvent.click(screen.getByRole("link", { name: "Export" }));
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Budget program" }),
      "full-qif",
    );
    await userEvent.click(
      await screen.findByRole("link", {
        name: "Show the rows that need review",
      }),
    );
    await waitFor(() => {
      expect(shownRows()).toEqual(["1", "2"]);
    });
  });

  test("say that only the first rows are shown if there are too many", async () => {
    await open({
      ...UNDECIDED,
      undecided: [{ reason: "needs_review", rows: 201, row_ids: ["1"] }],
    });
    expect(
      screen.getByRole("link", {
        name: "Show the rows that need review (the first 200)",
      }),
    ).toBeVisible();
  });
});

describe("TGT-05: what the program loses", () => {
  test("warns about categories, transfers and duplicates", async () => {
    await open(
      { losses: ["categories", "linked_transfers", "duplicate_check"] },
      "simple-csv",
    );
    const losses = region("What to know about this budget program");
    expect(losses).toHaveTextContent("your categories are lost");
    expect(losses).toHaveTextContent("does not link transfers");
    expect(losses).toHaveTextContent("or you get them twice");
    expect(losses).toHaveTextContent("Not tested yet");
  });

  test("warns about entries that look the same, and rows without a category", async () => {
    await open({
      entries_alike: 2,
      without_category: { rows: 1, row_ids: ["1"] },
    });
    const losses = region("What to know about this budget program");
    expect(losses).toHaveTextContent("2 entries have the same account, day");
    expect(losses).toHaveTextContent("1 row is written without a category");
    expect(losses).not.toHaveTextContent("Not tested yet");
    expect(
      within(losses).getByRole("link", {
        name: "Show the rows without a category",
      }),
    ).toBeVisible();
  });

  test("says nothing about a tested program that keeps everything", async () => {
    await open();
    expect(
      screen.queryByRole("region", {
        name: "What to know about this budget program",
      }),
    ).toBe(null);
  });
});

test("axe-core finds no problem", async () => {
  await open(
    {
      ...UNDECIDED,
      stopped_by: ["undecided", "file_not_ready"],
      files_not_ready: ["file-2"],
      losses: ["categories"],
      not_chosen: 1,
    },
    "simple-csv",
  );
  const { violations } = await axe.run(document.body, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
