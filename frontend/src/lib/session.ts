import {
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";
import { useState } from "react";

import {
  ApiError,
  chooseAccount,
  chooseHistoryLayout,
  chooseLayout,
  closeFile,
  closeHistory,
  finishSession,
  getFileRows,
  getSession,
  openFile,
  openHistory,
  type Account,
  type OpenFile,
  type RowProblem,
  type Session,
} from "@/lib/api";
import { forgetDescriptions } from "@/lib/kept-description";
import { SESSION_CHANGE } from "@/lib/query-client";

const session = queryOptions({
  queryKey: ["session"],
  queryFn: getSession,
});

/** Returns the open files. They are in the program, so they survive a reload of the page. */
export function useSession() {
  return useQuery(session);
}

/**
 * Returns the open files, but never as they were before a change on the page before. Until the new
 * state is there, there is none.
 */
export function useNewSession() {
  const client = useQueryClient();
  const [oldFrom] = useState(() => {
    const before = client.getQueryState(session.queryKey);
    return before?.isInvalidated ? before.dataUpdatedAt : -1;
  });
  const { data, isError, dataUpdatedAt } = useSession();
  return { data: dataUpdatedAt > oldFrom ? data : undefined, isError };
}

/** Returns the rows to check. The browser forgets them as soon as they are not shown. */
export function useFileRows({ id, account_id }: OpenFile) {
  return useQuery({
    queryKey: ["file-rows", id, account_id],
    queryFn: () => getFileRows(id),
    gcTime: 0, // so the payees are right again after a change on the page for payees
  });
}

/** Asks the program again, for example after a change in another tab. */
export function useReloadSession() {
  const client = useQueryClient();
  return () => client.query({ ...session, staleTime: 0 });
}

/**
 * Changes run one after another, so that each is based on the state after the one before. They
 * keep the new state themselves.
 */
const ONE_AT_A_TIME = { scope: { id: SESSION_CHANGE } };

/**
 * Opens files one after another. Returns why files were not opened; the others are open.
 */
export function useOpenFiles() {
  const client = useQueryClient();
  return useMutation({
    ...ONE_AT_A_TIME,
    mutationFn: async (files: File[]) => {
      const refused: string[] = [];
      for (const file of files) {
        try {
          await checkReadable(file);
          keep(client, await openFile(file));
        } catch (error) {
          refused.push(`${file.name}: ${whyNotOpened(error)}`);
        }
      }
      return refused;
    },
    onSettled: () => client.invalidateQueries(session),
  });
}

/** What became of a file that was opened for an account. */
export interface OpenedForAccount {
  name: string;
  /** Null if it was not opened. */
  file: OpenFile | null;
  /** Why it was not opened, or why it did not get the account. */
  problem: string | null;
}

/** Opens one file and gives it an account. It stays open if only the second step fails. */
export function useOpenForAccount() {
  const client = useQueryClient();
  return useMutation({
    ...ONE_AT_A_TIME,
    mutationFn: async ({
      file,
      account,
    }: {
      file: File;
      account: Account;
    }): Promise<OpenedForAccount> => {
      const { name } = file;
      let opened;
      try {
        await checkReadable(file);
        opened = await openFile(file);
      } catch (error) {
        return { name, file: null, problem: whyNotOpened(error) };
      }
      keep(client, opened);
      const added = opened.files.at(-1); // the program adds a file at the end
      if (!added) return { name, file: null, problem: whyNotOpened(null) };
      try {
        const state = await chooseAccount(
          added.id,
          account.id,
          opened.revision,
        );
        keep(client, state);
        const file = state.files.find((one) => one.id === added.id) ?? added;
        return { name, file, problem: null };
      } catch (error) {
        return { name, file: added, problem: whyNothingChanged(error) };
      }
    },
    onSettled: () => client.invalidateQueries(session),
  });
}

/** Opens the export of a budget program. `whyNotOpened` explains the error. */
export function useOpenHistory() {
  const client = useQueryClient();
  return useMutation({
    ...ONE_AT_A_TIME,
    mutationFn: async (file: File) => {
      await checkReadable(file);
      await openHistory(file);
    },
    onSettled: () => client.invalidateQueries(session),
  });
}

/** Chooses one of several layouts that fit the open export. */
export function useChooseHistoryLayout() {
  const client = useQueryClient();
  return useMutation({
    ...ONE_AT_A_TIME,
    mutationFn: (key: string) =>
      chooseHistoryLayout(
        key,
        client.getQueryData(session.queryKey)?.revision ?? 0,
      ),
    // The new revision makes the page ask for the entries again.
    onSettled: () => client.invalidateQueries(session),
  });
}

/** Closes the export of a budget program. The bank files stay open. */
export function useCloseHistory() {
  return useSessionChange((agreed: number | undefined, revision) =>
    closeHistory(agreed ?? revision),
  );
}

export function useChooseAccount(id: string) {
  return useSessionChange(
    ({ accountId, agreed }: { accountId: string; agreed?: number }, revision) =>
      chooseAccount(id, accountId, agreed ?? revision),
  );
}

export function useChooseLayout(id: string) {
  return useSessionChange((key: string, revision) =>
    chooseLayout(id, key, revision),
  );
}

/** Closes a file. If decisions are lost, only in the state that the user agreed to. */
export function useCloseFile(id: string) {
  return useSessionChange((agreed: number | undefined, revision) =>
    closeFile(id, agreed ?? revision),
  );
}

/** Discards everything, but only in the state that the user agreed to discard. */
export function useFinish() {
  return useSessionChange((agreed: number) => finishSession(agreed));
}

function useSessionChange<What>(
  change: (what: What, revision: number) => Promise<Session>,
) {
  const client = useQueryClient();
  return useMutation({
    ...ONE_AT_A_TIME,
    mutationFn: (what: What) =>
      change(what, client.getQueryData(session.queryKey)?.revision ?? 0),
    onSuccess: (state) => {
      keep(client, state);
    },
    onError: () => client.invalidateQueries(session),
  });
}

/** Shows a new state at once. An older one that arrives late never replaces it. */
function keep(client: QueryClient, state: Session) {
  void client.cancelQueries(session);
  client.setQueryData(session.queryKey, (old) =>
    old && old.revision > state.revision ? old : state,
  );
  if (state.history_name === null) forgetDescriptions(client);
}

class NotReadableError extends Error {}

/** Without this, a file that was moved or locked looks as if the program did not answer. */
async function checkReadable(file: File) {
  try {
    await file.slice(0, 1).arrayBuffer();
  } catch {
    throw new NotReadableError();
  }
}

/** Says why an export was not opened. Its columns and encoding have other reasons and advice. */
export function whyNoHistory(error: unknown): string {
  switch (error instanceof ApiError && error.code) {
    case "HISTORY_ALREADY_OPEN":
      return "An export was opened in another tab. The page now shows it.";
    case "NOT_UTF8":
      return "The file is not written in UTF-8. Export it again as CSV in UTF-8.";
    case "NOT_A_TEXT_FILE":
      return "This is not a CSV file. Export it again as CSV.";
    default:
      return whyNotOpened(error);
  }
}

function whyNotOpened(error: unknown): string {
  if (error instanceof NotReadableError)
    return "The browser cannot read this file.";
  switch (error instanceof ApiError && error.code) {
    case "FILE_TOO_LARGE":
      return "The file is larger than 20 MiB.";
    case "TOO_MANY_ROWS":
      return "All open files together can have 50,000 rows. Close another file first.";
    case "NOT_UTF8":
      return "The file is not written in UTF-8. Download it again from your bank as CSV.";
    case "WRONG_ENCODING":
      return "The file is written in another encoding than its bank layout says.";
    case "NOT_A_TEXT_FILE":
      return "This is not a CSV file. Download it again from your bank as CSV.";
    case "EMPTY_FILE":
      return "The file is empty.";
    case "BROKEN_HEADER":
      return "The first line, with the names of the columns, cannot be read.";
    case "INVALID_INPUT":
      return "The file name has unusual characters. Rename the file and open it again.";
    default:
      return whyNothingChanged(error);
  }
}

/** Names everything that would be discarded, for example "2 open files plus the budget export". */
export function whatIsOpen({ files, history_name }: Session): string {
  const parts: string[] = [];
  if (files.length > 0 || history_name === null)
    parts.push(count(files.length, "open file"));
  if (history_name !== null) parts.push("the budget export");
  return parts.join(" plus ");
}

/** The same for each of them, because all are only in memory. */
export const WHAT_IS_LOST =
  "The program has this only in memory, so your work on it is lost. The files on your computer are not touched.";

/** Says why a change of the open files did not happen. */
export function whyNothingChanged(error: unknown): string {
  switch (error instanceof ApiError && error.code) {
    case "NO_ANSWER":
      return "The program does not answer. It may have stopped.";
    case "START_AGAIN":
      return "Start the program again to open a new page.";
    case "OLD_REVISION":
    case "NOT_FOUND":
      return "The open files were changed in another tab. The page now shows the current state.";
    case "ACCOUNT_CANNOT_BE_USED":
      return "This account is switched off or has no bank files. Choose another one.";
    case "LAYOUT_DOES_NOT_FIT":
      return "This layout does not fit the file any more. It may have been switched off.";
    case "LAYOUT_ALREADY_CHOSEN":
      return "The file has a layout already. To use another one, close the file and open it again.";
    default:
      return "That did not work. The window of the program shows where the problem is.";
  }
}

/** What is wrong with an invalid row. A new reason without a text does not compile. */
export const ROW_PROBLEMS: Record<RowProblem, string> = {
  broken_quotes: "The quotation marks do not match.",
  wrong_number_of_columns: "It has more or fewer columns than the first line.",
  value_too_long: "A text is too long.",
  no_text: "The text from the bank is missing.",
  not_one_amount: "It needs exactly one amount.",
  unexpected_sign: "The amount has a sign where none is expected.",
  unknown_status: "The bank's status is not known.",
  not_an_amount: "The amount cannot be read.",
  too_many_decimals: "The amount has more decimals than the currency.",
  amount_too_large: "The amount is too large.",
  not_a_date: "The date cannot be read.",
};

/**
 * Writes an exact amount with thousands separators, for example "-1,234.56 CAD". Works on the
 * text, because a number in the browser is not exact.
 */
export function showAmount(amount: string, currency: string): string {
  const [whole = "", decimals] = amount.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+$)/g, ",");
  return `${decimals === undefined ? grouped : `${grouped}.${decimals}`} ${currency}`;
}

/** Writes a day, for example "15 December". The year is only there if it is not this one. */
export function showDay(day: string): string {
  const date = new Date(`${day}T00:00`); // without a time, it would be the day in London
  const isThisYear = date.getFullYear() === new Date().getFullYear();
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: isThisYear ? undefined : "numeric",
  });
}

/** Writes a number of things, for example "1 file" or "1,200 files". */
export function count(
  number: number,
  thing: string,
  things = `${thing}s`,
): string {
  return `${number.toLocaleString("en")} ${number === 1 ? thing : things}`;
}
