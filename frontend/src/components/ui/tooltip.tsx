import { Tooltip } from "@base-ui/react/tooltip";
import { useId, type ComponentProps } from "react";

import { Button } from "@/components/ui/button";

/**
 * A button with a short text about what it does. The text appears when the mouse rests on the
 * button or the keyboard reaches it, and goes with Escape. It does not open on a touch screen, so
 * nothing that the user needs before a click may be only here.
 */
export function ButtonWithHint({
  hint,
  "aria-describedby": describedBy,
  ...button
}: ComponentProps<typeof Button> & {
  /** Null: this button needs no text. */
  hint: string | null;
}) {
  const id = useId();
  const ids = [describedBy, hint !== null && id].filter(Boolean).join(" ");
  return (
    <Tooltip.Root disabled={hint === null}>
      <Tooltip.Trigger
        render={<Button {...button} aria-describedby={ids || undefined} />}
      />
      {/* Screen readers get the text from here, also while the tooltip is closed. */}
      {hint !== null && (
        <span id={id} hidden>
          {hint}
        </span>
      )}
      <Tooltip.Portal>
        {/* In front of the bar of the page Review. */}
        <Tooltip.Positioner
          sideOffset={6}
          collisionPadding={8}
          className="z-20"
        >
          <Tooltip.Popup
            aria-hidden
            tabIndex={undefined}
            className="max-w-[min(20rem,var(--available-width))] rounded-md border border-input bg-popover px-3 py-2 text-sm text-popover-foreground"
          >
            {hint}
          </Tooltip.Popup>
        </Tooltip.Positioner>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}
