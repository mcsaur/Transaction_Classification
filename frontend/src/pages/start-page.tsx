import { useEffect, useRef, useState } from "react";

import { OpenFileCard } from "@/components/open-file-card";
import { Button, LinkButton } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { WideTable } from "@/components/wide-table";
import { canHaveFiles, useAccounts } from "@/lib/accounts";
import type { Account, Session } from "@/lib/api";
import { BUDGET_PAGES } from "@/lib/navigation";
import {
  count,
  showAmount,
  useFinish,
  useOpenFiles,
  useNewSession,
  WHAT_IS_LOST,
  whatIsOpen,
  whyNothingChanged,
} from "@/lib/session";

/** Opens bank files and shows what the program has read. */
export function StartPage() {
  const { data: session, isError } = useNewSession();
  const { data: accounts, isError: noAccounts } = useAccounts();
  const openFiles = useOpenFiles();
  const picker = useRef<HTMLInputElement>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  const filesBefore = useRef(0);
  const refused = openFiles.data ?? [];

  // The export of a budget has the button Finish in common with the files.
  const files =
    (session?.files.length ?? 0) + (session?.history_name == null ? 0 : 1);
  useEffect(() => {
    // A closed file takes its button with it. Do not leave keyboard users at the top.
    const before = filesBefore.current;
    filesBefore.current = files;
    if (files < before && document.activeElement === document.body)
      openButton.current?.focus();
  }, [files]);

  return (
    <>
      <p className="text-muted-foreground">
        Open the CSV files that you downloaded from your bank. They are kept
        only in memory, and closing the program discards them. Your downloads
        are never changed.
      </p>
      <div className="flex flex-wrap items-center gap-4">
        <Button
          ref={openButton}
          disabled={openFiles.isPending}
          focusableWhenDisabled
          onClick={() => picker.current?.click()}
        >
          Open bank files
        </Button>
        <input
          ref={picker}
          type="file"
          multiple
          accept=".csv,text/csv"
          hidden
          aria-label="Bank files"
          onChange={({ currentTarget: input }) => {
            const files = Array.from(input.files ?? []);
            input.value = ""; // so that the same file can be chosen again
            if (files.length > 0) openFiles.mutate(files);
          }}
        />
        <p role="status" className="text-sm">
          {openFiles.isPending && "Opening …"}
        </p>
      </div>
      {refused.length > 0 && (
        <div
          role="alert"
          className="text-sm font-medium break-words text-error"
        >
          <p>{count(refused.length, "file")} not opened:</p>
          <ul className="list-disc pl-5">
            {refused.map((why, index) => (
              <li key={index}>{why}</li>
            ))}
          </ul>
        </div>
      )}
      {((!session && isError) || (!accounts && noAccounts)) && (
        <p role="alert">
          The open files cannot be shown. The program may have stopped.
        </p>
      )}
      {session?.files.length === 0 && (
        <p>
          {session.history_name === null
            ? "No files are open."
            : "No bank files are open."}
        </p>
      )}
      {session && accounts && session.files.length > 0 && (
        <OpenFiles session={session} accounts={accounts} />
      )}
      {session && <Budget name={session.history_name} />}
      {session &&
        (session.files.length > 0 || session.history_name !== null) && (
          <Finish session={session} />
        )}
    </>
  );
}

interface OpenFilesProps {
  session: Session;
  accounts: Account[];
}

function OpenFiles({ session, accounts }: OpenFilesProps) {
  return (
    <>
      {!accounts.some(canHaveFiles) && (
        <p>
          No account can have bank files yet.{" "}
          <a href="#/accounts" className="font-medium text-primary underline">
            Add an account
          </a>{" "}
          first. Your files stay open.
        </p>
      )}
      <ul aria-label="Open files" className="flex flex-col gap-4">
        {session.files.map((file) => (
          <OpenFileCard
            key={file.id}
            file={file}
            revision={session.revision}
            // An account that was switched off later is still shown where it is used.
            accounts={accounts.filter(
              (account) =>
                canHaveFiles(account) || account.id === file.account_id,
            )}
            nameOf={(id) => nameOf(accounts, id)}
          />
        ))}
      </ul>
      {session.accounts.length > 0 && (
        <>
          <AccountTotals session={session} accounts={accounts} />
          <LinkButton href="#/review">Review the rows</LinkButton>
        </>
      )}
    </>
  );
}

