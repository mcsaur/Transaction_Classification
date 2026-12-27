import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import type { Account, Session } from "@/lib/api";

import {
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
    rows: {
      undecided,
      decided,
      // Nothing was saved yet.
      not_saved: decided > 0 ? [{ account_id: "id-1", rows: decided }] : [],
      changed_after_saving: [],
      left_out_after_saving: [],
      unknown_after_saving: [],
    },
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
        rows: {
          undecided: 0,
          decided: 1,
          not_saved: [{ account_id: "id-1", rows: 1 }],
          changed_after_saving: [],
          left_out_after_saving: [],
          unknown_after_saving: [],
        },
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
  const SAVINGS = { ...ACCOUNT, id: "id-2", name: "Example Savings" };

  beforeEach(() => {
    program.accounts = [ACCOUNT, SAVINGS];
    URL.createObjectURL = vi.fn(() => "blob:example");
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  type Rows = Session["rows"]["not_saved"];

  /** What the program says about 20 decided rows. */
  function saved(...not_saved: Rows) {
    changed([], not_saved);
  }

  function changed(changed_after_saving: Rows, not_saved: Rows = []) {
    differ({ not_saved, changed_after_saving });
  }

  function differ(rows: Partial<Session["rows"]>) {
    program.session = {
      ...program.session,
      rows: { ...program.session.rows, not_saved: [], ...rows },
    };
  }

  /** The whole message about changed rows. */
  function changedText(rows: string) {
    return `Changed after saving: ${rows}. If you haven't imported the file yet, save a new one and use that. If you have, make the change in your budget program too, because importing again can skip these rows or add them twice.`;
  }

  async function save() {
    openPage(program, "#/export");
    await userEvent.selectOptions(
      await screen.findByRole("combobox", { name: "Budget program" }),
      "full-qif",
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "Save the file" }),
    );
  }

  test("asks again what is saved, and says it on every page", async () => {
    show([read("a")], 0, 20);
    const answer = program.onSave;
    program.onSave = () => {
      saved();
      return answer();
    };
    await save();

    await expectStates("1 file open", "✓ All checked", "✓ Saved");
    expect(screen.queryByText(/Not saved yet/)).toBeNull();
    window.location.hash = "#/payees";
    await screen.findByRole("heading", { name: "Payees" });
    await expectStates("1 file open", "✓ All checked", "✓ Saved");
  });

  test("says what is missing", async () => {
    show([read("a")], 0, 20);
    const answer = program.onSave;
    program.onSave = () => {
      saved({ account_id: "id-2", rows: 12 });
      return answer();
    };
    await save();

    await expectStates("1 file open", "✓ All checked", "! Partly saved");
    expect(
      screen.getByText("Not saved yet: Example Savings, 12 rows."),
    ).toBeVisible();
  });

  test("names every account, also after a visit to another page", async () => {
    show([read("a")], 0, 2000);
    saved({ account_id: "id-1", rows: 1 }, { account_id: "id-2", rows: 1200 });
    openPage(program, "#/export");
    expect(
      await screen.findByText(
        "Not saved yet: Example main, 1 row; Example Savings, 1,200 rows.",
      ),
    ).toBeVisible();
  });

  test("says what was changed after saving", async () => {
    show([read("a")], 0, 20);
    changed([{ account_id: "id-2", rows: 3 }]);
    openPage(program, "#/export");
    expect(
      await screen.findByText(changedText("Example Savings, 3 rows")),
    ).toBeVisible();
    expect(screen.queryByText(/Not saved yet/)).toBeNull();
    await expectStates("1 file open", "✓ All checked", "! Partly saved");
  });

  test("keeps never saved and changed rows apart", async () => {
    show([read("a")], 0, 20);
    changed(
      [{ account_id: "id-2", rows: 3 }],
      [
        { account_id: "id-1", rows: 1 },
        { account_id: "id-2", rows: 12 },
      ],
    );
    openPage(program, "#/export");
    expect(
      await screen.findByText(
        "Not saved yet: Example main, 1 row; Example Savings, 12 rows.",
      ),
    ).toBeVisible();
    expect(
      screen.getByText(changedText("Example Savings, 3 rows")),
    ).toBeVisible();
    await expectStates("1 file open", "✓ All checked", "! Partly saved");
  });

  test("says it also if no saved row is as it was", async () => {
    show([read("a")], 0, 20);
    changed(
      [{ account_id: "id-1", rows: 8 }],
      [{ account_id: "id-2", rows: 12 }],
    );
    openPage(program, "#/export");
    expect(
      await screen.findByText(changedText("Example main, 8 rows")),
    ).toBeVisible();
    expect(
      screen.getByText("Not saved yet: Example Savings, 12 rows."),
    ).toBeVisible();
    await expectStates("1 file open", "✓ All checked", "Ready to export");
  });

  test("says that a saved file still has a row that was left out", async () => {
    show([read("a")], 0, 20);
    differ({ left_out_after_saving: [{ account_id: "id-2", rows: 1 }] });
    openPage(program, "#/export");
    expect(
      await screen.findByText(
        "Left out after saving: Example Savings, 1 row. The saved file still has it. If you haven't imported the file yet, save a new one and use that. If you have, delete the entry in your budget program.",
      ),
    ).toBeVisible();
    // It is not missing.
    await expectStates("1 file open", "✓ All checked", "✓ Saved");
  });

  test("says the same about rows that were marked as unknown", async () => {
    show([read("a")], 2, 18);
    differ({
      not_saved: [{ account_id: "id-2", rows: 18 }],
      unknown_after_saving: [
        { account_id: "id-1", rows: 1 },
        { account_id: "id-2", rows: 1 },
      ],
    });
    openPage(program, "#/export");
    expect(
      await screen.findByText(
        "Marked as unknown after saving: Example main, 1 row; Example Savings, 1 row. The saved file still has them. If you haven't imported the file yet, save a new one and use that. If you have, correct or delete the entries in your budget program.",
      ),
    ).toBeVisible();
    // A file was saved, so this is worth saying although no row is as it was.
    expect(
      screen.getByText("Not saved yet: Example Savings, 18 rows."),
    ).toBeVisible();
    await expectStates("1 file open", "! 2 rows need you", "After the review");
  });

  test("rows that were left out can be the only ones of the file", async () => {
    show([read("a")], 0, 18);
    differ({
      not_saved: [{ account_id: "id-2", rows: 18 }],
      left_out_after_saving: [{ account_id: "id-1", rows: 2 }],
    });
    openPage(program, "#/export");
    expect(
      await screen.findByText("Not saved yet: Example Savings, 18 rows."),
    ).toBeVisible();
    expect(
      screen.getByText(
        /^Left out .*, 2 rows\. The saved file still has them\. .* delete the entries /,
      ),
    ).toBeVisible();
  });

  test("says nothing about it before the first file", async () => {
    show([read("a")], 0, 20);
    openPage(program, "#/export");
    await expectStates("1 file open", "✓ All checked", "Ready to export");
    await screen.findByRole("combobox", { name: "Budget program" });
    expect(screen.queryByText(/Not saved yet/)).toBeNull();
  });

  test("a file that was refused is not saved", async () => {
    show([read("a")], 0, 20);
    program.onSave = () => refuse(412, "OLD_REVISION");
    await save();
    await screen.findByText(/no file was saved/);
    expect(program.saves).toHaveLength(1);
    await expectStates("1 file open", "✓ All checked", "Ready to export");
  });

  test("a file that cannot be read yet can have more rows", async () => {
    show([read("a"), withoutAccount("b")], 0, 20);
    saved();
    openPage(program);
    await expectStates(
      "! 1 file needs an account",
      "✓ All checked",
      "! Partly saved",
    );
  });

  test("rows that were exported without the undecided ones are saved", async () => {
    show([read("a")], 3, 17);
    saved();
    openPage(program);
    await expectStates("1 file open", "! 3 rows need you", "✓ Saved");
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
