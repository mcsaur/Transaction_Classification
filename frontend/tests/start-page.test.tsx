import {
  createEvent,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { Account, OpenFile, Session } from "@/lib/api";

import {
  FakeProgram,
  fileWithoutLayout,
  newFile,
  openPage,
  refuse,
  menuLink,
} from "./program";

const MAIN: Account = {
  id: "id-1",
  reference_key: "example-main",
  name: "Example Main",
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
  program.accounts = [MAIN];
});

type Reading = NonNullable<OpenFile["reading"]>;

/** A file that the program can read. */
function read(
  name: string,
  {
    transactions = 12,
    ...reading
  }: Partial<Reading> & {
    transactions?: number;
  } = {},
): OpenFile {
  const totals = { ...program.reading.totals, transactions };
  return {
    ...newFile(name, name),
    account_id: MAIN.id,
    reading: { ...program.reading, totals, ...reading },
  };
}

function show(files: OpenFile[], rows: Partial<Session["rows"]> = {}) {
  program.session = {
    ...program.session,
    files,
    accounts: files.flatMap((one) =>
      one.account_id && one.reading
        ? [{ account_id: one.account_id, totals: one.reading.totals }]
        : [],
    ),
    rows: { ...program.session.rows, ...rows },
  };
}

function card(name: string) {
  return within(screen.getByRole("listitem", { name }));
}

async function showDetailsOf(name: string) {
  await userEvent.click(
    await screen.findByRole("button", { name: `Details of ${name}` }),
  );
}

const heading = () => screen.getByRole("heading", { level: 1 });

describe("the heading", () => {
  test("says whether files are open, and the menu still says Start", async () => {
    openPage(program);
    await screen.findByText(/You can also drop them/);
    expect(heading()).toHaveTextContent("Open your bank files");
    expect(document.title).toBe("Start - Transaction Classification");

    await userEvent.upload(
      screen.getByLabelText("Bank files"),
      new File(["invented"], "a.csv"),
    );
    await screen.findByRole("heading", { name: "a.csv" });
    expect(heading()).toHaveTextContent("Your bank files");
    expect(screen.getByRole("button", { name: "Add files" })).toBeVisible();
    expect(menuLink("Start")).toHaveAttribute("aria-current", "page");
    expect(document.title).toBe("Start - Transaction Classification");
  });
});

describe("the next step", () => {
  const TWINS = [
    { key: "one", name: "Example One" },
    { key: "two", name: "Example Two" },
  ];
  const cases: [string, () => void, RegExp, [string, string] | null][] = [
    [
      "no files",
      () => {
        show([]);
      },
      /^Open the CSV files/,
      null,
    ],
    [
      "a layout before an account",
      () => {
        show([newFile("a", "a.csv"), fileWithoutLayout("b", "b.csv")]);
      },
      /^Describe the layout of b\.csv\./,
      ["Describe the layout", "#/files/b/layout"],
    ],
    [
      "several layouts that fit",
      () => {
        show([fileWithoutLayout("b", "b.csv", TWINS)]);
      },
      /^Choose the bank layout of b\.csv\.$/,
      null,
    ],
    [
      "an account before the review",
      () => {
        show([read("a.csv"), newFile("b", "b.csv")], { undecided: 12 });
      },
      /^Choose the account of b\.csv\.$/,
      null,
    ],
    [
      "no account that can have files",
      () => {
        program.accounts = [{ ...MAIN, is_imported: false }];
        show([newFile("b", "b.csv")]);
      },
      /^No account can have bank files yet\./,
      ["Add an account", "#/accounts"],
    ],
    [
      "rows to review",
      () => {
        show([read("a.csv")], { undecided: 1, decided: 11 });
      },
      /^1 row needs you\. Everything else is ready\.$/,
      ["Review the rows", "#/review"],
    ],
    [
      "files without rows",
      () => {
        show([read("a.csv", { transactions: 0 })]);
      },
      /^These files have no rows\./,
      null,
    ],
    [
      "only rows that are left out",
      () => {
        show([read("a.csv")]);
      },
      /^There is nothing to export\./,
      ["Look at the rows", "#/review"],
    ],
    [
      "nothing saved",
      () => {
        show([read("a.csv")], {
          decided: 12,
          not_saved: [{ account_id: MAIN.id, rows: 12 }],
        });
      },
      /^All rows are checked\. Save the file/,
      ["Go to Export", "#/export"],
    ],
    [
      "a part saved",
      () => {
        show([read("a.csv")], {
          decided: 12,
          changed_after_saving: [{ account_id: MAIN.id, rows: 1 }],
        });
      },
      /^Only a part is saved as it is now\./,
      ["Go to Export", "#/export"],
    ],
    [
      "everything saved",
      () => {
        show([read("a.csv")], { decided: 12 });
      },
      /^Everything is saved\. Import the file/,
      null,
    ],
  ];

  test.each(cases)("%s", async (_, prepare, text, link) => {
    prepare();
    openPage(program);
    const box = within(
      await screen.findByRole("region", { name: "Next step" }),
    );
    expect(box.getByText(text)).toBeVisible();
    if (link)
      expect(box.getByRole("link", { name: link[0] })).toHaveAttribute(
        "href",
        link[1],
      );
    else expect(box.queryByRole("link")).toBeNull();
  });
});

