import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { expect, test } from "vitest";

import { WideTable } from "@/components/wide-table";

const ROWS = (
  <tbody>
    <tr>
      <td>Example</td>
    </tr>
  </tbody>
);

// What fits into a window can only be seen in a browser (UI-05). This is how it can be scrolled.
test.each([false, true])(
  "a wide table can be reached with the keyboard and says that it scrolls, title hidden: %s",
  async (hideTitle) => {
    render(
      <main>
        <h1>Example page</h1>
        <WideTable title="Example entries" hideTitle={hideTitle}>
          {ROWS}
        </WideTable>
      </main>,
    );

    await userEvent.tab();

    const area = screen.getByRole("group", {
      name: "Example entries, can be scrolled",
    });
    expect(area).toHaveFocus();
    expect(area).toHaveClass("focus-visible:ring-3", "focus-visible:ring-ring");
    expect(
      within(area).getByRole("table", { name: "Example entries" }),
    ).toBeVisible();
    const { violations } = await axe.run(document.body, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  },
);

test("no other part of the page scrolls sideways without a name", () => {
  const files = import.meta.glob<string>("../src/**/*.tsx", {
    query: "?raw",
    import: "default",
    eager: true,
  });
  const scrolling = Object.entries(files)
    .filter(([, text]) => text.includes("overflow-x-auto"))
    .map(([path]) => path);
  expect(scrolling).toEqual(["../src/components/wide-table.tsx"]);
});
