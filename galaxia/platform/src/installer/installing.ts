// Installing and uninstalling apps (DESIGN.md, "Apps from outside"; step 15, 15.9 -- application_layer/installer/
// installing.py, its rules): what the platform's Apps page, a new home's first run and `galaxia apps install` (an
// agent's too) do on the disk. An app found is installed and on in every group (finding.ts); these change what is
// found. A home's apps are in its <home>/apps/.
//
//   stage(source)             a folder or a git URL -- or the name of an app of Galaxia's index, its source -- copied
//                             aside, into <home>/apps/.incoming/<id>, and its app.toml read with every check the
//                             manifest's reading makes -> Staged; a bad one is removed again: InstallError
//   staged(id)                a staged app, read again
//   install(id, update)       a staged app moved to <home>/apps/<name>/ (beside the data/ it may have there from
//                             before), with where it came from (SOURCE), and -- one with dependencies -- its own Python
//                             environment made there (the Python SDK's command: environment.ts) -> its Manifest;
//                             `update`: in place of the one there, its data/ kept
//   discard(id)               a staged app removed, not installed
//   uninstall(name, folder, data)   an app found in `folder` uninstalled: one installed in the home, its folder
//                             removed but its data/ (`data`: that too); one of GALAXIA_APPS_PATH's or Galaxia's own:
//                             InstallError, saying where
//   dataPath(name)            an app's data folder, <home>/apps/<name>/data (`dataFolder`: made)
//   source(folder)            where an installed app came from: {kind: "git"|"folder", source, commit, at}
//   latest(url)               a git source's newest commit (its HEAD), or null
//   index()                   Galaxia's index of apps to install (index.toml, shipped with the package;
//                             GALAXIA_APPS_INDEX names another, "" none): [{name, label, description, source, default,
//                             needs}]
//
// An app whose manifest asks a newer protocol than this Galaxia speaks is refused as it is staged, saying which; so is
// one asking a system capability, which only an app that comes with Galaxia may (`chat`), saying so. git runs as a
// process of its own (never a password prompt nobody sees), as pip does in the environment the SDK's command makes.
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  checkedOf,
  installRefusal,
  ManifestError,
  MANIFEST_FILE as FILE,
  pyRepr,
  tooNew,
  type Manifest,
} from "@galaxia/protocol";
import { truthy } from "../shared/arguments.ts";
import { firstParty, loadManifest, realpath } from "@galaxia/protocol/node";
import { parse as parseToml } from "smol-toml";
import type { Clock } from "../shared/clock.ts";
import { dumps } from "../shared/http_answers.ts";

export const INCOMING = ".incoming"; // <home>/apps/.incoming/<id>: staged apps, waiting to be installed
export const SOURCE = ".ag-installed.json"; // in an installed app's folder: where it came from, and when
export const KEEP = "data"; // an app's own files, in its folder: kept when it is uninstalled or updated
export const VENV = ".venv"; // an app's own Python environment, in its folder (the Python SDK's)
/** What a folder installed from is copied without, at every depth (shutil.ignore_patterns): its data (the app's own,
 * kept), what git and Python keep, and its node_modules -- a TypeScript app's backend runs as one built file. */
export const NOT_COPIED = ["data", ".git", "__pycache__", ".DS_Store", VENV, "node_modules"];
export const GIT_WAIT = 120; // seconds a clone may take
export const LS_WAIT = 20; // and `git ls-remote`
export const STALE = 24 * 3600; // a staged app older than this is removed when another is staged
const GIT_URL = /^(?:https?|ssh|git|file):\/\/|^[\p{L}\p{N}_.-]+@[\p{L}\p{N}_.-]+:|\.git\/?$/u;
const HOST_PATH = /^(?:github\.com|gitlab\.com|bitbucket\.org|codeberg\.org)\//;
export const INDEX_ENV = "GALAXIA_APPS_INDEX"; // set: the index read from this file instead ("" none)
/** what git says when it can't reach the host, and when the repository is private (or gone) -- so the user is told */
const NO_NETWORK =
  /could not resolve host|couldn't connect|failed to connect|connection timed out|network is unreachable|unable to access/i;
const NO_ACCESS =
  /repository not found|could not read username|authentication failed|permission denied|terminal prompts disabled|access denied|not authorized/i;

/** Why an app can't be staged, installed or uninstalled, in words the user reads. */
export class InstallError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "InstallError";
  }
}

export interface Staged {
  id: string;
  folder: string;
  manifest: Manifest;
  source: Record<string, unknown>;
}

