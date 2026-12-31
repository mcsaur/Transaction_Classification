import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { describe, expect, test, vi } from "vitest";

import type { Account, ReviewRow } from "@/lib/api";
import { typeOf } from "@/lib/correction";
import {
  describeCategory,
  needsOwnLook,
  showSigned,
  whatWasUndone,
} from "@/lib/review";

import {
  FakeProgram,
  incompleteRow,
  newFile,
  openPage,
  refuse,
  reviewRow,
  menuLink,
} from "./program";

const ACCOUNT: Account = {
  id: "id-1",
  reference_key: "example-main",
  name: "Example main",
  institution: "Example Bank",
  currency_code: "CAD",
  changeover_date: null,
  is_imported: true,
  is_active: true,
  revision: 1,
};

const FOOD = { id: "food", name: "Food", parent_name: null };
const CHANGED = /something else changed in the meantime/;

function programWith(...rows: ReviewRow[]): FakeProgram {
  const program = new FakeProgram();
  program.accounts = [ACCOUNT];
  program.review = rows;
  return program;
}

function button(name: string | RegExp) {
  return screen.getByRole("button", { name });
}

function row(id: string) {
  return screen.getByRole("checkbox", {
    name: new RegExp(`^Select EXAMPLE STORE ${id},`),
  });
}

function openPageNamed(name: string) {
  return userEvent.click(menuLink(name));
}

function shownRows() {
  return within(screen.getByRole("region", { name: /row/i }))
    .queryAllByRole("checkbox")
    .map(
      (one) => /STORE (\w+)/.exec(one.getAttribute("aria-label") ?? "")?.[1],
    );
}

/** Buttons keep the focus while the program works, so they are only marked as disabled. */
function isDisabled(one: HTMLElement) {
  return one.getAttribute("aria-disabled") === "true";
}

describe("the list", () => {
  test("shows what the program found, and why", async () => {
    openPage(
      programWith(reviewRow("1", { bank_category: "Groceries" })),
      "#/review",
    );
    const item = (await screen.findByText("EXAMPLE STORE 1")).closest("li");
    expect(item).toHaveTextContent("-3.50 CAD");
    expect(item).toHaveTextContent("Example main");
    expect(item).toHaveTextContent("Cleaned up: example store");
    expect(item).toHaveTextContent("The bank's category: Groceries");
    expect(item).toHaveTextContent("Needs review");
    expect(item).toHaveTextContent(
      "Spending. Assumed to be spending, because money went out.",
    );
    expect(item).toHaveTextContent(
      'Payee: Example Store. The name starts with "example".',
    );
    expect(item).toHaveTextContent("Suggested category: Food: Snacks.");
  });

  test("shows what the user confirmed instead of what was found", async () => {
    openPage(
      programWith(
        reviewRow("1", {
          state: "confirmed",
          decision: {
            type: "refund",
            payee: { id: null, name: "Someone Else" },
            category: FOOD,
          },
        }),
      ),
      "#/review",
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "Confirmed: 1" }),
    );
    expect(await screen.findByText("Refund.")).toBeVisible();
    expect(
      screen.getByText("Payee: Someone Else (only for this row)."),
    ).toBeVisible();
    expect(screen.getByText("Category: Food.")).toBeVisible();
    expect(screen.queryByText(/Example Store/)).toBeNull();
  });

  test("says why a row came back, and that a payee is asked about", async () => {
    openPage(
      programWith(
        reviewRow("1", { returned_because: "payee_deleted" }),
        reviewRow("2", { returned_because: "category_deleted" }),
        reviewRow("3", { asks_each_time: true }),
      ),
      "#/review",
    );
    expect(
      await screen.findByText("Back in review, because its payee was deleted."),
    ).toBeVisible();
    expect(
      screen.getByText("Back in review, because its category was deleted."),
    ).toBeVisible();
    expect(
      screen.getAllByText(/You are asked about this payee each time\./),
    ).toHaveLength(1);
  });

  test("lists confirmed rows before the changeover date separately", async () => {
    openPage(
      programWith(
        reviewRow("1", { state: "confirmed" }),
        reviewRow("2", { state: "confirmed", is_before_changeover: true }),
        reviewRow("3", {
          state: "before_changeover",
          is_before_changeover: true,
          can_be_confirmed: false,
        }),
      ),
      "#/review",
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "Confirmed: 1" }),
    );
    await waitFor(() => {
      expect(shownRows()).toEqual(["1"]);
    });
    expect(screen.queryByText(/Won't be exported/)).toBeNull();

    await userEvent.click(button("Confirmed, not exported: 1"));
    expect(
      await screen.findByText("Won't be exported: before the changeover date"),
    ).toBeVisible();
    expect(shownRows()).toEqual(["2"]);

    // Nothing can be decided about a row that is only too old.
    await userEvent.click(button("Before changeover: 1"));
    await screen.findByText("EXAMPLE STORE 3");
    expect(shownRows()).toEqual([]);
    expect(screen.queryByRole("button", { name: /STORE 3/ })).toBeNull();
    expect(button("All: 3")).toHaveAttribute("aria-pressed", "false");
  });

  test("says that there is nothing to review yet", async () => {
    openPage(new FakeProgram(), "#/review");
    expect(
      await screen.findByText(/There are no rows to review/),
    ).toBeVisible();
    expect(
      screen.getByRole("link", { name: "Open bank files" }),
    ).toHaveAttribute("href", "#/");
  });

  test("says that the program does not answer", async () => {
    const program = programWith();
    program.onReadRows = () => Promise.reject(new TypeError());
    openPage(program, "#/review");
    expect(await screen.findByText(/The rows cannot be shown\./)).toBeVisible();
  });
});

