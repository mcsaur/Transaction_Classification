import { useId } from "react";

import { previewTarget } from "@/lib/api";
import { same, useTriedDraft } from "@/lib/mapping";
import { placesOf } from "@/lib/target-form";

/** The file that the program makes of a few invented entries with these settings. */
export function TargetFile({
  about,
  draft,
  isComplete,
}: {
  about: string;
  draft: object;
  /** Whether the page itself found nothing to correct. */
  isComplete: boolean;
}) {
  const id = useId();
  const { data: tried, isError } = useTriedDraft(
    ["target", about],
    draft,
    previewTarget,
  );
  const isCurrent = same(tried?.draft, draft);
  const { text, problems = [] } = tried?.answer ?? {};
  return (
    <section
      aria-labelledby={id}
      className="flex min-w-0 flex-col gap-3 self-start lg:sticky lg:top-4"
    >
      <h2 id={id} className="text-xl font-semibold">
        Preview
      </h2>
      <p className="text-sm">
        This is how a file looks, with invented entries. Nothing is saved.
      </p>
      {isError && (
        <p role="alert" className="text-sm">
          The preview cannot be shown. The program may have stopped.
        </p>
      )}
      {!isError && isComplete && isCurrent && problems.length > 0 && (
        <p className="text-sm font-medium text-error">
          The program does not accept this yet. Check: {placesOf(problems)}.
        </p>
      )}
      {!isError && !isComplete && (
        <p className="text-sm">
          The preview comes back when everything in the list below is corrected.
        </p>
      )}
      {!isError && isComplete && typeof text === "string" && (
        <pre
          role="group"
          aria-label="File with invented entries, can be scrolled"
          aria-busy={!isCurrent}
          // Not every browser lets the keyboard scroll it otherwise.
          // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
          tabIndex={0}
          // Without line breaks of its own: one line here is one line of the file.
          className="relative max-h-[50vh] overflow-auto rounded-md border bg-background p-3 font-mono text-sm whitespace-pre outline-none focus-visible:ring-3 focus-visible:ring-ring"
        >
          {text.replaceAll("\r\n", "\n")}
        </pre>
      )}
    </section>
  );
}
