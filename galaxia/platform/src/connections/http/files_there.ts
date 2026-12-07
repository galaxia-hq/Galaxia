// A FILE SERVED WHERE IT IS (32.4b, DESIGN.md "Step 32"): an app's backend on a full client answers a file by its path
// there (galaxia_app's Response.file_at), and the server's platform never reads it on its own disk. It decides which
// app, which instance and which folders (apps/apps.ts's `servedThere`: Res.file.there), and the bytes come from that
// client's window -- the platform process on the file's machine, serving it with the platform's own code: the disk's
// check (shared/served_file.ts's `fileUnder`: its real path, links and `..` followed, a regular file under those
// folders) and its ranges (file_ranges.ts's `serveFile`).
//
//   FilesThere   the server's side (http.ts): a request its window on that machine passed (the window says its name,
//                OURS.via) answered with the file told (OURS.fileThere), for the window to serve; one from anywhere
//                else (the server's own page, another client's window) fetched from that window's own route
//                (FILE_ROUTE) -- a supervisor `connect` to its port through the machine's link, with its files token,
//                the range asked passed on -- and passed back. Its window's port and token read there by a job of
//                that machine's supervisor (its run/address.json, run/files-token), kept, read again once refused.
//                That window not reached: said plainly (502) -- never this machine's disk instead.
//   FilesHere    a full client's window's side (window.ts): its files token made as it starts (run/files-token, 0600:
//                a new one each start), the page's requests passed on with none of OURS but its own name, the
//                server's answer naming a file on this machine served here, and its own route answered only with its
//                token (compared in constant time, never logged).
//
// Within the same-user boundary the user chose for the link (DESIGN.md 32.3c1): a backend never says OURS (its
// answers' are dropped: interfaces/http.ts's `withoutOurs`), a page never does (the window drops them), and a window
// serves only what passes `fileUnder` over the folders the server named.
import { randomBytes, timingSafeEqual } from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { AppError } from "../../interfaces/dispatch.ts";
import { FILE_ROUTE, OURS, type FileThere, type Res } from "../../interfaces/http.ts";
import type { MachinesOffered } from "../../interfaces/machines.ts";
import { fileUnder } from "../../shared/served_file.ts";
import { serveFile } from "./file_ranges.ts";

/** A window's files token, in its folder's run/. */
export const TOKEN_FILE = "files-token";
/** How long reading a window's port and token there may take, in seconds. */
export const REACH_WAIT = 30;
/** The request's headers a fetch from a window passes on: its range asked, and for which version. */
const PASSED = ["range", "if-range"];
/** Not passed back from a window's answer: the connection's own. */
const HOP = ["connection", "keep-alive", "transfer-encoding"];
const PLAIN = { "content-type": "text/plain; charset=utf-8" };

/** A file as the server tells it to a window: where, and how it is served. */
export interface Told extends FileThere {
  type: string;
  name: string | null;
  disposition: "inline" | "attachment";
}

export const told = (f: NonNullable<Res["file"]> & { there: FileThere }): Told => ({
  ...f.there,
  type: f.mediaType,
  name: f.filename,
  disposition: f.disposition,
});
export const encode = (t: Told): string => Buffer.from(JSON.stringify(t), "utf8").toString("base64");

/** A Told read back, or null: not one. */
export function decode(said: unknown): Told | null {
  if (typeof said !== "string" || said.length > 64_000) return null;
  try {
    const d = JSON.parse(Buffer.from(said, "base64").toString("utf8")) as Record<string, unknown>;
    const strings = (v: unknown) => Array.isArray(v) && v.every((x) => typeof x === "string");
    if (typeof d.machine !== "string" || typeof d.path !== "string" || !strings(d.folders)) return null;
    return {
      machine: d.machine,
      path: d.path,
      folders: d.folders as string[],
      refused: typeof d.refused === "string" ? d.refused : "not a file it may serve",
      type: typeof d.type === "string" && d.type ? d.type : "application/octet-stream",
      name: typeof d.name === "string" ? d.name : null,
      disposition: d.disposition === "attachment" ? "attachment" : "inline",
    };
  } catch {
    return null;
  }
}

/** Whether `given` is `token`, compared in constant time. */
function same(given: string, token: string): boolean {
  const a = Buffer.from(given, "utf8"),
    b = Buffer.from(token, "utf8");
  return a.length === b.length && timingSafeEqual(a, b);
}

