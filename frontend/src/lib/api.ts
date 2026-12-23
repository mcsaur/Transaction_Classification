import type { components, paths } from "@/lib/contract";

export type Preferences = components["schemas"]["PreferencesAnswer"];
export type PreferencesChange = components["schemas"]["PreferencesChange"];
export type Account = components["schemas"]["AccountAnswer"];
export type NewAccount = components["schemas"]["AccountToAdd"];
export type AccountChange = components["schemas"]["AccountToChange"];
export type Session = components["schemas"]["SessionAnswer"];
export type OpenFile = components["schemas"]["FileAnswer"];
export type Totals = components["schemas"]["TotalsAnswer"];
export type FileRows = components["schemas"]["FileRows"];
export type RowPayee = components["schemas"]["RowPayeeAnswer"];
export type RowProblem = FileRows["invalid"][number]["problem"];
export type LayoutDraft = components["schemas"]["LayoutDraft"];
export type Preview = components["schemas"]["PreviewAnswer"];
export type Layout = components["schemas"]["ImportProfile"];
export type DateFormat = components["schemas"]["DateFormat"];
type Problem = components["schemas"]["Problem"];

/** The program refuses changes without this header. Other websites cannot send it. */
const CHANGE = { "X-TC-Request": "1" };
const JSON_BODY = { "Content-Type": "application/json" };

/** Says by its code why something did not work. Never show or check the text of an answer. */
export class ApiError extends Error {
  readonly code: Problem["code"] | "NO_ANSWER";

  constructor(code: ApiError["code"]) {
    super(code);
    this.code = code;
  }
}

/** The addresses in the contract. Where it names an id, the last part is any text. */
type Address =
  | Exclude<keyof paths, `${string}{${string}`>
  | `/accounts/${string}`
  | `/session/files/${string}`;

/** Sends a request and returns the answer. Throws an ApiError if it did not work. */
async function ask(path: Address, init?: RequestInit): Promise<Response> {
  let answer: Response;
  try {
    answer = await fetch(`/api/v1${path}`, init);
  } catch {
    throw new ApiError("NO_ANSWER");
  }
  if (answer.ok) return answer;
  let problem: Partial<Problem> = {};
  try {
    problem = (await answer.json()) as Partial<Problem>;
  } catch {
    // Not from the program's own code. The page cannot say more than that it did not work.
  }
  throw new ApiError(problem.code ?? "UNEXPECTED_ERROR");
}

export async function getPreferences(): Promise<Preferences> {
  return (await (await ask("/preferences")).json()) as Preferences;
}

/** Changes only what is in the change. The revision says which state it is based on. */
export async function changePreferences(
  change: PreferencesChange,
  revision: number,
): Promise<Preferences> {
  const answer = await ask("/preferences", asPatch(change, revision));
  return (await answer.json()) as Preferences;
}

/** Returns all accounts, sorted by name. */
export async function getAccounts(): Promise<Account[]> {
  return (await (await ask("/accounts")).json()) as Account[];
}

export async function addAccount(account: NewAccount): Promise<Account> {
  const answer = await ask("/accounts", {
    method: "POST",
    headers: { ...CHANGE, ...JSON_BODY },
    body: JSON.stringify(account),
  });
  return (await answer.json()) as Account;
}

/** Changes only what is in the change. The revision says which state it is based on. */
export async function changeAccount(
  id: string,
  change: AccountChange,
  revision: number,
): Promise<Account> {
  const path = `/accounts/${encodeURIComponent(id)}` as const;
  const answer = await ask(path, asPatch(change, revision));
  return (await answer.json()) as Account;
}

/** Returns the open files and their totals. */
export async function getSession(): Promise<Session> {
  return (await (await ask("/session")).json()) as Session;
}

/** Opens a bank file. The browser sends its bytes; the page never reads the text. */
export async function openFile(file: File): Promise<Session> {
  const answer = await ask("/session/files", {
    method: "POST",
    headers: {
      ...CHANGE,
      "Content-Type": "text/csv",
      "X-File-Name": encodeURIComponent(file.name.toWellFormed()),
    },
    body: file,
  });
  return (await answer.json()) as Session;
}

export async function getFileRows(id: string): Promise<FileRows> {
  return (await (await ask(filePath(id))).json()) as FileRows;
}

export async function chooseAccount(
  id: string,
  accountId: string,
  revision: number,
): Promise<Session> {
  const change = { account_id: accountId };
  const answer = await ask(filePath(id), asPatch(change, revision));
  return (await answer.json()) as Session;
}

/** Gives a file one of the layouts that fit it. */
export async function chooseLayout(
  id: string,
  key: string,
  revision: number,
): Promise<Session> {
  const change = { profile_key: key };
  const answer = await ask(filePath(id), asPatch(change, revision));
  return (await answer.json()) as Session;
}

/** Tries a layout that is not saved on a file without one. Changes nothing. */
export async function previewLayout(
  id: string,
  draft: LayoutDraft,
  signal?: AbortSignal,
): Promise<Preview> {
  const answer = await ask(`${filePath(id)}/preview`, {
    method: "POST",
    headers: { ...CHANGE, ...JSON_BODY },
    body: JSON.stringify(draft),
    ...(signal && { signal }),
  });
  return (await answer.json()) as Preview;
}

/** Saves a new layout of the user. */
export async function addLayout(definition: Layout): Promise<void> {
  await ask("/import-profiles", {
    method: "POST",
    headers: { ...CHANGE, ...JSON_BODY },
    body: JSON.stringify({ definition }),
  });
}

export async function closeFile(
  id: string,
  revision: number,
): Promise<Session> {
  return (await (
    await ask(filePath(id), asDelete(revision))
  ).json()) as Session;
}

/** Discards all open files. */
export async function finishSession(revision: number): Promise<Session> {
  return (await (await ask("/session", asDelete(revision))).json()) as Session;
}

function filePath(id: string) {
  return `/session/files/${encodeURIComponent(id)}` as const;
}

function asDelete(revision: number): RequestInit {
  return {
    method: "DELETE",
    headers: { ...CHANGE, "If-Match": `"${String(revision)}"` },
  };
}

function asPatch(change: object, revision: number): RequestInit {
  return {
    method: "PATCH",
    headers: {
      ...CHANGE,
      ...JSON_BODY,
      "If-Match": `"${String(revision)}"`,
    },
    body: JSON.stringify(change),
  };
}

/** All addresses that accept a POST. A wrong one does not compile. */
type PostPath = {
  [Path in keyof paths]: paths[Path] extends { post: unknown } ? Path : never;
}[keyof paths];

/**
 * Sends a change to the program. Returns the status code, or null if nothing answered.
 * Decide by the code, never by the text of the answer.
 */
export async function sendChange(
  path: PostPath,
  revision?: number,
): Promise<number | null> {
  try {
    const answer = await fetch(`/api/v1${path}`, {
      method: "POST",
      headers:
        revision === undefined
          ? CHANGE
          : { ...CHANGE, "If-Match": `"${String(revision)}"` },
    });
    return answer.status;
  } catch {
    return null;
  }
}
