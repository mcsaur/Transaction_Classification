import { useState } from "react";

import { Checkbox } from "@/components/checkbox";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { BankRename, LeftCategory, LeftText } from "@/lib/api";
import { countBankCategories } from "@/lib/bank-categories";
import { nameOf, useCategories } from "@/lib/categories";
import { MATCH_NAMES } from "@/lib/payees";
import { count } from "@/lib/session";

interface RenameBankProps {
  oldBank: string;
  /** Empty: the account has no bank any more. */
  newBank: string;
  rename: BankRename;
  onConfirm: (takeTexts: boolean) => void;
  onCancel: () => void;
}

/** Whether another bank name changes anything for the saved texts and matched categories. */
export function concernsTexts(rename: BankRename): boolean {
  const { taken, left, unused } = rename;
  return (
    taken + left.length + unused > 0 ||
    rename.categories_taken +
      rename.categories_left.length +
      rename.categories_unused >
      0
  );
}

/** Writes for example "2 texts and 1 bank category". */
export function textsAnd(texts: number, categories: number): string {
  return [
    (texts > 0 || categories === 0) && count(texts, "text"),
    categories > 0 && countBankCategories(categories),
  ]
    .filter(Boolean)
    .join(" and ");
}

/** Asks what happens to the texts of the old bank. Nothing is saved before the answer. */
export function RenameBank({
  oldBank,
  newBank,
  rename,
  onConfirm,
  onCancel,
}: RenameBankProps) {
  const [takeTexts, setTakeTexts] = useState(true);
  const { taken, is_copied, left, unused } = rename;
  const texts = taken + left.length;
  const categories = rename.categories_taken + rename.categories_left.length;
  const canTake = taken + rename.categories_taken > 0;
  return (
    <ConfirmDialog
      open
      title={newBank ? `Change the bank to ${newBank}?` : "Remove the bank?"}
      confirm="Save"
      onConfirm={() => {
        onConfirm(canTake && takeTexts);
      }}
      onCancel={onCancel}
      choice={
        <>
          {canTake && (
            <Checkbox
              label={`Take ${textsAnd(taken, rename.categories_taken)} along`}
              hint={
                is_copied
                  ? `Copies them to ${newBank}. They also stay at ${oldBank}, because another account uses it.`
                  : `Moves them from ${oldBank} to ${newBank}.`
              }
              checked={takeTexts}
              onChange={(event) => {
                setTakeTexts(event.currentTarget.checked);
              }}
            />
          )}
          <LeftTexts left={left} oldBank={oldBank} newBank={newBank} />
          <LeftCategories
            left={rename.categories_left}
            oldBank={oldBank}
            newBank={newBank}
          />
        </>
      }
    >
      {unused + rename.categories_unused > 0
        ? `${textsAnd(unused, rename.categories_unused)} for ${oldBank} will no longer be used for this account. They stay saved for ${oldBank}.`
        : `You have ${textsAnd(texts, categories)} for ${oldBank}. What is not taken along no longer fits the rows of this account.`}
    </ConfirmDialog>
  );
}

/** Names the matched categories that stay, because the new bank has another one for them. */
export function LeftCategories({
  left,
  oldBank,
  newBank,
}: {
  left: LeftCategory[];
  oldBank: string;
  newBank: string;
}) {
  const { data: categories = [] } = useCategories();
  if (left.length === 0) return null;
  return (
    <div className="text-sm break-words">
      <p className="font-medium">
        {countBankCategories(left.length)}{" "}
        {left.length === 1 ? "stays" : "stay"} at {oldBank}:
      </p>
      <ul className="max-h-48 list-disc overflow-y-auto pl-5">
        {left.map((one) => (
          <li key={one.bank_category}>
            &quot;{one.bank_category}&quot;, matched to{" "}
            {nameOf(categories, one.category_id)}. At {newBank}, it is matched
            to {nameOf(categories, one.new_category_id)} already.
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Names the texts that stay at the old bank, because another payee has them at the new one. */
export function LeftTexts({
  left,
  oldBank,
  newBank,
}: {
  left: LeftText[];
  oldBank: string;
  newBank: string;
}) {
  if (left.length === 0) return null;
  return (
    <div className="text-sm break-words">
      <p className="font-medium">
        {count(left.length, "text")} {left.length === 1 ? "stays" : "stay"} at{" "}
        {oldBank}:
      </p>
      <ul className="max-h-48 list-disc overflow-y-auto pl-5">
        {left.map((one) => (
          <li key={`${one.match} ${one.text}`}>
            {MATCH_NAMES[one.match]} &quot;{one.text}&quot; of {one.payee_name}.{" "}
            {one.owner_name}
            {one.owner_is_active ? "" : " (switched off)"} has it at {newBank}{" "}
            already.
          </li>
        ))}
      </ul>
    </div>
  );
}
