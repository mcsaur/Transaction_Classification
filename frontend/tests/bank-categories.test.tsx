import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, describe, expect, test } from "vitest";

import type { Account, Category, Payee, ReviewRow } from "@/lib/api";
import { describeCategory } from "@/lib/review";

import {
  FakeProgram,
  incompleteRow,
  NO_TEXTS,
  openPage,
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
    expect(program.changes).toHaveLength(1);

    await userEvent.click(button("Save"));
    await screen.findByText("The bank categories were saved.");
    expect(program.bankCategories.mappings).toHaveLength(1);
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

  test("goes along to another bank name", async () => {
    program.rename = {
      ...NO_TEXTS,
      taken: 2,
      categories_taken: 1,
      categories_left: 2,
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
    await userEvent.click(question.getByRole("button", { name: "Save" }));

    expect(
      await screen.findByText(/2 texts and 1 bank category taken to New\./),
    ).toBeVisible();
    expect(screen.getByText(/^2 bank categories stay/)).toBeVisible();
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
    [{ categories_left: 1 }, null],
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
    expect(question.queryAllByText(/bank categor.* at Example/)).toHaveLength(
      choice ? 0 : 1,
    );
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

  async function openCorrection() {
    program.payees = [
      STORE,
      { ...STORE, id: "books", name: "Example Books", category_ids: ["fun"] },
    ];
    program.review = [{ ...incompleteRow("1"), category: FROM_BANK }];
    openPage(program, "#/review");
    await userEvent.click(
      await screen.findByRole("button", { name: /^Correct: / }),
    );
    await waitFor(() => {
      expect(screen.getByRole("option", { name: "Fun" })).toBeInTheDocument();
    });
    expect(shown("Category")).toBe("As shown: Food");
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