describe("filters", () => {
  test("ask the program, with the name in the body and never in the address", async () => {
    const program = programWith(reviewRow("1"), reviewRow("2"));
    program.payees = [];
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    await userEvent.type(
      screen.getByRole("searchbox", { name: "Search in texts and payees" }),
      " STORE 2 ",
    );
    await waitFor(() => {
      expect(shownRows()).toEqual(["2"]);
    });
    expect(program.searches.at(-1)).toEqual({
      state: "needs_review",
      text: "STORE 2",
      offset: 0,
      limit: 100,
      pairs_as_one: true,
    });
    expect(screen.getByText("More filters")).toHaveTextContent(
      /^More filters$/,
    );
    // Not every key asks the program.
    expect(program.searches.length).toBeLessThan(5);
    expect(window.location.href).not.toContain("STORE");
  });

  test("send only what is chosen", async () => {
    const program = programWith(reviewRow("1"));
    openPage(program, "#/review");
    await userEvent.click(await screen.findByText("More filters"));
    const choose = (label: string, value: string) =>
      userEvent.selectOptions(screen.getByLabelText(label), value);
    await choose("Account", "Example main");
    await choose("Type", "Refund");
    await choose("Missing", "Without a category");
    await userEvent.type(screen.getByLabelText("From"), "2026-10-01");
    await userEvent.type(screen.getByLabelText("To"), "2026-10-31");
    await waitFor(() => {
      expect(program.searches.at(-1)).toEqual({
        state: "needs_review",
        account_id: "id-1",
        type: "refund",
        has_category: false,
        first_date: "2026-10-01",
        last_date: "2026-10-31",
        offset: 0,
        limit: 100,
        pairs_as_one: true,
      });
    });
    expect(screen.getByText("More filters (5 in use)")).toBeVisible();

    await choose("Missing", "Without a payee");
    await userEvent.click(button("All: 1"));
    await waitFor(() => {
      expect(program.searches.at(-1)).toMatchObject({ has_payee: false });
    });
    expect(program.searches.at(-1)).not.toHaveProperty("has_category");
    expect(program.searches.at(-1)).not.toHaveProperty("state");
  });

  test("a text can be as long as the program accepts, and waits for a pause", async () => {
    const program = programWith(reviewRow("1"));
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    for (const name of ["Search in texts and payees", "The bank's category"])
      expect(screen.getByLabelText(name)).toHaveAttribute("maxlength", "200");
    await userEvent.type(
      screen.getByLabelText("The bank's category"),
      "Groceries",
    );
    await waitFor(() => {
      expect(program.searches.at(-1)?.bank_category).toBe("Groceries");
    });
    expect(program.searches.length).toBeLessThan(5);
  });

  test("start at the first row again", async () => {
    const program = programWith(
      ...Array.from({ length: 101 }, (_, n) => reviewRow(String(n + 1))),
    );
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: "Next rows" }),
    );
    await screen.findByText("EXAMPLE STORE 101");
    await userEvent.click(button("All: 101"));
    await waitFor(() => {
      expect(program.searches.at(-1)).toEqual({
        offset: 0,
        limit: 100,
        pairs_as_one: true,
      });
    });
  });

  test("end the selection, so nobody confirms rows that are not shown", async () => {
    const program = programWith(reviewRow("1"), reviewRow("2"));
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    await userEvent.click(row("1"));
    await userEvent.click(button("All: 2"));
    await waitFor(() => {
      expect(row("1")).not.toBeChecked();
    });
  });

  test("a long list has parts, and a part that became empty is left", async () => {
    const program = programWith(
      ...Array.from({ length: 101 }, (_, n) => reviewRow(String(n + 1))),
    );
    openPage(program, "#/review");
    expect(
      await screen.findByRole("heading", { name: "Rows 1 to 100 of 101" }),
    ).toBeVisible();
    expect(isDisabled(button("Previous rows"))).toBe(true);

    await userEvent.click(button("Next rows"));
    expect(
      await screen.findByRole("heading", { name: "Rows 101 to 101 of 101" }),
    ).toHaveFocus();
    await waitFor(() => {
      expect(isDisabled(button("Next rows"))).toBe(true);
    });
    await userEvent.click(button("Confirm: EXAMPLE STORE 101"));
    expect(
      await screen.findByRole("heading", { name: "100 rows" }),
    ).toBeVisible();
    expect(program.searches.at(-1)?.offset).toBe(0);
  });
});

