import type { components, paths } from "@/lib/contract";

export type Preferences = components["schemas"]["PreferencesAnswer"];
export type PreferencesChange = components["schemas"]["PreferencesChange"];
type Problem = components["schemas"]["Problem"];

/** The program refuses changes without this header. Other websites cannot send it. */
const CHANGE = { "X-TC-Request": "1" };

/** Says by its code why something did not work. Never show or check the text of an answer. */
export class ApiError extends Error {
  readonly code: Problem["code"] | "NO_ANSWER";

  constructor(code: ApiError["code"]) {
    super(code);
    this.code = code;
  }
}

/** Sends a request and returns the answer. Throws an ApiError if it did not work. */
async function ask(path: keyof paths, init?: RequestInit): Promise<Response> {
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
  const answer = await ask("/preferences", {
    method: "PATCH",
    headers: {
      ...CHANGE,
      "Content-Type": "application/json",
      "If-Match": `"${String(revision)}"`,
    },
    body: JSON.stringify(change),
  });
  return (await answer.json()) as Preferences;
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
