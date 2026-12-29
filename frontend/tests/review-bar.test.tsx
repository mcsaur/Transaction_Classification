import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { ReviewRow } from "@/lib/api";
import { describeSelection } from "@/lib/review";

import {
  FakeProgram,
  incompleteRow,
  menuLink,
  openPage,
  refuse,
  reviewRow,
} from "./program";

const BAR = 90;

let barHeight: number;
let changeSize: () => void;
let position: string;
/** What the page scrolled to, and how. */
let shown: [Element, unknown][];
/** How far the user has scrolled down in the rows. */
let scrolled: number;

function bar() {
  const selected = screen.getByRole("group", { name: "Selected rows" });
  if (!selected.parentElement) throw new Error("no bar");
  return selected.parentElement;
}

beforeEach(() => {
  barHeight = BAR;
  position = "sticky";
  shown = [];
  scrolled = 0;
  vi.stubGlobal(
    "ResizeObserver",
    class {
      readonly callback: () => void;
      constructor(callback: () => void) {
        this.callback = callback;
      }
      observe(element: Element) {
        // Tooltips watch sizes too, but only the bar is tested here.
        if (!element.querySelector(':scope > [aria-label="Selected rows"]'))
          return;
        changeSize = this.callback;
        changeSize();
      }
      unobserve() {
        // Not needed here.
      }
      disconnect() {
        if (changeSize === this.callback) changeSize = () => undefined;
      }
    },
  );
  // The test environment draws nothing, so the sizes are given here.
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(
    () => barHeight,
  );
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(
    function (this: Element) {
      if (this.tagName === "SECTION")
        return { top: barHeight - scrolled } as DOMRect;
      return { top: 0, bottom: barHeight, height: 100 } as DOMRect;
    },
  );
  vi.spyOn(Element.prototype, "scrollIntoView").mockImplementation(function (
    this: Element,
    options,
  ) {
    shown.push([this, options]);
  });
  const real = window.getComputedStyle.bind(window);
  vi.spyOn(window, "getComputedStyle").mockImplementation((element, pseudo) =>
    element.querySelector(':scope > [aria-label="Selected rows"]')
      ? ({ position } as CSSStyleDeclaration)
      : real(element, pseudo),
  );
  return () => {
    vi.restoreAllMocks();
  };
});

async function open(...rows: ReviewRow[]) {
  const program = new FakeProgram();
  program.review = rows;
  openPage(program, "#/review");
  await screen.findByRole("group", { name: "Selected rows" });
  return program;
}

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const box = (id: string) =>
  screen.getByRole("checkbox", {
    name: new RegExp(`^Select EXAMPLE STORE ${id},`),
  });
const page = document.documentElement;
const space = () => page.style.getPropertyValue("--bar-space");

