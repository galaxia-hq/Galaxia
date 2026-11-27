// The Sidebar's panel (apps/sidebar: the list of actors, a first party app's panel in the side slot): built into
// dist/, which its manifest's [panel] entry names (dist/index.html) and the server serves on the app's own origin --
// with the panel kit at /_galaxia/ (galaxia.js: its `galaxia`), which no build of this bundles. Its tests (Vitest,
// jsdom) as the page's.
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vitest/config";
import { TOPICS } from "./src/frame/topics.ts";

/** The home's fields the list reads, written into the page's head (index.html), which asks them as the script loads. */
const topics: Plugin = {
  name: "sidebar-topics",
  transformIndexHtml: (html) => html.replace("__SIDEBAR_TOPICS__", JSON.stringify(TOPICS)),
};

export default defineConfig({
  plugins: [react(), topics],
  base: "./", // (served at the app's origin's root: its files beside index.html)
  build: { outDir: "dist", emptyOutDir: true },
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
    environment: "jsdom",
    passWithNoTests: true,
  },
});