/** An app of Galaxia's index. */
export interface IndexEntry {
  name: string;
  label: string;
  description: string;
  source: string;
  default: boolean;
  needs: string;
}

/** What a process said, and how it ended. */
export interface Ran {
  code: number | null;
  stdout: string;
  stderr: string;
}

/** A program run to its end, its words kept (`wait` seconds at most: then killed, `timedOut`); none there: ENOENT. */
export function run(
  argv: readonly string[],
  o: { wait: number; env?: NodeJS.ProcessEnv; cwd?: string },
): Promise<Ran & { timedOut: boolean }> {
  return new Promise((resolve, reject) => {
    const child = spawn(argv[0], argv.slice(1), {
      cwd: o.cwd,
      env: o.env,
      stdio: ["ignore", "pipe", "pipe"],
    });
    const out: Buffer[] = [];
    const err: Buffer[] = [];
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      child.kill("SIGKILL");
    }, o.wait * 1000);
    child.stdout.on("data", (b: Buffer) => out.push(b));
    child.stderr.on("data", (b: Buffer) => err.push(b));
    child.on("error", (e) => {
      clearTimeout(timer);
      reject(e);
    });
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({
        code,
        stdout: Buffer.concat(out).toString("utf8"),
        stderr: Buffer.concat(err).toString("utf8"),
        timedOut,
      });
    });
  });
}

/** os.path.expanduser, for "~" and "~/..." */
function expanduser(p: string): string {
  return p === "~" || p.startsWith("~/") ? os.homedir() + p.slice(1) : p;
}

function isDir(p: string): boolean {
  try {
    return fs.statSync(p).isDirectory();
  } catch {
    return false;
  }
}

function isFile(p: string): boolean {
  try {
    return fs.statSync(p).isFile();
  } catch {
    return false;
  }
}

function removeTree(p: string): void {
  try {
    fs.rmSync(p, { recursive: true, force: true });
  } catch {
    // (shutil.rmtree's ignore_errors)
  }
}

function lastLine(text: string): string {
  const lines = (text || "")
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l);
  return lines.length ? lines[lines.length - 1] : "";
}

/** A source that is a git repository's URL, as git takes it (a bare github.com/... gets https://); null: not one. */
export function gitUrl(source: string): string | null {
  const s = source.trim();
  if (HOST_PATH.test(s)) return "https://" + s;
  return GIT_URL.test(s) && !isDir(expanduser(s)) ? s : null;
}

/** Why git couldn't clone `url`, for the user: no network, no access (a private repository, or none there), else
 * git's own last words. */
export function gitFailed(url: string, said: string): string {
  const last = lastLine(said) || "it failed";
  if (NO_NETWORK.test(said || "")) return `couldn't reach ${url}: no network? (${last})`;
  if (NO_ACCESS.test(said || ""))
    return (
      `no access to ${url}: the repository is private or gone -- sign git in to its host (a credential ` +
      `helper, or \`gh auth login\`), then try again (${last})`
    );
  return `git couldn't clone ${url}: ${last}`;
}

/** The folder `from` copied to `to` as shutil.copytree(symlinks=True, ignore=NOT_COPIED) copies it: a link as a link,
 * what NOT_COPIED names left out at every depth, each file's mode and times kept. */
export function copyTree(from: string, to: string): void {
  fs.cpSync(from, to, {
    recursive: true,
    verbatimSymlinks: true,
    preserveTimestamps: true,
    errorOnExist: true,
    force: false,
    filter: (src) => src === from || !NOT_COPIED.includes(path.basename(src)),
  });
}

/** shutil.move: `src` renamed to `dst` -- into it, where `dst` is a folder (one there of that name: an Error). */
function move(src: string, dst: string): void {
  let to = dst;
  if (isDir(dst)) {
    to = path.join(dst, path.basename(src));
    if (fs.existsSync(to)) throw new Error(`Destination path '${to}' already exists`);
  }
  try {
    fs.renameSync(src, to);
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code !== "EXDEV") throw err;
    fs.cpSync(src, to, { recursive: true, verbatimSymlinks: true, preserveTimestamps: true });
    removeTree(src);
  }
}

/** What the installer does on the disk of a home (module doc). `env`: where GALAXIA_APPS_INDEX is read; `index`:
 * Galaxia's own index's file; `environment`: an app's own Python made (the SDK's command, environment.ts) -- its
 * failure an Error whose words the user reads. */
