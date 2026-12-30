import { act, screen, waitFor, within } from "@testing-library/react";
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
    copied_from: "Simple Budget",
    hints: { ...shipped.hints, import_steps: ["Open the example."] },
  });
});

async function open(key: string, action: "copy" | "change") {
  openPage(program, `#/settings/budget-programs/${key}/${action}`);
  return screen.findByRole("form");
}

function field(name: string | RegExp) {
  return screen.getByRole("textbox", { name });
}

function choose(name: string, option: string) {
  return userEvent.selectOptions(
    screen.getByRole("combobox", { name }),
    option,
  );
}

function press(name: string | RegExp) {
  return userEvent.click(screen.getByRole("button", { name }));
}

function columns() {
  return within(screen.getByRole("list", { name: "Columns" }))
    .getAllByRole("textbox")
    .map((one) => (one as HTMLInputElement).value);
}

const NAME = "Name of the budget program";
const SAVE_COPY = "Save as a new budget program";
const REMINDER = "The import steps may not fit. Please check them.";

describe("the way to the form", () => {
  test("starts in the list, and only an own one can be changed", async () => {
    openPage(program, "#/settings");

    const copy = await screen.findByRole("link", {
      name: "Copy Full Budget (QIF)",
    });
    expect(
      screen.queryByRole("link", { name: "Change Full Budget (QIF)" }),
    ).toBeNull();
    expect(
      screen.getByRole("link", { name: "Change My Budget (CSV)" }),
    ).toHaveAttribute("href", "#/settings/budget-programs/my-csv/change");
    await userEvent.click(copy);

    const heading = await screen.findByRole("heading", {
      level: 1,
      name: "Copy a budget program",
    });
    expect(heading).toHaveFocus();
    expect(screen.getByRole("link", { current: "page" })).toHaveTextContent(
      "Settings",
    );
  });

  test("one that breaks a newer rule offers neither", async () => {
    program.brokenTargets = ["my-csv"];
    openPage(program, "#/settings");
    await screen.findByText("My Budget (CSV)");

    expect(
      screen.queryByRole("link", { name: /(Copy|Change) My Budget/ }),
    ).toBeNull();
  });

  test.each([
    ["unknown/change", /not known here/],
    ["my-csv/change", /breaks a rule/],
    ["full-qif/change", /comes with the program and cannot be changed/],
  ])("the address %s says why there is no form", async (address, text) => {
    program.brokenTargets = ["my-csv"];
    openPage(program, `#/settings/budget-programs/${address}`);

    expect(await screen.findByText(text)).toBeVisible();
    expect(screen.queryByRole("form")).toBeNull();
  });

  test("says if the program does not answer", async () => {
    const answer = program.fetch.getMockImplementation();
    program.fetch.mockImplementation((path, init) =>
      path === "/api/v1/target-profiles"
        ? Promise.reject(new TypeError("offline"))
        : (answer?.(path, init) ?? Promise.reject(new Error("no answer"))),
    );
    openPage(program, "#/settings/budget-programs/my-csv/change");

    expect(
      await screen.findByText(/The budget program cannot be shown/),
    ).toHaveRole("alert");
  });
});

