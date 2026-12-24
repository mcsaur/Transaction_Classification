import {
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  addCategory,
  addStarterCategories,
  ApiError,
  changeCategory,
  deleteCategory,
  getCategories,
  getStarterCategories,
  mergeCategory,
  type Category,
  type CategoryChange,
} from "@/lib/api";
import { explain, whyNotDone } from "@/lib/problems";

/** The kinds in the order of the page. A new kind without a name does not compile. */
export const KIND_NAMES: Record<Category["kind"], string> = {
  expense: "Spending",
  income: "Income",
  transfer: "Transfers",
  neutral: "Neither spending nor income",
};

export const KINDS = Object.keys(KIND_NAMES) as Category["kind"][];

const categories = queryOptions({
  queryKey: ["categories"],
  queryFn: getCategories,
});

/** Returns all categories by kind and name, each main category followed by those below it. */
export function useCategories() {
  return useQuery(categories);
}

/** Returns a function for the newest categories, for an answer that comes after a change. */
export function useNewestCategories(): () => Category[] {
  const client = useQueryClient();
  return () => client.getQueryData(categories.queryKey) ?? [];
}

/** Returns the list that comes with the program, as long as the user has no categories. */
export function useStarterCategories(isNeeded: boolean) {
  return useQuery({
    queryKey: ["starter-categories"],
    queryFn: getStarterCategories,
    enabled: isNeeded,
  });
}

export function useAddStarterCategories() {
  return useCategoryChange(addStarterCategories);
}

export function useAddCategory() {
  return useCategoryChange(addCategory);
}

/** Changes a category, based on the state in which the user saw it. */
export function useChangeCategory() {
  return useCategoryChange(
    ({ category, change }: { category: Category; change: CategoryChange }) =>
      changeCategory(category, change),
  );
}

export function useDeleteCategory() {
  return useCategoryChange(deleteCategory);
}

/** Gives everything that uses a category another one, and deletes it. */
export function useMergeCategory() {
  return useCategoryChange(
    ({ category, intoId }: { category: Category; intoId: string }) =>
      mergeCategory(category, intoId),
  );
}

/** Asks for the list again after each change, also a failed one: another tab may be the reason. */
function useCategoryChange<What, Answer>(
  change: (what: What) => Promise<Answer>,
) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    // Payees and choices have categories, and a merge changes them.
    onSettled: () =>
      Promise.all([
        client.invalidateQueries(categories),
        client.invalidateQueries({ queryKey: ["payees"] }),
        client.invalidateQueries({ queryKey: ["payee-defaults"] }),
      ]),
  });
}

/** Returns the categories below a main one, those that are archived last. */
export function childrenOf(all: Category[], { id }: Category): Category[] {
  return archivedLast(all.filter((one) => one.parent_id === id));
}

/** Returns the main categories of a kind, those that are archived last. */
export function mainCategories(
  all: Category[],
  kind: Category["kind"],
): Category[] {
  return archivedLast(
    all.filter((one) => one.kind === kind && one.parent_id === null),
  );
}

function archivedLast(some: Category[]): Category[] {
  return [
    ...some.filter((one) => one.is_active),
    ...some.filter((one) => !one.is_active),
  ];
}

/** Writes a category with its place, for example "Food: Snacks". */
export function pathOf(all: Category[], category: Category): string {
  const main = all.find((one) => one.id === category.parent_id);
  return main ? `${main.name}: ${category.name}` : category.name;
}

/** Writes the category with this id for a list of matches. Empty: none. */
export function nameOf(all: Category[], id: string): string {
  if (id === "") return "None";
  const category = all.find((one) => one.id === id);
  if (!category) return "Not there any more";
  return `${pathOf(all, category)}${category.is_active ? "" : " (archived)"}`;
}

/** Says what is wrong with a name, or true. The program checks the same. */
export function checkName(name: string): string | true {
  if (name.trim() === "") return "Enter a name.";
  if (/[:[\]]/.test(name))
    return "A name cannot contain a colon or square brackets.";
  return true;
}

/** Says why a category was not saved, and at which input. */
export function whyNotSaved(error: unknown): {
  field: "name" | "parent_id" | "root";
  message: string;
} {
  switch (error instanceof ApiError && error.code) {
    case "CATEGORY_NAME_TAKEN":
      return {
        field: "name",
        message: "Another category in the same place has this name already.",
      };
    case "CATEGORY_NAME_TAKEN_BY_ARCHIVED":
      return {
        field: "name",
        message:
          "An archived category in the same place has this name. Use that one again, or change its name.",
      };
    case "WRONG_PARENT":
      return {
        field: "parent_id",
        message:
          "The category cannot be placed there. Another tab may have changed the list. Choose another place.",
      };
    case "ARCHIVED_PARENT":
      return {
        field: "parent_id",
        message:
          "This main category is archived. Choose another place, or use the main category again first.",
      };
    case "NOT_FOUND":
      return {
        field: "root",
        message:
          "The category was not saved, because it was deleted in another tab.",
      };
    default:
      return {
        field: "root",
        message: explain(
          error as Error,
          "The category",
          "it was changed in another tab. Cancel to see the current state, and try again.",
        ),
      };
  }
}

/** Says why a category was not deleted. */
export function whyNotDeleted(error: unknown): string {
  const what = "The category was not deleted";
  if (error instanceof ApiError && error.code === "CATEGORY_IN_USE")
    return `${what}, because something uses it. Archive or merge it instead.`;
  return whyNotDone(error, what, "category");
}

/** Says why a category was not merged. */
export function whyNotMerged(error: unknown): string {
  const what = "The category was not merged";
  switch (error instanceof ApiError && error.code) {
    case "CANNOT_MERGE":
    case "ARCHIVED_CATEGORY":
      return `${what}, because the list was changed in another tab. Choose another category.`;
    case "OLD_REVISION":
    case "NOT_FOUND":
      return `${what}, because it was changed in another tab. Cancel to see the current state.`;
    default:
      return whyNotDone(error, what, "category");
  }
}

/** Says why the starter list was not added. */
export function whyNoStarterList(error: unknown): string {
  const what = "The starter list was not added";
  if (error instanceof ApiError && error.code === "CATEGORIES_EXIST")
    return `${what}, because there are categories already.`;
  return whyNotDone(error, what, "category");
}