export class Installing {
  readonly home: string;
  readonly shipped: string;
  private clock: Clock;
  private env: NodeJS.ProcessEnv;
  private indexFile: string;
  private makeEnvironment: (folder: string) => Promise<void>;

  constructor(o: {
    home: string;
    shipped: string;
    clock: Clock;
    index: string;
    environment: (folder: string) => Promise<void>;
    env?: NodeJS.ProcessEnv;
  }) {
    this.home = o.home;
    this.shipped = o.shipped;
    this.clock = o.clock;
    this.indexFile = o.index;
    this.makeEnvironment = o.environment;
    this.env = o.env ?? process.env;
  }

  appsDir(): string {
    return path.join(this.home, "apps");
  }

  private incoming(id: string): string {
    if (!/^[0-9a-f]{32}$/.test(id || "")) throw new InstallError("no such staged app");
    return path.join(this.appsDir(), INCOMING, id);
  }

  /** `source` -- a folder, a git URL, or an app of the index by its name -- copied aside and its manifest read. */
  async stage(source: string): Promise<Staged> {
    if (!(source || "").trim()) throw new InstallError("say where the app is: a folder, or a git URL");
    const named = this.index().find((e) => e.name === source.trim());
    if (named && !isDir(expanduser(source.trim()))) source = named.source; // `galaxia apps install notes`
    this.sweep();
    const id = randomUUID().replace(/-/g, ""); // (uuid4().hex)
    const dest = this.incoming(id);
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    const url = gitUrl(source);
    let where: Record<string, unknown>;
    let m: Manifest;
    try {
      if (url) {
        const got = await this.git(["clone", "--depth", "1", "--quiet", url, dest], GIT_WAIT);
        if (got.code !== 0) throw new InstallError(gitFailed(url, got.stderr));
        const commit = (await this.git(["-C", dest, "rev-parse", "HEAD"], 10)).stdout.trim();
        removeTree(path.join(dest, ".git"));
        where = { kind: "git", source: url, commit };
      } else {
        const from = realpath(path.resolve(expanduser(source.trim())));
        if (!isDir(from)) throw new InstallError(`${source} isn't a folder or a git URL`);
        if (!isFile(path.join(from, FILE))) throw new InstallError(`${source}: no ${FILE} in it, so it isn't an app`);
        copyTree(from, dest);
        where = { kind: "folder", source: from, commit: "" };
      }
      try {
        m = loadManifest(dest);
      } catch (err) {
        if (err instanceof ManifestError) throw new InstallError(`${FILE}: ${err.message}`);
        throw err;
      }
      const newer = tooNew(m) || installRefusal(checkedOf(m), firstParty(m, [this.shipped])); // (never first party)
      if (newer) throw new InstallError(newer);
    } catch (err) {
      removeTree(dest);
      throw err;
    }
    fs.writeFileSync(path.join(dest, SOURCE), dumps({ ...where, at: this.clock.now() }));
    return { id, folder: dest, manifest: m, source: where };
  }

  /** A staged app, read again. */
  staged(id: string): Staged {
    const dest = this.incoming(id);
    if (!isFile(path.join(dest, FILE)))
      throw new InstallError("no such staged app (it was installed, discarded, or is a day old)");
    let m: Manifest;
    try {
      m = loadManifest(dest);
    } catch (err) {
      if (err instanceof ManifestError) throw new InstallError(`${FILE}: ${err.message}`);
      throw err;
    }
    return { id, folder: dest, manifest: m, source: this.source(dest) };
  }

  discard(id: string): void {
    removeTree(this.incoming(id));
  }

  /** The staged app moved into <home>/apps/<name>/ (module doc). Refused, unless `update`: one installed there. */
  async install(id: string, update = false): Promise<Manifest> {
    const st = this.staged(id);
    const name = st.manifest.name;
    const target = path.join(this.appsDir(), name);
    const there = isFile(path.join(target, FILE));
    if (there && !update) throw new InstallError(`${name} is installed already: update it instead`);
    if (update && !there) throw new InstallError(`${name} isn't installed, so there's nothing to update`);
    fs.mkdirSync(target, { recursive: true });
    if (there) clear(target);
    for (const entry of fs.readdirSync(st.folder))
      if (entry !== KEEP) move(path.join(st.folder, entry), path.join(target, entry));
    removeTree(st.folder);
    try {
      await this.makeEnvironment(target);
    } catch (err) {
      clear(target); // not installed after all: nothing it needs is there
      throw new InstallError(`${name} wasn't installed: ${(err as Error).message}`);
    }
    return loadManifest(target);
  }

