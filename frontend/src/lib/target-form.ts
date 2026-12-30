import { simplify } from "@/lib/accounts";
import type {
  SavedTarget,
  TargetDefinition,
  TargetPreview,
  TargetToSave,
} from "@/lib/api";

/*
 * What the form of a budget program shows, and the profile that comes out of it (Export Design,
 * section 2.3). Only the program decides whether a profile can be used.
 */

type Options = TargetDefinition["options"];
type Can = TargetDefinition["capabilities"];
export type Column = NonNullable<Options["columns"]>[number];
export type Content = Column["content"];

export interface TargetValues {
  program: string;
  date_format: Options["date_format"];
  decimal_character: Options["decimal_character"];
  /** Only used for CSV, like the columns. */
  delimiter: NonNullable<Options["delimiter"]>;
  columns: Column[];
  money_out: Options["money_out"];
  separator: string;
  replace: Replacement[];
  /** Whether a QIF file has the bank's text. In a CSV file, its column says so. */
  note: boolean;
  /** Whether a transfer is one linked entry. Only used for QIF. */
  linked: boolean;
  duplicates: Can["duplicates"];
  account_names: Can["account_names"];
  without_category: string;
  saved_file: string;
  /** One in each line. */
  import_steps: string;
  import_notes: string;
}

/** A character that means something else to the program, and what is written instead. */
export interface Replacement {
  from: string;
  to: string;
}

/** What each column contains, with the name that a new one gets. */
export const CONTENTS: Record<Content, { label: string; name: string }> = {
  date: { label: "Date", name: "Date" },
  account: { label: "Account", name: "Account" },
  payee: { label: "Payee", name: "Payee" },
  amount: { label: "Amount", name: "Amount" },
  money_out: { label: "Money out", name: "Money out" },
  money_in: { label: "Money in", name: "Money in" },
  currency: { label: "Currency", name: "Currency" },
  category: { label: "Category", name: "Category" },
  number: { label: "Transaction number", name: "Number" },
  note: { label: "Text from the bank", name: "Notes" },
};

/** The columns that a file can do without. All others are always there. */
const OPTIONAL = [
  "account",
  "currency",
  "category",
  "number",
  "note",
] as const satisfies readonly Content[];

export function isOptional(content: Content): boolean {
  return OPTIONAL.some((one) => one === content);
}

/** The columns that can still be added. */
export function columnsToAdd(columns: Column[]): Content[] {
  return OPTIONAL.filter((one) => !has(columns, one));
}

function has(columns: Column[], content: Content): boolean {
  return columns.some((one) => one.content === content);
}

export type Amounts = Options["money_out"] | "two_columns";

export function amountsOf({ columns, money_out }: TargetValues): Amounts {
  return has(columns, "amount") ? money_out : "two_columns";
}

/** Writes the amounts in another way. New columns stand where the old ones were. */
export function withAmounts(
  { columns }: TargetValues,
  amounts: Amounts,
): Pick<TargetValues, "columns" | "money_out"> {
  if (amounts !== "two_columns" && has(columns, "amount"))
    return { columns, money_out: amounts };
  const wanted: Content[] =
    amounts === "two_columns" ? ["money_out", "money_in"] : ["amount"];
  const isAmount = ({ content }: Column) =>
    ["amount", "money_out", "money_in"].includes(content);
  const place = columns.findIndex(isAmount);
  return {
    columns: [
      ...columns.slice(0, place),
      ...wanted.map(newColumn),
      ...columns.slice(place).filter((one) => !isAmount(one)),
    ],
    // Two columns have no signs.
    money_out: amounts === "two_columns" ? "negative" : amounts,
  };
}

export function newColumn(content: Content): Column {
  return { content, name: CONTENTS[content].name };
}

export function withMovedColumn(
  columns: Column[],
  content: Content,
  by: -1 | 1,
): Column[] {
  const from = columns.findIndex((one) => one.content === content);
  const next = [...columns];
  const [moved] = next.splice(from, 1);
  if (moved) next.splice(from + by, 0, moved);
  return next;
}

