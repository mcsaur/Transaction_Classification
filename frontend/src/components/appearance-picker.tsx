import { Check } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  applyAppearance,
  currentAppearance,
  MODES,
  THEMES,
  type Appearance,
} from "@/lib/theme";

/** Lets the user choose the theme and light or dark (FR-045). Saving follows in M1-04. */
export function AppearancePicker() {
  const [appearance, setAppearance] = useState(currentAppearance);

  function choose(change: Partial<Appearance>) {
    const next = { ...appearance, ...change };
    applyAppearance(next);
    setAppearance(next);
  }

  return (
    <div className="flex flex-col gap-5">
      <Choice
        label="Theme"
        options={THEMES}
        value={appearance.theme}
        onChoose={(theme) => {
          choose({ theme });
        }}
      />
      <Choice
        label="Light or dark"
        options={MODES}
        value={appearance.mode}
        onChoose={(mode) => {
          choose({ mode });
        }}
      />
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
