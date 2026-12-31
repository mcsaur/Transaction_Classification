import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import type { ReviewRow } from "@/lib/api";

import { FakeProgram, openPage, reviewRow, ruledRow } from "./program";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
});

async function show(...rows: ReviewRow[]) {
  program.review = rows;
  openPage(program, "#/review");
  await userEvent.click(await screen.findByRole("button", { name: /^All: / }));
  return (await screen.findAllByRole("listitem"))
    .filter((one) => one.querySelector("input[type=checkbox]"))
    .map((one) => within(one));
}

const TWO: [string, string][] = [
  ["Large", "Groceries"],
  ["Small", "Snacks"],
];
const ALIKE: [string, string][] = [
  ["Large", "Snacks"],
  ["Small", "Snacks"],
];

test.each([
  ["ready", undefined, 'Category: Food: Snacks. Your rule "Snacks" gives it.'],
  [
    "ready",
    ALIKE,
    'Category: Food: Snacks. Your rules "Large" and "Small" give it.',
  ],
  [
    "suggested",
    undefined,
    'Suggested category: Food: Snacks. Your rule "Snacks" gives it.',
  ],
  [
    "asks_each_time",
    undefined,
    'Filled in: Food: Snacks. Your rule "Snacks" gives it.',
  ],
  [
    "disagree",
    TWO,
    'No category yet: your rules disagree. "Large" gives Food: Groceries, "Small" gives Food: Snacks.',
  ],
  [
    "archived",
    undefined,
    'No category yet: your rule "Snacks" gives Food: Snacks, but it is archived.',
  ],
] as const)(
  "a row says which rule decided, and what: %s",
  async (effect, rules, expected) => {
    const [row] = await show(ruledRow("1", effect, {}, rules && [...rules]));
    expect(row?.getByText(expected)).toBeVisible();
    // The rule says nothing about the type.
    expect(row?.queryByText(/You chose it for this payee/)).toBeNull();
  },
);

test("a row that a rule made ready needs no confirmation", async () => {
  const [row] = await show(ruledRow("1"));
  expect(row?.getByText("Ready")).toBeVisible();
  expect(row?.queryByRole("button", { name: /^Confirm/ })).toBeNull();
  expect(row?.getByRole("button", { name: /^Correct/ })).toBeVisible();
});

test("after a decision, only the decision counts", async () => {
  const [row] = await show(
    ruledRow("1", "suggested", {
      state: "confirmed",
      decision: {
        type: "expense",
        payee: { id: "payee-1", name: "Example Store" },
        category: { id: "other", name: "Other", parent_name: null },
      },
    }),
  );
  expect(row?.getByText("Category: Other.")).toBeVisible();
  expect(row?.queryByText(/Your rule/)).toBeNull();
});

test('a refund shows the purchase and the rule, and is left out of "Select all"', async () => {
  const [, row] = await show(
    reviewRow("1"),
    ruledRow("2", "other_purchase", {
      type: "refund",
      amount: "3.50",
      category: {
        reason: "same_purchase",
        candidates: [{ id: "fun", name: "Fun", parent_name: null }],
        archived_match: null,
        day: "2026-10-01",
      },
    }),
  );
  expect(
    row?.getByText(
      /^Suggested category: Fun\. You bought something for the same amount here on 1 October( 2026)?\. Your rule is different: "Snacks" gives Food: Snacks\.$/,
    ),
  ).toBeVisible();
  expect(
    screen.getByText(
      /^1 refund of a purchase with another category than your choice or rule gives\. "Select all" leaves it out/,
    ),
  ).toBeVisible();
  await userEvent.click(screen.getByLabelText(/Select all/));
  expect(screen.getByText("1 row selected")).toBeVisible();
});

test("one click accepts what a rule suggests", async () => {
  await show(ruledRow("1", "suggested"));
  await userEvent.click(
    screen.getByRole("button", { name: /^Confirm: EXAMPLE STORE 1/ }),
  );
  expect(await screen.findByText("1 row confirmed.")).toBeVisible();
});
