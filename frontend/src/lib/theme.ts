import type { Preferences } from "@/lib/api";

export type Appearance = Pick<Preferences, "theme" | "color_mode">;

// A name that the program does not know does not compile here.
export const THEMES = [
  { id: "harbor", name: "Harbor" },
  { id: "evergreen", name: "Evergreen" },
  { id: "plum", name: "Plum" },
] as const satisfies { id: Appearance["theme"]; name: string }[];

export const MODES = [
  { id: "system", name: "Same as the computer" },
  { id: "light", name: "Light" },
  { id: "dark", name: "Dark" },
] as const satisfies { id: Appearance["color_mode"]; name: string }[];

/** Reads the colors from the page. An unknown value counts as the default. */
export function currentAppearance(): Appearance {
  const { theme, mode } = document.documentElement.dataset;
  return {
    theme: THEMES.find(({ id }) => id === theme)?.id ?? "harbor",
    color_mode: MODES.find(({ id }) => id === mode)?.id ?? "system",
  };
}

/** Changes the colors of the whole page at once. The values are in theme.css. */
export function applyAppearance({ theme, color_mode }: Appearance): void {
  document.documentElement.dataset.theme = theme;
  document.documentElement.dataset.mode = color_mode;
}
