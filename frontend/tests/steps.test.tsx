import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import type { Account, Session } from "@/lib/api";

import {
  exportCheck,
  FakeProgram,
  fileWithoutLayout,
  newFile,
  openPage,
  refuse,
  reviewRow,
} from "./program";

const ACCOUNT: Account = {
  id: "id-1",
  reference_key: "example-main",
  name: "Example main",
  institution: "Example Bank",
  currency_code: "CAD",
  changeover_date: null,
  is_imported: true,
  is_active: true,
  revision: 1,
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [ACCOUNT];
});

/** A file that the program could read, and one that still needs an account. */
function read(id: string): Session["files"][number] {
  return {
    ...newFile(id, `${id}.csv`),
    account_id: "id-1",
    reading: program.reading,
  };
}
const withoutAccount = (id: string) => newFile(id, `${id}.csv`);

function show(
  files: Session["files"],
  undecided = 0,
  decided = 0,
  transactions = 20,
) {
  program.session = {
    ...program.session,
    files,
    accounts: files.some((one) => one.reading)
      ? [
          {
            account_id: "id-1",
            totals: { ...program.reading.totals, transactions },
          },
        ]
      : [],
    rows: { undecided, decided },
  };
}

function step(name: string) {
  const menu = within(screen.getByRole("navigation", { name: "Steps" }));
  return menu.getByRole("link", { name });
}

/** What the three steps say, with the icon that goes with it. */
function states() {
  return ["Start", "Review", "Export"].map((name) => {
    const icon = step(name).querySelector("svg")?.getAttribute("class") ?? "";
    const text = step(name).getAttribute("aria-describedby");
    const mark = icon.includes("alert") ? "! " : icon ? "✓ " : "";
    return mark + (document.getElementById(text ?? "")?.textContent ?? "");
  });
}

async function expectStates(...wanted: string[]) {
  await waitFor(() => {
    expect(states()).toEqual(wanted);
  });
}

describe("what the steps say", () => {
  test.each<[string, () => void, string[]]>([
    [
      "nothing is open",
      () => {
        show([]);
      },
      ["No files open", "No rows yet", "After the review"],
    ],
    [
      "a file without a layout, before one without an account",
      () => {
        show([fileWithoutLayout("a", "a.csv"), withoutAccount("b")]);
      },
      ["! 1 file needs a layout", "No rows yet", "After the review"],
    ],
    [
      "a file without an account",
      () => {
        show([read("a"), withoutAccount("b")], 0, 20);
      },
      ["! 1 file needs an account", "✓ All checked", "After the review"],
    ],
    [
      "two of them",
      () => {
        show([withoutAccount("a"), withoutAccount("b")]);
      },
      ["! 2 files need an account", "No rows yet", "After the review"],
    ],
    [
      "one row is left",
      () => {
        show([read("a")], 1, 19);
      },
      ["1 file open", "! 1 row needs you", "After the review"],
    ],
    [
      "many rows are left",
      () => {
        show([read("a"), read("b"), read("c")], 1200, 0);
      },
      ["3 files open", "! 1,200 rows need you", "After the review"],
    ],
    [
      "everything is decided",
      () => {
        show([read("a")], 0, 20);
      },
      ["1 file open", "✓ All checked", "Ready to export"],
    ],
    [
      "every row is left out",
      () => {
        show([read("a")], 0, 0);
      },
      ["1 file open", "✓ All checked", "Nothing to export"],
    ],
    [
      "a file without rows",
      () => {
        show([read("a")], 0, 0, 0);
      },
      ["1 file open", "No rows yet", "Nothing to export"],
    ],
  ])("%s", async (_, prepare, wanted) => {
    prepare();
    openPage(program, "#/settings");
    await expectStates(...wanted);
  });

  test("a screen reader hears the name first, then the state", async () => {
    show([read("a")], 12, 0);
    openPage(program);
    await expectStates("1 file open", "! 12 rows need you", "After the review");

    expect(step("Review")).toHaveAccessibleName("Review");
    expect(step("Review")).toHaveAccessibleDescription("12 rows need you");
    expect(step("Start")).toHaveAttribute("aria-current", "page");
    const { violations } = await axe.run(document.body, {
      rules: { "color-contrast": { enabled: false } },
    });
    expect(violations).toEqual([]);
  });

  test("says nothing if the program does not answer", async () => {
    show([read("a")], 12, 0);
    openPage(program);
    await expectStates("1 file open", "! 12 rows need you", "After the review");

    program.onReadSession = () => Promise.resolve(refuse(500, "UNEXPECTED"));
    act(() => {
      window.dispatchEvent(new Event("visibilitychange"));
    });

    await expectStates("", "", "");
    expect(step("Review")).not.toHaveAttribute("aria-describedby");
    expect(step("Review")).toHaveAttribute("href", "#/review");
  });
});

