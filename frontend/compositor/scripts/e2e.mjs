// `pnpm e2e`: the browser tests (playwright.config.ts) -- in each engine, Chromium, Firefox and WebKit, each engine's
// four projects (the host's tests, the host's with no app, the platform's own and a first run's) -- as one Playwright
// run: what the platforms serve built first, once (scripts/e2e-build.mjs; AG_E2E_BUILT tells the config's globalSetup
// it is), then every test spread over the run's workers, each worker on a platform of its own, started for it on a
// fresh home at ports of its own (e2e/platforms.ts), so what one worker's tests mark seen or open reaches no other's.
// At the end, each engine's count of tests passed, failed, flaky and skipped, and the title of each that failed (from
// the run's JSON report: playwright-report/e2e.json -- chosen.json where projects are named, as before); the HTML
// report, where there is one (the config's, on CI), in playwright-report/html/.
//
//   --workers N, -j N        that many workers at once (default: the config's -- E2E_WORKERS, else 2 on CI, else
//                            min(4, cores / 2)); each is a browser and a platform
//   --engine E               that engine's four projects alone (chromium, firefox, webkit; again for another)
//   --platform ts|python     the platform the tests run on (GALAXIA_E2E_PLATFORM; default the TypeScript one, or the
//                            command GALAXIA_TEST_SERVER names if set)
//   e2e/list.spec.ts ...     those spec files alone (Playwright's file filters: a path, or part of one)
//
// Everything else goes to `playwright test` as it is (--project=webkit, --update-snapshots=changed, --grep ...).
// E2E_SERIAL and E2E_AT_ONCE (engines one after the other, or so many at once, each a run of its own with one worker)
// are gone: the engines share the one run's workers.
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { buildForE2E } from "./e2e-build.mjs";

const ENGINES = ["chromium", "firefox", "webkit"];
const KINDS = ["", "-bare", "-platform", "-fresh"];
const HERE = path.resolve(import.meta.dirname, ".."); // frontend/compositor
const REPORT = path.join(HERE, "playwright-report");

/** The command line: what is ours taken out (--engine, --platform), the rest Playwright's. */
function parsed(argv) {
  const engines = [];
  let platform = null;
  const rest = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const eq = a.startsWith("--") ? a.indexOf("=") : -1;
    const [flag, inline] = eq > 0 ? [a.slice(0, eq), a.slice(eq + 1)] : [a, null];
    if (flag !== "--engine" && flag !== "--platform") {
      rest.push(a);
      continue;
    }
    const value = inline ?? argv[++i];
    if (!value) throw new Error(`${flag}: a value`);
    if (flag === "--engine") {
      if (!ENGINES.includes(value)) throw new Error(`--engine ${value}: one of ${ENGINES.join(", ")}`);
      engines.push(value);
    } else {
      if (value !== "ts" && value !== "python") throw new Error(`--platform ${value}: ts or python`);
      platform = value;
    }
  }
  return { engines, platform, rest };
}

let args;
try {
  args = parsed(process.argv.slice(2));
} catch (err) {
  console.error(`e2e: ${err.message}`);
  process.exit(2);
}
if (args.platform) process.env.GALAXIA_E2E_PLATFORM = args.platform;

if (!buildForE2E()) process.exit(1);
fs.mkdirSync(REPORT, { recursive: true });
// (one report a run; those of runs before, one per engine among them, removed: a reader of every report there --
// tests/selection's judge -- reads this run's alone)
const named = args.rest.some((a) => a === "--project" || a.startsWith("--project="));
for (const old of ["e2e", "chosen", ...ENGINES]) fs.rmSync(path.join(REPORT, `${old}.json`), { force: true });
const json = path.join(REPORT, named ? "chosen.json" : "e2e.json");

const projects = args.engines.flatMap((e) => KINDS.map((k) => `--project=${e}${k}`));
const cli = path.join(HERE, "node_modules/@playwright/test/cli.js");
const start = Date.now();
const child = spawn(process.execPath, [cli, "test", ...projects, ...args.rest], {
  cwd: HERE,
  stdio: "inherit",
  env: {
    ...process.env,
    AG_E2E_BUILT: "1",
    AG_E2E_JSON: json,
    PLAYWRIGHT_HTML_OUTPUT_DIR: path.join(REPORT, "html"),
  },
});
// (a Ctrl-C reaches Playwright as the terminal's: it stops its workers, and each its platform; a SIGTERM is passed on)
process.on("SIGINT", () => {});
process.on("SIGTERM", () => child.kill("SIGTERM"));
const [status, signal] = await new Promise((done) => child.on("close", (...got) => done(got)));
const took = Date.now() - start;

const minutes = (ms) => `${Math.floor(Math.round(ms / 1000) / 60)}m ${Math.round(ms / 1000) % 60}s`;

/** What the run's JSON report says, by engine: its counts, and the title of each test that failed (or passed only on
 * a retry). */
function summary() {
  let report;
  try {
    report = JSON.parse(fs.readFileSync(json, "utf8"));
  } catch {
    return [`${status === 0 ? "passed" : `failed, ${signal || `exit ${status}`}`}; no report of its tests`];
  }
  const by = new Map();
  const of = (project) => {
    const engine = project.split("-")[0];
    if (!by.has(engine)) by.set(engine, { passed: 0, failed: [], flaky: [], skipped: 0 });
    return by.get(engine);
  };
  const walk = (suite, titles) => {
    for (const spec of suite.specs || [])
      for (const t of spec.tests) {
        const title = `[${t.projectName}] ${spec.file}:${spec.line} › ${[...titles, spec.title].join(" › ")}`;
        const e = of(t.projectName);
        if (t.status === "expected") e.passed++;
        else if (t.status === "unexpected") e.failed.push(title);
        else if (t.status === "flaky") e.flaky.push(title);
        else if (t.status === "skipped") e.skipped++;
      }
    for (const s of suite.suites || []) walk(s, [...titles, s.title]);
  };
  for (const file of report.suites || []) walk(file, []);
  const lines = [];
  for (const [engine, e] of [...by].sort(([a], [b]) => ENGINES.indexOf(a) - ENGINES.indexOf(b)))
    lines.push(
      `${engine}: ${e.passed} passed, ${e.failed.length} failed, ${e.flaky.length} flaky, ${e.skipped} skipped`,
      ...e.failed.map((t) => `  failed  ${t}`),
      ...e.flaky.map((t) => `  flaky   ${t}`),
    );
  lines.push(...(report.errors || []).map((e) => `  error   ${(e.message || "").split("\n")[0]}`));
  if (status !== 0 && !lines.some((l) => l.startsWith("  "))) lines.push(`  failed, ${signal || `exit ${status}`}`);
  return lines;
}

console.log(`\n==== summary (${minutes(took)}, ${status === 0 ? "passed" : "FAILED"})`);
console.log(summary().join("\n"));
process.exit(status === 0 ? 0 : 1);
