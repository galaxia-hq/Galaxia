// The panels of the first party apps Galaxia ships (apps/<name>/panel, each a package of the workspace: Vite), built
// into their dist/ -- what the browser tests' dashboards serve them from, as page_build.py builds them with the page.
// Run by scripts/e2e.mjs once for every engine, and by playwright.config.ts's webServer when nothing built them.
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const APPS = path.resolve(import.meta.dirname, "../../../apps");
for (const name of fs.existsSync(APPS) ? fs.readdirSync(APPS).sort() : []) {
  const panel = path.join(APPS, name, "panel");
  if (!fs.existsSync(path.join(panel, "package.json"))) continue;
  const vite = path.join(panel, "node_modules/vite/bin/vite.js");
  if (spawnSync(process.execPath, [vite, "build", "--logLevel", "warn"], { cwd: panel, stdio: "inherit" }).status !== 0)
    process.exit(1);
}
