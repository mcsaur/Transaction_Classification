import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { SaveBar } from "@/components/save-bar";

const BAR = 60;
const ROW = 100;

let changeSize: () => void;
/** What the page scrolled to. */
let shown: Element[];
let rowHeight: number;
let barHeight: number;

beforeEach(() => {
  shown = [];
  rowHeight = ROW;
  barHeight = BAR;
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback: () => void) {
        changeSize = callback;
      }
      observe() {
        changeSize();
      }
      disconnect() {
        changeSize = () => undefined;
      }
    },
  );
  // The test environment draws nothing, so the sizes are given here.
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(
    () => barHeight,
  );
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(
    () => ({ height: rowHeight }) as DOMRect,
  );
  vi.spyOn(Element.prototype, "scrollIntoView").mockImplementation(function (
    this: Element,
    options,
  ) {
    expect(options).toEqual({ block: "nearest" });
    shown.push(this);
  });
  return () => {
    vi.restoreAllMocks();
  };
});

function show(position = "sticky") {
  const real = window.getComputedStyle.bind(window);
  vi.spyOn(window, "getComputedStyle").mockImplementation((element) =>
    element.querySelector("button[type=submit]") && element.tagName === "DIV"
      ? ({ position } as CSSStyleDeclaration)
      : real(element),
  );
  return render(
    <>
      <button>Before</button>
      <form>
        <ul>
          <li>
            <input aria-label="One" />
          </li>
          <li>
            <input aria-label="Two" type="checkbox" />
          </li>
        </ul>
        <SaveBar
          label="Save"
          counts="2 names are still open."
          isPending={false}
          message=""
          problem=""
        />
      </form>
    </>,
  );
}

const space = () => document.documentElement.style.scrollPaddingBottom;

test("the space of the bar stays free, as high as the bar is now", () => {
  const { unmount } = show();
  expect(space()).toBe("60px");
  barHeight = 80;
  act(() => {
    changeSize();
  });
  expect(space()).toBe("80px");
  barHeight = 70;
  act(() => {
    window.dispatchEvent(new Event("resize"));
  });
  expect(space()).toBe("70px");

  // Other pages do not get it.
  unmount();
  expect(space()).toBe("");
  window.dispatchEvent(new Event("resize"));
  expect(space()).toBe("");
});

test("in a very low window, the bar is not in the way", () => {
  show("static");
  expect(space()).toBe("");
});

test("with the keyboard, the whole row is shown, not only the input", async () => {
  show();
  await userEvent.tab();
  expect(shown).toEqual([]); // outside of the form
  await userEvent.tab();
  const [first, second] = screen.getAllByRole("listitem");
  expect(shown).toEqual([first]);
  await userEvent.tab();
  expect(shown).toEqual([first, second]);
  await userEvent.tab();
  expect(screen.getByRole("button", { name: "Save" })).toHaveFocus();
  expect(shown).toHaveLength(2);
});

test("of a row that is higher than the free space, the input is shown", async () => {
  rowHeight = window.innerHeight - BAR + 1;
  show();
  await userEvent.tab();
  await userEvent.tab();
  expect(shown).toEqual([screen.getByRole("textbox")]);
});

test("if the bar grows, the row with the focus is shown again", async () => {
  show();
  await userEvent.tab();
  act(() => {
    changeSize();
  });
  expect(shown).toEqual([]); // the focus is outside of the form
  await userEvent.tab();
  shown = [];
  act(() => {
    changeSize();
  });
  expect(shown).toEqual([screen.getAllByRole("listitem")[0]]);
});

test("a click with the mouse does not move the page", () => {
  show();
  const input = screen.getByRole("checkbox");
  // The test environment does not know how the focus came.
  vi.spyOn(input, "matches").mockReturnValue(false);
  act(() => {
    input.focus();
  });
  expect(shown).toEqual([]);
});
