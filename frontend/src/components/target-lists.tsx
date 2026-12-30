import { useEffect, useId, useRef } from "react";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import {
  columnsToAdd,
  CONTENTS,
  isOptional,
  newColumn,
  withMovedColumn,
  type Column,
  type Content,
  type Replacement,
} from "@/lib/target-form";

/** Moves the focus after the list was drawn again, so that keyboard users keep their place. */
function useFocusNext(list: unknown) {
  const next = useRef<string | null>(null);
  useEffect(() => {
    if (next.current) document.getElementById(next.current)?.focus();
    next.current = null;
  }, [list]);
  return (id: string) => {
    next.current = id;
  };
}

/** The columns of a CSV file, in the order of the file. */
export function ColumnList({
  columns,
  onChange,
}: {
  columns: Column[];
  onChange: (columns: Column[]) => void;
}) {
  const id = useId();
  const focusNext = useFocusNext(columns);
  const toAdd = columnsToAdd(columns);
  return (
    <>
      <ol aria-label="Columns" className="flex flex-col gap-3">
        {columns.map(({ content, name }, position) => {
          const { label } = CONTENTS[content];
          return (
            <li
              key={content}
              className="flex max-w-reading flex-wrap items-center gap-x-3 gap-y-2 rounded-md border p-3"
            >
              <label
                htmlFor={`${id}-${content}`}
                className="w-36 text-sm font-medium"
              >
                {label}
              </label>
              <input
                id={`${id}-${content}`}
                autoComplete="off"
                maxLength={60}
                aria-invalid={name.trim() === ""}
                className="h-9 min-w-24 flex-1 rounded-md border border-input bg-background px-2 outline-none focus-visible:ring-3 focus-visible:ring-ring aria-invalid:border-error"
                value={name}
                onChange={(event) => {
                  onChange(
                    columns.map((one) =>
                      one.content === content
                        ? { content, name: event.target.value }
                        : one,
                    ),
                  );
                }}
              />
              <div className="flex gap-2">
                {(
                  [
                    ["up", -1, position === 0],
                    ["down", 1, position === columns.length - 1],
                  ] as const
                ).map(([way, by, atEnd]) => (
                  <Button
                    key={way}
                    id={`${id}-${content}-${way}`}
                    type="button"
                    variant="outline"
                    size="sm"
                    aria-label={`Move ${label} ${way}`}
                    disabled={atEnd}
                    focusableWhenDisabled
                    onClick={() => {
                      focusNext(`${id}-${content}-${way}`);
                      onChange(withMovedColumn(columns, content, by));
                    }}
                  >
                    {way === "up" ? "Up" : "Down"}
                  </Button>
                ))}
                {isOptional(content) && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    aria-label={`Remove ${label}`}
                    onClick={() => {
                      focusNext(`${id}-add`);
                      onChange(
                        columns.filter((one) => one.content !== content),
                      );
                    }}
                  >
                    Remove
                  </Button>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      {toAdd.length > 0 && (
        <Field
          id={`${id}-add`}
          label="Add a column"
          hint="Without a column for the category, the budget program gets no categories."
          error={undefined}
        >
          {(input) => (
            <select
              {...input}
              value=""
              onChange={(event) => {
                const content = event.target.value as Content;
                focusNext(`${id}-${content}`);
                onChange([...columns, newColumn(content)]);
              }}
            >
              <option value="">Choose what it contains</option>
              {toAdd.map((content) => (
                <option key={content} value={content}>
                  {CONTENTS[content].label}
                </option>
              ))}
            </select>
          )}
        </Field>
      )}
    </>
  );
}

const MOST_REPLACEMENTS = 20;

/** The characters that the budget program would not understand in the name of a category. */
export function ReplacementList({
  replacements,
  onChange,
}: {
  replacements: Replacement[];
  onChange: (replacements: Replacement[]) => void;
}) {
  const id = useId();
  const focusNext = useFocusNext(replacements);
  const input =
    "h-9 w-16 rounded-md border border-input bg-background px-2 outline-none focus-visible:ring-3 focus-visible:ring-ring";
  return (
    <div className="flex flex-col items-start gap-3">
      <p className="text-sm">
        A character in the name of a category that means something else to the
        budget program can be replaced. Leave the second field empty to remove
        it.
      </p>
      {replacements.length > 0 && (
        <ul aria-label="Replaced characters" className="flex flex-col gap-2">
          {replacements.map((one, position) => {
            const number = String(position + 1);
            const change = (changed: Partial<Replacement>) => {
              onChange(
                replacements.map((other) =>
                  other === one ? { ...one, ...changed } : other,
                ),
              );
            };
            return (
              <li
                key={position}
                className="flex flex-wrap items-center gap-2 text-sm"
              >
                <label htmlFor={`${id}-${number}`}>Replace</label>
                <input
                  id={`${id}-${number}`}
                  aria-label={`Character to replace, ${number}`}
                  autoComplete="off"
                  maxLength={2}
                  className={input}
                  value={one.from}
                  onChange={(event) => {
                    change({ from: event.target.value });
                  }}
                />
                <label htmlFor={`${id}-${number}-to`}>with</label>
                <input
                  id={`${id}-${number}-to`}
                  aria-label={`Written instead, ${number}`}
                  autoComplete="off"
                  maxLength={3}
                  className={input}
                  value={one.to}
                  onChange={(event) => {
                    change({ to: event.target.value });
                  }}
                />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  aria-label={`Remove replacement ${number}`}
                  onClick={() => {
                    focusNext(`${id}-add`);
                    onChange(replacements.filter((other) => other !== one));
                  }}
                >
                  Remove
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      <Button
        id={`${id}-add`}
        type="button"
        variant="outline"
        size="sm"
        disabled={replacements.length >= MOST_REPLACEMENTS}
        focusableWhenDisabled
        onClick={() => {
          focusNext(`${id}-${String(replacements.length + 1)}`);
          onChange([...replacements, { from: "", to: "" }]);
        }}
      >
        Replace a character
      </Button>
    </div>
  );
}