export function valuesOf(definition: TargetDefinition): TargetValues {
  const { options, capabilities, hints } = definition;
  return {
    program: definition.program,
    date_format: options.date_format,
    decimal_character: options.decimal_character,
    delimiter: options.delimiter ?? ",",
    columns: options.columns ?? [],
    money_out: options.money_out,
    separator: options.category_style?.separator ?? ":",
    replace: Object.entries(options.category_style?.replace ?? {}).map(
      ([from, to]) => ({ from, to }),
    ),
    note: options.note === "original_text",
    linked: capabilities.linked_transfers !== "none",
    duplicates: capabilities.duplicates,
    account_names: capabilities.account_names,
    without_category: hints.without_category ?? "",
    saved_file: hints.saved_file ?? "",
    import_steps: hints.import_steps.join("\n"),
    import_notes: hints.import_notes.join("\n"),
  };
}

export function linesOf(text: string): string[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

/** Whether the program gets categories. In a CSV file, their column says so. */
export function hasCategories(
  values: TargetValues,
  old: TargetDefinition,
): boolean {
  return old.format === "csv"
    ? has(values.columns, "category")
    : old.capabilities.categories;
}

/** Whether a file can have several accounts. Only another column for the account changes this. */
export function accountsPerFile(
  values: TargetValues,
  old: TargetDefinition,
): Options["accounts_per_file"] {
  const hasAccount = has(values.columns, "account");
  if (hasAccount === has(old.options.columns ?? [], "account"))
    return old.options.accounts_per_file;
  return hasAccount ? "many" : "one";
}

/** The profile without its name and key. What the form does not show stays as it was. */
export function draftOf(
  values: TargetValues,
  old: TargetDefinition,
): Omit<TargetDefinition, "key" | "program" | "copied_from"> {
  const isCsv = old.format === "csv";
  const categories = hasCategories(values, old);
  const note = isCsv ? has(values.columns, "note") : values.note;
  return {
    schema_version: old.schema_version,
    tested_versions: [],
    format: old.format,
    options: {
      ...old.options,
      date_format: values.date_format,
      decimal_character: values.decimal_character,
      accounts_per_file: accountsPerFile(values, old),
      money_out: values.money_out,
      category_style: categories
        ? {
            separator: values.separator,
            replace: Object.fromEntries(
              values.replace.map(({ from, to }) => [from, to]),
            ),
          }
        : null,
      note: note ? "original_text" : null,
      ...(isCsv && {
        delimiter: values.delimiter,
        columns: values.columns.map(({ content, name }) => ({
          content,
          name: name.trim(),
        })),
      }),
    },
    capabilities: {
      categories,
      linked_transfers: !isCsv && values.linked ? "same_currency" : "none",
      duplicates: values.duplicates,
      account_names: values.account_names,
    },
    hints: {
      without_category: (categories && values.without_category.trim()) || null,
      saved_file: values.saved_file.trim() || null,
      import_steps: linesOf(values.import_steps),
      import_notes: linesOf(values.import_notes),
    },
    steps_to_check: false,
  };
}

/** What the import steps usually describe. If it changes, they may be wrong. */
export function describedBySteps(values: TargetValues): string {
  const { columns, delimiter, date_format, money_out, decimal_character } =
    values;
  return JSON.stringify([
    columns.map(({ content, name }) => [content, name.trim()]),
    delimiter,
    date_format,
    money_out,
    decimal_character,
    values.linked,
  ]);
}

/** Whether the user should look at the steps, unless this has happened already. */
export function asksToCheck(
  values: TargetValues,
  old: TargetDefinition,
  isCopy: boolean,
): boolean {
  return (
    isCopy ||
    old.steps_to_check ||
    describedBySteps(values) !== describedBySteps(valuesOf(old))
  );
}

export function hasOtherSteps(
  values: TargetValues,
  old: TargetDefinition,
): boolean {
  return (
    linesOf(values.import_steps).join("\n") !==
    old.hints.import_steps.join("\n")
  );
}

const MOST_LINES = 10;
const LONGEST_LINE = 300;

/** Says what the program would refuse, in the order of the form. It checks everything again. */
export function whatIsWrong(
  values: TargetValues,
  old: TargetDefinition,
): string[] {
  const wrong: string[] = [];
  const { columns } = values;
  if (old.format === "csv") {
    for (const { content, name } of columns)
      if (!name.trim())
        wrong.push(
          `Type a name for the column with this content: ${CONTENTS[content].label}.`,
        );
    for (const name of twice(columns.map((one) => one.name.trim())))
      wrong.push(`Two columns have the name “${name}”.`);
  }
  if (hasCategories(values, old)) wrong.push(...wrongCategories(values));
  if (
    old.format === "csv" &&
    values.duplicates === "by_number" &&
    !has(columns, "number")
  )
    wrong.push(
      "A program that compares transaction numbers needs a column with the number.",
    );
  for (const [what, text] of [
    ["import steps", values.import_steps],
    ["notes", values.import_notes],
  ] as const) {
    const lines = linesOf(text);
    if (lines.length > MOST_LINES)
      wrong.push(`There can be at most ${String(MOST_LINES)} ${what}.`);
    if (lines.some((line) => line.length > LONGEST_LINE))
      wrong.push(
        `One of the ${what} has more than ${String(LONGEST_LINE)} characters.`,
      );
  }
  return wrong;
}

function wrongCategories({ separator, replace }: TargetValues): string[] {
  const wrong: string[] = [];
  if (!separator)
    wrong.push("Type what stands between the two levels of a category.");
  if (replace.some(({ from }) => Array.from(from).length !== 1))
    wrong.push("Each replacement needs exactly one character to replace.");
  for (const from of twice(replace.map((one) => one.from)))
    wrong.push(`“${from}” is replaced twice.`);
  if (
    replace.some(
      ({ to }) =>
        /[:[\]]/.test(to) || (separator !== "" && to.includes(separator)),
    )
  )
    wrong.push(
      "What is written instead cannot contain a colon, a square bracket, or what stands between the levels.",
    );
  return wrong;
}

/** The names that are there more than once, without looking at capitals. */
function twice(names: string[]): string[] {
  const seen = new Set<string>();
  return names.filter((name) => {
    const same = name.toLowerCase();
    const isSecond = same !== "" && seen.has(same);
    seen.add(same);
    return isSecond;
  });
}

/** What to look at if the program refuses something that the page did not notice. */
export function placesOf(problems: TargetPreview["problems"]): string {
  const places = problems.map(({ field }) => {
    if (field.startsWith("options.category_style"))
      return "how categories are written";
    if (field.startsWith("hints"))
      return "the hints and import steps, which cannot contain a tab or an invisible character";
    return "the names of the columns, which cannot start like a formula";
  });
  return [...new Set(places)].join(", ");
}

/** Suggests a key that is still free. Empty if the name has neither letters nor digits. */
export function freeKey(
  name: string,
  format: string,
  targets: SavedTarget[],
): string {
  const start = simplify(simplify(name).slice(0, 50));
  if (!start) return "";
  const taken = new Set(targets.map((one) => one.key));
  let key = start;
  // The same name can be used once for each format.
  for (let number = 1; taken.has(key); number += 1)
    key = `${start}-${format}${number === 1 ? "" : `-${String(number)}`}`;
  return key;
}

/** The profile to save: a new one, or the next version of an own one. */
export function toSave(
  values: TargetValues,
  old: TargetDefinition,
  key: string,
  isCopy: boolean,
  isStepsRight: boolean,
): TargetToSave {
  return {
    ...draftOf(values, old),
    key,
    program: values.program.trim(),
    copied_from: isCopy ? old.program : (old.copied_from ?? null),
    steps_to_check:
      asksToCheck(values, old, isCopy) &&
      !hasOtherSteps(values, old) &&
      !isStepsRight,
  };
}
