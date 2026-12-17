import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { App } from "@/app";

const page = document.documentElement;

test("starts with Harbor and the mode of the computer", () => {
  render(<App />);

  expect(screen.getByRole("button", { name: "Harbor" })).toBePressed();
  expect(
    screen.getByRole("button", { name: "Same as the computer" }),
  ).toBePressed();
});

test("changes the theme at once and keeps the mode", async () => {
  page.dataset.mode = "dark";
  render(<App />);

  await userEvent.click(screen.getByRole("button", { name: "Plum" }));

  expect(page.dataset).toMatchObject({ theme: "plum", mode: "dark" });
  expect(screen.getByRole("button", { name: "Plum" })).toBePressed();
  expect(screen.getByRole("button", { name: "Harbor" })).not.toBePressed();
});

test("can be used with the keyboard only", async () => {
  render(<App />);

  await userEvent.tab(); // Quit
  await userEvent.tab(); // Harbor
  await userEvent.tab(); // Evergreen
  await userEvent.keyboard("{Enter}");

  expect(page.dataset.theme).toBe("evergreen");
});

test("an unknown theme counts as Harbor", () => {
  page.dataset.theme = "sunset";
  render(<App />);

  expect(screen.getByRole("button", { name: "Harbor" })).toBePressed();
});
