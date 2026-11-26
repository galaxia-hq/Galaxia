// The app's own files, its Electron profile, in Galaxia's own folder of the home: <home>/galaxia/desktop/ (DESIGN.md,
// "The end", step 13; application_layer/server/galaxia_home.py) -- apart from actor-gatherer's desktop app, which may
// share the home and keeps its own in <home>/desktop/. Plain Node, no Electron, so it is tested on its own
// (test/profile.test.ts).
//
// What the app kept before in <home>/desktop/ -- its window's place, the sites' permissions, the Browsers' profiles and
// their cookies, logins and storage -- is COPIED in, once (`copyOnce`): the first time it starts on a home, before
// Electron opens its profile (main.ts). Copied, never moved nor changed: actor-gatherer's app goes on with its own. Not
// copied: the caches (made again as pages open: NOT_COPIED), and Electron's hold on the profile (its `Singleton*` files,
// which name the process that has it open: copied, they would have this app take actor-gatherer's, running, for its
// own first instance, and quit). Then the mark, <home>/galaxia/desktop-copied.json ({at, copied}), so that it is never
// done again. Under a lock held across processes (<home>/galaxia/.desktop-copying, made exclusively, naming its
// holder): two apps starting at once copy it once, the second finding the first's mark. The copy is made whole aside,
// then put in place. One that fails is said, and tried again at the next start, the mark not written.
import { closeSync, cpSync, existsSync, mkdirSync, openSync, readFileSync, renameSync, rmSync, statSync, writeFileSync, writeSync } from "node:fs";
import path from "node:path";

export const OWN = "galaxia"; // Galaxia's own folder of a home (application_layer/installer/finding.py's OWN)
export const PROFILE = "desktop"; // the app's own folder: in Galaxia's, and in the home before
export const MARK = "desktop-copied.json";
export const LOCK = ".desktop-copying";
export const LOCK_WAIT = 120_000; // ms another process's copy is waited for
export const MAKING = 5_000; // ms a lock naming no holder yet is taken to be being made: past it, left by one that ended
/** Folders of a profile made again as they are needed: not copied, at any depth (a Browser's partition has its own). */
export const NOT_COPIED = new Set(["Cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache", "GrShaderCache", "GraphiteDawnCache", "ShaderCache"]);
const HOLD = /^Singleton/; // Electron's hold on its profile, at its top: SingletonLock, SingletonSocket, SingletonCookie

/** The app's profile's folder in `home`. */
export function profileOf(home: string): string {
  return path.join(home, OWN, PROFILE);
}

/** The app's profile's folder in `home`, what it kept before copied in first, once (module doc); a copy that failed
 * said (`said`), to be tried again at the next start. */
export function profile(home: string, said: (text: string) => void = console.error): string {
  try {
    copyOnce(home);
  } catch (err) {
    said(`desktop: ${path.join(home, PROFILE)} was not copied into ${profileOf(home)}: ${(err as Error).message}`);
  }
  return profileOf(home);
}

/** What the app kept before in `home` copied into Galaxia's folder, once (module doc) -> what was copied now ([]:
 * nothing, or done before). Nothing while there is no home: nothing of anyone's is there to copy. */
export function copyOnce(home: string, wait = LOCK_WAIT): string[] {
  const galaxia = path.join(home, OWN);
  const mark = path.join(galaxia, MARK);
  if (existsSync(mark) || !isFolder(home)) return [];
  mkdirSync(galaxia, { recursive: true });
  return held(path.join(galaxia, LOCK), wait, () => {
    if (existsSync(mark)) return []; // another process's, while this one waited
    const copied: string[] = [];
    const old = path.join(home, PROFILE);
    const own = profileOf(home);
    if (isFolder(old) && !existsSync(own)) {
      const aside = `${own}.${process.pid}.tmp`;
      rmSync(aside, { recursive: true, force: true });
      try {
        cpSync(old, aside, { recursive: true, verbatimSymlinks: true, preserveTimestamps: true, filter: (src) => kept(old, src) });
        renameSync(aside, own);
      } catch (err) {
        rmSync(aside, { recursive: true, force: true }); // nothing left half made
        throw err;
      }
      copied.push(`${PROFILE}/`);
    }
    whole(mark, JSON.stringify({ at: Date.now() / 1000, copied }, null, 1));
    return copied;
  });
}

/** Whether `src`, in the profile `old`, is copied: not a cache, nor Electron's hold on it. */
function kept(old: string, src: string): boolean {
  const rel = path.relative(old, src);
  if (rel === "") return true;
  const name = path.basename(src);
  if (!rel.includes(path.sep) && HOLD.test(name)) return false;
  return !NOT_COPIED.has(name);
}

function isFolder(p: string): boolean {
  try {
    return statSync(p).isDirectory();
  } catch {
    return false;
  }
}

/** `text` written to `file`, put in place whole. */
function whole(file: string, text: string): void {
  const aside = `${file}.${process.pid}.tmp`;
  writeFileSync(aside, text);
  renameSync(aside, file);
}

/** `fn` run holding the lock `file` (made exclusively, its holder's pid in it), across processes: one held by another
 * running process waited for, `wait` ms at most; one left by a process that ended (`stale`), taken. */
export function held<T>(file: string, wait: number, fn: () => T): T {
  const until = Date.now() + wait;
  for (;;) {
    try {
      const fd = openSync(file, "wx");
      try {
        writeSync(fd, String(process.pid));
      } finally {
        closeSync(fd);
      }
      break;
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code !== "EEXIST") throw err;
    }
    if (stale(file)) {
      rmSync(file, { force: true }); // its holder ended without letting it go
      continue;
    }
    if (Date.now() > until) throw new Error(`${file} is held by another process (pid ${holder(file)})`);
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 50);
  }
  try {
    return fn();
  } finally {
    rmSync(file, { force: true });
  }
}

/** The pid in the lock `file`; NaN while it names none (being made, or gone). */
function holder(file: string): number {
  try {
    const text = readFileSync(file, "utf8").trim();
    return text ? Number(text) : NaN;
  } catch {
    return NaN;
  }
}

/** Whether the lock `file` was left by a process that ended: its holder runs no more (this one never holds a lock it
 * waits for), or it has named none for MAKING ms. */
function stale(file: string): boolean {
  const pid = holder(file);
  if (Number.isNaN(pid)) {
    try {
      return Date.now() - statSync(file).mtimeMs > MAKING;
    } catch {
      return false; // gone meanwhile: tried again
    }
  }
  return pid === process.pid || !alive(pid);
}

/** Whether a process with `pid` runs. */
function alive(pid: number): boolean {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (err) {
    return (err as NodeJS.ErrnoException).code === "EPERM"; // it runs, as another user
  }
}
