import { availableParallelism } from "node:os";
import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["./tests/setup.ts"],
    // Tests that type a lot take longer than the usual 5 seconds on a busy computer.
    testTimeout: 15_000,
    // Seven at a time were hardly faster than four, but gave up waiting on a computer that had
    // slowed down. One is left free for the rest, as usual.
    maxWorkers: Math.min(4, Math.max(1, availableParallelism() - 1)),
  },
});
