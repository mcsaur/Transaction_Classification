import type { HistoryDraft, HistoryLayout, HistoryPreview } from "@/lib/api";
import {
  FIRST_FILE_VALUES,
  layoutKey,
  missingAmount,
  MOST_VALUES,
  type FileValues,
} from "@/lib/mapping";

/** What a column of an export can mean (Import Profiles §7.1), in the order of the lists. */
export const HISTORY_ROLES = {
  transaction_date: "Date",
  account: "Account",
  payee: "Payee",
  main_category: "Main category",
  category: "Category",
  amount: "Amount",
  money_out: "Money out",
  money_in: "Money in",
  entry_id: "ID of the entry",
  entry_type: "Type of the entry",
} as const;

export type HistoryRole = keyof typeof HISTORY_ROLES;

/** What the user has chosen on the mapping screen for an export. */
export interface HistoryValues extends FileValues<HistoryRole> {
  /** The types that mean a transfer. Only with a column for the type. */
  transfer_types: string[];
  /** What a payee starts with if the entry is a transfer. Only without that column. */
  transfer_starts: string[];
  /** Names that mean no category. */
  placeholders: string[];
}

export const FIRST_HISTORY_VALUES: HistoryValues = {
  ...FIRST_FILE_VALUES,
  transfer_types: [],
  transfer_starts: [],
  placeholders: [],
};

/** The draft to try. Always built in the same order, so that equal drafts have equal text. */
export function historyDraftOf(values: HistoryValues): HistoryDraft {
  const { encoding, delimiter, decimal_character, lines_before_header } =
    values;
  const columns = columnsOf(values);
  return {
    encoding,
    delimiter,
    decimal_character,
    lines_before_header,
    columns: Object.keys(columns).length > 0 ? columns : null,
  };
}

function columnsOf(values: HistoryValues): Record<string, unknown> {
  const { columns, date_format, money_out } = values;
  const column = (role: HistoryRole, more: object | false | "" = {}) => {
    const name = columns[role];
    return name === undefined ? {} : { [role]: { name, ...more } };
  };
  return {
    ...column("transaction_date", date_format && { format: date_format }),
    ...column("account"),
    // With a type, only the type decides. The words would be refused.
    ...column(
      "payee",
      columns.entry_type === undefined && {
        transfer_starts: values.transfer_starts,
      },
    ),
    ...column("main_category"),
    ...column("category", { placeholders: values.placeholders }),
    ...column("amount", money_out && { money_out }),
    ...column("money_out"),
    ...column("money_in"),
    ...column("entry_id"),
    ...column("entry_type", { transfer: values.transfer_types }),
  };
}

/** The layout to save. The program checks all of it again. */
export function historyLayoutOf(
  values: HistoryValues,
  header: string[],
): HistoryLayout {
  const { columns, ...file } = historyDraftOf(values);
  return {
    schema_version: 1,
    key: layoutKey(values.name),
    name: values.name.trim(),
    format_key: "csv",
    ...file,
    header,
    columns: columns as unknown as HistoryLayout["columns"],
  };
}

/** Says what is still missing, in the order of the screen. */
export function whatHistoryNeeds(values: HistoryValues): string[] {
  const { columns } = values;
  const missing: string[] = [];
  if (columns.transaction_date === undefined)
    missing.push("Choose the column with the date.");
  else if (!values.date_format) missing.push("Choose the date format.");
  if (columns.account === undefined)
    missing.push("Choose the column with the account.");
  if (columns.payee === undefined)
    missing.push("Choose the column with the payee.");
  if (columns.category === undefined)
    missing.push("Choose the column with the category.");
  missing.push(...missingAmount(values));
  if (columns.entry_type !== undefined && values.transfer_types.length === 0)
    missing.push(
      "Mark at least one type that means a transfer, or choose Ignore for the column with the type.",
    );
  for (const [words, what] of [
    [
      columns.entry_type === undefined ? [] : values.transfer_types,
      "types can mean a transfer",
    ],
    [
      columns.entry_type === undefined ? values.transfer_starts : [],
      "words can mark a transfer",
    ],
    [values.placeholders, "names can mean no category"],
  ] as const)
    if (words.length > MOST_VALUES)
      missing.push(`At most ${String(MOST_VALUES)} ${what}.`);
  return missing;
}

/** What a problem of the draft is about, in the words of the screen. */
export function placeInHistoryDraft(field: string): string {
  if (field.includes("transfer_starts")) return "the words before a transfer";
  if (field.includes("placeholders")) return "the names that mean no category";
  if (field.startsWith("columns.entry_type.transfer"))
    return "the types that mean a transfer";
  const role = /^columns\.(\w+)/.exec(field)?.[1];
  return role !== undefined && role in HISTORY_ROLES
    ? `the column "${HISTORY_ROLES[role as HistoryRole]}"`
    : "the names of the columns";
}

/** Whether the program accepts the layout and reads at least one entry with it. */
export function isHistoryUsable(tried: HistoryPreview | null): boolean {
  return (
    tried !== null &&
    tried.problem === null &&
    tried.layout_problems.length === 0 &&
    !tried.no_header &&
    tried.reading !== null &&
    tried.reading.entries > 0
  );
}

/** The share of rows that cannot be read. Rows of unknown accounts do not count. */
export function invalidHistoryShare(
  reading: HistoryPreview["reading"],
): number {
  if (!reading) return 0;
  const all = reading.entries + reading.invalid.length;
  return all === 0 ? 0 : reading.invalid.length / all;
}
