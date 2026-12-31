import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test } from "vitest";

import {
  ApiError,
  type Account,
  type Payee,
  type TextToTry,
  type Trial,
} from "@/lib/api";
import { banksOf, outrankedBy, searchPayees, whyNoText } from "@/lib/payees";

import {
  FakeProgram,
  newFile,
  NO_ROWS,
  openPage,
  refuse,
  menuLink,
} from "./program";

const CHECKING: Account = {
  id: "id-1",
  reference_key: "example-bank-checking",
  name: "Checking",
  institution: "Example Bank",
  currency_code: "CAD",
  changeover_date: null,
  is_imported: true,
  is_active: true,
  revision: 1,
};

const PETS: Payee = {
  id: "pets",
  name: "Example Pets",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  category_ids: [],
  aliases: [
    {
      id: "text-1",
      match: "prefix",
      text: "example pets",
      institution: "example bank",
    },
    {
      id: "text-2",
      match: "exact",
      text: "pets online",
      institution: null,
    },
  ],
  revision: 4,
};

const SAM: Payee = {
  id: "sam",
  name: "Sam Sample",
  kind: "person",
  merchant_type: null,
  ask_each_time: true,
  is_active: false,
  category_ids: [],
  aliases: [
    { id: "text-3", match: "exact", text: "s sample", institution: "old bank" },
  ],
  revision: 2,
};

function general(
  text: string,
  other: Partial<Payee["aliases"][number]> = {},
): Payee["aliases"][number] {
  return {
    id: `for-${text}`,
    match: "prefix",
    text,
    institution: null,
    ...other,
  };
}

function hardware(...aliases: Payee["aliases"]): Payee {
  return { ...PETS, id: "hardware", name: "Example Hardware", aliases };
}

const START = 'Change text: Starts with "example pets" · Example Bank';

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [CHECKING];
  program.payees = [PETS, SAM];
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

function field(name: string) {
  return screen.getByLabelText(name);
}

async function press(name: string) {
  await userEvent.click(await screen.findByRole("button", { name }));
}

async function openForm(name: string) {
  openPage(program, "#/payees");
  // The banks come with the accounts.
  await screen.findByText(/· Example Bank$/);
  await press(name);
}

async function enterText(text: string, bank = "Example Bank") {
  await userEvent.type(field("Text"), text);
  await userEvent.selectOptions(field("Bank"), bank);
}

function answer(trial: Partial<Trial>) {
  program.onTry = () =>
    Promise.resolve(Response.json({ ...NO_ROWS, ...trial }));
}

function payeeNames() {
  const list = screen.getByRole("list", { name: "Payees" });
  return within(list)
    .getAllByRole("button", { name: /^Add text to/ })
    .map((one) => one.getAttribute("aria-label")?.slice("Add text to ".length));
}

