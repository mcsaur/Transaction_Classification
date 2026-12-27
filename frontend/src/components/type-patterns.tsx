import { useEffect, useId, useRef } from "react";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import type { Preview } from "@/lib/api";
import { TYPE_NAMES, type TransactionType } from "@/lib/transaction-types";
import {
  MOST_PATTERNS,
  patternOfProblem,
  readyPatterns,
  whatPatternDoes,
  whatPatternNeeds,
  withMovedPattern,
  withNewPattern,
  type Fallback,
  type PatternValues,
} from "@/lib/type-patterns";

const TYPES = Object.entries(TYPE_NAMES) as [TransactionType, string][];

/** How the rows of a layout get their type: patterns in order, then a type for each direction. */
export function TypePatterns({
  patterns,
  fallback,
  hasCategory,
  categories,
  current,
  onPatterns,
  onFallback,
}: {
  patterns: PatternValues[];
  fallback: Fallback;
  /** Whether a column has the bank's category. */
  hasCategory: boolean;
  /** Categories found in the file, without those that mean no category. */
  categories: string[];
  /** What the program made of exactly these patterns, once it has answered. */
  current: Preview | null;
  onPatterns: (patterns: PatternValues[]) => void;
  onFallback: (fallback: Fallback) => void;
}) {
  const id = useId();
  const ready = readyPatterns(patterns, hasCategory);
  const refused = new Set(
    current?.layout_problems.map((one) => patternOfProblem(one.field)),
  );

  // Moving or removing a line would otherwise lose the place of somebody using the keyboard.
  const focusNext = useRef<string | null>(null);
  useEffect(() => {
    if (focusNext.current) document.getElementById(focusNext.current)?.focus();
    focusNext.current = null;
  }, [patterns]);
  const change = (next: PatternValues[], focus: string | null = null) => {
    focusNext.current = focus;
    onPatterns(next);
  };

  return (
    <>
      <p className="text-sm">
        The first pattern that matches a row decides its type. Use the
        bank&apos;s fixed words, such as SERVICE CHARGE, and no names of people
        or numbers: they are saved in the layout. Upper and lower case do not
        matter.
      </p>
      {patterns.length > 0 && (
        <ol aria-label="Patterns" className="flex flex-col gap-4">
          {patterns.map((pattern, position) => {
            const number = position + 1;
            const place = ready.indexOf(pattern);
            const use = current?.reading?.patterns[place];
            return (
              <PatternLine
                key={pattern.id}
                id={`${id}-${String(pattern.id)}`}
                number={number}
                isLast={number === patterns.length}
                pattern={pattern}
                hasCategory={hasCategory}
                categories={categories}
                isRefused={place >= 0 && refused.has(place)}
                note={
                  whatPatternNeeds(pattern, hasCategory) ??
                  (use ? whatPatternDoes(use) : "")
                }
                onChange={(next) => {
                  change(
                    patterns.map((one) => (one.id === next.id ? next : one)),
                  );
                }}
                onMove={(by, focus) => {
                  change(withMovedPattern(patterns, pattern.id, by), focus);
                }}
                onRemove={() => {
                  change(
                    patterns.filter((one) => one.id !== pattern.id),
                    `${id}-add`,
                  );
                }}
              />
            );
          })}
        </ol>
      )}
      <div>
        <Button
          id={`${id}-add`}
          type="button"
          variant="outline"
          disabled={patterns.length >= MOST_PATTERNS}
          focusableWhenDisabled
          onClick={() => {
            const next = withNewPattern(patterns);
            change(next, `${id}-${String(next.at(-1)?.id)}-value`);
          }}
        >
          Add a pattern
        </Button>
      </div>
      <div className="grid max-w-reading gap-4 sm:grid-cols-2">
        {(
          [
            ["money_out", "If no pattern matches, money out is"],
            ["money_in", "If no pattern matches, money in is"],
          ] as const
        ).map(([direction, label]) => (
          <Field
            key={direction}
            label={label}
            hint="Shown as assumed on each row."
            error={undefined}
          >
            {(input) => (
              <select
                {...input}
                value={fallback[direction]}
                onChange={(event) => {
                  onFallback({
                    ...fallback,
                    [direction]: event.target.value as TransactionType,
                  });
                }}
              >
                <TypeOptions />
              </select>
            )}
          </Field>
        ))}
      </div>
    </>
  );
}

