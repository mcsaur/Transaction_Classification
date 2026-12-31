import {
  act,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, OpenFile } from "@/lib/api";

import {
  FakeProgram,
  fileWithoutLayout,
  newFile,
  openPage,
  refuse,
} from "./program";

const CARD: Account = {
  id: "id-1",
  reference_key: "example-card",
  name: "Example Card",
  institution: "Example Bank",
  currency_code: "CAD",
  changeover_date: null,
  is_imported: true,
  is_active: true,
  revision: 1,
};
const SAVINGS = {
  ...CARD,
  id: "id-2",
  name: "Example Savings",
  reference_key: "example-savings",
};

const SAVE_AND_CHOOSE = "Save and choose a bank file";
const PICKER = "Bank file for the account";

let program: FakeProgram;
/** How often the browser was asked for its file window. */
let windows: number;

beforeEach(() => {
  program = new FakeProgram();
  windows = 0;
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

function field(name: string) {
  return screen.getByLabelText(name);
}

function openAccounts() {
  openPage(program, "#/accounts");
  field(PICKER).addEventListener("click", () => {
    windows += 1;
  });
}

async function fillIn(name = "Example Card") {
  await userEvent.click(button("Add account"));
  await userEvent.type(field("Name"), name);
  await userEvent.selectOptions(field("Currency"), "CAD");
}

async function saveAndChoose() {
  openAccounts();
  await fillIn();
  await userEvent.click(button(SAVE_AND_CHOOSE));
  await screen.findByText("Example Card was saved.");
}

async function chooseFor(name: string) {
  await userEvent.click(
    await screen.findByRole("button", {
      name: `Choose a bank file for ${name}`,
    }),
  );
}

function pick(name = "november.csv") {
  return userEvent.upload(
    field(PICKER),
    new File(["invented"], name, { type: "text/csv" }),
  );
}

/** What the browser does if the user closes its file window. */
function cancel() {
  act(() => {
    field(PICKER).dispatchEvent(new Event("cancel", { bubbles: true }));
  });
}

/** Opens every file like this one. */
function opensAs(file: (id: string, name: string) => OpenFile) {
  program.onOpen = (name) => {
    program.session = {
      ...program.session,
      revision: program.session.revision + 1,
      files: [...program.session.files, file("file-1", name)],
    };
    return Response.json(program.session);
  };
}

function readsRows(transactions: number, other = {}) {
  program.reading = {
    ...program.reading,
    ...other,
    totals: { ...program.reading.totals, transactions },
  };
}

describe("a new account", () => {
  test("is saved, and the chosen file gets it", async () => {
    readsRows(58);
    await saveAndChoose();
    expect(windows).toBe(1);
    expect(program.changes).toHaveLength(1);

    await pick();
    expect(
      await screen.findByText(
        "november.csv is open for Example Card, 58 rows. It was recognized as Example Bank.",
      ),
    ).toBeVisible();
    expect(program.fileChanges).toEqual([{ account_id: "id-1" }]);
    expect(screen.getByRole("link", { name: "Go to Start" })).toHaveAttribute(
      "href",
      "#/",
    );
    // The next account can follow at once.
    expect(window.location.hash).toBe("#/accounts");
    expect(button("Add account")).toBeEnabled();
    expect(screen.queryByRole("button", { name: /^Close / })).toBeNull();
    expect(screen.queryByRole("button", { name: "Choose a bank file" })).toBe(
      null,
    );
  });

  test("the normal Save asks for no file", async () => {
    openAccounts();
    await fillIn();
    await userEvent.click(button("Save"));
    await screen.findByText("Example Card was saved.");
    expect(windows).toBe(0);
    expect(screen.queryByRole("button", { name: "Choose a bank file" })).toBe(
      null,
    );
  });

  test("says what the file is for, and offers none for an account without files", async () => {
    openAccounts();
    await fillIn();
    const both = button(SAVE_AND_CHOOSE);
    expect(both).toHaveAccessibleDescription(
      /The program reads the column names from the file\. You describe a new bank only once\./,
    );
    const only = field("This account exists only in my budget program");
    await userEvent.click(only);
    expect(screen.queryByRole("button", { name: SAVE_AND_CHOOSE })).toBeNull();
    expect(screen.queryByText(/reads the column names/)).toBeNull();
    await userEvent.click(only);
    expect(button(SAVE_AND_CHOOSE)).toBeVisible();
  });

  test("opens no file window if something is missing", async () => {
    openAccounts();
    await userEvent.click(button("Add account"));
    await userEvent.click(button(SAVE_AND_CHOOSE));
    expect(await screen.findByText("Enter a name.")).toBeVisible();
    expect(windows).toBe(0);
    expect(program.changes).toEqual([]);
  });

  test("opens no file window if the program refuses the account", async () => {
    openAccounts();
    await fillIn();
    program.onChange = () => Promise.resolve(refuse(409, "NAME_TAKEN"));
    await userEvent.click(button(SAVE_AND_CHOOSE));
    expect(
      await screen.findByText("Another account has this name already."),
    ).toBeVisible();
    expect(windows).toBe(0);
  });

  test("stays saved if the user chooses no file, or the browser shows no window", async () => {
    await saveAndChoose();
    // Nobody can see whether the browser has blocked it, so the button is there already.
    await userEvent.click(button("Choose a bank file"));
    expect(windows).toBe(2);
    cancel();
    expect(
      await screen.findByText("Example Card was saved. No file was chosen."),
    ).toBeVisible();
    expect(program.accounts).toHaveLength(1);
    expect(program.uploads).toEqual([]);

    await userEvent.click(button("Choose a bank file"));
    expect(screen.queryByText(/No file was chosen/)).toBeNull();
    await pick();
    expect(await screen.findByText(/^november.csv is open for/)).toBeVisible();
  });

  test("stays saved if the file cannot be opened", async () => {
    program.onOpen = () => refuse(422, "NOT_A_TEXT_FILE");
    await saveAndChoose();
    await pick();
    expect(
      await screen.findByText(
        "november.csv was not opened. This is not a CSV file. Download it again from your bank as CSV.",
      ),
    ).toBeVisible();
    expect(screen.getByText("Example Card was saved.")).toBeVisible();
    expect(program.accounts).toHaveLength(1);
    expect(program.fileChanges).toEqual([]);
    expect(window.location.hash).toBe("#/accounts");
  });

  test("goes to the description of an unknown layout", async () => {
    opensAs(fileWithoutLayout);
    await saveAndChoose();
    await pick();
    await waitFor(() => {
      expect(window.location.hash).toBe("#/files/file-1/layout");
    });
    expect(await screen.findByLabelText("Account")).toHaveValue("id-1");
  });
});

describe("the question about the date", () => {
  const OFFER = /^Use 2026-12-05 for your other accounts too/;

  test("stays if the layout is unknown", async () => {
    program.accounts = [{ ...SAVINGS, id: "id-1" }]; // the new one is "id-2"
    opensAs(fileWithoutLayout);
    openAccounts();
    await screen.findByText("Example Savings");
    await fillIn();
    fireEvent.change(field("Changeover date"), {
      target: { value: "2026-12-05" },
    });
    await userEvent.click(button(SAVE_AND_CHOOSE));
    await screen.findByRole("form", { name: OFFER });
    await pick();
    expect(
      await screen.findByText(
        "november.csv is open for Example Card. The program does not know its layout yet.",
      ),
    ).toBeVisible();
    expect(screen.getByRole("form", { name: OFFER })).toBeVisible();
    expect(window.location.hash).toBe("#/accounts");

    await userEvent.click(button("Not now"));
    expect(
      screen.getByRole("link", { name: "Describe the layout" }),
    ).toHaveAttribute("href", "#/files/file-1/layout");
  });
});

describe("a saved account", () => {
  beforeEach(() => {
    program.accounts = [CARD, SAVINGS];
  });

  test("has the button only if it can have bank files", async () => {
    program.accounts = [
      CARD,
      { ...SAVINGS, is_imported: false },
      { ...SAVINGS, id: "id-3", name: "Example Old", is_active: false },
    ];
    openAccounts();
    await screen.findByText("Example Old");
    expect(
      screen
        .getAllByRole("button", { name: /^Choose a bank file/ })
        .map((one) => one.getAttribute("aria-label")),
    ).toEqual(["Choose a bank file for Example Card"]);
  });

  test("gets the file that was chosen for it", async () => {
    openAccounts();
    await chooseFor("Example Savings");
    cancel();
    expect(
      await screen.findByText("No file was chosen for Example Savings."),
    ).toBeVisible();
    await chooseFor("Example Savings");
    await pick();
    expect(
      await screen.findByText(
        /^november.csv is open for Example Savings, 1 row\./,
      ),
    ).toBeVisible();
    expect(program.fileChanges).toEqual([{ account_id: "id-2" }]);
  });

  test("says which rows are missing or not new", async () => {
    readsRows(58, { already_open: 2, skipped: 1, invalid: 3 });
    openAccounts();
    await chooseFor("Example Card");
    await pick();
    expect(await screen.findByText(/^november.csv is open/)).toHaveTextContent(
      "november.csv is open for Example Card, 58 rows. It was recognized as Example Bank. 2 rows are in another open file too and count once. 1 row still pending. 3 lines cannot be read. The page Start says why.",
    );
  });

  test("leads to Start if several layouts fit", async () => {
    opensAs((id, name) =>
      fileWithoutLayout(id, name, [
        { key: "one", name: "One" },
        { key: "two", name: "Two" },
      ]),
    );
    openAccounts();
    await chooseFor("Example Card");
    await pick();
    expect(
      await screen.findByText(
        "november.csv is open for Example Card. Several bank layouts fit it. Choose one on the page Start.",
      ),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Go to Start" })).toBeVisible();
    expect(window.location.hash).toBe("#/accounts");
  });

  test("a change in another tab leaves the file open without its account", async () => {
    program.onOpen = (name) => {
      program.session = {
        ...program.session,
        revision: 7,
        files: [newFile("file-1", name)],
      };
      const answer = Response.json(program.session);
      program.somethingChanged();
      return answer;
    };
    openAccounts();
    await chooseFor("Example Card");
    await pick();
    expect(
      await screen.findByText(
        /^november.csv is open, but without its account\. Choose the account on the page Start\. The open files were changed in another tab\./,
      ),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Go to Start" })).toBeVisible();
    expect(program.session.files).toHaveLength(1);
  });

  describe("with the same content as for another account", () => {
    async function openTwice(other: Partial<OpenFile> = {}, isKnown = true) {
      opensAs((id, name) => ({
        ...(isKnown ? newFile(id, name) : fileWithoutLayout(id, name)),
        also_open_for: ["id-2"],
        ...other,
      }));
      openAccounts();
      await chooseFor("Example Card");
      await pick();
      await screen.findByText(/the same content is also open for/);
    }

    test("names it and closes the file only after a click", async () => {
      await openTwice();
      expect(
        screen.getByText(/the same content is also open for/),
      ).toHaveTextContent(
        "Warning: the same content is also open for Example Savings. One of the accounts is probably wrong.",
      );
      expect(program.session.files).toHaveLength(1);

      await userEvent.click(button("Close november.csv"));
      expect(await screen.findByText("november.csv was closed.")).toBeVisible();
      expect(program.session.files).toEqual([]);
      expect(screen.queryByText(/the same content/)).toBeNull();
      expect(button("Add account")).toHaveFocus();
    });

    test("stays on the page, also if the layout is unknown", async () => {
      await openTwice({}, false);
      expect(window.location.hash).toBe("#/accounts");
      expect(
        screen.getByRole("link", { name: "Describe the layout" }),
      ).toBeVisible();
    });

    test("does not offer to close a file with decisions", async () => {
      await openTwice({ own_decisions: 2 });
      expect(screen.queryByRole("button", { name: /^Close nov/ })).toBeNull();
      expect(screen.getByRole("link", { name: "Go to Start" })).toBeVisible();
    });

    test("says why it was not closed", async () => {
      await openTwice();
      program.somethingChanged();
      await userEvent.click(button("Close november.csv"));
      expect(
        await screen.findByText(/^The open files were changed in another tab/),
      ).toBeVisible();
      expect(program.session.files).toHaveLength(1);
    });

    test("has no accessibility problems", async () => {
      await openTwice();
      const { violations } = await axe.run(document.body, {
        rules: { "color-contrast": { enabled: false } },
      });
      expect(violations).toEqual([]);
    });
  });

  test("no form opens while the file is opening", async () => {
    let answer: (() => void) | undefined;
    const fetch = program.fetch.getMockImplementation();
    program.fetch.mockImplementation(async (input, init) => {
      if (init?.method === "POST" && input === "/api/v1/session/files")
        await new Promise<void>((resolve) => {
          answer = resolve;
        });
      return (await fetch?.(input, init)) ?? Response.error();
    });
    openAccounts();
    await chooseFor("Example Card");
    await pick();
    expect(await screen.findByText("Opening november.csv …")).toBeVisible();
    await userEvent.click(button("Add account"));
    expect(screen.queryByRole("form", { name: "New account" })).toBeNull();
    await waitFor(() => {
      expect(answer).toBeDefined();
    });
    answer?.();
    expect(await screen.findByText(/^november.csv is open/)).toBeVisible();
    await userEvent.click(button("Add account"));
    const form = within(screen.getByRole("form", { name: "New account" }));
    expect(form.getByLabelText("Name")).toBeVisible();
    // What was said about the file before is over.
    expect(screen.queryByText(/^november.csv is open/)).toBeNull();
  });
});