describe("the list", () => {
  test("shows payees with their texts, and those that are switched off last", async () => {
    program.payees = [{ ...SAM, name: "A Sample" }, PETS];
    openPage(program, "#/payees");

    expect(await screen.findByText("Example Pets")).toBeVisible();
    expect(payeeNames()).toEqual(["Example Pets", "A Sample"]);
    expect(screen.getByText("Store or other company")).toBeVisible();
    expect(
      screen.getByText("Person · Ask each time · Switched off"),
    ).toBeVisible();
    expect(screen.getByText('Is "pets online" · All banks')).toBeVisible();
  });

  test("writes a bank as an account does, or as it is saved if none has it", async () => {
    openPage(program, "#/payees");

    expect(
      await screen.findByText('Starts with "example pets" · Example Bank'),
    ).toBeVisible();
    expect(screen.getByText('Is "s sample" · old bank')).toBeVisible();
  });

  test("shows names only as text", async () => {
    program.payees = [{ ...PETS, name: "<img src=x>" }];
    openPage(program, "#/payees");

    expect(await screen.findByText("<img src=x>")).toBeVisible();
    expect(document.querySelector("img")).toBeNull();
  });

  test("says if there are no payees, or if they cannot be shown", async () => {
    program.payees = [];
    const { unmount } = openPage(program, "#/payees");
    expect(await screen.findByText("No payees yet.")).toBeVisible();
    unmount();

    program.onReadPayees = () => Promise.reject(new TypeError("Failed"));
    openPage(program, "#/payees");
    expect(await screen.findByText(/cannot be shown/)).toBeVisible();
    expect(screen.queryByText("No payees yet.")).toBeNull();
  });

  test("finds names and texts", async () => {
    openPage(program, "#/payees");
    await userEvent.type(await screen.findByLabelText("Search"), "ONLINE");

    expect(payeeNames()).toEqual(["Example Pets"]);
    expect(screen.getByText("1 of 2 payees found.")).toBeVisible();
  });

  test("a search does not discard what is typed in a form", async () => {
    await openForm("Add text to Example Pets");
    await enterText("something");
    await userEvent.type(field("Search"), "sam");

    expect(payeeNames()).toEqual(["Example Pets", "Sam Sample"]);
    expect(field("Text")).toHaveValue("something");
  });

  test("the search ignores case and accents", () => {
    const cafe = { ...PETS, name: "Café  Example" };
    expect(searchPayees([cafe, SAM], " cafe example ")).toEqual([cafe]);
    expect(searchPayees([cafe, SAM], "")).toEqual([cafe, SAM]);
  });

  test("two spellings of a bank are one bank", () => {
    const other = { ...CHECKING, institution: " EXAMPLE  bank" };
    const cash = { ...CHECKING, institution: "" };
    expect([...banksOf([cash, CHECKING, other])]).toEqual([
      ["example bank", "Example Bank"],
    ]);
  });
});

describe("a payee", () => {
  test("is added with its first text, with the keyboard only", async () => {
    program.payees = [];
    openPage(program, "#/payees");
    await screen.findByText("No payees yet.");
    button("Add payee").focus();
    await userEvent.keyboard("{Enter}");

    expect(field("Name")).toHaveFocus();
    await userEvent.keyboard(" Example Toys ");
    await userEvent.tab();
    expect(field("Kind")).toHaveFocus();
    await userEvent.tab();
    expect(field("Merchant type")).toHaveFocus();
    await userEvent.tab();
    expect(field("Ask each time")).toHaveFocus();
    await userEvent.tab();
    await userEvent.keyboard("EXAMPLE TOYS 12");
    await userEvent.tab();
    expect(field("Compare")).toHaveValue("exact");
    await userEvent.tab();
    expect(field("Bank")).toHaveValue("");
    await userEvent.selectOptions(field("Bank"), "Example Bank");
    field("Name").focus();
    await userEvent.keyboard("{Enter}");

    expect(await screen.findByText("Example Toys was saved.")).toBeVisible();
    expect(program.changes).toEqual([
      {
        change: {
          name: "Example Toys",
          kind: "merchant",
          merchant_type: null,
          ask_each_time: false,
          aliases: [
            {
              match: "exact",
              text: "EXAMPLE TOYS 12",
              institution: "example bank",
            },
          ],
          category_ids: [],
        },
        revision: null,
      },
    ]);
    expect(button("Add payee")).toHaveFocus();
  });

  test("can be added without a text, also while a search hides it", async () => {
    await openForm("Add payee");
    await userEvent.type(field("Search"), "sam");
    await userEvent.type(field("Name"), "Example Toys");
    await userEvent.click(button("Save"));

    await screen.findByText("Example Toys was saved.");
    expect(program.changes[0]?.change).toMatchObject({ aliases: [] });
    expect(payeeNames()).toContain("Example Toys");
  });

  test("of some kinds is asked about each time, until the user decides", async () => {
    await openForm("Add payee");
    await userEvent.selectOptions(field("Kind"), "Person");
    expect(field("Ask each time")).toBeChecked();
    await userEvent.selectOptions(field("Kind"), "Cash");
    expect(field("Ask each time")).not.toBeChecked();

    await userEvent.click(field("Ask each time"));
    await userEvent.selectOptions(field("Kind"), "Store or other company");
    expect(field("Ask each time")).toBeChecked();
  });

  test("is changed and switched off, based on what the user saw", async () => {
    await openForm("Change Example Pets");
    await userEvent.selectOptions(field("Kind"), "Person");
    expect(field("Ask each time")).not.toBeChecked();
    await userEvent.click(field("In use"));
    await userEvent.click(button("Save"));

    await screen.findByText("Example Pets was saved.");
    expect(program.changes).toEqual([
      {
        change: {
          name: "Example Pets",
          kind: "person",
          merchant_type: null,
          ask_each_time: false,
          is_active: false,
          category_ids: [],
        },
        revision: '"4"',
      },
    ]);
    expect(button("Change Example Pets")).toHaveFocus();
  });

  test("needs a name, and one that no other payee has", async () => {
    await openForm("Add payee");
    await userEvent.click(button("Save"));
    expect(await screen.findByText("Enter a name.")).toBeVisible();
    expect(program.changes).toEqual([]);

    program.onChange = () => Promise.resolve(refuse(409, "PAYEE_NAME_TAKEN"));
    await userEvent.type(field("Name"), "example pets");
    await userEvent.click(button("Save"));
    expect(
      await screen.findByText("Another payee has this name already."),
    ).toBeVisible();
    expect(field("Name")).toHaveFocus();
  });

  test.each([
    ["OLD_REVISION", 412, /changed in another tab/],
    ["NOT_FOUND", 404, /deleted in another tab/],
    ["UNEXPECTED_ERROR", 500, /window of the program/],
  ])("is not saved after %s, and the form stays", async (code, status, why) => {
    await openForm("Change Example Pets");
    program.onChange = () => Promise.resolve(refuse(status, code));
    await userEvent.click(button("Save"));

    expect(await screen.findByText(why)).toBeVisible();
    expect(field("Name")).toHaveValue("Example Pets");
  });
});

