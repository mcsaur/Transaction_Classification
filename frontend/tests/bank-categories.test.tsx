import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { Account, Category, Payee, ReviewRow } from "@/lib/api";
import { archivedMatchOf, whatBankSays } from "@/lib/correction";
import { describeCategory } from "@/lib/review";

import {
  FakeProgram,
  gasRule,
  incompleteRow,
  NO_TEXTS,
  openPage,
  payeeDefault,
  refuse,
  reviewRow,
} from "./program";

function category(
  id: string,
  name: string,
  other: Partial<Category> = {},
): Category {
  return {
    id,
    name,
    kind: "expense",
    description: "",
    parent_id: null,
    template_key: null,
    is_active: true,
    revision: 1,
    ...other,
  };
}

const ACCOUNT: Account = {
  id: "one",
  reference_key: "example-one",
  name: "One",
  institution: "Example Bank",
  currency_code: "USD",
  changeover_date: null,
  is_imported: true,
  is_active: true,
  revision: 1,
};

const STORE: Payee = {
  id: "store",
  name: "Example Store",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  revision: 1,
  aliases: [],
  category_ids: [],
};

const ZOO = {
  institution: "example bank",
  bank_category: "zoo",
  category_id: "fun",
};

/** The suggestion of a row whose category the bank sent. */
const FROM_BANK: ReviewRow["category"] = {
  reason: "bank_category",
  candidates: [{ id: "food", name: "Food", parent_name: null }],
  archived_match: null,
  day: null,
};