describe("copying", () => {
  test("saves a new one, and goes on with it", async () => {
    await open("full-qif", "copy");
    expect(field(NAME)).toHaveValue("");
    expect(screen.getByText(/starts with the settings of/)).toHaveTextContent(
      "Full Budget (QIF)",
    );

    await userEvent.type(field(NAME), "My Copy");
    expect(field(NAME)).toHaveAccessibleDescription(
      /names of the exported files contain my-copy/,
    );
    await press(SAVE_COPY);

    expect(
      await screen.findByText(
        "My Copy (QIF) was saved. You can choose it on the page Export.",
      ),
    ).toHaveRole("status");
    expect(window.location.hash).toBe(
      "#/settings/budget-programs/my-copy/change",
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Change a budget program",
    );
    expect(screen.getByText(/Copied from/)).toHaveTextContent(
      "Copied from Full Budget (QIF)",
    );
    const [sent] = program.savedDefinitions;
    expect(sent?.revision).toBeNull();
    expect(sent?.definition).toMatchObject({
      key: "my-copy",
      program: "My Copy",
      tested_versions: [],
      copied_from: "Full Budget",
      steps_to_check: true,
      capabilities: {
        duplicates: "by_number",
        account_names: "any_case_a_to_z",
      },
    });
  });

  test("needs a name", async () => {
    await open("full-qif", "copy");
    await press(SAVE_COPY);

    expect(field(NAME)).toHaveAccessibleDescription(/Type a name\./);
    expect(field(NAME)).toHaveFocus();
    await userEvent.type(field(NAME), "!?");
    expect(field(NAME)).toHaveAccessibleDescription(/Use letters or digits/);
    expect(program.savedDefinitions).toEqual([]);
  });

  test.each([
    ["TARGET_NAME_TAKEN", /with this format has this name already/],
    [
      "TARGET_NAME_TAKEN_BY_SWITCHED_OFF",
      /Example Budget is already the name of a profile that is switched off\. Rename that one or choose another name\./,
    ],
    ["TARGET_KEY_TAKEN", /added in another tab/],
  ])("says why the name cannot be used (%s)", async (code, text) => {
    await open("full-qif", "copy");
    await userEvent.type(field(NAME), "Example Budget");
    program.refuseTarget = [409, code];
    await press(SAVE_COPY);

    await waitFor(() => {
      expect(field(NAME)).toHaveAccessibleDescription(text);
    });
    expect(field(NAME)).toHaveFocus();
    // It is not about another name.
    await userEvent.type(field(NAME), " 2");
    expect(field(NAME)).not.toHaveAccessibleDescription(text);
  });

  test("says if the program has stopped, and keeps what was typed", async () => {
    await open("full-qif", "copy");
    await userEvent.type(field(NAME), "My Copy");
    const answer = program.fetch.getMockImplementation();
    program.fetch.mockImplementation((path, init) =>
      init?.method === "POST" && path === "/api/v1/target-profiles"
        ? Promise.reject(new TypeError("offline"))
        : (answer?.(path, init) ?? Promise.reject(new Error("no answer"))),
    );
    await press(SAVE_COPY);

    expect(
      await screen.findByText(/was not saved, because the program does not/),
    ).toHaveRole("alert");
    expect(field(NAME)).toHaveValue("My Copy");
  });
});

