import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { simplify } from "@/lib/accounts";
import {
  addLayout,
  ApiError,
  previewLayout,
  type DateFormat,
  type Layout,
  type LayoutDraft,
  type Preview,
  type RowProblem,
} from "@/lib/api";
import {
  FIRST_FALLBACK,
  patternEntries,
  patternOfProblem,
  readyPatterns,
  whatPatternNeeds,
  type Fallback,
  type PatternValues,
} from "@/lib/type-patterns";

/** What a column can mean (Import Profiles §2), in the order the lists show them. */
export const ROLES = {
  transaction_date: "Date",
  original_description: "Text from the bank",
  amount: "Amount",
  money_out: "Money out",
  money_in: "Money in",
  bank_payee: "Payee from the bank",
  bank_category: "Category from the bank",
  status: "Status",
} as const;

export type Role = keyof typeof ROLES;

/** A layout holds at most this many status values and "no category" values. */
export const MOST_VALUES = 10;

/** Save asks first when more rows than this share are invalid. */
const MOST_INVALID = 0.1;

/** What the user has chosen on the mapping screen. */
export interface MappingValues {
  encoding: Layout["encoding"];
  delimiter: Layout["delimiter"];
  decimal_character: Layout["decimal_character"];
  lines_before_header: number;
  /** The column of each role, by its name in the header. */
  columns: Partial<Record<Role, string>>;
  date_format: DateFormat | "";
  money_out: "" | "negative" | "positive";
  /** For each status value: are its rows imported or skipped? */
  statuses: Record<string, "import" | "skip">;
  /** What the bank writes if it has no category. */
  empty_categories: string[];
  /** The first one that fits a row decides its type. */
  patterns: PatternValues[];
  fallback: Fallback;
  name: string;
}

export const FIRST_VALUES: MappingValues = {
  encoding: "utf-8",
  delimiter: ",",
  decimal_character: ".",
  lines_before_header: 0,
  columns: {},
  date_format: "",
  money_out: "",
  statuses: {},
  empty_categories: [],
  patterns: [],
  fallback: FIRST_FALLBACK,
  name: "",
};

/**
 * The draft to try. Always built in the same order, so that equal drafts have equal text.
 * Patterns that are not filled in yet are left out, so that the result stays visible.
 */
export function draftOf(values: MappingValues): LayoutDraft {
  const { encoding, delimiter, decimal_character, lines_before_header } =
    values;
  const columns = columnsOf(values);
  return {
    encoding,
    delimiter,
    decimal_character,
    lines_before_header,
    columns: Object.keys(columns).length > 0 ? columns : null,
    type_patterns: patternEntries(triedPatterns(values)),
    type_fallback: values.fallback,
  };
}

/** The patterns that the draft contains, in their order. */
function triedPatterns(values: MappingValues): PatternValues[] {
  return readyPatterns(
    values.patterns,
    values.columns.bank_category !== undefined,
  );
}

function columnsOf(values: MappingValues): Record<string, unknown> {
  const { columns, date_format, money_out, statuses } = values;
  const named = (role: Role) => {
    const name = columns[role];
    return name === undefined ? {} : { [role]: { name } };
  };
  const chosen = (choice: "import" | "skip") =>
    Object.keys(statuses).filter((value) => statuses[value] === choice);
  return {
    ...(columns.transaction_date !== undefined && {
      transaction_date: {
        name: columns.transaction_date,
        ...(date_format && { format: date_format }),
      },
    }),
    ...named("original_description"),
    ...(columns.amount !== undefined && {
      amount: { name: columns.amount, ...(money_out && { money_out }) },
    }),
    ...named("money_out"),
    ...named("money_in"),
    ...named("bank_payee"),
    ...(columns.bank_category !== undefined && {
      bank_category: {
        name: columns.bank_category,
        empty_values: values.empty_categories,
      },
    }),
    ...(columns.status !== undefined && {
      status: {
        name: columns.status,
        import: chosen("import"),
        skip: chosen("skip"),
      },
    }),
  };
}

