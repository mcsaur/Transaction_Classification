import {
  queryOptions,
  useMutation,
  useMutationState,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  ApiError,
  changePreferences,
  getPreferences,
  type PreferencesChange,
} from "@/lib/api";
import { currentAppearance, type Appearance } from "@/lib/theme";

const preferences = queryOptions({
  queryKey: ["preferences"],
  queryFn: getPreferences,
});
/** The colors that the program put into the page. The page itself changes them afterwards. */
const colorsAtTheStart = queryOptions({
  queryKey: ["colors-at-the-start"],
  queryFn: currentAppearance,
  initialData: currentAppearance,
  staleTime: "static",
});
const CHANGE_KEY = ["change-preferences"];

/** Returns the saved colors, together with changes that are still being saved. */
export function useAppearance(): Appearance {
  const { data: atTheStart } = useQuery(colorsAtTheStart);
  const { data: saved = atTheStart } = useQuery(preferences);
  const changes = useMutationState({
    filters: { mutationKey: CHANGE_KEY, status: "pending" },
    select: ({ state }) => state.variables as PreferencesChange,
  });
  return changes.reduce<Appearance>(
    (appearance, change) => ({ ...appearance, ...change }),
    { theme: saved.theme, color_mode: saved.color_mode },
  );
}

/** Saves a choice. If that fails, useAppearance returns the saved colors again. */
export function useChangeAppearance() {
  const client = useQueryClient();
  return useMutation({
    mutationKey: CHANGE_KEY,
    // One after the other: each change needs the revision that the one before it got.
    scope: { id: "preferences" },
    mutationFn: async (change: PreferencesChange) => {
      // An answer that is still on its way would be older than this change.
      await client.cancelQueries(preferences);
      const { revision } = await client.query({
        ...preferences,
        staleTime: "static", // asks the program only if nothing is known yet
      });
      const saved = await changePreferences(change, revision);
      client.setQueryData(preferences.queryKey, saved);
    },
    onError: async (error) => {
      if (error instanceof ApiError && error.code === "OLD_REVISION") {
        await client.refetchQueries(preferences);
      }
    },
  });
}