describe("changing", () => {
  test("saves a new version, and then the next one", async () => {
    await open("my-csv", "change");
    await choose("Date format", "DD/MM/YYYY");
    await press("Save");

    expect(await screen.findByText("My Budget (CSV) was saved.")).toHaveRole(
      "status",
    );
    await userEvent.clear(field(NAME));
    await userEvent.type(field(NAME), "Renamed");
    // The key stays, so the names of the files do too.
    expect(field(NAME)).toHaveAccessibleDescription(/contain my-csv/);
    await press("Save");
    expect(await screen.findByText("Renamed (CSV) was saved.")).toBeVisible();

    expect(
      program.savedDefinitions.map(({ definition, revision }) => [
        definition.key,
        definition.program,
        definition.options.date_format,
        revision,
      ]),
    ).toEqual([
      ["my-csv", "My Budget", "DD/MM/YYYY", '"1"'],
      ["my-csv", "Renamed", "DD/MM/YYYY", '"2"'],
    ]);
  });

  test("without a change saves nothing", async () => {
    await open("my-csv", "change");
    await press("Save");

    expect(screen.getByText("Nothing is different yet.")).toHaveRole("alert");
    expect(program.savedDefinitions).toEqual([]);
  });

  test("keeps what was typed if another tab was faster", async () => {
    await open("my-csv", "change");
    await userEvent.type(field("Good to know"), "My note.");
    program.targetRevision = 5;
    await press("Save");

    expect(
      await screen.findByText(
        "This profile was not saved, because it was changed in another tab. What you see here is kept. Save again to replace the other version, or load that version and lose what you changed here.",
      ),
    ).toHaveRole("alert");
    expect(field("Good to know")).toHaveValue("My note.");
    await press("Save");

    expect(await screen.findByText("My Budget (CSV) was saved.")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Load the other version" }),
    ).toBeNull();
    expect(program.savedDefinitions.at(-1)).toMatchObject({
      revision: '"5"',
      definition: { hints: { import_notes: ["My note."] } },
    });
  });

  test("loads the version of the other tab instead, if the user wants that", async () => {
    await open("my-csv", "change");
    await userEvent.type(field("Good to know"), "My note.");
    program.targetRevision = 5;
    program.targets = program.targets.map((one) =>
      one.key === "my-csv" ? { ...one, program: "Other Tab" } : one,
    );
    expect(
      screen.queryByRole("button", { name: "Load the other version" }),
    ).toBeNull();
    await press("Save");
    await userEvent.click(
      await screen.findByRole("button", { name: "Load the other version" }),
    );

    expect(field(NAME)).toHaveValue("Other Tab");
    expect(field("Good to know")).toHaveValue("");
    expect(
      screen.getByText("This is the version that was saved in the other tab."),
    ).toHaveFocus();
    expect(screen.queryByText(/was not saved/)).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Load the other version" }),
    ).toBeNull();

    // Nothing is left to save or to lose, and the next change is based on that version.
    await press("Save");
    expect(screen.getByText("Nothing is different yet.")).toBeVisible();
    await userEvent.type(field("Good to know"), "Later.");
    await press("Save");
    expect(await screen.findByText("Other Tab (CSV) was saved.")).toBeVisible();
    expect(program.savedDefinitions.at(-1)?.revision).toBe('"5"');
  });

  test("a change in another tab is not taken over unseen", async () => {
    await open("my-csv", "change");
    await userEvent.type(field("Good to know"), "My note.");
    program.targetRevision = 5;
    act(() => {
      window.dispatchEvent(new Event("visibilitychange"));
    });
    await press("Save");

    expect(await screen.findByText(/changed in another tab/)).toBeVisible();
    expect(program.savedDefinitions[0]?.revision).toBe('"1"');
  });
});

describe("the columns", () => {
  test("can be added, renamed, moved and removed with the keyboard", async () => {
    await open("my-csv", "change");
    expect(columns()).toEqual(["Date", "Payee", "Amount"]);

    await choose("Add a column", "Category");
    expect(field("Category")).toHaveFocus();
    await userEvent.clear(field("Category"));
    await userEvent.keyboard("Kind");
    const up = screen.getByRole("button", { name: "Move Category up" });
    up.focus();
    await userEvent.keyboard("{Enter}{Enter}");

    expect(columns()).toEqual(["Date", "Kind", "Payee", "Amount"]);
    expect(
      screen.getByRole("button", { name: "Move Category up" }),
    ).toHaveFocus();
    await press("Move Date down");
    expect(
      screen.getByRole("button", { name: "Move Date down" }),
    ).toHaveFocus();
    expect(columns()).toEqual(["Kind", "Date", "Payee", "Amount"]);

    await press("Remove Category");
    expect(
      screen.getByRole("combobox", { name: "Add a column" }),
    ).toHaveFocus();
    expect(columns()).toEqual(["Date", "Payee", "Amount"]);
  });

  test("that every file needs cannot be removed", async () => {
    await open("my-csv", "change");

    expect(screen.queryByRole("button", { name: /^Remove/ })).toBeNull();
    expect(
      screen.getByRole("button", { name: "Move Date up" }),
    ).toHaveAttribute("aria-disabled", "true");
  });

  test("decide what else the form asks for", async () => {
    await open("my-csv", "change");
    expect(screen.queryByRole("heading", { name: "Categories" })).toBeNull();
    expect(screen.getByText(/Each file has one account/)).toBeVisible();

    await choose("Add a column", "Category");
    await choose("Add a column", "Account");

    expect(screen.getByRole("heading", { name: "Categories" })).toBeVisible();
    expect(field("Between the two levels")).toHaveValue(":");
    expect(screen.getByText(/can have several accounts/)).toBeVisible();
  });

  test("for the amounts follow the choice how they are written", async () => {
    await open("my-csv", "change");
    await choose("Amounts", "A column for each direction");

    expect(columns()).toEqual(["Date", "Payee", "Money out", "Money in"]);
    await choose("Amounts", "Money out is positive");
    expect(columns()).toEqual(["Date", "Payee", "Amount"]);
  });

  test("nothing is saved while something is wrong", async () => {
    await open("my-csv", "change");
    await userEvent.clear(field("Payee"));
    await press("Save");

    expect(
      within(screen.getByRole("list", { name: "Still missing" })).getByText(
        "Type a name for the column with this content: Payee.",
      ),
    ).toBeVisible();
    expect(screen.getByText(/^Nothing was saved\./)).toHaveRole("alert");
    expect(program.savedDefinitions).toEqual([]);
  });
});

