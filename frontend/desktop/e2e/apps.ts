// The apps the desktop app's end-to-end tests run with. Galaxia comes with no app (DESIGN.md, "Apps: plan" E): every
// platform of the tests reads no index of apps (GALAXIA_APPS_INDEX empty), so a home's first run installs nothing and
// nothing reaches GitHub; a spec that drives the Browser app finds it where GALAXIA_BROWSER_APP says -- a clone of
// github.com/galaxia-hq/galaxia-browser -- and one that types in Notes where GALAXIA_NOTES_APP says (a clone of
// github.com/galaxia-hq/galaxia-notes), installed for its platforms (GALAXIA_APPS_PATH), or is skipped, saying so.
import { mkdtempSync, symlinkSync } from "node:fs";
import os from "node:os";
import path from "node:path";

export const BROWSER_APP = process.env.GALAXIA_BROWSER_APP || "";
export const NO_BROWSER_APP =
  "set GALAXIA_BROWSER_APP to a clone of github.com/galaxia-hq/galaxia-browser: the Browser app these tests drive";
export const NOTES_APP = process.env.GALAXIA_NOTES_APP || "";
export const NO_NOTES_APP =
  "set GALAXIA_NOTES_APP to a clone of github.com/galaxia-hq/galaxia-notes: the Notes app this test types in";
const CLONES = { browser: BROWSER_APP, notes: NOTES_APP };
type App = keyof typeof CLONES;

const folders = new Map<string, string>();
/** What a platform of the tests runs with: no index of apps; and the apps named installed (`true`: the Browser). */
export function appsEnv(apps: boolean | App[] = []): Record<string, string> {
  const asked: App[] = apps === true ? ["browser"] : apps === false ? [] : apps;
  const named = asked.filter((a) => CLONES[a]);
  const out: Record<string, string> = { GALAXIA_APPS_INDEX: "" };
  if (!named.length) return out;
  const key = named.join(",");
  if (!folders.has(key)) {
    const dir = mkdtempSync(path.join(os.tmpdir(), "galaxia-e2e-apps-"));
    for (const a of named) symlinkSync(path.resolve(CLONES[a]), path.join(dir, a));
    folders.set(key, dir);
  }
  out.GALAXIA_APPS_PATH = folders.get(key)!;
  return out;
}
