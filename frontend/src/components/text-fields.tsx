import { useFormContext, useWatch } from "react-hook-form";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { useAccounts } from "@/lib/accounts";
import type { NameWithoutPayee, NewText, PayeeText, Trial } from "@/lib/api";
import {
  banksOf,
  isShortStart,
  outrankedBy,
  type OutrankedText,
  simpleText,
  usePayees,
  useTrial,
  whyTooShort,
} from "@/lib/payees";
import { count } from "@/lib/session";

/** What the inputs contain. The bank is "all", a simplified name after "bank:", or not chosen. */
export interface TextValues {
  match: NewText["match"];
  text: string;
  bank: string;
}

export const NO_TEXT: TextValues = { match: "exact", text: "", bank: "" };

export function valuesOf({ match, text, institution }: PayeeText): TextValues {
  const bank = institution === null ? "all" : `bank:${simpleText(institution)}`;
  return { match, text, bank };
}

/** Longer texts cannot be saved. */
const LONGEST_TEXT = 200;

/**
 * Fills in a name from the open files. The bank is chosen only if there is no doubt: never "all
 * banks", also if the only account has no bank name.
 */
export function valuesOfName(found: NameWithoutPayee): TextValues {
  const [bank, ...others] = found.institutions;
  const isTooLong = Array.from(found.name).length > LONGEST_TEXT;
  return {
    match: isTooLong ? "prefix" : "exact",
    text: Array.from(found.name).slice(0, LONGEST_TEXT).join(""),
    bank: bank && others.length === 0 ? `bank:${simpleText(bank)}` : "",
  };
}

/** Returns the text as the program expects it. The bank must be chosen. */
export function textOf({ match, text, bank }: TextValues): NewText {
  return {
    match,
    text: text.trim(),
    institution: bank === "all" ? null : bank.slice("bank:".length),
  };
}

interface TextFieldsProps {
  /** Whether the text can stay empty. Then no bank is needed either. */
  optional?: boolean;
  payeeId?: string;
  /** The saved text that this one replaces. */
  replaced?: PayeeText;
  /** The name in the open files that the text is for. */
  found?: NameWithoutPayee;
  /** The open rows that the user corrects. Then only the others are counted and listed. */
  rowIds?: string[];
}

/**
 * The inputs for an identifying text, inside a form whose values contain TextValues. They show
 * what the text would do to the open rows before it is saved.
 */
