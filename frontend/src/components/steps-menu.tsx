import { Check, CircleAlert } from "lucide-react";
import { useId } from "react";

import { STEPS, type PageName } from "@/lib/navigation";
import { useStepStates, type StepState } from "@/lib/steps";
import { cn } from "@/lib/utils";

// Always an icon and words as well, because color is never the only signal.
const LOOKS: Record<
  StepState["kind"],
  { Icon: typeof Check | null; colors: string }
> = {
  plain: { Icon: null, colors: "text-muted-foreground" },
  open: { Icon: CircleAlert, colors: "text-review" },
  done: { Icon: Check, colors: "text-ready" },
};

/** The way of a file through the program, and what each step still needs. */
export function StepsMenu({ current }: { current: PageName }) {
  const states = useStepStates();
  return (
    <nav aria-label="Steps">
      <ol className="grid gap-2 sm:grid-cols-3 sm:gap-4">
        {STEPS.map(({ name, address }) => (
          <li key={name}>
            <Step
              name={name}
              address={address}
              isCurrent={name === current}
              state={states?.[name]}
            />
          </li>
        ))}
      </ol>
    </nav>
  );
}

function Step({
  name,
  address,
  isCurrent,
  state,
}: {
  name: string;
  address: string;
  isCurrent: boolean;
  /** Undefined: not known, for example because the program does not answer. */
  state: StepState | undefined;
}) {
  const id = useId();
  const { Icon, colors } = LOOKS[state?.kind ?? "plain"];
  return (
    <a
      href={address}
      aria-current={isCurrent ? "page" : undefined}
      // The name stays short, and screen readers read the state after it.
      aria-labelledby={`${id}-name`}
      aria-describedby={state && `${id}-state`}
      className={cn(
        "flex h-full flex-col gap-1 rounded-md border bg-card px-4 py-3 text-sm outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring",
        // A thicker border as well.
        isCurrent && "border-primary ring-1 ring-primary",
      )}
    >
      <span
        id={`${id}-name`}
        className={cn("text-base font-semibold", isCurrent && "text-primary")}
      >
        {name}
      </span>
      <span
        id={`${id}-state`}
        className={cn("flex min-h-5 items-center gap-1.5", colors)}
      >
        {Icon && <Icon aria-hidden className="size-4 shrink-0" />}
        {state?.text}
      </span>
    </a>
  );
}
