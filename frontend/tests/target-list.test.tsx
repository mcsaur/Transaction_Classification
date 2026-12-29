import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import { FakeProgram, openPage } from "./program";

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  const [shipped] = program.targets;
  if (!shipped) throw new Error("no example");
  program.targets.push({
    ...shipped,
    is_builtin: false,
    key: "my-csv",
    program: "My Budget",
  });
});

/** Opens the settings and returns the entry of a budget program. */
async function entry(name: string): Promise<HTMLElement> {
  if (!screen.queryByRole("main")) openPage(program, "#/settings");
  const list = await screen.findByRole("list", { name: "Budget programs" });
  const found = within(list).getByText(name).closest("li");
  if (!found) throw new Error(`${name} is not in the list`);
  return found;
}

function button(name: string) {
  return screen.getByRole("button", { name });
}

describe("the list of budget programs", () => {
  test("says where each one comes from and whether it was tested", async () => {
    expect(await entry("Full Budget (QIF)")).toHaveTextContent(
      "Comes with the program · Tested with 1.0",
    );
    expect(await entry("Simple Budget (CSV)")).toHaveTextContent(
      "Comes with the program · Not tested yet",
    );
    expect(await entry("My Budget (CSV)")).toHaveTextContent(
      "Your own · Not tested yet",
    );
    expect(screen.queryByText("Preferred")).toBeNull();
  });

  test("offers to switch off only the user's own", async () => {
    const shipped = await entry("Full Budget (QIF)");

    expect(within(shipped).queryByRole("button")).toBeNull();
    expect(button("Switch off My Budget (CSV)")).toBeVisible();
  });

  test("shows one that is preferred and switched off as both", async () => {
    program.saved.preferred_target = "my-csv";
    program.targetsOff = ["my-csv"];
    const own = await entry("My Budget (CSV)");

    expect(
      await within(own).findByText("Preferred · Switched off"),
    ).toBeVisible();
    expect(own).toHaveTextContent(
      "The page Export does not start with it until you switch it on again.",
    );
  });

  test("shows the preferred one also if it comes with the program", async () => {
    program.saved.preferred_target = "full-qif";
    const shipped = await entry("Full Budget (QIF)");

    expect(await within(shipped).findByText("Preferred")).toBeVisible();
    expect(screen.queryByText(/does not start with it/)).toBeNull();
  });

  test("lists one that breaks a newer rule, and says so", async () => {
    program.brokenTargets = ["my-csv"];
    const own = await entry("My Budget (CSV)");

    expect(own).toHaveTextContent(/cannot be used/);
    expect(own).not.toHaveTextContent("Not tested yet");
  });

  test("says if it cannot be shown", async () => {
    const answer = program.fetch.getMockImplementation();
    program.fetch.mockImplementation((path, init) =>
      path === "/api/v1/target-profiles"
        ? Promise.reject(new TypeError("offline"))
        : (answer?.(path, init) ?? Promise.reject(new Error("no answer"))),
    );
    openPage(program, "#/settings");

    expect(
      await screen.findByText(/The budget programs cannot be shown/),
    ).toHaveRole("alert");
  });
});

describe("switching off and on", () => {
  test("is saved, and the page Export offers it or not", async () => {
    await entry("My Budget (CSV)");
    await userEvent.click(button("Switch off My Budget (CSV)"));

    expect(
      await screen.findByText("My Budget (CSV) was switched off."),
    ).toHaveRole("status");
    const again = await screen.findByRole("button", {
      name: "Switch on My Budget (CSV)",
    });
    // Keyboard users stay where they were.
    expect(again).toHaveFocus();

    await userEvent.keyboard("{Enter}");
    expect(
      await screen.findByText("My Budget (CSV) was switched on."),
    ).toBeVisible();
    expect(program.targetChanges).toEqual([
      { key: "my-csv", change: { is_active: false }, revision: '"1"' },
      { key: "my-csv", change: { is_active: true }, revision: '"2"' },
    ]);
  });

  test("the button cannot be used twice, but keeps the focus meanwhile", async () => {
    await entry("My Budget (CSV)");
    const answer = program.fetch.getMockImplementation();
    let arrive: () => void = () => undefined;
    program.fetch.mockImplementation(async (path, init) => {
      if (init?.method === "PATCH")
        await new Promise<void>((resolve) => {
          arrive = resolve;
        });
      return (await answer?.(path, init)) as Response;
    });
    const off = button("Switch off My Budget (CSV)");
    await userEvent.click(off);

    expect(off).toHaveAttribute("aria-disabled", "true");
    // The browser would take the focus from a button with this attribute.
    expect(off).not.toHaveAttribute("disabled");
    await userEvent.click(off);
    arrive();

    expect(await screen.findByText(/was switched off/)).toBeVisible();
    expect(program.targetChanges).toHaveLength(1);
  });

  test("is refused if another tab was faster, and shows the current state", async () => {
    await entry("My Budget (CSV)");
    program.targetRevision = 2;
    program.targetsOff = ["my-csv"];

    await userEvent.click(button("Switch off My Budget (CSV)"));

    expect(
      await screen.findByText(
        "My Budget (CSV) was not switched off, because the budget program was changed in another tab. The list shows the current state.",
      ),
    ).toHaveRole("alert");
    await waitFor(() => {
      expect(button("Switch on My Budget (CSV)")).toBeVisible();
    });
  });
});

test("axe-core finds no problem", async () => {
  program.saved.preferred_target = "my-csv";
  program.targetsOff = ["my-csv"];
  program.brokenTargets = ["simple-csv"];
  await entry("My Budget (CSV)");

  const { violations } = await axe.run(document, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
