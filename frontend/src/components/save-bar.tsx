import { useRef, type RefObject } from "react";

import { Button } from "@/components/ui/button";
import { useSpaceForBar } from "@/lib/keep-visible";

/**
 * The end of a long form: the Save button, what it saves, and what came of it. It stays visible at
 * the bottom of the window, but never covers the row that has the keyboard focus (WCAG 2.4.11).
 */
export function SaveBar({
  label,
  counts,
  isPending,
  message,
  problem,
  status,
  children,
}: {
  /** What the button says. Null: there is nothing to save, so there is no button. */
  label: string | null;
  counts?: string;
  isPending: boolean;
  message: string;
  problem: string;
  /** To move the focus to the message. */
  status?: RefObject<HTMLParagraphElement | null>;
  /** What else can be done about the problem. */
  children?: React.ReactNode;
}) {
  const bar = useRef<HTMLDivElement>(null);
  useSpaceForBar(bar, "bottom", "form");
  return (
    <div
      ref={bar}
      className="-mx-4 -mb-4 flex flex-col gap-2 rounded-b-lg border-t bg-card px-4 py-2 [@media(min-height:20rem)]:sticky [@media(min-height:20rem)]:bottom-0"
    >
      <div className="flex items-center gap-4">
        {label !== null && (
          <Button
            type="submit"
            className="h-auto min-h-11 whitespace-normal"
            disabled={isPending}
            focusableWhenDisabled
          >
            {label}
          </Button>
        )}
        {counts && <p className="min-w-0 text-sm">{counts}</p>}
      </div>
      <p
        ref={status}
        tabIndex={-1}
        role="status"
        className="text-sm font-medium outline-none empty:-mt-2"
      >
        {message}
      </p>
      <p role="alert" className="text-sm font-medium text-error empty:-mt-2">
        {problem}
      </p>
      {children}
    </div>
  );
}
