import { useId } from "react";

import { cn } from "@/lib/utils";

/**
 * A table that can be wider than a narrow window. Then only the table scrolls sideways, not the
 * page. It needs its own title, or the ID of the heading above it.
 */
export function WideTable({
  title,
  headingId,
  className,
  children,
}: (
  | { title: string; headingId?: undefined }
  | { title?: undefined; headingId: string }
) & {
  className?: string;
  children: React.ReactNode;
}) {
  const ownId = useId();
  return (
    <div
      role="group"
      aria-labelledby={headingId ?? ownId}
      // Not every browser lets the keyboard scroll it otherwise.
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      className={cn(
        "overflow-x-auto outline-none focus-visible:ring-3 focus-visible:ring-ring",
        className,
      )}
    >
      <table className="w-full text-left text-sm">
        {title !== undefined && (
          <caption id={ownId} className="pb-1 text-left font-medium">
            {title}
          </caption>
        )}
        {children}
      </table>
    </div>
  );
}
