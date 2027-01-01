import { focusManager } from "@tanstack/react-query";
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Replay } from "@/lib/api";
import { shareOf } from "@/lib/replay";

import { FakeProgram, newFile, openPage, proposal } from "./program";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.session.history_name = "budget.csv";
  program.session.files = [
    { ...newFile("file-1", "october.csv"), account_id: "id-1" },
  ];
});

function month(name: string, ...counts: number[]): Replay["months"][number] {
  const [wrong = 0, right = 0, badly = 0, well = 0, left = 0] = counts;
  return {
    month: name,
    ready_wrong: wrong,
    ready_right: right,
    suggested_wrong: badly,
    suggested_right: well,
    left_to_user: left,
  };
}

function open(changes: Partial<Replay> = {}) {
  program.replay = { ...program.replay, ...changes };
  openPage(program, "#/budget/replay");
}

async function rowsOf(table: string) {
  const rows = within(await screen.findByRole("table", { name: table }));
  return rows
    .getAllByRole("row")
    .map((row) => [...row.children].map((cell) => cell.textContent));
}

describe("the result", () => {
  test("starts with the rows that are ready and wrong", async () => {
    open({
      months: [month("2026-09", 0, 1, 2, 3, 994), month("2026-10", 2, 47, 1)],
    });

    const total = await screen.findByRole("region", { name: "All months" });
    expect(total).toHaveTextContent(/^All months2 ready and wrongOf 50 ready/);
    expect(total).toHaveTextContent("this is 4%");
    expect(await rowsOf("All months together")).toEqual([
      ["", "Rows"],
      ["Ready and wrong", "2"],
      ["Ready and right", "48"],
      ["Suggested and wrong", "3"],
      ["Suggested and right", "3"],
      ["Left to you", "994"],
      ["Compared", "1,050"],
    ]);
    expect(await rowsOf("Rows by month")).toEqual([
      ["Month", "Ready", "Suggested", "Left to you"],
      ["wrong", "right", "wrong", "right"],
      ["2026-09", "0", "1", "2", "3", "994"],
      ["2026-10", "2", "47", "1", "0", "0"],
    ]);
  });

  test("says that it assumes that no choice is corrected", async () => {
    open({ months: [month("2026-10", 1)] });
    expect(
      await screen.findByText(/never correct.*real use can be somewhat better/),
    ).toBeVisible();
  });

  test.each([
    [month("2026-10", 0, 7), "No ready row would have been wrong (7 rows)."],
    [month("2026-10", 0, 0, 0, 0, 7), "No row would have been ready."],
  ])("without a wrong row that is ready", async (one, text) => {
    open({ months: [one] });
    expect(await screen.findByText(text)).toBeVisible();
    expect(screen.getByText("0 ready and wrong")).toBeVisible();
  });

  test("a share is never rounded to nothing or everything", () => {
    expect([0, 1, 5, 995, 999, 1000].map((one) => shareOf(one, 1000))).toEqual([
      "0%",
      "under 1%",
      "1%",
      "over 99%",
      "over 99%",
      "100%",
    ]);
  });
});

describe("the payees that caused it", () => {
  const wrong = [
    { budget_name: "Market", name: "Market", rows: 3, place: "always" },
    { budget_name: "Games", name: "Games", rows: 2, place: "proposed" },
    { budget_name: "Shop", name: "Corner Shop", rows: 1, place: "saved" },
    { budget_name: "Kiosk", name: "Kiosk", rows: 1, place: "nowhere" },
  ] as const;

  async function unfold() {
    const title = await screen.findByText("5 payees caused this");
    expect(title.closest("details")).not.toHaveAttribute("open");
    await userEvent.click(title);
    return within(screen.getByRole("region", { name: "All months" }));
  }

  beforeEach(() => {
    program.proposals.payees = [
      proposal("Later", { texts: [] }),
      proposal("Market"),
      proposal("Games", { texts: [] }),
    ];
    open({
      months: [month("2026-10", 7)],
      wrong_payees: [...wrong],
      wrong_payees_not_shown: 1,
    });
  });

  test("are folded away, and say where they are now", async () => {
    const place = await unfold();
    expect(
      place.getAllByRole("listitem").map((one) => one.textContent),
    ).toEqual([
      "Market (3 rows). An \u201calways\u201d choice is still proposed. You can take it away there.",
      "Games (2 rows). No \u201calways\u201d choice is proposed for it any more.",
      "Corner Shop (1 row). Saved already, so change it on the page Payees.",
      "Kiosk (1 row). Nothing is proposed for it now.",
    ]);
    expect(place.getByText("and 1 more payee")).toBeVisible();
    expect(place.getByRole("link", { name: "Corner Shop" })).toHaveAttribute(
      "href",
      "#/payees",
    );
    expect(place.queryByRole("link", { name: "Kiosk" })).toBeNull();
  });

  test("lead to their proposal, with its details open", async () => {
    const place = await unfold();
    await userEvent.click(place.getByRole("link", { name: "Market" }));
    expect(
      await screen.findByRole("checkbox", { name: /^Market/ }),
    ).toHaveFocus();
    expect(
      screen.getByRole("button", { name: "Change Market" }),
    ).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByRole("button", { name: "Change Later" }),
    ).toHaveAttribute("aria-expanded", "false");
    // The browser saves addresses, so the name is not in it.
    expect(window.location.hash).toBe("#/budget/payees");
  });

  test("lead to it also if it cannot be ticked, but only once", async () => {
    const place = await unfold();
    await userEvent.click(place.getByRole("link", { name: "Games" }));
    const change = await screen.findByRole("button", { name: "Change Games" });
    expect(change).toHaveFocus();

    await userEvent.click(
      screen.getByRole("link", { name: "Back to the export" }),
    );
    await screen.findByRole("heading", { name: "Learn from a budget" });
    window.location.hash = "#/budget/payees";
    expect(
      await screen.findByRole("button", { name: "Change Games" }),
    ).toHaveAttribute("aria-expanded", "false");
  });
});

