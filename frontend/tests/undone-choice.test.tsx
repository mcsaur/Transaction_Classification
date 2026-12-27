import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test } from "vitest";

import type { UndoneChoice } from "@/lib/api";
import { describeUndoneChoice, whatStays } from "@/lib/review";

import { FakeProgram, openPage, reviewRow } from "./program";

const CHOICE: UndoneChoice = {
  payee: { id: "payee-1", name: "Example Store" },
  type: "expense",
  category: { id: "food", name: "Snacks", parent_name: "Food" },
  is_for_account: false,
  replaced: null,
  is_new_payee: true,
  has_new_text: true,
};
const FORMER: NonNullable<UndoneChoice["replaced"]> = {
  type: "fee",
  category: { id: "bank", name: "Bank", parent_name: null },
  is_active: false,
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.review = [reviewRow("1"), reviewRow("2")];
});

const button = (name: string) => screen.getByRole("button", { name });

/** Decides about the first row and takes that back. */
async function undoWith(choice: UndoneChoice | null) {
  program.undoneChoice = choice;
  openPage(program, "#/review");
  await userEvent.click(
    await screen.findByRole("button", { name: "Confirm: EXAMPLE STORE 1" }),
  );
  await screen.findByText("1 row confirmed.");
  await userEvent.click(button("Undo"));
  await screen.findByText("Undone for 1 row.");
}

describe("the choice of a step that was undone", () => {
  test("can be removed", async () => {
    await undoWith(CHOICE);
    expect(
      screen.getByRole("heading", { name: "Remove your choice too?" }),
    ).toBeVisible();
    expect(
      screen.getByText(
        "Your choice for Example Store is still saved: spending, Food: Snacks.",
      ),
    ).toBeVisible();
    expect(
      screen.getByText("The new payee and its text stay on the page Payees."),
    ).toBeVisible();
    // It was undone at once. Only the choice waits for an answer.
    expect(program.choicesTakenBack).toEqual([]);

    await userEvent.click(button("Remove the choice"));

    expect(await screen.findByText("Your choice was removed.")).toBeVisible();
    expect(program.choicesTakenBack).toHaveLength(1);
    expect(screen.queryByText("Remove your choice too?")).toBeNull();
    // In the bar, so that the page does not scroll away.
    expect(screen.getByRole("button", { pressed: true })).toHaveFocus();
    // The new revision is known, so the next decision is not refused.
    await userEvent.click(button("Confirm: EXAMPLE STORE 2"));
    expect(await screen.findByText("1 row confirmed.")).toBeVisible();
  });

  test("can be replaced by the former one", async () => {
    await undoWith({ ...CHOICE, replaced: FORMER, is_new_payee: false });
    expect(
      screen.getByText(
        /It replaced this one: fee, Bank\. It was switched off\./,
      ),
    ).toBeVisible();
    await userEvent.click(button("Bring back the former choice"));
    expect(
      await screen.findByText("Your former choice is back."),
    ).toBeVisible();
  });

  test("can stay", async () => {
    await undoWith(CHOICE);
    await userEvent.click(button("Keep it as it is now"));
    expect(screen.queryByText("Remove your choice too?")).toBeNull();
    // In the bar, so that the page does not scroll away.
    expect(screen.getByRole("button", { pressed: true })).toHaveFocus();
    expect(program.choicesTakenBack).toEqual([]);
  });

  test("is no question any more after the next decision", async () => {
    await undoWith(CHOICE);
    await userEvent.click(button("Leave out: EXAMPLE STORE 2"));
    expect(await screen.findByText("1 row left out.")).toBeVisible();
    expect(screen.queryByText("Remove your choice too?")).toBeNull();
  });

  test("stays a question after a change in another tab", async () => {
    await undoWith(CHOICE);
    program.somethingChanged();
    await userEvent.click(button("Remove the choice"));
    const refusal = /something else changed in the meantime/;
    expect(await screen.findByText(refusal)).toHaveRole("alert");
    // Nothing is repeated by itself. The user asks again, with the new revision.
    expect(program.choicesTakenBack).toHaveLength(1);
    await userEvent.click(button("Remove the choice"));
    expect(await screen.findByText("Your choice was removed.")).toBeVisible();
    expect(screen.queryByText(refusal)).toBeNull();
  });

  test("is no question any more if it is gone already", async () => {
    await undoWith(CHOICE);
    program.onUndoChoice = () =>
      Response.json({ status: 409, code: "NOTHING_TO_UNDO" }, { status: 409 });
    await userEvent.click(button("Remove the choice"));
    expect(await screen.findByText("There is nothing to undo.")).toHaveRole(
      "alert",
    );
    await waitFor(() => {
      expect(screen.queryByText("Remove your choice too?")).toBeNull();
    });
  });

  test("is no question if the step saved none", async () => {
    await undoWith(null);
    expect(screen.queryByRole("heading", { name: /too\?$/ })).toBeNull();
  });
});

test("the texts say what is saved and what stays", () => {
  expect(
    describeUndoneChoice({
      ...CHOICE,
      is_for_account: true,
      replaced: { ...FORMER, is_active: true },
    }),
  ).toBe(
    "Your choice for Example Store in this account is still saved: spending, Food: Snacks. It replaced this one: fee, Bank.",
  );
  const stays = (is_new_payee: boolean, has_new_text: boolean) =>
    whatStays({ ...CHOICE, is_new_payee, has_new_text });
  expect(stays(true, false)).toBe("The new payee stays on the page Payees.");
  expect(stays(false, true)).toBe(
    "The new text of the payee stays on the page Payees.",
  );
  expect(stays(false, false)).toBeNull();
});
