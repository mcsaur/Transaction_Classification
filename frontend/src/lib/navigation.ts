import { useSyncExternalStore } from "react";

/** The pages in the main menu, in this order. The first one opens at the start. */
export const PAGES = [
  { name: "Start", address: "#/" },
  { name: "Accounts", address: "#/accounts" },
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

function subscribe(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => {
    window.removeEventListener("hashchange", onChange);
  };
}
