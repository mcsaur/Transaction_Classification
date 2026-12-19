import { ApiError } from "@/lib/api";

/**
 * Says why something was not saved, for example "Your choice was not saved, because …".
 * `changed` says what to do if another tab has changed the same thing first.
 */
export function explain(error: Error, what: string, changed: string): string {
  switch (error instanceof ApiError && error.code) {
    case "NO_ANSWER":
      return `${what} was not saved, because the program does not answer. It may have stopped.`;
    case "START_AGAIN":
      return `${what} was not saved. Start the program again to open a new page.`;
    case "OLD_REVISION":
      return `${what} was not saved, because ${changed}`;
    case "INVALID_INPUT":
      return `${what} was not saved, because the program does not accept one of the values.`;
    default:
      return `${what} was not saved. The window of the program shows where the problem is.`;
  }
}
