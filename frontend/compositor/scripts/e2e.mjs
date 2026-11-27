// `pnpm e2e`: the browser tests (playwright.config.ts) in each engine -- Chromium, Firefox, WebKit -- all three at once:
// each engine's run is the host's tests, the host's with no app, the platform's own and a first run's (four projects),
// on dashboards of its own, started for it on fresh homes (the config's webServer) at ports of its own (AG_E2E_PORT,
// default 47913, + 0, 10, 20), so what one engine's run marks seen or opens does not reach another, and each starts at
// the clock the tests hold the page at. Within a run the tests go one at a time, as its dashboards' home is shared
// (the config's workers: 1). The page and the panel kit are built once, first, for all of them (AG_E2E_BUILT: the
// config's webServer then serves that build rather than building again).
//
// Every engine runs, whether another failed; the exit is a failure if any did. Arguments go to each `playwright test`;
// one naming a project (`--project=webkit`) runs that one alone, its output here. Of runs going at once, each one's
// output goes to playwright-report/<engine>.log, its HTML report (where there is one: the config's, on CI) to
// playwright-report/<engine>/; at the end, each engine's count of tests passed, failed, flaky and skipped, and the
// title of each that failed (from playwright-report/<engine>.json).
//
//   E2E_SERIAL=1     one engine after the other, each one's output here as it goes (as before 2026-11-25; CI's)
//   E2E_AT_ONCE=2    at most two engines at once (1: as E2E_SERIAL)
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const ENGINES = ["chromium", "firefox", "webkit"];
const HERE = path.resolve(import.meta.dirname, ".."); // frontend/compositor
const REPORT = path.join(HERE, "playwright-report");
const args = process.argv.slice(2);
const named = args.some((a) => a === "--project" || a.startsWith("--project="));
const port = Number(process.env.AG_E2E_PORT || 47913);
const atOnce = process.env.E2E_SERIAL === "1" ? 1 : Math.max(1, Number(process.env.E2E_AT_ONCE) || ENGINES.length);
// the host's tests, the host's with no app at all, the platform's own (1.4: contributions, drags, slots) and a first
// run's (no group, no model set); each engine's dashboards 10 ports after the one before's (the config's four: its
// AG_E2E_PORT, + 2, + 4, + 6)
const runs = named
  ? [{ name: "chosen", projects: [], port }]
  : ENGINES.map((e, i) => ({
      name: e,
      projects: [`--project=${e}`, `--project=${e}-bare`, `--project=${e}-platform`, `--project=${e}-fresh`],
      port: port + 10 * i,
    }));
const toLogs = runs.length > 1 && atOnce > 1;
const cli = path.join(HERE, "node_modules/@playwright/test/cli.js");

// the page's build, the panel kit's and the shipped apps' panels (what the dashboards serve: every agent pane is Chat's,
// apps/chat; Settings', apps/settings; every actor full screen the Monitor's, apps/monitor; a new tab's page the
// Launcher's, apps/launcher), and the TypeScript backends: the test app's (Memo's, which the test home installs:
// tests/node_apps.py) and Chat's (apps/chat, Galaxia's own: page_build.py builds it with the page), once for every run
const CHAT = path.resolve(HERE, "../../apps/chat/panel");
const SETTINGS = path.resolve(HERE, "../../apps/settings/panel");
const MONITOR = path.resolve(HERE, "../../apps/monitor/panel");
const LAUNCHER = path.resolve(HERE, "../../apps/launcher/panel");
for (const [step, cwd] of [
  [["node_modules/vite/bin/vite.js", "build", "--logLevel", "warn"], HERE],
  [["../packages/kit/build.mjs"], HERE],
  [[path.join(CHAT, "node_modules/vite/bin/vite.js"), "build", "--logLevel", "warn"], CHAT],
  [[path.join(SETTINGS, "node_modules/vite/bin/vite.js"), "build", "--logLevel", "warn"], SETTINGS],
  [[path.join(MONITOR, "node_modules/vite/bin/vite.js"), "build", "--logLevel", "warn"], MONITOR],
  [[path.join(LAUNCHER, "node_modules/vite/bin/vite.js"), "build", "--logLevel", "warn"], LAUNCHER],
  [["../../tests/apps/memo/build.mjs"], HERE],
  [["../../apps/chat/backend/build.mjs"], HERE],
]) {
  if (spawnSync(process.execPath, step, { cwd, stdio: "inherit" }).status !== 0) process.exit(1);
}