/** The layout to save. The program checks all of it again. */
export function layoutOf(values: MappingValues, header: string[]): Layout {
  const draft = draftOf(values);
  return {
    schema_version: 1,
    key: layoutKey(values.name),
    name: values.name.trim(),
    format_key: "csv",
    encoding: draft.encoding,
    delimiter: draft.delimiter,
    decimal_character: draft.decimal_character,
    lines_before_header: draft.lines_before_header,
    header,
    columns: draft.columns as unknown as Layout["columns"],
    type_patterns: patternEntries(triedPatterns(values)),
    type_fallback: values.fallback,
    // Not on the screen yet (roadmap, M8). Only the general cleanup happens.
    text_cleanup: {
      fixed_positions: [],
      remove_at_start: [],
      remove_at_end: [],
      references: [],
    },
  };
}

/** The key of a new layout, from its name. It never changes later. Empty if there is none. */
export function layoutKey(name: string): string {
  return simplify(simplify(name).slice(0, 60));
}

/**
 * Says what is still missing, in the order of the screen. The program checks the same again;
 * these texts only say it more plainly.
 */
export function whatIsMissing(
  values: MappingValues,
  statusValues: string[] | undefined,
): string[] {
  const { columns, statuses } = values;
  const missing: string[] = [];
  if (columns.transaction_date === undefined)
    missing.push("Choose the column with the date.");
  else if (!values.date_format) missing.push("Choose the date format.");
  if (columns.original_description === undefined)
    missing.push("Choose the column with the text from the bank.");
  const two = columns.money_out !== undefined || columns.money_in !== undefined;
  if (columns.amount !== undefined && two)
    missing.push("Choose either one amount column or two, not both.");
  else if (
    columns.amount === undefined &&
    !(columns.money_out && columns.money_in)
  )
    missing.push(
      "Choose one amount column, or one column each for money out and money in.",
    );
  else if (columns.amount !== undefined && !values.money_out)
    missing.push("Say whether money out is negative or positive.");
  if (columns.status !== undefined) {
    if (statusValues && statusValues.length > MOST_VALUES)
      missing.push(
        `The status column has more than ${String(MOST_VALUES)} different values, so it is probably not a status. Choose Ignore for it.`,
      );
    else if (!Object.values(statuses).includes("import"))
      missing.push("Mark at least one status whose rows are imported.");
  }
  if (values.empty_categories.length > MOST_VALUES)
    missing.push(
      `At most ${String(MOST_VALUES)} values can mean "no category".`,
    );
  values.patterns.forEach((pattern, position) => {
    const needed = whatPatternNeeds(
      pattern,
      columns.bank_category !== undefined,
    );
    if (needed !== null)
      missing.push(`Pattern ${String(position + 1)}: ${needed}`);
  });
  return missing;
}

/**
 * What a problem of the draft is about, in the words of the screen. Only for a draft with nothing
 * missing: then the patterns sent are those on the screen.
 */
export function placeOfProblem(field: string): string {
  const place = patternOfProblem(field);
  if (place !== null) return `pattern ${String(place + 1)}`;
  return field || "the names of the columns";
}

/** Why the file cannot be read with these settings. */
export const NOT_READABLE: Record<NonNullable<Preview["problem"]>, string> = {
  file_too_large: "The file is too large.",
  too_many_rows: "The file has too many lines.",
  not_utf8: "The file is not written in UTF-8. Try Windows-1252.",
  wrong_encoding:
    "The file has characters that Windows-1252 writes differently. Try UTF-8.",
  not_a_text_file: "This is not a CSV file.",
  empty_file:
    "Nothing is left of the file. There may be fewer lines before the header.",
  broken_header:
    "The line with the names of the columns cannot be read. The delimiter may be wrong.",
  unknown_layout: "The program does not know this layout.",
};