/** A match that stays at the old bank. */
const LEFT = {
  bank_category: "zoo",
  category_id: "fun",
  new_category_id: "food",
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [ACCOUNT];
  program.categories = [
    category("food", "Food"),
    category("fun", "Fun"),
    category("old", "Old", { is_active: false }),
    category("pay", "Pay", { kind: "income" }),
  ];
  program.bankCategories = { revision: 4, mappings: [ZOO] };
  program.openBankCategories = {
    found: [
      { institution: "Example Bank", bank_category: "Fast Food", rows: 12 },
      { institution: "Example Bank", bank_category: "Zoo", rows: 1 },
    ],
    not_shown: 0,
    files_not_counted: 0,
  };
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

function field(name: string) {
  return screen.getByLabelText(name);
}

function shown(name: string) {
  return within(field(name)).getByRole("option", { selected: true })
    .textContent;
}

async function openForm() {
  openPage(program, "#/categories");
  await userEvent.click(
    await screen.findByRole("button", { name: "Match bank categories" }),
  );
  await screen.findByRole("heading", { name: "Match bank categories" });
}

describe("matching", () => {
  test("offers the categories of the open files, and saves only on Save", async () => {
    await openForm();
    const bank = within(screen.getByRole("group", { name: "Example Bank" }));
    expect(bank.getAllByRole("combobox")).toHaveLength(2);
    expect(field("Fast Food")).toHaveFocus();
    expect(field("Fast Food")).toHaveAccessibleDescription(/^12 open rows/);
    expect(shown("Fast Food")).toBe("None");
    expect(shown("Zoo")).toBe("Fun");
    expect(within(field("Zoo")).queryByText(/Old/)).toBeNull();

    await userEvent.selectOptions(field("Fast Food"), "Food");
    expect(program.changes).toEqual([]);
    await userEvent.click(button("Save"));

    expect(
      await screen.findByText("The bank categories were saved."),
    ).toBeVisible();
    expect(program.changes).toEqual([
      {
        change: {
          mappings: [
            {
              institution: "Example Bank",
              bank_category: "Fast Food",
              category_id: "food",
            },
            {
              institution: "Example Bank",
              bank_category: "Zoo",
              category_id: "fun",
            },
          ],
        },
        revision: '"4"',
      },
    ]);
    expect(button("Match bank categories")).toHaveFocus();
    expect(await screen.findAllByText("Used by 1 bank category")).toHaveLength(
      2,
    );
  });

  test("keeps what is saved for files that are not open", async () => {
    program.openBankCategories.found = [];
    program.bankCategories.mappings = [
      ZOO,
      { ...ZOO, institution: "other bank", category_id: "old" },
    ];
    await openForm();
    // The other bank has no account any more, so it is written as it is saved.
    const other = within(screen.getByRole("group", { name: "other bank" }));
    const old = other.getByLabelText("zoo");
    expect(old).toHaveAccessibleDescription(/^Not in the open files/);
    expect(old).toHaveDisplayValue("Old (archived)");
    expect(old).toHaveAccessibleDescription(
      /archived, so it is not suggested on the page Review\./,
    );
    const mine = within(screen.getByRole("group", { name: "Example Bank" }));
    await userEvent.selectOptions(mine.getByLabelText("zoo"), "None");
    await userEvent.click(button("Save"));

    await screen.findByText("The bank categories were saved.");
    expect(program.bankCategories.mappings).toEqual([
      { ...ZOO, institution: "other bank", category_id: "old" },
    ]);
  });

  test("says if nothing is different, also after a choice was taken back", async () => {
    await openForm();
    await userEvent.selectOptions(field("Zoo"), "Food");
    await userEvent.selectOptions(field("Zoo"), "Fun");
    await userEvent.click(button("Save"));
    expect(await screen.findByText(/Nothing is different yet/)).toBeVisible();
    expect(program.changes).toEqual([]);

    await userEvent.click(button("Cancel"));
    expect(button("Match bank categories")).toHaveFocus();
  });

  test("a change in another tab keeps the choice, and nothing is repeated", async () => {
    await openForm();
    await userEvent.selectOptions(field("Fast Food"), "Food");
    program.bankCategories = { revision: 5, mappings: [] };
    await userEvent.click(button("Save"));

    expect(
      await screen.findByText(/what you chose is kept\. Check it/),
    ).toHaveRole("alert");
    expect(shown("Fast Food")).toBe("Food");
    // This one was not changed here, so it shows what the other tab did.
    expect(shown("Zoo")).toBe("None");
    expect(field("Zoo")).toHaveAccessibleDescription(
      /Changed in another tab\. Saved now: None\./,
    );
    expect(field("Fast Food")).not.toHaveAccessibleDescription(/another tab/);
    expect(screen.getByText(/^1 match was changed/)).toHaveRole("status");
    expect(program.changes).toHaveLength(1);

    await userEvent.click(button("Save"));
    await screen.findByText("The bank categories were saved.");
    expect(program.bankCategories.mappings).toHaveLength(1);
  });

  test("shows the new value next to my choice, also if the match was removed", async () => {
    program.openBankCategories.found = [];
    program.bankCategories.mappings = [ZOO, { ...ZOO, bank_category: "park" }];
    await openForm();
    await userEvent.selectOptions(field("zoo"), "Food");
    await userEvent.selectOptions(field("park"), "Food");
    program.bankCategories = {
      revision: 5,
      mappings: [{ ...ZOO, category_id: "old" }],
    };
    await userEvent.click(button("Save"));

    expect(await screen.findByText(/^2 matches were changed/)).toBeVisible();
    expect(shown("zoo")).toBe("Food");
    expect(field("zoo")).toHaveAccessibleDescription(
      /Saved now: Old \(archived\)\./,
    );
    expect(shown("park")).toBe("Food");
    expect(field("park")).toHaveAccessibleDescription(/Saved now: None\./);

    await userEvent.click(button("Save"));
    await screen.findByText("The bank categories were saved.");
    expect(program.bankCategories.mappings).toEqual([
      { ...ZOO, category_id: "food" },
      { ...ZOO, bank_category: "park", category_id: "food" },
    ]);
  });

  test("a change that arrives without a click is not overwritten unseen", async () => {
    await openForm();
    await userEvent.selectOptions(field("Zoo"), "Food");
    program.bankCategories = {
      revision: 5,
      mappings: [{ ...ZOO, category_id: "old" }],
    };
    // Coming back to this tab loads the current state.
    window.dispatchEvent(new Event("visibilitychange"));
    expect(await screen.findByText(/^1 match was changed/)).toBeVisible();
    await userEvent.click(button("Save"));

    expect(await screen.findByText(/what you chose is kept/)).toBeVisible();
    expect(program.bankCategories.revision).toBe(5);
    await userEvent.click(button("Save"));
    await screen.findByText("The bank categories were saved.");
  });

  test("a change made before the form was opened is not marked", async () => {
    openPage(program, "#/categories");
    const open = await screen.findByRole("button", {
      name: "Match bank categories",
    });
    program.bankCategories = { revision: 5, mappings: [] };
    // The saved matches arrive last, so the older ones would be shown first.
    vi.stubGlobal("fetch", async (input: string, init?: RequestInit) => {
      if (input.endsWith("/bank-category-mappings"))
        await new Promise((done) => setTimeout(done, 100));
      return program.fetch(input, init);
    });
    await userEvent.click(open);
    await waitFor(() => {
      expect(shown("Zoo")).toBe("None");
    });
    expect(screen.queryByText(/another tab/)).toBeNull();
  });

  test("says if a category was archived in another tab", async () => {
    await openForm();
    await userEvent.selectOptions(field("Fast Food"), "Food");
    program.onChange = () => Promise.resolve(refuse(409, "ARCHIVED_CATEGORY"));
    program.categories = program.categories.filter((one) => one.id !== "food");
    await userEvent.click(button("Save"));

    expect(await screen.findByText(/deleted or archived/)).toBeVisible();
    expect(shown("Fast Food")).toBe("Not there any more");
  });

  test("says what is left out and why", async () => {
    program.openBankCategories = {
      found: [
        { institution: "", bank_category: "Zoo", rows: 3 },
        { institution: "", bank_category: "Park", rows: 1 },
      ],
      not_shown: 7,
      files_not_counted: 1,
    };
    program.bankCategories.mappings = [];
    await openForm();
    expect(screen.getByText(/There is nothing to match/)).toBeVisible();
    expect(screen.getByText(/^4 rows with a bank category/)).toBeVisible();
    expect(screen.getByText(/^1 file is left out/)).toBeVisible();
    expect(screen.getByText(/7 more are in the open files/)).toBeVisible();
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(
      screen.getByText(/There is nothing to match/).parentElement,
    ).toHaveFocus();
  });

  test("is not offered without categories", async () => {
    program.categories = [];
    openPage(program, "#/categories");
    await screen.findByText("No categories yet.");
    expect(
      screen.queryByRole("button", { name: "Match bank categories" }),
    ).toBeNull();
  });

  test("axe-core finds no problem in the form", async () => {
    await openForm();
    const { violations } = await axe.run(document, {
      rules: { "color-contrast": { enabled: false } }, // needs a real browser
    });
    expect(violations.map(({ id }) => id)).toEqual([]);
  });
});

describe("a matched category", () => {
  test("cannot be deleted, and a merge counts it before it asks", async () => {
    program.payees = [{ ...STORE, category_ids: ["fun"] }];
    openPage(program, "#/categories");
    expect(
      await screen.findByText("Used by 1 payee and 1 bank category"),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Delete Fun" })).toBeNull();
    await userEvent.click(button("Merge Fun"));
    await userEvent.selectOptions(field("Into"), "Food");
    await userEvent.click(button("Merge"));
    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent(
      "1 payee and 1 bank category will have Food instead",
    );
    await userEvent.click(
      within(question).getByRole("button", { name: "Merge" }),
    );
    expect(
      await screen.findByText(/and 1 payee and 1 bank category changed\./),
    ).toBeVisible();
    // Taken over at once, so that saving the form is not refused.
    await userEvent.click(button("Match bank categories"));
    expect(await screen.findByLabelText("Zoo")).toHaveDisplayValue("Food");
    await userEvent.selectOptions(field("Zoo"), "None");
    await userEvent.click(button("Save"));
    await screen.findByText("The bank categories were saved.");
  });

  test("counts the rules, and moves them", async () => {
    program.rules = [
      gasRule("Snacks", "fun"),
      gasRule("Small", "fun"),
      gasRule("Other", "food"),
    ];
    openPage(program, "#/categories");
    const uses = "1 bank category and 2 rules";
    expect(await screen.findByText(`Used by ${uses}`)).toBeVisible();
    expect(screen.getByText("Used by 1 rule")).toBeVisible();
    // Only what nothing uses can be deleted.
    expect(screen.queryByRole("button", { name: "Delete Food" })).toBeNull();
    await userEvent.click(button("Merge Fun"));
    await userEvent.selectOptions(field("Into"), "Food");
    await userEvent.click(button("Merge"));
    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent(`${uses} will have Food instead`);
    await userEvent.click(
      within(question).getByRole("button", { name: "Merge" }),
    );
    expect(
      await screen.findByText(/1 bank category and 2 rules changed\./),
    ).toBeVisible();
    expect(
      await screen.findByText(/Used by 1 bank category and 3 rules/),
    ).toBeVisible();
  });

  test("counts together with payees and choices", async () => {
    program.payees = [{ ...STORE, category_ids: ["fun"] }];
    program.payeeDefaults = [
      payeeDefault("one", "fun"),
      payeeDefault("two", "fun"),
      payeeDefault("one", "food"),
    ];
    openPage(program, "#/categories");
    const uses = '1 payee, 1 bank category and 2 "always" choices';
    expect(await screen.findByText(`Used by ${uses}`)).toBeVisible();
    expect(screen.getByText('Used by 1 "always" choice')).toBeVisible();
    expect(screen.queryByRole("button", { name: "Delete Food" })).toBeNull();
    await userEvent.click(button("Merge Fun"));
    await userEvent.selectOptions(field("Into"), "Food");
    await userEvent.click(button("Merge"));
    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent(`${uses} will have Food instead`);
    await userEvent.click(
      within(question).getByRole("button", { name: "Merge" }),
    );
    expect(
      await screen.findByText(/2 "always" choices changed\./),
    ).toBeVisible();
    // The list counts them at the other category at once.
    expect(
      await screen.findByText(/Used by .* and 3 "always" choices/),
    ).toBeVisible();
  });

  test("goes along to another bank name", async () => {
    program.rename = {
      ...NO_TEXTS,
      taken: 2,
      categories_taken: 1,
      categories_left: [
        LEFT,
        { ...LEFT, bank_category: "park", new_category_id: "old" },
      ],
    };
    openPage(program, "#/accounts");
    await userEvent.click(
      await screen.findByRole("button", { name: "Change One" }),
    );
    await userEvent.clear(field("Bank"));
    await userEvent.type(field("Bank"), "New");
    await userEvent.click(button("Save"));

    const question = within(await screen.findByRole("alertdialog"));
    expect(
      question.getByText(/You have 2 texts and 3 bank categories for/),
    ).toBeVisible();
    expect(
      question.getByLabelText("Take 2 texts and 1 bank category along"),
    ).toBeChecked();
    expect(
      question.getByText(/^2 bank categories stay at Example Bank/),
    ).toBeVisible();
    expect(
      await question.findByText(
        '"zoo", matched to Fun. At New, it is matched to Food already.',
      ),
    ).toBeVisible();
    await userEvent.click(question.getByRole("button", { name: "Save" }));

    expect(
      await screen.findByText(/2 texts and 1 bank category taken to New\./),
    ).toBeVisible();
    // As with the texts: the message counts them, and they are named below it.
    expect(
      screen.getByText(/2 bank categories left at Example Bank\./),
    ).toHaveRole("status");
    expect(screen.getByText(/^"zoo", matched to Fun\./)).toBeVisible();
    expect(
      screen.getByText(/^"park", .* matched to Old \(archived\) already/),
    ).toBeVisible();
    expect(program.changes.at(-1)?.change).toMatchObject({ take_texts: true });
  });

  test("is asked about even without any texts", async () => {
    program.rename = { ...NO_TEXTS, categories_unused: 1 };
    openPage(program, "#/accounts");
    await userEvent.click(
      await screen.findByRole("button", { name: "Change One" }),
    );
    await userEvent.clear(field("Bank"));
    await userEvent.click(button("Save"));
    const question = within(await screen.findByRole("alertdialog"));
    expect(
      question.getByText(/^1 bank category for Example Bank will no longer/),
    ).toBeVisible();
    expect(question.queryByRole("checkbox")).toBeNull();
  });

  test.each([
    [{ categories_taken: 1 }, "Take 1 bank category along"],
    [{ categories_left: [LEFT] }, null],
  ])("is asked about if there is nothing else: %o", async (what, choice) => {
    program.rename = { ...NO_TEXTS, ...what };
    openPage(program, "#/accounts");
    await userEvent.click(
      await screen.findByRole("button", { name: "Change One" }),
    );
    await userEvent.type(field("Bank"), " New");
    await userEvent.click(button("Save"));

    const question = within(await screen.findByRole("alertdialog"));
    expect(question.getByText(/^You have 1 bank category for/)).toBeVisible();
    const boxes = question.queryAllByRole("checkbox");
    expect(boxes).toHaveLength(choice ? 1 : 0);
    if (choice) expect(boxes[0]).toHaveAccessibleName(choice);
    expect(
      question.queryAllByText(/^1 bank category stays at Example/),
    ).toHaveLength(choice ? 0 : 1);
    await userEvent.click(question.getByRole("button", { name: "Save" }));
    await screen.findByText(/^One was saved/);
    const sent = program.changes.at(-1)?.change as { take_texts?: boolean };
    expect(sent.take_texts).toBe(choice ? true : undefined);
  });
});

describe("in the review", () => {
  test("the reason says where the suggestion comes from", () => {
    expect(describeCategory(reviewRow("1", { category: FROM_BANK }))).toBe(
      "Suggested category: Food. You matched it to the bank's category.",
    );
  });

  test("an archived match says why nothing is suggested", async () => {
    const archived = {
      reason: "no_payee",
      candidates: [],
      archived_match: { id: "old", name: "Old", parent_name: null },
      day: null,
    } as const;
    const why =
      "You matched the bank's category to Old, but it is archived, so it is not suggested.";
    const category = { ...archived, candidates: [] };
    expect(describeCategory(reviewRow("1", { category }))).toBe(
      `No category yet, because the payee is not known. ${why}`,
    );
    expect(
      describeCategory(
        reviewRow("1", {
          category: { ...FROM_BANK, archived_match: archived.archived_match },
        }),
      ),
    ).not.toContain("archived");

    await openCorrection(category);
    expect(field("Category")).toHaveAccessibleDescription(
      new RegExp(`^Your bank says: Pharmacy\\. ${why}`),
    );
    await userEvent.selectOptions(field("Category"), "Food");
    expect(field("Category")).not.toHaveAccessibleDescription(/archived/);
    await userEvent.selectOptions(field("Category"), "Choose");
    expect(field("Category")).toHaveAccessibleDescription(/archived/);
    // Several categories of the payee suit, so that is why none is suggested.
    await userEvent.selectOptions(field("Payee"), "Example Mall");
    expect(shown("Category")).toBe("Choose");
    expect(field("Category")).not.toHaveAccessibleDescription(/archived/);
    // The payee gives a category, so the reason is not needed any more.
    await userEvent.selectOptions(field("Payee"), "Example Books");
    expect(field("Category")).not.toHaveAccessibleDescription(/archived/);
  });

  test("the form shows what the bank says, also for several rows", () => {
    const rows = (...names: (string | null)[]) =>
      names.map((name) => reviewRow("1", { bank_category: name }));
    expect(whatBankSays(rows(null))).toBeUndefined();
    expect(whatBankSays(rows("Pharmacy", null, "PHARMACY "))).toBe(
      "Your bank says: Pharmacy.",
    );
    expect(whatBankSays(rows("A", "B", "C"))).toBe("Your bank says: A, B, C.");
    expect(whatBankSays(rows("A", "B", "C", "D", "E"))).toBe(
      "Your bank says: A, B, C and 2 others.",
    );
  });

  test("only a match of all rows says why nothing is suggested", () => {
    const row = (id: string | null) =>
      reviewRow("1", {
        category: {
          reason: "no_payee",
          candidates: [],
          archived_match: id ? { id, name: id, parent_name: null } : null,
          day: null,
        },
      });
    expect(archivedMatchOf([row("a"), row("a")])?.id).toBe("a");
    expect(archivedMatchOf([row("a"), row("b")])).toBeNull();
    expect(archivedMatchOf([row("a"), row(null)])).toBeNull();
  });

  async function openCorrection(category = FROM_BANK) {
    program.payees = [
      STORE,
      { ...STORE, id: "books", name: "Example Books", category_ids: ["fun"] },
      {
        ...STORE,
        id: "mall",
        name: "Example Mall",
        category_ids: ["fun", "food"],
      },
    ];
    program.review = [
      { ...incompleteRow("1"), category, bank_category: "Pharmacy" },
    ];
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: /^Correct: / }),
    );
    await waitFor(() => {
      expect(screen.getByRole("option", { name: "Fun" })).toBeInTheDocument();
    });
    expect(shown("Category")).toBe(
      category === FROM_BANK ? "As shown: Food" : "Choose",
    );
  }

  test("a payee without categories keeps the suggestion of the bank", async () => {
    await openCorrection();
    await userEvent.selectOptions(field("Payee"), "Example Store");
    expect(shown("Category")).toBe("As shown: Food");
    await userEvent.click(button("Confirm"));
    await screen.findByText("1 row corrected and confirmed.");
    expect(program.decisions[0]?.decision).toEqual({
      row_ids: ["1"],
      action: "correct",
      payee: { id: "store" },
    });
  });

  test("the category of a payee is stronger, and changing back works", async () => {
    await openCorrection();
    await userEvent.selectOptions(field("Payee"), "Example Books");
    expect(shown("Category")).toBe("Fun");
    await userEvent.selectOptions(field("Payee"), "Example Store");
    expect(shown("Category")).toBe("As shown: Food");
  });
});
