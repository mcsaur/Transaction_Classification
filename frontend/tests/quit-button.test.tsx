import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "@/app";

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

function quitButton() {
  return screen.getByRole("button", { name: "Quit" });
}

test("stops the program and says so, with the keyboard only", async () => {
  fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
  render(<App />);

  await userEvent.tab();
  expect(quitButton()).toHaveFocus();
  await userEvent.keyboard("{Enter}");

  expect(fetchMock).toHaveBeenCalledExactlyOnceWith("/api/v1/quit", {
    method: "POST",
    headers: { "X-TC-Request": "1" },
  });
  // The focus is on the heading, so that screen readers read it.
  expect(
    await screen.findByRole("heading", { name: "The program has stopped" }),
  ).toHaveFocus();
  expect(screen.getByText("You can close this tab.")).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

test("says when the program does not answer", async () => {
  fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
  render(<App />);

  await userEvent.click(quitButton());

  expect(screen.getByRole("alert")).toHaveTextContent("does not answer");
  expect(quitButton()).toBeEnabled();
});

test.each([200, 401, 403, 500])(
  "decides by the code %i, not by the text",
  async (status) => {
    fetchMock.mockResolvedValue(
      new Response("The program has stopped", { status }),
    );
    render(<App />);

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
  fetchMock.mockResolvedValueOnce(new Response(null, { status: 500 }));
  fetchMock.mockReturnValueOnce(
    new Promise((resolve) => {
      answer = resolve;
    }),
  );
  render(<App />);

  await userEvent.click(quitButton());
  await userEvent.click(quitButton());
  await userEvent.click(quitButton());

  expect(screen.getByRole("alert")).toBeEmptyDOMElement();
  expect(fetchMock).toHaveBeenCalledTimes(2);
  answer(new Response(null, { status: 204 }));
  expect(await screen.findByText("You can close this tab.")).toBeVisible();
});
