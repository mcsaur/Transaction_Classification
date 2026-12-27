import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { createContext, useContext } from "react";

import {
  ApiError,
  exportFile,
  getTargets,
  previewExport,
  type ExportCheck,
  type ExportToCheck,
  type Target,
} from "@/lib/api";
import { rememberSaved } from "@/lib/steps";

/** Returns the budget programs, those that keep the most first. */
export function useTargets() {
  return useQuery({
    queryKey: ["targets"],
    queryFn: getTargets,
    select: (all) => [...all].sort((one, other) => kept(other) - kept(one)),
  });
}

/** How much of the file the program keeps. */
function kept({ capabilities: can }: Target): number {
  return [
    can.categories,
    can.linked_transfers !== "none",
    can.duplicates !== "none",
  ].filter(Boolean).length;
}

/** What the page calls a program and its format, for example "Example Budget (QIF)". */
export function targetName({ program, format }: Target): string {
  return `${program} (${format.toUpperCase()})`;
}

/** A sentence of a profile. For one that did not come with the program, it says so. */
export function hintOf({ is_builtin }: Target, hint: string): string {
  return is_builtin ? hint : `Note from this profile: ${hint}`;
}

/**
 * Asks what an export would write. Null: something is not chosen yet. The browser forgets the
 * answer as soon as it is not shown, so after a visit to the review it is always new.
 */
export function useExportCheck(wanted: ExportToCheck | null) {
  return useQuery({
    queryKey: ["export", wanted],
    queryFn: ({ signal }) =>
      previewExport(wanted ?? { target_profile: "" }, signal),
    enabled: wanted !== null,
    placeholderData: keepPreviousData,
    gcTime: 0,
  });
}

/**
 * Saves the file that the check described. If something has changed since, it loads the check
 * again, and the user has to look at it before saving.
 */
export function useSaveExport() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({
      wanted,
      checked,
    }: {
      wanted: ExportToCheck;
      checked: ExportCheck;
    }) => {
      const { content, ...file } = await exportFile(wanted, checked);
      download(content, file.name);
      // Without the content, so that the page does not keep the transactions.
      return file;
    },
    gcTime: 0,
    onSuccess: (_, { checked }) => {
      rememberSaved(client, checked.revision);
    },
    onError: async (error) => {
      if (!isOutdated(error)) return;
      // The budget program too, because it can be changed or switched off.
      await Promise.all(
        ["targets", "export"].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      );
    },
  });
}

/** Says whether the check is not true any more. */
export function isOutdated(error: Error): boolean {
  return (
    error instanceof ApiError &&
    ["OLD_REVISION", "EXPORT_STOPPED", "NOT_FOUND"].includes(error.code)
  );
}

/** Gives the file to the browser, which saves it or asks where. */
function download(content: Blob, name: string): void {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(content);
  link.download = name;
  link.click();
  // Not at once, because the browser may still be reading it.
  setTimeout(() => {
    URL.revokeObjectURL(link.href);
  }, 60_000);
}

/** What the user chose. Kept only in memory, while the page is open. */
export interface ExportChoices {
  /** Empty: none. Null: the page was not open yet, so it starts with the preferred one. */
  target: string | null;
  /** Accounts that are not exported. Whatever is opened later is chosen at first. */
  without: readonly string[];
  first: string;
  last: string;
  /** The undecided rows that the user agreed to leave out, as `undecidedState` names them. */
  agreed: string | null;
}

const START: ExportChoices = {
  target: null,
  without: [],
  first: "",
  last: "",
  agreed: null,
};

export interface ExportKeeper {
  load: () => ExportChoices;
  save: (choices: ExportChoices) => void;
}

export function createExportKeeper(): ExportKeeper {
  let kept = START;
  return {
    load: () => kept,
    save: (choices) => {
      kept = choices;
    },
  };
}

/** Outlives the page, so that a visit to the review does not lose the choices. */
export const ExportKeeperContext = createContext(createExportKeeper());

export function useExportKeeper(): ExportKeeper {
  return useContext(ExportKeeperContext);
}

export type Part = "written" | "undecided" | "left_out" | "before_changeover";

/** The accounts that have rows in this part. */
export function accountsWith({ accounts }: ExportCheck, part: Part) {
  return accounts
    .filter((one) => one[part].transactions > 0)
    .map((one) => ({ id: one.account_id, totals: one[part] }));
}

/** The number of rows in this part, in all accounts. */
export function rowsIn(check: ExportCheck, part: Part): number {
  return accountsWith(check, part).reduce(
    (sum, { totals }) => sum + totals.transactions,
    0,
  );
}

/** Names the undecided rows, so that an agreement never counts for others. */
export function undecidedState(check: ExportCheck): string {
  return JSON.stringify([check.undecided, accountsWith(check, "undecided")]);
}
