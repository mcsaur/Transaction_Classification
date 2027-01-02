import { useEffect, useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { useForm, useWatch } from "react-hook-form";

import {
  CategoriesByKind,
  CategoryOptions,
} from "@/components/category-options";
import { ChangedRows } from "@/components/changed-rows";
import { Field } from "@/components/field";
import { Form } from "@/components/form";
import { LookUp } from "@/components/look-up";
import { NewCategory, NO_CATEGORIES } from "@/components/new-category";
import { OtherSideField } from "@/components/other-side-field";
import { PurposeFields } from "@/components/purpose-fields";
import { EarlierPurchases } from "@/components/earlier-purchases";
import {
  RememberFields,
  type RememberValues,
} from "@/components/remember-fields";
import { textOf, valuesOfName } from "@/components/text-fields";
import { Button } from "@/components/ui/button";
import { useAccounts } from "@/lib/accounts";
import { ApiError, type Decision, type Payee, type ReviewRow } from "@/lib/api";
import { useCategories } from "@/lib/categories";
import {
  archivedMatchOf,
  asDecision,
  categoriesOfPayee,
  categoryOf,
  describeTypes,
  endsTransfer,
  KEEP,
  kindToStartWith,
  lacksPayee,
  OTHER,
  payeeNamed,
  payeeOf,
  startValues,
  stillPossible,
  suggestedPayee,
  typeOf,
  typesWith,
  whatBankSays,
  whatChanged,
  type CorrectionValues,
  refundOf,
} from "@/lib/correction";
import {
  asOtherSide,
  ELSEWHERE,
  isAskedAgain,
  mayBeAsked,
  questionFor,
  warningFor,
  type OtherSideValues,
} from "@/lib/other-side";
import { usePayeeDefaults } from "@/lib/payee-defaults";
import { asksEachTime, usePayees, whyNoText } from "@/lib/payees";
import {
  answerOf,
  answersFor,
  isMissing,
  valuesFor,
  type Purpose,
} from "@/lib/purpose";
import {
  choiceToReplace,
  describeLayoutTypes,
  describeReplaced,
  firstKind,
  isOnlyDefault,
  layoutAsks,
  layoutKind,
  isRecognized,
  nameToRecognize,
  ownerOf,
  whatWasRemembered,
  type ChoiceOwner,
  whyNotOneText,
  whyNotTogether,
} from "@/lib/remember";
import {
  canBeCorrected,
  isOnePair,
  isPaired,
  describeArchived,
  MOST_ROWS,
  showSigned,
  useDecide,
  useLoadRowsAgain,
  useRows,
  whatNowWithRows,
  whatWentBack,
  whyNoPurchases,
  whyNotDecided,
  withParent,
} from "@/lib/review";
import { count } from "@/lib/session";
import { TYPE_NAMES, type TransactionType } from "@/lib/transaction-types";
import { describeNewType, NOT_SAVED, useTriedPayee } from "@/lib/try-payee";
import { NOT_REMEMBERED } from "@/lib/transfers";

/** The other rows are only counted, so that the form stays short. */
const ROWS_LISTED = 5;

type FormValues = CorrectionValues & RememberValues & OtherSideValues;

interface CorrectFormProps {
  /** The rows as the user saw them. Keep the same ones while the form is open. */
  rows: ReviewRow[];
  revision: number;
  /** Where the row is among those that need a review. */
  position: { number: number; all: number } | null;
  /** Whether "Save and next" is offered. */
  hasNext: boolean;
  /** Whether the user wants a new payee for these rows. */
  isNewPayee?: boolean;
  /** Gets what was done, in words. */
  onSaved: (what: string, isNext: boolean) => Promise<void>;
  onCancel: () => void;
}

/** Chooses payee, category and type for one or several rows, and confirms them. */
export function CorrectForm({
  rows: before,
  revision: revisionBefore,
  position,
  hasNext,
  isNewPayee: startsNew = false,
  onSaved,
  onCancel,
}: CorrectFormProps) {
  // Another tab can change the rows. What the user entered stays.
  const { data } = useRows({
    row_ids: before.map((row) => row.id),
    limit: MOST_ROWS,
  });
  const rows = (data?.rows ?? before).filter(canBeCorrected);
  const gone = before.length - rows.length;
  // Of the rows that the form shows, not of a newer list.
  const revision = data?.revision ?? revisionBefore;
  const { data: payees = [] } = usePayees();
  const { data: categories = [] } = useCategories();
  const decide = useDecide();
  const typeText = useId();
  const categoryInput = useId();
  const loadRowsAgain = useLoadRowsAgain();
  // The rows as the user last saw them, from the first new category on: it loads them again.
  const [seen, setSeen] = useState<ReviewRow[] | null>(null);
  const changes = seen ? whatChanged(seen, rows) : [];
  const mustLook =
    rows.length > 0 &&
    (changes.length > 0 ||
      (seen?.some((old) => !rows.some((row) => row.id === old.id)) ?? false));
  const seenButton = useRef<HTMLButtonElement>(null);
  // As soon as the user chooses a category, another payee does not change it.
  const [isCategoryChosen, setIsCategoryChosen] = useState(false);
  const [lastAnswer, setLastAnswer] = useState<Purpose | null>(null);

  // Why the "always" choice was refused, and which button was used.
  const [refused, setRefused] = useState<{
    rowIds: string[];
    isNext: boolean;
  } | null>(null);
  const { data: accounts = [] } = useAccounts();
  const { data: defaults = [] } = usePayeeDefaults();

  const form = useForm<FormValues>({
    defaultValues: {
      ...firstValues(before, startsNew, payees),
      remember: "just",
      kind: firstKind(before),
      ask_each_time: asksEachTime(firstKind(before), layoutAsks(before)),
      only_this_account: false,
      match: "exact",
      text: "",
      bank: "",
      other_side: "",
    },
  });
  const {
    control,
    formState,
    register,
    clearErrors,
    getValues,
    setError,
    setFocus,
    setValue,
  } = form;
  const { errors } = formState;
  const entered = useWatch({ control }) as FormValues;
  const values = { ...entered, ...stillPossible(entered, rows) };
  const possible = startValues(rows);
  // What the user confirmed before stays with another payee.
  const isDecided = rows.every((row) => row.decision);
  const toTry = isDecided
    ? null
    : values.payee === OTHER
      ? NOT_SAVED
      : (payees.find((one) => one.id === values.payee) ?? null);
  const { tried, isError: isNotTried } = useTriedPayee(rows, toTry, revision);
  // The type can depend on the payee. Everything else about the rows stays as it is.
  const typed = tried?.rows ?? rows;
  const result = typesWith(typed, values, categories);
  const problem = result && "problem" in result ? result : null;
  const saved = values.payee === OTHER ? payeeNamed(values.name, payees) : null;
  const ofPayee = categoriesOfPayee(values.payee, rows, payees, categories);
  const [only] = rows.length === 1 ? rows : [];
  const archived = archivedMatchOf(rows);

  const filledIn = tried?.category ?? "";
  const isTried = toTry !== null;
  useEffect(() => {
    if (!isTried || isCategoryChosen) return;
    setValue("category", filledIn);
    if (filledIn) clearErrors("category");
  }, [
    isTried,
    values.payee,
    filledIn,
    isCategoryChosen,
    setValue,
    clearErrors,
  ]);
  const whatWasFilledIn = [
    isNotTried &&
      !isCategoryChosen &&
      "The program could not find out which category fits this payee. Choose one.",
    !isCategoryChosen && tried?.why,
    values.type === KEEP && describeNewType(rows, typed),
  ].filter(Boolean);

  const mayBeRefund = [KEEP, "refund"].includes(values.type);
  const isAsShown = values.payee === KEEP && mayBeRefund;
  // Only offered: the bank does not say that these rows are refunds.
  const refund =
    mayBeRefund && values.category === ""
      ? values.payee === KEEP
        ? refundOf(rows)
        : (tried?.refund ?? null)
      : null;

  // Of another amount, so the program suggests nothing. The user can choose one of them.
  const purchases = isAsShown ? (only?.earlier_purchases ?? []) : [];

  function chooseCategory(id: string) {
    setValue("category", id);
    setIsCategoryChosen(true);
    clearErrors("category");
    setFocus("category"); // the button can disappear, and here the user sees what changed
  }

  // One choice cannot be for money out and money in, and a transfer needs none.
  const isPair = isOnePair(rows);
  const isAlways = values.remember === "always" && !isPair;
  const owner = ownerOf(rows, values, payees);
  const types = result && "types" in result ? result.types : [];
  const question = questionFor(
    typed,
    values,
    types,
    categories,
    payees,
    accounts,
  );
  const whyNotSaid =
    question && "problem" in question ? question.problem : null;
  const isAsked = question !== null && !whyNotSaid;
  const warning = isAsked && warningFor(values.other_side, rows, accounts);
  // It names the other account instead, but a choice is always for a payee.
  const needsNoPayee =
    isAsked && !isAlways && !["", ELSEWHERE].includes(values.other_side);
  const whyNotAlways =
    whyNotTogether(rows, values, types) ??
    (owner.saved && !owner.saved.is_active
      ? `${owner.name} is switched off, so the program does not recognize it.`
      : null) ??
    whyNotOneText(withoutText(owner), accounts);
  const needsText = withoutText(owner).length > 0;
  const newType = typeToSend(types, typesWith(rows, values, categories));
  const isDefault = isOnlyDefault(owner, values.ask_each_time);
  const accountIds = new Set(rows.map((row) => row.account_id));
  const [accountId = null] = accountIds.size === 1 ? accountIds : [];
  const onlyAccount = values.only_this_account ? accountId : null;
  const replaced = choiceToReplace(defaults, owner, rows[0], onlyAccount);
  const [firstType] = types;

  const isNewPayee = values.payee === OTHER && isAlways;
  const newKind = isNewPayee && values.ask_each_time ? values.kind : null;
  const answers = answersFor(rows, owner, newKind);
  const answer = answerOf(
    answers,
    typed,
    values,
    types,
    categories,
    lastAnswer,
  );
  const noPurchases = isAsShown && only ? whyNoPurchases(only) : null;

  function answerWith(purpose: Purpose) {
    const chosen = answers.find((one) => one.purpose === purpose);
    if (!chosen) return;
    const { type, category } = valuesFor(chosen, rows, values, categories);
    setLastAnswer(purpose);
    setValue("type", type);
    setValue("category", category);
    setIsCategoryChosen(true);
    clearErrors(["type", "category"]);
  }

  /** The rows that this payee does not recognize yet. Only they need a text. */
  function withoutText(owner: ChoiceOwner) {
    return rows.filter((row) => !isRecognized(row, owner, values.kind));
  }

  /** Another payee has other categories, so an old suggestion does not stay. */
  function suggestFor(payee: string) {
    if (isCategoryChosen || isDecided) return;
    clearErrors("category");
    setValue("category", payee === KEEP ? possible.category : "");
  }

  /** Fills in the text once. What the user changed stays, also after "just these". */
  function fillInText(payee = values.payee) {
    const unknown = withoutText(ownerOf(rows, { ...values, payee }, payees));
    // If none needs a text now, another kind of payee can still need one.
    const missing = unknown.length > 0 ? unknown : rows;
    if (getValues("text") !== "" || whyNotOneText(missing, accounts)) return;
    const { found, isStart } = nameToRecognize(missing, accounts);
    const start = valuesOfName(found);
    setValue("match", isStart ? "prefix" : start.match);
    setValue("text", start.text);
    setValue("bank", start.bank);
  }

  /** The correction, with what the user says about the other side. */
  function asCorrection(entered: FormValues): Decision | null {
    const decision = asDecision(rows, stillPossible(entered, rows));
    // The program knows only the type from before, so it has to be said.
    if (decision && newType?.type) decision.type = newType.type;
    if (!isAsked) return decision;
    return {
      row_ids: rows.map((row) => row.id),
      action: "correct",
      ...decision,
      other_side: asOtherSide(entered.other_side),
    };
  }

  function asChoice(entered: FormValues): Decision {
    return {
      row_ids: rows.map((row) => row.id),
      action: "correct",
      ...asCorrection(entered),
      remember: {
        kind: owner.saved ? null : entered.kind,
        ask_each_time: owner.saved ? null : entered.ask_each_time,
        text: needsText ? textOf(entered) : null,
        only_this_account: onlyAccount !== null,
      },
    };
  }

  /** Shows what is wrong with the choice, where the user can change it. */
  function showRefusal(error: ApiError, entered: FormValues, isNext: boolean) {
    const text = whyNoText(error, textOf(entered), payees);
    if (text) setError("text", { message: text }, { shouldFocus: true });
    const message = text ? null : CHOICE_REFUSED[error.code];
    if (message) setError("root", { message });
    if (!text && !message) return false;
    setRefused({ rowIds: error.rowIds, isNext });
    return true;
  }

  /** The same correction without the choice. */
  async function saveJust(isNext: boolean) {
    // At once, so that the inputs of the choice are not checked any more.
    flushSync(() => {
      setValue("remember", "just");
    });
    await form.handleSubmit((values) => save(values, isNext))();
  }

  async function save(entered: FormValues, isNext: boolean) {
    setRefused(null);
    if (mustLook) {
      setError("root", {
        message:
          'Something changed in the meantime. Look at the changes above, and press "I\'ve looked at it" first.',
      });
      seenButton.current?.focus();
      return;
    }
    const isChoice = entered.remember === "always" && !isPair;
    // Rows that are right as they are only need to be confirmed.
    const decision =
      (isChoice ? asChoice(entered) : null) ??
      asCorrection(entered) ??
      (rows.every((row) => row.can_be_confirmed)
        ? { row_ids: rows.map((row) => row.id), action: "confirm" as const }
        : null);
    if (rows.length === 0) return;
    if (newType && !newType.type) {
      setError("root", {
        message:
          "With this payee, these rows get different types. Choose one type for all of them, or correct them separately.",
      });
      return;
    }
    if (!decision) {
      setError("root", {
        message: "Nothing is different yet. Change something, or cancel.",
      });
      return;
    }
    try {
      const done = await decide.mutateAsync({ decision, revision });
      const what =
        decision.action === "confirm" ? "confirmed" : "corrected and confirmed";
      const decided = `${count(done.rows, "row")} ${what}.`;
      const remembered = isChoice
        ? ` ${whatWasRemembered(owner.name, isDefault, done.became_ready)}`
        : "";
      await onSaved(
        decided + remembered + whatWentBack(done.refunds_back),
        isNext,
      );
    } catch (error) {
      if (
        isChoice &&
        error instanceof ApiError &&
        showRefusal(error, entered, isNext)
      )
        return;
      const isOld = error instanceof ApiError && error.code === "OLD_REVISION";
      setError("root", {
        message: isOld
          ? whatNowWithRows(await loadRowsAgain())
          : whyNotDecided(error, "form"),
      });
    }
  }

  // Only one row or one transfer can have a next one.
  const thisRow = before.length === 1 ? "this row" : "both rows";

  return (
    <Form
      title={
        before.length === 1
          ? `Correct ${before[0]?.original_text ?? ""}`
          : isOnePair(before)
            ? "Correct both sides of a transfer"
            : `Correct ${count(before.length, "row")}`
      }
      form={form}
      first="payee"
      submit="Confirm"
      onSave={(values) => save(values, false)}
      other={
        hasNext
          ? {
              name: "Save and next",
              hint: `Confirms ${thisRow} and opens the next one that needs you.`,
              onSave: (values) => save(values, true),
            }
          : null
      }
      onCancel={onCancel}
    >
      {position && (
        <p className="text-sm text-muted-foreground">
          Row {position.number.toLocaleString("en")} of{" "}
          {position.all.toLocaleString("en")} that need review
        </p>
      )}
      <ul className="flex flex-col gap-1 text-sm">
        {rows.slice(0, ROWS_LISTED).map((row) => (
          <li key={row.id} className="flex justify-between gap-4">
            <span className="min-w-0 break-words">
              {row.date} {row.original_text}
            </span>
            <span className="whitespace-nowrap tabular-nums">
              {showSigned(row)}
            </span>
          </li>
        ))}
        {rows.length > ROWS_LISTED && (
          <li>and {count(rows.length - ROWS_LISTED, "more row")}</li>
        )}
      </ul>
      {gone > 0 && (
        <p role="alert" className="text-sm font-medium">
          {rows.length === 0
            ? "None of these rows can be corrected any more. They were closed or left out in another tab."
            : `${count(gone, "row")} cannot be corrected any more, because of a change in another tab. The others can.`}
        </p>
      )}
      {mustLook && (
        <ChangedRows
          isSeveral={before.length !== 1}
          changes={changes}
          button={seenButton}
          onSeen={() => {
            setSeen(rows);
            clearErrors("root");
            setFocus("payee"); // this button disappears
          }}
        />
      )}
      <Field label="Payee" error={errors.payee?.message}>
        {(input) => (
          <select
            {...input}
            value={values.payee}
            {...register("payee", {
              // The value of now: right after a change, `values` is still the one before.
              validate: (payee) => {
                if (payee === "" && needsNoPayee) return true;
                if (payee === "" || (payee === KEEP && possible.payee !== KEEP))
                  return "Choose a payee.";
                const now = { ...getValues(), payee };
                if (lacksPayee(rows, payee, typesWith(rows, now, categories)))
                  return "Choose a payee. Only a transfer between your accounts needs none.";
                return (
                  [KEEP, OTHER].includes(payee) ||
                  payees.some((one) => one.id === payee) ||
                  "This payee was deleted. Choose another one."
                );
              },
              onChange: (event: React.ChangeEvent<HTMLSelectElement>) => {
                suggestFor(event.target.value);
                if (isAlways) fillInText(event.target.value);
              },
            })}
          >
            <KeepOption
              isPossible={possible.payee === KEEP}
              isChosen={values.payee !== ""}
              shown={only && payeeOf(only)?.name}
              label={
                rows.every((row) => isPaired(row) && !payeeOf(row))
                  ? NO_PAYEE
                  : undefined
              }
              withoutChoice={needsNoPayee ? NO_PAYEE : undefined}
            />
            <Deleted id={values.payee} known={[KEEP, OTHER, ...payees]} />
            <option value={OTHER}>
              {isAlways ? "A new payee" : "Another name, only for this"}
            </option>
            {payees.map((one) => (
              <option key={one.id} value={one.id}>
                {one.name}
                {!one.is_active && " (switched off)"}
              </option>
            ))}
          </select>
        )}
      </Field>
      {values.payee === OTHER && (
        <div className="flex flex-col items-start gap-2">
          <div className="w-full">
            <Field
              label="Name"
              hint={
                isAlways
                  ? "This name is saved as a new payee."
                  : "This name is not saved, so next month the program does not know it."
              }
              error={errors.name?.message}
            >
              {(input) => (
                <input
                  {...input}
                  {...register("name", {
                    validate: (name) => {
                      if (name.trim() === "") return "Enter a name.";
                      return (
                        !payeeNamed(name, payees) ||
                        "This is one of your payees. Use it, or enter another name."
                      );
                    },
                  })}
                  autoComplete="off"
                  maxLength={80}
                />
              )}
            </Field>
          </div>
          <p role="status" className="text-sm">
            {saved &&
              (saved.is_active
                ? `${saved.name} is one of your payees.`
                : `${saved.name} is one of your payees, but it is switched off. You can use it here; it stays switched off.`)}
          </p>
          {saved && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setValue("payee", saved.id);
                clearErrors(["payee", "name"]);
                suggestFor(saved.id);
                if (isAlways) fillInText(saved.id);
                setFocus("payee"); // this button disappears
              }}
            >
              Use {saved.name}
            </Button>
          )}
        </div>
      )}
      <div className="flex flex-wrap gap-2 empty:hidden">
        <LookUp
          rows={rows}
          payees={payees}
          name={rows[0]?.cleaned_text ?? ""}
        />
      </div>
      {answers.length > 0 && (
        <PurposeFields
          answers={answers}
          chosen={answer?.purpose ?? null}
          isSeveral={rows.length !== 1}
          isMissing={
            answer !== null &&
            values.category === "" &&
            isMissing(answer, categories)
          }
          onAnswer={answerWith}
        />
      )}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
        <div className="min-w-0 grow">
          <Field
            id={categoryInput}
            label="Category"
            hint={categories.length === 0 ? NO_CATEGORIES : whatBankSays(rows)}
            note={
              archived &&
              values.category === "" &&
              // For a saved payee, the line below the fields says it.
              (values.payee === OTHER ||
                (["", KEEP].includes(values.payee) &&
                  rows.every((row) => row.category.candidates.length === 0)))
                ? describeArchived(archived)
                : undefined
            }
            error={errors.category?.message}
          >
            {(input) => (
              <select
                {...input}
                value={values.category}
                {...register("category", {
                  validate: (category) => {
                    if (
                      category === "" ||
                      (category === KEEP && possible.category !== KEEP)
                    )
                      return "Choose a category.";
                    return (
                      category === KEEP ||
                      categories.some(
                        (one) => one.id === category && one.is_active,
                      ) ||
                      "This category was deleted or archived. Choose another one."
                    );
                  },
                  onChange: () => {
                    setIsCategoryChosen(true);
                  },
                })}
              >
                <KeepOption
                  isPossible={possible.category === KEEP}
                  isChosen={values.category !== ""}
                  shown={only && shownCategory(only)}
                />
                <Deleted
                  id={values.category}
                  known={[KEEP, ...categories.filter((one) => one.is_active)]}
                />
                <CategoryOptions
                  label="Possible categories of this payee"
                  some={ofPayee}
                  all={categories}
                />
                <CategoriesByKind all={categories} without={ofPayee} />
              </select>
            )}
          </Field>
        </div>
        <div className="flex shrink-0 flex-col sm:mt-6.5">
          <NewCategory
            kind={kindToStartWith(typed, values.type)}
            note={`The category is saved right away, even if you do not confirm ${rows.length === 1 ? "the row" : "the rows"}. "Undo" does not remove it.`}
            inputId={categoryInput}
            onOpen={() => {
              if (!mustLook) setSeen(rows);
            }}
            load={loadRowsAgain}
            onChosen={({ id }) => {
              chooseCategory(id);
            }}
          />
        </div>
      </div>
      <p role="status" className="text-sm break-words empty:hidden">
        {whatWasFilledIn.join(" ")}
      </p>
      {refund && (
        <div className="flex flex-col items-start gap-2 text-sm">
          {refund.why && <p>{refund.why}</p>}
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              chooseCategory(refund.category.id);
            }}
          >
            Refund to {withParent(refund.category)}
          </Button>
        </div>
      )}
      {noPurchases && <p className="text-sm">{noPurchases}</p>}
      {only && purchases.length > 0 && (
        <EarlierPurchases
          row={only}
          purchases={purchases}
          onChoose={chooseCategory}
        />
      )}
      <div className="flex flex-col items-start gap-2">
        <div className="w-full">
          <Field label="Type" error={undefined}>
            {(input) => (
              <select
                {...input}
                value={values.type}
                {...register("type", {
                  validate: () => problem === null && whyNotSaid === null,
                })}
                aria-invalid={problem !== null || whyNotSaid !== null}
                aria-describedby={typeText}
              >
                <KeepOption
                  isPossible
                  isChosen
                  shown={only && typed[0] && TYPE_NAMES[typeOf(typed[0])]}
                />
                {(Object.keys(TYPE_NAMES) as TransactionType[])
                  .filter((type) => type !== "unknown")
                  .map((type) => (
                    <option key={type} value={type}>
                      {TYPE_NAMES[type]}
                    </option>
                  ))}
              </select>
            )}
          </Field>
        </div>
        <p
          id={typeText}
          role="status"
          className={
            problem ? "text-sm font-medium text-error" : "text-sm font-medium"
          }
        >
          {problem
            ? problem.problem
            : result &&
              "types" in result &&
              describeTypes(result.types, typed, values.type !== KEEP)}
        </p>
        <p role="status" className="text-sm font-medium text-error">
          {whyNotSaid}
        </p>
        {endsTransfer(rows, result) && (
          <p className="text-sm">
            These rows are one transfer now, and will not be one any more.{" "}
            {NOT_REMEMBERED}
          </p>
        )}
        {problem?.offer && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              if (problem.offer) setValue("type", problem.offer);
              setFocus("type"); // this button disappears
            }}
          >
            Change to {TYPE_NAMES[problem.offer].toLowerCase()}
          </Button>
        )}
      </div>
      {result === null && mayBeAsked(typed, values, categories, payees) && (
        <p className="text-sm">
          After you choose a category, the program may ask about the other
          account.
        </p>
      )}
      {question && "accounts" in question && (
        <OtherSideField
          rows={rows}
          accounts={question.accounts}
          chosen={values.other_side}
          nameOf={(id) =>
            accounts.find((one) => one.id === id)?.name ?? "another account"
          }
          onAnswer={() => {
            clearErrors("payee"); // some transfers need none
          }}
        />
      )}
      {isPair ? (
        <p className="text-sm">
          {endsTransfer(rows, result)
            ? "Nothing is remembered, because a choice is only for money out or only for money in."
            : "A transfer between your accounts needs no payee, so there is nothing to remember."}
        </p>
      ) : (
        <RememberFields
          isAlways={isAlways}
          isSeveral={rows.length !== 1}
          isDefault={isDefault}
          isAskedAgain={isAskedAgain(rows, values, types, categories, payees)}
          layoutAsks={layoutAsks(rows)}
          layoutKind={layoutKind(rows)}
          owner={owner}
          problem={whyNotAlways}
          found={
            needsText && !whyNotAlways
              ? nameToRecognize(withoutText(owner), accounts).found
              : null
          }
          rowIds={rows.map((row) => row.id)}
          accountName={
            accounts.find((account) => account.id === accountId)?.name ?? null
          }
          notes={
            whyNotAlways
              ? []
              : [
                  // A default never makes a row ready, so all types are alike.
                  !isDefault && firstType
                    ? describeLayoutTypes(rows, firstType)
                    : null,
                  replaced && describeReplaced(replaced, categories),
                ]
          }
          onAlways={() => {
            fillInText();
          }}
        />
      )}
      {isAlways && (refused ?? whyNotAlways) && (
        <div className="flex flex-col items-start gap-2 text-sm">
          {refused && refused.rowIds.length > 0 && (
            <NotRecognized
              rows={rows.filter((row) => refused.rowIds.includes(row.id))}
            />
          )}
          <Button
            size="sm"
            variant="outline"
            disabled={formState.isSubmitting}
            focusableWhenDisabled
            onClick={() => {
              void saveJust(refused?.isNext ?? false);
            }}
          >
            {rows.length === 1
              ? "Confirm just this one instead"
              : "Confirm just these instead"}
          </Button>
        </div>
      )}
      {hasNext && (
        // Not only in the tooltip, because it is good to know before the click.
        <p className="text-sm text-muted-foreground">
          "Save and next" confirms {thisRow} too.
        </p>
      )}
      {/* Close to the buttons, and always there, so that screen readers announce it. */}
      <p role="status" className="text-sm font-medium break-words">
        {warning && `About the other account: ${warning}`}
      </p>
    </Form>
  );
}

