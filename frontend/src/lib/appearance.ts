import { queryOptions, useQuery } from "@tanstack/react-query";

import { usePreferences, useUnsavedPreferences } from "@/lib/preferences";
import { currentAppearance, type Appearance } from "@/lib/theme";

/** The colors that the program put into the page. The page itself changes them afterwards. */
const colorsAtTheStart = queryOptions({
  queryKey: ["colors-at-the-start"],
  queryFn: currentAppearance,
  initialData: currentAppearance,
  staleTime: "static",
});

/** Returns the saved colors, together with changes that are still being saved. */
export function useAppearance(): Appearance {
  const { data: atTheStart } = useQuery(colorsAtTheStart);
  const { data: saved = atTheStart } = usePreferences();
  return useUnsavedPreferences().reduce<Appearance>(
    (colors, { theme, color_mode }) => ({
      theme: theme ?? colors.theme,
      color_mode: color_mode ?? colors.color_mode,
    }),
    { theme: saved.theme, color_mode: saved.color_mode },
  );
}
