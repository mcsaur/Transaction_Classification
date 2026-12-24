import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// axe-core asks for a canvas to find fonts with icons. The test environment has none and would
// write a warning each time. The answer is the same.
HTMLCanvasElement.prototype.getContext = () => null;

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
  delete document.documentElement.dataset.theme;
  delete document.documentElement.dataset.mode;
});