describe("a text", () => {
  test("is added to a payee", async () => {
    await openForm("Add text to Example Pets");
    expect(field("Text")).toHaveFocus();
    await enterText("PETS 12", "All banks");
    await userEvent.click(button("Save"));

    await screen.findByText("The text of Example Pets was saved.");
    expect(program.changes).toEqual([
      {
        change: { match: "exact", text: "PETS 12", institution: null },
        revision: '"4"',
      },
    ]);
    expect(button("Add text to Example Pets")).toHaveFocus();
  });

  test("is changed, and tried as a replacement", async () => {
    await openForm(START);
    expect(field("Text")).toHaveValue("example pets");
    expect(field("Compare")).toHaveValue("prefix");
    expect(field("Bank")).toHaveDisplayValue("Example Bank");

    await waitFor(() => {
      expect(program.tried).toEqual([
        {
          match: "prefix",
          text: "example pets",
          institution: "example bank",
          payee_id: "pets",
          row_ids: [],
          alias_id: "text-1",
        },
      ]);
    });
    await userEvent.type(field("Text"), " shop");
    await userEvent.click(button("Save"));
    await screen.findByText("The text of Example Pets was saved.");
    expect(program.payees[0]?.aliases[0]?.text).toBe("example pets shop");
  });

  test("keeps a bank that no account has any more", async () => {
    await openForm('Change text: Is "s sample" · old bank');
    expect(field("Bank")).toHaveDisplayValue("old bank");
    await userEvent.click(button("Save"));

    await screen.findByText("The text of Sam Sample was saved.");
    expect(program.changes[0]?.change).toMatchObject({
      institution: "old bank",
    });
  });

  test("is removed without a question, and the focus stays with its payee", async () => {
    openPage(program, "#/payees");
    await press('Remove text: Is "pets online" · All banks');

    await screen.findByText("The text of Example Pets was removed.");
    expect(program.changes).toEqual([{ change: null, revision: '"4"' }]);
    expect(screen.queryByText(/pets online/)).toBeNull();
    expect(button("Add text to Example Pets")).toHaveFocus();
  });

  test("that was not removed is still shown, with the reason", async () => {
    program.onChange = () => Promise.resolve(refuse(412, "OLD_REVISION"));
    openPage(program, "#/payees");
    await press('Remove text: Is "pets online" · All banks');

    expect(await screen.findByText(/text was not removed/)).toBeVisible();
    expect(screen.getByText(/pets online/)).toBeVisible();
  });

  test("needs a bank, and never gets all banks by itself", async () => {
    await openForm("Add text to Example Pets");
    await userEvent.type(field("Text"), "pets 12");
    await userEvent.click(button("Save"));

    expect(
      await screen.findByText("Choose the bank, or all banks."),
    ).toBeVisible();
    expect(program.changes).toEqual([]);
  });

  test("of a new payee needs a bank too", async () => {
    await openForm("Add payee");
    await userEvent.type(field("Name"), "Example Toys");
    await userEvent.type(field("Text (optional)"), "toys");
    await userEvent.click(button("Save"));

    expect(
      await screen.findByText("Choose the bank, or all banks."),
    ).toBeVisible();
    expect(program.changes).toEqual([]);
  });

  test("needs two characters if it is a start", async () => {
    await openForm("Add text to Example Pets");
    await userEvent.selectOptions(field("Compare"), "The start of the name");
    await enterText("  p ");
    await userEvent.click(button("Save"));

    expect(await screen.findByText(/at least 2 characters/)).toBeVisible();
    expect(program.changes).toEqual([]);
    expect(program.tried).toEqual([]);

    await userEvent.selectOptions(field("Compare"), "The whole name");
    await userEvent.click(button("Save"));
    await screen.findByText("The text of Example Pets was saved.");
  });

  test.each([
    ["TEXT_TAKEN", "Sam Sample has this text already."],
    [
      "TEXT_TAKEN_BY_SWITCHED_OFF",
      "Sam Sample has this text already, but is switched off. Switch it on, or remove the text there.",
    ],
  ])("that another payee has names it (%s)", async (code, why) => {
    program.accounts = [
      { ...CHECKING },
      { ...CHECKING, institution: "Old Bank" },
    ];
    await openForm("Add text to Example Pets");
    await enterText("S  Sample", "Old Bank");
    program.onChange = () => Promise.resolve(refuse(409, code));
    await userEvent.click(button("Save"));

    expect(await screen.findByText(why)).toBeVisible();
    expect(field("Text")).toHaveFocus();
  });

  test("can only be for all banks if no account has a bank", async () => {
    program.accounts = [{ ...CHECKING, institution: "" }];
    program.payees = [{ ...PETS, aliases: [] }];
    openPage(program, "#/payees");
    await press("Add text to Example Pets");

    expect(
      await screen.findByText(/None of your accounts has a bank name/),
    ).toBeVisible();
    expect(
      screen.getByRole("link", { name: "Go to your accounts" }),
    ).toHaveAttribute("href", "#/accounts");
    expect(
      within(field("Bank"))
        .getAllByRole("option")
        .map((one) => one.textContent),
    ).toEqual(["Choose", "All banks"]);
  });
});

