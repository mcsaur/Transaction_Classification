import { useCallback } from "react";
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
import { Field } from "@/components/field";
import { Fact, InvalidLines, Rows } from "@/components/open-file-card";
import { TypePatterns } from "@/components/type-patterns";
import { LinkButton } from "@/components/ui/button";
import { canHaveFiles, useAccounts } from "@/lib/accounts";
import {
  addLayout,
  type DateFormat,
  type OpenFile,
  type Preview,
} from "@/lib/api";
import {
  draftOf,
  FIRST_VALUES,
  invalidShare,
  layoutOf,
  likelyCause,
  MOST_VALUES,
  placeOfProblem,
  readsTheSame,
  ROLES,
  same,
  sameColumn,
  useDateFormat,
  usePreview,
  useRoles,
  useSaveLayout,
  whatIsMissing,
  type MappingValues,
  type Role,
} from "@/lib/mapping";
import {
  count,
  showAmount,
  useChooseAccount,
  useChooseLayout,
  useSession,
  whyNothingChanged,
} from "@/lib/session";
import { TYPE_NAMES } from "@/lib/transaction-types";

/** The screen that describes the layout of an open file and saves it. */
export function MappingPage({ fileId }: { fileId: string }) {
  const { data: session, isError } = useSession();
  if (isError) return <Back>The open files cannot be shown.</Back>;
  if (!session) return null;
  const file = session.files.find((one) => one.id === fileId);
  if (!file) return <Back>This file is not open any more.</Back>;
  if (file.profile_name !== null)
    return <Back>This file has a layout already: {file.profile_name}.</Back>;
  return <MappingScreen file={file} />;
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
    <LinkButton variant="outline" href="#/">
      Back to the open files
    </LinkButton>
  );
}

function MappingScreen({ file }: { file: OpenFile }) {
  const { register, control, setValue } = useForm<MappingValues>({
    defaultValues: FIRST_VALUES,
  });
  const values = useWatch({ control }) as MappingValues;
  const draft = draftOf(values);
  const { data: tried, isError } = usePreview(file.id, file.account_id, draft);
  // Never show what belongs to other settings than those on the screen.
  const shown = tried && readsTheSame(tried.draft, draft) ? tried.answer : null;
  const current =
    tried &&
    same(tried.draft, draft) &&
    same(tried.about, [file.id, file.account_id])
      ? tried.answer
      : null;
  /** What was found in the column of a role, if the answer is about the same column. */
  const about = (role: Role) =>
    tried && sameColumn(tried.draft, draft, role) ? shown : null;
  const formats = about("transaction_date")?.date_formats ?? null;
  const statusValues = about("status")?.values.status;
  const categoryValues = about("bank_category")?.values.bank_category;

  const setColumns = useCallback(
    (columns: MappingValues["columns"]) => {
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
  const choose = useRoles(values.columns, shown?.suggested, setColumns);
  useDateFormat(values.date_format, formats, setFormat);
  const chooseRole = (name: string, role: Role | "") => {
    const old = values.columns;
    const next = choose(name, role);
    if (next.status !== old.status) setValue("statuses", {});
    if (next.bank_category !== old.bank_category)
      setValue("empty_categories", []);
  };

  const chooseLayout = useChooseLayout(file.id);
  const save = useSaveLayout(
    addLayout,
    (key) => chooseLayout.mutateAsync(key),
    () => {
      window.location.hash = "#/";
    },
  );
  const missing = whatIsMissing(values, statusValues);
  return (
    <form
      className="flex max-w-none flex-col gap-8"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
      }}
    >
      <p>
        Say what each column of <strong>{file.name}</strong> means. The result
        below shows what the program reads, so you can compare it with your
        bank&apos;s website. The file stays in memory only; the layout contains
        no transactions.
      </p>
      <div>
        <BackLink />
      </div>
      <AccountChoice file={file} />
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
        isError={isError}
        roles={ROLES}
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
      {values.columns.status !== undefined && (
        <StatusChoice
          values={statusValues}
          statuses={values.statuses}
          onChange={(statuses) => {
            setValue("statuses", statuses);
          }}
        />
      )}
      {values.columns.bank_category !== undefined && (
        <Section title="Category from the bank">
          <WordList
            label="Values that mean no category"
            hint="For example Uncategorized. The list suggests the values found in this column."
            found={categoryValues ?? []}
            chosen={values.empty_categories}
            onChange={(empty) => {
              setValue("empty_categories", empty);
            }}
          />
        </Section>
      )}
      <Section title="Types">
        <TypePatterns
          patterns={values.patterns}
          fallback={values.fallback}
          hasCategory={values.columns.bank_category !== undefined}
          categories={(categoryValues ?? []).filter(
            (value) => !values.empty_categories.includes(value),
          )}
          current={current}
          onPatterns={(patterns) => {
            setValue("patterns", patterns);
          }}
          onFallback={(fallback) => {
            setValue("fallback", fallback);
          }}
        />
      </Section>
      <Result
        current={current}
        missing={missing}
        hasAccount={file.account_id !== null}
      />
      <SaveLayout
        fileKind="file"
        name={values.name}
        nameInput={register("name")}
        save={save}
        usable={missing.length === 0 && isUsable(current)}
        share={invalidShare(current?.reading ?? null)}
        cause={likelyCause(current?.reading?.invalid_rows ?? [])}
        onSave={() => {
          if (current) save.mutate(layoutOf(values, current.header));
        }}
      />
    </form>
  );
}

