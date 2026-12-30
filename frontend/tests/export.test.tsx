import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import type { Account, ExportCheck, ExportToCheck } from "@/lib/api";

import {
  accountExport,
  exportCheck,
  exportedFile,
  exportTotals,
  FakeProgram,
  newFile,
  openPage,
  refuse,
  reviewRow,
  menuLink,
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
    await userEvent.click(menuLink("Export"));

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
    await userEvent.click(menuLink("Export"));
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

  test("accounts that would become one, by their names", async () => {
    await open({
      stopped_by: ["same_account"],
      same_accounts: [["id-1", "id-2"]],
    });
    const problem = screen.getByText(/would take them for one and mix/);
    // Where the rule comes from, and what helps.
    expect(problem).toHaveTextContent(
      "This comes from the profile Full Budget (QIF). It says that capitals in the names of accounts make no difference for this program.",
    );
    expect(problem.parentElement).toHaveTextContent(
      "Give one of them a clearly different name, here and in your budget program. Other capitals are not enough.",
    );
    expect(
      screen
        .getAllByRole("listitem")
        .filter((one) => problem.parentElement?.contains(one)),
    ).toHaveLength(2);
    expect(problem.parentElement).toHaveTextContent("Example main");
    expect(screen.queryByRole("button", { name: "Save the file" })).toBe(null);
  });

  test("accounts that become one although capitals count", async () => {
    program.targets = program.targets.map((one) => ({
      ...one,
      capabilities: { ...one.capabilities, account_names: "exact" },
    }));
    await open({
      stopped_by: ["same_account"],
      same_accounts: [["id-1", "id-2"]],
    });

    expect(screen.getByText(/Give one of them/)).toBeVisible();
    expect(screen.queryByText(/capitals/)).toBeNull();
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

describe("what is different in the file", () => {
  const changedName = (
    kind: "account" | "payee" | "category",
    name: string,
    written: string,
    below = 0,
  ) => ({ kind, name, written, below });

  test("names each one, what it leads to and what to do", async () => {
    await open({
      changed_names: [
        changedName("account", "=Main", "'=Main"),
        changedName("payee", "@Home", "'@Home"),
        changedName("payee", "+Fun", "'+Fun"),
        changedName("category", "Food/Drinks", "Food-Drinks", 2),
      ],
    });
    const changed = region("What is different in the file");
    for (const text of [
      "=Main becomes '=Main.Your budget program may add this as a new account. Rename it here and there to avoid that.",
      "@Home becomes '@Home.+Fun becomes '+Fun.Your budget program may add these as new payees. Rename them here and there",
      "Food/Drinks becomes Food-Drinks, also for 2 categories below it.Your budget program may add this as a new category.",
    ])
      expect(changed).toHaveTextContent(text);
    expect(changed).not.toHaveTextContent("text of your bank");
    // It stops nothing.
    expect(screen.getByRole("button", { name: "Save the file" })).toBeVisible();
  });

  test("only counts the notes", async () => {
    await open({ changed_notes: 2 });
    expect(region("What is different in the file")).toHaveTextContent(
      /^What is different in the file2 notes are not exactly the text of your bank/,
    );
  });

  test("says nothing if everything is the same", async () => {
    await open();
    expect(
      screen.queryByRole("region", { name: "What is different in the file" }),
    ).toBe(null);
  });
});

/** Returns an answer that comes when the test says so. */
function later<Value>() {
  let answer: ((value: Value) => void) | undefined;
  const promise = new Promise<Value>((resolve) => {
    answer = resolve;
  });
  return [promise, (value: Value) => answer?.(value)] as const;
}

describe("saving the file", () => {
  const saved: { name: string; content: Blob | undefined }[] = [];
  let contents: Map<string, Blob>;

  beforeEach(() => {
    saved.length = 0;
    contents = new Map();
    // The test browser has no downloads.
    URL.createObjectURL = vi.fn((content: Blob) => {
      const address = `blob:example-${String(contents.size)}`;
      contents.set(address, content);
      return address;
    });
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push({ name: this.download, content: contents.get(this.href) });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  const button = () => screen.getByRole("button", { name: "Save the file" });

  test("saves what the check described, and says what to compare", async () => {
    program.onSave = () => exportedFile(2, 1234);
    await open({ revision: 7 });
    await userEvent.click(button());

    const file = await screen.findByText("example.qif");
    expect(program.saves).toEqual([
      { wanted: { ...lastWanted(), target_revision: null }, revision: '"7"' },
    ]);
    expect(saved.map((one) => one.name)).toEqual(["example.qif"]);
    expect(await saved[0]?.content?.text()).toBe("EXAMPLE CONTENT");
    const answer = file.closest("[role=status]");
    expect(answer).toHaveTextContent(
      "Compare after the import: the file has 1,234 entries, and 2 of them are transfers between your accounts.",
    );
    expect(answer).toHaveTextContent("Delete the file after the import.");
  });

  test("does not speak of transfers if there are none", async () => {
    await open();
    await userEvent.click(button());
    expect(await screen.findByText(/Compare after/)).toHaveTextContent(
      "the file has 3 entries.",
    );
  });

  test("sends the agreement to leave out rows", async () => {
    await open(untilAgreed);
    expect(screen.queryByRole("button", { name: "Save the file" })).toBe(null);
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Export without these 3 rows" }),
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "Save the file" }),
    );
    await screen.findByText("example.qif");
    expect(program.saves[0]?.wanted.leave_out_undecided).toBe(true);
  });

  test.each([
    [412, "OLD_REVISION"],
    [409, "EXPORT_STOPPED"],
    [404, "NOT_FOUND"],
  ] as const)(
    "after a change (%i), checks again and does not save by itself",
    async (status, code) => {
      await open({ revision: 7 });
      program.onSave = () => refuse(status, code);
      program.onExport = () => exportCheck({ revision: 8, entries: 5 });
      await userEvent.click(button());

      expect(await screen.findByText(/Something has changed/)).toBeVisible();
      await waitFor(() => {
        expect(region("What would be written")).toHaveTextContent("5 entries");
      });
      expect(program.saves).toHaveLength(1);
      expect(saved).toEqual([]);

      program.onSave = () => exportedFile();
      await userEvent.click(button());
      await screen.findByText("example.qif");
      expect(program.saves[1]?.revision).toBe('"8"');
      expect(screen.queryByText(/Something has changed/)).toBe(null);
    },
  );

  test("after a change of its profile in another tab, checks again with the new one", async () => {
    await open({ target_revision: 1 });
    program.onSave = () => refuse(412, "OLD_REVISION");
    program.onExport = () => exportCheck({ target_revision: 2, entries: 5 });
    program.targets = program.targets.map((one) => ({
      ...one,
      program: `New ${one.program}`,
    }));
    await userEvent.click(button());

    await screen.findByText(/Something has changed/);
    await waitFor(() => {
      expect(region("What would be written")).toHaveTextContent("5 entries");
    });
    expect(
      screen.getByRole("option", { name: "New Full Budget (QIF)" }),
    ).toBeVisible();
    expect(saved).toEqual([]);

    program.onSave = () => exportedFile();
    await userEvent.click(button());
    await screen.findByText("example.qif");
    expect(program.saves.map((one) => one.wanted.target_revision)).toEqual([
      1, 2,
    ]);
  });

  test("after its profile was switched off in another tab, asks for another one", async () => {
    await open({ target_revision: 1 });
    program.onSave = () => refuse(404, "NOT_FOUND");
    program.targetsOff = ["full-qif"];
    await userEvent.click(button());

    expect(await screen.findByText(/was switched off/)).toBeVisible();
    expect(screen.queryByRole("option", { name: /Full Budget/ })).toBe(null);
    expect(
      screen.getByText(/^Choose your budget program to see/),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Save the file" })).toBe(null);
    expect(saved).toEqual([]);
  });

  test("says it if the program does not answer", async () => {
    await open();
    const asked = program.exports.length;
    program.onSave = () => refuse(500, "UNEXPECTED_ERROR");
    await userEvent.click(button());
    expect(await screen.findByText(/^No file was saved/)).toBeVisible();
    expect(saved).toEqual([]);
    expect(program.exports.length).toBe(asked);
    // This was about the choices before.
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Example dollars" }),
    );
    expect(screen.queryByText(/^No file was saved/)).toBe(null);
  });

  test("does not save an answer without a name or counts", async () => {
    await open();
    program.onSave = () => new Response("EXAMPLE");
    await userEvent.click(button());
    expect(await screen.findByText(/^No file was saved/)).toBeVisible();
    // Without a file there is nothing to import.
    expect(screen.queryByRole("region", { name: /^Import into/ })).toBe(null);
    expect(saved).toEqual([]);
  });

  test("saves only once if the button is pressed twice", async () => {
    await open();
    const [promise, answer] = later<Response>();
    program.onSave = () => promise;
    await userEvent.dblClick(button());
    expect(screen.getByText("Writing the file …")).toBeVisible();
    act(() => {
      answer(exportedFile());
    });
    await screen.findByText("example.qif");
    expect(program.saves).toHaveLength(1);
  });

  test("does not save with the check for other choices", async () => {
    await open();
    const [promise, answer] = later<ExportCheck>();
    program.onExport = () => promise;
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Example dollars" }),
    );
    expect(button()).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(button());
    expect(program.saves).toEqual([]);
    act(() => {
      answer(exportCheck({ revision: 9 }));
    });
    await waitFor(() => {
      expect(button()).toHaveAttribute("aria-disabled", "false");
    });
  });

  test("asks for the accounts first, only where the file could add them", async () => {
    await open();
    const sentence = /^Create your accounts in your budget program first/;
    expect(screen.getByText(sentence)).toHaveTextContent(
      "New ones would be added as bank accounts.",
    );
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Budget program" }),
      "simple-csv",
    );
    await waitFor(() => {
      expect(screen.queryByText(sentence)).toBe(null);
    });
    await waitFor(() => {
      expect(button()).toHaveAttribute("aria-disabled", "false");
    });
    await userEvent.click(button());
    // What the profile says about its file.
    expect(await screen.findByText("An example hint.")).toBeVisible();
  });

  test("shows the import steps in their order, only after saving", async () => {
    await open();
    const name = "Import into Full Budget (QIF)";
    expect(screen.queryByRole("region", { name })).toBe(null);
    await userEvent.click(button());
    const steps = await screen.findByRole("region", { name });
    const [first, second] = within(steps).getAllByRole("list");
    expect(first?.tagName).toBe("OL");
    expect(first).toHaveTextContent(/^Copy the example.Import the example.$/);
    expect(second).toHaveTextContent("An example surprise.");
    // Long, so it is not read out with the message.
    expect(steps.closest("[role=status]")).toBe(null);

    // They belong to the saved file, not to what is chosen later.
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Budget program" }),
      "simple-csv",
    );
    expect(screen.getByRole("region", { name })).toBeVisible();
  });

  test.each([
    [
      "Simple Budget",
      "This profile was copied from Simple Budget (QIF), and its import steps haven't been checked yet.",
    ],
    [null, "The import steps of this profile haven't been checked yet."],
  ])(
    "says above the steps that they are not checked yet (copied from %s)",
    async (copied_from, text) => {
      const own = (steps_to_check: boolean) => {
        program.targets = program.targets.map((one) => ({
          ...one,
          is_builtin: false,
          copied_from,
          steps_to_check,
        }));
      };
      own(true);
      await open();
      // It does not keep the user from saving.
      await userEvent.click(button());
      const link = await screen.findByRole("link", { name: /^Check them/ });
      expect(link.closest("p")).toHaveTextContent(text);
      expect(link).toHaveAttribute(
        "href",
        "#/settings/budget-programs/full-qif/change",
      );
      // This page would forget the saved file.
      expect(link).toHaveAttribute("target", "_blank");

      // The user says in the other tab that they are right, and comes back.
      own(false);
      act(() => {
        window.dispatchEvent(new Event("visibilitychange"));
      });
      await waitFor(() => {
        expect(screen.queryByText(/haven't been checked/)).toBeNull();
      });
      expect(
        screen.getByRole("region", { name: /^Import into/ }),
      ).toBeVisible();
    },
  );

  test("shows no steps if the profile has none", async () => {
    await open();
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Budget program" }),
      "simple-csv",
    );
    await waitFor(() => {
      expect(button()).toHaveAttribute("aria-disabled", "false");
    });
    await userEvent.click(button());
    await screen.findByText("An example hint.");
    expect(screen.queryByRole("region", { name: /^Import into/ })).toBe(null);
  });

  const COMPARED =
    "Compared with the open budget export (layout “Example Budget”).";

  test("names the accounts that the open budget does not have", async () => {
    await open({
      accounts_not_in_budget: {
        layout_name: "Example Budget",
        accounts: [
          { written: "Example Savings", similar: null },
          { written: "Example Card", similar: "example card" },
        ],
      },
    });
    const save = region("Save the file");
    expect(save).toHaveTextContent("does not have these accounts");
    expect(
      within(save)
        .getAllByRole("listitem")
        .map((one) => one.textContent),
    ).toEqual([
      "Example Savings",
      "Example Card is called example card there. Give it the same name here and there.",
    ]);
    expect(save).toHaveTextContent("New ones would be added as bank accounts.");
    expect(save).toHaveTextContent(COMPARED);
    // It only warns.
    expect(button()).toHaveAttribute("aria-disabled", "false");
  });

  test("says that every account is there", async () => {
    await open({
      accounts_not_in_budget: { layout_name: "Example Budget", accounts: [] },
    });
    expect(region("Save the file")).toHaveTextContent(
      `Every account in this file is also in your budget. ${COMPARED}`,
    );
    expect(screen.queryByText(/^Create your accounts/)).toBe(null);
  });

  test("says what the program does without a category", async () => {
    await open({ without_category: { rows: 2, row_ids: ["1", "2"] } });
    expect(screen.getByText(/written without a category/).textContent).toBe(
      "2 rows are written without a category. It uses Unknown.",
    );
  });

  test("shows a hint only as plain text, never as HTML or a link", async () => {
    const hint =
      'See <a href="https://example.com">this</a> https://example.com';
    const hints = {
      without_category: hint,
      saved_file: hint,
      import_steps: [hint],
      import_notes: [hint],
    };
    program.targets = program.targets.map((one) => ({ ...one, hints }));
    await open({ without_category: { rows: 2, row_ids: ["1", "2"] } });
    await userEvent.click(button());
    await screen.findByText("example.qif");

    expect(screen.getAllByText(hint)).toHaveLength(3);
    expect(screen.getByText(/written without a category/)).toHaveTextContent(
      hint,
    );
    expect(document.querySelector('a[href*="example.com"]')).toBe(null);
  });

  test("has no known problem with accessibility after saving", async () => {
    await open({ changed_notes: 1 });
    await userEvent.click(button());
    await screen.findByText("example.qif");
    const { violations } = await axe.run(document.body, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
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
    await userEvent.click(menuLink("Export"));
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

describe("own profiles", () => {
  test("a budget program that is switched off cannot be chosen", async () => {
    program.targetsOff = ["simple-csv"];
    await open();
    const names = within(
      screen.getByRole("combobox", { name: "Budget program" }),
    )
      .getAllByRole("option")
      .map((one) => one.textContent);
    expect(names).toEqual(["Choose", "Full Budget (QIF)"]);
  });

  /** Makes both programs the user's own, or not. */
  function areBuiltIn(is_builtin: boolean) {
    program.targets = program.targets.map((one) => ({ ...one, is_builtin }));
  }

  /** Saves the file, and returns all that the page says in its hints. */
  async function hintsOf(target: "full-qif" | "simple-csv") {
    URL.createObjectURL = () => "blob:example";
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined);
    await open({ without_category: { rows: 2, row_ids: ["1", "2"] } }, target);
    await userEvent.click(
      screen.getByRole("button", { name: "Save the file" }),
    );
    await screen.findByText("example.qif");
    click.mockRestore();
  }

  test("say where a hint comes from", async () => {
    areBuiltIn(false);
    await hintsOf("full-qif");
    expect(screen.getByText(/written without a category/).textContent).toBe(
      "2 rows are written without a category. Note from this profile: It uses Unknown.",
    );
    const steps = region("Import into Full Budget (QIF)");
    expect(steps).toHaveTextContent(
      "These steps come from the profile Full Budget.",
    );
    expect(
      within(steps).getByRole("heading", { name: "Notes from this profile" }),
    ).toBeVisible();
    expect(steps).not.toHaveTextContent("Good to know");
  });

  test("name the profile of notes without steps", async () => {
    areBuiltIn(false);
    program.targets = program.targets.map((one) => ({
      ...one,
      hints: { ...one.hints, import_steps: [] },
    }));
    await hintsOf("full-qif");
    expect(
      screen.getByText("These notes come from the profile Full Budget."),
    ).toBeVisible();
  });

  test("show every text of the profile only as plain text", async () => {
    const text = 'Open <a href="https://example.com">this</a>';
    program.targets = program.targets.map((one) => ({
      ...one,
      is_builtin: false,
      program: text,
      hints: {
        without_category: text,
        saved_file: text,
        import_steps: [text],
        import_notes: [text],
      },
    }));
    await hintsOf("full-qif");
    const steps = region(`Import into ${text} (QIF)`);
    expect(steps).toHaveTextContent(
      `These steps come from the profile ${text}.`,
    );
    expect(
      within(steps)
        .getAllByRole("listitem")
        .map((one) => one.textContent),
    ).toEqual([text, text]);
    expect(within(steps).queryByRole("link")).toBe(null);
    expect(document.querySelector('a[href*="example.com"]')).toBe(null);
  });

  test("say where the hint about the file comes from", async () => {
    areBuiltIn(false);
    await hintsOf("simple-csv");
    expect(
      screen.getByText("Note from this profile: An example hint."),
    ).toBeVisible();
  });

  test("a hint that comes with the program is shown as it is", async () => {
    await hintsOf("full-qif");
    expect(screen.queryByText(/this profile/)).toBe(null);
    expect(screen.getByRole("heading", { name: "Good to know" })).toBeVisible();
  });
});

describe("the preferred budget program", () => {
  const choice = () =>
    screen.findByRole("combobox", { name: "Budget program" });
  const box = () =>
    screen.getByRole("checkbox", { name: "Start with this one next time" });
  const noBox = () => {
    expect(
      screen.queryByRole("checkbox", { name: "Start with this one next time" }),
    ).toBe(null);
  };

  test("is chosen when the page opens, and checked at once", async () => {
    program.saved.preferred_target = "simple-csv";
    openPage(program, "#/export");
    expect(await choice()).toHaveValue("simple-csv");
    await screen.findByRole("heading", { name: /^The export is/ });
    expect(box()).toBeChecked();
    expect(program.exports.map((one) => one.target_profile)).toEqual([
      "simple-csv",
    ]);
    expect(program.changes).toEqual([]);
  });

  test("is saved only if the user ticks it", async () => {
    await open();
    expect(program.changes).toEqual([]);
    expect(box()).not.toBeChecked();

    await userEvent.click(box());

    expect(box()).toBeChecked();
    await waitFor(() => {
      expect(program.saved.preferred_target).toBe("full-qif");
    });
    expect(program.changes).toEqual([
      { change: { preferred_target: "full-qif" }, revision: '"1"' },
    ]);
  });

  test("is ticked at once, before the program has answered", async () => {
    await open();
    program.onChange = () => new Promise(() => undefined);
    await userEvent.click(box());
    expect(box()).toBeChecked();
    expect(program.saved.preferred_target).toBe(null);
  });

  test("another one takes its place, and the page says which one it was", async () => {
    program.saved.preferred_target = "simple-csv";
    await open();
    expect(await choice()).toHaveValue("full-qif");
    expect(box()).not.toBeChecked();
    expect(box()).toHaveAccessibleDescription(
      "At the moment, this page starts with Simple Budget (CSV).",
    );
    // Choosing another one for this export does not change what is saved.
    expect(program.changes).toEqual([]);

    await userEvent.click(box());

    await waitFor(() => {
      expect(program.saved.preferred_target).toBe("full-qif");
    });
    expect(box()).not.toHaveAccessibleDescription(/At the moment/);
  });

  test("taking it back keeps the budget program of this export", async () => {
    program.saved.preferred_target = "full-qif";
    openPage(program, "#/export");
    await choice();

    await userEvent.click(box());

    await waitFor(() => {
      expect(program.saved.preferred_target).toBe(null);
    });
    expect(box()).not.toBeChecked();
    expect(await choice()).toHaveValue("full-qif");
  });

  test("does not replace a choice after a visit to another page", async () => {
    program.saved.preferred_target = "simple-csv";
    openPage(program, "#/export");
    for (const chosen of ["full-qif", ""]) {
      await userEvent.selectOptions(await choice(), chosen);
      await userEvent.click(screen.getByRole("link", { name: "Accounts" }));
      await screen.findByRole("heading", { name: "Accounts", level: 1 });
      await userEvent.click(menuLink("Export"));
      expect(await choice()).toHaveValue(chosen);
    }
  });

  test("the page asks again if it is switched off", async () => {
    program.saved.preferred_target = "simple-csv";
    program.targetsOff = ["simple-csv"];
    openPage(program, "#/export");
    expect(await choice()).toHaveValue("");
    expect(screen.getByText(/^Choose your budget program to/)).toBeVisible();
    noBox();
    expect(program.exports).toEqual([]);
    // As if none were preferred: nothing looks like an error.
    for (const alert of screen.queryAllByRole("alert"))
      expect(alert).toBeEmptyDOMElement();

    await userEvent.selectOptions(await choice(), "full-qif");
    expect(box()).not.toHaveAccessibleDescription(/Simple Budget/);
  });

  test("says it if the choice was not saved, until something else is chosen", async () => {
    await open();
    program.onChange = () => Promise.resolve(refuse(412, "OLD_REVISION"));
    await userEvent.click(box());
    expect(
      await screen.findByText(/^Your choice was not saved.* Choose again\.$/),
    ).toBeVisible();
    expect(box()).not.toBeChecked();

    await userEvent.selectOptions(await choice(), "simple-csv");
    expect(screen.queryByText(/was not saved/)).toBe(null);
  });

  test("asks again if it was switched off in another tab before it was saved", async () => {
    await open();
    program.onChange = () => Promise.resolve(refuse(404, "NOT_FOUND"));
    program.targetsOff = ["full-qif"];
    await userEvent.click(box());
    expect(
      await screen.findByText(/was switched off in another tab\.$/),
    ).toBeVisible();
    await waitFor(noBox);
    expect(await choice()).toHaveValue("");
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
