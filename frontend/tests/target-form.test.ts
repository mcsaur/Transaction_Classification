import { globSync, readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";

import type { SavedTarget, TargetDefinition } from "@/lib/api";
import {
  amountsOf,
  asksToCheck,
  draftOf,
  freeKey,
  toSave,
  placesOf,
  valuesOf,
  whatIsWrong,
  withAmounts,
  withMovedColumn,
  type TargetValues,
} from "@/lib/target-form";
import { exampleTargets } from "./program";

/** What the file of a shipped profile says. Whatever has its usual value can be left out. */
interface PackFile extends Omit<
  TargetDefinition,
  "options" | "capabilities" | "hints"
> {
  options: Partial<TargetDefinition["options"]>;
  capabilities: Partial<TargetDefinition["capabilities"]>;
  hints: Partial<TargetDefinition["hints"]>;
}

/** A shipped profile as the program answers it, with everything that its file leaves out. */
function shipped(file: string): TargetDefinition {
  const given = JSON.parse(readFileSync(file, "utf8")) as PackFile;
  const { category_style } = given.options;
  return {
    ...given,
    options: {
      date_format: "YYYY-MM-DD",
      accounts_per_file: "one",
      money_out: "negative",
      decimal_character: ".",
      note: null,
      account_currency: null,
      delimiter: null,
      columns: null,
      ...given.options,
      category_style: category_style
        ? { replace: {}, ...category_style }
        : null,
    },
    capabilities: {
      categories: false,
      linked_transfers: "none",
      duplicates: "none",
      account_names: "exact",
      ...given.capabilities,
    },
    hints: {
      without_category: null,
      saved_file: null,
      import_steps: [],
      import_notes: [],
      ...given.hints,
    },
  };
}

const FILES = globSync("../packs/target-profiles/*.json");

function own(format: "csv" | "qif"): TargetDefinition {
  const found = exampleTargets().find((one) => one.format === format);
  if (!found) throw new Error("no example");
  return found;
}

const CSV = own("csv");
const QIF = own("qif");

/** The values of a profile after some changes in the form. */
function changed(
  definition: TargetDefinition,
  changes: Partial<TargetValues> = {},
): TargetValues {
  return { ...valuesOf(definition), ...changes };
}

function withColumns(...contents: string[]): Pick<TargetValues, "columns"> {
  return {
    columns: contents.map((content) => ({
      content: content as TargetValues["columns"][number]["content"],
      name: content,
    })),
  };
}

test("there are shipped profiles to copy", () => {
  expect(FILES.length).toBeGreaterThan(2);
});

test.each(FILES)("a copy of %s changes only what it must", (file) => {
  const original = shipped(file);
  const values = { ...valuesOf(original), program: "My Copy" };

  expect(toSave(values, original, "my-copy", true, false)).toEqual({
    ...original,
    key: "my-copy",
    program: "My Copy",
    tested_versions: [],
    copied_from: original.program,
    steps_to_check: true,
  });
});

describe("what follows from the columns", () => {
  test("a column for the category means that categories are read", () => {
    const { options, capabilities } = draftOf(
      changed(CSV, {
        ...withColumns("date", "payee", "amount", "category"),
        replace: [{ from: "/", to: "-" }],
      }),
      CSV,
    );

    expect(capabilities.categories).toBe(true);
    expect(options.category_style).toEqual({
      separator: ":",
      replace: { "/": "-" },
    });
  });

  test("without it, nothing about categories is saved", () => {
    const { options, capabilities, hints } = draftOf(
      changed(CSV, { without_category: "Left over.", separator: "" }),
      CSV,
    );

    expect(capabilities.categories).toBe(false);
    expect(options.category_style).toBeNull();
    expect(hints.without_category).toBeNull();
  });

  test("a column for the note means that the bank's text is written", () => {
    const withNote = changed(
      CSV,
      withColumns("date", "payee", "amount", "note"),
    );

    expect(draftOf(withNote, CSV).options.note).toBe("original_text");
    expect(draftOf(changed(CSV), CSV).options.note).toBeNull();
  });

  test("only another column for the account changes the accounts in a file", () => {
    const withAccount = withColumns("date", "account", "payee", "amount");
    const perFile = (old: TargetDefinition, values: Partial<TargetValues>) =>
      draftOf(changed(old, values), old).options.accounts_per_file;
    const oneWithAccount: TargetDefinition = {
      ...CSV,
      options: { ...CSV.options, ...withAccount },
    };
    const many: TargetDefinition = {
      ...oneWithAccount,
      options: { ...oneWithAccount.options, accounts_per_file: "many" },
    };

    expect(perFile(CSV, withAccount)).toBe("many");
    expect(perFile(many, withColumns("date", "payee", "amount"))).toBe("one");
    // It names the account, but has only one in each file.
    expect(perFile(oneWithAccount, {})).toBe("one");
    expect(perFile(QIF, {})).toBe("many");
  });
});

describe("amounts", () => {
  test("two columns take the place of one, and have no signs", () => {
    const values = changed(CSV, {
      ...withColumns("date", "amount", "payee"),
      money_out: "positive",
    });

    const two = { ...values, ...withAmounts(values, "two_columns") };

    expect(two.columns.map((one) => one.content)).toEqual([
      "date",
      "money_out",
      "money_in",
      "payee",
    ]);
    expect([amountsOf(two), two.money_out]).toEqual([
      "two_columns",
      "negative",
    ]);
    expect(withAmounts(two, "positive")).toEqual({
      columns: [
        { content: "date", name: "date" },
        { content: "amount", name: "Amount" },
        { content: "payee", name: "payee" },
      ],
      money_out: "positive",
    });
  });

  test("another sign keeps the name of the column", () => {
    const values = changed(CSV, withColumns("date", "amount", "payee"));

    expect(withAmounts(values, "positive")).toEqual({
      columns: values.columns,
      money_out: "positive",
    });
  });
});

test("columns move by one place", () => {
  const { columns } = withColumns("date", "payee", "amount");

  expect(
    withMovedColumn(columns, "payee", -1).map((one) => one.content),
  ).toEqual(["payee", "date", "amount"]);
  expect(
    withMovedColumn(columns, "payee", 1).map((one) => one.content),
  ).toEqual(["date", "amount", "payee"]);
});

test("only a QIF file can have linked transfers", () => {
  const linked = (old: TargetDefinition, isLinked: boolean) =>
    draftOf(changed(old, { linked: isLinked }), old).capabilities
      .linked_transfers;

  expect(linked(QIF, true)).toBe("same_currency");
  expect(linked(QIF, false)).toBe("none");
  expect(linked(CSV, true)).toBe("none");
});

describe("the reminder to check the steps", () => {
  test.each<[string, TargetDefinition, Partial<TargetValues>]>([
    ["the columns", CSV, withColumns("payee", "date", "amount")],
    ["the separator", CSV, { delimiter: ";" }],
    ["the date format", CSV, { date_format: "DD.MM.YYYY" }],
    ["the signs", CSV, { money_out: "positive" }],
    ["the decimal character", CSV, { decimal_character: "," }],
    ["the linked transfers", QIF, { linked: false }],
  ])("comes after a change of %s", (_, old, changes) => {
    const values = changed(old, changes);

    expect(asksToCheck(values, old, false)).toBe(true);
    expect(toSave(values, old, old.key, false, false).steps_to_check).toBe(
      true,
    );
    // The user says that they are right, or writes others.
    expect(toSave(values, old, old.key, false, true).steps_to_check).toBe(
      false,
    );
    expect(
      toSave(
        { ...values, import_steps: "Another step." },
        old,
        old.key,
        false,
        false,
      ).steps_to_check,
    ).toBe(false);
  });

  test("does not come after any other change, but stays if it was there", () => {
    const values = changed(CSV, {
      program: "Another",
      duplicates: "by_content",
      account_names: "any_case_a_to_z",
      import_notes: "A note.",
      saved_file: "",
    });
    const before = { ...CSV, steps_to_check: true };

    expect(asksToCheck(values, CSV, false)).toBe(false);
    expect(toSave(values, before, "my-csv", false, false).steps_to_check).toBe(
      true,
    );
  });
});

test("the original of a copy is remembered, also after changes", () => {
  const copy = { ...CSV, copied_from: "The Original" };

  expect(toSave(changed(copy), copy, "a", false, false).copied_from).toBe(
    "The Original",
  );
  // The copy of a copy names what it was really copied from.
  expect(toSave(changed(copy), copy, "a", true, false).copied_from).toBe(
    CSV.program,
  );
});

test.each<[TargetDefinition, Partial<TargetValues>, RegExp]>([
  [
    CSV,
    { columns: [{ content: "date", name: " " }] },
    /Type a name for the column with this content: Date/,
  ],
  [
    CSV,
    {
      columns: [
        { content: "date", name: "Example" },
        { content: "payee", name: "EXAMPLE " },
      ],
    },
    /Two columns have the name “EXAMPLE”/,
  ],
  [CSV, { duplicates: "by_number" }, /needs a column with the number/],
  [
    CSV,
    { ...withColumns("date", "payee", "amount", "category"), separator: "" },
    /between the two levels/,
  ],
  [QIF, { replace: [{ from: "", to: "-" }] }, /exactly one character/],
  [QIF, { replace: [{ from: "ab", to: "-" }] }, /exactly one character/],
  [
    QIF,
    {
      replace: [
        { from: "/", to: "-" },
        { from: "/", to: "" },
      ],
    },
    /“\/” is replaced twice/,
  ],
  [QIF, { replace: [{ from: "/", to: "[" }] }, /cannot contain a colon/],
  [QIF, { import_steps: "x\n".repeat(11) }, /at most 10 import steps/],
  [QIF, { import_notes: "x".repeat(301) }, /more than 300 characters/],
])("says what is wrong (%#)", (old, changes, text) => {
  expect(whatIsWrong(changed(old, changes), old)).toEqual([
    expect.stringMatching(text),
  ]);
});

test("what can be saved has nothing wrong", () => {
  expect(whatIsWrong(changed(CSV), CSV)).toEqual([]);
  expect(whatIsWrong(changed(QIF, { duplicates: "by_number" }), QIF)).toEqual(
    [],
  );
  // One character for the user, although JavaScript counts two.
  expect(
    whatIsWrong(changed(QIF, { replace: [{ from: "😀", to: "" }] }), QIF),
  ).toEqual([]);
});

test("says where to look if the program refuses something", () => {
  const problem = (field: string) => ({ field, code: "x", message: "x" });

  expect(
    placesOf([
      problem("hints.import_steps.0"),
      problem("hints.saved_file"),
      problem("options.category_style.separator"),
      // The program found it only when it compared several fields.
      problem(""),
    ]),
  ).toBe(
    "the hints and import steps, which cannot contain a tab or an invisible character, how categories are written, the names of the columns, which cannot start like a formula",
  );
});

test("the key comes from the name and is free", () => {
  const targets = ["my-budget", "other", "other-csv"].map(
    (key) => ({ key }) as SavedTarget,
  );

  expect(freeKey(" Café & Co. ", "csv", targets)).toBe("cafe-co");
  // The same name can be used once for each format.
  expect(freeKey("My Budget", "qif", targets)).toBe("my-budget-qif");
  expect(freeKey("Other", "csv", targets)).toBe("other-csv-2");
  expect(freeKey("!?", "csv", targets)).toBe("");
  expect(freeKey("a ".repeat(60), "csv", targets).length).toBeLessThan(51);
});
