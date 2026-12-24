import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import type { ReviewRow } from "@/lib/api";

import { chosenRow, FakeProgram, openPage, reviewRow } from "./program";

/** The bank's layout says that it may be a transfer, but the user chose spending. */
const OTHER: ReviewRow = chosenRow(
  "2",
  { effect: "other_type" },
  {
    type: "transfer_candidate",
    type_reason: {
      source: "profile_pattern",
      direction: "money_out",
      pattern: {
        field: "original_description",
        op: "starts_with",
        value: "EXAMPLE",
        direction: null,
        ask_each_time: false,
        suggested_kind: null,
      },
    },
  },
);

let program: FakeProgram;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(2026, 11, 24) });
  program = new FakeProgram();
});

afterEach(() => {
  vi.useRealTimers();
});

async function show(...rows: ReviewRow[]) {
  program.review = rows;
  openPage(program, "#/review");
  await userEvent.click(await screen.findByRole("button", { name: /^All: / }));
  return (await screen.findAllByRole("listitem"))
    .filter((one) => one.querySelector("input[type=checkbox]"))
    .map((one) => within(one));
}

function button(name: string | RegExp) {
  return screen.getByRole("button", { name });
}

const selectAll = () => screen.getByLabelText(/Select all/);

test("a ready row says what the user chose and when, and needs no confirmation", async () => {
  const [row] = await show(chosenRow("1"), reviewRow("2"));
  expect(row?.getByText("Ready")).toBeVisible();
  expect(
    row?.getByText("You chose Food: Snacks for Example Store on 15 December."),
  ).toBeVisible();
  expect(row?.getByText(/You chose it for this payee/)).toBeVisible();
  expect(row?.queryByRole("button", { name: /^Confirm/ })).toBeNull();
  for (const name of [/^Correct/, /^Leave out/, /^Mark as unknown/])
    expect(row?.getByRole("button", { name })).toBeVisible();

  await userEvent.click(button("Ready: 1"));
  expect(await screen.findByRole("heading", { name: "1 row" })).toBeVisible();
  expect(program.searches.at(-1)).toMatchObject({ state: "ready" });
});

test.each([
  ["2026-01-01", "1 January"],
  ["2025-12-15", "15 December 2025"],
  ["2027-01-02", "2 January 2027"],
])(
  "the reason names the year only if it is another one: %s",
  async (day, expected) => {
    const [row] = await show(
      chosenRow("1", { created_on: day, is_for_account: true }),
    );
    expect(
      row?.getByText(
        `You chose Food: Snacks for Example Store in this account on ${expected}.`,
      ),
    ).toBeVisible();
  },
);

describe("a row that the bank's layout calls something else", () => {
  test("shows both types and what is filled in", async () => {
    const [row] = await show(OTHER);
    expect(row?.getByText("Needs review")).toBeVisible();
    expect(
      row?.getByText(
        (_, node) =>
          node?.tagName === "LI" &&
          node.textContent ===
            "Your choice: spending. The bank's text looks like a transfer.",
      ),
    ).toBeVisible();
    expect(
      row?.getByText(/^Filled in: you chose Food: Snacks for Example Store on/),
    ).toBeVisible();
  });

  test("names the bank's category if that decided the type", async () => {
    const reason = structuredClone(OTHER.type_reason);
    if (reason.pattern) reason.pattern.field = "bank_category";
    const [row] = await show({ ...OTHER, type_reason: reason });
    expect(
      row?.getByText(/The bank's category looks like a transfer\./),
    ).toBeVisible();
  });

  test("shows only the decision once it is confirmed", async () => {
    const [row] = await show({
      ...OTHER,
      state: "confirmed",
      decision: {
        type: "expense",
        payee: { id: "payee-1", name: "Example Store" },
        category: { id: "food", name: "Snacks", parent_name: "Food" },
      },
    });
    expect(row?.getByText("Spending.")).toBeVisible();
    expect(row?.getByText(/You confirmed it\./)).toBeVisible();
    expect(row?.queryByText(/Your choice|looks like/)).toBeNull();
  });

  test('"Select all" and "Confirm" for many leave it out', async () => {
    await show(reviewRow("1"), OTHER);
    expect(
      screen.getByText(
        /^1 row with another type than you chose for the payee\. "Select all" leaves it out/,
      ),
    ).toBeVisible();
    await userEvent.click(selectAll());
    expect(selectAll()).toBeChecked();
    expect(screen.getByText("1 row selected")).toBeVisible();
    await userEvent.click(button("Confirm (1)"));

    expect(await screen.findByText("1 row confirmed.")).toBeVisible();
    expect(program.decisions.map((one) => one.decision)).toEqual([
      { row_ids: ["1"], action: "confirm" },
    ]);
    expect(program.review[1]?.state).toBe("needs_review");
  });

  test("can still be selected and confirmed by the user", async () => {
    await show(reviewRow("1"), OTHER);
    await userEvent.click(selectAll());
    await userEvent.click(screen.getByLabelText(/^Select EXAMPLE STORE 2/));
    await userEvent.click(button("Confirm (2)"));
    expect(await screen.findByText("2 rows confirmed.")).toBeVisible();
    expect(program.decisions[0]?.decision.row_ids).toEqual(["1", "2"]);
  });

  test("is counted once if the user is also asked each time", async () => {
    await show(
      { ...OTHER, asks_each_time: true },
      chosenRow("3", { effect: "asks_each_time" }, { asks_each_time: true }),
    );
    expect(screen.getByText(/^1 row with another type/)).toBeVisible();
    expect(screen.getByText(/^1 row with a payee that you are/)).toBeVisible();
    expect(selectAll()).toBeDisabled();
  });

  test("opens in the form with the type that the user chose", async () => {
    program.categories = [
      {
        id: "food",
        name: "Snacks",
        description: "",
        template_key: null,
        kind: "expense",
        parent_id: null,
        is_active: true,
        revision: 1,
      },
    ];
    await show(OTHER);
    await userEvent.click(
      screen.getByRole("button", { name: /^Correct: EXAMPLE STORE 2/ }),
    );
    expect(await screen.findByText(/^Type: Spending\./)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("1 row confirmed.")).toBeVisible();
  });
});

test("a default is filled in, and one click accepts it", async () => {
  const [row] = await show(
    chosenRow("1", { effect: "asks_each_time" }, { asks_each_time: true }),
  );
  expect(row?.getByText("Needs review")).toBeVisible();
  expect(row?.getByText(/^Filled in: you chose/)).toBeVisible();
  expect(
    row?.getByText(/You are asked about this payee each time/),
  ).toBeVisible();
  await userEvent.click(
    screen.getByRole("button", { name: /^Confirm: EXAMPLE STORE 1/ }),
  );
  expect(await screen.findByText("1 row confirmed.")).toBeVisible();
});

test("a choice with an archived category says that it is not used", async () => {
  const [row] = await show(chosenRow("1", { effect: "archived" }));
  expect(
    row?.getByText(
      /^Suggested category: .* You chose Food: Snacks for Example Store on 15 December, but it is archived, so your choice is not used\.$/,
    ),
  ).toBeVisible();
  expect(row?.queryByText(/You chose it for this payee/)).toBeNull();
});

test("a ready row that is selected cannot be confirmed", async () => {
  await show(chosenRow("1"));
  await userEvent.click(selectAll());
  expect(button("Confirm")).toHaveAttribute("aria-disabled", "true");
  expect(screen.getByText(/it is ready or decided already/)).toBeVisible();
});
