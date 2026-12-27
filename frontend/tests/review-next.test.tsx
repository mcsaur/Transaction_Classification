import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Payee, ReviewRow } from "@/lib/api";

import {
  FakeProgram,
  incompleteRow,
  openPage,
  refuse,
  reviewRow,
} from "./program";

const STORE: Payee = {
  id: "payee-1",
  name: "Example Store",
  kind: "merchant",
  ask_each_time: false,
  is_active: true,
  revision: 1,
  aliases: [],
  category_ids: ["food"],
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.payees = [STORE];
  program.categories = [
    {
      id: "food",
      name: "Food",
      kind: "expense",
      description: "",
      parent_id: null,
      template_key: null,
      is_active: true,
      revision: 1,
    },
  ];
});

function button(name: string | RegExp) {
  return screen.getByRole("button", { name });
}

function rowBox(id: string) {
  return screen.findByRole("checkbox", {
    name: `Select EXAMPLE STORE ${id}, 2026-10-02, -3.50 CAD`,
  });
}

function openReview(...rows: ReviewRow[]) {
  program.review = rows;
  openPage(program, "#/review");
}

async function correct(id: string) {
  await userEvent.click(
    await screen.findByRole("button", { name: `Correct: EXAMPLE STORE ${id}` }),
  );
  await formFor(id);
}

function formFor(id: string) {
  return screen.findByRole("heading", { name: `Correct EXAMPLE STORE ${id}` });
}

function next() {
  return userEvent.click(button("Save and next"));
}

/** Goes to another page and comes back, as with the menu. */
async function visit(page: string) {
  const menu = within(screen.getByRole("navigation", { name: "Main menu" }));
  await userEvent.click(menu.getByRole("link", { name: page }));
  await screen.findByRole("heading", { name: page });
  await userEvent.click(menu.getByRole("link", { name: "Review" }));
  await screen.findByRole("heading", { name: "Review" });
}

function many(number: number) {
  return Array.from({ length: number }, (_, index) =>
    reviewRow(String(index + 1)),
  );
}

describe("Save and next", () => {
  test("goes through the rows in order, and shows the position", async () => {
    openReview(
      reviewRow("1"),
      incompleteRow("2"),
      reviewRow("3", { state: "left_out" }),
      incompleteRow("4"),
      reviewRow("5"),
    );
    await correct("2");
    expect(
      await screen.findByText("Row 2 of 4 that need review"),
    ).toBeVisible();
    await userEvent.selectOptions(
      screen.getByLabelText("Payee"),
      "Example Store",
    );
    await next();

    // The row that is finished still counts, so the total stays.
    await formFor("4");
    expect(screen.getByText("Row 3 of 4 that need review")).toBeVisible();
    expect(screen.getByLabelText("Payee")).toHaveFocus();
    expect(screen.getByLabelText("Payee")).toHaveValue("");
    await userEvent.selectOptions(
      screen.getByLabelText("Payee"),
      "Example Store",
    );
    await next();
    await formFor("5");
    expect(screen.getByText("Row 4 of 4 that need review")).toBeVisible();

    // This one is right as it is.
    await next();
    expect(
      await screen.findByText(
        "1 row confirmed. That was the last row of this list. 1 row before it still needs review.",
      ),
    ).toHaveRole("status");
    expect(program.decisions.map(({ decision }) => decision)).toEqual([
      {
        row_ids: ["2"],
        action: "correct",
        payee: { id: "payee-1" },
        category_id: "food",
      },
      {
        row_ids: ["4"],
        action: "correct",
        payee: { id: "payee-1" },
        category_id: "food",
      },
      { row_ids: ["5"], action: "confirm" },
    ]);
    // Nothing was refused: each decision has the newest revision.
    expect(
      program.review.filter((one) => one.state === "confirmed"),
    ).toHaveLength(3);
    expect(await rowBox("1")).toHaveFocus();
  });

  test("keeps to the filters of the list", async () => {
    openReview(...many(12));
    await userEvent.type(
      await screen.findByLabelText("Search in texts and payees"),
      "STORE 1",
    );
    await screen.findByRole("heading", { name: "4 rows" });
    await correct("1");
    expect(
      await screen.findByText("Row 1 of 4 that need review"),
    ).toBeVisible();
    await next();
    await formFor("10");
    await userEvent.click(button("Cancel"));
    expect(await rowBox("10")).toHaveFocus();
    expect(screen.getByLabelText("Search in texts and payees")).toHaveValue(
      "STORE 1",
    );
    expect(screen.getByRole("heading", { name: "3 rows" })).toBeVisible();
  });

  test("among all rows, it leaves out those that are decided", async () => {
    openReview(
      reviewRow("1", { state: "confirmed", can_be_confirmed: false }),
      reviewRow("2", { state: "left_out" }),
      reviewRow("3"),
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "All: 3" }),
    );
    await correct("1");
    // The row itself needs no review, so it has no position and does not count.
    await waitFor(() => {
      expect(program.searches.some((one) => one.from_row_id === "1")).toBe(
        true,
      );
    });
    expect(screen.queryByText(/that need review/)).toBeNull();
    // It was decided already, so it is not confirmed again without a change.
    await next();
    expect(await screen.findByText(/Nothing is different yet/)).toBeVisible();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "Food");
    await next();
    await formFor("3");
    expect(screen.getByText("Row 1 of 1 that need review")).toBeVisible();
    await next();
    expect(
      await screen.findByText(/No other row of this list needs review\.$/),
    ).toBeVisible();
    expect(await rowBox("3")).toHaveFocus();
  });

  test("is not offered where no row needs review, or for several rows", async () => {
    openReview(reviewRow("1", { state: "confirmed" }), ...many(3).slice(1));
    await userEvent.click(
      await screen.findByLabelText("Select all on this page"),
    );
    await userEvent.click(button("Correct (2)"));
    await screen.findByRole("heading", { name: "Correct 2 rows" });
    expect(screen.queryByRole("button", { name: "Save and next" })).toBeNull();
    await userEvent.click(button("Cancel"));

    await userEvent.click(button("Confirmed: 1"));
    await correct("1");
    expect(screen.queryByRole("button", { name: "Save and next" })).toBeNull();
  });

  test("a refusal keeps the form, and an unchanged row that lacks something is not sent", async () => {
    openReview(incompleteRow("1"), reviewRow("2"));
    await correct("1");
    await next();
    expect(await screen.findByText("Choose a payee.")).toBeVisible();
    await userEvent.selectOptions(
      screen.getByLabelText("Payee"),
      "Example Store",
    );
    program.somethingChanged();
    await next();
    expect(await screen.findByText(/confirm once more/)).toBeVisible();
    expect(screen.getByLabelText("Payee")).toHaveDisplayValue("Example Store");
    expect(program.decisions).toHaveLength(1);
    await next();
    await formFor("2");
  });

  test("says so if the next row cannot be opened", async () => {
    openReview(...many(2));
    await correct("1");
    const normal = program.fetch.getMockImplementation();
    program.fetch.mockImplementation((input, init) =>
      typeof init?.body === "string" && init.body.includes("from_row_id")
        ? Promise.resolve(refuse(500, "INTERNAL_ERROR"))
        : (normal?.(input, init) ?? Promise.reject(new Error("no answer"))),
    );
    await next();
    expect(
      await screen.findByText(
        "1 row confirmed. The next row could not be opened.",
      ),
    ).toBeVisible();
  });

  test("a form that was closed quickly does not come back", async () => {
    openReview(...many(1));
    await screen.findByText("EXAMPLE STORE 1");
    const answer = answerLate();
    await correct("1");
    await userEvent.click(button("Cancel"));
    await rowBox("1");
    await answer();
    expect(await rowBox("1")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
  });

  test("axe-core finds no problem in the form", async () => {
    openReview(...many(2));
    await correct("1");
    await screen.findByText("Row 1 of 2 that need review");
    const { violations } = await axe.run(document, {
      rules: { "color-contrast": { enabled: false } }, // needs a real browser
    });
    expect(violations.map(({ id }) => id)).toEqual([]);
  });
});

