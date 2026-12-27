import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import { FakeProgram, openPage } from "./program";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
});

function quitButton() {
  return screen.getByRole("button", { name: "Quit" });
}

test("stops the program and says so, with the keyboard only", async () => {
  openPage(program);

  for (const name of ["Accounts", "Payees", "Categories", "Settings"]) {
    await userEvent.tab();
    expect(screen.getByRole("link", { name })).toHaveFocus();
  }
  await userEvent.tab();
  expect(quitButton()).toHaveFocus();
  await userEvent.keyboard("{Enter}");

  expect(program.quits).toEqual([
    { method: "POST", headers: { "X-TC-Request": "1" } },
  ]);
  // The focus is on the heading, so that screen readers read it.
  expect(
    await screen.findByRole("heading", { name: "The program has stopped" }),
  ).toHaveFocus();
  expect(screen.getByText("You can close this tab.")).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

test("says when the program does not answer", async () => {
  program.onQuit = () => Promise.reject(new TypeError("Failed to fetch"));
  openPage(program);

  await userEvent.click(quitButton());

  expect(screen.getByRole("alert")).toHaveTextContent("does not answer");
  expect(quitButton()).toBeEnabled();
});

test.each([200, 401, 403, 500])(
  "decides by the code %i, not by the text",
  async (status) => {
    program.onQuit = () =>
      Promise.resolve(new Response("The program has stopped", { status }));
    openPage(program);

    await userEvent.click(quitButton());

    expect(screen.getByRole("alert")).toHaveTextContent(
      `did not stop (code ${String(status)})`,
    );
    expect(screen.queryByText("You can close this tab.")).toBeNull();
    expect(quitButton()).toBeEnabled();
  },
);

test("can be tried again, and sends only one request at a time", async () => {
  let answer: (response: Response) => void = () => undefined;
  program.onQuit = () => Promise.resolve(new Response(null, { status: 500 }));
  openPage(program);

  await userEvent.click(quitButton());
  program.onQuit = () =>
    new Promise((resolve) => {
      answer = resolve;
    });
  await userEvent.click(quitButton());
  await userEvent.click(quitButton());

  expect(screen.getByRole("alert")).toBeEmptyDOMElement();
  expect(program.quits).toHaveLength(2);
  answer(new Response(null, { status: 204 }));
  expect(await screen.findByText("You can close this tab.")).toBeVisible();
});
