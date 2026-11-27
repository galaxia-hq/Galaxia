// Monitor's panel (apps/monitor: every actor's latest turn, a first party app's panel in the overlay slot): built into
// dist/, which its manifest's [panel] entry names (dist/index.html) and the server serves on the app's own origin --
// with the panel kit at /_galaxia/ (galaxia.js: its `galaxia`), which no build of this bundles. Its tests (Vitest,
// jsdom) as the page's.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  base: "./", // (served at the app's origin's root: its files beside index.html)
  build: { outDir: "dist", emptyOutDir: true },
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
    environment: "jsdom",
    passWithNoTests: true,
  },
});
