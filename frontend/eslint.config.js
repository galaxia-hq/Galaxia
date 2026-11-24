// Lint for the dashboard's front end, with the import rules between its folders (application_layer/dashboard/DESIGN.md, "Rules"):
// core/ imports no feature; a feature imports core/ and itself, not another feature -- what it calls of another is that
// feature's part of core/features/ -- and the app's own files (main.tsx, styles.ts, app/: the App, its one root, what
// starts the page, and app/links/, what it hands down to the list, Chat and the layout) put them together.
import js from "@eslint/js";
import boundaries from "eslint-plugin-boundaries";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  // (src/core/api/types.gen.ts: generated from the server's schema by scripts/gen-types.mjs, over max-lines by far;
  // desktop/: the desktop app, with its own checks)
  { ignores: ["node_modules/", "test-results/", "playwright-report/", "src/core/api/types.gen.ts", "desktop/"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  { files: ["src/**/*.{ts,tsx}"], ...reactHooks.configs.flat["recommended-latest"] },
  {
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    rules: { "max-lines": ["error", { max: 500, skipBlankLines: true, skipComments: true }] },
  },
  // One React root in the page (src/main.tsx): every other part React draws is a mount of it (core/ui/mounts.tsx). A
  // test's own root may be made where the test needs one.
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/main.tsx", "src/vitest.setup.tsx", "src/**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          paths: [
            {
              name: "react-dom/client",
              message:
                "The page has one React root (src/main.tsx): draw into a node with core/ui/mounts.tsx's mountIn.",
            },
          ],
        },
      ],
    },
  },
  {
    files: ["src/**/*.{ts,tsx}"],
    plugins: { boundaries },
    settings: {
      "import/resolver": { node: { extensions: [".ts", ".tsx", ".js"] } },
      "boundaries/elements": [
        { type: "core", pattern: "src/core" },
        { type: "feature", pattern: "src/features/*", capture: ["name"] },
        { type: "app", pattern: "src/*.{ts,tsx}" },
        // the App: the page's one React root, its providers, what starts the page, what it hands down (src/app/)
        { type: "app", pattern: "src/app" },
      ],
    },
    rules: {
      "boundaries/dependencies": [
        "error",
        {
          default: "disallow",
          policies: [
            { from: { element: { type: "core" } }, allow: { to: { element: { type: "core" } } } },
            { from: { element: { type: "feature" } }, allow: { to: { element: { type: "core" } } } },
            {
              from: { element: { type: "app" } },
              allow: { to: { element: { types: { anyOf: ["core", "feature", "app"] } } } },
            },
            { allow: { to: { module: { origin: "external" } } } },
          ],
        },
      ],
    },
  },
);
