import { useSyncExternalStore } from "react";

/** The way of a file through the program, in this order. The first page opens at the start. */
export const STEPS = [
  { name: "Start", address: "#/" },
  { name: "Review", address: "#/review" },
  { name: "Export", address: "#/export" },
] as const;

/** The pages for what is saved, in a menu of their own. */
export const SETUP = [
  { name: "Accounts", address: "#/accounts" },
  { name: "Payees", address: "#/payees" },
  { name: "Categories", address: "#/categories" },
  { name: "Settings", address: "#/settings" },
] as const;

export type StepName = (typeof STEPS)[number]["name"];
export type PageName = StepName | (typeof SETUP)[number]["name"];

const PAGES = [...STEPS, ...SETUP];

/**
 * Returns the page that the address names, also after Back and Forward. The part after # never
 * reaches the program, so it does not have to know the pages.
 */
export function useCurrentPage(): PageName {
  const address = useSyncExternalStore(subscribe, shownAddress);
  // The pages of one budget program belong to the settings.
  if (targetIn(address)) return "Settings";
  return PAGES.find((page) => page.address === address)?.name ?? "Start";
}

/**
 * The pages that learn from a budget, in the order of their use. They are in no menu, because
 * they are needed only once.
 */
export const BUDGET_PAGES = [
  { name: "Learn from a budget", address: "#/budget" },
  { name: "Category names of your budget", address: "#/budget/categories" },
  { name: "Payees of your budget", address: "#/budget/payees" },
  { name: "Test with your past", address: "#/budget/replay" },
  { name: "Describe the export of your budget", address: "#/budget/layout" },
] as const;

export type BudgetPageName = (typeof BUDGET_PAGES)[number]["name"];

/** Returns the page that learns from a budget, or null on any other page. */
export function useBudgetPage(): BudgetPageName | null {
  const address = useSyncExternalStore(subscribe, shownAddress);
  return BUDGET_PAGES.find((page) => page.address === address)?.name ?? null;
}

/** Opens another page of the program. */
export function goTo(address: string) {
  window.location.hash = address;
}

/** The address of the screen that describes the layout of an open file. */
export function layoutAddress(fileId: string): string {
  return `#/files/${encodeURIComponent(fileId)}/layout`;
}

/** Returns the open file whose layout the screen describes, or null on any other page. */
export function useLayoutFileId(): string | null {
  const address = useSyncExternalStore(subscribe, shownAddress);
  const found = /^#\/files\/([^/]+)\/layout$/.exec(address);
  if (!found?.[1]) return null;
  try {
    return decodeURIComponent(found[1]);
  } catch {
    return null; // not written by the page
  }
}

const TARGET_PAGE = /^#\/settings\/budget-programs\/([^/]+)\/(copy|change)$/;

/** The address of the form that copies or changes a budget program. */
export function targetAddress(key: string, action: "copy" | "change"): string {
  return `#/settings/budget-programs/${encodeURIComponent(key)}/${action}`;
}

/** Returns the budget program that the page copies or changes, or null on any other page. */
export function useTargetPage() {
  return targetIn(useSyncExternalStore(subscribe, shownAddress));
}

function targetIn(address: string) {
  const found = TARGET_PAGE.exec(address);
  if (!found?.[1]) return null;
  try {
    return {
      key: decodeURIComponent(found[1]),
      isCopy: found[2] === "copy",
    };
  } catch {
    return null; // not written by the page
  }
}

const listeners = new Set<() => void>();

/** Asks the user before the address changes. Null: there is nothing to lose. */
let ask: ((next: string) => void) | null = null;
let stayAt = "";

/** The event comes later than the change, and a page that is held must not vanish in between. */
function shownAddress(): string {
  return ask ? stayAt : window.location.hash;
}

function onHashChange() {
  const next = window.location.hash;
  if (ask && next !== stayAt) {
    // The page stays until the user agrees, so its address does too.
    window.history.replaceState(null, "", stayAt);
    ask(next);
    return;
  }
  for (const listener of listeners) listener();
}

function subscribe(onChange: () => void): () => void {
  if (listeners.size === 0) window.addEventListener("hashchange", onHashChange);
  listeners.add(onChange);
  return () => {
    listeners.delete(onChange);
    if (listeners.size === 0)
      window.removeEventListener("hashchange", onHashChange);
  };
}

/**
 * Keeps the page open until the user agrees to leave it. `onLeave` gets the address that the user
 * wants to go to. The browser itself asks before the tab is closed or loaded again.
 */
export function holdPage(onLeave: (next: string) => void): () => void {
  const warn = (event: BeforeUnloadEvent) => {
    event.preventDefault();
  };
  window.addEventListener("beforeunload", warn);
  stayAt = window.location.hash;
  ask = onLeave;
  return () => {
    window.removeEventListener("beforeunload", warn);
    if (ask === onLeave) ask = null;
  };
}