/** The share of rows that cannot be read, or 0 without an account. */
export function invalidShare(reading: Preview["reading"]): number {
  if (!reading) return 0;
  const all = reading.totals.transactions + reading.skipped + reading.invalid;
  return all === 0 ? 0 : reading.invalid / all;
}

export function asksBeforeSaving(reading: Preview["reading"]): boolean {
  return invalidShare(reading) > MOST_INVALID;
}

const CAUSES: Record<RowProblem, string> = {
  not_a_date: "The date format may be wrong.",
  not_an_amount: "The decimal character or an amount column may be wrong.",
  too_many_decimals: "The decimal character may be wrong.",
  not_one_amount: "The columns for money out and money in may be wrong.",
  unexpected_sign: "The columns for money out and money in may be wrong.",
  wrong_number_of_columns:
    "The delimiter may be wrong, or the file has lines that are not transactions.",
  broken_quotes:
    "The delimiter may be wrong, or the file has lines that are not transactions.",
  unknown_status: "A status is not marked as imported or skipped.",
  no_text: "The column with the text from the bank may be wrong.",
  value_too_long: "Some rows have unusually long texts.",
  amount_too_large: "Some rows have unusually large amounts.",
};

/** The most likely cause of the invalid rows: that of the most frequent problem. */
export function likelyCause(invalid: { problem: RowProblem }[]): string {
  const counted = new Map<RowProblem, number>();
  for (const { problem } of invalid)
    counted.set(problem, (counted.get(problem) ?? 0) + 1);
  let most: RowProblem | null = null;
  for (const [problem, times] of counted)
    if (most === null || times > (counted.get(most) ?? 0)) most = problem;
  return most === null ? "" : CAUSES[most];
}

/** What a draft made of the file, together with the draft that was sent. */
export interface Tried {
  draft: LayoutDraft;
  /** Amounts are only read for a file with an account. */
  accountId: string | null;
  answer: Preview;
}

/** Waits this long after the last change before the program is asked. */
export const QUIET_TIME = 300;

/**
 * Tries the draft once the user stops changing it. Each answer comes with the draft it is for,
 * so the screen can leave out what belongs to older settings. An answer to an older request
 * never becomes the answer to a newer one.
 */
export function usePreview(
  fileId: string,
  accountId: string | null,
  draft: LayoutDraft,
) {
  const sent = useQuiet(draft);
  return useQuery({
    queryKey: ["preview", fileId, accountId, sent],
    queryFn: async ({ signal }): Promise<Tried> => ({
      draft: sent,
      accountId,
      answer: await previewLayout(fileId, sent, signal),
    }),
    placeholderData: keepPreviousData,
    staleTime: "static",
    gcTime: 0, // the rows of the file are forgotten as soon as they are not shown
    retry: false,
  });
}

/** Returns the value once it has not changed for a moment. The first one at once. */
function useQuiet<Value>(value: Value): Value {
  const [quiet, setQuiet] = useState(value);
  const text = JSON.stringify(value);
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuiet(JSON.parse(text) as Value);
    }, QUIET_TIME);
    return () => {
      clearTimeout(timer);
    };
  }, [text]);
  return quiet;
}

/** Whether two drafts, or parts of them, are the same. */
export function same(one: unknown, other: unknown): boolean {
  return JSON.stringify(one) === JSON.stringify(other);
}

/**
 * Saves the layout and gives it to the file. If the file does not get it, a second try does not
 * save the same layout again.
 */
export function useSaveLayout(choose: (key: string) => Promise<unknown>) {
  const saved = useRef<string | null>(null);
  const mutation = useMutation({
    mutationFn: async (layout: Layout) => {
      const text = JSON.stringify(layout);
      if (saved.current !== text) {
        await addLayout(layout);
        saved.current = text;
      }
      await choose(layout.key);
    },
  });
  return { ...mutation, savedAlready: () => saved.current !== null };
}

/** Whether the name or key is used by another layout. */
export function isNameTaken(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.code === "LAYOUT_NAME_TAKEN" || error.code === "LAYOUT_KEY_TAKEN")
  );
}
