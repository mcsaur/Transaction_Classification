import type { History } from "@/lib/api";
import { HISTORY_PROBLEMS } from "@/lib/history";
import { count } from "@/lib/session";

/** A damaged file can have thousands of invalid lines. The count is always complete. */
const LINES_SHOWN = 100;

export function InvalidLines({ invalid }: { invalid: History["invalid"] }) {
  if (invalid.length === 0) return null;
  return (
    <div className="rounded-md bg-error-background p-3 text-sm text-error">
      <h3 className="font-medium">Invalid lines. They are not used.</h3>
      <ul className="list-disc pl-5">
        {invalid.slice(0, LINES_SHOWN).map(({ line, problem, column }) => (
          <li key={line}>
            Line {line}: {HISTORY_PROBLEMS[problem]}
            {column !== null && ` Column: ${column}.`}
          </li>
        ))}
      </ul>
      {invalid.length > LINES_SHOWN && (
        <p>and {count(invalid.length - LINES_SHOWN, "more line")}</p>
      )}
    </div>
  );
}

/** The accounts of the budget that have no partner here. Their entries are not used. */
export function AccountsNotFound({
  accounts,
  children,
}: {
  accounts: History["accounts"];
  children?: React.ReactNode;
}) {
  const missing = accounts.filter((one) => one.account_id === null);
  if (missing.length === 0) return null;
  return (
    <div className="rounded-md bg-review-background p-3 text-sm text-review">
      <h3 className="font-medium">Accounts that were not found</h3>
      <ul className="list-disc pl-5">
        {missing.map(({ name, rows }) => (
          <li key={name} className="break-words">
            {name} ({count(rows, "line")})
          </li>
        ))}
      </ul>
      <p className="pt-2">
        No account here has this name, so these lines are not used. If you want
        them, give your account the same name as in the budget on the page{" "}
        <a href="#/accounts" className="font-medium underline">
          Accounts
        </a>
        . If two accounts differ only in capital letters, the name has to be
        exactly the same.
      </p>
      {children}
    </div>
  );
}
