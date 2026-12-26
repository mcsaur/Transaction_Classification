import {
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  addAccount,
  changeAccount,
  getAccounts,
  setChangeoverDate,
  type Account,
  type AccountChange,
} from "@/lib/api";

const accounts = queryOptions({ queryKey: ["accounts"], queryFn: getAccounts });

/** Returns all accounts, sorted by name. */
export function useAccounts() {
  return useQuery(accounts);
}

export function useAddAccount() {
  const reload = useReload();
  return useMutation({ mutationFn: addAccount, onSettled: reload });
}

/** Changes an account, based on the state in which the user saw it. */
export function useChangeAccount({ id, revision }: Account) {
  const reload = useReload();
  return useMutation({
    mutationFn: (change: AccountChange) => changeAccount(id, change, revision),
    onSettled: reload,
  });
}

export function useSetChangeoverDate() {
  const reload = useReload();
  return useMutation({ mutationFn: setChangeoverDate, onSettled: reload });
}

/**
 * Returns the accounts that have another changeover date or none. Accounts without bank files
 * are left out, because their date decides nothing (Export Design §4).
 */
export function withOtherDate(accounts: Account[], day: string): Account[] {
  return accounts.filter(
    (one) => canHaveFiles(one) && one.changeover_date !== day,
  );
}

/** Asks for the list again, also after a failure: another tab may have changed it. */
function useReload() {
  const client = useQueryClient();
  return () => client.invalidateQueries(accounts);
}

/** The same rules as in the program, which checks them again (API Specification §4.1). */
export function isReferenceKey(text: string): boolean {
  return (
    text.length >= 3 &&
    text.length <= 60 &&
    /^[a-z0-9]+(-[a-z0-9]+)*$/.test(text) &&
    !LONG_NUMBER.test(text)
  );
}

/** Five or more digits, also with hyphens between them, can be a real account number. */
const LONG_NUMBER = /[0-9](-?[0-9]){4,}/;

/** Suggests a reference key, for example "example-bank-checking". Empty if there is none. */
export function suggestReferenceKey(institution: string, name: string): string {
  const [bank, account] = [simplify(institution), simplify(name)];
  // The name often starts with the bank already.
  const both = `${account}-`.startsWith(`${bank}-`)
    ? account
    : `${bank}-${account}`;
  const key = simplify(
    simplify(both).replace(new RegExp(LONG_NUMBER, "g"), "-").slice(0, 60),
  );
  return isReferenceKey(key) ? key : "";
}

/** Whether files can be opened for the account. */
export function canHaveFiles(account: Account): boolean {
  return account.is_active && account.is_imported;
}

/** Writes a text as a key, for example "Café Bank" as "cafe-bank". */
export function simplify(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{M}/gu, "") // é becomes e
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}
