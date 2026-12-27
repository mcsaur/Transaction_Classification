import { skipToken, useQuery, type QueryClient } from "@tanstack/react-query";

import type { Session } from "@/lib/api";
import type { StepName } from "@/lib/navigation";
import { count, useSession } from "@/lib/session";

export interface StepState {
  /** Open: the user has to do something. Done: with a check mark. */
  kind: "plain" | "open" | "done";
  text: string;
}

const SAVED_AT = ["saved-export"];

/** Remembers that a file was saved, until something changes. Only in the memory of the page. */
export function rememberSaved(client: QueryClient, revision: number) {
  client.setQueryData(SAVED_AT, revision);
}

/** Returns what each step says in the menu, or null if the open files are not known. */
export function useStepStates(): Record<StepName, StepState> | null {
  const { data: session, isError } = useSession();
  const { data: savedAt } = useQuery<number>({
    queryKey: SAVED_AT,
    queryFn: skipToken, // it comes from the page itself
  });
  // After a failure, the last answer may be old.
  if (!session || isError) return null;
  return {
    Start: startState(session),
    Review: reviewState(session),
    Export: exportState(session, savedAt),
  };
}

function startState({ files }: Session): StepState {
  if (files.length === 0) return plain("No files open");
  // Without a layout, nobody can see yet what the account changes.
  const unknown = files.filter((one) => one.profile_key === null).length;
  if (unknown > 0) return open(needs(unknown, "file", "a layout"));
  const homeless = files.filter((one) => one.account_id === null).length;
  if (homeless > 0) return open(needs(homeless, "file", "an account"));
  return plain(`${count(files.length, "file")} open`);
}

function reviewState({ rows, accounts }: Session): StepState {
  if (rows.undecided > 0) return open(needs(rows.undecided, "row", "you"));
  // Also if all of them are left out. Without rows, there was nothing to check.
  return accounts.some(({ totals }) => totals.transactions > 0)
    ? done("All checked")
    : plain("No rows yet");
}

/** Only a hint: the page Export always opens, and says itself what stops the file. */
function exportState(
  { files, rows, revision }: Session,
  savedAt: number | undefined,
): StepState {
  if (savedAt === revision) return done("Saved");
  const isReviewed =
    files.length > 0 &&
    files.every((one) => one.reading !== null) &&
    rows.undecided === 0;
  if (!isReviewed) return plain("After the review");
  return plain(rows.decided > 0 ? "Ready to export" : "Nothing to export");
}

function needs(number: number, thing: string, what: string): string {
  return `${count(number, thing)} ${number === 1 ? "needs" : "need"} ${what}`;
}

const plain = (text: string): StepState => ({ kind: "plain", text });
const open = (text: string): StepState => ({ kind: "open", text });
const done = (text: string): StepState => ({ kind: "done", text });
