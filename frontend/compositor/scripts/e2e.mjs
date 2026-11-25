// `pnpm e2e`: the browser tests (playwright.config.ts) in each engine, one after the other -- Chromium, Firefox, WebKit --
// the host's tests, the editor's on the test app Filer and the host's with no app (three projects each), each run on dashboards of its own, started for it on fresh
// homes (the config's webServer), so what one engine's run
// marks seen or opens does not carry to the next, and each starts at the clock the tests hold the page at. Every engine
// runs, whether one before it failed; the exit is a failure if any did. Arguments go to each `playwright test`; one
// naming a project (`--project=webkit`) runs that one alone. The HTML report of each, where there is one, goes to
// playwright-report/<engine>/.
import { spawnSync } from "node:child_process";
import path from "node:path";

const ENGINES = ["chromium", "firefox", "webkit"];
const args = process.argv.slice(2);
const named = args.some((a) => a === "--project" || a.startsWith("--project="));
// the host's tests, the editor's on the test app Filer, and the host's with no app at all
const runs = named ? [[]] : ENGINES.map((e) => [`--project=${e}`, `--project=${e}-bare`, `--project=${e}-filer`]);
const cli = path.resolve(import.meta.dirname, "../node_modules/@playwright/test/cli.js");
let failed = 0;
for (const project of runs) {
  const engine = project.length ? project[0].slice("--project=".length) : "chosen";
  console.log(`\n==== ${engine}`);
  const got = spawnSync(process.execPath, [cli, "test", ...project, ...args], {
    stdio: "inherit",
    env: { ...process.env, PLAYWRIGHT_HTML_OUTPUT_DIR: path.join("playwright-report", engine) },
  });
  if (got.status !== 0) failed++;
}
process.exit(failed ? 1 : 0);
