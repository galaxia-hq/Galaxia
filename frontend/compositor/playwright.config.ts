// Browser tests of the dashboard (application_layer/server/DESIGN.md, step A0): the page as a reader uses it, on a home of
// recorded sessions (tests/web_home.py) that the dashboard serves for the run, at a fixed clock and zone so every
// run draws the same page -- in each of the three engines: Chromium (Chrome's, the desktop app's), Firefox, and WebKit
// (Safari's). Screenshots are kept per platform, Chromium's only: the other engines draw the same page with their own
// fonts' rendering, a pixel off here and there, so their projects ignore screenshots (and check the rest of each test).
//
//   pnpm e2e                      run them in each engine, the three at once, each on dashboards of its own started
//                                 for it at ports of its own (scripts/e2e.mjs): what one engine's run marks seen or
//                                 opens does not reach another (AG_PYTHON: the Python with ag's dependencies; default
//                                 python3). E2E_SERIAL=1: one engine after the other
//   pnpm e2e --project=webkit     in one (chromium, firefox, webkit: the host's tests; chromium-bare, ...: the host
//                                 with no app). Each app's own browser tests are in its repository, and the file
//                                 editor's in galaxia-fileedit's
//   pnpm e2e:update               write the screenshots again, after a change meant to change them (Chromium's)
//   PW_CHANNEL=chrome pnpm e2e    Chromium's in the installed Google Chrome, without Playwright's own browser
//
// Playwright's Firefox and WebKit: `corepack pnpm exec playwright install firefox webkit`. A test that can't run in an
// engine for a reason outside the dashboard skips it there, saying why (`skipIn`, e2e/test.ts), or the one check that
// can't:
//   Firefox, WebKit   idle.spec (and long-lists.spec's layout count): layouts counted by Chrome's DevTools Protocol
import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

