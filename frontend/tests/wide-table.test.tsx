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
test("a wide table can be reached with the keyboard, and has the name of its title", async () => {
  render(<WideTable title="Example entries">{ROWS}</WideTable>);

  await userEvent.tab();

  const area = screen.getByRole("group", { name: "Example entries" });
  expect(area).toHaveFocus();
  expect(
    within(area).getByRole("table", { name: "Example entries" }),
  ).toBeVisible();
});

test("without a title, it has the name of the heading above it", async () => {
  render(
    <main>
      <h1 id="above">Example totals</h1>
      <WideTable headingId="above">{ROWS}</WideTable>
    </main>,
  );

  expect(screen.getByRole("group", { name: "Example totals" })).toBeVisible();
  expect(screen.queryByRole("caption")).toBe(null);
  const { violations } = await axe.run(document.body, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