describe("decisions", () => {
  test("one row", async () => {
    const program = programWith(reviewRow("1"), reviewRow("2"));
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: "Confirm: EXAMPLE STORE 1" }),
    );
    expect(await screen.findByText("1 row confirmed.")).toBeVisible();
    expect(program.decisions).toEqual([
      { decision: { row_ids: ["1"], action: "confirm" }, revision: '"1"' },
    ]);
    expect(shownRows()).toEqual(["2"]);
    expect(button("Needs review: 1")).toBeVisible();
    expect(button("Confirmed: 1")).toBeVisible();
  });

  test("an incomplete row cannot be confirmed, but left out or marked", async () => {
    const program = programWith(incompleteRow("1"));
    openPage(program, "#/review");
    await screen.findByText("No payee yet. The bank calls it Bank's Store.");
    expect(screen.queryByRole("button", { name: /^Confirm: / })).toBeNull();
    await userEvent.click(button("Leave out: EXAMPLE STORE 1"));
    expect(await screen.findByText("1 row left out.")).toBeVisible();

    await userEvent.click(button("Left out: 1"));
    await userEvent.click(
      await screen.findByRole("button", { name: "Put back: EXAMPLE STORE 1" }),
    );
    expect(await screen.findByText("1 row put back.")).toBeVisible();
    await userEvent.click(button("Needs review: 1"));
    await userEvent.click(
      await screen.findByRole("button", {
        name: "Mark as unknown: EXAMPLE STORE 1",
      }),
    );
    expect(await screen.findByText("1 row marked as unknown.")).toBeVisible();
  });

  test("many rows are one step: only complete ones, without payees that are asked about", async () => {
    const program = programWith(
      reviewRow("1"),
      reviewRow("2"),
      incompleteRow("3"),
      reviewRow("4", { asks_each_time: true }),
    );
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    expect(isDisabled(button("Confirm"))).toBe(true);
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Select all on this page" }),
    );
    expect(row("3")).toBeChecked();
    expect(row("4")).not.toBeChecked();
    expect(
      screen.getByText("3 rows selected, 1 can't be confirmed"),
    ).toBeVisible();
    expect(
      screen.getByText(/1 selected row cannot be confirmed/),
    ).toBeVisible();
    expect(
      screen.getByText(/1 row with a payee that you are asked/),
    ).toBeVisible();

    await userEvent.click(button("Confirm (2)"));
    expect(await screen.findByText("2 rows confirmed.")).toBeVisible();
    expect(program.decisions.map((one) => one.decision.row_ids)).toEqual([
      ["1", "2"],
    ]);
    // What is left stays selected.
    expect(row("3")).toBeChecked();

    // The user can still take such a payee along on purpose.
    await userEvent.click(row("4"));
    await userEvent.click(button("Confirm (1)"));
    await waitFor(() => {
      expect(program.decisions.at(-1)?.decision.row_ids).toEqual(["4"]);
    });
  });

  test("select all also takes the selection away", async () => {
    openPage(
      programWith(reviewRow("1"), reviewRow("2", { asks_each_time: true })),
      "#/review",
    );
    await screen.findByText("EXAMPLE STORE 1");
    const all = screen.getByRole("checkbox", { name: /Select all/ });
    await userEvent.click(row("2"));
    await userEvent.click(all);
    expect(screen.getByText("2 rows selected")).toBeVisible();
    await userEvent.click(all);
    expect(screen.getByText("0 rows selected")).toBeVisible();
  });

  test("undo", async () => {
    const program = programWith(reviewRow("1"));
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    expect(isDisabled(button("Undo"))).toBe(true);
    await userEvent.click(row("1"));
    await userEvent.click(button("Confirm (1)"));
    await screen.findByText("No row fits.");
    await userEvent.click(button("Undo"));
    expect(await screen.findByText("Undone for 1 row.")).toBeVisible();
    expect(shownRows()).toEqual(["1"]);
    expect(row("1")).not.toBeChecked();
    expect(isDisabled(button("Undo"))).toBe(true);
  });

  test("a decision and undoing say which refunds go back to review", async () => {
    const program = programWith(reviewRow("1"));
    program.refundsBack = 1;
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    await userEvent.click(button("Confirm: EXAMPLE STORE 1"));
    expect(
      await screen.findByText(
        "1 row confirmed. 1 refund goes back to review, because its purchase now has another category than your choice or rule gives.",
      ),
    ).toBeVisible();
    program.refundsBack = 2;
    await userEvent.click(button("Undo"));
    expect(
      await screen.findByText(
        "Undone for 1 row. 2 refunds go back to review, because their purchases now have another category than your choice or rule gives.",
      ),
    ).toBeVisible();
  });

  test("nothing can be decided twice while the program works", async () => {
    const program = programWith(reviewRow("1"), reviewRow("2"));
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    let answer: (() => void) | undefined;
    program.onReadRows = () =>
      new Promise((resolve) => {
        answer = () => {
          program.onReadRows = null;
          resolve(Response.json({}, { status: 500 }));
        };
      });
    await userEvent.click(button("Confirm: EXAMPLE STORE 1"));
    await waitFor(() => {
      expect(answer).toBeDefined();
    });
    expect(isDisabled(button("Confirm: EXAMPLE STORE 2"))).toBe(true);
    await userEvent.click(button("Confirm: EXAMPLE STORE 2"));
    expect(program.decisions).toHaveLength(1);
    answer?.();
    // The list could not be renewed. The page says so, and still knows the new revision.
    expect(await screen.findByText(/The list may be old/)).toBeVisible();
    await userEvent.click(button("Confirm: EXAMPLE STORE 2"));
    expect(await screen.findByText("1 row confirmed.")).toBeVisible();
    expect(program.decisions.map((one) => one.revision)).toEqual([
      '"1"',
      '"2"',
    ]);
  });
});

