import { globSync, readFileSync } from "node:fs";

import { describe, expect, test } from "vitest";

import { THEMES } from "@/lib/theme";

const css = readFileSync("src/theme.css", "utf8");

type Colors = Record<string, [light: string, dark: string]>;

/** Reads the colors of one block of theme.css. */
function colorsOf(selector: string): Colors {
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`theme.css has no block for ${selector}`);
  const block = css.slice(start, css.indexOf("}", start));
  return Object.fromEntries(
    [
      ...block.matchAll(
        /--([\w-]+): light-dark\((#[\da-f]{6}), (#[\da-f]{6})\)/g,
      ),
    ].map(([, name = "", light = "", dark = ""]) => [name, [light, dark]]),
  );
}

/** Brightness as WCAG 2.2 defines it, from 0 (black) to 1 (white). */
function luminance(color: string): number {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((start) => {
    const value = parseInt(color.slice(start, start + 2), 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

// Color on background, and the contrast it needs: 4.5 for text, 3 for borders of controls.
const PAIRS: [color: string, background: string, needed: number][] = [
  ...["background", "card", "accent"].flatMap(
    (background): [string, string, number][] => [
      ["foreground", background, 4.5],
      ["muted-foreground", background, 4.5],
      ["primary", background, 4.5],
      ["ready", background, 4.5],
      ["review", background, 4.5],
      ["error", background, 4.5],
    ],
  ),
  ["input", "background", 3],
  ["input", "card", 3],
  ["primary-foreground", "primary", 4.5],
  ["ready", "ready-background", 4.5],
  ["review", "review-background", 4.5],
  ["error", "error-background", 4.5],
];

describe.each(THEMES)("UI-01: $name is readable", ({ id }) => {
  const colors = {
    ...colorsOf(":root"),
    ...colorsOf(`:root[data-theme="${id}"]`),
  };

  test.each(PAIRS)("%s on %s", (name, background, needed) => {
    const [front, back] = [colors[name], colors[background]];
    if (!front || !back) throw new Error(`Missing: ${name} or ${background}`);

    expect(contrast(front[0], back[0])).toBeGreaterThanOrEqual(needed);
    expect(contrast(front[1], back[1])).toBeGreaterThanOrEqual(needed);
  });
});

test("the contrast calculation is right", () => {
  expect(contrast("#000000", "#ffffff")).toBeCloseTo(21);
  expect(contrast("#777777", "#ffffff")).toBeCloseTo(4.48, 2);
});

test("UI-03: only theme.css contains color values", () => {
  const files = globSync("src/**/*.{ts,tsx,css}").filter(
    (file) => !file.endsWith("theme.css"),
  );
  expect(files.length).toBeGreaterThan(5);

  const withColors = files.filter((file) =>
    /#[\da-f]{3,8}\b|\b(rgb|hsl|oklch|oklab|lab|lch)a?\(/i.test(
      readFileSync(file, "utf8"),
    ),
  );
  expect(withColors).toEqual([]);
});
