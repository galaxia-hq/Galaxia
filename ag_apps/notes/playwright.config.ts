// Notes' browser tests, as an app's own repository runs them (application_layer/testing/README.md): a dashboard of
// an installed Galaxia, on its test home, with this folder installed as an app and no other (`serve --app .`), and
// Galaxia's Playwright helpers linked in at e2e/galaxia (`e2e_path --link`). GALAXIA_PYTHON: the Python Galaxia is
// installed in (default python3); GALAXIA_E2E_PORT: the first dashboard's port (one an engine: this, and the two
// after it).
//
// A test that can't run in an engine skips it there, saying why (`skipIn`):
//   Firefox           a test's own paste or copy (an untrusted ClipboardEvent's clipboard is empty there): four of
//                     notes-pictures.spec, notes-select.spec's ⌘A copy, notes-tables.spec's copy, notes-undo.spec's cut;
//                     notes-spelling.spec's "only as the user clicks" (Firefox's user activation outlasts the test's
//                     wait; the spellchecker is the desktop app's, Chromium's)
import { defineConfig, devices } from "@playwright/test";
import { execFileSync } from "node:child_process";

const PYTHON = process.env.GALAXIA_PYTHON || "python3";
const PORT = Number(process.env.GALAXIA_E2E_PORT || 47931);
execFileSync(PYTHON, ["-m", "application_layer.testing.e2e_path", "--link", "e2e/galaxia"]);

const USE = {
  viewport: { width: 1300, height: 900 },
  locale: "en-US",
  timezoneId: "UTC",
  trace: "retain-on-failure" as const,
};
// A dashboard, on a home of its own, for each engine (PORT, PORT + 1, PORT + 2): the notebook one engine's tests write in
// is not the next's (a page made with the same ids, a line's conversation, as frontend/'s browser tests have it).
const ENGINES = [
  ["chromium", { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL || undefined }],
  ["firefox", devices["Desktop Firefox"]],
  ["webkit", devices["Desktop Safari"]],
] as const;

export default defineConfig({
  testDir: "e2e",
  workers: 1, // one dashboard, one home, an engine
  projects: ENGINES.map(([name, device], i) => ({
    name,
    use: { ...device, ...USE, baseURL: `http://127.0.0.1:${PORT + i}` },
  })),
  webServer: ENGINES.map((_, i) => ({
    command: `${PYTHON} -m application_layer.testing.serve --app . --port ${PORT + i}`,
    url: `http://127.0.0.1:${PORT + i}/api/home`,
    reuseExistingServer: false,
    timeout: 120_000,
    stdout: "ignore" as const,
    stderr: "pipe" as const,
  })),
});
