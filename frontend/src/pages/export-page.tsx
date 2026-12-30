import { useEffect, useState } from "react";

import { Checkbox } from "@/components/checkbox";
import { PreferredTarget } from "@/components/preferred-target";
import {
  AccountRows,
  ChangedNames,
  NotExported,
  Losses,
  ShowRows,
  WhatIsWritten,
} from "@/components/export-parts";
import { SavedFile, SaveFile } from "@/components/export-save";
import { Field } from "@/components/field";
import { useAccounts } from "@/lib/accounts";
import type { ExportCheck, ExportToCheck, Session, Target } from "@/lib/api";
import {
  rowsIn,
  targetName,
  undecidedState,
  useExportCheck,
  useExportKeeper,
  useSaveExport,
  useTargets,
} from "@/lib/export";
import { useChangePreferences, usePreferences } from "@/lib/preferences";
import { useTyped } from "@/lib/review";
import { savedDifferences } from "@/lib/steps";
import { count, showAmount, showDay, useSession } from "@/lib/session";

type NameOf = (accountId: string) => string;

/** Shows what would be written for a budget program, and what stops it. */
export function ExportPage() {
  const { data: session, isError: noSession } = useSession();
  const { data: accounts, isError: noAccounts } = useAccounts();
  const { data: targets, isError: noTargets } = useTargets();
  const { data: preferences, isError: noPreferences } = usePreferences();
  if (!session || !accounts || !targets || !preferences)
    return noSession || noAccounts || noTargets || noPreferences ? (
      <p role="alert">
        The export cannot be shown. The program may have stopped.
      </p>
    ) : null;
  if (session.files.length === 0)
    return (
      <p>
        There is nothing to export.{" "}
        <a href="#/" className="font-medium text-primary underline">
          Open bank files
        </a>{" "}
        and review their rows first.
      </p>
    );
  const nameOf = (id: string) =>
    accounts.find((one) => one.id === id)?.name ?? "Unknown account";
  return (
    <Choices
      session={session}
      targets={targets}
      preferred={preferences.preferred_target}
      nameOf={nameOf}
    />
  );
}

function Choices({
  session,
  targets,
  preferred,
  nameOf,
}: {
  session: Session;
  targets: Target[];
  preferred: string | null;
  nameOf: NameOf;
}) {
  const keeper = useExportKeeper();
  const [choices, setChoices] = useState(() => {
    const kept = keeper.load();
    // Only once: what is preferred later must not change what is chosen now.
    return { ...kept, target: kept.target ?? preferred ?? "" };
  });
  useEffect(() => {
    keeper.save(choices);
  }, [keeper, choices]);
  const { without, agreed } = choices;
  const first = useTyped(choices.first);
  const last = useTyped(choices.last);

  const target = targets.find((one) => one.key === choices.target);
  const open = session.accounts.map((one) => one.account_id);
  const chosen = open.filter((id) => !without.includes(id));
  const isBackwards =
    choices.first !== "" && choices.last !== "" && choices.first > choices.last;
  const isTyping = first !== choices.first || last !== choices.last;
  const noAccount = open.length > 0 && chosen.length === 0;

  const wanted: ExportToCheck | null =
    target && !isBackwards && !isTyping && !noAccount
      ? {
          target_profile: target.key,
          ...(open.length > 0 && { account_ids: chosen }),
          ...(first !== "" && { from_date: first }),
          ...(last !== "" && { to_date: last }),
          leave_out_undecided: agreed !== null,
        }
      : null;
  const { data, isError, isPlaceholderData } = useExportCheck(wanted);
  const save = useSaveExport();
  const prefer = useChangePreferences();
  // After a failure the last answer may be old, and nobody should rely on it.
  const check = wanted && !isError ? data : undefined;

  // The user agreed to leave out certain rows, not whatever is undecided later.
  if (check && agreed !== null && agreed !== undecidedState(check))
    setChoices({ ...choices, agreed: null });

  function change(changed: Partial<typeof choices>) {
    // What went wrong was about the choices before.
    if (save.isError) save.reset();
    if (prefer.isError) prefer.reset();
    setChoices({ ...choices, ...changed });
  }

  return (
    <>
      <p className="text-muted-foreground">
        See what your budget program would get, before a file is written.
      </p>
      <Field
        label="Budget program"
        hint="Those that keep the most come first."
        error={undefined}
      >
        {(input) => (
          <select
            {...input}
            value={target?.key ?? ""}
            onChange={(event) => {
              change({ target: event.target.value });
            }}
          >
            <option value="">Choose</option>
            {targets.map((one) => (
              <option key={one.key} value={one.key}>
                {targetName(one)}
              </option>
            ))}
          </select>
        )}
      </Field>
      <PreferredTarget
        target={target}
        targets={targets}
        saved={preferred}
        change={prefer}
      />
      <p className="text-sm">
        Is yours not in the list?{" "}
        <a href="#/settings" className="font-medium underline">
          Copy one and change it
        </a>{" "}
        on the page Settings.
      </p>
      {open.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-sm font-medium">Accounts</legend>
          {open.map((id) => (
            <label key={id} className="flex items-center gap-3 text-sm">
              <input
                type="checkbox"
                checked={!without.includes(id)}
                onChange={(event) => {
                  change({
                    without: event.currentTarget.checked
                      ? without.filter((one) => one !== id)
                      : [...without, id],
                  });
                }}
                className="size-5 shrink-0 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
              />
              <span className="min-w-0 break-words">{nameOf(id)}</span>
            </label>
          ))}
          <p role="alert" className="text-sm font-medium text-error">
            {noAccount && "Choose at least one account."}
          </p>
        </fieldset>
      )}
      <div className="grid max-w-reading gap-x-4 sm:grid-cols-2">
        <Field
          label="From"
          hint="Empty: from the changeover date of each account, or from the first row."
          error={undefined}
        >
          {(input) => (
            <input
              {...input}
              type="date"
              value={choices.first}
              onChange={(event) => {
                change({ first: event.target.value });
              }}
            />
          )}
        </Field>
        <Field
          label="To"
          hint="Empty: up to the last row."
          error={isBackwards ? "This day is before the first one." : undefined}
        >
          {(input) => (
            <input
              {...input}
              type="date"
              value={choices.last}
              onChange={(event) => {
                change({ last: event.target.value });
              }}
            />
          )}
        </Field>
      </div>
      <p role="status" className="text-sm">
        {!target && "Choose your budget program to see what it would get."}
        {wanted !== null && !isError && (!check || isPlaceholderData)
          ? "Checking …"
          : ""}
      </p>
      {wanted !== null && isError && (
        <p role="alert">
          The export cannot be checked. The program may have stopped, or an
          account was changed in another tab.
        </p>
      )}
      {check && target && (
        <Result
          check={check}
          target={target}
          session={session}
          nameOf={nameOf}
          isAgreed={agreed !== null}
          onAgree={(isAgreed) => {
            change({ agreed: isAgreed ? undecidedState(check) : null });
          }}
        >
          {check.stopped_by.length === 0 && (
            <SaveFile
              check={check}
              target={target}
              isBusy={save.isPending || isPlaceholderData}
              onSave={() => {
                // The shown check can still be the one for other choices.
                if (wanted && !isPlaceholderData && !save.isPending)
                  save.mutate({ wanted, checked: check });
              }}
            />
          )}
        </Result>
      )}
      {/* Also after a visit to another page. */}
      {savedDifferences(session, nameOf).map((text) => (
        <p
          key={text}
          className="rounded-md bg-review-background p-3 text-sm break-words text-review"
        >
          {text}
        </p>
      ))}
      <SavedFile save={save} targets={targets} />
    </>
  );
}