fs.mkdirSync(REPORT, { recursive: true });

/** One engine's run -> its exit status, and how long it took. */
function run({ name, projects, port }) {
  const json = path.join(REPORT, `${name}.json`);
  fs.rmSync(json, { force: true });
  const log = toLogs ? fs.openSync(path.join(REPORT, `${name}.log`), "w") : null;
  console.log(
    toLogs
      ? `==== ${name}: started, output in ${path.relative(process.cwd(), path.join(REPORT, `${name}.log`))}`
      : `\n==== ${name}`,
  );
  const start = Date.now();
  const child = spawn(process.execPath, [cli, "test", ...projects, ...args], {
    cwd: HERE,
    stdio: log === null ? "inherit" : ["ignore", log, log],
    env: {
      ...process.env,
      AG_E2E_PORT: String(port),
      AG_E2E_BUILT: "1",
      AG_E2E_JSON: json,
      PLAYWRIGHT_HTML_OUTPUT_DIR: path.join(REPORT, name),
    },
  });
  return new Promise((resolve) => {
    child.on("close", (status, signal) => {
      if (log !== null) fs.closeSync(log);
      const took = Date.now() - start;
      if (toLogs) console.log(`==== ${name}: ${status === 0 ? "passed" : "FAILED"} (${minutes(took)})`);
      resolve({ name, json, ok: status === 0, why: signal || `exit ${status}`, took });
    });
  });
}

const minutes = (ms) => `${Math.floor(Math.round(ms / 1000) / 60)}m ${Math.round(ms / 1000) % 60}s`;

/** What a run's JSON report says: its counts, and the title of each test that failed (or passed only on a retry). */
function summary({ name, json, ok, why, took }) {
  const head = `${name} (${minutes(took)}):`;
  let report;
  try {
    report = JSON.parse(fs.readFileSync(json, "utf8"));
  } catch {
    return [`${head} ${ok ? "passed" : `failed, ${why}`}; no report of its tests`];
  }
  const failed = [];
  const flaky = [];
  const walk = (suite, titles) => {
    for (const spec of suite.specs || [])
      for (const t of spec.tests) {
        const title = `[${t.projectName}] ${spec.file}:${spec.line} › ${[...titles, spec.title].join(" › ")}`;
        if (t.status === "unexpected") failed.push(title);
        else if (t.status === "flaky") flaky.push(title);
      }
    for (const s of suite.suites || []) walk(s, [...titles, s.title]);
  };
  for (const file of report.suites || []) walk(file, []);
  const s = report.stats || {};
  const lines = [
    `${head} ${s.expected ?? 0} passed, ${s.unexpected ?? 0} failed, ${s.flaky ?? 0} flaky, ${s.skipped ?? 0} skipped`,
    ...failed.map((t) => `  failed  ${t}`),
    ...flaky.map((t) => `  flaky   ${t}`),
    ...(report.errors || []).map((e) => `  error   ${(e.message || "").split("\n")[0]}`),
  ];
  if (!ok && !failed.length && !(report.errors || []).length) lines.push(`  failed, ${why}`);
  return lines;
}

const done = [];
const waiting = [...runs];
await Promise.all(
  Array.from({ length: Math.min(atOnce, runs.length) }, async () => {
    for (let next; (next = waiting.shift());) done.push(await run(next));
  }),
);
done.sort((a, b) => runs.findIndex((r) => r.name === a.name) - runs.findIndex((r) => r.name === b.name));
console.log("\n==== summary");
for (const d of done) console.log(summary(d).join("\n"));
process.exit(done.every((d) => d.ok) ? 0 : 1);