/** Lets the program answer late where a row is. */
function answerLate() {
  let answer: () => void = () => undefined;
  const late = new Promise<void>((done) => {
    answer = done;
  });
  const normal = program.fetch.getMockImplementation();
  program.fetch.mockImplementation(async (input, init) => {
    if (typeof init?.body === "string" && init.body.includes("from_row_id"))
      await late;
    return normal?.(input, init) ?? Promise.reject(new Error("no answer"));
  });
  return () =>
    act(async () => {
      answer();
      await new Promise((done) => setTimeout(done, 50));
    });
}

describe("the list keeps its place", () => {
  test("the last row of a part can leave the list", async () => {
    openReview(...many(101));
    await userEvent.click(
      await screen.findByRole("button", { name: "Next rows" }),
    );
    await correct("101");
    await userEvent.selectOptions(screen.getByLabelText("Category"), "Food");
    await userEvent.click(button("Confirm"));
    expect(
      await screen.findByRole("heading", { name: "100 rows" }),
    ).toBeVisible();
    await waitFor(async () => {
      expect(await rowBox("100")).toHaveFocus();
    });
  });

  test("a later decision moves on from its own row, not from the one of the form", async () => {
    openReview(...many(4));
    await correct("1");
    await userEvent.click(button("Cancel"));
    await waitFor(async () => {
      expect(await rowBox("1")).toHaveFocus();
    });
    await userEvent.click(button("Confirm: EXAMPLE STORE 3"));
    await screen.findByText("1 row confirmed.");
    await waitFor(async () => {
      expect(await rowBox("4")).toHaveFocus();
    });
  });

  test("a newer list does not take the focus back", async () => {
    openReview(...many(2));
    await correct("1");
    await userEvent.click(button("Cancel"));
    const box = await rowBox("1");
    await waitFor(() => {
      expect(box).toHaveFocus();
    });
    // The user clicks beside the list, and later comes back from another tab.
    act(() => {
      box.blur();
    });
    program.review = [...program.review, reviewRow("3")];
    program.somethingChanged();
    window.dispatchEvent(new Event("visibilitychange"));
    await rowBox("3");
    expect(document.body).toHaveFocus();
  });

  test("a late answer does not move a list that the user changed", async () => {
    openReview(...many(130));
    await userEvent.click(
      await screen.findByRole("button", { name: "Next rows" }),
    );
    await userEvent.click(await rowBox("120"));
    const answer = answerLate();
    await visit("Accounts");
    await userEvent.click(
      await screen.findByRole("button", { name: "All: 130" }),
    );
    await screen.findByRole("heading", { name: "Rows 1 to 100 of 130" });
    await answer();
    expect(
      screen.getByRole("heading", { name: "Rows 1 to 100 of 130" }),
    ).toBeVisible();
  });

  test("the form can end in another part of a long list", async () => {
    openReview(...many(102));
    await userEvent.click(
      await screen.findByRole("button", { name: "All: 102" }),
    );
    await correct("100");
    await next();
    await formFor("101");
    expect(screen.getByText("Row 101 of 102 that need review")).toBeVisible();
    await userEvent.click(button("Cancel"));
    expect(
      await screen.findByRole("heading", { name: "Rows 101 to 102 of 102" }),
    ).toBeVisible();
    await waitFor(async () => {
      expect(await rowBox("101")).toHaveFocus();
    });
  });

  test("the focus goes to the next row if this one left the list", async () => {
    openReview(...many(3));
    await correct("2");
    await userEvent.selectOptions(screen.getByLabelText("Category"), "Food");
    await userEvent.click(button("Confirm"));
    await screen.findByText("1 row corrected and confirmed.");
    await waitFor(async () => {
      expect(await rowBox("3")).toHaveFocus();
    });
  });

  test("a visit to another page keeps decisions, filters and place", async () => {
    openReview(...many(130));
    await userEvent.type(
      await screen.findByLabelText("Search in texts and payees"),
      "STORE",
    );
    await waitFor(() => {
      expect(program.searches.at(-1)?.text).toBe("STORE");
    });
    await userEvent.click(
      await screen.findByRole("button", { name: "All: 130" }),
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "Next rows" }),
    );
    await screen.findByRole("heading", { name: "Rows 101 to 130 of 130" });
    await userEvent.click(
      await screen.findByRole("button", { name: "Confirm: EXAMPLE STORE 120" }),
    );
    await screen.findByText("1 row confirmed.");
    await correct("125");

    await visit("Payees");

    expect(
      await screen.findByRole("heading", { name: "Rows 101 to 130 of 130" }),
    ).toBeVisible();
    await waitFor(async () => {
      expect(await rowBox("125")).toHaveFocus();
    });
    expect(screen.getByLabelText("Search in texts and payees")).toHaveValue(
      "STORE",
    );
    expect(button("All: 130")).toHaveAttribute("aria-pressed", "true");
    expect(button("Confirmed: 1")).toBeVisible();
  });

  test("without a row, the part of the list stays and the focus is on the heading", async () => {
    openReview(...many(130));
    await userEvent.click(
      await screen.findByRole("button", { name: "Next rows" }),
    );
    await screen.findByRole("heading", { name: "Rows 101 to 130 of 130" });
    await visit("Accounts");
    expect(
      await screen.findByRole("heading", { name: "Rows 101 to 130 of 130" }),
    ).toBeVisible();
    expect(screen.getByRole("heading", { name: "Review" })).toHaveFocus();
  });

  test("another filter starts anew, also after a visit", async () => {
    openReview(...many(3));
    await userEvent.click(await rowBox("3"));
    await userEvent.click(button("All: 3"));
    await visit("Accounts");
    await rowBox("3");
    expect(screen.getByRole("heading", { name: "Review" })).toHaveFocus();
  });

  test("a row whose file was closed does not matter, and without files all starts anew", async () => {
    openReview(...many(3));
    await userEvent.type(
      await screen.findByLabelText("Search in texts and payees"),
      "STORE",
    );
    await userEvent.click(await rowBox("2"));
    await userEvent.click(screen.getByRole("link", { name: "Accounts" }));
    program.review = [reviewRow("9")];
    await userEvent.click(screen.getByRole("link", { name: "Review" }));
    expect(await rowBox("9")).toBeVisible();

    program.review = [];
    await visit("Accounts");
    await screen.findByText(/There are no rows to review/);
    program.review = many(1);
    await visit("Accounts");
    await rowBox("1");
    expect(screen.getByLabelText("Search in texts and payees")).toHaveValue("");
  });

  test("a payee that was deleted on another page is no filter any more", async () => {
    openReview(...many(2));
    await userEvent.click(await screen.findByText("More filters"));
    const filters = within(screen.getByRole("search"));
    await userEvent.selectOptions(
      filters.getByLabelText("Payee"),
      "Example Store",
    );
    await screen.findByText("More filters (1 in use)");
    program.payees = [];
    await visit("Payees");
    expect(await screen.findByText("More filters")).toBeVisible();
    await waitFor(() => {
      expect(program.searches.at(-1)?.payee_id).toBeUndefined();
    });
  });
});
