import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect } from "react";
import { useForm, useWatch } from "react-hook-form";

import {
  Columns,
  DatesAndAmounts,
  HowItIsWritten,
  SaveLayout,
  Section,
  StillMissing,
  WordList,
} from "@/components/describe-file";
import { AccountsNotFound, InvalidLines } from "@/components/history-notes";
import { Fact } from "@/components/open-file-card";
import { LinkButton } from "@/components/ui/button";
import { useAccounts } from "@/lib/accounts";
import {
  addHistoryLayout,
  ApiError,
  previewHistory,
  type DateFormat,
  type HistoryPreview,
} from "@/lib/api";
import {
  FIRST_HISTORY_VALUES,
  HISTORY_ROLES,
  historyDraftOf,
  historyLayoutOf,
  invalidHistoryShare,
  isHistoryUsable,
  placeInHistoryDraft,
  whatHistoryNeeds,
  type HistoryRole,
  type HistoryValues,
} from "@/lib/history-mapping";
import {
  forgetDescriptions,
  keepDescription,
  keptDescription,
} from "@/lib/kept-description";
import {
  likelyCause,
  readsTheSame,
  same,
  sameColumn,
  useDateFormat,
  useRoles,
  useSaveLayout,
  useTriedDraft,
} from "@/lib/mapping";
import { BUDGET_PAGES } from "@/lib/navigation";
import {
  count,
  showAmount,
  useChooseHistoryLayout,
  useSession,
} from "@/lib/session";

type Reading = NonNullable<HistoryPreview["reading"]>;
/** Returns the name of an account here. */
type NameOf = (id: string) => string;

/** The screen that describes the columns of the open export and saves them as a layout. */
export function HistoryMappingPage() {
  const { data: session, isError } = useSession();
  if (isError) return <Back>The open export cannot be shown.</Back>;
  if (!session) return null;
  if (session.history_name === null)
    return <Back>No export of a budget is open.</Back>;
  // Another export is another description.
  return <Screen key={session.history_name} name={session.history_name} />;
}

function Back({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-4">
      <p>{children}</p>
      <BackLink />
    </div>
  );
}

function BackLink() {
  return (
    <LinkButton variant="outline" href={BUDGET_PAGES[0].address}>
      Back to the export
    </LinkButton>
  );
}

