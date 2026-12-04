// Where apps are, read only (DESIGN.md, step 15, 15.2: the installer's finding; application_layer/installer/
// finding.py, its rules): each a folder holding an app.toml, in these, in order -- an app found in a later one wins its
// name:
//
//     GALAXIA_APPS_PATH     folders named in it (an app being written: the folder that holds its folder)
//     <home>/apps/          the home's own: what `galaxia apps install`, the Apps page and a new home's first run put
//                           there (the installer's writing, step 15.9)
//     SHIPPED               Galaxia's own, first party: last, so none is taken over by an app of the same name
//
// An app found is INSTALLED, and on in every group. An app whose manifest asks a newer protocol than this Galaxia
// speaks is found broken, saying why; so is a second first party app asking a slot of the screen's own another has
// (one app a slot, the first found keeping it -- but the overlay, which shows one of its apps at a time). One not
// first party asking one is found, its panel a task's (installing refuses it). First party: read from a folder of its
// own directly in SHIPPED -- or in one GALAXIA_FIRST_PARTY_APPS names (tests).
//
// Found once, then again (`refind`) as the Python server's app host's `find` found them: after an install, an update,
// an uninstall, a first run's app, and at each read of the catalog -- what changed since said (the names added, gone,
// changed: an app whose manifest is no longer the same), and, where anything did (an app, or a folder that can't load),
// the version one more and those that follow the apps told (apps/: a backend stopped; connections/http/: a port
// listened on).
import fs from "node:fs";
import path from "node:path";
import { isDeepStrictEqual } from "node:util";
import { MANIFEST_FILE as FILE, tooNew, type Manifest } from "@galaxia/protocol";
import { firstParty, loadManifest } from "@galaxia/protocol/node";
import type { Found, FoundChanges, InstalledApps } from "../interfaces/installer.ts";

export const PATH_ENV = "GALAXIA_APPS_PATH";

function real(p: string): string {
  try {
    return fs.realpathSync(p);
  } catch {
    return path.resolve(p);
  }
}

function isDir(p: string): boolean {
  try {
    return fs.statSync(p).isDirectory();
  } catch {
    return false;
  }
}

export class Finding implements InstalledApps {
  readonly home: string;
  readonly shipped: string;
  private env: NodeJS.ProcessEnv;
  private last: Found | null = null;
  private changes = 0;
  private foundOnce = false;
  private followers = new Set<(changed: FoundChanges) => void>();

  constructor(home: string, shipped: string, env: NodeJS.ProcessEnv = process.env) {
    this.home = home;
    this.shipped = shipped;
    this.env = env;
  }

  appsDir(): string {
    return path.join(this.home, "apps");
  }

  /** The folders apps are found in, in order. */
  searchPath(): string[] {
    const given = (this.env[PATH_ENV] || "").split(path.delimiter).filter(Boolean);
    return [...given, this.appsDir(), this.shipped];
  }

  /** Where an app's folder is: "home", "galaxia" or "path". */
  origin(folder: string): string {
    const parent = path.dirname(real(folder));
    if (parent === real(this.appsDir())) return "home";
    return parent === real(this.shipped) ? "galaxia" : "path";
  }

  /** Whether app `m` is first party (module doc): the interface's rule (galaxia_interface's capabilities.first_party),
   * given SHIPPED. */
  firstParty(m: Manifest): boolean {
    return firstParty(m, [this.shipped]);
  }

  /** The apps as found now: found once, and again after `forget()`. The first find is a change too, from none (the
   * Python host's `find` as it started: its version one once it found any app, or a broken one). */
  found(): Found {
    if (!this.last) {
      this.last = this.find();
      if (!this.foundOnce && (this.last.apps.size || this.last.broken.size)) this.changes += 1;
      this.foundOnce = true;
    }
    return this.last;
  }

  /** What was found forgotten: found again on the next look (an app installed or gone). */
  forget(): void {
    this.last = null;
  }

  /** The apps found again now (module doc) -> the names added, gone and changed since they were last found. */
  refind(): FoundChanges {
    const was = this.found();
    const now = this.find();
    const same = (n: string) => was.apps.has(n) && isDeepStrictEqual(was.apps.get(n), now.apps.get(n));
    const gone = [...was.apps.keys()].filter((n) => !now.apps.has(n)).sort();
    const changed = [...was.apps.keys()].filter((n) => now.apps.has(n) && !same(n)).sort();
    const added = [...now.apps.keys()].filter((n) => !was.apps.has(n)).sort();
    const brokenAlike = was.broken.size === now.broken.size && [...now.broken.keys()].every((f) => was.broken.has(f));
    this.last = now;
    const out = { added, gone, changed };
    if (added.length || gone.length || changed.length || !brokenAlike) {
      this.changes += 1;
      for (const fn of [...this.followers]) {
        try {
          fn(out);
        } catch {
          // (a follower's own failure is its own: the apps are found)
        }
      }
    }
    return out;
  }

  /** `fn` told each time the apps found change -> what stops it. */
  follow(fn: (changed: FoundChanges) => void): () => void {
    this.followers.add(fn);
    return () => this.followers.delete(fn);
  }

  /** One more each time the apps found change. */
  version(): number {
    return this.changes;
  }

  /** Every app in the search path (module doc). */
  find(): Found {
    const apps = new Map<string, Manifest>();
    const broken = new Map<string, string>();
    for (const root of this.searchPath()) {
      if (!isDir(root)) continue;
      for (const entry of fs.readdirSync(root).sort()) {
        const folder = path.join(root, entry);
        try {
          if (!fs.statSync(path.join(folder, FILE)).isFile()) continue;
        } catch {
          continue;
        }
        let m: Manifest;
        try {
          m = loadManifest(folder);
        } catch (err) {
          broken.set(folder, (err as Error).message);
          continue;
        }
        const newer = tooNew(m);
        if (newer) {
          broken.set(folder, newer);
          continue;
        }
        apps.set(m.name, m);
      }
    }
    const held = new Map<string, string>(); // a slot of the screen's own -> the first party app that has it
    for (const [name, m] of [...apps]) {
      if (m.slot === "panel" || m.slot === "overlay" || !this.firstParty(m)) continue;
      const had = held.get(m.slot);
      if (had !== undefined && had !== name) {
        broken.set(
          m.folder as string,
          `${m.label} asks for the screen's ${m.slot} slot, which ${had} has: one app a slot`,
        );
        apps.delete(name);
        continue;
      }
      held.set(m.slot, name);
    }
    return { apps, broken };
  }

  /** The names of the apps Galaxia ships, sorted. */
  shippedNames(): string[] {
    const names: string[] = [];
    if (!isDir(this.shipped)) return names;
    for (const entry of fs.readdirSync(this.shipped).sort()) {
      const folder = path.join(this.shipped, entry);
      if (!fs.existsSync(path.join(folder, FILE))) continue;
      try {
        names.push(loadManifest(folder).name);
      } catch {
        continue;
      }
    }
    return names.sort();
  }
}
