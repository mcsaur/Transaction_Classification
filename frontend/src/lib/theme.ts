export const THEMES = [
  { id: "harbor", name: "Harbor" },
  { id: "evergreen", name: "Evergreen" },
  { id: "plum", name: "Plum" },
] as const;

export const MODES = [
  { id: "system", name: "Same as the computer" },
  { id: "light", name: "Light" },
  { id: "dark", name: "Dark" },
] as const;

export type Theme = (typeof THEMES)[number]["id"];
export type Mode = (typeof MODES)[number]["id"];

export interface Appearance {
  theme: Theme;
  mode: Mode;
}

/** Reads the choice from the page. An unknown value counts as the default. */
export function currentAppearance(): Appearance {
  const { theme, mode } = document.documentElement.dataset;
  return {
    theme: THEMES.find(({ id }) => id === theme)?.id ?? "harbor",
    mode: MODES.find(({ id }) => id === mode)?.id ?? "system",
  };
}

/** Changes the colors of the whole page at once. The values are in theme.css. */
export function applyAppearance({ theme, mode }: Appearance): void {
  document.documentElement.dataset.theme = theme;
  document.documentElement.dataset.mode = mode;
}
