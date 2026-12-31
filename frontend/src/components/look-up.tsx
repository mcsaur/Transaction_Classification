import { useEffect, useId, useRef, useState } from "react";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import type { Payee, ReviewRow } from "@/lib/api";
import {
  LONGEST_SEARCH,
  openSearch,
  SEARCH_ENGINE,
  wordsToLookUp,
} from "@/lib/look-up";

/** The button "Look up", only for rows of one unknown store. It belongs in a row that wraps. */
export function LookUp({
  rows,
  payees,
  name,
}: {
  rows: ReviewRow[];
  payees: Payee[];
  /** What screen readers say after "Look up". */
  name: string;
}) {
  const start = wordsToLookUp(rows, payees);
  const [isOpen, setIsOpen] = useState(false);
  const searchId = useId();
  if (start === null) return null;
  return (
    <>
      <Button
        size="sm"
        variant="outline"
        aria-label={`Look up: ${name}`}
        aria-expanded={isOpen}
        aria-controls={isOpen ? searchId : undefined}
        onClick={() => {
          setIsOpen(!isOpen);
        }}
      >
        Look up
      </Button>
      {isOpen && (
        <div id={searchId} className="basis-full">
          <Search key={start} start={start} />
        </div>
      )}
    </>
  );
}

/** Shows the words before anything is sent. The user can change them. */
function Search({ start }: { start: string }) {
  const [words, setWords] = useState(start);
  const [isMissing, setIsMissing] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    input.current?.focus();
  }, []);

  function search() {
    const wanted = words.trim();
    setIsMissing(wanted === "");
    if (wanted === "") input.current?.focus();
    else openSearch(wanted);
  }

  return (
    <div className="flex flex-col items-start gap-2">
      <div className="w-full">
        <Field
          label="Search words"
          hint="The search engine gets only these words, and your browser may keep them in its history."
          error={isMissing ? "Enter what to search for." : undefined}
        >
          {(properties) => (
            <input
              {...properties}
              ref={input}
              type="text"
              autoComplete="off"
              maxLength={LONGEST_SEARCH}
              value={words}
              onChange={(event) => {
                setWords(event.currentTarget.value);
                setIsMissing(false);
              }}
              onKeyDown={(event) => {
                if (event.key !== "Enter" || event.nativeEvent.isComposing)
                  return;
                event.preventDefault(); // it would confirm the row in the form around it
                search();
              }}
            />
          )}
        </Field>
      </div>
      <Button
        size="sm"
        variant="outline"
        className="h-auto min-h-9 max-w-full py-1 whitespace-normal"
        onClick={search}
      >
        Search with {SEARCH_ENGINE.name} (opens a new tab)
      </Button>
    </div>
  );
}
