// Browser tests of the dashboard (application_layer/dashboard/DESIGN.md, step A0): the page as a reader uses it, on a home of
// recorded sessions (tests/web_home.py) that the dashboard serves for the run, at a fixed clock and zone so every
// run draws the same page -- in each of the three engines: Chromium (Chrome's, the desktop app's), Firefox, and WebKit
// (Safari's). Screenshots are kept per platform, Chromium's only: the other engines draw the same page with their own
// fonts' rendering, a pixel off here and there, so their projects ignore screenshots (and check the rest of each test).
//
//   pnpm e2e                      run them in each engine, one after the other, each on dashboards of its own started
//                                 for it (scripts/e2e.mjs): what one engine's run marks seen or opens does not carry
//                                 to the next (AG_PYTHON: the Python with ag's dependencies; default python3)
//   pnpm e2e --project=webkit     in one (chromium, firefox, webkit: the host's tests; chromium-apps, firefox-apps,
//                                 webkit-apps: the apps' own; chromium-bare, ...: the host with no app)
//   pnpm e2e:update               write the screenshots again, after a change meant to change them (Chromium's)
//   PW_CHANNEL=chrome pnpm e2e    Chromium's in the installed Google Chrome, without Playwright's own browser
//
// Playwright's Firefox and WebKit: `corepack pnpm exec playwright install firefox webkit`. A test that can't run in an
// engine for a reason outside the dashboard skips it there, saying why (`skipIn`, e2e/test.ts), or the one check that
// can't:
//   Firefox, WebKit   idle.spec (and long-lists.spec's layout count): layouts counted by Chrome's DevTools Protocol
//   Firefox           a test's own paste or copy (an untrusted ClipboardEvent's clipboard is empty there): browser.spec's
//                     address-bar paste, four of notes-pictures.spec, notes-select.spec's ⌘A copy, notes-tables.spec's
//                     copy, notes-undo.spec's cut; editor.spec's cursor back in a panel made anew (a frame's script may
//                     not take the keys from the page); notes-spelling.spec's "only as the user clicks" (Firefox's
//                     user activation outlasts the test's wait; the spellchecker is the desktop app's, Chromium's)
//   WebKit            latex-fold.spec's two focus checks (as Safari, a click gives a button no focus)
import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

const PORT = Number(process.env.AG_E2E_PORT || 47913);
const ROOT = path.resolve(import.meta.dirname, "..");
// Two dashboards, each on a home of its own: the host's (PORT), with the test apps alone (tests/apps/: Notepad, Scribe,
// Shelf), for the host's own tests -- none of the apps that came with Galaxia is there; and the apps' (PORT + 1), with
// those apps too, for their own specs still here (APP_SPECS: they move with their apps to repositories of their own).
const APPS_PORT = PORT + 1;
// and a third (PORT + 2) with no app at all, for the host's flows with none: BARE_SPECS
const BARE_PORT = PORT + 2;
const BARE_SPECS = [/\/no-apps\.spec\.ts$/];
const APP_SPECS = [
  /\/notes(-[a-z]+)?\.spec\.ts$/,
  /\/(slack|paper-news|browser|files|latex-fold)\.spec\.ts$/,
  /\/editor(-send|-keys)?\.spec\.ts$/,
];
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
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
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
      testIgnore: [...APP_SPECS, ...BARE_SPECS],
      use: { ...device, ...USE, baseURL: `http://127.0.0.1:${PORT}` },
      outputDir: `test-results/${engine}`,
      ignoreSnapshots,
    },
    {
      name: `${engine}-apps`,
      testMatch: APP_SPECS,
      use: { ...device, ...USE, baseURL: `http://127.0.0.1:${APPS_PORT}` },
      outputDir: `test-results/${engine}-apps`,
      ignoreSnapshots,
    },
    {
      name: `${engine}-bare`,
      testMatch: BARE_SPECS,
      use: { ...device, ...USE, baseURL: `http://127.0.0.1:${BARE_PORT}` },
      outputDir: `test-results/${engine}-bare`,
      ignoreSnapshots: true,
    },
  ]),
  webServer: [
    {
      // the page built first (frontend/'s build, which the dashboards serve), then served on a home with the test apps
      command: `cd frontend && "${process.execPath}" node_modules/vite/bin/vite.js build --logLevel warn && cd .. && ${
        process.env.AG_PYTHON || "python3"
      } tests/web_home.py --serve ${PORT} --no-builtins`,
      cwd: ROOT,
      env: { PYTHONPATH: ROOT },
      url: `http://127.0.0.1:${PORT}/api/home`,
      reuseExistingServer: false, // a fresh home each run: what a run marks seen or opens does not carry to the next
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      // the apps' own specs' home: the apps that came with Galaxia too
      command: `${process.env.AG_PYTHON || "python3"} tests/web_home.py --serve ${APPS_PORT}`,
      cwd: ROOT,
      env: { PYTHONPATH: ROOT },
      url: `http://127.0.0.1:${APPS_PORT}/api/home`,
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      // no app at all: AG_APPS_PATH empty, none of the apps that came with Galaxia (the harness's serve, no --app)
      command: `${process.env.AG_PYTHON || "python3"} -m application_layer.testing.serve --port ${BARE_PORT}`,
      cwd: ROOT,
      env: { PYTHONPATH: ROOT, AG_APPS_PATH: "" },
      url: `http://127.0.0.1:${BARE_PORT}/api/home`,
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
  ],
});
