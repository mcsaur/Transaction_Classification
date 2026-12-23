import { useEffect, useId, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Field } from "@/components/field";
import { Fact, Rows } from "@/components/open-file-card";
import { TypePatterns } from "@/components/type-patterns";
import { Button, LinkButton } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { canHaveFiles, useAccounts } from "@/lib/accounts";
import type { DateFormat, LayoutDraft, OpenFile, Preview } from "@/lib/api";
import {
  asksBeforeSaving,
  draftOf,
  FIRST_VALUES,
  invalidShare,
  isNameTaken,
  layoutKey,
  layoutOf,
  likelyCause,
  MOST_VALUES,
  NOT_READABLE,
  placeOfProblem,
  ROLES,
  same,
  usePreview,
  useSaveLayout,
  whatIsMissing,
  type MappingValues,
  type Role,
} from "@/lib/mapping";
import { explain } from "@/lib/problems";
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

const READ_PARTS = ["encoding", "delimiter", "lines_before_header"] as const;

/** The parts of a draft that decide how the file is split into columns. */
function readWith(draft: LayoutDraft) {
  return READ_PARTS.map((part) => draft[part]);
}

/** The column that a draft gives a role, or null. */
function nameIn(draft: LayoutDraft, role: Role): string | null {
  const column = draft.columns?.[role] as { name?: string } | undefined;
  return column?.name ?? null;
}