const PORT = Number(process.env.AG_E2E_PORT || 47913);
const ROOT = path.resolve(import.meta.dirname, "../..");
// Two dashboards, each on a home of its own: the host's (PORT), with the test apps alone (tests/apps/: Notepad, Scribe,
// Shelf), for the host's own tests; and one (PORT + 2) with no app at all, for the host's flows with none: BARE_SPECS.
// Neither reads Galaxia's index of apps (GALAXIA_APPS_INDEX empty): their first run installs nothing, from nowhere
const BARE_PORT = PORT + 2;
const BARE_SPECS = [/\/no-apps\.spec\.ts$/];
// And one (PORT + 4) for the platform's own: what apps add to the shared screen and dragging between them (protocol
// 1.4) -- Beacon (tests/platform_apps/), whose palette's button would show on every other test's page -- and the screen's
// own places, each a first party app's (tests/first_party_apps/: found where they are, first party as a test makes one)
const PLATFORM_PORT = PORT + 4;
const PLATFORM_SPECS = [/\/platform-[^/]*\.spec\.ts$/];
const FIRST_PARTY = path.join(ROOT, "tests", "first_party_apps");
// And one (PORT + 6) on a home as a first run finds it -- no group, no actor, no model set (the harness's serve --empty)
// -- for the page's first run: FRESH_SPECS
const FRESH_PORT = PORT + 6;
const FRESH_SPECS = [/\/fresh-[^/]*\.spec\.ts$/];
// what every engine's page is: the same size, place and clock
const USE = {
  viewport: { width: 1300, height: 900 },
  deviceScaleFactor: 1,
  locale: "en-US",
  timezoneId: "UTC",
  trace: "retain-on-failure" as const,
};

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1, // one dashboard, one home: tests that change it (panes, settings) run one at a time
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [
    ["list"],
    ...(process.env.CI ? [["html", { open: "never" }] as const] : []),
    // (as JSON too, where scripts/e2e.mjs says: what it sums up of each engine's run at the end)
    ...(process.env.AG_E2E_JSON ? [["json", { outputFile: process.env.AG_E2E_JSON }] as const] : []),
  ],
  expect: { toHaveScreenshot: { maxDiffPixelRatio: 0.01, animations: "disabled", caret: "hide" } },
  // (the screenshots' names as before there were projects: Chromium's alone are kept)
  snapshotPathTemplate: "{snapshotDir}/{testFileDir}/{testFileName}-snapshots/{arg}{-snapshotSuffix}{ext}",
  projects: (
    [
      ["chromium", { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL || undefined }, false],
      ["firefox", devices["Desktop Firefox"], true],
      ["webkit", devices["Desktop Safari"], true],
    ] as const
  ).flatMap(([engine, device, ignoreSnapshots]) => [
    {
      name: engine,
      testIgnore: [...BARE_SPECS, ...PLATFORM_SPECS, ...FRESH_SPECS],
      use: { ...device, ...USE, baseURL: `http://127.0.0.1:${PORT}` },
      outputDir: `test-results/${engine}`,
      ignoreSnapshots,
    },
    {
      name: `${engine}-bare`,
      testMatch: BARE_SPECS,
      use: { ...device, ...USE, baseURL: `http://127.0.0.1:${BARE_PORT}` },
      outputDir: `test-results/${engine}-bare`,
      ignoreSnapshots: true,
    },
    {
      name: `${engine}-platform`,
      testMatch: PLATFORM_SPECS,
      use: { ...device, ...USE, baseURL: `http://127.0.0.1:${PLATFORM_PORT}` },
      outputDir: `test-results/${engine}-platform`,
      ignoreSnapshots: true,
    },
    {
      name: `${engine}-fresh`,
      testMatch: FRESH_SPECS,
      use: { ...device, ...USE, baseURL: `http://127.0.0.1:${FRESH_PORT}` },
      outputDir: `test-results/${engine}-fresh`,
      ignoreSnapshots: true,
    },
  ]),
  webServer: [
    {
      // the page, the panel kit and the shipped apps' panels built first (what the dashboards serve: the page's build,
      // frontend/packages/kit's, apps/chat/panel's, apps/settings/panel's, apps/monitor/panel's and
      // apps/launcher/panel's) -- unless scripts/e2e.mjs built them, once for every engine's run (AG_E2E_BUILT) -- then
      // served on a home with the test apps
      command: `${
        process.env.AG_E2E_BUILT
          ? ""
          : `cd frontend/compositor && "${process.execPath}" node_modules/vite/bin/vite.js build --logLevel warn && "${
              process.execPath
            }" ../packages/kit/build.mjs && cd ../../apps/chat/panel && "${
              process.execPath
            }" node_modules/vite/bin/vite.js build --logLevel warn && cd ../../settings/panel && "${
              process.execPath
            }" node_modules/vite/bin/vite.js build --logLevel warn && cd ../../monitor/panel && "${
              process.execPath
            }" node_modules/vite/bin/vite.js build --logLevel warn && cd ../../launcher/panel && "${
              process.execPath
            }" node_modules/vite/bin/vite.js build --logLevel warn && cd ../../.. && `
      }${process.env.AG_PYTHON || "python3"} tests/web_home.py --serve ${PORT}`,
      cwd: ROOT,
      env: { PYTHONPATH: ROOT, GALAXIA_APPS_INDEX: "" },
      url: `http://127.0.0.1:${PORT}/api/home`,
      reuseExistingServer: false, // a fresh home each run: what a run marks seen or opens does not carry to the next
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      // no app at all: AG_APPS_PATH empty (the harness's serve, no --app)
      command: `${process.env.AG_PYTHON || "python3"} -m application_layer.testing.serve --port ${BARE_PORT}`,
      cwd: ROOT,
      env: { PYTHONPATH: ROOT, AG_APPS_PATH: "", GALAXIA_APPS_INDEX: "" },
      url: `http://127.0.0.1:${BARE_PORT}/api/home`,
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      // Beacon installed; the slots' first party apps found where they are
      command: `${process.env.AG_PYTHON || "python3"} -m application_layer.testing.serve --port ${PLATFORM_PORT} --app tests/platform_apps/beacon`,
      cwd: ROOT,
      env: {
        PYTHONPATH: ROOT,
        AG_APPS_PATH: FIRST_PARTY,
        GALAXIA_FIRST_PARTY_APPS: FIRST_PARTY,
        GALAXIA_APPS_INDEX: "",
      },
      url: `http://127.0.0.1:${PLATFORM_PORT}/api/home`,
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      // a home as a first run finds it: no group, no model set; Galaxia's own apps alone
      command: `${process.env.AG_PYTHON || "python3"} -m application_layer.testing.serve --port ${FRESH_PORT} --empty`,
      cwd: ROOT,
      env: { PYTHONPATH: ROOT, AG_APPS_PATH: "", GALAXIA_APPS_INDEX: "" },
      url: `http://127.0.0.1:${FRESH_PORT}/api/home`,
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
  ],
});