/** Leads to the page that learns from a budget. */
function Budget({ name }: { name: string | null }) {
  return (
    <section aria-labelledby="budget" className="flex flex-col gap-2">
      <h2 id="budget" className="text-xl font-semibold">
        Your budget so far
      </h2>
      <p className="break-words">
        {name === null
          ? "Have you already sorted transactions in a budget program? This program can compare them with your bank files."
          : `The export ${name} is open.`}
      </p>
      <p>
        <a
          href={BUDGET_PAGES[0].address}
          className="font-medium text-primary underline"
        >
          {name === null ? "Learn from a budget" : "Go to the export"}
        </a>
      </p>
    </section>
  );
}

function nameOf(accounts: Account[], id: string): string {
  return accounts.find((account) => account.id === id)?.name ?? "Unknown";
}

function AccountTotals({ session, accounts }: OpenFilesProps) {
  return (
    <section aria-labelledby="totals" className="flex flex-col gap-2">
      <h2 id="totals" className="text-xl font-semibold">
        Totals per account
      </h2>
      <p className="text-sm text-muted-foreground">
        Transactions that are in several files of an account count once.
      </p>
      <WideTable title="Totals per account" hideTitle className="max-w-reading">
        <thead>
          <tr className="border-b">
            <th scope="col" className="py-2 pr-3 font-medium">
              Account
            </th>
            <th scope="col" className="px-3 text-right font-medium">
              Transactions
            </th>
            <th scope="col" className="px-3 text-right font-medium">
              Money in
            </th>
            <th scope="col" className="pl-3 text-right font-medium">
              Money out
            </th>
          </tr>
        </thead>
        <tbody>
          {session.accounts.map(({ account_id, totals }) => (
            <tr key={account_id} className="border-b">
              <th scope="row" className="py-2 pr-3 font-normal break-words">
                {nameOf(accounts, account_id)}
              </th>
              <td className="px-3 text-right tabular-nums">
                {totals.transactions.toLocaleString("en")}
              </td>
              <td className="px-3 text-right tabular-nums">
                {showAmount(totals.money_in, totals.currency_code)}
              </td>
              <td className="pl-3 text-right tabular-nums">
                {showAmount(totals.money_out, totals.currency_code)}
              </td>
            </tr>
          ))}
        </tbody>
      </WideTable>
    </section>
  );
}

function Finish({ session }: { session: Session }) {
  // What the user is asked to discard. Only this state, not a later one.
  const [asked, setAsked] = useState<Session | null>(null);
  const finish = useFinish();
  return (
    <div className="flex flex-wrap items-center gap-4 border-t pt-6">
      <Button
        variant="outline"
        disabled={finish.isPending}
        focusableWhenDisabled
        onClick={() => {
          finish.reset();
          setAsked(session);
        }}
      >
        Finish
      </Button>
      <p className="text-sm text-muted-foreground">
        Closes all files and discards your work on them.
      </p>
      {finish.error && (
        <p role="alert" className="w-full text-sm">
          {whyNothingChanged(finish.error)}
        </p>
      )}
      <ConfirmDialog
        open={asked !== null}
        title={asked ? `Discard ${whatIsOpen(asked)}?` : ""}
        confirm="Discard"
        onConfirm={() => {
          if (asked) finish.mutate(asked.revision);
          setAsked(null);
        }}
        onCancel={() => {
          setAsked(null);
        }}
      >
        {WHAT_IS_LOST}
      </ConfirmDialog>
    </div>
  );
}
