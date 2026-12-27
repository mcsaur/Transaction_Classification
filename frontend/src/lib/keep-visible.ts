import { useEffect, type RefObject } from "react";

/**
 * Where a bar stays visible, how the page learns its height, and the space next to it. At the top,
 * only the rows use the height, as their scroll margin. With a padding for the whole page, the
 * browser would scroll away as soon as something in the bar itself gets the focus.
 */
const EDGES = {
  top: { property: "--bar-space", gap: 8 },
  bottom: { property: "scroll-padding-bottom", gap: 0 },
} as const;

/**
 * Lets a bar that stays visible never cover what has the keyboard focus (WCAG 2.4.11). This is for
 * everything in the same `area`. If a low window does not freeze the bar, nothing happens.
 */
export function useSpaceForBar(
  bar: RefObject<HTMLElement | null>,
  edge: keyof typeof EDGES,
  area: "form" | "main",
) {
  useEffect(
    () => (bar.current ? leaveSpaceFor(bar.current, edge, area) : undefined),
    [bar, edge, area],
  );
}

function leaveSpaceFor(
  bar: HTMLElement,
  edge: keyof typeof EDGES,
  area: string,
): () => void {
  const page = document.documentElement;
  const around = bar.closest<HTMLElement>(area);
  const { property, gap } = EDGES[edge];
  const isSticky = () => getComputedStyle(bar).position === "sticky";

  function showRow() {
    const focused = document.activeElement;
    // A click with the mouse must not move the page away under the pointer.
    if (!focused?.matches(":focus-visible") || bar.contains(focused)) return;
    if (!around?.contains(focused) || !isSticky()) return;
    const row = focused.closest("li") ?? focused;
    const free = window.innerHeight - bar.offsetHeight - gap;
    // Of a row that is higher than the window, at least what has the focus is shown.
    const shown = row.getBoundingClientRect().height <= free ? row : focused;
    shown.scrollIntoView({ block: "nearest" });
  }

  function measure() {
    page.style.setProperty(
      property,
      isSticky() ? `${String(bar.offsetHeight + gap)}px` : "",
    );
    showRow();
  }

  // The bar grows with its texts, for example after a choice in the row next to it.
  const observer = new ResizeObserver(measure);
  observer.observe(bar);
  window.addEventListener("resize", measure);
  around?.addEventListener("focusin", showRow);
  return () => {
    observer.disconnect();
    window.removeEventListener("resize", measure);
    around?.removeEventListener("focusin", showRow);
    page.style.removeProperty(property);
  };
}
