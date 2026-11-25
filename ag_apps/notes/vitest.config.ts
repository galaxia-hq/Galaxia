// Notes' panel's own unit tests (tests/*.test.ts: its modules, as the browser runs them), with Vitest: `npm test`. Not
// its browser tests (e2e/, Playwright: `npm run e2e`), nor its backend's (tests/*.py, unittest).
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["tests/**/*.test.ts"],
    environment: "jsdom",
  },
});
