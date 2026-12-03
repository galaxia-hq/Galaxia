// The files the shared documents are of, on disk (livedocs.py's "a file of text", `resolve`, `create`, `file_list`,
// `about`, Room's `_write`), rule by rule: what a page may list, open or save -- only under the root it names, its
// links followed -- a file's text read between two looks at it that agree, written in place of it whole (whoever reads
// it meanwhile reads all of the old or all of the new) keeping its mode, a new file or folder, Go to file's list
// (git's, in a git project; and, about.ts, what the Editor shows a file as when not its text). Each refusal a DocError,
// in the Python server's words; an OS error's words as Python's OSError says them ("[Errno 13] Permission denied:
// '/x'").
import { execFile } from "node:child_process";
import fs from "node:fs";
import { randomBytes } from "node:crypto";
import { Changing, DocError, type Disk, type Signature } from "@galaxia/livedocs/room";
import { compareKeys } from "../shared/order.ts";
import { basename, code, dirname, isAbs, join, lexists, os_, osError, PyOSError, realpath, split } from "./paths.ts";

export { abspath, home, mtimeOf, osError, PyOSError, realpath, user } from "./paths.ts";
export { about } from "./file_kinds.ts";

export const MAX_ENTRIES = 2000; // the most entries listed of one directory
export const SKIPPED = new Set([
  ".git",
  "node_modules",
  "__pycache__",
  ".venv",
  "venv",
  ".mypy_cache",
  ".pytest_cache",
  ".ruff_cache",
  ".tox",
  ".DS_Store",
]);
export const FILES_MAX = 20000; // the most files Go to file is given of one folder
export const FILES_S = 2.0; // seconds a folder's walk for them may take
export const MAX_BYTES = 2_000_000; // the largest file opened
export const TEMP = ".ag-edit"; // what a file being saved is written as first, beside it: not listed

// -------------------------------------------------------------------------------- a file of text

const signatureOf = (st: fs.BigIntStats): Signature => `${st.mtimeNs}:${st.size}:${st.ino}`;

/** `{:,}` of a whole number. */
const grouped = (n: number | bigint): string => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");

/** A UTF-8 decoder that refuses what is not, and keeps a byte order mark as Python's "utf-8" codec does. */
const UTF8 = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });

/** The file's text and its signature, read between two looks at it that agree (livedocs.py's `read`). */
export function read(file: string, max = MAX_BYTES): { text: string; sig: Signature } {
  let before: fs.BigIntStats;
  try {
    before = fs.statSync(file, { bigint: true });
  } catch (err) {
    if (code(err) === "ENOENT") throw new DocError(`${file} does not exist`);
    throw osError(err, file);
  }
  if (!before.isFile()) throw new DocError(`${file} is not a file`);
  if (before.size > BigInt(max))
    throw new DocError(`${file} is too large to edit here (${grouped(before.size)} bytes, limit ${grouped(max)})`);
  const raw = os_(() => {
    const fd = fs.openSync(file, "r");
    try {
      const buf = Buffer.alloc(max + 1);
      let got = 0;
      for (;;) {
        const n = fs.readSync(fd, buf, got, buf.length - got, null);
        if (!n) break;
        got += n;
        if (got >= buf.length) break;
      }
      return buf.subarray(0, got);
    } finally {
      fs.closeSync(fd);
    }
  }, file);
  const after = os_(() => fs.statSync(file, { bigint: true }), file);
  if (signatureOf(before) !== signatureOf(after)) throw new Changing();
  if (raw.length > max) throw new DocError(`${file} is too large to edit here`);
  if (raw.subarray(0, 8192).includes(0)) throw new DocError(`${file} is not a text file`);
  try {
    return { text: UTF8.decode(raw), sig: signatureOf(after) };
  } catch {
    throw new DocError(`${file} is not UTF-8 text`);
  }
}

/** The file at `file` as a room edits it (@galaxia/livedocs' Disk): its signature, its text, written in place of it
 * keeping its mode (Room's `_write`). */