/** File `t` served from this machine's disk to `req`, its ranges as asked -- or why not (403, 404). */
export async function serveHere(
  req: http.IncomingMessage,
  res: http.ServerResponse,
  t: Told,
  headers: Record<string, string> = {},
): Promise<void> {
  let real: string;
  try {
    real = fileUnder(t.path, t.folders, t.refused);
  } catch (err) {
    const status = err instanceof AppError ? err.status : 500;
    return void res.writeHead(status, PLAIN).end((err as Error).message);
  }
  const answer: Res = { status: 200, headers, body: Buffer.alloc(0) };
  answer.file = { path: real, mediaType: t.type, filename: t.name, disposition: t.disposition };
  await serveFile(req, res, answer);
}

/** The server's side (module doc). */
export class FilesThere {
  private readonly windows = new Map<string, Promise<{ port: number; token: string }>>();
  private readonly machines: () => MachinesOffered | null | undefined;

  constructor(machines: () => MachinesOffered | null | undefined) {
    this.machines = machines;
  }

  /** `answer`'s file (its `there`) served to `req` (module doc). */
  async serve(req: http.IncomingMessage, res: http.ServerResponse, answer: Res): Promise<void> {
    const f = answer.file as NonNullable<Res["file"]> & { there: FileThere };
    const t = told(f);
    if (req.headers[OURS.via] === t.machine)
      return void res.writeHead(200, { ...answer.headers, [OURS.fileThere]: encode(t), "content-length": "0" }).end();
    try {
      await this.fetch(req, res, t, answer.headers, true);
    } catch (err) {
      if (res.headersSent) return void res.destroy();
      const e = err as Error & { code?: string };
      const why = e?.message || e?.code || e?.name || String(err);
      res
        .writeHead(502, PLAIN)
        .end(`${path.basename(t.path)} is on ${t.machine}, whose window can't be reached now to serve it: ${why}`);
    }
  }

  /** `t` fetched from its machine's window's own route, passed back; refused by it (403: it started again, its token
   * new), its token read again once. */
  private async fetch(
    req: http.IncomingMessage,
    res: http.ServerResponse,
    t: Told,
    headers: Record<string, string>,
    again: boolean,
  ): Promise<void> {
    const w = await this.windowOf(t.machine);
    const sup = this.machines()?.supervisor(t.machine);
    if (!sup) throw new Error(`machine ${t.machine} is not one this home reaches`);
    let sock;
    try {
      sock = (await sup.connect({ port: w.port })).resume();
    } catch (err) {
      this.windows.delete(t.machine);
      throw err;
    }
    const out: Record<string, string> = { host: `127.0.0.1:${w.port}`, [OURS.token]: w.token, [OURS.file]: encode(t) };
    for (const k of PASSED) if (typeof req.headers[k] === "string") out[k] = req.headers[k] as string;
    const method = (req.method || "GET").toUpperCase() === "HEAD" ? "HEAD" : "GET";
    // (no `agent`: Node takes `createConnection` -- the supervisor's stream -- only where none is given)
    const up = http.request({ createConnection: () => sock, method, path: FILE_ROUTE, headers: out });
    await new Promise<void>((resolve, reject) => {
      up.on("response", (r) => {
        if (r.statusCode === 403 && again && r.headers[OURS.token] === "refused") {
          r.resume();
          this.windows.delete(t.machine);
          this.fetch(req, res, t, headers, false).then(resolve, reject);
          return;
        }
        const back: Record<string, string | string[]> = {};
        for (const [k, v] of Object.entries(r.headers)) if (v !== undefined && !HOP.includes(k)) back[k] = v;
        delete back[OURS.token];
        if ((r.statusCode ?? 502) < 400)
          for (const [k, v] of Object.entries(headers)) if (k !== "content-length") back[k] = v; // (the app's win)
        res.writeHead(r.statusCode ?? 502, back);
        r.pipe(res);
        r.on("end", () => resolve());
        res.on("close", () => {
          up.destroy();
          resolve();
        });
      });
      up.on("error", (err) => {
        this.windows.delete(t.machine);
        reject(err);
      });
      up.end();
    });
  }

  /** Machine `machine`'s window: its page's port and its files token there, read by a job of its supervisor's (its
   * window folder the node folder's parent: core/machines/client.py's layout), kept until refused. */
  private windowOf(machine: string): Promise<{ port: number; token: string }> {
    let got = this.windows.get(machine);
    if (!got) {
      got = this.read(machine);
      this.windows.set(machine, got);
      got.catch(() => this.windows.delete(machine));
    }
    return got;
  }