export function TextFields({
  optional = false,
  payeeId,
  replaced,
  found,
  rowIds = [],
}: TextFieldsProps) {
  const {
    register,
    control,
    getValues,
    setValue,
    setFocus,
    formState: { errors, isSubmitted },
  } = useFormContext<TextValues>();
  const [match, text, bank] = useWatch({
    control,
    name: ["match", "text", "bank"],
  });
  const { data: accounts } = useAccounts();
  const { data: payees = [] } = usePayees();
  const banks = banksOf(accounts ?? []);
  // The bank that is filled in is always possible, also if no account uses it any more.
  for (const bank of [replaced?.institution, ...(found?.institutions ?? [])]) {
    const simple = simpleText(bank ?? "");
    if (simple !== "" && !banks.has(simple)) banks.set(simple, bank ?? "");
  }

  const isUsable = whyNotUsable(match, text) === null;
  const { trial, isError } = useTrial(
    isUsable && bank !== ""
      ? {
          ...textOf({ match, text, bank }),
          ...(payeeId !== undefined && { payee_id: payeeId }),
          ...(replaced && { alias_id: replaced.id }),
          row_ids: rowIds,
        }
      : null,
  );

  const isShort = isShortStart({ match, text, institution: null });
  const outranked = outrankedBy(textOf({ match, text, bank }), payeeId, payees);

  return (
    <>
      <Field
        label={optional ? "Text (optional)" : "Text"}
        hint='The name in your bank files, as the Start page shows it after "Cleaned up". Capitals and extra spaces do not matter.'
        error={errors.text?.message}
      >
        {(input) => (
          <input
            {...input}
            type="text"
            autoComplete="off"
            spellCheck={false}
            maxLength={LONGEST_TEXT}
            {...register("text", {
              validate: (value) =>
                (optional && value.trim() === "") ||
                (whyNotUsable(getValues("match"), value) ?? true),
              deps: ["bank"],
            })}
          />
        )}
      </Field>
      <Field
        label="Compare"
        hint='The start is useful if the bank adds changing numbers or cuts names short. With 2 to 4 characters, it must be a whole word. "Contains" finds whole words anywhere in a name. It is the last resort.'
        error={undefined}
      >
        {(input) => (
          <select {...input} {...register("match", { deps: ["text"] })}>
            <option value="exact">The whole name</option>
            <option value="prefix">The start of the name</option>
            <option value="contains">Contains</option>
          </select>
        )}
      </Field>
      <Field
        label="Bank"
        hint="Banks write the same store differently, so a text is usually for one bank."
        error={errors.bank?.message}
      >
        {(input) => (
          <select
            {...input}
            {...register("bank", {
              validate: (value) =>
                value !== "" ||
                (optional && getValues("text").trim() === "") ||
                "Choose the bank, or all banks.",
            })}
          >
            <option value="">Choose</option>
            <option value="all">All banks</option>
            {[...banks].map(([simple, name]) => (
              <option key={simple} value={`bank:${simple}`}>
                {name}
              </option>
            ))}
          </select>
        )}
      </Field>
      {found && valuesOfName(found).bank === "" && (
        <p className="text-sm break-words">
          This name comes from{" "}
          {found.institutions
            .map((one) => one ?? "an account without a bank name")
            .join(", ")}
          .
        </p>
      )}
      {accounts && banks.size === 0 && (
        <p className="text-sm">
          None of your accounts has a bank name, so only &quot;All banks&quot;
          is possible.{" "}
          <a href="#/accounts" className="font-medium text-primary underline">
            Go to your accounts
          </a>{" "}
          to add one.
        </p>
      )}
      <div role="status" className="flex flex-col items-start gap-2 text-sm">
        {isShort && <p>Short texts match whole words only.</p>}
        {match === "contains" && isUsable && (
          <p>
            &quot;Contains&quot; matches whole words only. A whole name, a start
            and what the bank marks as cash come first. With an
            &quot;always&quot; choice, every new name with this text is ready
            without review.
          </p>
        )}
        {outranked.length > 0 && (
          <Outranked start={simpleText(text)} texts={outranked} />
        )}
        {isUsable && bank === "" && (
          <p>Choose the bank to see which open rows fit.</p>
        )}
        {isError && (
          <p>The open rows cannot be checked. You can still save the text.</p>
        )}
        {trial && <TrialResult trial={trial} chosen={rowIds.length} />}
        {trial?.shared_start && (
          <>
            <p className="max-w-full break-words">
              {count(trial.shared_start.other_names, "other name")} without a
              payee {trial.shared_start.other_names === 1 ? "starts" : "start"}{" "}
              with &quot;{trial.shared_start.text}&quot;.
            </p>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                const options = { shouldValidate: isSubmitted };
                setValue("match", "prefix", options);
                setValue("text", trial.shared_start?.text ?? text, options);
                setFocus("text"); // this button disappears
              }}
            >
              Use this start for all of them
            </Button>
          </>
        )}
      </div>
    </>
  );
}

/** Says why a text cannot be saved, or null if it can. */
function whyNotUsable(match: NewText["match"], text: string): string | null {
  if (simpleText(text) === "") return "Enter a text.";
  return whyTooShort({ match, text });
}

/** More are only counted, so that the note stays short. */
const OUTRANKED_SHOWN = 5;