interface ResultProps {
  check: ExportCheck;
  target: Target;
  session: Session;
  nameOf: NameOf;
  isAgreed: boolean;
  onAgree: (isAgreed: boolean) => void;
  children: React.ReactNode;
}

function Result({
  check,
  target,
  session,
  nameOf,
  isAgreed,
  onAgree,
  children,
}: ResultProps) {
  const isStopped = check.stopped_by.length > 0;
  return (
    <>
      <section aria-labelledby="answer" className="flex flex-col gap-4">
        <h2 id="answer" className="text-xl font-semibold">
          {isStopped ? "The export is not ready" : "The export is ready"}
        </h2>
        {!isStopped && (
          <p className="rounded-md bg-ready-background p-3 text-sm text-ready">
            Nothing stops the export. See below what would be written.
          </p>
        )}
        <Stops
          check={check}
          target={target}
          session={session}
          nameOf={nameOf}
        />
        <Undecided
          check={check}
          nameOf={nameOf}
          isAgreed={isAgreed}
          onAgree={onAgree}
        />
      </section>
      <WhatIsWritten check={check} nameOf={nameOf} />
      <ChangedNames check={check} />
      <Losses check={check} target={target} />
      <NotExported check={check} session={session} nameOf={nameOf} />
      {children}
    </>
  );
}

