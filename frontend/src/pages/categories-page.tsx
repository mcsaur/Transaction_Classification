import { useEffect, useRef, useState } from "react";

import { BankCategoriesForm } from "@/components/bank-categories-form";
import { CategoryForm } from "@/components/category-form";
import { MergeForm } from "@/components/merge-form";
import { StarterList } from "@/components/starter-list";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { Category } from "@/lib/api";
import {
  countMatches,
  describeUses,
  useBankCategories,
} from "@/lib/bank-categories";
import {
  childrenOf,
  countUses,
  KIND_NAMES,
  KINDS,
  mainCategories,
  useAddStarterCategories,
  useCategories,
  useDeleteCategory,
  useStarterCategories,
  whyNoStarterList,
  whyNotDeleted,
} from "@/lib/categories";
import { usePayees } from "@/lib/payees";
import { cn } from "@/lib/utils";

/**
 * The form that is open, and the list as it was then. The list stands still behind a form: if
 * another tab moves or deletes the category, the form stays and can say so.
 */
interface OpenForm {
  category?: Category;
  /** The category that is merged into another one. */
  merging?: Category;
  parent?: Category;
  /** Matching the categories of the banks. */
  isMatching?: boolean;
  list: Category[];
}

/** Lists the categories by kind and in two levels. Adds, changes and deletes them. */
export function CategoriesPage() {
  const { data: current, isError } = useCategories();
  const { data: starter } = useStarterCategories(current?.length === 0);
  const { data: payees = [] } = usePayees();
  const { data: matched } = useBankCategories();
  const addStarter = useAddStarterCategories();
  const remove = useDeleteCategory();
  const [open, setOpen] = useState<OpenForm | null>(null);
  const [deleting, setDeleting] = useState<Category | null>(null);
  const [message, setMessage] = useState("");
  const addButton = useRef<HTMLButtonElement>(null);
  /** The button that gets the focus once the list is drawn again. */
  const next = useRef<string | null>(null);
  const isBusy = open !== null || remove.isPending || addStarter.isPending;
  const all = open?.list ?? current;
  const error = remove.error ?? addStarter.error;

  useEffect(() => {
    if (open !== null || next.current === null) return;
    // Do not leave keyboard users at the top if the button is gone.
    (document.getElementById(next.current) ?? addButton.current)?.focus();
    next.current = null;
  }, [open]);

  function start() {
    setMessage("");
    remove.reset();
    addStarter.reset();
  }

  function openForm(what: Omit<OpenForm, "list">, button: string) {
    start();
    next.current = button;
    setOpen({ ...what, list: current ?? [] });
  }

  function close() {
    setOpen(null);
  }

  const form = {
    onCancel: close,
    onSaved: (saved: string) => {
      close();
      setMessage(saved);
    },
  };

  function deleteCategory(category: Category) {
    setDeleting(null);
    start();
    remove.mutate(category, {
      onSuccess: () => {
        setMessage(`${category.name} was deleted.`);
        const button =
          category.parent_id &&
          document.getElementById(`add-${category.parent_id}`);
        (button || addButton.current)?.focus();
      },
    });
  }

  const actions = {
    isBusy,
    onChange: (category: Category) => {
      openForm({ category }, `change-${category.id}`);
    },
    onMerge: (merging: Category) => {
      openForm({ merging }, `change-${merging.id}`);
    },
    onDelete: setDeleting,
    uses: (category: Category) => {
      const used = countUses(payees, category);
      const matches = countMatches(matched?.mappings ?? [], category);
      return used + matches > 0 ? describeUses(used, matches) : null;
    },
  };

  /** The form that belongs below this category, if it is open. */
  function formOf(category: Category) {
    if (open?.category?.id === category.id)
      return <CategoryForm category={open.category} {...form} />;
    if (open?.merging?.id === category.id)
      return (
        <MergeForm
          category={open.merging}
          onCancel={close}
          onMerged={(merged, into) => {
            next.current = `change-${into.id}`;
            form.onSaved(merged);
          }}
        />
      );
    if (open?.parent?.id === category.id)
      return <CategoryForm parent={open.parent} {...form} />;
    return null;
  }

  return (
    <>
      <p className="text-muted-foreground">
        Categories say what your money was for. They have two levels, for
        example Food and below it Groceries.
      </p>
      <div
        className={cn(
          "flex flex-col gap-2",
          // The list is long. Without this, nobody down there sees what happened.
          (message !== "" || error) &&
            "sticky top-0 z-10 border-b bg-background py-3",
        )}
      >
        <div className="flex flex-wrap items-center gap-4">
          <Button
            ref={addButton}
            id="add-category"
            className="shrink-0"
            disabled={isBusy}
            focusableWhenDisabled
            onClick={() => {
              openForm({}, "add-category");
            }}
          >
            Add category
          </Button>
          {all && all.length > 0 && (
            <Button
              id="match-bank-categories"
              variant="outline"
              className="shrink-0"
              disabled={isBusy}
              focusableWhenDisabled
              onClick={() => {
                openForm({ isMatching: true }, "match-bank-categories");
              }}
            >
              Match bank categories
            </Button>
          )}
          <p role="status" className="min-w-0 text-sm break-words">
            {message}
          </p>
        </div>
        {error && (
          <p role="alert" className="text-sm font-medium text-error">
            {remove.error
              ? whyNotDeleted(remove.error)
              : whyNoStarterList(addStarter.error)}
          </p>
        )}
      </div>
      {open?.isMatching && <BankCategoriesForm {...form} />}
      {open &&
        !open.category &&
        !open.parent &&
        !open.merging &&
        !open.isMatching && <CategoryForm {...form} />}
      {!all && isError && (
        <p role="alert">
          The categories cannot be shown. The program may have stopped.
        </p>
      )}
      {all?.length === 0 && open === null && (
        <>
          <p>No categories yet.</p>
          {starter && (
            <StarterList
              list={starter}
              isBusy={isBusy}
              onAdd={() => {
                start();
                addStarter.mutate(undefined, {
                  onSuccess: ({ length }) => {
                    setMessage(
                      `${length.toLocaleString("en")} categories were added.`,
                    );
                    addButton.current?.focus(); // the other button is gone
                  },
                });
              }}
            />
          )}
        </>
      )}
      {all &&
        KINDS.map((kind) => ({ kind, main: mainCategories(all, kind) }))
          .filter(({ main }) => main.length > 0)
          .map(({ kind, main }) => (
            <section
              key={kind}
              aria-labelledby={`kind-${kind}`}
              className="flex flex-col gap-3"
            >
              <h2 id={`kind-${kind}`} className="text-xl font-semibold">
                {KIND_NAMES[kind]}
              </h2>
              <ul
                aria-labelledby={`kind-${kind}`}
                className="flex flex-col gap-3"
              >
                {main.map((category) => (
                  <li key={category.id} className="flex flex-col gap-3">
                    <MainCategory
                      category={category}
                      below={childrenOf(all, category)}
                      formOf={formOf}
                      onAddBelow={() => {
                        openForm({ parent: category }, `add-${category.id}`);
                      }}
                      {...actions}
                    />
                    {formOf(category)}
                  </li>
                ))}
              </ul>
            </section>
          ))}
      {deleting && (
        <ConfirmDialog
          open
          title={`Delete ${deleting.name}?`}
          confirm="Delete"
          onConfirm={() => {
            deleteCategory(deleting);
          }}
          onCancel={() => {
            setDeleting(null);
          }}
        >
          It is not deleted in your budget program. If you may need it again,
          archive it instead.
        </ConfirmDialog>
      )}
    </>
  );
}

