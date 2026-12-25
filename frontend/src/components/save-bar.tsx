import { useEffect, useRef, type RefObject } from "react";

import { Button } from "@/components/ui/button";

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
}: {
  /** What the button says. Null: there is nothing to save, so there is no button. */
  label: string | null;
  counts?: string;
  isPending: boolean;
  message: string;
  problem: string;
  /** To move the focus to the message. */
  status?: RefObject<HTMLParagraphElement | null>;
}) {
  const bar = useRef<HTMLDivElement>(null);
  useEffect(() => (bar.current ? leaveSpaceFor(bar.current) : undefined), []);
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
    </div>
  );
}

/** Keeps the space of the bar free whenever the page scrolls to something. */
function leaveSpaceFor(bar: HTMLElement): () => void {
  const page = document.documentElement;
  const form = bar.closest("form");

  function showRow() {
    const focused = document.activeElement;
    // A click with the mouse must not move the page away under the pointer.
    if (!focused?.matches(":focus-visible") || bar.contains(focused)) return;
    if (!form?.contains(focused)) return;
    const row = focused.closest("li") ?? focused;
    const free = window.innerHeight - bar.offsetHeight;
    // Of a row that is higher than the window, at least what has the focus is shown.
    const shown = row.getBoundingClientRect().height <= free ? row : focused;
    shown.scrollIntoView({ block: "nearest" });
  }

  function measure() {
    const isSticky = getComputedStyle(bar).position === "sticky";
    page.style.scrollPaddingBottom = isSticky
      ? `${String(bar.offsetHeight)}px`
      : "";
    showRow();
  }

  // The bar grows with its texts, for example after a choice in the row above it.
  const observer = new ResizeObserver(measure);
  observer.observe(bar);
  window.addEventListener("resize", measure);
  form?.addEventListener("focusin", showRow);
  return () => {
    observer.disconnect();
    window.removeEventListener("resize", measure);
    form?.removeEventListener("focusin", showRow);
    page.style.scrollPaddingBottom = "";
  };
}
