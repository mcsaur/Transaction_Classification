import { useEffect, useRef } from "react";

/** Replaces the whole page after the program has stopped, because nothing on it works any more. */
export function StoppedPage() {
  const heading = useRef<HTMLHeadingElement>(null);

  // The button that had the focus is gone. Screen readers read the heading when it gets the focus.
  useEffect(() => {
    heading.current?.focus();
  }, []);

  return (
    <main className="mx-auto max-w-2xl px-6 py-12">
      <h1
        ref={heading}
        tabIndex={-1}
        className="text-3xl font-semibold outline-none"
      >
        The program has stopped
      </h1>
      <p className="mt-2 text-muted-foreground">You can close this tab.</p>
    </main>
  );
}