  private async read(machine: string): Promise<{ port: number; token: string }> {
    const ms = this.machines();
    if (!ms) throw new Error("this platform reaches no machines");
    const why = ms.unreachable(machine);
    if (why !== null) throw new Error(why);
    const there = ms.list().find((x) => x.name === machine)?.there;
    const sup = ms.supervisor(machine);
    if (!there || !sup?.output) throw new Error(`machine ${machine} has said no folder yet`);
    const window = path.posix.dirname(there.replace(/\/+$/, ""));
    const name = `files-window-${randomBytes(6).toString("hex")}`;
    await sup.start({
      name,
      argv: [
        "/bin/sh",
        "-c",
        `cat "$1/run/address.json" && echo && cat "$1/run/${TOKEN_FILE}"`,
        "galaxia-files",
        window,
      ],
      env: { PATH: "/usr/local/bin:/usr/bin:/bin" },
      cwd: "/",
      output: "ring",
      restart: "never",
    });
    try {
      const code = await sup.wait(name, REACH_WAIT);
      const said = (await sup.output(name)).toString("utf8").trim().split("\n");
      const token = (said.pop() || "").trim(); // (its last line; the address before it, as the window wrote it)
      const port = Number(new URL(String((JSON.parse(said.join("\n") || "{}") as { url?: unknown }).url)).port);
      if (code !== 0 || !port || !token) throw new Error("no window runs there");
      return { port, token };
    } catch (err) {
      const why = (err as Error).message;
      throw new Error(`${machine}: ${why === "no window runs there" ? why : `its window not read: ${why}`}`, {
        cause: err,
      });
    } finally {
      await sup.stop(name).catch(() => undefined);
      await sup.collect(name).catch(() => null);
    }
  }
}

/** A full client's window's side (module doc). `as`: this client's name on its server (none: a window of no client). */
export class FilesHere {
  private token = "";
  private readonly folder: string;
  readonly as: string | undefined;

  constructor(folder: string, as: string | undefined) {
    this.folder = folder;
    this.as = as;
  }

  get tokenFile(): string {
    return path.join(this.folder, "run", TOKEN_FILE);
  }

  /** Its files token made, anew (run/files-token, 0600 in its run/). */
  start(): void {
    fs.mkdirSync(path.dirname(this.tokenFile), { recursive: true, mode: 0o700 });
    this.token = randomBytes(32).toString("base64url");
    const tmp = `${this.tokenFile}.${process.pid}.tmp`;
    fs.writeFileSync(tmp, this.token, { mode: 0o600 });
    fs.renameSync(tmp, this.tokenFile);
  }

  /** A page's request's headers as the window passes it on: none of OURS of the page's, its own name said. */
  passed(headers: Record<string, string | string[]>): void {
    for (const k of Object.values(OURS)) delete headers[k];
    if (this.as) headers[OURS.via] = this.as;
  }

  /** The server's fetch from its own route (FILE_ROUTE), answered: true where `req` was one. */
  async route(req: http.IncomingMessage, res: http.ServerResponse): Promise<boolean> {
    if ((req.url ?? "").split("?")[0] !== FILE_ROUTE) return false;
    const given = req.headers[OURS.token];
    if (!this.token || typeof given !== "string" || !same(given, this.token)) {
      res.writeHead(403, { ...PLAIN, [OURS.token]: "refused" }).end("not this window's files token");
      return true;
    }
    const method = (req.method || "GET").toUpperCase();
    const t = decode(req.headers[OURS.file]);
    if (method !== "GET" && method !== "HEAD") res.writeHead(405, PLAIN).end("GET or HEAD");
    else if (!t) res.writeHead(400, PLAIN).end("no file named");
    else await serveHere(req, res, t);
    return true;
  }

  /** The server's answer `r` to a request this window passed, naming a file on this machine (OURS.fileThere): served
   * here, its other headers (`headers`, as the page takes them) kept -- true where it was one. */
  async intercept(
    r: http.IncomingMessage,
    req: http.IncomingMessage,
    res: http.ServerResponse,
    headers: Record<string, string | string[]>,
  ): Promise<boolean> {
    const said = r.headers[OURS.fileThere];
    if (said === undefined) return false;
    r.resume();
    const t = decode(said);
    if (!t || !this.as || t.machine !== this.as) {
      res.writeHead(502, PLAIN).end(`a file on ${t?.machine ?? "another machine"}, not on this one`);
      return true;
    }
    const kept: Record<string, string> = {};
    for (const [k, v] of Object.entries(headers))
      if (typeof v === "string" && !["content-length", ...HOP, ...Object.values(OURS)].includes(k)) kept[k] = v;
    await serveHere(req, res, t, kept);
    return true;
  }
}