describe("something changed", () => {
  test("in another tab: the page keeps the selection, says so and never decides by itself", async () => {
    const program = programWith(reviewRow("1"), reviewRow("2"), reviewRow("3"));
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    await userEvent.click(row("1"));
    await userEvent.click(row("2"));

    program.review = program.review.map((one) =>
      one.id === "2"
        ? {
            ...one,
            category: {
              reason: "one_possible",
              candidates: [FOOD],
              archived_match: null,
              day: null,
            },
          }
        : one,
    );
    program.somethingChanged();
    await userEvent.click(button("Confirm (2)"));

    expect(await screen.findByText(CHANGED)).toHaveRole("alert");
    expect(screen.getByText(/Suggested category: Food\./)).toBeVisible();
    expect(row("1")).toBeChecked();
    expect(row("2")).toBeChecked();
    expect(row("3")).not.toBeChecked();
    expect(program.decisions).toHaveLength(1);
    expect(program.review.every((one) => one.state === "needs_review")).toBe(
      true,
    );

    await userEvent.click(button("Confirm (2)"));
    expect(await screen.findByText("2 rows confirmed.")).toBeVisible();
    expect(screen.queryByText(CHANGED)).toBeNull();
    expect(program.decisions).toHaveLength(2);
  });

  test("on this page: the next click works", async () => {
    const program = programWith(reviewRow("1"), reviewRow("2"), reviewRow("3"));
    openPage(program, "#/review");
    for (const id of ["1", "2", "3"])
      await userEvent.click(
        await screen.findByRole("button", {
          name: `Confirm: EXAMPLE STORE ${id}`,
        }),
      );
    expect(await screen.findByText("No row fits.")).toBeVisible();
    await userEvent.click(button("Undo"));
    expect(await screen.findByText("Undone for 1 row.")).toBeVisible();
    expect(program.decisions).toHaveLength(3);
    expect(screen.queryByText(CHANGED)).toBeNull();
  });

  test("a payee that was created on another page of this tab: the next click works", async () => {
    const program = programWith(reviewRow("1"));
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    await openPageNamed("Payees");
    await userEvent.click(
      await screen.findByRole("button", { name: "Add payee" }),
    );
    await userEvent.type(screen.getByLabelText("Name"), "Example Books");
    await userEvent.click(button("Save"));
    await waitFor(() => {
      expect(program.payees).toHaveLength(1);
    });
    // The program answers late, so rows that the browser kept would be decided first.
    program.onReadRows = () =>
      new Promise((resolve) => {
        program.onReadRows = null;
        setTimeout(() => {
          resolve(
            program.fetch("/api/v1/session/rows", {
              method: "POST",
              body: "{}",
            }),
          );
        }, 100);
      });
    await openPageNamed("Review");
    await userEvent.click(
      await screen.findByRole("button", { name: "Confirm: EXAMPLE STORE 1" }),
    );
    expect(await screen.findByText("1 row confirmed.")).toBeVisible();
    expect(program.decisions.map((one) => one.revision)).toEqual(['"2"']);
  });

  test("a decision: closing a file afterwards works", async () => {
    const program = programWith(reviewRow("1"));
    program.session = {
      ...program.session,
      files: [newFile("file-1", "a.csv")],
    };
    openPage(program);
    await screen.findByText("a.csv");
    await openPageNamed("Review");
    await userEvent.click(
      await screen.findByRole("button", { name: "Confirm: EXAMPLE STORE 1" }),
    );
    await screen.findByText("1 row confirmed.");
    // The program answers late, so an old state would be used.
    const read = program.onReadSession;
    program.onReadSession = () =>
      new Promise((resolve) => {
        setTimeout(() => {
          resolve(read());
        }, 100);
      });
    await openPageNamed("Start");
    await userEvent.click(
      await screen.findByRole("button", { name: "Close a.csv" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Open your bank files" }),
    ).toBeVisible();
  });

  test.each([
    ["OLD_REVISION", 412, CHANGED],
    ["START_AGAIN", 401, /Start the program again/],
    ["UNEXPECTED_ERROR", 500, /The window of the program/],
  ])("%s is explained", async (code, status, text) => {
    const program = programWith(reviewRow("1"));
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    const answer = program.fetch.getMockImplementation();
    program.fetch.mockImplementation((path, init) =>
      typeof path === "string" && path.endsWith("/decisions")
        ? Promise.resolve(refuse(status, code))
        : (answer?.(path, init) ?? Promise.reject(new Error())),
    );
    await userEvent.click(button("Confirm: EXAMPLE STORE 1"));
    expect(await screen.findByText(text)).toHaveRole("alert");
    expect(screen.queryByText("1 row confirmed.")).toBeNull();
    // It stays until the next action, or until the user closes it.
    await userEvent.click(button("All: 1"));
    expect(screen.getByText(text)).toBeVisible();
    await userEvent.click(button("Close message"));
    expect(screen.queryByText(text)).toBeNull();
  });
});

describe("without a mouse", () => {
  test("the whole review works, and the focus moves on to the next row", async () => {
    const program = programWith(reviewRow("1"), reviewRow("2"), reviewRow("3"));
    openPage(program, "#/review");
    await screen.findByText("EXAMPLE STORE 1");
    const tabTo = async (wanted: HTMLElement) => {
      for (let n = 0; n < 60 && document.activeElement !== wanted; n += 1)
        await userEvent.tab();
      expect(wanted).toHaveFocus();
    };

    await tabTo(button("Confirm: EXAMPLE STORE 2"));
    await userEvent.keyboard("{Enter}");
    await screen.findByText("1 row confirmed.");
    // The row and its button are gone. The next row is at the same place.
    await waitFor(() => {
      expect(row("3")).toHaveFocus();
    });

    // The last row is gone too: the one before it.
    await tabTo(button("Confirm: EXAMPLE STORE 3"));
    await userEvent.keyboard("{Enter}");
    await waitFor(() => {
      expect(row("1")).toHaveFocus();
    });
    await userEvent.keyboard(" ");
    expect(row("1")).toBeChecked();

    await tabTo(button("Leave out: EXAMPLE STORE 1"));
    await userEvent.keyboard("{Enter}");
    await screen.findByText("No row fits.");
    await waitFor(() => {
      expect(button("Needs review: 0")).toHaveFocus();
    });

    await tabTo(button("Undo"));
    await userEvent.keyboard("{Enter}");
    await screen.findByText("Undone for 1 row.");
    expect(button("Undo")).toHaveFocus();
  });
});

describe("UI-02", () => {
  // Contrast needs a real browser. UI-01 calculates it for the same colors.
  const RULES = { rules: { "color-contrast": { enabled: false } } };

  test.each(
    (["harbor", "evergreen", "plum"] as const).flatMap((theme) =>
      (["light", "dark"] as const).map((mode) => [theme, mode] as const),
    ),
  )("axe-core finds no problem in %s, %s", async (theme, color_mode) => {
    const program = programWith(
      reviewRow("1"),
      incompleteRow("2"),
      reviewRow("3", { state: "confirmed", is_before_changeover: true }),
      reviewRow("4", { state: "left_out" }),
      reviewRow("5", { state: "marked_unknown", asks_each_time: true }),
      reviewRow("6", {
        state: "before_changeover",
        is_before_changeover: true,
      }),
    );
    program.saved = { ...program.saved, theme, color_mode };
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: "All: 6" }),
    );
    await userEvent.click(screen.getByText("More filters"));
    await screen.findByText("EXAMPLE STORE 6");
    await userEvent.click(row("1"));

    const { violations, passes } = await axe.run(document, RULES);
    expect(violations.map(({ id, nodes }) => [id, nodes[0]?.html])).toEqual([]);
    expect(passes.length).toBeGreaterThan(10);
  });
});