describe("a QIF profile", () => {
  test("asks only for what the format leaves open", async () => {
    await open("full-qif", "copy");

    expect(screen.queryByRole("heading", { name: "Columns" })).toBeNull();
    for (const name of ["Separator", "Amounts"])
      expect(screen.queryByRole("combobox", { name })).toBeNull();
    expect(
      screen.queryByRole("textbox", { name: "Between the two levels" }),
    ).toBeNull();
    expect(
      screen.getByRole("checkbox", { name: /keeps a transfer/ }),
    ).toHaveAccessibleDescription(/transfers other numbers.*adds them twice/);
  });

  test("replaces characters and leaves out the note", async () => {
    await open("full-qif", "copy");
    await userEvent.type(field(NAME), "My Copy");
    await press("Replace a character");
    expect(field("Character to replace, 2")).toHaveFocus();
    await userEvent.keyboard("&");
    await userEvent.type(field("Written instead, 2"), "and");
    await press("Remove replacement 1");
    expect(
      screen.getByRole("button", { name: "Replace a character" }),
    ).toHaveFocus();
    await userEvent.click(
      screen.getByRole("checkbox", { name: /text from the bank/ }),
    );
    await press(SAVE_COPY);

    await screen.findByText(/My Copy \(QIF\) was saved/);
    expect(program.savedDefinitions[0]?.definition.options).toMatchObject({
      category_style: { separator: ":", replace: { "&": "and" } },
      note: null,
      account_currency: "in_description",
    });
  });
});

test("the careful choice explains what can go wrong", async () => {
  await open("my-csv", "change");

  expect(
    screen.getByRole("radio", { name: /skips them by their/ }),
  ).toHaveAccessibleDescription(
    "Only choose this if you have tested it. Otherwise a second import of the same days creates everything twice.",
  );
  expect(screen.getByRole("radio", { name: /adds them again/ })).toBeChecked();
});

describe("the reminder to check the import steps", () => {
  function tick() {
    return screen.queryByRole("checkbox", { name: "These steps are right" });
  }

  test("is there on every new copy, and stays after saving something else", async () => {
    await open("simple-csv", "copy");
    expect(screen.getByText(REMINDER)).toBeVisible();
    await userEvent.type(field(NAME), "My Copy");
    await press(SAVE_COPY);
    await screen.findByText(/My Copy \(CSV\) was saved/);

    expect(screen.getByText(REMINDER)).toBeVisible();
    await userEvent.type(field("Good to know"), "My note.");
    await press("Save");
    await screen.findByText("My Copy (CSV) was saved.");
    expect(screen.getByText(REMINDER)).toBeVisible();

    await userEvent.click(tick() ?? document.body);
    expect(screen.queryByText(REMINDER)).toBeNull();
    await press("Save");

    await waitFor(() => {
      expect(tick()).toBeNull();
    });
    expect(
      program.savedDefinitions.map((one) => one.definition.steps_to_check),
    ).toEqual([true, true, false]);
  });

  test("comes back if the file changes after the steps were called right", async () => {
    await open("my-csv", "change");
    expect(tick()).toBeNull();
    await choose("Separator", "Semicolon ;");
    await userEvent.click(tick() ?? document.body);
    expect(tick()).toBeChecked();

    await choose("Date format", "MM/DD/YYYY");

    expect(tick()).not.toBeChecked();
    expect(screen.getByText(REMINDER)).toBeVisible();
  });

  test("ends when the steps are changed", async () => {
    await open("my-csv", "change");
    await choose("Separator", "Semicolon ;");
    await userEvent.type(field("Import steps"), "{Enter}{Enter}Choose ;");

    expect(screen.getByText(/You changed the steps/)).toBeVisible();
    expect(screen.queryByText(REMINDER)).toBeNull();
    await press("Save");
    await screen.findByText("My Budget (CSV) was saved.");
    expect(program.savedDefinitions[0]?.definition).toMatchObject({
      steps_to_check: false,
      hints: { import_steps: ["Open the example.", "Choose ;"] },
    });
  });

  test("the list says it too", async () => {
    program.targets = program.targets.map((one) => ({
      ...one,
      steps_to_check: one.key === "my-csv",
    }));
    openPage(program, "#/settings");

    expect(
      await screen.findAllByText(/steps are not checked yet/),
    ).toHaveLength(1);
  });
});

