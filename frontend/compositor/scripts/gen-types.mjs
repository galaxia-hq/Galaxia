// The page's types of what the server answers (src/core/model/schema.gen.ts: those the page reads, PAGE_READS; Chat's
// panel's and the Sidebar's copies, whole; and @galaxia/ui's, the home and what it holds, HOME_READS -- what its rules,
// and the Groups, Monitor, Launcher and Notifications panels, read the home by), generated from the
// server's OpenAPI schema --
// FastAPI's, from each route's parameters and `response_model` (application_layer/server/models.py): `python -m application_layer.server
// --openapi`, no server started -- by openapi-typescript, and formatted as Prettier formats the rest. The page names
// them through core/model/types.ts, so a change of the server's that breaks what the page reads fails `tsc` where it is
// read (application_layer/server/DESIGN.md, B2).
//
//   pnpm gen:types      write the file
//   pnpm check:types    the file as it would be written compared with the one there: different, an error (CI's check)
//
// GALAXIA_PYTHON: the Python with the platform's dependencies (default python3). The schema is this checkout's: its root is
// put first on PYTHONPATH, whatever application_layer the Python has installed.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import openapiTS, { astToString } from "openapi-typescript";
import * as prettier from "prettier";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const OUT = path.resolve(import.meta.dirname, "../src/core/model/schema.gen.ts");
// the same, for Chat's panel (apps/chat/panel: the agent pane, a first party app's) and the Sidebar's (apps/sidebar/
// panel: the list), which read what their system calls answer -- the same models -- by the same names
const OUTS = [
  OUT,
  path.join(ROOT, "apps/chat/panel/src/core/api/types.gen.ts"),
  path.join(ROOT, "apps/sidebar/panel/src/core/api/types.gen.ts"),
];
// the home's, for @galaxia/ui (frontend/packages/ui: its home rules' types, home/types.ts, and the panels that read the
// home through it -- Groups, the Monitor, the Launcher, Notifications)
const HOME_OUT = path.join(ROOT, "frontend/packages/ui/src/home/types.gen.ts");
/** The schemas @galaxia/ui's copy holds: the home (home.watch's, /api/home) and an app found (apps.list's), with what
 * they refer to. */
const HOME_READS = ["Home", "AppListed"];
const HEAD = `// What the platform's routes answer, generated from the server's OpenAPI schema (application_layer/server/models.py) by
// scripts/gen-types.mjs: \`pnpm gen:types\` writes it again, and CI fails when it is stale. Not edited by hand: the page
// names these types through ./types.ts.
`;

function schema() {
  const env = { ...process.env, PYTHONPATH: [ROOT, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter) };
  const python = process.env.GALAXIA_PYTHON || "python3";
  const out = execFileSync(python, ["-m", "application_layer.server", "--openapi"], {
    cwd: ROOT,
    env,
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
  });
  return JSON.parse(out);
}

/** The schemas the page reads (src/core/model/types.ts names them): its file holds those and what they refer to alone --
 * no route's, none of what the page reads no more (an actor's views are Chat's panel's). */
const PAGE_READS = [
  "Failed",
  "Home",
  "HomePatch",
  "HomeChange",
  "Gatherer",
  "Actor",
  "Session",
  "AskView",
  "AppNotices",
  "Folder",
  "Tasks",
  "HarnessInfo",
  "AgentDetail",
  "Item",
  "Apps",
  "AppListed",
  "Instance",
];

/** The schema with its components' schemas `names` and those they refer to, on and on, alone; no paths. */
function only(full, names) {
  const all = full.components.schemas;
  const kept = new Set();
  const visit = (name) => {
    if (kept.has(name) || !all[name]) return;
    kept.add(name);
    const refs = JSON.stringify(all[name]).matchAll(/"#\/components\/schemas\/([^"]+)"/g);
    for (const [, ref] of refs) visit(ref);
  };
  names.forEach(visit);
  const schemas = Object.fromEntries(Object.entries(all).filter(([name]) => kept.has(name)));
  return { ...full, paths: {}, components: { schemas } };
}

async function generated(source) {
  // a field the schema does not require is optional (`?`), a default or not: the models fill nothing in
  const ast = await openapiTS(source, { defaultNonNullable: false });
  const options = { ...(await prettier.resolveConfig(OUT)), filepath: OUT };
  return prettier.format(HEAD + astToString(ast), options);
}

const full = schema();
const texts = new Map([
  [OUT, await generated(only(full, PAGE_READS))],
  ...(await Promise.all(OUTS.slice(1).map(async (out) => [out, await generated(full)]))),
  [HOME_OUT, await generated(only(full, HOME_READS))],
]);
if (process.argv.includes("--check")) {
  for (const out of texts.keys()) {
    const text = texts.get(out);
    const there = fs.existsSync(out) ? fs.readFileSync(out, "utf8") : "";
    if (there !== text) {
      console.error(
        `${path.relative(process.cwd(), out)} is not what the server's schema makes: run \`pnpm gen:types\` and commit it`,
      );
      process.exit(1);
    }
  }
} else {
  for (const out of texts.keys()) fs.writeFileSync(out, texts.get(out));
}
