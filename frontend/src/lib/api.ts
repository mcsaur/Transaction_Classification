import type { paths } from "@/lib/contract";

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
      // The program refuses changes without this header. Other websites cannot send it.
      headers: { "X-TC-Request": "1" },
    });
    return answer.status;
  } catch {
    return null;
  }
}