describe("a file in the list", () => {
  test("says what it contains and what is left to do", async () => {
    show([
      read("a.csv", {
        transactions: 1234,
        undecided: 7,
        first_date: "2020-10-02",
        last_date: "2020-11-05",
        skipped: 2,
      }),
      read("b.csv", {
        transactions: 1,
        first_date: "2020-10-02",
        last_date: "2020-10-02",
      }),
      read("c.csv", { transactions: 0, first_date: null, last_date: null }),
      read("d.csv", { undecided: 1 }),
    ]);
    openPage(program);
    await screen.findByRole("heading", { name: "a.csv" });

    expect(
      card("a.csv").getByText(
        "Example Main · 2 October 2020 to 5 November 2020 · 1,234 rows · CAD · 2 rows still pending",
      ),
    ).toBeVisible();
    expect(card("a.csv").getByText("7 rows need you")).toBeVisible();
    expect(card("d.csv").getByText("1 row needs you")).toBeVisible();
    expect(
      card("b.csv").getByText("Example Main · 2 October 2020 · 1 row · CAD"),
    ).toBeVisible();
    // Never only a color.
    for (const [name, text, icon] of [
      ["a.csv", "7 rows need you", "circle-alert"],
      ["b.csv", "All ready", "check"],
    ] as const)
      expect(
        card(name).getByText(text).querySelector(`.lucide-${icon}`),
      ).not.toBeNull();
    // Without rows, nothing is ready.
    expect(
      card("c.csv").getByText("Example Main · 0 rows · CAD"),
    ).toBeVisible();
    expect(card("c.csv").queryByText("All ready")).toBeNull();
  });

  test("shows and asks for the rows only with the details", async () => {
    show([read("a.csv")]);
    openPage(program);
    const details = await screen.findByRole("button", {
      name: "Details of a.csv",
    });
    const asked = () =>
      program.fetch.mock.calls.filter(([path]) =>
        /\/files\/a\.csv/.test(path as string),
      ).length;
    expect(details).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByLabelText("Account")).toBeNull();
    expect(asked()).toBe(0);

    details.focus();
    await userEvent.keyboard("{Enter}");
    expect(details).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByLabelText("Account")).toHaveValue(MAIN.id);
    expect(screen.getByText("Layout: Example Bank")).toBeVisible();
    expect(asked()).toBe(1);

    await userEvent.keyboard("{Enter}");
    expect(screen.queryByLabelText("Account")).toBeNull();
  });

  test("never hides a problem behind the details", async () => {
    show([
      read("a.csv", { invalid: 1 }),
      { ...read("b.csv"), also_open_for: ["id-9"] },
      newFile("c", "c.csv"),
      fileWithoutLayout("d", "d.csv"),
    ]);
    openPage(program);
    await screen.findByRole("heading", { name: "a.csv" });

    expect(
      card("a.csv").getByText(/^1 invalid line, not used\./),
    ).toBeVisible();
    expect(card("b.csv").getByText(/^Warning: the same content/)).toBeVisible();
    expect(card("c.csv").getByLabelText("Account")).toBeVisible();
    expect(card("d.csv").getByText(/does not know the layout/)).toBeVisible();
    // Without a reading, there is nothing more to show.
    for (const name of ["c.csv", "d.csv"])
      expect(card(name).queryByRole("button", { name: /^Details/ })).toBeNull();
  });

  test("shows up to three invalid lines without a remark about more", async () => {
    program.rows.invalid = [2, 3, 4].map((line) => ({
      line,
      problem: "not_a_date",
      column: null,
    }));
    show([read("a.csv", { invalid: 3 })]);
    openPage(program);
    expect(await screen.findAllByText(/^Line \d:/)).toHaveLength(3);
    expect(screen.queryByText(/more line/)).toBeNull();

    await showDetailsOf("a.csv");
    // Not a second time.
    expect(screen.getAllByText(/^Line \d:/)).toHaveLength(3);
  });

  test("each file opens on its own and stays open while the page changes", async () => {
    program.accounts = [MAIN, { ...MAIN, id: "id-2", name: "Example Savings" }];
    show([read("a.csv"), read("b.csv")]);
    openPage(program);
    await showDetailsOf("a.csv");
    expect(card("b.csv").queryByLabelText("Account")).toBeNull();

    await userEvent.selectOptions(
      card("a.csv").getByLabelText("Account"),
      "id-2",
    );
    await card("a.csv").findByText(/^Example Savings · /);
    expect(card("a.csv").getByLabelText("Account")).toHaveValue("id-2");

    await userEvent.upload(
      screen.getByLabelText("Bank files"),
      new File(["invented"], "c.csv"),
    );
    await screen.findByRole("heading", { name: "c.csv" });
    expect(card("a.csv").getByLabelText("Account")).toBeVisible();
    expect(card("b.csv").queryByLabelText("Account")).toBeNull();
  });

  test("keeps the focus in the file when it gets its account", async () => {
    show([newFile("a", "a.csv")]);
    openPage(program);
    const account = await screen.findByLabelText("Account");
    account.focus();
    await userEvent.selectOptions(account, MAIN.id);

    const details = await screen.findByRole("button", {
      name: "Details of a.csv",
    });
    await waitFor(() => {
      expect(details).toHaveFocus();
    });
  });
});