function Screen({ name }: { name: string }) {
  const client = useQueryClient();
  // Here, so that the names are known when the first result arrives.
  const { data: accounts = [] } = useAccounts();
  const kept = keptDescription(client, name);
  const { register, control, setValue } = useForm<HistoryValues>({
    defaultValues: kept ?? FIRST_HISTORY_VALUES,
  });
  const values = useWatch({ control }) as HistoryValues;
  useEffect(() => {
    keepDescription(client, name, values);
  }, [client, name, values]);

  const draft = historyDraftOf(values);
  const { data: tried, error } = useTriedDraft([name], draft, previewHistory);
  // Never show what belongs to other settings than those on the screen.
  const shown = tried && readsTheSame(tried.draft, draft) ? tried.answer : null;
  const current = tried && same(tried.draft, draft) ? tried.answer : null;
  const about = (...roles: HistoryRole[]) =>
    tried && roles.every((role) => sameColumn(tried.draft, draft, role))
      ? shown
      : null;
  const formats = about("transaction_date")?.date_formats ?? null;
  const types = about("entry_type")?.values.entry_type;
  const names = about("main_category", "category")?.values.category;

  const setColumns = useCallback(
    (columns: HistoryValues["columns"]) => {
      setValue("columns", columns);
    },
    [setValue],
  );
  const setFormat = useCallback(
    (format: DateFormat | "") => {
      setValue("date_format", format);
    },
    [setValue],
  );
  const choose = useRoles(
    values.columns,
    shown?.suggested,
    setColumns,
    kept !== undefined && Object.keys(kept.columns).length > 0,
  );
  useDateFormat(values.date_format, formats, setFormat);
  const chooseRole = (column: string, role: HistoryRole | "") => {
    const old = values.columns;
    const next = choose(column, role);
    if (next.entry_type !== old.entry_type) setValue("transfer_types", []);
    if (
      next.category !== old.category ||
      next.main_category !== old.main_category
    )
      setValue("placeholders", []);
  };

  const chooseLayout = useChooseHistoryLayout();
  const save = useSaveLayout(
    addHistoryLayout,
    (key) => chooseLayout.mutateAsync(key),
    () => {
      window.location.hash = BUDGET_PAGES[0].address;
      forgetDescriptions(client);
    },
  );

  if (error instanceof ApiError) {
    if (error.code === "LAYOUT_ALREADY_CHOSEN")
      return <Back>This export has a layout already.</Back>;
    if (error.code === "NOT_FOUND")
      return <Back>No export of a budget is open.</Back>;
  }
  const missing = whatHistoryNeeds(values);
  const nameOf = (id: string) =>
    accounts.find((one) => one.id === id)?.name ?? "Unknown";
  const reading = current?.reading ?? null;
  return (
    <form
      className="flex flex-col gap-8"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
      }}
    >
      <p>
        Say what each column of <strong>{name}</strong> means. The result below
        shows what the program reads, so you can compare it with your budget
        program. The file stays in memory only; the layout contains no entries.
      </p>
      <div>
        <BackLink />
      </div>
      <HowItIsWritten
        encoding={register("encoding")}
        delimiter={register("delimiter")}
        decimalCharacter={register("decimal_character")}
        linesBeforeHeader={register("lines_before_header", {
          valueAsNumber: true,
        })}
        shown={shown}
      />
      <Columns
        shown={shown}
        isError={error !== null}
        roles={HISTORY_ROLES}
        columns={values.columns}
        onChoose={chooseRole}
      />
      <DatesAndAmounts
        columns={values.columns}
        formats={formats}
        chosenFormat={values.date_format}
        dateFormat={register("date_format")}
        moneyOut={register("money_out")}
      />
      <Section title="Transfers between your accounts">
        {values.columns.entry_type === undefined ? (
          <>
            <p className="text-sm">
              An entry is a transfer if its payee is the name of one of the
              accounts in the export. If your program writes something before
              the name, add those words here.
            </p>
            <WordList
              label="Words before the name of the other account"
              hint="For example Transfer : if the payee is Transfer : Savings."
              chosen={values.transfer_starts}
              onChange={(words) => {
                setValue("transfer_starts", words);
              }}
            />
          </>
        ) : (
          <TransferTypes
            found={types}
            chosen={values.transfer_types}
            onChange={(chosen) => {
              setValue("transfer_types", chosen);
            }}
          />
        )}
      </Section>
      {values.columns.category !== undefined && (
        <Section title="Categories">
          <WordList
            label="Names that mean no category"
            hint="For example Unknown. These names start as ignored. The list suggests the names found in the export."
            found={names ?? []}
            chosen={values.placeholders}
            onChange={(words) => {
              setValue("placeholders", words);
            }}
          />
        </Section>
      )}
      <Section title="Result">
        <StillMissing missing={missing} />
        {!current && error === null && (
          <p role="status">Updating the result…</p>
        )}
        {current &&
          missing.length === 0 &&
          current.layout_problems.length > 0 && (
            <p className="text-sm font-medium text-error">
              The program does not accept the layout yet. Check:{" "}
              {[
                ...new Set(
                  current.layout_problems.map(({ field }) =>
                    placeInHistoryDraft(field),
                  ),
                ),
              ].join(", ")}
              . Words cannot look like a date or an amount, or have five or more
              digits in a row.
            </p>
          )}
        {reading && (
          <Result
            reading={reading}
            nameOf={nameOf}
            hasId={values.columns.entry_id !== undefined}
          />
        )}
      </Section>
      <SaveLayout
        fileKind="export"
        name={values.name}
        nameInput={register("name")}
        save={save}
        usable={missing.length === 0 && isHistoryUsable(current)}
        share={invalidHistoryShare(reading)}
        cause={likelyCause(reading?.invalid ?? [])}
        onSave={() => {
          if (current) save.mutate(historyLayoutOf(values, current.header));
        }}
      />
    </form>
  );
}

/** Which of the types in the export mean a transfer. */
function TransferTypes({
  found,
  chosen,
  onChange,
}: {
  found: string[] | undefined;
  chosen: string[];
  onChange: (types: string[]) => void;
}) {
  if (!found) return <p role="status">Reading the column…</p>;
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="pb-2 text-sm">
        Mark each type that means a transfer. Only the type decides then.
      </legend>
      {found.length === 0 && (
        <p className="text-sm">This column has no values that can be used.</p>
      )}
      {found.map((type) => (
        <label key={type} className="flex items-center gap-3 text-sm">
          <input
            type="checkbox"
            className="size-5 shrink-0 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
            checked={chosen.includes(type)}
            onChange={(event) => {
              const others = chosen.filter((one) => one !== type);
              onChange(event.target.checked ? [...others, type] : others);
            }}
          />
          {type}
        </label>
      ))}
    </fieldset>
  );
}