interface Actions {
  isBusy: boolean;
  /** Says what uses the category, or null. */
  uses: (category: Category) => string | null;
  onChange: (category: Category) => void;
  onMerge: (category: Category) => void;
  onDelete: (category: Category) => void;
}

function MainCategory({
  category,
  below,
  formOf,
  onAddBelow,
  ...actions
}: Actions & {
  category: Category;
  below: Category[];
  formOf: (category: Category) => React.ReactNode;
  onAddBelow: () => void;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <CategoryRow
        category={category}
        path={category.name}
        canGo={below.length === 0}
        {...actions}
      />
      {below.length > 0 && (
        <ul
          aria-label={`Below ${category.name}`}
          className="flex flex-col gap-2 border-l pl-4"
        >
          {below.map((child) => (
            <li key={child.id} className="flex flex-col gap-3">
              <CategoryRow
                category={child}
                path={`${category.name}: ${child.name}`}
                canGo
                {...actions}
              />
              {formOf(child)}
            </li>
          ))}
        </ul>
      )}
      {category.is_active && (
        <Button
          id={`add-${category.id}`}
          variant="outline"
          size="sm"
          className="scroll-mt-32 self-start"
          disabled={actions.isBusy}
          focusableWhenDisabled
          aria-label={`Add below ${category.name}`}
          onClick={onAddBelow}
        >
          Add below
        </Button>
      )}
    </div>
  );
}

function CategoryRow({
  category,
  path,
  canGo,
  isBusy,
  uses,
  onChange,
  onMerge,
  onDelete,
}: Actions & {
  category: Category;
  /** Tells categories with the same name apart, for example "Income: Other". */
  path: string;
  /** Whether it can be deleted or merged: not with others below it. */
  canGo: boolean;
}) {
  const button = {
    variant: "outline",
    size: "sm",
    className: "scroll-mt-32",
    disabled: isBusy,
    focusableWhenDisabled: true,
  } as const;
  const used = uses(category);
  const notes = [
    category.description,
    used && `Used by ${used}`,
    !category.is_active && "Archived",
  ];
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0 break-words">
        <p className={category.parent_id === null ? "font-semibold" : ""}>
          {category.name}
        </p>
        <p className="text-sm text-muted-foreground">
          {notes.filter(Boolean).join(" · ")}
        </p>
      </div>
      <span className="flex gap-2">
        <Button
          {...button}
          id={`change-${category.id}`}
          aria-label={`Change ${path}`}
          onClick={() => {
            onChange(category);
          }}
        >
          Change
        </Button>
        {/* The program refuses to delete a category that is used. */}
        {canGo && used && (
          <Button
            {...button}
            aria-label={`Merge ${path}`}
            onClick={() => {
              onMerge(category);
            }}
          >
            Merge
          </Button>
        )}
        {canGo && !used && (
          <Button
            {...button}
            aria-label={`Delete ${path}`}
            onClick={() => {
              onDelete(category);
            }}
          >
            Delete
          </Button>
        )}
      </span>
    </div>
  );
}