/** Everything that stops the export, except for undecided rows. */
function Stops({
  check,
  target,
  session,
  nameOf,
}: Pick<ResultProps, "check" | "target" | "session" | "nameOf">) {
  const ignoresCapitals =
    target.capabilities.account_names === "any_case_a_to_z";
  const stops = check.stopped_by;
  return (
    <>
      {stops.includes("nothing_to_export") && (
        <Problem>
          <p>
            None of the rows in these accounts and days can be written. See
            below why.
          </p>
        </Problem>
      )}
      {stops.includes("several_accounts") && (
        <Problem>
          <p>
            This budget program reads only one account from each file. Choose
            one account, and export the others afterwards.
          </p>
        </Problem>
      )}
      {stops.includes("file_not_ready") && (
        <Problem>
          <p>
            {count(check.files_not_ready.length, "open file")}{" "}
            {check.files_not_ready.length === 1 ? "has" : "have"} no account or
            no layout yet, so nobody knows what is missing:
          </p>
          <ul className="list-disc pl-5 break-words">
            {check.files_not_ready.map((id) => (
              <li key={id}>
                {session.files.find((one) => one.id === id)?.name ??
                  "A file from another tab"}
              </li>
            ))}
          </ul>
          <p>
            Choose them on the page{" "}
            <a href="#/" className="font-medium underline">
              Start
            </a>
            , or close the file there.
          </p>
        </Problem>
      )}
      {check.same_categories.map(({ written, names }) => (
        <Problem key={written}>
          <p>
            These categories are different here, but would have the same name in
            the file, {written}. Your budget program would take them for one.
            Rename one of them, here and there.
          </p>
          <ul className="list-disc pl-5 break-words">
            {names.map((name) => (
              <li key={name}>{name}</li>
            ))}
          </ul>
        </Problem>
      ))}
      {check.same_accounts.map((ids) => (
        <Problem key={ids.join()}>
          <p>
            These accounts are different here, but your budget program would
            take them for one and mix their entries.
            {ignoresCapitals &&
              ` This comes from the profile ${targetName(target)}. It says that capitals in the names of accounts make no difference for this program.`}
          </p>
          <ul className="list-disc pl-5 break-words">
            {ids.map((id) => (
              <li key={id}>{nameOf(id)}</li>
            ))}
          </ul>
          <p>
            Give one of them a clearly different name, here and in your budget
            program.{ignoresCapitals && " Other capitals are not enough."}
          </p>
        </Problem>
      ))}
      {check.accounts_not_writable.length > 0 && (
        <Problem>
          <p>
            These accounts have a square bracket in their name. The file cannot
            name them as the other side of a transfer. Rename them, here and in
            your budget program:
          </p>
          <ul className="list-disc pl-5 break-words">
            {check.accounts_not_writable.map((id) => (
              <li key={id}>{nameOf(id)}</li>
            ))}
          </ul>
        </Problem>
      )}
      {check.same_numbers.map((group) => (
        <Problem key={group[0]?.row_ids[0]}>
          <p>
            These entries are different, but have the same number. Your budget
            program would skip all but one of them. Leave out all but one, and
            enter the others there by hand.
          </p>
          <ul className="list-disc pl-5 break-words">
            {group.map((one) => (
              <li key={one.row_ids[0]}>
                {showDay(one.date)}, {showAmount(one.amount, one.currency_code)}
                , {one.payee} ({nameOf(one.account_id)})
              </li>
            ))}
          </ul>
          <ShowRows
            name="Show these entries"
            place={{ filter: { row_ids: group.flatMap((one) => one.row_ids) } }}
          />
        </Problem>
      ))}
    </>
  );
}

const UNDECIDED = {
  needs_review: {
    group: "needs_review",
    what: (rows: number) =>
      `${count(rows, "row")} ${rows === 1 ? "needs" : "need"} review.`,
    show: "Show the rows that need review",
  },
  marked_unknown: {
    group: "marked_unknown",
    what: (rows: number) =>
      `${count(rows, "row")} ${rows === 1 ? "is" : "are"} marked as unknown. If you want ${rows === 1 ? "it" : "one"} in your budget anyway, give it a category, for example one under Unallocated.`,
    show: "Show the rows marked as unknown",
  },
  transfer: {
    group: "all",
    what: (rows: number) =>
      `${count(rows, "row")} ${rows === 1 ? "waits" : "wait"} for the other side of a transfer, or could be one with another row. Say which it is.`,
    show: "Show the possible transfers",
  },
} as const;

/** Rows that are never written until the user decides. They stay here if they are left out. */
function Undecided({
  check,
  nameOf,
  isAgreed,
  onAgree,
}: Pick<ResultProps, "check" | "nameOf" | "isAgreed" | "onAgree">) {
  const rows = rowsIn(check, "undecided");
  if (rows === 0) return null;
  const these = rows === 1 ? "this row" : `these ${count(rows, "row")}`;
  return (
    <section
      aria-labelledby="undecided"
      className="flex flex-col gap-3 rounded-lg border bg-card p-4 text-sm"
    >
      <h3 id="undecided" className="text-base font-semibold">
        {count(rows, "row")} not decided
      </h3>
      <ul className="flex flex-col gap-3">
        {check.undecided.map(({ reason, rows, row_ids }) => {
          const { group, what, show } = UNDECIDED[reason];
          return (
            <li key={reason} className="flex flex-col items-start gap-2">
              <p>{what(rows)}</p>
              <ShowRows
                name={show}
                place={{ group, filter: { row_ids } }}
                rows={rows}
              />
            </li>
          );
        })}
      </ul>
      <p>Their total for each account:</p>
      <AccountRows check={check} part="undecided" nameOf={nameOf} />
      <Checkbox
        label={`Export without ${these}`}
        hint="Until you export them, the balance in your budget differs from your bank by these totals. To get them later, open the same bank files again."
        checked={isAgreed}
        onChange={(event) => {
          onAgree(event.currentTarget.checked);
        }}
      />
    </section>
  );
}

function Problem({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-2 rounded-md bg-review-background p-3 text-sm text-review">
      {children}
    </div>
  );
}
