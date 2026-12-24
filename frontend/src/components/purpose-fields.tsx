import { useId } from "react";

import { Choice } from "@/components/choice";
import type { Purpose } from "@/lib/purpose";

interface PurposeFieldsProps {
  answers: { purpose: Purpose; label: string; hint: string }[];
  /** What suits the type and category of now, or null. */
  chosen: Purpose | null;
  isSeveral: boolean;
  /** Whether the user has to choose a category, because the usual one is not in use. */
  isMissing: boolean;
  onAnswer: (purpose: Purpose) => void;
}

/** Asks what a payment from or to a person was for. The bank never says it. */
export function PurposeFields({
  answers,
  chosen,
  isSeveral,
  isMissing,
  onAnswer,
}: PurposeFieldsProps) {
  const name = useId();
  return (
    <fieldset className="flex flex-col gap-4">
      <legend className="mb-2 text-sm font-medium">
        {isSeveral ? "What were these for?" : "What was this for?"}
      </legend>
      {answers.map(({ purpose, label, hint }) => (
        <Choice
          key={purpose}
          name={name}
          value={purpose}
          label={label}
          hint={hint}
          checked={chosen === purpose}
          onChange={() => {
            onAnswer(purpose);
          }}
        />
      ))}
      <p role="status" className="text-sm font-medium">
        {isMissing &&
          "Your usual category for this is missing or archived. Choose another one."}
      </p>
    </fieldset>
  );
}