describe("another tab", () => {
  /** The page asks again when the user comes back to it. */
  async function comeBack() {
    const before = program.fetch.mock.calls.length;
    act(() => {
      window.dispatchEvent(new Event("visibilitychange"));
    });
    await waitFor(() => {
      expect(program.fetch.mock.calls.length).toBeGreaterThan(before);
    });
    await act(() => new Promise((done) => setTimeout(done, 20)));
  }

  test.each([
    ["Change Example Pets", "Name"],
    ["Add text to Example Pets", "Text"],
    [START, "Text"],
  ])("deletes the payee of an open form: %s", async (name, input) => {
    await openForm(name);
    await userEvent.clear(field(input));
    await userEvent.type(field(input), "Example Animals");
    program.payees = [SAM];
    await comeBack();
    expect(field(input)).toHaveValue("Example Animals");
    if (input === "Text")
      await userEvent.selectOptions(field("Bank"), "Example Bank");
    await press("Save");

    expect(await screen.findByText(/deleted in another tab/)).toBeVisible();
    expect(field(input)).toHaveValue("Example Animals");
    await press("Cancel");

    // Its button is gone, and the page can still be used.
    expect(payeeNames()).toEqual(["Sam Sample"]);
    expect(button("Add payee")).toHaveFocus();
    expect(button("Change Sam Sample")).not.toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  test("changes the payee of an open form", async () => {
    await openForm("Change Example Pets");
    program.payees = [{ ...PETS, name: "Example Animals", revision: 5 }, SAM];
    await press("Save");

    expect(
      await screen.findByText(/Cancel to see the current state/),
    ).toBeVisible();
    await press("Cancel");
    expect(payeeNames()).toEqual(["Example Animals", "Sam Sample"]);
    expect(button("Change Example Animals")).toHaveFocus();
  });
});

describe("trying a text", () => {
  test("shows what it would do, and saves nothing", async () => {
    answer({
      fits: 3,
      decides: 2,
      names: [
        { name: "pets 12", rows: 2, payees: [] },
        { name: "pets 13", rows: 1, payees: ["Sam Sample"] },
      ],
      names_not_shown: 4,
      takes_from: [{ payee_id: "sam", payee_name: "Sam Sample", rows: 1 }],
      files_not_counted: 1,
    });
    await openForm("Add text to Example Pets");
    await enterText("pets 1");

    expect(
      await screen.findByText(/3 open rows fit\. 2 of them/),
    ).toBeVisible();
    const names = screen.getByRole("list", { name: "Names that fit" });
    expect(names).toHaveTextContent("pets 12 (2 rows)");
    expect(names).toHaveTextContent(
      "pets 13 (1 row) already belongs to Sam Sample",
    );
    expect(names.textContent.match(/belongs/g)).toHaveLength(1);
    expect(names).toHaveTextContent("and 4 more names");
    expect(
      screen.getByText("They have 6 different names. The 2 most frequent are:"),
    ).toBeVisible();
    expect(screen.getByText("It takes 1 row from Sam Sample.")).toBeVisible();
    expect(screen.getByText(/1 open file not counted/)).toBeVisible();
    expect(program.changes).toEqual([]);
  });

  test("says before saving if no row fits", async () => {
    await openForm("Add text to Example Pets");
    await enterText("nothing");
    expect(
      await screen.findByText("This text fits no open row."),
    ).toBeVisible();
  });

  test("says that a short start matches whole words only, before a bank is chosen", async () => {
    await openForm("Add text to Example Pets");
    const note = "Short texts match whole words only.";
    await userEvent.type(field("Text"), "mac");
    expect(screen.queryByText(note)).toBeNull(); // the whole name
    await userEvent.selectOptions(field("Compare"), "The start of the name");
    expect(screen.getByText(note)).toBeVisible();
    await userEvent.type(field("Text"), "ys");
    expect(screen.queryByText(note)).toBeNull();

    await userEvent.clear(field("Text"));
    await userEvent.type(field("Text"), "m");
    expect(screen.queryByText(note)).toBeNull(); // it cannot be saved
    await userEvent.type(field("Text"), "ac");
    await userEvent.selectOptions(field("Bank"), "Example Bank");
    await userEvent.click(button("Save"));
    await screen.findByText("The text of Example Pets was saved.");
    expect(program.changes).toEqual([
      {
        change: { match: "prefix", text: "mac", institution: "example bank" },
        revision: '"4"',
      },
    ]);
  });

  test("a short start for one bank names the texts for all banks that lose", async () => {
    program.payees = [PETS, SAM, hardware(general("mac hardware"))];
    await openForm("Add text to Example Pets");
    await userEvent.selectOptions(field("Compare"), "The start of the name");
    await userEvent.type(field("Text"), "Mac");
    expect(screen.queryByText(/would also win/)).toBeNull(); // no bank yet
    await userEvent.selectOptions(field("Bank"), "All banks");
    expect(screen.queryByText(/would also win/)).toBeNull();
    await userEvent.selectOptions(field("Bank"), "Example Bank");
    expect(
      screen.getByText(
        'At this bank, "mac" would also win over "mac hardware", which belongs to Example Hardware. To keep both, save "mac hardware" for this bank too.',
      ),
    ).toBeVisible();
    // Only a note.
    await userEvent.click(button("Save"));
    await screen.findByText("The text of Example Pets was saved.");
  });

  test("but not the texts of the same payee, and says if both cannot be kept", async () => {
    program.payees = [
      { ...PETS, aliases: [...PETS.aliases, general("mac pets")] },
      hardware(general("mac")),
    ];
    await openForm("Add text to Example Pets");
    await userEvent.selectOptions(field("Compare"), "The start of the name");
    await enterText("mac");
    expect(
      screen.getByText(
        'At this bank, "mac" would also win over "mac", which belongs to Example Hardware. For this bank, only one payee can have it.',
      ),
    ).toBeVisible();
  });

  test("several such texts are listed, and only the first five", async () => {
    program.payees = [
      PETS,
      hardware(
        general("mac"),
        ...["a", "b", "c", "d", "e", "f"].map((one) => general(`mac ${one}`)),
      ),
    ];
    await openForm("Add text to Example Pets");
    await userEvent.selectOptions(field("Compare"), "The start of the name");
    await enterText("mac");
    const list = screen.getByRole("list", { name: "Texts that it wins over" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((one) => one.textContent),
    ).toEqual([
      '"mac", which belongs to Example Hardware. For this bank, only one payee can have it.',
      '"mac a", which belongs to Example Hardware',
      '"mac b", which belongs to Example Hardware',
      '"mac c", which belongs to Example Hardware',
      '"mac d", which belongs to Example Hardware',
      "and 2 more texts",
    ]);
  });

  test("says how a text that a name contains works, and saves it", async () => {
    await openForm("Add text to Example Pets");
    await userEvent.selectOptions(field("Compare"), "Contains");
    expect(
      screen.getByText(
        /"Contains" finds whole words anywhere in a name\. It is the last resort\.$/,
      ),
    ).toBeVisible();
    await enterText("f", "Example Bank");
    expect(screen.queryByText(/matches whole words only/)).toBeNull();
    await userEvent.click(button("Save"));
    expect(
      await screen.findByText(
        'A text for "Contains" needs at least 2 characters.',
      ),
    ).toBeVisible();
    expect(program.changes).toEqual([]);

    await userEvent.type(field("Text"), "uel");
    expect(
      screen.getByText(
        /matches whole words only.*always.*ready without review/,
      ),
    ).toBeVisible();
    await userEvent.click(button("Save"));
    await screen.findByText("The text of Example Pets was saved.");
    expect(program.changes).toEqual([
      {
        change: {
          match: "contains",
          text: "fuel",
          institution: "example bank",
        },
        revision: '"4"',
      },
    ]);
    expect(await screen.findByText(/Contains "fuel" · /)).toBeVisible();
  });

  test("says which rows stay cash, go to review or have a better text", async () => {
    const answer = {
      ...NO_ROWS,
      fits: 8,
      decides: 2,
      stays_cash: 1,
      goes_to_review: 2,
      names: [{ name: "example lender", rows: 8, payees: ["Example Books"] }],
      takes_from: [{ payee_id: "books", payee_name: "Example Books", rows: 2 }],
    };
    program.onTry = () => Promise.resolve(Response.json(answer));
    await openForm("Add text to Example Pets");
    await userEvent.selectOptions(field("Compare"), "Contains");
    await enterText("lender");
    expect(
      await screen.findByText(
        "8 open rows fit. Another text fits 3 of them as well or better.",
      ),
    ).toBeVisible();
    expect(
      screen.getByText("1 row stays cash, because the bank marks it as cash."),
    ).toBeVisible();
    expect(
      screen.getByText(
        "2 rows go to review, because a text of another payee fits equally well.",
      ),
    ).toBeVisible();
    expect(screen.getByText(/already belongs to Example Books/)).toBeVisible();
    expect(screen.queryByText(/most frequent/)).toBeNull(); // all are listed
    // Not "It takes": this payee does not get those that go to review.
    expect(
      screen.getByText("2 rows no longer belong to Example Books."),
    ).toBeVisible();
  });

  test("does not blame another text if all other rows stay cash", async () => {
    const answer = {
      ...NO_ROWS,
      fits: 3,
      decides: 0,
      stays_cash: 2,
      goes_to_review: 1,
      names: [{ name: "example lender", rows: 3, payees: [] }],
    };
    program.onTry = () => Promise.resolve(Response.json(answer));
    await openForm("Add text to Example Pets");
    await userEvent.selectOptions(field("Compare"), "Contains");
    await enterText("lender");
    expect(await screen.findByText("3 open rows fit.")).toBeVisible();
    expect(
      screen.getByText(
        "2 rows stay cash, because the bank marks them as cash.",
      ),
    ).toBeVisible();
    expect(screen.getByText(/^1 row goes to review/)).toBeVisible();
  });

  test("waits for a bank", async () => {
    await openForm("Add text to Example Pets");
    await userEvent.type(field("Text"), "pets");
    expect(screen.getByText(/Choose the bank to see/)).toBeVisible();
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(program.tried).toEqual([]);
  });

  test("a late answer never replaces a newer one", async () => {
    const late: (() => void)[] = [];
    program.onTry = ({ text }: TextToTry) =>
      new Promise((resolve) => {
        const send = () => {
          const names = [{ name: `fits ${text}`, rows: 1, payees: [] }];
          resolve(Response.json({ ...NO_ROWS, fits: 1, decides: 1, names }));
        };
        if (text === "one") late.push(send);
        else send();
      });
    await openForm("Add text to Example Pets");
    await enterText("one");
    await waitFor(() => {
      expect(late).toHaveLength(1);
    });
    await userEvent.type(field("Text"), " two");
    expect(await screen.findByText(/fits one two/)).toBeVisible();
    late[0]?.();
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(screen.getByText(/fits one two/)).toBeVisible();
    expect(screen.queryByText("fits one (1 row)")).toBeNull();
  });

  test("an old result disappears while the next text is typed", async () => {
    await openForm("Add text to Example Pets");
    await enterText("nothing");
    await screen.findByText("This text fits no open row.");
    await userEvent.type(field("Text"), "x");
    expect(screen.queryByText("This text fits no open row.")).toBeNull();
  });

  test("offers a shared start, but never switches by itself", async () => {
    program.onTry = ({ match }: TextToTry) =>
      Promise.resolve(
        Response.json({
          ...NO_ROWS,
          shared_start:
            match === "exact"
              ? { text: "example store", other_names: 3 }
              : null,
        }),
      );
    await openForm("Add text to Example Pets");
    await enterText("EXAMPLE STORE 12");

    expect(
      await screen.findByText(
        '3 other names without a payee start with "example store".',
      ),
    ).toBeVisible();
    expect(field("Compare")).toHaveValue("exact");

    await userEvent.click(button("Use this start for all of them"));
    expect(field("Compare")).toHaveValue("prefix");
    expect(field("Text")).toHaveValue("example store");
    expect(field("Text")).toHaveFocus();
    await waitFor(() => {
      expect(program.tried.at(-1)).toMatchObject({
        match: "prefix",
        text: "example store",
      });
    });
    expect(program.changes).toEqual([]);
  });

  test("a problem does not stop the user from saving", async () => {
    program.onTry = () => Promise.resolve(refuse(500, "UNEXPECTED_ERROR"));
    await openForm("Add text to Example Pets");
    await enterText("pets 12");
    expect(await screen.findByText(/cannot be checked/)).toBeVisible();
    await userEvent.click(button("Save"));
    expect(
      await screen.findByText("The text of Example Pets was saved."),
    ).toBeVisible();
  });
});

test("open rows are asked for again after a payee was changed", async () => {
  program.session = {
    revision: 1,
    files: [
      {
        ...newFile("file-1", "a.csv"),
        account_id: "id-1",
        reading: program.reading,
      },
    ],
    accounts: [],
    rows: {
      undecided: 0,
      decided: 0,
      not_saved: [],
      changed_after_saving: [],
      in_several_files: 0,
      left_out_after_saving: [],
      unknown_after_saving: [],
    },
    history_name: null,
  };
  const reads = () =>
    program.fetch.mock.calls.filter(
      ([path]) => path === "/api/v1/session/files/file-1",
    ).length;
  openPage(program);
  await userEvent.click(
    await screen.findByRole("button", { name: "Details of a.csv" }),
  );
  await waitFor(() => {
    expect(reads()).toBe(1);
  });

  await userEvent.click(screen.getByRole("link", { name: "Payees" }));
  await press("Change Example Pets");
  await userEvent.click(button("Save"));
  await screen.findByText("Example Pets was saved.");
  await userEvent.click(menuLink("Start"));
  await userEvent.click(
    await screen.findByRole("button", { name: "Details of a.csv" }),
  );

  await waitFor(() => {
    expect(reads()).toBe(2);
  });
});

test.each([
  ["prefix", "m", "The start of a name needs at least 2 characters."],
  ["contains", "f", 'A text for "Contains" needs at least 2 characters.'],
] as const)("says why the program refused a short %s", (match, text, why) => {
  const refused = new ApiError("TEXT_TOO_SHORT");
  expect(whyNoText(refused, { match, text, institution: null }, [])).toBe(why);
});

describe("the texts that a short start for one bank wins over", () => {
  const MINE = {
    match: "prefix",
    text: "Mac",
    institution: "Example Bank",
  } as const;
  const lost = (...aliases: Payee["aliases"]) =>
    outrankedBy(MINE, "pets", [PETS, hardware(...aliases)]).map(
      (one) => one.text,
    );
  const here = { institution: "example bank" };

  test("begin with the same whole word and are for all banks", () => {
    expect(
      lost(
        general("mac hardware"),
        general("mac windsor", { match: "exact" }),
        general("macys"),
        general("mac's place"),
        general("the mac"),
        general("mac garden", { institution: "other bank" }),
      ),
    ).toEqual(["mac hardware", "mac windsor"]);
  });

  test("are kept by a longer text of the same payee for that bank", () => {
    const text = general("mac hardware");
    expect(lost(text, general("mac hardware", here))).toEqual([]);
    expect(lost(text, general("mac hard", here))).toEqual([]);
    expect(lost(text, general("mac hardware north", here))).toHaveLength(1);
    // The whole name for this bank does not keep names that go on.
    const whole = general("mac hardware", { ...here, match: "exact" });
    expect(lost(text, whole)).toHaveLength(1);
    expect(lost({ ...text, match: "exact" }, whole)).toEqual([]);
    // For another bank, or shorter than the new one.
    const other = general("mac hardware", { institution: "other bank" });
    expect(lost(text, other)).toHaveLength(1);
    const long = { ...MINE, text: "m a" };
    const own = hardware(general("m a b"), general("m a", here));
    expect(outrankedBy(long, "pets", [own])).toHaveLength(1);
    expect(lost(general("mac a"), general("mac", here))).toHaveLength(1);
  });

  test("are not those that a name contains, because any start wins over them", () => {
    const contained = { match: "contains" as const };
    expect(lost(general("mac hardware", contained))).toEqual([]);
    // Nor does such a text for the bank keep the rows of a start.
    expect(
      lost(
        general("mac hardware"),
        general("mac hardware", { ...here, ...contained }),
      ),
    ).toHaveLength(1);
  });

  test("say whether both can be kept", () => {
    const all = [hardware(general("mac"), general("mac", { match: "exact" }))];
    expect(
      outrankedBy(MINE, undefined, all).map((one) => one.canBeKept),
    ).toEqual([false, true]);
  });

  test("are not those of the same payee or of one that is switched off", () => {
    const other = hardware(general("mac hardware"));
    expect(outrankedBy(MINE, "hardware", [other])).toEqual([]);
    expect(outrankedBy(MINE, "pets", [{ ...other, is_active: false }])).toEqual(
      [],
    );
  });

  test("are none for a longer start, a whole name or all banks", () => {
    const all = [hardware(general("mac hardware"))];
    for (const change of [
      { text: "mac h" },
      { match: "exact" as const },
      { institution: null },
    ])
      expect(outrankedBy({ ...MINE, ...change }, "pets", all)).toEqual([]);
  });
});
