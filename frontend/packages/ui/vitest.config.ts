// The UI library's tests: Vitest, in jsdom, as the page's are.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // (testTimeout: 20 s for a test drawn in jsdom, as the page's and the apps' panels' have: their 5 s default missed
  // by real work on a loaded machine)
  test: { include: ["src/**/*.test.{ts,tsx}"], environment: "jsdom", testTimeout: 20_000 },
});