describe("rows in several files", () => {
  test.each([
    [[3], 3, "3 rows are in two files and count once in the total."],
    [[1], 1, "1 row is in two files and counts once in the total."],
    [[2, 2], 2, "2 rows are in several files and count once in the total."],
    [[0], 0, null],
  ])("again in each file: %j", async (again, in_several_files, text) => {
    show(
      [
        read("a.csv"),
        ...again.map((already_open, index) =>
          read(`b${String(index)}.csv`, { already_open }),
        ),
      ],
      { in_several_files },
    );
    openPage(program);
    await screen.findByRole("heading", { name: "a.csv" });
    if (text) expect(screen.getByText(text)).toBeVisible();
    else expect(screen.queryByText(/once in the total/)).toBeNull();
  });
});

describe("dropping files", () => {
  const FILES = { types: ["Files"], files: [new File(["x"], "a.csv")] };

  /** Returns whether the browser would still do something with it itself. */
  function drag(what: "dragOver" | "drop", dataTransfer: object) {
    const event = createEvent[what](document.body, { dataTransfer });
    return { isLeft: fireEvent(document.body, event), dataTransfer };
  }

  /** The mouse goes to another element, or out of the window. */
  function leave(relatedTarget: Element | null) {
    const event = createEvent.dragLeave(document.body);
    Object.defineProperty(event, "relatedTarget", { value: relatedTarget });
    fireEvent(document.body, event);
  }

  test("opens them like the button", async () => {
    program.onOpen = (name) =>
      name === "bad.csv" ? refuse(422, "NOT_A_TEXT_FILE") : null;
    openPage(program);
    await screen.findByText(/You can also drop them/);

    const over = drag("dragOver", { ...FILES });
    expect(over.isLeft).toBe(false);
    expect(over.dataTransfer).toMatchObject({ dropEffect: "copy" });
    expect(
      await screen.findByText("Drop the files to open them."),
    ).toBeVisible();
    const files = [new File(["x"], "bad.csv"), new File(["x"], "good.csv")];
    expect(drag("drop", { types: ["Files"], files }).isLeft).toBe(false);

    expect(
      await screen.findByRole("heading", { name: "good.csv" }),
    ).toBeVisible();
    expect(screen.getByText(/^bad\.csv: This is not a CSV file/)).toBeVisible();
    expect(screen.queryByText("Drop the files to open them.")).toBeNull();
  });

  test("the hint goes when the files leave the window, not before", async () => {
    openPage(program);
    await screen.findByText(/You can also drop them/);
    drag("dragOver", { ...FILES });
    await screen.findByText("Drop the files to open them.");

    leave(heading());
    expect(screen.getByText("Drop the files to open them.")).toBeVisible();
    leave(null);
    expect(await screen.findByText(/You can also drop them/)).toBeVisible();
  });

  test.each(["#/review", "#/export", "#/payees", "#/budget"])(
    "is ignored on %s, and the browser stays in the program",
    async (address) => {
      openPage(program);
      await screen.findByText(/You can also drop them/);
      window.location.hash = address;
      await waitFor(() => {
        expect(heading()).not.toHaveTextContent("bank files");
      });

      const over = drag("dragOver", { ...FILES });
      expect(over.isLeft).toBe(false);
      expect(over.dataTransfer).toMatchObject({ dropEffect: "none" });
      expect(drag("drop", FILES).isLeft).toBe(false);
      await new Promise((resolve) => setTimeout(resolve, 20));
      expect(program.uploads).toEqual([]);
    },
  );

  test("leaves a dragged text to the browser", async () => {
    openPage(program);
    await screen.findByText(/You can also drop them/);
    const text = { types: ["text/plain"], files: [] };
    expect(drag("dragOver", text).isLeft).toBe(true);
    expect(drag("drop", text).isLeft).toBe(true);
  });

  test("says that files were dropped while others are still opening", async () => {
    openPage(program);
    await screen.findByText(/You can also drop them/);
    const slow = new File(["x"], "slow.csv");
    let go = () => {};
    slow.slice = () => {
      const blob = new Blob(["x"]);
      blob.arrayBuffer = () =>
        new Promise((resolve) => {
          go = () => {
            resolve(new ArrayBuffer(1));
          };
        });
      return blob;
    };
    drag("drop", { types: ["Files"], files: [slow] });
    expect(await screen.findByText("Opening …")).toBeVisible();

    // With "none", a browser would not report the drop, so nobody could be told.
    const over = drag("dragOver", { ...FILES });
    expect(over.dataTransfer).toMatchObject({ dropEffect: "copy" });
    expect(screen.queryByText("Drop the files to open them.")).toBeNull();
    drag("drop", FILES);
    expect(await screen.findByText(/not opened, because/)).toHaveTextContent(
      "1 file was not opened, because others are still opening. Drop it again when those are done.",
    );
    // Screen readers say it at once.
    expect(screen.getByText(/not opened, because/)).toHaveRole("alert");
    // Again, with one more.
    const files = [...FILES.files, new File(["x"], "b.csv")];
    drag("drop", { types: ["Files"], files });
    drag("drop", { types: ["Files"], files: files.slice(1) });
    await waitFor(() => {
      expect(screen.getByText(/not opened, because/)).toHaveTextContent(
        "2 files were not opened, because others are still opening. Drop them again when those are done.",
      );
    });

    go();
    await screen.findByRole("heading", { name: "slow.csv" });
    expect(program.uploads).toHaveLength(1);
    // It stays, and says that it is possible now.
    await waitFor(() => {
      expect(screen.getByText(/not opened, because/)).toHaveTextContent(
        "2 files were not opened, because others were still opening. Drop them again now.",
      );
    });

    drag("drop", { types: ["Files"], files });
    await screen.findByRole("heading", { name: "b.csv" });
    expect(screen.queryByText(/not opened, because/)).toBeNull();
    expect(program.uploads).toHaveLength(3);
  });
});

describe("axe-core finds no problem", () => {
  test.each([
    ["Start without files", "#/", false],
    ["Start with files", "#/", true],
    ["Review", "#/review", true],
    ["Export", "#/export", true],
  ])("%s", async (_, address, hasFiles) => {
    vi.spyOn(console, "error").mockImplementation(() => {}); // jsdom has no canvas
    if (hasFiles)
      show(
        [
          read("a.csv", { undecided: 2, invalid: 1, already_open: 1 }),
          read("b.csv"),
          newFile("c", "c.csv"),
          fileWithoutLayout("d", "d.csv"),
        ],
        { undecided: 2, decided: 10, in_several_files: 1 },
      );
    openPage(program, address);
    if (hasFiles && address === "#/")
      await userEvent.click(
        await screen.findByRole("button", { name: "Details of a.csv" }),
      );
    else await screen.findByRole("heading", { level: 1 });
    await screen.findByRole("navigation", { name: "Steps" });
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect((await axe.run(document.body)).violations).toEqual([]);
  });
});