/** Only a note: both texts can be right, and the user can save them all the same. */
function Outranked({
  start,
  texts,
}: {
  start: string;
  texts: OutrankedText[];
}) {
  const more = texts.length - OUTRANKED_SHOWN;
  const [only] = texts.length === 1 ? texts : [];
  if (only)
    return (
      <p className="max-w-full font-medium break-words">
        At this bank, &quot;{start}&quot; would also win over &quot;{only.text}
        &quot;, which belongs to {only.payee}.{" "}
        {only.canBeKept
          ? `To keep both, save "${only.text}" for this bank too.`
          : "For this bank, only one payee can have it."}
      </p>
    );
  return (
    <div className="max-w-full font-medium break-words">
      <p>
        At this bank, &quot;{start}&quot; would also win over these texts for
        all banks. To keep them, save them for this bank too:
      </p>
      <ul aria-label="Texts that it wins over" className="pl-5">
        {texts.slice(0, OUTRANKED_SHOWN).map((one) => (
          <li key={one.id} className="list-disc">
            &quot;{one.text}&quot;, which belongs to {one.payee}
            {!one.canBeKept && ". For this bank, only one payee can have it."}
          </li>
        ))}
        {more > 0 && (
          <li className="list-disc">and {count(more, "more text")}</li>
        )}
      </ul>
    </div>
  );
}

function TrialResult({
  trial,
  chosen,
}: {
  trial: Trial;
  /** How many rows the user corrects. They are not in the counts and the list. */
  chosen: number;
}) {
  const { fits, decides, names, names_not_shown, takes_from } = trial;
  const { stays_cash, goes_to_review } = trial;
  const others = fits - decides - stays_cash - goes_to_review;
  const row = chosen > 0 ? "other open row" : "open row";
  return (
    <>
      {trial.chosen_not_recognized > 0 && (
        <p className="font-medium">
          {chosen === 1
            ? "The row above would not be recognized by this text."
            : `${trial.chosen_not_recognized.toLocaleString("en")} of the ${chosen.toLocaleString("en")} rows above would not be recognized by this text.`}
        </p>
      )}
      {fits === 0 ? (
        <p>This text fits no {row}.</p>
      ) : (
        <>
          <p>
            {count(fits, row)} {fits === 1 ? "fits" : "fit"}.
            {others > 0 &&
              others < fits - decides &&
              ` Another text fits ${others.toLocaleString("en")} of them as well or better.`}
            {others > 0 &&
              others === fits - decides &&
              ` ${decides === 0 ? "None" : decides.toLocaleString("en")} of them would get this payee by this text, because another text fits the others as well or better.`}
          </p>
          {stays_cash > 0 && (
            <p>
              {count(stays_cash, "row")} {stays_cash === 1 ? "stays" : "stay"}{" "}
              cash, because the bank marks {stays_cash === 1 ? "it" : "them"} as
              cash.
            </p>
          )}
          {goes_to_review > 0 && (
            <p className="font-medium">
              {count(goes_to_review, "row")}{" "}
              {goes_to_review === 1 ? "goes" : "go"} to review, because a text
              of another payee fits equally well.
            </p>
          )}
          {names_not_shown > 0 && (
            <p>
              They have{" "}
              {count(names.length + names_not_shown, "different name")}. The{" "}
              {names.length.toLocaleString("en")} most frequent are:
            </p>
          )}
          <ul
            aria-label="Names that fit"
            className="max-h-48 max-w-full overflow-y-auto pl-5 break-words"
          >
            {names.map((one) => (
              <li key={one.name} className="list-disc">
                {one.name} ({count(one.rows, "row")})
                {one.payees.length > 0 && (
                  <strong className="font-medium">
                    {" "}
                    already belongs to {one.payees.join(" or ")}
                  </strong>
                )}
              </li>
            ))}
            {names_not_shown > 0 && (
              <li className="list-disc">
                and {count(names_not_shown, "more name")}
              </li>
            )}
          </ul>
        </>
      )}
      {takes_from.map((one) => (
        <p key={one.payee_id} className="max-w-full font-medium break-words">
          {goes_to_review === 0
            ? `It takes ${count(one.rows, "row")} from ${one.payee_name}.`
            : // Some of them do not get this payee either.
              `${count(one.rows, "row")} no longer ${one.rows === 1 ? "belongs" : "belong"} to ${one.payee_name}.`}
        </p>
      ))}
      {trial.files_not_counted > 0 && (
        <p>
          {count(trial.files_not_counted, "open file")} not counted, because the
          account or the bank layout is missing.
        </p>
      )}
    </>
  );
}
