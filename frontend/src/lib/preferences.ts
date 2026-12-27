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

const preferences = queryOptions({
  queryKey: ["preferences"],
  queryFn: getPreferences,
});
const CHANGE_KEY = ["change-preferences"];

/** Returns what is saved, without changes that are still being saved. */
export function usePreferences() {
  return useQuery(preferences);
}

/** Returns the changes that are still being saved, in their order. */
export function useUnsavedPreferences(): PreferencesChange[] {
  return useMutationState({
    filters: { mutationKey: CHANGE_KEY, status: "pending" },
    select: ({ state }) => state.variables as PreferencesChange,
  });
}

/** Saves a choice. If that fails, the saved ones are shown again. */
export function useChangePreferences() {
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
      if (!(error instanceof ApiError)) return;
      if (error.code === "OLD_REVISION")
        await client.refetchQueries(preferences);
      // The budget program was switched off in another tab.
      if (error.code === "NOT_FOUND")
        await client.invalidateQueries({ queryKey: ["targets"] });
    },
  });
}