export function diskOf(file: string, max: () => number = () => MAX_BYTES): Disk {
  return {
    signature: () => {
      try {
        return signatureOf(fs.statSync(file, { bigint: true }));
      } catch (err) {
        if (code(err) === "ENOENT") return null;
        throw osError(err, file);
      }
    },
    read: () => read(file, max()),
    write: (text, expected) => write(file, text, expected),
  };
}

/** `text` written in place of the file at `file`, if its signature is still `expected` (null: missing) -> its new one;
 * null, nothing written, if it changed since it was last looked at. A temporary file beside it (".<name>.XXXXXXXX" +
 * TEMP, as tempfile.mkstemp names one) made with its mode, then put in its place. */
export function write(file: string, text: string, expected: Signature | null): Signature | null {
  let mode: number;
  try {
    mode = fs.statSync(file).mode & 0o7777;
  } catch (err) {
    if (code(err) !== "ENOENT") throw osError(err, file);
    mode = 0o644;
  }
  const dir = dirname(file);
  let temp = "";
  let fd = -1;
  for (let n = 0; n < 100 && fd < 0; n++) {
    const letters = "abcdefghijklmnopqrstuvwxyz0123456789_";
    const pick = [...randomBytes(8)].map((b) => letters[b % letters.length]).join("");
    temp = join(dir, `.${basename(file)}.${pick}${TEMP}`);
    try {
      fd = fs.openSync(temp, "wx", 0o600);
    } catch (err) {
      if (code(err) !== "EEXIST") throw osError(err, temp);
    }
  }
  if (fd < 0) throw osError(Object.assign(new Error("exists"), { code: "EEXIST", errno: -17 }), temp);
  try {
    try {
      const bytes = Buffer.from(text, "utf8");
      for (let at = 0; at < bytes.length;) at += fs.writeSync(fd, bytes, at, bytes.length - at);
    } finally {
      fs.closeSync(fd);
    }
    os_(() => fs.chmodSync(temp, mode), temp);
    let now: Signature | null;
    try {
      now = signatureOf(fs.statSync(file, { bigint: true }));
    } catch (err) {
      if (code(err) !== "ENOENT") throw osError(err, file);
      now = null;
    }
    if (now !== expected) {
      fs.unlinkSync(temp);
      return null;
    }
    os_(() => fs.renameSync(temp, file), temp);
  } catch (err) {
    if (fs.existsSync(temp)) fs.unlinkSync(temp);
    throw err;
  }
  return os_(() => signatureOf(fs.statSync(file, { bigint: true })), file);
}

/** `path`, with its links followed, if it is under `root` (likewise): what the page may list, open or save. */
export function resolve(file: string, root: string): string {
  if (!file || !root || !isAbs(file) || !isAbs(root))
    throw new DocError("an absolute path and the directory it is under, please");
  const real = realpath(file);
  const top = realpath(root);
  if (!(top === "/" || real === top || real.startsWith(top + "/"))) throw new DocError(`${file} is not under ${root}`);
  return real;
}

/** os.path.isdir. */
function isDirAt(p: string): boolean {
  try {
    return fs.statSync(p).isDirectory();
  } catch {
    return false;
  }
}

/** os.makedirs(name, exist_ok=True), its errors as Python's. */
function makedirs(name: string): void {
  let [head, tail] = split(name);
  if (!tail) [head, tail] = split(head);
  if (head && tail && !fs.existsSync(head)) {
    try {
      makedirs(head);
    } catch (err) {
      if ((err as PyOSError).code !== "EEXIST") throw err;
    }
    if (tail === ".") return;
  }
  try {
    fs.mkdirSync(name);
  } catch (err) {
    if (!isDirAt(name)) throw osError(err, name);
  }
}

/** A new file, empty -- or a folder -- at `path` under `root`, the folders above it made too (the Editor's New file,
 * New folder; a name such as "src/a.py" makes `src` as well): refused where anything is already. */
