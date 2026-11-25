// The panel kit's tests: Vitest, in jsdom -- the kit as build.mjs makes it, loaded as a panel loads it.
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: { include: ["src/**/*.test.ts"], environment: "jsdom" },
});
