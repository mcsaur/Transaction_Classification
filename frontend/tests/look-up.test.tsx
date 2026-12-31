import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import type { Payee, ReviewRow } from "@/lib/api";
import { openSearch, wordsToLookUp } from "@/lib/look-up";

import { FakeProgram, incompleteRow, openPage, reviewRow } from "./program";

const BANKS_STORE: Payee = {
  id: "payee-9",
  name: "Bank's Store",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  revision: 1,
  aliases: [],
  category_ids: [],
};

const PATTERN: NonNullable<ReviewRow["type_reason"]["pattern"]> = {
  field: "original_description",
  op: "starts_with",
  value: "EXAMPLE",
  direction: null,
  ask_each_time: false,
  suggested_kind: null,
};

function row(other: Partial<ReviewRow> = {}): ReviewRow {
  return { ...incompleteRow("1"), ...other };
}

function withPattern(other: Partial<typeof PATTERN>): Partial<ReviewRow> {
  return {
    type_reason: {
      source: "profile_pattern",
      direction: "money_out",
      pattern: { ...PATTERN, ...other },
    },
  };
}

// SEC-13
describe("the search words", () => {
  test.each([
    ["example store", "example store"],
    ["example store 0421", "example store"],
    ["example*1234567 anytown", "example anytown"],
    ["example 555-123-4567", "example"],
    ["example 1234 5678 store", "example store"],
    ["example 12.50 store 1,234.56", "example store"],
    ["example 4.50", "example"],
    // Part of a name.
    ["7-example 24/7", "7-example 24/7"],
    ["store 123", "store 123"],
    // Nothing is left, so the user types them.
    ["12345678", ""],
  ])("%s starts as %s", (cleaned_text, words) => {
    expect(wordsToLookUp([row({ cleaned_text })], [])).toBe(words);
  });

  test("come only from the cleaned name", () => {
    const words = wordsToLookUp(
      [
        row({
          original_text: "POS EXAMPLE STORE 998877 ANYTOWN",
          cleaned_text: "example store",
          bank_payee: "Bank Name Anytown",
          amount: "-12.34",
        }),
      ],
      [],
    );
    expect(words).toBe("example store");
  });

  test("are never very long", () => {
    const cleaned_text = "example ".repeat(100);
    expect(wordsToLookUp([row({ cleaned_text })], [])).toHaveLength(100);
  });
});

// SEC-13
describe("there is no button", () => {
  test.each<[string, Partial<ReviewRow>]>([
    ["for a person", withPattern({ suggested_kind: "person" })],
    [
      "for a text that is asked about each time",
      withPattern({ ask_each_time: true }),
    ],
    ["for a payee that is asked about each time", { asks_each_time: true }],
    ["for a possible transfer", { type: "transfer_candidate" }],
    [
      "for cash",
      { payee: { reason: "no_cash_payee", candidates: [], text: null } },
    ],
    [
      "if several payees fit",
      { payee: { reason: "several_texts", candidates: [], text: null } },
    ],
    ["for a known payee", { payee: reviewRow("1").payee }],
    ["for a row that is left out", { state: "left_out" }],
    ["for a confirmed row", { state: "confirmed" }],
  ])("%s", (_, other) => {
    expect(wordsToLookUp([row()], [])).toBe("example store");
    expect(wordsToLookUp([row(other)], [])).toBeNull();
    // One such row among others is enough.
    expect(wordsToLookUp([row(), row(other)], [])).toBeNull();
  });

  test("if a saved payee has this name", () => {
    expect(wordsToLookUp([row()], [BANKS_STORE])).toBeNull();
  });

  test("for rows with different names, or without rows", () => {
    const other = row({ cleaned_text: "another store" });
    expect(wordsToLookUp([row(), other], [])).toBeNull();
    expect(wordsToLookUp([], [])).toBeNull();
  });

  test("but a row that is marked as unknown has one", () => {
    expect(wordsToLookUp([row({ state: "marked_unknown" })], [])).toBe(
      "example store",
    );
  });

  test("and a text of the layout that is about a store has one", () => {
    expect(wordsToLookUp([row(withPattern({}))], [])).toBe("example store");
  });
});