/** Whether the program accepts the layout and reads at least one row with it. */
function isUsable(current: Preview | null): boolean {
  return (
    current !== null &&
    current.problem === null &&
    current.layout_problems.length === 0 &&
    !current.no_header &&
    current.rows > 0 &&
    (current.reading === null || current.reading.totals.transactions > 0)
  );
}

function AccountChoice({ file }: { file: OpenFile }) {
  const { data: accounts = [] } = useAccounts();
  const choose = useChooseAccount(file.id);
  const chosen = choose.isPending
    ? choose.variables.accountId
    : file.account_id;
  return (
    <div className="flex flex-col gap-2">
      <Field
        label="Account"
        hint="Without it, amounts and totals cannot be shown."
        error={undefined}
      >
        {(input) => (
          <select
            {...input}
            value={chosen ?? ""}
            onChange={(event) => {
              choose.mutate({ accountId: event.target.value });
            }}
          >
            {!chosen && <option value="">Choose</option>}
            {accounts
              .filter(
                (account) =>
                  canHaveFiles(account) || account.id === file.account_id,
              )
              .map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name} ({account.currency_code})
                </option>
              ))}
          </select>
        )}
      </Field>
      {choose.error && (
        <p role="alert" className="text-sm">
          {whyNothingChanged(choose.error)}
        </p>
      )}
    </div>
  );
}

function StatusChoice({
  values,
  statuses,
  onChange,
}: {
  values: string[] | undefined;
  statuses: MappingValues["statuses"];
  onChange: (statuses: MappingValues["statuses"]) => void;
}) {
  return (
    <Section title="Status">
      <p className="text-sm">
        Rows that are still pending at the bank must be skipped: their text and
        amount can change when they are posted.
      </p>
      {values === undefined && <p role="status">Reading the column…</p>}
      {values && values.length > MOST_VALUES && (
        <p className="text-sm font-medium text-error">
          This column has more than {MOST_VALUES} different values.
        </p>
      )}
      {values && values.length <= MOST_VALUES && (
        <div className="grid max-w-reading gap-4 sm:grid-cols-2">
          {values.map((value) => (
            <Field key={value} label={`Rows with "${value}"`} error={undefined}>
              {(input) => (
                <select
                  {...input}
                  value={statuses[value] ?? ""}
                  onChange={(event) => {
                    const choice = event.target.value;
                    const others = Object.entries(statuses).filter(
                      ([one]) => one !== value,
                    );
                    onChange(
                      Object.fromEntries(
                        choice === "import" || choice === "skip"
                          ? [...others, [value, choice]]
                          : others,
                      ),
                    );
                  }}
                >
                  <option value="">Choose</option>
                  <option value="import">Import</option>
                  <option value="skip">Skip</option>
                </select>
              )}
            </Field>
          ))}
        </div>
      )}
    </Section>
  );
}

function Result({
  current,
  missing,
  hasAccount,
}: {
  current: Preview | null;
  missing: string[];
  hasAccount: boolean;
}) {
  const reading = current?.reading;
  return (
    <Section title="Result">
      <StillMissing missing={missing} />
      {!current && <p role="status">Updating the result…</p>}
      {current &&
        missing.length === 0 &&
        current.layout_problems.length > 0 && (
          <p className="text-sm font-medium text-error">
            The program does not accept the layout yet. Check:{" "}
            {current.layout_problems
              .map((problem) => placeOfProblem(problem.field))
              .join(", ")}
            .
          </p>
        )}
      {current && !hasAccount && (
        <p className="text-sm">
          Choose the account to see the transactions and totals.
        </p>
      )}
      {reading && (
        <>
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
            <Fact name="Transactions">
              {reading.totals.transactions.toLocaleString("en")}
            </Fact>
            <Fact name="Money in">
              {showAmount(
                reading.totals.money_in,
                reading.totals.currency_code,
              )}
            </Fact>
            <Fact name="Money out">
              {showAmount(
                reading.totals.money_out,
                reading.totals.currency_code,
              )}
            </Fact>
            <Fact name="Skipped">
              {reading.skipped === 0 ? "None" : count(reading.skipped, "line")}
            </Fact>
            <Fact name="Invalid">
              {reading.invalid === 0 ? "None" : count(reading.invalid, "line")}
            </Fact>
            <Fact name="Types">
              {reading.types
                .map(
                  ({ type, transactions }) =>
                    `${TYPE_NAMES[type]} ${transactions.toLocaleString("en")}`,
                )
                .join(", ") || "None"}
            </Fact>
          </dl>
          {reading.invalid > 0 && (
            <InvalidLines
              lines={reading.invalid_rows}
              number={reading.invalid}
              showsAll
            />
          )}
          <Rows
            rows={{
              first_transactions: reading.first_transactions,
              skipped: [],
            }}
            transactions={reading.totals.transactions}
          />
        </>
      )}
    </Section>
  );
}