describe("the counts are new after a change", () => {
  test("after a decision", async () => {
    show([read("a")], 1, 0);
    program.review = [reviewRow("1")];
    openPage(program, "#/review");
    await expectStates("1 file open", "! 1 row needs you", "After the review");
    program.onDecide = () => {
      program.session = {
        ...program.session,
        rows: { undecided: 0, decided: 1 },
      };
      return undefined;
    };

    await userEvent.click(
      await screen.findByRole("button", { name: "Confirm: EXAMPLE STORE 1" }),
    );

    await expectStates("1 file open", "✓ All checked", "Ready to export");
  });

  test("after a changed setting, on a page that shows no rows", async () => {
    show([read("a")], 3, 0);
    openPage(program, "#/payees");
    await expectStates("1 file open", "! 3 rows need you", "After the review");

    await userEvent.click(
      await screen.findByRole("button", { name: "Add payee" }),
    );
    await userEvent.type(screen.getByLabelText("Name"), "Example Books");
    show([read("a")], 1, 2);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    await expectStates("1 file open", "! 1 row needs you", "After the review");
  });
});

describe("after saving the file", () => {
  beforeEach(() => {
    URL.createObjectURL = vi.fn(() => "blob:example");
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  async function save() {
    program.onExport = () =>
      exportCheck({ revision: program.session.revision });
    openPage(program, "#/export");
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Budget program" }),
      "full-qif",
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "Save the file" }),
    );
    await expectStates("1 file open", "✓ All checked", "✓ Saved");
  }

  test("it stays saved on other pages, until a row changes", async () => {
    show([read("a")], 0, 1);
    program.review = [reviewRow("1")];
    await save();

    window.location.hash = "#/review";
    const confirm = await screen.findByRole("button", {
      name: "Confirm: EXAMPLE STORE 1",
    });
    await expectStates("1 file open", "✓ All checked", "✓ Saved");

    await userEvent.click(confirm);
    await expectStates("1 file open", "✓ All checked", "Ready to export");
  });

  test("a file that was refused is not saved", async () => {
    show([read("a")], 0, 1);
    program.onSave = () => refuse(412, "OLD_REVISION");
    await expect(save()).rejects.toThrow();
    expect(program.saves).toHaveLength(1);
    expect(states()[2]).toBe("Ready to export");
  });
});

test("Export opens also while rows need the user", async () => {
  show([read("a")], 5, 0);
  openPage(program);
  await expectStates("1 file open", "! 5 rows need you", "After the review");

  await userEvent.click(step("Export"));

  expect(
    await screen.findByRole("combobox", { name: "Budget program" }),
  ).toBeVisible();
  expect(step("Export")).toHaveAttribute("aria-current", "page");
});

test("the pages for settings are in a menu of their own", () => {
  openPage(program, "#/categories");
  const setup = within(screen.getByRole("navigation", { name: "Setup" }));
  expect(
    setup.getAllByRole("link").map((one) => [one.textContent, one.ariaCurrent]),
  ).toEqual([
    ["Accounts", null],
    ["Payees", null],
    ["Categories", "page"],
    ["Settings", null],
  ]);
  expect(step("Start")).not.toHaveAttribute("aria-current");
});