function TypeOptions() {
  return TYPES.map(([type, name]) => (
    <option key={type} value={type}>
      {name}
    </option>
  ));
}

function PatternLine({
  id,
  number,
  isLast,
  pattern,
  hasCategory,
  categories,
  isRefused,
  note,
  onChange,
  onMove,
  onRemove,
}: {
  id: string;
  number: number;
  isLast: boolean;
  pattern: PatternValues;
  hasCategory: boolean;
  categories: string[];
  isRefused: boolean;
  /** What is missing, or what the pattern does in the file. */
  note: string;
  onChange: (pattern: PatternValues) => void;
  onMove: (by: -1 | 1, focus: string) => void;
  onRemove: () => void;
}) {
  const name = `Pattern ${String(number)}`;
  const isCategory = pattern.field === "bank_category";
  const lost = isCategory && !hasCategory;
  return (
    <li className="rounded-md border p-4">
      <div role="group" aria-label={name} className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-medium">{name}</h3>
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["up", -1, number === 1],
                ["down", 1, isLast],
              ] as const
            ).map(([way, by, atEnd]) => (
              <Button
                key={way}
                id={`${id}-${way}`}
                type="button"
                variant="outline"
                size="sm"
                aria-label={`Move pattern ${String(number)} ${way}`}
                disabled={atEnd}
                focusableWhenDisabled
                onClick={() => {
                  onMove(by, `${id}-${way}`);
                }}
              >
                {way === "up" ? "Up" : "Down"}
              </Button>
            ))}
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label={`Remove pattern ${String(number)}`}
              onClick={onRemove}
            >
              Remove
            </Button>
          </div>
        </div>
        <div className="grid max-w-reading gap-x-4 sm:grid-cols-2">
          <Field label="If" error={undefined}>
            {(input) => (
              <select
                {...input}
                aria-invalid={lost}
                value={pattern.field}
                onChange={(event) => {
                  onChange({
                    ...pattern,
                    field: event.target.value as PatternValues["field"],
                  });
                }}
              >
                <option value="original_description">
                  The text from the bank
                </option>
                <option
                  value="bank_category"
                  disabled={!hasCategory && !isCategory}
                >
                  The category from the bank
                </option>
              </select>
            )}
          </Field>
          <Field label="Comparison" error={undefined}>
            {(input) => (
              <select
                {...input}
                value={pattern.op}
                onChange={(event) => {
                  onChange({
                    ...pattern,
                    op: event.target.value as PatternValues["op"],
                  });
                }}
              >
                <option value="starts_with">starts with</option>
                <option value="eq">is</option>
              </select>
            )}
          </Field>
          <Field
            id={`${id}-value`}
            label="Words"
            error={
              isRefused
                ? "This looks like part of a transaction or an account number. Use only the bank's fixed words."
                : undefined
            }
          >
            {(input) => (
              <input
                {...input}
                list={isCategory ? `${id}-categories` : undefined}
                maxLength={100}
                autoComplete="off"
                value={pattern.value}
                onChange={(event) => {
                  onChange({ ...pattern, value: event.target.value });
                }}
              />
            )}
          </Field>
          <Field label="For" error={undefined}>
            {(input) => (
              <select
                {...input}
                value={pattern.direction}
                onChange={(event) => {
                  onChange({
                    ...pattern,
                    direction: event.target.value as PatternValues["direction"],
                  });
                }}
              >
                <option value="">Money out and money in</option>
                <option value="money_out">Money out only</option>
                <option value="money_in">Money in only</option>
              </select>
            )}
          </Field>
          <Field label="Then the type is" error={undefined}>
            {(input) => (
              <select
                {...input}
                value={pattern.type}
                onChange={(event) => {
                  onChange({
                    ...pattern,
                    type: event.target.value as PatternValues["type"],
                  });
                }}
              >
                {!pattern.type && <option value="">Choose</option>}
                <TypeOptions />
              </select>
            )}
          </Field>
        </div>
        {isCategory && (
          <datalist id={`${id}-categories`}>
            {categories.map((value) => (
              <option key={value} value={value} />
            ))}
          </datalist>
        )}
        <p
          className={
            lost ? "text-sm font-medium text-error" : "min-h-5 text-sm"
          }
        >
          {note}
        </p>
      </div>
    </li>
  );
}