const NO_PAYEE = "No payee: a transfer needs none";

/** What the form starts with, also with the payee whose name the rows have already. */
function firstValues(
  rows: ReviewRow[],
  startsNew: boolean,
  payees: Payee[],
): CorrectionValues {
  const start = startValues(rows);
  const payee =
    suggestedPayee(rows, payees)?.id ?? (startsNew ? OTHER : start.payee);
  return payee === start.payee ? start : { ...start, payee, category: "" };
}

/**
 * The type to send because another payee gives it, or null if the program decides the same by
 * itself. Without a type, the rows need different ones, but a correction has only one.
 */
function typeToSend(
  now: TransactionType[],
  before: ReturnType<typeof typesWith>,
): { type?: TransactionType } | null {
  const [type] = now;
  const isSame =
    before !== null &&
    "types" in before &&
    before.types.every((one, index) => one === now[index]);
  if (!type || isSame) return null;
  return now.every((one) => one === type) ? { type } : {};
}

/** Why the program refused the choice. Nothing was changed, and the form keeps everything. */
const CHOICE_REFUSED: Partial<Record<ApiError["code"], string>> = {
  PAYEE_NOT_RECOGNIZED:
    "Nothing was changed. The program would not recognize the payee of some rows next time. Change the text, or do not save the choice.",
  ROWS_NOT_ALIKE:
    "Nothing was changed. One choice cannot stand for all of these rows.",
  ACCOUNT_CANNOT_BE_USED:
    "Nothing was changed. This account is switched off, so the choice cannot be only for it.",
};

