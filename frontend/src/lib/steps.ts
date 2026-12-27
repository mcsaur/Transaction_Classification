import type { Session } from "@/lib/api";
import { layoutAddress, type StepName } from "@/lib/navigation";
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

/** What to do next, with a link if it is on another page. */
export interface NextStep {
  text: string;
  link?: { name: string; address: string };
}

/** Returns the first thing that is missing, in the order of the steps. */
export function nextStep(
  session: Session,
  canChooseAccount: boolean,
): NextStep {
  const { files, rows, accounts } = session;
  const unknown = files.find((one) => one.profile_key === null);
  if (files.length === 0)
    return {
      text: "Open the CSV files that you downloaded from your bank. You can also drop them on this page.",
    };
  if (unknown && unknown.layout_choices.length > 0)
    return { text: `Choose the bank layout of ${unknown.name}.` };
  if (unknown)
    return {
      text: `Describe the layout of ${unknown.name}. The next file of this bank is then recognized.`,
      link: { name: "Describe the layout", address: layoutAddress(unknown.id) },
    };
  const homeless = files.find((one) => one.account_id === null);
  if (homeless && !canChooseAccount)
    return {
      text: "No account can have bank files yet. Add one first. Your files stay open.",
      link: { name: "Add an account", address: "#/accounts" },
    };
  if (homeless) return { text: `Choose the account of ${homeless.name}.` };
  if (rows.undecided > 0)
    return {
      text: `${needs(rows.undecided, "row", "you")}. Everything else is ready.`,
      link: { name: "Review the rows", address: "#/review" },
    };
  if (accounts.every(({ totals }) => totals.transactions === 0))
    return { text: "These files have no rows. Open other ones." };
  if (rows.decided === 0)
    return {
      text: "There is nothing to export. All rows are left out or from before the changeover date.",
      link: { name: "Look at the rows", address: "#/review" },
    };
  const missing = notSaved(session);
  if (missing === 0)
    return {
      text: "Everything is saved. Import the file into your budget program. Then you can finish below.",
    };
  return {
    text:
      missing < rows.decided
        ? "Only a part is saved as it is now. The page Export says what is missing."
        : "All rows are checked. Save the file for your budget program.",
    link: { name: "Go to Export", address: "#/export" },
  };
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
