// The panel kit's tests: Vitest, in jsdom -- the kit as build.mjs makes it, loaded as a panel loads it.
import { defineConfig } from "vitest/config";

export default defineConfig({
  // (testTimeout: 20 s for a test drawn in jsdom, as the page's and the apps' panels' have: their 5 s default missed
  // by real work on a loaded machine)
  test: { include: ["src/**/*.test.ts"], environment: "jsdom", testTimeout: 20_000 },
});
