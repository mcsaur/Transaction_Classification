import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import {
  FakeProgram,
  incompleteRow,
  openPage,
  reviewRow,
  pairedRows,
} from "./program";

const QUIT = "Stops the program. It asks first if files are open.";
const LEAVE_OUT = "These rows are not exported. You can put them back.";
const UNKNOWN = "For rows you can't decide about yet.";
const UNDO = "Takes back your last step, also if it was about several rows.";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
});

const button = (name: string | RegExp) => screen.getByRole("button", { name });

/** The open tooltip with this text. The hidden text for screen readers is not one. */
const shown = (text: string) =>
  screen.queryAllByText(text).find((one) => !one.hidden) ?? null;

async function tabTo(wanted: HTMLElement) {
  for (let n = 0; n < 60 && document.activeElement !== wanted; n += 1)
    await userEvent.tab();
  expect(wanted).toHaveFocus();
}

describe("a tooltip", () => {
  test("opens with the keyboard, and closes with Escape and when the focus moves on", async () => {
    openPage(program);
    expect(shown(QUIT)).toBeNull();
    await tabTo(button("Quit"));
    await waitFor(() => {
      expect(shown(QUIT)).toBeVisible();
    });

    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(shown(QUIT)).toBeNull();
    });
    expect(button("Quit")).toHaveFocus();
    expect(program.quits).toEqual([]);

    await userEvent.tab();
    await userEvent.tab({ shift: true });
    await waitFor(() => {
      expect(shown(QUIT)).toBeVisible();
    });
    await userEvent.tab();
    await waitFor(() => {
      expect(shown(QUIT)).toBeNull();
    });
  });

  test("opens when the mouse rests on the button, and stays while it is on the text", async () => {
    openPage(program);
    await userEvent.hover(button("Quit"));
    expect(shown(QUIT)).toBeNull(); // not at once
    const text = await waitFor(
      () => {
        const found = shown(QUIT);
        if (!found) throw new Error("not open yet");
        return found;
      },
      { timeout: 5000 }, // it waits for more than half a second
    );
    await userEvent.hover(text);
    expect(shown(QUIT)).toBeVisible();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(shown(QUIT)).toBeNull();
    });
  });

  test("Escape closes it and nothing else: the form stays, with what was typed", async () => {
    program.review = [incompleteRow("1"), incompleteRow("2")];
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: "Correct: EXAMPLE STORE 1" }),
    );
    const next = await screen.findByRole("button", { name: "Save and next" });
    const hint = "Confirms this row and opens the next one that needs you.";
    expect(next).toHaveAccessibleDescription(hint);
    // Good to know before the click, so it is on the page as well.
    const note = screen.getByText('"Save and next" confirms this row too.');
    expect(note).toBeVisible();
    // Close to the buttons, because the form is long. Only warnings are closer.
    const warning = note.nextElementSibling;
    expect(warning).toHaveRole("status");
    expect(warning?.nextElementSibling).toHaveRole("alert");
    expect(warning?.nextElementSibling?.nextElementSibling).toBe(
      next.parentElement,
    );
    await tabTo(next);
    await waitFor(() => {
      expect(shown(hint)).toBeVisible();
    });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(shown(hint)).toBeNull();
    });
    expect(next).toBeVisible();
    expect(program.decisions).toEqual([]);
  });
});

describe("the texts", () => {
  test("on the page Start", async () => {
    openPage(program);
    const files = screen.getByRole("button", { name: "Open bank files" });
    expect(files).not.toHaveAttribute("aria-describedby");
    expect(button("Quit")).toHaveAccessibleDescription(QUIT);
    await userEvent.upload(
      screen.getByLabelText("Bank files"),
      new File(["x"], "example.csv", { type: "text/csv" }),
    );
    expect(
      await screen.findByRole("button", { name: "Close example.csv" }),
    ).toHaveAccessibleDescription(
      "Takes this file out of the program. Your download is not changed.",
    );
    expect(button("Add files")).toHaveAccessibleDescription(
      "Rows that are in several files of an account count once.",
    );
  });

  test("in the bar of the review, also while nothing is selected, but not in every row", async () => {
    program.review = [reviewRow("1"), incompleteRow("2")];
    openPage(program, "#/review");
    const bar = within(
      await screen.findByRole("group", { name: "Selected rows" }),
    );
    const inBar = (name: string) => bar.getByRole("button", { name });
    expect(inBar("Leave out")).toHaveAccessibleDescription(LEAVE_OUT);
    expect(inBar("Mark as unknown")).toHaveAccessibleDescription(UNKNOWN);
    expect(inBar("Undo")).toHaveAccessibleDescription(UNDO);
    expect(inBar("Confirm")).toHaveAccessibleDescription("");
    for (const action of ["Leave out", "Mark as unknown"])
      expect(button(`${action}: EXAMPLE STORE 1`)).not.toHaveAttribute(
        "aria-describedby",
      );

    // A greyed-out button shows its text too, and does nothing.
    expect(inBar("Undo")).toHaveAttribute("aria-disabled", "true");
    await tabTo(inBar("Undo"));
    await waitFor(() => {
      expect(shown(UNDO)).toBeVisible();
    });
    expect((await axe.run(document)).violations).toEqual([]);
  });

  test("a transfer has two rows", async () => {
    program.review = [...pairedRows(), incompleteRow("5")];
    openPage(program, "#/review");
    await userEvent.click(
      (await screen.findAllByRole("button", { name: /^Correct: / }))[0] ??
        document.body,
    );
    expect(
      await screen.findByRole("button", { name: "Save and next" }),
    ).toHaveAccessibleDescription(
      "Confirms both rows and opens the next one that needs you.",
    );
    expect(
      screen.getByText('"Save and next" confirms both rows too.'),
    ).toBeVisible();
  });
});