function Result({
  reading,
  nameOf,
  hasId,
}: {
  reading: Reading;
  nameOf: NameOf;
  hasId: boolean;
}) {
  const { entries, transfers, splits, invalid } = reading;
  return (
    <>
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
        <Fact name="Entries">{entries.toLocaleString("en")}</Fact>
        <Fact name="Transfers">
          {transfers.toLocaleString("en")} of{" "}
          {count(entries, "entry", "entries")}
        </Fact>
        <Fact name="Several categories">
          {hasId
            ? count(splits, "entry", "entries")
            : "Not recognized, because no column has the ID of the entry. Each part counts as an entry of its own."}
        </Fact>
        <Fact name="Invalid">
          {invalid.length === 0 ? "None" : count(invalid.length, "line")}
        </Fact>
      </dl>
      <Totals totals={reading.totals} nameOf={nameOf} />
      {entries === 0 && (
        <p className="text-sm font-medium text-error">
          The program cannot read any entry yet, so the layout cannot be saved.
          {reading.accounts.length > 0 &&
            reading.accounts.every((one) => one.account_id === null) &&
            " At least one account of the export must have the same name here."}
        </p>
      )}
      <AccountsNotFound accounts={reading.accounts}>
        <p className="pt-2">
          What you have chosen on this page stays until you close the export.
        </p>
      </AccountsNotFound>
      <InvalidLines invalid={invalid} />
      <Entries reading={reading} nameOf={nameOf} />
    </>
  );
}

/** Money in and out for each account, to compare with the budget program. */
function Totals({
  totals,
  nameOf,
}: {
  totals: Reading["totals"];
  nameOf: NameOf;
}) {
  if (totals.length === 0) return null;
  return (
    <table className="w-full text-left text-sm">
      <caption className="pb-1 text-left font-medium">
        Accounts that were found
      </caption>
      <thead>
        <tr className="border-b">
          <th scope="col" className="py-1 pr-3 font-medium">
            Account
          </th>
          <th scope="col" className="px-3 text-right font-medium">
            Entries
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
        {totals.map(({ account_id, totals: sums }) => (
          <tr key={account_id} className="border-b align-top tabular-nums">
            <th scope="row" className="py-1 pr-3 font-normal break-words">
              {nameOf(account_id)}
            </th>
            <td className="px-3 py-1 text-right">
              {sums.transactions.toLocaleString("en")}
            </td>
            <td className="px-3 py-1 text-right whitespace-nowrap">
              {showAmount(sums.money_in, sums.currency_code)}
            </td>
            <td className="py-1 pl-3 text-right whitespace-nowrap">
              {showAmount(sums.money_out, sums.currency_code)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const KINDS = {
  ordinary: null,
  transfer: "Transfer",
  split: "Several categories",
} as const;

function Entries({ reading, nameOf }: { reading: Reading; nameOf: NameOf }) {
  const { first_entries: shown, entries } = reading;
  if (shown.length === 0) return null;
  return (
    <table className="w-full text-left text-sm">
      <caption className="pb-1 text-left font-medium">
        {shown.length < entries
          ? `The first ${String(shown.length)} of ${entries.toLocaleString("en")} entries`
          : "All entries"}
      </caption>
      <thead>
        <tr className="border-b">
          <th scope="col" className="py-1 pr-3 font-medium">
            Date
          </th>
          <th scope="col" className="px-3 font-medium">
            Payee
          </th>
          <th scope="col" className="px-3 font-medium">
            Category
          </th>
          <th scope="col" className="pl-3 text-right font-medium">
            Amount
          </th>
        </tr>
      </thead>
      <tbody>
        {shown.map((one) => (
          <tr
            key={`${String(one.line)} ${one.account_id}`}
            className="border-b align-top"
          >
            <td className="py-1 pr-3 whitespace-nowrap tabular-nums">
              {one.date}
            </td>
            <td className="px-3 py-1 break-words">
              {one.payee ?? "None"}{" "}
              <span className="block text-muted-foreground">
                {nameOf(one.account_id)}
              </span>
            </td>
            <td className="px-3 py-1 break-words">
              {one.category ?? (one.kind === "ordinary" ? "None" : "")}{" "}
              {KINDS[one.kind] && (
                <span className="block font-medium">{KINDS[one.kind]}</span>
              )}
            </td>
            <td className="py-1 pl-3 text-right whitespace-nowrap tabular-nums">
              {showAmount(one.amount, one.currency_code)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