describe("what is where", () => {
  test("the filter is above the bar, and explanations and rows are below", async () => {
    await open(incompleteRow("1"), reviewRow("2"));
    await userEvent.click(box("1"));

    const order = [
      screen.getByLabelText("Search in texts and payees"),
      bar(),
      screen.getByText(/^1 selected row cannot be confirmed/),
      box("1"),
    ];
    for (const [index, one] of order.slice(1).entries())
      expect(
        (order[index]?.compareDocumentPosition(one) ?? 0) &
          Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
    const inBar = within(bar());
    expect(inBar.getByRole("group", { name: "Show rows" })).toBeVisible();
    expect(inBar.getByRole("button", { name: "Undo" })).toBeVisible();
    expect(inBar.queryByText(/something is missing/)).toBeNull();
  });

  test("what happened is in the bar, until something else is selected", async () => {
    await open(reviewRow("1"), reviewRow("2"), incompleteRow("3"));
    expect(within(bar()).getByText("0 rows selected")).toBeVisible();
    await userEvent.click(screen.getByLabelText("Select all on this page"));
    await userEvent.click(button("Confirm (2)"));

    const done = await within(bar()).findByText("2 rows confirmed.");
    expect(done).toHaveRole("status");
    // What is still selected is said too.
    const rest = "1 row selected, 1 can't be confirmed";
    expect(within(bar()).getByText(rest)).toBeVisible();

    await userEvent.click(button("Undo"));
    await waitFor(() => {
      expect(within(bar()).getByRole("status")).toHaveTextContent(
        /^Undone for /,
      );
    });
    await userEvent.click(box("1"));
    expect(within(bar()).getByRole("status")).toBeEmptyDOMElement();
    expect(
      within(bar()).getByText("2 rows selected, 1 can't be confirmed"),
    ).toBeVisible();
  });

  test("the message takes the place of the number if nothing is selected", async () => {
    await open(reviewRow("1"), reviewRow("2"));
    await userEvent.click(button("Confirm: EXAMPLE STORE 1"));
    await within(bar()).findByText("1 row confirmed.");
    expect(within(bar()).queryByText(/selected/)).toBeNull();

    await userEvent.click(screen.getByLabelText("Select all on this page"));
    expect(within(bar()).getByRole("status")).toBeEmptyDOMElement();
    expect(within(bar()).getByText("1 row selected")).toBeVisible();
  });

  test("an error stays in the bar until the next action or until it is closed", async () => {
    const program = await open(reviewRow("1"), reviewRow("2"));
    /** While rows are loading, for example after a search, the buttons do nothing. */
    const confirm = async (id: string) => {
      await waitFor(() => {
        expect(button(`Confirm: EXAMPLE STORE ${id}`)).not.toHaveAttribute(
          "aria-disabled",
          "true",
        );
      });
      await userEvent.click(button(`Confirm: EXAMPLE STORE ${id}`));
    };
    const refuseOnce = async () => {
      program.onDecide = () => refuse(412, "OLD_REVISION");
      await confirm("1");
      await within(bar()).findByRole("alert");
      program.onDecide = undefined;
    };
    const expectError = () => {
      expect(within(bar()).getByRole("alert")).toHaveTextContent(
        /something else changed in the meantime/,
      );
    };
    await refuseOnce();
    await userEvent.click(box("2"));
    expectError();
    await userEvent.click(screen.getByLabelText("Select all on this page"));
    expectError();
    await userEvent.click(button("All: 2"));
    expectError();
    await userEvent.type(
      screen.getByLabelText("Search in texts and payees"),
      "EXAMPLE",
    );
    expectError();
    await waitFor(() => {
      expect(program.searches.at(-1)?.text).toBe("EXAMPLE");
    });

    await userEvent.click(button("Close message"));
    expect(within(bar()).queryByRole("alert")).toBeNull();
    expect(button("All: 2")).toHaveFocus();

    await refuseOnce();
    await confirm("2");
    await within(bar()).findByText("1 row confirmed.");
    expect(within(bar()).queryByRole("alert")).toBeNull();
  });

  test("Undo stays possible after the message is gone", async () => {
    await open(reviewRow("1"), reviewRow("2"));
    expect(button("Undo")).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(button("Confirm: EXAMPLE STORE 1"));
    await within(bar()).findByText("1 row confirmed.");
    await userEvent.click(box("2"));
    expect(within(bar()).getByRole("status")).toBeEmptyDOMElement();
    expect(within(bar()).getByRole("button", { name: "Undo" })).toBeEnabled();
    expect(button("Undo")).not.toHaveAttribute("aria-disabled", "true");
  });
});

describe("rows that a button leaves out", () => {
  test.each([
    [5, 0, 0, 0, "5 rows selected"],
    [1, 1, 0, 0, "1 row selected, 1 can't be confirmed"],
    [1200, 1100, 0, 0, "1,200 rows selected, 1,100 can't be confirmed"],
    [5, 3, 2, 1, "5 rows selected, 3 can't be confirmed, 2 already left out, 1 already unknown"], // prettier-ignore
    // It is so for all, and the page shows only these rows.
    [2, 2, 2, 0, "2 rows selected, 2 can't be confirmed"],
    [2, 0, 0, 2, "2 rows selected"],
  ])("%i: %i, %i, %i", (rows, confirm, leftOut, unknown, text) => {
    expect(describeSelection(rows, { confirm, leftOut, unknown })).toBe(text);
  });

  test("screen readers hear the explanation with the button", async () => {
    await open(
      reviewRow("1"),
      incompleteRow("2"),
      reviewRow("3", { state: "left_out", can_be_confirmed: false }),
      reviewRow("4", { state: "marked_unknown" }),
      reviewRow("5", { asks_each_time: true }),
    );
    await userEvent.click(button("All: 5"));
    const all = screen.getByLabelText("Select all on this page");
    expect(button("Confirm")).toHaveAccessibleDescription("");
    // Never the name of an explanation that is not there.
    expect(button("Confirm")).not.toHaveAttribute("aria-describedby");
    expect(all).toHaveAccessibleDescription(
      /^1 row with a payee that you are asked about each time/,
    );
    await userEvent.click(all);

    expect(button("Confirm (2)")).toHaveAccessibleDescription(
      /^2 selected rows cannot be confirmed: something is missing/,
    );
    const leftOut =
      "1 selected row is left out already. Put it back first to correct or mark it.";
    expect(button("Leave out (3)")).toHaveAccessibleDescription(
      `${leftOut} These rows are not exported. You can put them back.`,
    );
    expect(button("Correct (3)")).toHaveAccessibleDescription(leftOut);
    expect(button("Mark as unknown (2)")).toHaveAccessibleDescription(
      `${leftOut} 1 selected row is marked as unknown already. For rows you can't decide about yet.`,
    );
    expect(button("Put back (1)")).toHaveAccessibleDescription("");
    expect((await axe.run(document.body)).violations).toEqual([]);
  });
});

describe("the bar stays visible", () => {
  test("its space stays free, only on this page", async () => {
    await open(reviewRow("1"));
    expect(space()).toBe("98px");
    // Otherwise, the page would jump when something in the bar gets the focus.
    expect(page.style.scrollPaddingTop).toBe("");
    barHeight = 120;
    act(() => {
      changeSize();
    });
    expect(space()).toBe("128px");

    await userEvent.click(menuLink("Payees"));
    await screen.findByRole("heading", { name: "Payees" });
    expect(space()).toBe("");
  });

  test("a row with the keyboard focus is shown, also after the bar grew", async () => {
    await open(reviewRow("1"), reviewRow("2"));
    const row = box("2").closest("li");
    // From the field of the filter through the bar into the rows.
    box("1").focus();
    shown = [];
    while (document.activeElement !== box("2")) await userEvent.tab();
    expect(shown.at(-1)).toEqual([row, { block: "nearest" }]);

    shown = [];
    act(() => {
      changeSize();
    });
    expect(shown).toEqual([[row, { block: "nearest" }]]);

    shown = [];
    button("Undo").focus();
    expect(shown).toEqual([]); // the bar is always visible
  });

  test("in a small window, it scrolls away and nothing else happens", async () => {
    position = "static";
    await open(reviewRow("1"));
    expect(space()).toBe("");
    box("1").focus();
    expect(shown).toEqual([]);
  });

  test("another group starts at its first row", async () => {
    await open(reviewRow("1"), reviewRow("2", { state: "confirmed" }));
    await userEvent.click(button("Confirmed: 1"));
    expect(shown).toEqual([]); // the first row was visible already

    scrolled = 1;
    await userEvent.click(button("All: 2"));
    const rows = screen.getByRole("region", { name: /rows?$/ });
    expect(shown).toEqual([[rows, { block: "start" }]]);
    expect(button("All: 2")).toHaveFocus();
  });
});
