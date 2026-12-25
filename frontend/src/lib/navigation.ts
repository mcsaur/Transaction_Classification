import { useSyncExternalStore } from "react";

/** The pages in the main menu, in this order. The first one opens at the start. */
export const PAGES = [
  { name: "Start", address: "#/" },
  { name: "Review", address: "#/review" },
  { name: "Accounts", address: "#/accounts" },
  { name: "Payees", address: "#/payees" },
  { name: "Categories", address: "#/categories" },
  { name: "Settings", address: "#/settings" },
] as const;

export type PageName = (typeof PAGES)[number]["name"];

/**
 * Returns the page that the address names, also after Back and Forward. The part after # never
 * reaches the program, so it does not have to know the pages.
 */
export function useCurrentPage(): PageName {
  const address = useSyncExternalStore(subscribe, () => window.location.hash);
  return PAGES.find((page) => page.address === address)?.name ?? "Start";
}

/** The page that learns from a budget. It is not in the menu, because it is needed only once. */
export const BUDGET_ADDRESS = "#/budget";

/** Says whether the address names the page that learns from a budget. */
export function useIsBudgetPage(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.location.hash === BUDGET_ADDRESS,
  );
}

/** The address of the screen that describes the layout of an open file. */
export function layoutAddress(fileId: string): string {
  return `#/files/${encodeURIComponent(fileId)}/layout`;
}

/** Returns the open file whose layout the screen describes, or null on any other page. */
export function useLayoutFileId(): string | null {
  const address = useSyncExternalStore(subscribe, () => window.location.hash);
  const found = /^#\/files\/([^/]+)\/layout$/.exec(address);
  if (!found?.[1]) return null;
  try {
    return decodeURIComponent(found[1]);
  } catch {
    return null; // not written by the page
  }
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}
