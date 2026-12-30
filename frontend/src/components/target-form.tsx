import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Checkbox } from "@/components/checkbox";
import { Choice } from "@/components/choice";
import { Section, StillMissing } from "@/components/describe-file";
import { Field } from "@/components/field";
import { SaveBar } from "@/components/save-bar";
import { ColumnList, ReplacementList } from "@/components/target-lists";
import { TargetFile } from "@/components/target-file";
import { Button } from "@/components/ui/button";
import { UnsavedChanges } from "@/components/unsaved-changes";
import { ApiError, type SavedTarget, type TargetDefinition } from "@/lib/api";
import { targetName, useSavedTargets, useSaveTarget } from "@/lib/export";
import { same } from "@/lib/mapping";
import { explain } from "@/lib/problems";
import {
  accountsPerFile,
  amountsOf,
  asksToCheck,
  describedBySteps,
  draftOf,
  freeKey,
  hasCategories,
  hasOtherSteps,
  toSave,
  valuesOf,
  whatIsWrong,
  withAmounts,
  type Amounts,
  type TargetValues,
} from "@/lib/target-form";

const DATE_FORMATS: TargetValues["date_format"][] = [
  "YYYY-MM-DD",
  "MM/DD/YYYY",
  "DD/MM/YYYY",
  "DD.MM.YYYY",
];

interface TargetFormProps {
  /** The one to change, or the original of the copy. */
  target: SavedTarget;
  definition: TargetDefinition;
  targets: SavedTarget[];
  isCopy: boolean;
  onAdded: (saved: SavedTarget) => void;
}

