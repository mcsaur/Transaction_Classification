import { useEffect, useRef, useState } from "react";

import { Button, LinkButton } from "@/components/ui/button";
import type { Account, OpenFile } from "@/lib/api";
import { layoutAddress } from "@/lib/navigation";
import {
  count,
  useCloseFile,
  useOpenForAccount,
  useSession,
  whyNothingChanged,
  type OpenedForAccount,
} from "@/lib/session";

/** Lets the user choose one bank file for an account. Draw `input` once, wherever it is. */
export function useAccountFile() {
  const picker = useRef<HTMLInputElement>(null);
  const [wantedFor, setWantedFor] = useState<Account | null>(null);
  const [cancelledFor, setCancelledFor] = useState<Account | null>(null);
  const open = useOpenForAccount();

  useEffect(() => {
    const input = picker.current;
    const cancel = () => {
      setCancelledFor(wantedFor);
    };
    input?.addEventListener("cancel", cancel);
    return () => {
      input?.removeEventListener("cancel", cancel);
    };
  }, [wantedFor]);

  return {
    opening: open.isPending ? open.variables.file.name : null,
    result: open.data ?? null,
    cancelledFor,
    /** Opens the browser's file window, unless the browser blocks it. */
    choose: (account: Account) => {
      open.reset();
      setCancelledFor(null);
      setWantedFor(account);
      picker.current?.click();
    },
    forget: () => {
      open.reset();
      setCancelledFor(null);
    },
    /** `onOpened` is not called if the user has left the page. */
    input: (onOpened: (opened: OpenedForAccount) => void) => (
      <input
        ref={picker}
        type="file"
        accept=".csv,text/csv"
        hidden
        aria-label="Bank file for the account"
        onChange={({ currentTarget: input }) => {
          const file = input.files?.[0];
          input.value = ""; // so that the same file can be chosen again
          if (file && wantedFor)
            open.mutate({ file, account: wantedFor }, { onSuccess: onOpened });
        }}
      />
    ),
  };
}

/** Whether the only thing left to do is to describe the layout. */
export function needsDescription({ file }: OpenedForAccount): boolean {
  return (
    file !== null &&
    file.account_id !== null &&
    file.profile_key === null &&
    file.layout_choices.length === 0 &&
    file.also_open_for.length === 0
  );
}

/** Says what happened to the chosen file, and what comes next. */
export function OpenedFile({
  result,
  accounts,
  onClosed,
}: {
  result: OpenedForAccount;
  accounts: Account[];
  /** Gets the name of the file. */
  onClosed: (name: string) => void;
}) {
  const { data: session } = useSession();
  if (!result.file)
    return (
      <p role="alert" className="text-sm font-medium text-error">
        {result.name} was not opened. {result.problem}
      </p>
    );
  const { id } = result.file;
  // Another tab may have changed or closed it.
  const file = session?.files.find((one) => one.id === id);
  if (!file) return null;
  return (
    <OpenNow
      file={file}
      problem={result.problem}
      accounts={accounts}
      onClosed={onClosed}
    />
  );
}

function OpenNow({
  file,
  problem,
  accounts,
  onClosed,
}: {
  file: OpenFile;
  problem: string | null;
  accounts: Account[];
  onClosed: (name: string) => void;
}) {
  const close = useCloseFile(file.id);
  const nameOf = (id: string) =>
    accounts.find((one) => one.id === id)?.name ?? "another account";
  const isUnknown =
    file.profile_key === null && file.layout_choices.length === 0;
  return (
    <div className="flex flex-col items-start gap-3 rounded-lg border bg-card p-4 text-sm">
      <p role="status" className="break-words">
        {describe(file, nameOf)}
        {file.account_id === null && problem && ` ${problem}`}
      </p>
      {file.also_open_for.length > 0 && (
        <p
          role="alert"
          className="rounded-md bg-review-background p-3 font-medium text-review"
        >
          Warning: the same content is also open for{" "}
          {file.also_open_for.map(nameOf).join(", ")}. One of the accounts is
          probably wrong.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {isUnknown && file.account_id !== null ? (
          <LinkButton variant="outline" size="sm" href={layoutAddress(file.id)}>
            Describe the layout
          </LinkButton>
        ) : (
          <LinkButton variant="outline" size="sm" href="#/">
            Go to Start
          </LinkButton>
        )}
        {/* With decisions, closing has to ask first. The page Start does that. */}
        {file.also_open_for.length > 0 && file.own_decisions === 0 && (
          <Button
            variant="outline"
            size="sm"
            disabled={close.isPending}
            focusableWhenDisabled
            onClick={() => {
              close.mutate(undefined, {
                onSuccess: () => {
                  onClosed(file.name);
                },
              });
            }}
          >
            Close {file.name}
          </Button>
        )}
      </div>
      {close.error && (
        <p role="alert" className="font-medium text-error">
          {whyNothingChanged(close.error)}
        </p>
      )}
    </div>
  );
}

function describe(file: OpenFile, nameOf: (id: string) => string): string {
  if (file.account_id === null)
    return `${file.name} is open, but without its account. Choose the account on the page Start.`;
  const start = `${file.name} is open for ${nameOf(file.account_id)}`;
  const { reading } = file;
  if (reading)
    return [
      `${start}, ${count(reading.totals.transactions, "row")}.`,
      `It was recognized as ${file.profile_name ?? "a known layout"}.`,
      reading.already_open > 0 &&
        `${count(reading.already_open, "row")} ${reading.already_open === 1 ? "is" : "are"} in another open file too and ${reading.already_open === 1 ? "counts" : "count"} once.`,
      reading.skipped > 0 && `${count(reading.skipped, "row")} still pending.`,
      reading.invalid > 0 &&
        `${count(reading.invalid, "line")} cannot be read. The page Start says why.`,
    ]
      .filter(Boolean)
      .join(" ");
  return file.layout_choices.length > 0
    ? `${start}. Several bank layouts fit it. Choose one on the page Start.`
    : `${start}. The program does not know its layout yet.`;
}
