import { useId, useState } from "react";
import type { UseFormRegisterReturn } from "react-hook-form";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { DateFormat, FirstLook } from "@/lib/api";
import {
  asksBeforeSaving,
  isNameTaken,
  layoutKey,
  NOT_READABLE,
} from "@/lib/mapping";
import { explain } from "@/lib/problems";
import { count, whyNothingChanged } from "@/lib/session";

/*
 * The parts that the two mapping screens share: the one for bank files and the one for the export
 * of a budget program.
 */

export function Section({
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

export function HowItIsWritten({
  encoding,
  delimiter,
  decimalCharacter,
  linesBeforeHeader,
  shown,
}: {
  encoding: UseFormRegisterReturn;
  delimiter: UseFormRegisterReturn;
  decimalCharacter: UseFormRegisterReturn;
  linesBeforeHeader: UseFormRegisterReturn;
  /** What the program reads with these settings, once it has answered. */
  shown: FirstLook | null;
}) {
  return (
    <Section title="How the file is written">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Encoding" error={undefined}>
          {(input) => (
            <select {...input} {...encoding}>
              <option value="utf-8">UTF-8</option>
              <option value="windows-1252">Windows-1252</option>
            </select>
          )}
        </Field>
        <Field label="Delimiter" error={undefined}>
          {(input) => (
            <select {...input} {...delimiter}>
              <option value=",">Comma ,</option>
              <option value=";">Semicolon ;</option>
              <option value={"\t"}>Tab</option>
              <option value="|">Vertical bar |</option>
            </select>
          )}
        </Field>
        <Field label="Decimal character" error={undefined}>
          {(input) => (
            <select {...input} {...decimalCharacter}>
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
            <select {...input} {...linesBeforeHeader}>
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
  );
}

export function Columns<AnyRole extends string>({
  shown,
  isError,
  roles,
  columns,
  onChoose,
}: {
  shown: FirstLook | null;
  isError: boolean;
  /** What a column can mean, in the order of the lists. */
  roles: Record<AnyRole, string>;
  columns: Partial<Record<AnyRole, string>>;
  onChoose: (name: string, role: AnyRole | "") => void;
}) {
  return (
    <Section title="Columns">
      {shown && !shown.problem ? (
        <ColumnTable
          preview={shown}
          roles={roles}
          columns={columns}
          onChoose={onChoose}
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
  );
}

/** The first rows of the file, with a list above each column to choose what it means. */
function ColumnTable<AnyRole extends string>({
  preview,
  roles,
  columns,
  onChoose,
}: {
  preview: FirstLook;
  roles: Record<AnyRole, string>;
  columns: Partial<Record<AnyRole, string>>;
  onChoose: (name: string, role: AnyRole | "") => void;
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
                const role = (Object.keys(columns) as AnyRole[]).find(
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
                        onChoose(name, event.target.value as AnyRole | "");
                      }}
                    >
                      <option value="">Ignore</option>
                      {(Object.keys(roles) as AnyRole[]).map((one) => (
                        <option key={one} value={one}>
                          {roles[one]}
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

export function DatesAndAmounts({
  columns,
  formats,
  chosenFormat,
  dateFormat,
  moneyOut,
}: {
  columns: Partial<Record<"transaction_date" | "amount", string>>;
  /** The formats that fit every date, once they are known for this column. */
  formats: DateFormat[] | null;
  chosenFormat: DateFormat | "";
  dateFormat: UseFormRegisterReturn;
  moneyOut: UseFormRegisterReturn;
}) {
  if (columns.transaction_date === undefined && columns.amount === undefined)
    return null;
  return (
    <Section title="Dates and amounts">
      <div className="grid gap-4 sm:grid-cols-2">
        {columns.transaction_date !== undefined && (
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
              <select {...input} {...dateFormat} disabled={!formats}>
                <option value="">Choose</option>
                {(formats ?? (chosenFormat ? [chosenFormat] : [])).map(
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
        {columns.amount !== undefined && (
          <Field
            label="Money out is"
            hint="Look at a purchase in the rows above."
            error={undefined}
          >
            {(input) => (
              <select {...input} {...moneyOut}>
                <option value="">Choose</option>
                <option value="negative">Negative, such as -12.50</option>
                <option value="positive">Positive, such as 12.50</option>
              </select>
            )}
          </Field>
        )}
      </div>
    </Section>
  );
}

/** Fixed words of the file that the user types, with suggestions if there are some. */
export function WordList({
  label,
  hint,
  found = [],
  chosen,
  onChange,
}: {
  label: string;
  hint: string;
  found?: string[];
  chosen: string[];
  onChange: (words: string[]) => void;
}) {
  const [text, setText] = useState("");
  const list = useId();
  const add = () => {
    const value = text.trim();
    if (value && !chosen.includes(value)) onChange([...chosen, value]);
    setText("");
  };
  return (
    <>
      <div className="flex max-w-reading items-start gap-2">
        <div className="grow">
          <Field label={label} hint={hint} error={undefined}>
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
        <Button
          type="button"
          variant="outline"
          className="mt-[1.625rem]"
          onClick={add}
        >
          Add
        </Button>
      </div>
      {chosen.length > 0 && (
        <ul aria-label={label} className="flex flex-wrap gap-2">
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
    </>
  );
}

/** What the user still has to choose. */
export function StillMissing({ missing }: { missing: string[] }) {
  if (missing.length === 0) return null;
  return (
    <ul aria-label="Still missing" className="list-disc pl-5 text-sm">
      {missing.map((text) => (
        <li key={text}>{text}</li>
      ))}
    </ul>
  );
}

export function SaveLayout({
  fileKind,
  name,
  nameInput,
  save,
  usable,
  share,
  cause,
  onSave,
}: {
  /** What did not get the layout if something goes wrong: the file or the export. */
  fileKind: string;
  name: string;
  nameInput: UseFormRegisterReturn;
  save: {
    error: Error | null;
    isPending: boolean;
    savedAlready: () => boolean;
  };
  /** Whether the program accepts the layout that is on the screen, and reads something with it. */
  usable: boolean;
  /** Of the rows, how many are invalid, and probably why. */
  share: number;
  cause: string;
  onSave: () => void;
}) {
  const [asking, setAsking] = useState(false);
  const key = layoutKey(name);
  const nameError =
    name.trim() && !key
      ? "Use letters or digits in the name."
      : isNameTaken(save.error)
        ? "Another layout has this name already. Choose another one."
        : undefined;
  return (
    <Section title="Save">
      <Field
        label="Name of the layout"
        hint={
          key ? `Its key will be ${key}. The key never changes.` : undefined
        }
        error={nameError}
      >
        {(input) => <input {...input} maxLength={200} {...nameInput} />}
      </Field>
      <div>
        <Button
          type="button"
          disabled={!usable || key === "" || save.isPending}
          focusableWhenDisabled
          onClick={() => {
            if (asksBeforeSaving(share)) setAsking(true);
            else onSave();
          }}
        >
          Save and use for this file
        </Button>
      </div>
      {save.error !== null && !isNameTaken(save.error) && (
        <p role="alert" className="text-sm">
          {save.savedAlready()
            ? `The layout was saved, but the ${fileKind} did not get it. ${whyNothingChanged(save.error)}`
            : explain(save.error, "The layout", "another tab changed it.")}
        </p>
      )}
      <ConfirmDialog
        open={asking}
        title="Save although many rows are invalid?"
        confirm="Save anyway"
        onConfirm={() => {
          setAsking(false);
          onSave();
        }}
        onCancel={() => {
          setAsking(false);
        }}
      >
        {Math.round(share * 100)}% of the rows cannot be read. {cause}
      </ConfirmDialog>
    </Section>
  );
}