function NotRecognized({ rows }: { rows: ReviewRow[] }) {
  return (
    <>
      <p className="font-medium">
        {count(rows.length, "row")} would not be recognized:
      </p>
      <ul
        aria-label="Rows that would not be recognized"
        className="max-h-48 max-w-full overflow-y-auto pl-5 break-words"
      >
        {rows.map((row) => (
          <li key={row.id} className="list-disc">
            {row.date} {row.original_text}. Cleaned up: {row.cleaned_text}
          </li>
        ))}
      </ul>
    </>
  );
}

function shownCategory(row: ReviewRow): string | undefined {
  const category = categoryOf(row);
  return category ? withParent(category) : undefined;
}

/** The first choices: nothing yet, and what the rows show if all of them have it. */
function KeepOption({
  isPossible,
  isChosen,
  shown,
  label,
  withoutChoice = "Choose",
}: {
  isPossible: boolean;
  /** Without a choice, the list must not look as if there were one. */
  isChosen: boolean;
  /** Only for a single row. */
  shown: string | undefined;
  /** Says it in other words. */
  label?: string | undefined;
  /** What it means to choose nothing. */
  withoutChoice?: string | undefined;
}) {
  return (
    <>
      {(!isPossible || !isChosen) && <option value="">{withoutChoice}</option>}
      {isPossible && (
        <option value={KEEP}>
          {label ??
            (shown === undefined ? "As each row shows" : `As shown: ${shown}`)}
        </option>
      )}
    </>
  );
}

/** Keeps a choice visible that another tab has taken away. */
function Deleted({
  id,
  known,
}: {
  id: string;
  known: (string | { id: string })[];
}) {
  const isKnown =
    id === "" ||
    known.some((one) => (typeof one === "string" ? one : one.id) === id);
  return isKnown ? null : <option value={id}>Not there any more</option>;
}