// SEC-13
describe("looking up", () => {
  const SEARCH = "Search with DuckDuckGo (opens a new tab)";
  let program: FakeProgram;
  const open = vi.fn<typeof window.open>(() => null);

  beforeEach(() => {
    open.mockClear();
    vi.spyOn(window, "open").mockImplementation(open);
    program = new FakeProgram();
    program.review = [row()];
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  function button(name: string | RegExp) {
    return screen.getByRole("button", { name });
  }

  async function lookUp() {
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: "Look up: EXAMPLE STORE 1" }),
    );
    return screen.getByLabelText<HTMLInputElement>("Search words");
  }

  function searched() {
    return open.mock.calls.map(([address, ...how]) => [
      String(address),
      ...how,
    ]);
  }

  test("shows the words first, and sends only what the user left there", async () => {
    const words = await lookUp();
    expect(words).toHaveFocus();
    expect(words).toHaveValue("example store");
    expect(words).toHaveAccessibleDescription(
      /^The search engine gets only these words, and your browser may keep them in its history\./,
    );
    // Nothing is sent, and there is no address that a browser could contact in advance.
    expect(open).not.toHaveBeenCalled();
    expect(document.body.innerHTML).not.toContain("https://");

    await userEvent.clear(words);
    await userEvent.type(words, " café & bar? #1 ");
    expect(open).not.toHaveBeenCalled();
    await userEvent.click(button(SEARCH));
    expect(searched()).toEqual([
      [
        "https://duckduckgo.com/?q=caf%C3%A9+%26+bar%3F+%231",
        "_blank",
        "noopener,noreferrer",
      ],
    ]);
    // The program itself was not asked, and nothing was decided.
    expect(program.decisions).toEqual([]);
  });

  test("asks for words if there are none", async () => {
    const words = await lookUp();
    await userEvent.clear(words);
    await userEvent.click(button(SEARCH));
    expect(screen.getByText("Enter what to search for.")).toBeVisible();
    expect(words).toHaveFocus();
    expect(open).not.toHaveBeenCalled();
    await userEvent.type(words, "x");
    expect(screen.queryByText("Enter what to search for.")).toBeNull();
  });

  test("closes with the same button", async () => {
    await lookUp();
    const toggle = button("Look up: EXAMPLE STORE 1");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByLabelText("Search words")).toBeNull();
  });

  test("in the form, Enter searches and does not confirm the row", async () => {
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: /^Correct: / }),
    );
    const form = await screen.findByRole("form");
    const toggles = await screen.findAllByRole("button", { name: /^Look up/ });
    const inForm = toggles.find((one) => form.contains(one));
    expect(inForm).toBeDefined();
    if (inForm) await userEvent.click(inForm);
    await userEvent.type(screen.getByLabelText("Search words"), " town{Enter}");
    expect(searched().map(([address]) => address)).toEqual([
      "https://duckduckgo.com/?q=example+store+town",
    ]);
    expect(program.decisions).toEqual([]);
    expect(form).toBeVisible();
    // Nothing in the form was checked either.
    expect(screen.queryByText("Choose a payee.")).toBeNull();
  });

  test("a person has no button on the page either", async () => {
    program.review = [row(withPattern({ suggested_kind: "person" }))];
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: /^Correct: / }),
    );
    await screen.findByRole("form");
    expect(screen.queryByRole("button", { name: /^Look up/ })).toBeNull();
  });

  test("has no accessibility problems", async () => {
    await lookUp();
    await waitFor(async () => {
      const { violations } = await axe.run(document.body, {
        rules: { "color-contrast": { enabled: false } },
      });
      expect(violations).toEqual([]);
    });
  });
});

test("the search opens without a way back to this page", () => {
  const open = vi.spyOn(window, "open").mockReturnValue(null);
  openSearch("example");
  expect(open).toHaveBeenCalledExactlyOnceWith(
    new URL("https://duckduckgo.com/?q=example"),
    "_blank",
    "noopener,noreferrer",
  );
  open.mockRestore();
});
