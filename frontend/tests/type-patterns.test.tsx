import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test } from "vitest";

import type { LayoutDraft, Preview } from "@/lib/api";
import {
  whatPatternDoes,
  withMovedPattern,
  withNewPattern,
} from "@/lib/type-patterns";

import {
  examplePreview,
  FakeProgram,
  fileWithoutLayout,
  openPage,
} from "./program";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [
    {
      id: "id-1",
      reference_key: "example-bank-checking",
      name: "Checking",
      institution: "Example Bank",
      currency_code: "CAD",
      changeover_date: null,
      is_imported: true,
      is_active: true,
      revision: 1,
    },
  ];
  program.session = {
    revision: 2,
    files: [
      { ...fileWithoutLayout("file-1", "unknown.csv"), account_id: "id-1" },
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
});

/** Opens the screen and chooses everything but the types. */
async function openScreen() {
  openPage(program, "#/files/file-1/layout");
  await screen.findByRole("heading", { name: "Describe a bank layout" });
  await screen.findByRole("table");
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

function line(number: number) {
  return within(
    screen.getByRole("group", { name: `Pattern ${String(number)}` }),
  );
}

async function addPattern(number: number, words: string, type = "Fee") {
  await userEvent.click(screen.getByRole("button", { name: "Add a pattern" }));
  // The focus is in the new line already.
  await userEvent.keyboard(words);
  await userEvent.selectOptions(
    line(number).getByLabelText("Then the type is"),
    type,
  );
}

function words() {
  return screen
    .queryAllByLabelText("Words")
    .map((input) => (input as HTMLInputElement).value);
}

function sentWords() {
  return program.previews.at(-1)?.type_patterns.map((one) => one.value);
}

function missing() {
  const list = screen.queryByRole("list", { name: "Still missing" });
  return list?.textContent ?? "";
}

function saveButton() {
  return screen.getByRole("button", { name: "Save and use for this file" });
}

/** Changes the answer for every draft with an account and complete columns. */
function answerWith(change: (draft: LayoutDraft) => Partial<Preview>) {
  program.previewOf = (draft) => ({
    ...examplePreview(draft, "id-1"),
    ...change(draft),
  });
}

describe("the types on the mapping screen", () => {
  test("patterns and fallback are tried and saved", async () => {
    await openScreen();
    await addPattern(1, " SERVICE CHARGE ");
    await addPattern(2, "PAY", "Income");
    await userEvent.selectOptions(line(2).getByLabelText("Comparison"), "is");
    await userEvent.selectOptions(
      line(2).getByLabelText("For"),
      "Money in only",
    );
    await userEvent.selectOptions(
      screen.getByLabelText("If no pattern matches, money out is"),
      "Unknown",
    );
    await userEvent.selectOptions(
      screen.getByLabelText("If no pattern matches, money in is"),
      "Refund",
    );
    await userEvent.type(screen.getByLabelText("Name of the layout"), "Mine");

    const type_patterns = [
      {
        field: "original_description",
        op: "starts_with",
        value: "SERVICE CHARGE",
        type: "fee",
        direction: null,
      },
      {
        field: "original_description",
        op: "eq",
        value: "PAY",
        type: "income",
        direction: "money_in",
      },
    ];
    const type_fallback = { money_out: "unknown", money_in: "refund" };
    await waitFor(() => {
      expect(program.previews.at(-1)).toMatchObject({
        type_patterns,
        type_fallback,
      });
    });
    await waitFor(() => {
      expect(saveButton()).not.toHaveAttribute("aria-disabled", "true");
    });
    await userEvent.click(saveButton());

    expect(
      await screen.findByRole("heading", { name: "Your bank files" }),
    ).toBeVisible();
    expect(program.layouts).toHaveLength(1);
    expect(program.layouts[0]).toMatchObject({ type_patterns, type_fallback });
  });

  test("starts without patterns and with the usual fallback", async () => {
    await openScreen();

    expect(words()).toEqual([]);
    expect(
      screen.getByLabelText("If no pattern matches, money out is"),
    ).toHaveValue("expense");
    expect(
      screen.getByLabelText("If no pattern matches, money in is"),
    ).toHaveValue("unknown");
    expect(
      await screen.findByText("Spending 1, Unknown 1", { selector: "dd" }),
    ).toBeVisible();
  });

  test("says why a pattern decides no rows", async () => {
    const uses = [
      { fits: 5, decides: 5 },
      { fits: 0, decides: 0 },
      { fits: 3, decides: 0 },
    ];
    answerWith((draft) => {
      const { reading } = examplePreview(draft, "id-1");
      return {
        reading: reading && {
          ...reading,
          patterns: uses.slice(0, draft.type_patterns.length),
        },
      };
    });
    await openScreen();
    await addPattern(1, "A");
    await addPattern(2, "B");
    await addPattern(3, "AB");

    expect(
      await line(2).findByText(
        "Decides no rows: nothing in the file matches it.",
      ),
    ).toBeVisible();
    expect(
      line(3).getByText(
        "Decides no rows: an earlier pattern already decides all 3 rows that match.",
      ),
    ).toBeVisible();
    expect(line(1).getByText("Decides 5 rows.")).toBeVisible();
  });

  test("a line that is not filled in is left out and locks Save", async () => {
    await openScreen();
    await userEvent.type(screen.getByLabelText("Name of the layout"), "Mine");
    await userEvent.click(
      screen.getByRole("button", { name: "Add a pattern" }),
    );
    expect(line(1).getByText("Type the words to look for.")).toBeVisible();
    await addPattern(2, "REAL");
    answerWith((draft) => {
      const { reading } = examplePreview(draft, "id-1");
      return {
        reading: reading && { ...reading, patterns: [{ fits: 7, decides: 7 }] },
      };
    });
    await userEvent.type(line(2).getByLabelText("Words"), "LY");

    // The count belongs to the second line, although it was the first one sent.
    expect(await line(2).findByText("Decides 7 rows.")).toBeVisible();
    expect(sentWords()).toEqual(["REALLY"]);
    expect(missing()).toBe("Pattern 1: Type the words to look for.");
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");

    await userEvent.type(line(1).getByLabelText("Words"), "X");
    expect(missing()).toBe("Pattern 1: Choose the type.");
  });

  test("a value that the program refuses is explained at its line", async () => {
    answerWith((draft) =>
      draft.type_patterns.some((one) => one.value === "12345")
        ? {
            reading: null,
            layout_problems: [
              { field: "type_patterns.0", code: "value_error", message: "" },
            ],
          }
        : {},
    );
    await openScreen();
    await userEvent.type(screen.getByLabelText("Name of the layout"), "Mine");
    await userEvent.click(
      screen.getByRole("button", { name: "Add a pattern" }),
    );
    await addPattern(2, "12345");
    await userEvent.click(
      screen.getByRole("button", { name: "Remove pattern 1" }),
    );
    await addPattern(2, "GOOD");

    expect(
      await line(1).findByText(/part of a transaction or an account number/),
    ).toBeVisible();
    expect(line(1).getByLabelText("Words")).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(line(2).getByLabelText("Words")).toHaveAttribute(
      "aria-invalid",
      "false",
    );
    expect(screen.getByText(/Check: pattern 1\./)).toBeVisible();
    expect(saveButton()).toHaveAttribute("aria-disabled", "true");
  });

  test("lines are moved and removed with the keyboard", async () => {
    await openScreen();
    await addPattern(1, "A");
    await addPattern(2, "B");
    await addPattern(3, "C");
    await waitFor(() => {
      expect(sentWords()).toEqual(["A", "B", "C"]);
    });

    screen.getByRole("button", { name: "Move pattern 1 down" }).focus();
    await userEvent.keyboard("{Enter}");
    expect(words()).toEqual(["B", "A", "C"]);
    expect(
      screen.getByRole("button", { name: "Move pattern 2 down" }),
    ).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(words()).toEqual(["B", "C", "A"]);
    // It is last now, and keeps the focus although it cannot move further.
    const last = screen.getByRole("button", { name: "Move pattern 3 down" });
    expect(last).toHaveFocus();
    expect(last).toHaveAttribute("aria-disabled", "true");
    await userEvent.keyboard("{Enter}");
    expect(words()).toEqual(["B", "C", "A"]);

    await userEvent.click(
      screen.getByRole("button", { name: "Move pattern 3 up" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Remove pattern 1" }),
    );
    expect(words()).toEqual(["A", "C"]);
    expect(screen.getByRole("button", { name: "Add a pattern" })).toHaveFocus();
    await waitFor(() => {
      expect(sentWords()).toEqual(["A", "C"]);
    });
  });

  test("a category pattern needs its column and stays without it", async () => {
    await openScreen();
    await addPattern(1, "Food", "Spending");
    const field = line(1).getByLabelText("If");
    expect(
      within(field).getByRole("option", { name: "The category from the bank" }),
    ).toBeDisabled();

    const column = screen.getByLabelText("Meaning of the column Category");
    await userEvent.selectOptions(column, "bank_category");
    await userEvent.selectOptions(field, "bank_category");
    await waitFor(() => {
      expect(program.previews.at(-1)?.type_patterns[0]?.field).toBe(
        "bank_category",
      );
    });

    await userEvent.selectOptions(column, "");
    expect(
      line(1).getByText(/No column has the bank's category/),
    ).toBeVisible();
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(words()).toEqual(["Food"]);
    expect(missing()).toMatch(/^Pattern 1: No column has the bank's category/);
    await waitFor(() => {
      expect(sentWords()).toEqual([]);
    });
  });

  test("suggests the bank's categories, but never its texts", async () => {
    await openScreen();
    await userEvent.selectOptions(
      screen.getByLabelText("Meaning of the column Category"),
      "bank_category",
    );
    await userEvent.type(
      await screen.findByLabelText("Values that mean no category"),
      "Uncategorized{Enter}",
    );
    await addPattern(1, "x");
    expect(line(1).getByLabelText("Words")).not.toHaveAttribute("list");

    await userEvent.selectOptions(
      line(1).getByLabelText("If"),
      "bank_category",
    );

    const list = line(1).getByLabelText("Words").getAttribute("list") ?? "";
    await waitFor(() => {
      expect(
        [
          ...(document.getElementById(list)?.querySelectorAll("option") ?? []),
        ].map((one) => one.value),
      ).toEqual(["Food"]);
    });
  });

  test("never shows what an older pattern does", async () => {
    await openScreen();
    await addPattern(1, "A");
    await line(1).findByText("Decides 1 row.");
    program.onPreview = () => new Promise(() => undefined); // never answers

    await userEvent.type(line(1).getByLabelText("Words"), "B");

    expect(line(1).queryByText(/Decides/)).toBeNull();
    expect(screen.getByText("Updating the result…")).toBeVisible();
  });
});

describe("helpers", () => {
  test.each([
    [{ fits: 1, decides: 1 }, "Decides 1 row."],
    [
      { fits: 1, decides: 0 },
      "Decides no rows: an earlier pattern already decides the only row that matches.",
    ],
    [
      { fits: 4, decides: 3 },
      "Decides 3 rows. An earlier pattern already decides 1 more row that matches.",
    ],
    [
      { fits: 5, decides: 3 },
      "Decides 3 rows. An earlier pattern already decides 2 more rows that match.",
    ],
  ])("what a pattern does: %o", (use, text) => {
    expect(whatPatternDoes(use)).toBe(text);
  });

  test("every line has its own id, also after one was removed", () => {
    const three = withNewPattern(withNewPattern(withNewPattern([])));

    const ids = withNewPattern(three.slice(1)).map((one) => one.id);

    expect(ids).toEqual([2, 3, 4]);
  });

  test("a line at an end does not move further", () => {
    const two = withNewPattern(withNewPattern([]));

    expect(withMovedPattern(two, 1, -1)).toEqual(two);
    expect(withMovedPattern(two, 2, 1)).toEqual(two);
  });
});
