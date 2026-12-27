import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { FakeProgram, openPage } from "./program";

function heading() {
  return screen.getByRole("heading", { level: 1 });
}

test("the menu opens a page and marks it", async () => {
  openPage(new FakeProgram());
  await screen.findByRole("heading", { name: "Open your bank files" });
  expect(heading()).not.toHaveFocus(); // nothing was chosen yet

  await userEvent.click(screen.getByRole("link", { name: "Settings" }));

  await waitFor(() => {
    expect(heading()).toHaveTextContent("Settings");
  });
  expect(heading()).toHaveFocus();
  expect(document.title).toBe("Settings - Transaction Classification");
  expect(screen.getByRole("link", { current: "page" })).toHaveTextContent(
    "Settings",
  );
});

test("Back returns to the page before", async () => {
  openPage(new FakeProgram());
  await userEvent.click(screen.getByRole("link", { name: "Settings" }));
  await waitFor(() => {
    expect(heading()).toHaveTextContent("Settings");
  });

  act(() => {
    window.history.back();
  });

  await waitFor(() => {
    expect(heading()).toHaveTextContent("Open your bank files");
  });
});

test("an unknown address shows the first page", async () => {
  openPage(new FakeProgram(), "#/unknown");

  expect(
    await screen.findByRole("heading", { name: "Open your bank files" }),
  ).toBeVisible();
});
