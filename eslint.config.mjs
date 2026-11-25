// Lint for the front end's workspace (pnpm-workspace.yaml): each package's TypeScript, `eslint .` in it (or `pnpm lint`
// here, every one). And the page's (frontend/compositor/) import rules between its folders
// (application_layer/dashboard/DESIGN.md, "Rules"): core/ imports no feature; a feature imports core/ and itself, not another feature -- what it calls of another is that
// feature's part of core/features/ -- and the app's own files (main.tsx, styles.ts, app/: the App, its one root, what
// starts the page, and app/links/, what it hands down to the list, Chat and the layout) put them together.
import js from "@eslint/js";
import boundaries from "eslint-plugin-boundaries";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

const ROOT = import.meta.dirname;
const PAGE = "frontend/compositor";

export default tseslint.config(
  // (the page's types.gen.ts: generated from the server's schema by its scripts/gen-types.mjs, over max-lines by far;
  // frontend/desktop/: the desktop app, with its own checks; and what is no package of the workspace's)
  {
    ignores: [
      "**/node_modules/",
      "**/test-results/",
      "**/playwright-report/",
      `${PAGE}/src/core/api/types.gen.ts`,
      "frontend/desktop/",
      "{ag,agent_layer,application_layer,harness_kit,home_kit,tests}/",
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  { files: [`${PAGE}/src/**/*.{ts,tsx}`], ...reactHooks.configs.flat["recommended-latest"] },
  {
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    rules: { "max-lines": ["error", { max: 500, skipBlankLines: true, skipComments: true }] },
  },
  // One React root in the page (src/main.tsx): every other part React draws is a mount of it (core/ui/mounts.tsx). A
  // test's own root may be made where the test needs one.
  {
    files: [`${PAGE}/src/**/*.{ts,tsx}`],
    ignores: [`${PAGE}/src/main.tsx`, `${PAGE}/src/vitest.setup.tsx`, `${PAGE}/src/**/*.test.{ts,tsx}`],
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
    files: [`${PAGE}/src/**/*.{ts,tsx}`],
    plugins: { boundaries },
    settings: {
      "boundaries/root-path": ROOT, // (its patterns from here, wherever ESLint runs)
      "import/resolver": { node: { extensions: [".ts", ".tsx", ".js"] } },
      "boundaries/elements": [
        { type: "core", pattern: `${PAGE}/src/core` },
        { type: "feature", pattern: `${PAGE}/src/features/*`, capture: ["name"] },
        { type: "app", pattern: `${PAGE}/src/*.{ts,tsx}` },
        // the App: the page's one React root, its providers, what starts the page, what it hands down (src/app/)
        { type: "app", pattern: `${PAGE}/src/app` },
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
