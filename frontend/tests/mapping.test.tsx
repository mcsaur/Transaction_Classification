import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, Preview } from "@/lib/api";
import { layoutKey, likelyCause } from "@/lib/mapping";

import {
  examplePreview,
  FakeProgram,
  fileWithoutLayout,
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
const SCREEN = "#/files/file-1/layout";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [CHECKING, { ...CHECKING, id: "id-2", name: "Savings" }];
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
});

async function openScreen() {
  openPage(program, SCREEN);
  await screen.findByRole("heading", { name: "Describe a bank layout" });
  await screen.findByRole("table");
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

/** Chooses everything the example file needs, and an account. */
async function completeLayout(ready = true) {
  await openScreen();
  await waitFor(() => {
    expect(screen.getByLabelText("Date format")).toBeEnabled();
  });
  await userEvent.selectOptions(
    screen.getByLabelText("Account"),
    "Checking (CAD)",
  );
  await userEvent.selectOptions(
    await screen.findByLabelText("Date format"),
    "MM/DD/YYYY",
  );
  await userEvent.selectOptions(
    screen.getByLabelText("Money out is"),
    "negative",
  );
  await userEvent.type(
    screen.getByLabelText("Name of the layout"),
    "Example Card",
  );
  if (!ready) return;
  await waitFor(() => {
    expect(saveButton()).not.toHaveAttribute("aria-disabled", "true");
  });
}

/** The draft the page tried last. */
function lastDraft() {
  return program.previews.at(-1)?.columns ?? {};
}

describe("the mapping screen", () => {
  test("opens from the card and leads back", async () => {
    openPage(program);

    await userEvent.click(
      await screen.findByRole("link", { name: "Describe this layout" }),
    );

    expect(
      await screen.findByRole("heading", { name: "Describe a bank layout" }),
    ).toHaveFocus();
    expect(screen.getByText("unknown.csv")).toBeVisible();
    await userEvent.click(
      screen.getByRole("link", { name: "Back to the open files" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Your bank files" }),
    ).toBeVisible();
  });

  test.each([
    ["#/files/other/layout", "This file is not open any more."],
    ["#/files/%E0/layout", "Your bank files"],
  ])("does not describe a file that is not open: %s", async (address, text) => {
    openPage(program, address);

    expect(await screen.findByText(text, { selector: "p, h1" })).toBeVisible();
  });

  test("shows the rows and suggests what the columns mean", async () => {
    await openScreen();

    await waitFor(() => {
      expect(meaningOf("Date")).toHaveValue("transaction_date");
    });
    expect(meaningOf("Details")).toHaveValue("original_description");
    expect(meaningOf("Amount")).toHaveValue("amount");
    expect(meaningOf("Status")).toHaveValue("");
    expect(screen.getByRole("cell", { name: "EXAMPLE CAFE" })).toBeVisible();
    expect(screen.getByText("2 rows in all.")).toBeVisible();
  });

  test("a role moves to the column that gets it", async () => {
    await openScreen();
    await waitFor(() => {
      expect(meaningOf("Details")).toHaveValue("original_description");
    });

    await userEvent.selectOptions(
      meaningOf("Category"),
      "original_description",
    );

    expect(meaningOf("Category")).toHaveValue("original_description");
    expect(meaningOf("Details")).toHaveValue("");
    await waitFor(() => {
      expect(program.previews.at(-1)?.columns?.original_description).toEqual({
        name: "Category",
      });
    });
  });

  test("never chooses a date format or a sign by itself", async () => {
    await openScreen();

    const format = await screen.findByLabelText("Date format");
    await waitFor(() => {
      expect(format).toBeEnabled();
    });
    expect(format).toHaveValue("");
    expect(
      within(format)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["Choose", "MM/DD/YYYY", "DD/MM/YYYY"]);
    expect(screen.getByLabelText("Money out is")).toHaveValue("");
    expect(missing()).toEqual([
      "Choose the date format.",
      "Say whether money out is negative or positive.",
    ]);
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");
  });

  test("chooses the only date format that fits", async () => {
    program.previewOf = (draft) => ({
      ...examplePreview(draft, null),
      date_formats: ["DD.MM.YYYY"],
    });
    await openScreen();

    await waitFor(() => {
      expect(screen.getByLabelText("Date format")).toHaveValue("DD.MM.YYYY");
    });
  });

  test("says when no date format fits", async () => {
    program.previewOf = (draft) => ({
      ...examplePreview(draft, null),
      date_formats: [],
    });
    await openScreen();

    expect(
      await screen.findByText("No date format fits every date in this column."),
    ).toBeVisible();
  });

  test("explains settings that do not fit the file", async () => {
    await openScreen();

    await userEvent.selectOptions(
      screen.getByLabelText("Delimiter"),
      "Semicolon ;",
    );

    expect(await screen.findByText(/The delimiter may be wrong/)).toBeVisible();
    expect(screen.queryByRole("table")).toBeNull();
    expect(program.previews.at(-1)?.delimiter).toBe(";");
  });

  test("warns about a file without a header", async () => {
    program.previewOf = (draft) => ({
      ...examplePreview(draft, null),
      no_header: true,
    });
    await openScreen();

    expect(
      await screen.findByText(/The first line looks like a transaction/),
    ).toBeVisible();
  });

  test("statuses are imported or skipped as the user says", async () => {
    await openScreen();

    await userEvent.selectOptions(meaningOf("Status"), "status");
    expect(missing()).toContain(
      "Mark at least one status whose rows are imported.",
    );
    await userEvent.selectOptions(
      await screen.findByLabelText('Rows with "Posted"'),
      "Import",
    );
    await userEvent.selectOptions(
      screen.getByLabelText('Rows with "Pending"'),
      "Skip",
    );

    await waitFor(() => {
      expect(program.previews.at(-1)?.columns?.status).toEqual({
        name: "Status",
        import: ["Posted"],
        skip: ["Pending"],
      });
    });
  });

  test("a column with many values is not a status", async () => {
    program.previewOf = (draft) => ({
      ...examplePreview(draft, null),
      values: { status: Array.from({ length: 11 }, (_, n) => `S${String(n)}`) },
    });
    await openScreen();

    await userEvent.selectOptions(meaningOf("Status"), "status");

    expect(
      await screen.findByText("This column has more than 10 different values."),
    ).toBeVisible();
    expect(missing()[2]).toMatch(/probably not a status/);
  });

  test("values that mean no category are typed, with suggestions", async () => {
    await openScreen();
    await userEvent.selectOptions(meaningOf("Category"), "bank_category");

    const input = await screen.findByLabelText("Values that mean no category");
    const list = document.getElementById(input.getAttribute("list") ?? "");
    await waitFor(() => {
      expect(
        [...(list?.querySelectorAll("option") ?? [])].map((one) => one.value),
      ).toEqual(["Food", "Uncategorized"]);
    });
    await userEvent.type(input, "Uncategorized{Enter}");
    await userEvent.type(input, "None");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove None" }));

    await waitFor(() => {
      expect(program.previews.at(-1)?.columns?.bank_category).toEqual({
        name: "Category",
        empty_values: ["Uncategorized"],
      });
    });
  });

  test("asks for the account before showing amounts", async () => {
    await openScreen();
    await waitFor(() => {
      expect(screen.getByLabelText("Date format")).toBeEnabled();
    });
    await userEvent.selectOptions(
      await screen.findByLabelText("Date format"),
      "MM/DD/YYYY",
    );
    await userEvent.selectOptions(
      screen.getByLabelText("Money out is"),
      "negative",
    );

    expect(
      await screen.findByText(
        "Choose the account to see the transactions and totals.",
      ),
    ).toBeVisible();
    await userEvent.selectOptions(
      screen.getByLabelText("Account"),
      "Checking (CAD)",
    );

    expect(
      await screen.findByText("-3.50 CAD", { selector: "dd" }),
    ).toBeVisible();
    // Once in the rows of the file, once in the result with the cleaned text.
    expect(screen.getByRole("cell", { name: "EXAMPLE CAFE" })).toBeVisible();
    expect(
      screen.getByRole("cell", {
        name: "EXAMPLE CAFE Cleaned up: example cafe",
      }),
    ).toBeVisible();
  });

  test("never shows an answer to older settings", async () => {
    let answerLate: (answer: Response) => void = () => undefined;
    program.onPreview = (draft) =>
      program.previews.length === 1
        ? new Promise((resolve) => {
            answerLate = resolve;
          })
        : Promise.resolve(Response.json(program.previewOf(draft)));
    openPage(program, SCREEN);
    await screen.findByText("Reading the file…");

    await userEvent.selectOptions(
      screen.getByLabelText("Delimiter"),
      "Semicolon ;",
    );
    expect(await screen.findByText(/The delimiter may be wrong/)).toBeVisible();
    // The answer to the first request, with a comma, arrives last.
    answerLate(
      Response.json(
        program.previewOf(
          program.previews[0] ?? {
            encoding: "utf-8",
            delimiter: ",",
            decimal_character: ".",
            lines_before_header: 0,
            type_patterns: [],
          },
        ),
      ),
    );

    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(screen.getByText(/The delimiter may be wrong/)).toBeVisible();
    expect(screen.queryByRole("table")).toBeNull();
    expect(program.previews.map((draft) => draft.delimiter)).toEqual([
      ",",
      ";",
    ]);
  });

  test("results wait for the answer to the current settings", async () => {
    await completeLayout();
    program.onPreview = () => new Promise(() => undefined); // never answers

    await userEvent.selectOptions(
      screen.getByLabelText("Money out is"),
      "positive",
    );

    expect(await screen.findByText("Updating the result…")).toBeVisible();
    expect(screen.queryByText("-3.50 CAD", { selector: "dd" })).toBeNull();
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");
  });

  test("saves the layout and gives it to the file", async () => {
    await completeLayout();
    expect(
      screen.getByText("Its key will be example-card. The key never changes."),
    ).toBeVisible();

    await userEvent.click(saveButton());

    expect(
      await screen.findByRole("heading", { name: "Your bank files" }),
    ).toBeVisible();
    expect(program.layouts).toEqual([
      {
        schema_version: 1,
        key: "example-card",
        name: "Example Card",
        format_key: "csv",
        encoding: "utf-8",
        delimiter: ",",
        decimal_character: ".",
        lines_before_header: 0,
        header: ["Date", "Details", "Amount", "Status", "Category"],
        columns: {
          transaction_date: { name: "Date", format: "MM/DD/YYYY" },
          original_description: { name: "Details" },
          amount: { name: "Amount", money_out: "negative" },
        },
        type_patterns: [],
        type_fallback: { money_out: "expense", money_in: "unknown" },
        text_cleanup: {
          fixed_positions: [],
          remove_at_start: [],
          remove_at_end: [],
          references: [],
        },
      },
    ]);
    expect(program.fileChanges.at(-1)).toEqual({ profile_key: "example-card" });
    // The file has an account already, so its rows are read now.
    await userEvent.click(
      await screen.findByRole("button", { name: /^Details of / }),
    );
    expect(await screen.findByText("Layout: Example Card")).toBeVisible();
  });

  test("a name that is taken is explained at the name", async () => {
    program.onSaveLayout = () => refuse(409, "LAYOUT_NAME_TAKEN");
    await completeLayout();

    await userEvent.click(saveButton());

    expect(
      await screen.findByText(
        "Another layout has this name already. Choose another one.",
      ),
    ).toBeVisible();
    expect(screen.getByLabelText("Name of the layout")).toHaveAttribute(
      "aria-invalid",
      "true",
    );
  });

  test("a layout that was saved is not saved twice", async () => {
    await completeLayout();
    // Another tab changes the open files in the meantime.
    program.session = {
      ...program.session,
      revision: program.session.revision + 1,
    };

    await userEvent.click(saveButton());
    expect(
      await screen.findByText(
        /The layout was saved, but the file did not get it/,
      ),
    ).toBeVisible();
    await userEvent.click(saveButton());

    expect(
      await screen.findByRole("heading", { name: "Your bank files" }),
    ).toBeVisible();
    expect(program.layouts).toHaveLength(1);
  });

  test("asks before saving when many rows are invalid", async () => {
    program.previewOf = (draft) => {
      const found = examplePreview(
        draft,
        program.session.files[0]?.account_id ?? null,
      );
      if (!found.reading) return found;
      return {
        ...found,
        reading: {
          ...found.reading,
          invalid: 1,
          invalid_rows: [{ line: 3, problem: "not_a_date", column: "Date" }],
        },
      } satisfies Preview;
    };
    await completeLayout();
    expect(
      await screen.findByText("1 invalid line, not used. Everything else is."),
    ).toBeVisible();
    expect(
      screen.getByText("Line 3: The date cannot be read. Column: Date."),
    ).toBeVisible();

    await userEvent.click(saveButton());
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(
      "33% of the rows cannot be read. The date format may be wrong.",
    );
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Cancel" }),
    );
    expect(program.layouts).toEqual([]);

    await userEvent.click(saveButton());
    await userEvent.click(
      within(await screen.findByRole("alertdialog")).getByRole("button", {
        name: "Save anyway",
      }),
    );
    expect(
      await screen.findByRole("heading", { name: "Your bank files" }),
    ).toBeVisible();
  });

  test("does not ask when few rows are invalid", async () => {
    program.previewOf = (draft) => {
      const found = examplePreview(
        draft,
        program.session.files[0]?.account_id ?? null,
      );
      if (!found.reading) return found;
      const totals = { ...found.reading.totals, transactions: 9 };
      return { ...found, reading: { ...found.reading, totals, invalid: 1 } };
    };
    await completeLayout();

    await userEvent.click(saveButton());

    expect(
      await screen.findByRole("heading", { name: "Your bank files" }),
    ).toBeVisible();
  });
});

describe("what the screen keeps consistent", () => {
  test("a column that gets another role loses its first one", async () => {
    await openScreen();
    await waitFor(() => {
      expect(meaningOf("Details")).toHaveValue("original_description");
    });

    await userEvent.selectOptions(meaningOf("Details"), "bank_payee");

    expect(meaningOf("Details")).toHaveValue("bank_payee");
    await waitFor(() => {
      expect(lastDraft().bank_payee).toEqual({ name: "Details" });
    });
    expect(lastDraft().original_description).toBeUndefined();
  });

  test("choices for the values of a column end when the column changes", async () => {
    await openScreen();
    await userEvent.selectOptions(meaningOf("Status"), "status");
    await userEvent.selectOptions(
      await screen.findByLabelText('Rows with "Posted"'),
      "Import",
    );
    await userEvent.selectOptions(meaningOf("Details"), "bank_category");
    const input = await screen.findByLabelText("Values that mean no category");
    await userEvent.type(input, "None{Enter}");

    await userEvent.selectOptions(meaningOf("Category"), "status");
    await userEvent.selectOptions(meaningOf("Amount"), "bank_category");

    await waitFor(() => {
      expect(lastDraft().status).toEqual({
        name: "Category",
        import: [],
        skip: [],
      });
      // The page can send a draft between the two changes.
      expect(lastDraft().bank_category).toEqual({
        name: "Amount",
        empty_values: [],
      });
    });
  });

  test("a date format that does not fit the new date column is dropped", async () => {
    program.previewOf = (draft) => ({
      ...examplePreview(draft, null),
      date_formats:
        (draft.columns?.transaction_date as { name?: string } | undefined)
          ?.name === "Status"
          ? ["YYYY-MM-DD", "DD.MM.YYYY"]
          : ["MM/DD/YYYY", "DD/MM/YYYY"],
    });
    await openScreen();
    await waitFor(() => {
      expect(screen.getByLabelText("Date format")).toBeEnabled();
    });
    await userEvent.selectOptions(
      screen.getByLabelText("Date format"),
      "MM/DD/YYYY",
    );

    await userEvent.selectOptions(meaningOf("Status"), "transaction_date");

    await waitFor(() => {
      expect(screen.getByLabelText("Date format")).toBeEnabled();
    });
    expect(screen.getByLabelText("Date format")).toHaveValue("");
    expect(missing()).toContain("Choose the date format.");
  });

  test("the rows wait for the answer to new settings", async () => {
    await openScreen();
    program.onPreview = () => new Promise(() => undefined); // never answers

    await userEvent.selectOptions(
      screen.getByLabelText("Encoding"),
      "Windows-1252",
    );

    expect(await screen.findByText("Reading the file…")).toBeVisible();
    expect(screen.queryByRole("table")).toBeNull();
  });

  test("the result waits for the answer for the new account", async () => {
    await completeLayout();
    program.onPreview = () => new Promise(() => undefined); // never answers

    await userEvent.selectOptions(
      screen.getByLabelText("Account"),
      "Savings (CAD)",
    );

    expect(await screen.findByText("Updating the result…")).toBeVisible();
    expect(screen.queryByText("-3.50 CAD", { selector: "dd" })).toBeNull();
  });

  test.each([
    ["the first line looks like a transaction", { no_header: true }],
    ["no row is read", { rows: 0 }],
  ])("Save stays locked when %s", async (_, change: Partial<Preview>) => {
    program.previewOf = (draft) => ({
      ...examplePreview(draft, program.session.files[0]?.account_id ?? null),
      ...change,
    });
    await completeLayout(false);

    await screen.findByText("-3.50 CAD", { selector: "dd" });
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");
  });

  test("Save stays locked when no transaction is read", async () => {
    program.previewOf = (draft) => {
      const found = examplePreview(
        draft,
        program.session.files[0]?.account_id ?? null,
      );
      if (!found.reading) return found;
      const totals = { ...found.reading.totals, transactions: 0 };
      return { ...found, reading: { ...found.reading, totals, invalid: 2 } };
    };
    await completeLayout(false);

    await screen.findByText("2 lines", { selector: "dd" });
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");
  });
});

describe("helpers", () => {
  test.each([
    ["Example Card", "example-card"],
    ["  Café  Bank!! ", "cafe-bank"],
    ["***", ""],
    ["a".repeat(70), "a".repeat(60)],
  ])("the key of %s", (name, key) => {
    expect(layoutKey(name)).toBe(key);
  });

  test("the most frequent problem names the cause", () => {
    expect(
      likelyCause([
        { problem: "not_a_date" },
        { problem: "not_an_amount" },
        { problem: "not_an_amount" },
      ]),
    ).toBe("The decimal character or an amount column may be wrong.");
    expect(likelyCause([])).toBe("");
  });
});
