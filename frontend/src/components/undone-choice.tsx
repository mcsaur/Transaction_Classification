import { Button } from "@/components/ui/button";
import type { UndoneChoice } from "@/lib/api";
import { describeUndoneChoice, whatStays } from "@/lib/review";

interface UndoneChoiceQuestionProps {
  choice: UndoneChoice;
  isBusy: boolean;
  onTakeBack: () => void;
  onKeep: () => void;
}

/** After undoing a step that saved an "always" choice: the choice is still there. */
export function UndoneChoiceQuestion({
  choice,
  isBusy,
  onTakeBack,
  onKeep,
}: UndoneChoiceQuestionProps) {
  const stays = whatStays(choice);
  return (
    <section
      aria-labelledby="undone-choice"
      className="flex flex-col gap-3 rounded-lg border bg-card p-4 text-sm"
    >
      <h2 id="undone-choice" className="text-base font-semibold">
        {choice.replaced
          ? "Bring back your former choice too?"
          : "Remove your choice too?"}
      </h2>
      <p role="status">{describeUndoneChoice(choice)}</p>
      {stays && <p className="text-muted-foreground">{stays}</p>}
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          disabled={isBusy}
          focusableWhenDisabled
          onClick={onTakeBack}
        >
          {choice.replaced
            ? "Bring back the former choice"
            : "Remove the choice"}
        </Button>
        <Button size="sm" variant="outline" onClick={onKeep}>
          Keep it as it is now
        </Button>
      </div>
    </section>
  );
}
