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

/**
 * Says why something was not deleted or switched on, for example "The text was not removed".
 * `changed` names what another tab may have changed.
 */
export function whyNotDone(
  error: unknown,
  what: string,
  changed: "payee" | "category" | "budget program" = "payee",
): string {
  switch (error instanceof ApiError && error.code) {
    case "NO_ANSWER":
      return `${what}, because the program does not answer. It may have stopped.`;
    case "START_AGAIN":
      return `${what}. Start the program again to open a new page.`;
    case "OLD_REVISION":
    case "NOT_FOUND":
      return `${what}, because the ${changed} was changed in another tab. The list shows the current state.`;
    case "CHOICE_EXISTS":
      return `${what}, because there is a newer choice for the same payee, direction and account. The newer one was not changed.`;
    case "UNKNOWN_CATEGORY":
      return `${what}, because its category was deleted.`;
    case "PAYEE_USED_BY_RULE":
      return `${what}, because ${describeRules((error as ApiError).ruleNames)}. Change or delete that first, or switch the payee off instead.`;
    case "CONFIRMED_ROWS_USE_IT":
      return `${what}, because a row that you confirmed has it. Undo or change that decision on the page Review first.`;
    default:
      return `${what}. The window of the program shows where the problem is.`;
  }
}

/** Writes for example: "Snacks" and "Gas". */
export function quoted(names: string[]): string {
  return new Intl.ListFormat("en-GB").format(names.map((name) => `"${name}"`));
}

/** Writes for example: the rules "Snacks" and "Gas" use it. */
function describeRules(names: string[]): string {
  const list = quoted(names);
  return names.length === 1
    ? `the rule ${list} uses it`
    : `the rules ${list} use it`;
}