function MappingScreen({ file }: { file: OpenFile }) {
  const { register, control, setValue, handleSubmit } = useForm<MappingValues>({
    defaultValues: FIRST_VALUES,
  });
  const values = useWatch({ control }) as MappingValues;
  const draft = draftOf(values);
  const { data: tried, isError } = usePreview(file.id, file.account_id, draft);
  // Never show what belongs to other settings than those on the screen.
  const shown =
    tried && same(readWith(tried.draft), readWith(draft)) ? tried.answer : null;
  const sameColumn = (role: Role) =>
    tried !== undefined && nameIn(tried.draft, role) === nameIn(draft, role);
  const current =
    tried && same(tried.draft, draft) && tried.accountId === file.account_id
      ? tried.answer
      : null;
  const formats =
    shown && sameColumn("transaction_date") ? shown.date_formats : null;
  const statusValues =
    shown && sameColumn("status") ? shown.values.status : undefined;
  const categoryValues =
    shown && sameColumn("bank_category")
      ? shown.values.bank_category
      : undefined;

  // Roles suggested from the names of the columns, until the user chooses one.
  const chosenByUser = useRef(false);
  const suggested = shown?.suggested;
  useEffect(() => {
    if (chosenByUser.current || !suggested) return;
    if (!same(suggested, values.columns)) setValue("columns", suggested);
  }, [suggested, values.columns, setValue]);

  // Only formats in which every date is valid. If there is one, it is chosen.
  const dateFormat = values.date_format;
  useEffect(() => {
    if (!formats) return;
    if (dateFormat && !formats.includes(dateFormat))
      setValue("date_format", "");
    else if (!dateFormat && formats.length === 1 && formats[0])
      setValue("date_format", formats[0]);
  }, [formats, dateFormat, setValue]);

  const chooseRole = (name: string, role: Role | "") => {
    chosenByUser.current = true;
    const old = values.columns;
    const next = Object.fromEntries(
      Object.entries(old).filter(
        ([one, column]) => column !== name && one !== role,
      ),
    );
    if (role) next[role] = name;
    setValue("columns", next);
    if (next.status !== old.status) setValue("statuses", {});
    if (next.bank_category !== old.bank_category)
      setValue("empty_categories", []);
  };

  const missing = whatIsMissing(values, statusValues);
  return (
    <form
      className="flex flex-col gap-8"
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
      <Section title="How the file is written">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Encoding" error={undefined}>
            {(input) => (
              <select {...input} {...register("encoding")}>
                <option value="utf-8">UTF-8</option>
                <option value="windows-1252">Windows-1252</option>
              </select>
            )}
          </Field>
          <Field label="Delimiter" error={undefined}>
            {(input) => (
              <select {...input} {...register("delimiter")}>
                <option value=",">Comma ,</option>
                <option value=";">Semicolon ;</option>
                <option value={"\t"}>Tab</option>
                <option value="|">Vertical bar |</option>
              </select>
            )}
          </Field>
          <Field label="Decimal character" error={undefined}>
            {(input) => (
              <select {...input} {...register("decimal_character")}>
                <option value=".">Point: 1234.56</option>
                <option value=",">Comma: 1234,56</option>
              </select>
            )}
          </Field>
          <Field
            label="Lines before the header"
            hint="Lines above the names of the columns, such as the bank's name."
            error={undefined}
          >
            {(input) => (
              <select
                {...input}
                {...register("lines_before_header", { valueAsNumber: true })}
              >
                {Array.from({ length: 51 }, (_, lines) => (
                  <option key={lines} value={lines}>
                    {lines}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </div>
        {shown?.problem && (
          <p className="text-sm font-medium text-error">
            {NOT_READABLE[shown.problem]}
          </p>
        )}
        {shown?.no_header && (
          <p className="rounded-md bg-error-background p-3 text-sm text-error">
            The first line looks like a transaction, not like the names of
            columns. Files without such a line cannot be used yet. If the names
            come later, choose more lines before the header.
          </p>
        )}
      </Section>
      <Section title="Columns">
        {shown && !shown.problem ? (
          <ColumnTable
            preview={shown}
            columns={values.columns}
            onChoose={chooseRole}
          />
        ) : (
          !isError && <p role="status">Reading the file…</p>
        )}
        {isError && (
          <p role="alert">
            The program cannot read the file now. It may have stopped.
          </p>
        )}
      </Section>
      {(values.columns.transaction_date !== undefined ||
        values.columns.amount !== undefined) && (
        <Section title="Dates and amounts">
          <div className="grid gap-4 sm:grid-cols-2">
            {values.columns.transaction_date !== undefined && (
              <Field
                label="Date format"
                hint={
                  formats?.length === 0
                    ? "No date format fits every date in this column."
                    : "Only formats in which every date of the file is valid."
                }
                error={undefined}
              >
                {(input) => (
                  <select
                    {...input}
                    {...register("date_format")}
                    disabled={!formats}
                  >
                    <option value="">Choose</option>
                    {(formats ?? (dateFormat ? [dateFormat] : [])).map(
                      (format: DateFormat) => (
                        <option key={format} value={format}>
                          {format}
                        </option>
                      ),
                    )}
                  </select>
                )}
              </Field>
            )}
            {values.columns.amount !== undefined && (
              <Field
                label="Money out is"
                hint="Look at a purchase in the rows above."
                error={undefined}
              >
                {(input) => (
                  <select {...input} {...register("money_out")}>
                    <option value="">Choose</option>
                    <option value="negative">Negative, such as -12.50</option>
                    <option value="positive">Positive, such as 12.50</option>
                  </select>
                )}
              </Field>
            )}
          </div>
        </Section>
      )}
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
        <EmptyCategories
          found={categoryValues ?? []}
          chosen={values.empty_categories}
          onChange={(empty) => {
            setValue("empty_categories", empty);
          }}
        />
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
        file={file}
        values={values}
        current={missing.length === 0 ? current : null}
        register={register}
        submit={handleSubmit}
      />
    </form>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-xl font-semibold">
        {title}
      </h2>
      {children}
    </section>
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

/** The first rows of the file, with a list above each column to choose what it means. */
function ColumnTable({
  preview,
  columns,
  onChoose,
}: {
  preview: Preview;
  columns: MappingValues["columns"];
  onChoose: (name: string, role: Role | "") => void;
}) {
  const { header, first_rows: rows } = preview;
  const comparable = (name: string) => name.trim().toLowerCase();
  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto rounded-md border">
        <table className="text-left text-sm">
          <caption className="sr-only">
            The first {rows.length} rows of the file
          </caption>
          <thead>
            <tr className="border-b align-bottom">
              {header.map((name, position) => {
                const label = name.trim() || `Column ${String(position + 1)}`;
                const usable =
                  name.trim() !== "" &&
                  header.filter((one) => comparable(one) === comparable(name))
                    .length === 1;
                const role = (Object.keys(columns) as Role[]).find(
                  (one) => columns[one] === name,
                );
                return (
                  <th
                    key={position}
                    scope="col"
                    className="min-w-40 p-2 font-medium"
                  >
                    <div className="pb-1 break-words">{label}</div>
                    <select
                      aria-label={`Meaning of the column ${label}`}
                      className="h-9 w-full rounded-md border border-input bg-background px-2 font-normal"
                      value={usable ? (role ?? "") : ""}
                      disabled={!usable}
                      title={
                        usable
                          ? undefined
                          : "A column without a name of its own can only be ignored."
                      }
                      onChange={(event) => {
                        onChoose(name, event.target.value as Role | "");
                      }}
                    >
                      <option value="">Ignore</option>
                      {(Object.keys(ROLES) as Role[]).map((one) => (
                        <option key={one} value={one}>
                          {ROLES[one]}
                        </option>
                      ))}
                    </select>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.line} className="border-b align-top">
                {row.values.map((value, position) => (
                  <td key={position} className="p-2 break-words">
                    {value}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-sm text-muted-foreground">
        {count(preview.rows, "row")} in all
        {preview.unreadable > 0 &&
          `, ${count(preview.unreadable, "line")} that cannot be split into these columns`}
        .
      </p>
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
        <div className="grid gap-4 sm:grid-cols-2">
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

function EmptyCategories({
  found,
  chosen,
  onChange,
}: {
  found: string[];
  chosen: string[];
  onChange: (empty: string[]) => void;
}) {
  const [text, setText] = useState("");
  const list = useId();
  const add = () => {
    const value = text.trim();
    if (value && !chosen.includes(value)) onChange([...chosen, value]);
    setText("");
  };
  return (
    <Section title="Category from the bank">
      <div className="flex items-end gap-2">
        <div className="grow">
          <Field
            label="Values that mean no category"
            hint="For example Uncategorized. The list suggests the values found in this column."
            error={undefined}
          >
            {(input) => (
              <input
                {...input}
                list={list}
                maxLength={40}
                value={text}
                onChange={(event) => {
                  setText(event.target.value);
                }}
                onKeyDown={(event) => {
                  if (event.key !== "Enter") return;
                  event.preventDefault();
                  add();
                }}
              />
            )}
          </Field>
          <datalist id={list}>
            {found
              .filter((value) => !chosen.includes(value))
              .map((value) => (
                <option key={value} value={value} />
              ))}
          </datalist>
        </div>
        <Button type="button" variant="outline" className="mb-12" onClick={add}>
          Add
        </Button>
      </div>
      {chosen.length > 0 && (
        <ul
          aria-label="Values that mean no category"
          className="flex flex-wrap gap-2"
        >
          {chosen.map((value) => (
            <li
              key={value}
              className="flex items-center gap-2 rounded-md border px-2 py-1 text-sm"
            >
              {value}
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-label={`Remove ${value}`}
                onClick={() => {
                  onChange(chosen.filter((one) => one !== value));
                }}
              >
                Remove
              </Button>
            </li>
          ))}
        </ul>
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
      {missing.length > 0 && (
        <ul aria-label="Still missing" className="list-disc pl-5 text-sm">
          {missing.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      )}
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
          <Rows
            rows={{
              first_transactions: reading.first_transactions,
              skipped: [],
              invalid: reading.invalid_rows,
            }}
            transactions={reading.totals.transactions}
          />
        </>
      )}
    </Section>
  );
}

function SaveLayout({
  file,
  values,
  current,
  register,
  submit,
}: {
  file: OpenFile;
  values: MappingValues;
  /** What the layout makes of the file, if nothing is missing and it is up to date. */
  current: Preview | null;
  register: ReturnType<typeof useForm<MappingValues>>["register"];
  submit: ReturnType<typeof useForm<MappingValues>>["handleSubmit"];
}) {
  const choose = useChooseLayout(file.id);
  const save = useSaveLayout((key) => choose.mutateAsync(key));
  const [asking, setAsking] = useState(false);
  const key = layoutKey(values.name);
  const nameError =
    values.name.trim() && !key
      ? "Use letters or digits in the name."
      : isNameTaken(save.error)
        ? "Another layout has this name already. Choose another one."
        : undefined;
  const usable =
    current !== null &&
    current.problem === null &&
    current.layout_problems.length === 0 &&
    !current.no_header &&
    current.rows > 0 &&
    (current.reading === null || current.reading.totals.transactions > 0);
  const canSave = usable && key !== "" && !save.isPending;

  const store = () => {
    if (!current) return;
    save.mutate(layoutOf(values, current.header), {
      onSuccess: () => {
        window.location.hash = "#/";
      },
    });
  };
  const share = invalidShare(current?.reading ?? null);
  return (
    <Section title="Save">
      <Field
        label="Name of the layout"
        hint={
          key ? `Its key will be ${key}. The key never changes.` : undefined
        }
        error={nameError}
      >
        {(input) => <input {...input} maxLength={200} {...register("name")} />}
      </Field>
      <div>
        <Button
          type="button"
          disabled={!canSave}
          focusableWhenDisabled
          onClick={() =>
            void submit(() => {
              if (asksBeforeSaving(current?.reading ?? null)) setAsking(true);
              else store();
            })()
          }
        >
          Save and use for this file
        </Button>
      </div>
      {save.error && !isNameTaken(save.error) && (
        <p role="alert" className="text-sm">
          {save.savedAlready()
            ? `The layout was saved, but the file did not get it. ${whyNothingChanged(save.error)}`
            : explain(save.error, "The layout", "another tab changed it.")}
        </p>
      )}
      <ConfirmDialog
        open={asking}
        title="Save although many rows are invalid?"
        confirm="Save anyway"
        onConfirm={() => {
          setAsking(false);
          store();
        }}
        onCancel={() => {
          setAsking(false);
        }}
      >
        {Math.round(share * 100)}% of the rows cannot be read.{" "}
        {likelyCause(current?.reading?.invalid_rows ?? [])}
      </ConfirmDialog>
    </Section>
  );
}