describe("the preview", () => {
  function file() {
    return screen.findByRole("group", { name: /File with invented entries/ });
  }

  test("shows each line of the file as one line, and follows the form", async () => {
    program.onTargetPreview = ({ options }) => ({
      problems: [],
      text: `Date${options.delimiter ?? ""}Payee\r\nlast\r\n`,
    });
    await open("my-csv", "change");

    const shown = await file();
    expect(shown.textContent).toBe("Date,Payee\nlast\n");
    expect(shown).toHaveClass("whitespace-pre", "overflow-auto");
    expect(shown).toHaveAttribute("tabindex", "0");

    await choose("Separator", "Semicolon ;");
    await waitFor(() => {
      expect(shown.textContent).toBe("Date;Payee\nlast\n");
    });
    expect(program.savedDefinitions).toEqual([]);
  });

  test("works before the copy has a name", async () => {
    await open("full-qif", "copy");
    await file();

    expect(program.targetDrafts[0]).not.toHaveProperty("program");
    expect(program.targetDrafts[0]).not.toHaveProperty("key");
  });

  test("says what the program refuses", async () => {
    program.onTargetPreview = () => ({
      problems: [
        { field: "options.columns.0.name", code: "value_error", message: "x" },
      ],
      text: null,
    });
    await open("my-csv", "change");

    expect(
      await screen.findByText(
        "The program does not accept this yet. Check: the names of the columns, which cannot start like a formula.",
      ),
    ).toBeVisible();
  });

  test("is not shown for settings that are wrong", async () => {
    await open("my-csv", "change");
    await file();
    await userEvent.clear(field("Payee"));

    expect(
      screen.queryByRole("group", { name: /File with invented entries/ }),
    ).toBeNull();
    expect(screen.getByText(/The preview comes back when/)).toBeVisible();
  });
});

describe("leaving", () => {
  test("asks first if something was changed", async () => {
    await open("my-csv", "change");
    await userEvent.type(field("Good to know"), "My note.");
    await userEvent.click(
      screen.getByRole("link", { name: "Back to the budget programs" }),
    );

    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent("Leave without saving?");
    await userEvent.click(
      within(question).getByRole("button", { name: "Leave" }),
    );
    expect(
      await screen.findByRole("heading", { level: 1, name: "Settings" }),
    ).toBeVisible();
    expect(program.savedDefinitions).toEqual([]);
  });

  test.each(["copy", "change"] as const)(
    "does not ask if nothing was changed (%s)",
    async (action) => {
      await open("my-csv", action);
      await userEvent.click(
        screen.getByRole("link", { name: "Back to the budget programs" }),
      );

      expect(
        await screen.findByRole("heading", { level: 1, name: "Settings" }),
      ).toBeVisible();
    },
  );
});

test.each([
  ["simple-csv", "copy"],
  ["full-qif", "copy"],
  ["my-csv", "change"],
] as const)("axe-core finds no problem (%s, %s)", async (key, action) => {
  await open(key, action);
  await screen.findByRole("group", { name: /File with invented entries/ });
  if (key === "my-csv") await choose("Add a column", "Category");

  const { violations } = await axe.run(document, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(violations).toEqual([]);
});
