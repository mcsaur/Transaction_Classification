import type { components, paths } from "@/lib/contract";

export type Preferences = components["schemas"]["PreferencesAnswer"];
export type PreferencesChange = components["schemas"]["PreferencesChange"];
export type Account = components["schemas"]["AccountAnswer"];
export type NewAccount = components["schemas"]["AccountToAdd"];
export type AccountChange = components["schemas"]["AccountToChange"];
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

/** The addresses in the contract. In /accounts/{account_id}, the last part is any text. */
type Address =
  Exclude<keyof paths, `${string}{${string}`> | `/accounts/${string}`;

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
export async function sendChange(path: PostPath): Promise<number | null> {
  try {
    const answer = await fetch(`/api/v1${path}`, {
      method: "POST",
      headers: CHANGE,
    });
    return answer.status;
  } catch {
    return null;
  }
}
