import { Dialog } from "@base-ui/react/dialog";
import { useEffect, useId, useRef, useState } from "react";

import { CategoryForm } from "@/components/category-form";
import { Button } from "@/components/ui/button";
import type { Category } from "@/lib/api";
import { useKeepListed } from "@/lib/categories";

/** Beside the button, as long as the user has no categories. */
export const NO_CATEGORIES =
  "There are no categories yet. The Categories page has a starter list, which can only be added while there are none. Or add your own one here.";

interface NewCategoryProps {
  /** The kind that the form starts with. */
  kind: Category["kind"];
  /** What happens with the category if the form around this button is not saved. */
  note: string;
  /** The input that gets the focus after a category was chosen. */
  inputId: string;
  onOpen?: () => void;
  /**
   * Loads what a new category makes outdated, before the dialog closes. Says whether it worked:
   * if not, the user can try again, without saving the category again.
   */
  load?: () => Promise<boolean>;
  onChosen: (category: Category) => void;
}

/** A button that opens the form for a new category, for use inside another form. */
export function NewCategory({
  kind,
  note,
  inputId,
  onOpen,
  load = () => Promise.resolve(true),
  onChosen,
}: NewCategoryProps) {
  const [isOpen, setIsOpen] = useState(false);
  // It exists, but what it makes outdated could not be loaded.
  const [waiting, setWaiting] = useState<Category | null>(null);
  // Whether the dialog closes with a category. The focus needs it before the next render.
  const isChosen = useRef(false);
  // Changes when the dialog opens or closes. An answer that belongs to an earlier visit comes
  // too late: the category exists then, but the user did not want it for this form any more.
  const now = useRef(0);
  const [visit, setVisit] = useState(0);
  const keepListed = useKeepListed();

  function open() {
    now.current += 1;
    setVisit(now.current);
    isChosen.current = false;
    setWaiting(null);
    setIsOpen(true);
    onOpen?.();
  }

  function close() {
    now.current += 1;
    setIsOpen(false);
  }

  function choose(category: Category) {
    isChosen.current = true;
    close();
    onChosen(category);
  }

  async function finish(category: Category) {
    keepListed(category);
    const isLoaded = await load();
    if (now.current !== visit) return;
    if (isLoaded) choose(category);
    else setWaiting(category);
  }

  function leave() {
    if (waiting) choose(waiting);
    else close();
  }

  return (
    <>
      <Button variant="outline" className="shrink-0" onClick={open}>
        New category
      </Button>
      <Dialog.Root
        open={isOpen}
        // A click beside it would lose what was entered.
        disablePointerDismissal
        onOpenChange={(next) => {
          if (!next) leave();
        }}
      >
        <Dialog.Portal>
          <Dialog.Backdrop className="fixed inset-0 bg-background/80" />
          <Dialog.Popup
            aria-label="New category"
            finalFocus={() =>
              isChosen.current ? document.getElementById(inputId) : true
            }
            className="fixed top-1/2 left-1/2 max-h-[calc(100%-2rem)] w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-lg border border-input bg-card outline-none"
          >
            {waiting ? (
              <NotLoaded
                category={waiting}
                onAgain={() => finish(waiting)}
                onClose={leave}
              />
            ) : (
              <CategoryForm
                startKind={kind}
                note={note}
                onSaved={(_, category) => finish(category)}
                onUse={finish}
                onCancel={close}
              />
            )}
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}

/** The category exists, but the rows behind the dialog are still the old ones. */
function NotLoaded({
  category,
  onAgain,
  onClose,
}: {
  category: Category;
  onAgain: () => Promise<void>;
  onClose: () => void;
}) {
  const titleId = useId();
  const again = useRef<HTMLButtonElement>(null);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    again.current?.focus(); // the button that had it is gone
  }, []);

  return (
    <section
      aria-labelledby={titleId}
      className="flex flex-col gap-4 rounded-lg p-6"
    >
      <h2 id={titleId} className="text-xl font-semibold break-words">
        {category.name} is saved
      </h2>
      {/* Empty while it loads, so that screen readers announce a second failure too. */}
      <p role="alert" className="min-h-12">
        {!isLoading &&
          "But the rows could not be loaded again, so you cannot confirm them yet. What you entered is kept."}
      </p>
      <p className="text-sm text-muted-foreground">
        &quot;Try again&quot; only loads the rows. If you close this, the
        category is chosen too.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          ref={again}
          disabled={isLoading}
          focusableWhenDisabled
          onClick={() => {
            setIsLoading(true);
            void onAgain().finally(() => {
              setIsLoading(false);
            });
          }}
        >
          Try again
        </Button>
        <Button variant="outline" onClick={onClose}>
          Close
        </Button>
      </div>
    </section>
  );
}
