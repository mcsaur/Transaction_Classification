import { Check } from "lucide-react";
import { useId } from "react";

import { Button } from "@/components/ui/button";
import { useAppearance } from "@/lib/appearance";
import { useChangePreferences } from "@/lib/preferences";
import { explain } from "@/lib/problems";
import { MODES, THEMES } from "@/lib/theme";

/** Lets the user choose the theme and light or dark (FR-045). Every choice is saved at once. */
export function AppearancePicker() {
  const appearance = useAppearance();
  const { mutate: change, error } = useChangePreferences();

  return (
    <div className="flex flex-col gap-5">
      <Choice
        label="Theme"
        options={THEMES}
        value={appearance.theme}
        onChoose={(theme) => {
          change({ theme });
        }}
      />
      <Choice
        label="Light or dark"
        options={MODES}
        value={appearance.color_mode}
        onChoose={(color_mode) => {
          change({ color_mode });
        }}
      />
      <p role="alert" className="text-sm">
        {error &&
          explain(
            error,
            "Your choice",
            "your settings were changed in another tab. Choose again.",
          )}
      </p>
    </div>
  );
}

interface ChoiceProps<Id extends string> {
  label: string;
  options: readonly { id: Id; name: string }[];
  value: Id;
  onChoose: (id: Id) => void;
}

function Choice<Id extends string>({
  label,
  options,
  value,
  onChoose,
}: ChoiceProps<Id>) {
  const labelId = useId();
  return (
    <div role="group" aria-labelledby={labelId}>
      <div id={labelId} className="mb-2 text-sm font-medium">
        {label}
      </div>
      <div className="flex flex-wrap gap-2">
        {options.map(({ id, name }) => (
          <Button
            key={id}
            variant={id === value ? "default" : "outline"}
            aria-pressed={id === value}
            onClick={() => {
              onChoose(id);
            }}
          >
            {id === value && <Check aria-hidden="true" />}
            {name}
          </Button>
        ))}
      </div>
    </div>
  );
}