describe("in words", () => {
  test.each<[Omit<ReviewRow["category"], "archived_match" | "day">, string]>([
    [
      { reason: "one_possible", candidates: [FOOD] },
      "Suggested category: Food. It is the only one of this payee that suits the type.",
    ],
    [
      {
        reason: "several_possible",
        candidates: [FOOD, { id: "2", name: "Pets", parent_name: "Home" }],
      },
      "No category yet: several of this payee suit the type (Food, Home: Pets).",
    ],
    [
      { reason: "no_payee", candidates: [] },
      "No category yet, because the payee is not known.",
    ],
    [
      { reason: "type_unknown", candidates: [] },
      "No category yet, because the type is not known.",
    ],
    [
      { reason: "none_chosen", candidates: [] },
      "No category yet: this payee has no possible categories.",
    ],
    [
      { reason: "none_suitable", candidates: [] },
      "No category yet: no possible category of this payee suits the type.",
    ],
  ])("%o", (found, sentence) => {
    const category = { ...found, archived_match: null, day: null };
    expect(describeCategory(reviewRow("1", { category }))).toBe(sentence);
  });

  const refundOf = (
    reason: ReviewRow["category"]["reason"],
    day: string | null = null,
  ) => ({ reason, candidates: [FOOD], archived_match: null, day });
  const BOUGHT = "You bought something for the same amount here on 2 October.";
  const NO_TYPE = "No category yet, because the type is not known.";

  test("a refund says what it pays back", () => {
    vi.setSystemTime(new Date("2026-12-24T12:00:00"));
    const said = (category: ReviewRow["category"]) =>
      describeCategory(reviewRow("1", { category }));
    expect(said(refundOf("same_purchase", "2026-10-02"))).toBe(
      `Suggested category: Food. ${BOUGHT}`,
    );
    expect(said(refundOf("purchase_choice", "2026-10-02"))).toBe(
      "Suggested category: Food. You chose it for purchases here on 2 October.",
    );
    const PETS = { id: "2", name: "Pets", parent_name: null };
    const several = { ...refundOf("several_purchases") };
    expect(said({ ...several, candidates: [FOOD, PETS] })).toBe(
      "No category yet: you bought something for the same amount here in several categories (Food, Pets).",
    );
    vi.useRealTimers();
  });

  test("a row of an unknown type says what it would be as a refund", () => {
    vi.setSystemTime(new Date("2026-12-24T12:00:00"));
    const category = { ...refundOf("type_unknown"), candidates: [] };
    const as_refund = refundOf("same_purchase", "2026-10-02");
    expect(describeCategory(reviewRow("1", { category, as_refund }))).toBe(
      `${NO_TYPE} If it is a refund: Food. ${BOUGHT}`,
    );
    vi.useRealTimers();
  });

  test("a purchase and a choice that differ are both shown", () => {
    vi.setSystemTime(new Date("2026-12-24T12:00:00"));
    const row = reviewRow("1", {
      type: "refund",
      category: refundOf("same_purchase", "2026-10-02"),
      choice: {
        id: "choice",
        type: "refund",
        category: { id: "fun", name: "Fun", parent_name: null },
        is_for_account: false,
        created_on: "2026-10-01",
        effect: "other_purchase",
      },
    });
    expect(describeCategory(row)).toBe(
      `Suggested category: Food. ${BOUGHT} Your choice is different: you chose Fun for Example Store on 1 October.`,
    );
    expect(needsOwnLook(row)).toBe(true);
    expect(typeOf({ ...row, type: "unknown" })).toBe("refund");
    vi.useRealTimers();
  });

  test("amounts show whether money came in", () => {
    const shown = ["-1234.50", "1234.50", "0.00"].map((amount) =>
      showSigned(reviewRow("1", { amount })),
    );
    expect(shown).toEqual(["-1,234.50 CAD", "+1,234.50 CAD", "0.00 CAD"]);
  });

  test("undoing says which rows could not get their decision back", () => {
    expect(whatWasUndone(3, 1)).toBe(
      "Undone for 3 rows. 1 row went back to review, because the payee or the category was deleted.",
    );
  });
});
