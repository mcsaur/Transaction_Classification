import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { Account } from "@/lib/api";
import { count, showAmount } from "@/lib/session";

import {
  FakeProgram,
  fileWithoutLayout,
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
const SAVINGS = { ...CHECKING, id: "id-2", name: "Savings" };

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [CHECKING, SAVINGS];
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

function card(name: string) {
  return within(screen.getByRole("listitem", { name }));
}

function bankFile(name: string) {
  return new File(["invented"], name, { type: "text/csv" });
}

/** Finds the message with this text. The Quit button has an empty one of its own. */
function alertWith(text: string) {
  return waitFor(() => {
    const found = screen
      .getAllByRole("alert")
      .find((one) => one.textContent.includes(text));
    if (!found) throw new Error(`No message says: ${text}`);
    return found;
  });
}

async function choose(...names: string[]) {
  await userEvent.upload(
    screen.getByLabelText("Bank files"),
    names.map(bankFile),
  );
}

/** Starts with files that the program has open already. */
async function openPageWith(...names: string[]) {
  program.session = {
    ...program.session,
    files: names.map((name) => newFile(name, name)),
  };
  openPage(program);
  await screen.findByRole("heading", { name: names[0] ?? "" });
}

/** Opens what the page does not show at once. */
async function showDetails(name: string) {
  await userEvent.click(
    await screen.findByRole("button", { name: `Details of ${name}` }),
  );
}

/** Something that another tab did. This page does not know it yet. */
function changeElsewhere(...names: string[]) {
  program.session = {
    ...program.session,
    revision: program.session.revision + 1,
    files: names.map((name) => newFile(name, name)),
  };
}

describe("opening", () => {
  test("starts without files and says where they are kept", async () => {
    openPage(program);

    expect(await screen.findByText("Open your bank files")).toBeVisible();
    expect(screen.getByText(/kept only in memory/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Finish" })).toBeNull();
  });

  test("the button opens the browser's own file window", async () => {
    openPage(program);
    let opened = 0;
    screen.getByLabelText("Bank files").addEventListener("click", () => {
      opened += 1;
    });

    button("Open bank files").focus();
    await userEvent.keyboard("{Enter}");

    expect(opened).toBe(1);
  });

  test("sends every file with its name, one after another", async () => {
    openPage(program);

    await choose("Relevé 1.csv", "b.csv");

    expect(await screen.findByRole("heading", { name: "b.csv" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Relevé 1.csv" })).toBeVisible();
    expect(program.uploads).toEqual([
      {
        name: "Relev%C3%A9%201.csv",
        type: "text/csv",
        body: expect.any(File) as File,
      },
      { name: "b.csv", type: "text/csv", body: expect.any(File) as File },
    ]);
  });

  test.each([
    [413, "FILE_TOO_LARGE", "larger than 20 MiB"],
    [413, "TOO_MANY_ROWS", "50,000 rows"],
    [422, "NOT_UTF8", "not written in UTF-8"],
    [422, "WRONG_ENCODING", "another encoding"],
    [422, "NOT_A_TEXT_FILE", "not a CSV file"],
    [422, "EMPTY_FILE", "is empty"],
    [422, "BROKEN_HEADER", "The first line"],
    [422, "INVALID_INPUT", "Rename the file"],
    [401, "START_AGAIN", "Start the program again"],
    [500, "UNEXPECTED_ERROR", "The window of the program"],
  ])("explains %i %s and opens the others", async (status, code, reason) => {
    program.onOpen = (name) =>
      name === "bad.csv" ? refuse(status, code) : null;
    openPage(program);

    await choose("bad.csv", "good.csv");

    expect(
      await screen.findByRole("heading", { name: "good.csv" }),
    ).toBeVisible();
    const alert = await alertWith("1 file not opened:");
    expect(alert).toHaveTextContent(`bad.csv: `);
    expect(alert).toHaveTextContent(reason);
    expect(screen.queryByRole("heading", { name: "bad.csv" })).toBeNull();
  });

  test("a file that the browser cannot read is not the program's fault", async () => {
    openPage(program);
    const gone = bankFile("gone.csv");
    gone.slice = () => {
      throw new DOMException("gone", "NotFoundError");
    };

    await userEvent.upload(screen.getByLabelText("Bank files"), gone);

    expect(
      await alertWith("gone.csv: The browser cannot read this file."),
    ).toBeVisible();
    expect(program.uploads).toEqual([]);
  });

  test("says when the open files cannot be shown", async () => {
    program.onReadSession = () => Promise.reject(new TypeError("no answer"));
    openPage(program);

    expect(await alertWith("cannot be shown")).toBeVisible();
    expect(screen.queryByText("Open your bank files")).toBeNull();
  });
});

describe("an open file", () => {
  test("offers only accounts that can have bank files", async () => {
    program.accounts = [
      CHECKING,
      { ...SAVINGS, is_active: false },
      { ...SAVINGS, id: "id-3", name: "Cash", is_imported: false },
    ];
    await openPageWith("a.csv");

    const options = card("a.csv").getAllByRole("option");
    expect(options.map((one) => one.textContent)).toEqual([
      "Choose",
      "Checking (CAD)",
    ]);
  });

  test("leads to the accounts if there is none", async () => {
    program.accounts = [];
    await openPageWith("a.csv");

    await userEvent.click(screen.getByRole("link", { name: "Add an account" }));

    expect(
      await screen.findByRole("heading", { name: "Accounts" }),
    ).toBeVisible();
  });

  test("shows everything to check, once it has an account", async () => {
    program.reading = {
      totals: {
        currency_code: "CAD",
        transactions: 1234,
        money_in: "2000.00",
        money_out: "-1234567.89",
      },
      already_open: 12,
      undecided: 0,
      skipped: 1,
      invalid: 2,
      first_date: "2026-10-02",
      last_date: "2026-11-05",
    };
    program.rows = {
      first_transactions: [
        {
          line: 3,
          date: "2026-10-02",
          amount: "-3.50",
          currency_code: "CAD",
          original_text: "<b>EXAMPLE</b> CAFE",
          cleaned_text: "<b>example</b> cafe",
          type: "refund",
          type_reason: {
            source: "profile_pattern",
            direction: "money_in",
            pattern: {
              field: "original_description",
              op: "starts_with",
              value: "<b>EXAMPLE</b>",
              direction: null,
              ask_each_time: false,
              suggested_kind: null,
            },
          },
          payee: {
            reason: "text",
            candidates: [{ id: "cafe", name: "<b>Example</b> Café" }],
            text: { match: "exact", text: "x", institution: null },
          },
        },
      ],
      skipped: [2],
      invalid: [
        { line: 4, problem: "not_an_amount", column: "Funds Out" },
        { line: 5, problem: "broken_quotes", column: null },
      ],
    };
    await openPageWith("a.csv");
    expect(screen.queryByText("Period")).toBeNull();
    expect(screen.queryByText("Totals per account")).toBeNull();

    await userEvent.selectOptions(
      card("a.csv").getByLabelText("Account"),
      "Checking (CAD)",
    );
    await showDetails("a.csv");

    const file = card("a.csv");
    expect(await file.findByText("2026-10-02 to 2026-11-05")).toBeVisible();
    expect(file.getByText("2,000.00 CAD")).toBeVisible();
    expect(file.getByText("-1,234,567.89 CAD")).toBeVisible();
    expect(
      file.getByText("1,234 (12 already in another open file)"),
    ).toBeVisible();
    expect(file.getByText("1 line, still pending at the bank")).toBeVisible();
    expect(await file.findByText("Skipped lines: 2")).toBeVisible();
    expect(file.getByText("2 lines")).toBeVisible();
    expect(
      file.getByText("Line 4: The amount cannot be read. Column: Funds Out."),
    ).toBeVisible();
    expect(
      file.getByText("Line 5: The quotation marks do not match."),
    ).toBeVisible();
    expect(file.getByText("The first 1 of 1,234 transactions")).toBeVisible();
    // Text from the bank is only text, never HTML.
    expect(file.getByText("<b>EXAMPLE</b> CAFE")).toBeVisible();
    expect(file.getByText("Cleaned up: <b>example</b> cafe")).toBeVisible();
    expect(
      file.getByText("Payee: <b>Example</b> Café. The whole name fits."),
    ).toBeVisible();
    // The type and why, in words. A pattern is only text too.
    expect(file.getByRole("columnheader", { name: "Type" })).toBeVisible();
    expect(file.getByText("Refund")).toBeVisible();
    expect(
      file.getByText(
        'The text starts with "<b>EXAMPLE</b>", so it is a refund.',
      ),
    ).toBeVisible();
    expect(
      screen.getByRole("row", {
        name: "Checking 1,234 2,000.00 CAD -1,234,567.89 CAD",
      }),
    ).toBeVisible();
  });

  test("says that the program does not know its layout yet", async () => {
    program.session = {
      revision: 2,
      files: [fileWithoutLayout("file-1", "unknown.csv")],
      accounts: [],
      rows: {
        undecided: 0,
        decided: 0,
        not_saved: [],
        changed_after_saving: [],
        in_several_files: 0,
        left_out_after_saving: [],
        unknown_after_saving: [],
      },
      history_name: null,
    };
    openPage(program);
    await screen.findByRole("heading", { name: "unknown.csv" });

    const file = card("unknown.csv");
    expect(
      await file.findByText(/does not know the layout of this file yet/),
    ).toBeVisible();
    expect(file.queryByText(/^Layout:/)).toBeNull();
    expect(file.queryByLabelText("Bank layout")).toBeNull();

    await userEvent.selectOptions(
      file.getByLabelText("Account"),
      "Checking (CAD)",
    );

    await waitFor(() => {
      expect(program.session.files[0]?.account_id).toBe("id-1");
    });
    expect(file.queryByText("Period")).toBeNull();
  });

  test("lets the user choose between layouts that fit", async () => {
    program.session = {
      revision: 2,
      files: [
        fileWithoutLayout("file-1", "twin.csv", [
          { key: "example-one", name: "Example One" },
          { key: "example-two", name: "Example Two" },
        ]),
      ],
      accounts: [],
      rows: {
        undecided: 0,
        decided: 0,
        not_saved: [],
        changed_after_saving: [],
        in_several_files: 0,
        left_out_after_saving: [],
        unknown_after_saving: [],
      },
      history_name: null,
    };
    openPage(program);
    await screen.findByRole("heading", { name: "twin.csv" });
    const file = card("twin.csv");
    await userEvent.selectOptions(
      await file.findByLabelText("Account"),
      "Checking (CAD)",
    );
    expect(file.queryByText("Period")).toBeNull();

    await userEvent.selectOptions(
      file.getByLabelText("Bank layout"),
      "Example Two",
    );

    await showDetails("twin.csv");
    expect(file.getByText("Layout: Example Two")).toBeVisible();
    expect(file.queryByLabelText("Bank layout")).toBeNull();
    expect(file.getByText("Period")).toBeVisible();
    expect(program.fileChanges.at(-1)).toEqual({ profile_key: "example-two" });
  });

  test("explains a layout that does not fit any more", async () => {
    program.session = {
      revision: 2,
      files: [
        fileWithoutLayout("file-1", "twin.csv", [
          { key: "example-one", name: "Example One" },
          { key: "example-two", name: "Example Two" },
        ]),
      ],
      accounts: [],
      rows: {
        undecided: 0,
        decided: 0,
        not_saved: [],
        changed_after_saving: [],
        in_several_files: 0,
        left_out_after_saving: [],
        unknown_after_saving: [],
      },
      history_name: null,
    };
    openPage(program);
    await screen.findByRole("heading", { name: "twin.csv" });
    const choice = card("twin.csv").getByLabelText("Bank layout");
    // In the meantime, the layout was switched off in another tab.
    program.session.files = [fileWithoutLayout("file-1", "twin.csv")];

    await userEvent.selectOptions(choice, "Example One");

    expect(await alertWith("does not fit the file any more")).toBeVisible();
  });

  test("never hides how many invalid lines there are", async () => {
    program.reading = { ...program.reading, invalid: 150 };
    program.rows.invalid = Array.from({ length: 150 }, (_, index) => ({
      line: index + 2,
      problem: "not_a_date",
      column: null,
    }));
    await openPageWith("a.csv");

    await userEvent.selectOptions(card("a.csv").getByLabelText("Account"), [
      "id-1",
    ]);
    // Also without the details.
    expect(
      await screen.findByText(/^150 invalid lines, not used\./),
    ).toBeVisible();
    expect(
      await screen.findByText("and 147 more lines in the details"),
    ).toBeVisible();
    expect(screen.getAllByText(/^Line \d+:/)).toHaveLength(3);
    await showDetails("a.csv");

    expect(await screen.findByText("and 50 more lines")).toBeVisible();
    expect(screen.getAllByText(/^Line \d+:/)).toHaveLength(100);
  });

  test("warns if the same content is open for another account", async () => {
    program.session.files = [
      {
        ...newFile("1", "a.csv"),
        account_id: "id-1",
        also_open_for: ["id-2"],
        reading: program.reading,
      },
    ];
    openPage(program);

    expect(
      await alertWith("the same content is also open for Savings"),
    ).toBeVisible();
  });

  test("a change from another tab is shown, not overwritten", async () => {
    await openPageWith("a.csv");
    changeElsewhere("a.csv", "b.csv");

    await userEvent.selectOptions(card("a.csv").getByLabelText("Account"), [
      "id-1",
    ]);

    expect(await alertWith("changed in another tab")).toBeVisible();
    expect(await screen.findByRole("heading", { name: "b.csv" })).toBeVisible();
    expect(card("a.csv").getByLabelText("Account")).toHaveValue("");
    expect(program.session.files[0]?.account_id).toBeNull();
  });

  test("can be closed at once, and the focus is not lost", async () => {
    await openPageWith("a.csv", "b.csv");

    await userEvent.click(button("Close a.csv"));

    await waitFor(() => {
      expect(screen.queryByRole("heading", { name: "a.csv" })).toBeNull();
    });
    expect(screen.getByRole("heading", { name: "b.csv" })).toBeVisible();
    await waitFor(() => {
      expect(button("Add files")).toHaveFocus();
    });
  });
});

describe("Finish", () => {
  test("asks first, with the keyboard only", async () => {
    await openPageWith("a.csv", "b.csv");
    button("Finish").focus();
    await userEvent.keyboard("{Enter}");

    const dialog = await screen.findByRole("alertdialog", {
      name: "Discard 2 open files?",
    });
    await waitFor(() => {
      expect(
        within(dialog).getByRole("button", { name: "Cancel" }),
      ).toHaveFocus();
    });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(button("Finish")).toHaveFocus();
    });
    expect(program.session.files).toHaveLength(2);

    await userEvent.keyboard("{Enter}");
    await screen.findByRole("alertdialog");
    await userEvent.click(button("Discard"));

    expect(await screen.findByText("Open your bank files")).toBeVisible();
    expect(program.session.files).toEqual([]);
    await waitFor(() => {
      expect(button("Open bank files")).toHaveFocus();
    });
  });

  test("never discards a state that the user has not seen", async () => {
    await openPageWith("a.csv");
    await userEvent.click(button("Finish"));
    await screen.findByRole("alertdialog");
    changeElsewhere("a.csv", "b.csv");
    // Coming back to this tab shows the new file behind the question.
    fireEvent(document, new Event("visibilitychange", { bubbles: true }));
    await screen.findByText("b.csv");

    await userEvent.click(button("Discard"));

    expect(await screen.findByText(/changed in another tab/)).toBeVisible();
    expect(program.session.files).toHaveLength(2);
  });
});

describe("Quit with open files", () => {
  test("asks first, and Cancel changes nothing", async () => {
    await openPageWith("a.csv");

    await userEvent.click(button("Quit"));
    await screen.findByRole("alertdialog", {
      name: "Discard 1 open file and quit?",
    });
    await userEvent.click(button("Cancel"));

    await waitFor(() => {
      expect(screen.queryByRole("alertdialog")).toBeNull();
    });
    expect(button("Quit")).toBeEnabled();
    expect(program.quits).toHaveLength(1);

    await userEvent.click(button("Quit"));
    await userEvent.click(
      await screen.findByRole("button", { name: "Discard and quit" }),
    );
    expect(await screen.findByText("You can close this tab.")).toBeVisible();
  });

  test("asks again if another tab has changed something", async () => {
    await openPageWith("a.csv");
    await userEvent.click(button("Quit"));
    await screen.findByRole("alertdialog");
    changeElsewhere("a.csv", "b.csv");

    await userEvent.click(button("Discard and quit"));

    const dialog = await screen.findByRole("alertdialog", {
      name: "Discard 2 open files and quit?",
    });
    expect(dialog).toHaveTextContent("have changed in the meantime");
    await userEvent.click(button("Discard and quit"));
    expect(await screen.findByText("You can close this tab.")).toBeVisible();
  });
});

test.each([
  ["0.00", "0.00 CAD"],
  ["-5", "-5 CAD"],
  ["-999.99", "-999.99 CAD"],
  ["-1000.00", "-1,000.00 CAD"],
  ["90071992547409931234.56", "90,071,992,547,409,931,234.56 CAD"],
])("writes %s exactly", (amount, shown) => {
  expect(showAmount(amount, "CAD")).toBe(shown);
});

test("counts in plain words", () => {
  expect([0, 1, 1200].map((number) => count(number, "file"))).toEqual([
    "0 files",
    "1 file",
    "1,200 files",
  ]);
});

describe("decisions of the review", () => {
  async function openWithDecisions(own_decisions: number) {
    program.accounts = [CHECKING, SAVINGS];
    program.session = {
      revision: 7,
      files: [
        {
          ...newFile("file-1", "a.csv"),
          account_id: CHECKING.id,
          own_decisions,
          reading: program.reading,
        },
      ],
      accounts: [{ account_id: CHECKING.id, totals: program.reading.totals }],
      rows: {
        undecided: 0,
        decided: 0,
        not_saved: [],
        changed_after_saving: [],
        in_several_files: 0,
        left_out_after_saving: [],
        unknown_after_saving: [],
      },
      history_name: null,
    };
    openPage(program);
    await screen.findByText("a.csv");
  }

  test("are only discarded with a file if the user agrees", async () => {
    await openWithDecisions(2);
    await userEvent.click(button("Close a.csv"));
    expect(
      await screen.findByRole("alertdialog", { name: "Discard 2 decisions?" }),
    ).toBeVisible();
    await userEvent.click(button("Cancel"));
    expect(program.session.files).toHaveLength(1);

    await userEvent.click(button("Close a.csv"));
    await userEvent.click(await screen.findByText("Discard and close"));
    expect(await screen.findByText("Open your bank files")).toBeVisible();
  });

  test("are only discarded for another account if the user agrees", async () => {
    await openWithDecisions(1);
    await showDetails("a.csv");
    const account = screen.getByLabelText("Account");
    await userEvent.selectOptions(account, SAVINGS.id);
    expect(
      await screen.findByRole("alertdialog", { name: "Discard 1 decision?" }),
    ).toBeVisible();
    await userEvent.click(button("Cancel"));
    expect(account).toHaveValue(CHECKING.id);
    expect(program.fileChanges).toEqual([]);

    await userEvent.selectOptions(account, SAVINGS.id);
    await userEvent.click(await screen.findByText("Discard and change"));
    await waitFor(() => {
      expect(program.fileChanges).toEqual([{ account_id: SAVINGS.id }]);
    });
  });

  test.each(["close", "change"])(
    "the user agrees to one state, not to a later one: %s",
    async (what) => {
      await openWithDecisions(1);
      if (what === "close") await userEvent.click(button("Close a.csv"));
      else {
        await showDetails("a.csv");
        await userEvent.selectOptions(
          screen.getByLabelText("Account"),
          SAVINGS.id,
        );
      }
      const agree = await screen.findByText(`Discard and ${what}`);

      // Another tab changes something, and this page reads it when the user comes back.
      program.somethingChanged();
      const read = vi.spyOn(program, "onReadSession");
      window.dispatchEvent(new Event("visibilitychange"));
      await waitFor(() => {
        expect(read).toHaveBeenCalled();
      });
      await new Promise((resolve) => setTimeout(resolve, 20));

      await userEvent.click(agree);
      expect(await screen.findByText(/changed in another tab/)).toBeVisible();
      expect(program.session.files).toHaveLength(1);
      expect(program.session.files[0]?.account_id).toBe(CHECKING.id);
    },
  );

  test("a file without decisions is closed at once", async () => {
    await openWithDecisions(0);
    await userEvent.click(button("Close a.csv"));
    expect(await screen.findByText("Open your bank files")).toBeVisible();
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });
});
