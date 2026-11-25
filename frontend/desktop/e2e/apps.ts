// The apps the desktop app's end-to-end tests run with. Galaxia comes with no app (DESIGN.md, "Apps: plan" E): every
// dashboard of the tests reads no index of apps (GALAXIA_APPS_INDEX empty), so a home's first run installs nothing and
// nothing reaches GitHub; a spec that drives the Browser app finds it where GALAXIA_BROWSER_APP says -- a clone of
// github.com/szeighami/galaxia-browser -- installed for its dashboards (AG_APPS_PATH), or is skipped, saying so.
import { mkdtempSync, symlinkSync } from "node:fs";
import os from "node:os";
import path from "node:path";

export const BROWSER_APP = process.env.GALAXIA_BROWSER_APP || "";
export const NO_BROWSER_APP =
  "set GALAXIA_BROWSER_APP to a clone of github.com/szeighami/galaxia-browser: the Browser app these tests drive";

let apps = "";
/** What a dashboard of the tests runs with: no index of apps; and, `browser`, the Browser app installed. */
export function appsEnv(browser = false): Record<string, string> {
  const out: Record<string, string> = { GALAXIA_APPS_INDEX: "" };
  if (browser && BROWSER_APP) {
    if (!apps) {
      apps = mkdtempSync(path.join(os.tmpdir(), "galaxia-e2e-apps-"));
      symlinkSync(path.resolve(BROWSER_APP), path.join(apps, "browser"));
    }
    out.AG_APPS_PATH = apps;
  }
  return out;
}