describe("rules", () => {
  test("that caused wrong rows are named, apart from the payees", async () => {
    open({
      months: [month("2026-10", 4)],
      wrong_rules: [
        { id: "1", name: "Large amounts", rows: 3 },
        { id: "2", name: "Snacks", rows: 1 },
      ],
    });
    const title = await screen.findByText("2 rules caused this");
    expect(title.closest("details")).not.toHaveAttribute("open");
    await userEvent.click(title);
    const place = within(screen.getByRole("region", { name: "All months" }));
    expect(
      place.getAllByRole("listitem").map((one) => one.textContent),
    ).toEqual(["Large amounts (3 rows)", "Snacks (1 row)"]);
    expect(screen.queryByText(/payees? caused this/)).toBeNull();
  });

  test("count as they are now, and the page says what that means", async () => {
    open({ months: [month("2026-10", 0)] });
    expect(
      await screen.findByText(/but your rules do, as they are now/),
    ).toBeVisible();
    expect(
      await screen.findByText(/can look better than real use/),
    ).toBeVisible();
    expect(screen.queryByText(/caused this/)).toBeNull();
  });
});

describe("when the test runs", () => {
  test("each time the page opens, not when the user comes back to the tab", async () => {
    open({ months: [month("2026-10", 1)] });
    await screen.findByText("1 ready and wrong");
    expect(program.replays).toBe(1);

    act(() => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
      window.dispatchEvent(new Event("online"));
    });
    await userEvent.click(
      screen.getByRole("link", { name: "Back to the export" }),
    );
    await screen.findByRole("heading", { name: "Learn from a budget" });
    expect(program.replays).toBe(1);

    // Something was saved on another page.
    program.replay.months = [month("2026-10", 2)];
    window.location.hash = "#/budget/replay";
    expect(await screen.findByText("2 ready and wrong")).toBeVisible();
    expect(program.replays).toBe(2);
    focusManager.setFocused(undefined);
  });
});

describe("what is not compared", () => {
  test("has its numbers, and how many would have been ready", async () => {
    open({
      months: [month("2026-10", 0, 7)],
      not_compared: [
        { reason: "transfer", rows: 1200, ready: 3 },
        { reason: "cash", rows: 4, ready: 0 },
      ],
      files_not_counted: 1,
    });

    expect(await rowsOf("Rows that are not compared")).toEqual([
      ["Reason", "Rows", "Would have been ready"],
      ["Transfers in the budget", "1,200", "3"],
      ["Cash: the test does not know your payee for it", "4", "0"],
    ]);
    expect(
      screen.getByText(/For 1,204 rows.*3 of them would have been ready/),
    ).toBeVisible();
    expect(screen.getByText(/1 bank file is not tested/)).toBeVisible();
    expect(
      screen.queryByRole("link", { name: "Decide about the category names" }),
    ).toBeNull();
  });

  test("leads to the category names if some are not decided", async () => {
    open({ not_compared: [{ reason: "name_not_decided", rows: 1, ready: 0 }] });
    expect(
      await screen.findByRole("link", {
        name: "Decide about the category names",
      }),
    ).toHaveAttribute("href", "#/budget/categories");
    expect(
      screen.getByText("No row could be compared with your budget."),
    ).toBeVisible();
    expect(
      screen.getByText(/None of them would have been ready/),
    ).toBeVisible();
    expect(screen.queryByRole("region", { name: "All months" })).toBeNull();
  });
});

describe("the page", () => {
  test("is reached from the export and leads back", async () => {
    program.replay.months = [month("2026-10", 1, 7)];
    openPage(program, "#/budget");
    await userEvent.click(
      await screen.findByRole("link", { name: "Test with your past" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Test with your past" }),
    ).toHaveFocus();
    await screen.findByRole("region", { name: "By month" });
    await userEvent.click(
      screen.getByRole("link", { name: "Back to the export" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Learn from a budget" }),
    ).toHaveFocus();
  });

  test("says what is missing without bank rows", async () => {
    open({ files_not_counted: 2 });
    expect(await screen.findByText(/no bank rows to test/)).toBeVisible();
    expect(screen.getByText(/2 bank files are not tested/)).toBeVisible();
  });

  test("says that no export is open", async () => {
    program.session.history_name = null;
    open();
    expect(
      await screen.findByText("No export of a budget is open."),
    ).toBeVisible();
  });

  test("has no accessibility problems", async () => {
    open({
      months: [month("2026-10", 1, 7)],
      not_compared: [{ reason: "name_not_decided", rows: 1, ready: 0 }],
    });
    await screen.findByRole("region", { name: "By month" });
    const { violations } = await axe.run(document.body, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  });
});