export function create(file: string, root: string, folder = false): Record<string, unknown> {
  if (!file || !root || !isAbs(file) || !isAbs(root))
    throw new DocError("an absolute path and the directory it is under, please");
  const trimmed = file.replace(/\/+$/, "");
  const name = basename(trimmed);
  if (!name || name === "." || name === ".." || file.includes("\0")) throw new DocError("give it a name");
  const real = resolve(trimmed, root);
  if (lexists(real)) throw new DocError(`${name} already exists`);
  try {
    makedirs(dirname(real));
    try {
      if (folder) fs.mkdirSync(real);
      else fs.closeSync(fs.openSync(real, "wx"));
    } catch (err) {
      throw osError(err, real);
    }
  } catch (err) {
    const c = (err as PyOSError).code;
    if (c === "EEXIST") throw new DocError(`${name} already exists, or a file is in the way`);
    if (c === "ENOTDIR") throw new DocError(`a file is in the way of ${name}`);
    if (c === "EACCES" || c === "EPERM") throw new DocError(`no permission to write in ${dirname(real)}`);
    throw err;
  }
  return { path: real, dir: folder };
}

/** The files under `directory`, as paths from it, for the Editor's Go to file: in a git project, git's list of them
 * (those it tracks, and new ones it does not ignore); else a walk, the nearest first, of the folders but those listings
 * leave out (SKIPPED), links to folders not followed. At most FILES_MAX of them, the walk at most FILES_S seconds:
 * `more`, there were more. */
export async function fileList(directory: string, root: string, max = FILES_MAX): Promise<Record<string, unknown>> {
  const real = resolve(directory, root);
  if (!isDirAt(real)) throw new DocError(`${directory} is not a directory`);
  const got = await gitFiles(real);
  if (got !== null) {
    const listed = got.filter((f) => !f.endsWith(TEMP) && !f.split("/").some((part) => SKIPPED.has(part)));
    const sorted = listed
      .map((f) => ({ f, k: [f.split("/").length - 1, f.toLowerCase()] }))
      .sort((p, q) => compareKeys(p.k, q.k))
      .map((p) => p.f);
    const kept = sorted.slice(0, max).filter((f) => {
      try {
        return fs.statSync(join(real, f)).isFile(); // not one deleted since, nor a submodule
      } catch {
        return false;
      }
    });
    return { dir: directory, files: kept, more: sorted.length > max, git: true };
  }
  const found: string[] = [];
  let more = false;
  const until = performance.now() + FILES_S * 1000;
  const todo: string[] = [""];
  while (todo.length && !more) {
    const rel = todo.shift() as string;
    let entries: fs.Dirent[];
    try {
      entries = fs.readdirSync(join(real, rel), { withFileTypes: true });
    } catch {
      continue; // unreadable: left out
    }
    const named = entries
      .map((e) => ({ e, k: [e.name.toLowerCase()] }))
      .sort((p, q) => compareKeys(p.k, q.k))
      .map((p) => p.e);
    for (const entry of named) {
      if (SKIPPED.has(entry.name) || entry.name.endsWith(TEMP)) continue;
      const p = rel ? `${rel}/${entry.name}` : entry.name;
      try {
        if (entry.isDirectory()) todo.push(p);
        else if (entry.isFile() || (entry.isSymbolicLink() && isFileAt(join(real, p)))) found.push(p);
      } catch {
        continue;
      }
      if (found.length >= max || performance.now() > until) {
        more = true;
        break;
      }
    }
  }
  return { dir: directory, files: found, more: more || (todo.length > 0 && found.length >= max), git: false };
}

function isFileAt(p: string): boolean {
  try {
    return fs.statSync(p).isFile();
  } catch (err) {
    if (code(err) === "ENOENT") return false;
    throw err;
  }
}

/** git's list of the files under `real`, as paths from it -- those it tracks and the new ones it does not ignore --
 * if `real` is in a git work tree; else null. */
function gitFiles(real: string): Promise<string[] | null> {
  return new Promise((done) => {
    execFile(
      "git",
      ["-C", real, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
      { encoding: "buffer", timeout: 10_000, maxBuffer: 1 << 30 },
      (err, stdout) => {
        if (err) return done(null);
        const seen = new Set<string>();
        for (const f of stdout.toString("utf8").split("\0")) if (f) seen.add(f);
        done([...seen]);
      },
    );
  });
}
