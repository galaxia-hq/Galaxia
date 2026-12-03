// Paths and OS errors as Python has them (os.path's normpath, split, realpath -- Python 3.13's walk -- and the rest;
// an OSError's words; st_mtime; getpass.getuser, expanduser): the shared files' answers say them as the Python server
// did.
import fs from "node:fs";
import os from "node:os";
import { quoted } from "../shared/text.ts";

// -------------------------------------------------------------------------------- Python's words for an OS error

/** C's strerror of each errno Node names (libuv says its own, lower case). */
const STRERROR: Record<string, string> = {
  ENOENT: "No such file or directory",
  EACCES: "Permission denied",
  EPERM: "Operation not permitted",
  EEXIST: "File exists",
  ENOTDIR: "Not a directory",
  EISDIR: "Is a directory",
  ENOTEMPTY: "Directory not empty",
  ELOOP: "Too many levels of symbolic links",
  ENAMETOOLONG: "File name too long",
  ENOSPC: "No space left on device",
  EROFS: "Read-only file system",
  EIO: "Input/output error",
  EMFILE: "Too many open files",
  EINVAL: "Invalid argument",
  EBUSY: process.platform === "darwin" ? "Resource busy" : "Device or resource busy",
  EXDEV: process.platform === "darwin" ? "Cross-device link" : "Invalid cross-device link",
};

/** An OS error as Python raises it: its class (FileNotFoundError, PermissionError, ...) and its words. */
export class PyOSError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
    this.name =
      (
        {
          ENOENT: "FileNotFoundError",
          EACCES: "PermissionError",
          EPERM: "PermissionError",
          EEXIST: "FileExistsError",
          ENOTDIR: "NotADirectoryError",
          EISDIR: "IsADirectoryError",
        } as Record<string, string>
      )[code] ?? "OSError";
  }
}

/** Node's error of a call on `path` as Python's OSError: `[Errno N] <strerror>: '<path>'`. */
export function osError(err: unknown, file?: string): Error {
  const e = err as NodeJS.ErrnoException;
  if (!e || typeof e.code !== "string" || typeof e.errno !== "number") return err as Error;
  const errno = Math.abs(e.errno);
  const words = STRERROR[e.code] ?? (e.message.split(", ")[0].split(": ")[1] || e.code);
  const at = file ?? e.path;
  return new PyOSError(e.code, `[Errno ${errno}] ${words}${at !== undefined ? `: ${quoted(at)}` : ""}`);
}

/** `f()`, its OS error as Python's. */
export function os_<T>(f: () => T, file?: string): T {
  try {
    return f();
  } catch (err) {
    throw osError(err, file);
  }
}

export const code = (err: unknown): string => String((err as NodeJS.ErrnoException)?.code ?? "");

// -------------------------------------------------------------------------------- paths, as os.path has them

export const isAbs = (p: string): boolean => p.startsWith("/");

/** os.path.normpath (posix). */
export function normpath(p: string): string {
  if (!p) return ".";
  let initial = p.startsWith("/") ? 1 : 0;
  if (initial && p.startsWith("//") && !p.startsWith("///")) initial = 2;
  const out: string[] = [];
  for (const comp of p.split("/")) {
    if (comp === "" || comp === ".") continue;
    if (comp !== ".." || (!initial && !out.length) || (out.length && out[out.length - 1] === "..")) out.push(comp);
    else if (out.length) out.pop();
  }
  const joined = out.join("/");
  return "/".repeat(initial) + joined || ".";
}

export function join(a: string, ...parts: string[]): string {
  let out = a;
  for (const b of parts) {
    if (b.startsWith("/")) out = b;
    else if (!out || out.endsWith("/")) out += b;
    else out += "/" + b;
  }
  return out;
}

/** os.path.split. */
export function split(p: string): [string, string] {
  const i = p.lastIndexOf("/") + 1;
  let head = p.slice(0, i);
  const tail = p.slice(i);
  if (head && head !== "/".repeat(head.length)) head = head.replace(/\/+$/, "");
  return [head, tail];
}

export const basename = (p: string): string => p.slice(p.lastIndexOf("/") + 1);
export const dirname = (p: string): string => split(p)[0];

/** os.path.abspath of an absolute path. */
export const abspath = (p: string): string => normpath(isAbs(p) ? p : join(process.cwd(), p));

/** os.path.realpath (strict=False), as Python 3.13 walks it: each link followed as far as it goes, a part that is not
 * there (or a loop of links) kept as it is. */
export function realpath(file: string): string {
  const rest: (string | null)[] = file.split("/").reverse();
  let count = rest.length;
  let at = file.startsWith("/") ? "/" : process.cwd();
  const seen = new Map<string, string | null>();
  while (count) {
    const name = rest.pop() as string | null;
    if (name === null) {
      seen.set(rest.pop() as string, at);
      continue;
    }
    count -= 1;
    if (!name || name === ".") continue;
    if (name === "..") {
      at = at.slice(0, at.lastIndexOf("/")) || "/";
      continue;
    }
    const next = at === "/" ? at + name : at + "/" + name;
    let target: string;
    try {
      if (!fs.lstatSync(next).isSymbolicLink()) {
        at = next;
        continue;
      }
      if (seen.has(next)) {
        const was = seen.get(next);
        at = was ?? next;
        continue;
      }
      target = fs.readlinkSync(next);
    } catch {
      at = next;
      continue;
    }
    if (target.startsWith("/")) at = "/";
    seen.set(next, null);
    rest.push(next, null);
    const parts = target.split("/").reverse();
    rest.push(...parts);
    count += parts.length;
  }
  return at;
}

/** os.path.lexists. */
export function lexists(p: string): boolean {
  try {
    fs.lstatSync(p);
    return true;
  } catch {
    return false;
  }
}

/** st_mtime as Python gives it: seconds, a float of its nanoseconds. */
export function mtimeOf(st: fs.BigIntStats): number {
  return Number(st.mtimeNs / 1_000_000_000n) + Number(st.mtimeNs % 1_000_000_000n) * 1e-9;
}

/** getpass.getuser(): the login name, from the environment first. */
export function user(): string {
  for (const v of ["LOGNAME", "USER", "LNAME", "USERNAME"]) if (process.env[v]) return process.env[v] as string;
  try {
    return os.userInfo().username;
  } catch {
    return "";
  }
}

/** os.path.expanduser("~"). */
export function home(): string {
  return process.env.HOME || os.homedir();
}
