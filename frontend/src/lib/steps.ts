import type { Session } from "@/lib/api";
import type { StepName } from "@/lib/navigation";
import { count, useSession } from "@/lib/session";

export interface StepState {
  /** Open: the user has to do something. Done: with a check mark. */
  kind: "plain" | "open" | "done";
  text: string;
}

/** Returns what each step says in the menu, or null if the open files are not known. */
export function useStepStates(): Record<StepName, StepState> | null {
  const { data: session, isError } = useSession();
  // After a failure, the last answer may be old.
  if (!session || isError) return null;
  return {
    Start: startState(session),
    Review: reviewState(session),
    Export: exportState(session),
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
function exportState(session: Session): StepState {
  const { files, rows } = session;
  // Nobody knows the rows of a file without a layout or an account.
  const isRead = files.length > 0 && files.every((one) => one.reading !== null);
  const missing = notSaved(session);
  if (missing < rows.decided)
    return missing === 0 && isRead ? done("Saved") : open("Partly saved");
  if (!isRead || rows.undecided > 0) return plain("After the review");
  return plain(rows.decided > 0 ? "Ready to export" : "Nothing to export");
}

type AccountRows = Session["rows"]["not_saved"];

function total(accounts: AccountRows): number {
  return accounts.reduce((sum, one) => sum + one.rows, 0);
}

/** The decided rows that are in no saved file as they are now. */
function notSaved({ rows }: Session): number {
  return total(rows.not_saved) + total(rows.changed_after_saving);
}

/**
 * Says how the saved files differ from the rows now, for example "Not saved yet: Example Savings,
 * 12 rows." Before the first file, that is nothing special.
 */
export function savedDifferences(
  { rows }: Session,
  nameOf: (accountId: string) => string,
): string[] {
  const {
    not_saved: never,
    changed_after_saving: changed,
    left_out_after_saving: leftOut,
    unknown_after_saving: unknown,
  } = rows;
  const isSaved =
    total(never) < rows.decided || leftOut.length > 0 || unknown.length > 0;
  const say = (start: string, accounts: AccountRows, end = "") => {
    const texts = accounts.map(
      (one) => `${nameOf(one.account_id)}, ${count(one.rows, "row")}`,
    );
    return texts.length > 0 ? [`${start}: ${texts.join("; ")}.${end}`] : [];
  };
  const stillThere = (accounts: AccountRows, what: string) => {
    const isOne = total(accounts) === 1;
    return ` The saved file still has ${isOne ? "it" : "them"}. ${NEW_FILE} If you have, ${what} the ${isOne ? "entry" : "entries"} in your budget program.`;
  };
  return [
    ...(isSaved ? say("Not saved yet", never) : []),
    ...say(
      "Changed after saving",
      changed,
      ` ${NEW_FILE} If you have, make the change in your budget program too, because importing again can skip these rows or add them twice.`,
    ),
    ...say("Left out after saving", leftOut, stillThere(leftOut, "delete")),
    ...say(
      "Marked as unknown after saving",
      unknown,
      stillThere(unknown, "correct or delete"),
    ),
  ];
}

const NEW_FILE =
  "If you haven't imported the file yet, save a new one and use that.";

function needs(number: number, thing: string, what: string): string {
  return `${count(number, thing)} ${number === 1 ? "needs" : "need"} ${what}`;
}

const plain = (text: string): StepState => ({ kind: "plain", text });
const open = (text: string): StepState => ({ kind: "open", text });
const done = (text: string): StepState => ({ kind: "done", text });
