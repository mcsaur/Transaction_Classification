import { cn } from "@/lib/utils";

/**
 * A table that can be wider than a narrow window. Then only the table scrolls sideways, not the
 * page. Screen readers say its title and that it can be scrolled.
 */
export function WideTable({
  title,
  hideTitle = false,
  className,
  children,
}: {
  title: string;
  /** Only for screen readers, because a heading above the table says the same. */
  hideTitle?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      role="group"
      aria-label={`${title}, can be scrolled`}
      // Not every browser lets the keyboard scroll it otherwise.
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      className={cn(
        "relative overflow-x-auto outline-none focus-visible:ring-3 focus-visible:ring-ring",
        className,
      )}
    >
      <table className="w-full text-left text-sm">
        <caption
          className={hideTitle ? "sr-only" : "pb-1 text-left font-medium"}
        >
          {title}
        </caption>
        {children}
      </table>
    </div>
  );
}