/** Everything that a profile says, with the file that comes out of it. */
export function TargetForm({
  target,
  definition,
  targets,
  isCopy,
  onAdded,
}: TargetFormProps) {
  // What the form is compared with. Not the newest one: a change in another tab can arrive at any
  // time, and must not be overwritten unseen.
  const [old, setOld] = useState({ definition, revision: target.revision });
  const [first] = useState(() => {
    const values = valuesOf(definition);
    return isCopy ? { ...values, program: "" } : values;
  });
  const form = useForm<TargetValues>({ defaultValues: first });
  const { register, control, setValue, getValues, reset, setFocus } = form;
  const values = useWatch({ control }) as TargetValues;
  const [saved, setSaved] = useState(first);
  // The user said that the steps are right for a file like this one.
  const [checkedFor, setCheckedFor] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  // What went wrong, and the name with which it did.
  const [problem, setProblem] = useState<Problem | null>(null);
  // What another tab saved in the meantime, until the user decides.
  const [other, setOther] = useState<SavedTarget | null>(null);
  const status = useRef<HTMLParagraphElement>(null);
  // The copy, once it is saved. Then there is nothing to lose any more.
  const [added, setAdded] = useState<SavedTarget | null>(null);
  const { refetch } = useSavedTargets();
  const { mutateAsync: save, isPending } = useSaveTarget();

  useEffect(() => {
    if (added) onAdded(added);
    // Only once, and after the page was free to go.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [added]);

  const isCsv = definition.format === "csv";
  const name = values.program.trim();
  const key = isCopy ? freeKey(name, definition.format, targets) : target.key;
  const wrong = whatIsWrong(values, old.definition);
  const asks = asksToCheck(values, old.definition, isCopy);
  const isStepsRight = checkedFor === describedBySteps(values);
  const isReminded =
    asks && !isStepsRight && !hasOtherSteps(values, old.definition);
  const isChanged = !same(values, saved) || checkedFor !== null;
  const nameProblem =
    name && !key
      ? "Use letters or digits in the name."
      : problem?.isAboutName && problem.name === name
        ? problem.text
        : undefined;

  function set(changed: Partial<TargetValues>) {
    for (const [field, value] of Object.entries(changed))
      setValue(field as keyof TargetValues, value);
  }

  function start(from: TargetDefinition, revision: number | null) {
    const next = valuesOf(from);
    setOld({ definition: from, revision });
    reset(next);
    setSaved(next);
    setCheckedFor(null);
  }

  function loadOther() {
    if (!other?.definition) return;
    start(other.definition, other.revision);
    setOther(null);
    setProblem(null);
    setMessage("This is the version that was saved in the other tab.");
    // The button that had the focus is gone.
    status.current?.focus();
  }

  async function saveAll() {
    setMessage("");
    setProblem(null);
    setOther(null);
    const fail = (text: string, isAboutName = false) => {
      setProblem({ text, isAboutName, name });
      if (isAboutName) setFocus("program");
    };
    if (!name || !key) {
      fail("Type a name.", true);
      return;
    }
    if (wrong.length > 0) {
      fail("Nothing was saved. The list above says what to correct.");
      return;
    }
    if (!isCopy && !isChanged) {
      fail("Nothing is different yet.");
      return;
    }
    try {
      const answer = await save({
        definition: toSave(values, old.definition, key, isCopy, isStepsRight),
        revision: isCopy ? null : old.revision,
      });
      if (isCopy) {
        setAdded(answer);
        return;
      }
      if (answer.definition) {
        // Whatever was typed in the meantime is kept, and is not saved yet.
        if (same(getValues(), values))
          start(answer.definition, answer.revision);
        else {
          setOld({ definition: answer.definition, revision: answer.revision });
          setSaved(values);
          setCheckedFor(null);
        }
      }
      setMessage(`${targetName(answer)} was saved.`);
    } catch (error) {
      if (error instanceof ApiError && error.code === "OLD_REVISION") {
        const now = (await refetch()).data?.find((one) => one.key === key);
        if (now?.definition) {
          setOld({ definition: now.definition, revision: now.revision });
          setOther(now);
        }
      }
      const about = whyNotTheName(error, name);
      fail(
        about ??
          explain(
            error as Error,
            "This profile",
            "it was changed in another tab. What you see here is kept. Save again to replace the other version, or load that version and lose what you changed here.",
          ),
        about !== null,
      );
    }
  }

  return (
    <form
      noValidate
      aria-label={isCopy ? "New budget program" : targetName(target)}
      className="flex max-w-none flex-col gap-8 rounded-lg border bg-card p-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (!isPending) void saveAll();
      }}
    >
      {isChanged && !added && <UnsavedChanges />}
      <CopiedFrom target={target} isCopy={isCopy} old={old.definition} />
      <div className="grid gap-8 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-8">
          <Section title="Name">
            <Field
              label="Name of the budget program"
              hint={
                key
                  ? `The names of the exported files contain ${key}. This never changes, also if you change the name later.`
                  : "The names of the exported files will contain the first name that you save."
              }
              error={nameProblem}
            >
              {(input) => (
                <input
                  {...input}
                  autoComplete="off"
                  maxLength={60}
                  {...register("program")}
                />
              )}
            </Field>
          </Section>
          {isCsv && (
            <Section title="Columns">
              <p className="text-sm">
                The first line of the file has these names, in this order.{" "}
                {accountsPerFile(values, old.definition) === "many"
                  ? "A file can have several accounts."
                  : "Each file has one account."}
              </p>
              <ColumnList
                columns={values.columns}
                onChange={(columns) => {
                  setValue("columns", columns);
                }}
              />
            </Section>
          )}
          <Section title="How the file is written">
            <div className="grid max-w-reading gap-x-4 sm:grid-cols-2">
              {isCsv && (
                <Field label="Separator" error={undefined}>
                  {(input) => (
                    <select {...input} {...register("delimiter")}>
                      <option value=",">Comma ,</option>
                      <option value=";">Semicolon ;</option>
                      <option value={"\t"}>Tab</option>
                      <option value="|">Vertical bar |</option>
                    </select>
                  )}
                </Field>
              )}
              <Field label="Date format" error={undefined}>
                {(input) => (
                  <select {...input} {...register("date_format")}>
                    {DATE_FORMATS.map((format) => (
                      <option key={format} value={format}>
                        {format}
                      </option>
                    ))}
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
              {isCsv && (
                <Field label="Amounts" error={undefined}>
                  {(input) => (
                    <select
                      {...input}
                      value={amountsOf(values)}
                      onChange={(event) => {
                        set(withAmounts(values, event.target.value as Amounts));
                      }}
                    >
                      <option value="negative">Money out is negative</option>
                      <option value="positive">Money out is positive</option>
                      <option value="two_columns">
                        A column for each direction
                      </option>
                    </select>
                  )}
                </Field>
              )}
            </div>
            {!isCsv && (
              <Checkbox
                label="Write the text from the bank as a note"
                hint="It helps you to find an entry again."
                {...register("note")}
              />
            )}
          </Section>
          {hasCategories(values, old.definition) && (
            <Section title="Categories">
              {isCsv && (
                <Field
                  label="Between the two levels"
                  hint="For example a colon, as in Food:Groceries."
                  error={undefined}
                >
                  {(input) => (
                    <input
                      {...input}
                      autoComplete="off"
                      maxLength={3}
                      {...register("separator")}
                    />
                  )}
                </Field>
              )}
              <ReplacementList
                replacements={values.replace}
                onChange={(replace) => {
                  setValue("replace", replace);
                }}
              />
            </Section>
          )}
          <Section title="What the budget program does">
            {!isCsv && accountsPerFile(values, old.definition) === "many" && (
              <Checkbox
                label="It keeps a transfer between two accounts as one entry"
                hint="Only for two accounts with the same currency. After an import, a change here gives transfers other numbers. If you then import the same days again, the budget program adds them twice."
                {...register("linked")}
              />
            )}
            <fieldset className="flex max-w-reading flex-col gap-3">
              <legend className="mb-3 text-sm font-medium">
                If a file has entries that it already has
              </legend>
              <Choice
                label="It adds them again"
                hint="The page Export warns you not to import the same days twice."
                value="none"
                {...register("duplicates")}
              />
              <Choice
                label="It skips them by their transaction number"
                hint="Only choose this if you have tested it. Otherwise a second import of the same days creates everything twice."
                value="by_number"
                {...register("duplicates")}
              />
              <Choice
                label="It compares the date, the amount or the payee"
                hint="Two purchases that are the same can then become one."
                value="by_content"
                {...register("duplicates")}
              />
            </fieldset>
            <Checkbox
              label="Capitals in the names of accounts do not count"
              hint="Then “Savings” and “savings” are one account in the budget program. This is only about the letters A to Z."
              checked={values.account_names === "any_case_a_to_z"}
              onChange={(event) => {
                setValue(
                  "account_names",
                  event.currentTarget.checked ? "any_case_a_to_z" : "exact",
                );
              }}
            />
          </Section>
          <Section title="Hints for the import">
            <p className="text-sm">
              The page Export shows these texts. The export itself does not
              depend on them.
            </p>
            <Lines
              label="Import steps"
              rows={10}
              hint="One step in each line, in their order."
              input={register("import_steps")}
            />
            <CheckSteps
              isOpen={asks}
              hasOther={hasOtherSteps(values, old.definition)}
              isRight={isStepsRight}
              onChange={(isRight) => {
                setCheckedFor(isRight ? describedBySteps(values) : null);
              }}
            />
            <Lines
              label="Good to know"
              rows={4}
              hint="What can surprise you during the import or later. One in each line."
              input={register("import_notes")}
            />
            <Field
              label="After the file is saved"
              hint="For example how to open it."
              error={undefined}
            >
              {(input) => (
                <input
                  {...input}
                  autoComplete="off"
                  maxLength={300}
                  {...register("saved_file")}
                />
              )}
            </Field>
            {hasCategories(values, old.definition) && (
              <Field
                label="Entries without a category"
                hint="What the budget program does with them."
                error={undefined}
              >
                {(input) => (
                  <input
                    {...input}
                    autoComplete="off"
                    maxLength={300}
                    {...register("without_category")}
                  />
                )}
              </Field>
            )}
          </Section>
        </div>
        <TargetFile
          draft={draftOf(values, old.definition)}
          about={target.key}
          isComplete={wrong.length === 0}
        />
      </div>
      <StillMissing missing={wrong} />
      <SaveBar
        label={isCopy ? "Save as a new budget program" : "Save"}
        counts={
          isReminded ? "The import steps may not fit. Please check them." : ""
        }
        isPending={isPending}
        message={message}
        problem={problem && !problem.isAboutName ? problem.text : ""}
        status={status}
      >
        {other && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="self-start"
            disabled={isPending}
            focusableWhenDisabled
            onClick={loadOther}
          >
            Load the other version
          </Button>
        )}
      </SaveBar>
    </form>
  );
}

interface Problem {
  text: string;
  isAboutName: boolean;
  /** The name that it is about. */
  name: string;
}

/** Says why this name cannot be used, or null if something else went wrong. */
function whyNotTheName(error: unknown, name: string): string | null {
  if (!(error instanceof ApiError)) return null;
  switch (error.code) {
    case "TARGET_NAME_TAKEN":
      return "Another budget program with this format has this name already. Choose another name.";
    case "TARGET_NAME_TAKEN_BY_SWITCHED_OFF":
      return `${name} is already the name of a profile that is switched off. Rename that one or choose another name.`;
    case "TARGET_KEY_TAKEN":
      return "A budget program with a name like this was added in another tab. Save again, or choose another name.";
    default:
      return error.fields.some((field) => field.endsWith(".program"))
        ? "The name has a character that nobody can see. Type it again."
        : null;
  }
}

function CopiedFrom({
  target,
  isCopy,
  old,
}: {
  target: SavedTarget;
  isCopy: boolean;
  old: TargetDefinition;
}) {
  if (isCopy)
    return (
      <p>
        This starts with the settings of <strong>{targetName(target)}</strong>,
        which stays as it is.
      </p>
    );
  if (!old.copied_from) return null;
  return (
    <p>
      Copied from{" "}
      <strong>
        {targetName({ program: old.copied_from, format: old.format })}
      </strong>
      . What you did not change comes from there.
    </p>
  );
}

function Lines({
  label,
  hint,
  rows,
  input: registered,
}: {
  label: string;
  hint: string;
  rows: number;
  input: React.ComponentProps<"textarea">;
}) {
  return (
    <Field label={label} hint={hint} error={undefined}>
      {({ className, ...input }) => (
        <textarea
          {...input}
          rows={rows}
          className={className.replace("h-11", "min-h-11 py-2")}
          {...registered}
        />
      )}
    </Field>
  );
}

/** Asks whether the steps are still right. It does not keep anybody from saving. */
function CheckSteps({
  isOpen,
  hasOther,
  isRight,
  onChange,
}: {
  isOpen: boolean;
  hasOther: boolean;
  isRight: boolean;
  onChange: (isRight: boolean) => void;
}) {
  if (!isOpen) return null;
  return (
    <div className="max-w-reading rounded-md border border-primary p-3">
      {hasOther ? (
        <p className="text-sm">
          You changed the steps. After you save them, this page does not remind
          you any more.
        </p>
      ) : (
        <Checkbox
          label="These steps are right"
          hint="They may still describe the original, or the file as it was before a change. This page reminds you until you change the steps or tick this, and save."
          checked={isRight}
          onChange={(event) => {
            onChange(event.currentTarget.checked);
          }}
        />
      )}
    </div>
  );
}