  /** App `name`, found in `folder`, uninstalled (module doc) -> how: "home". */
  uninstall(name: string, folder: string, origin: string, data = false): string {
    if (origin === "galaxia") throw new InstallError(`${name} comes with Galaxia: it can't be uninstalled`);
    if (origin === "path")
      throw new InstallError(`${name} is in ${path.dirname(folder)} (on GALAXIA_APPS_PATH): remove it there`);
    const own = path.join(this.appsDir(), name);
    if (data) removeTree(own);
    else clear(own);
    return origin;
  }

  /** App `name`'s data folder: <home>/apps/<name>/data, whether or not it is there yet. */
  dataPath(name: string): string {
    return path.join(this.appsDir(), name, KEEP);
  }

  /** App `name`'s data folder, made. */
  dataFolder(name: string): string {
    const p = this.dataPath(name);
    fs.mkdirSync(p, { recursive: true });
    return p;
  }

  /** Where the app installed in `folder` came from (SOURCE), {} if it doesn't say. */
  source(folder: string): Record<string, unknown> {
    try {
      const got: unknown = JSON.parse(fs.readFileSync(path.join(folder, SOURCE), "utf8"));
      return got && typeof got === "object" && !Array.isArray(got) ? (got as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  }

  /** The newest commit of a git source (its HEAD), null if git can't say (offline, gone). */
  async latest(url: string): Promise<string | null> {
    let got: Ran;
    try {
      got = await this.git(["ls-remote", url, "HEAD"], LS_WAIT);
    } catch (err) {
      if (err instanceof InstallError) return null;
      throw err;
    }
    const first = (got.stdout || "").split(/\s+/).filter((w) => w);
    return got.code === 0 && first.length ? first[0] : null;
  }

  /** Galaxia's index of apps to install (module doc): each {name, label, description, source, default, needs} --
   * `default`: installed on a home's first run. */
  index(): IndexEntry[] {
    const file = INDEX_ENV in this.env ? (this.env[INDEX_ENV] as string) : this.indexFile;
    if (!file) return [];
    let entries: unknown;
    try {
      entries = (parseToml(fs.readFileSync(file, "utf8"), { integersAsBigInt: true }) as Record<string, unknown>).apps;
    } catch {
      return [];
    }
    const out: IndexEntry[] = [];
    for (const e of Array.isArray(entries) ? entries : []) {
      if (!e || typeof e !== "object" || Array.isArray(e)) continue;
      const d = e as Record<string, unknown>;
      if (typeof d.name !== "string" || typeof d.source !== "string") continue;
      out.push({
        name: d.name,
        label: str(truthy(d.label) ? d.label : d.name),
        description: str(truthy(d.description) ? d.description : ""),
        source: d.source,
        default: d.default === true,
        needs: str(truthy(d.needs) ? d.needs : ""),
      });
    }
    return out;
  }

  /** Staged apps a day old removed (never installed or discarded: a page closed mid-install). */
  private sweep(): void {
    const root = path.join(this.appsDir(), INCOMING);
    if (!isDir(root)) return;
    const now = this.clock.now();
    for (const entry of fs.readdirSync(root)) {
      const p = path.join(root, entry);
      try {
        if (now - fs.statSync(p).mtimeMs / 1000 > STALE) removeTree(p);
      } catch {
        // (gone meanwhile)
      }
    }
  }

  private async git(args: string[], wait: number): Promise<Ran> {
    let got: Ran & { timedOut: boolean };
    try {
      got = await run(["git", ...args], {
        wait,
        env: { ...process.env, GIT_TERMINAL_PROMPT: "0" }, // never a password prompt nobody sees
      });
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code === "ENOENT")
        throw new InstallError("git isn't installed, so an app can't be installed from a git URL");
      throw err;
    }
    if (got.timedOut) throw new InstallError(`git timed out after ${Math.trunc(wait)} s`);
    return got;
  }
}

/** str(v), as Python says a value. */
function str(v: unknown): string {
  return typeof v === "string" ? v : pyRepr(v, "bigint");
}

/** Everything in an app's folder removed but its data/. */
export function clear(folder: string): void {
  if (!isDir(folder)) return;
  for (const entry of fs.readdirSync(folder)) {
    if (entry === KEEP) continue;
    const p = path.join(folder, entry);
    const st = fs.lstatSync(p);
    if (st.isDirectory()) removeTree(p);
    else fs.rmSync(p);
  }
}
