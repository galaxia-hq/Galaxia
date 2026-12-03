// An app's backend as a process of its own, over the apps' protocol on its stdin and stdout
// (application_layer/server/apps/process.py, its rules):
//
//   AppProcess    the process: started when it is first needed, in the app's folder, on its own Python (its
//                 environment's, else Galaxia's, with this Galaxia's galaxia_app on its path); restarted after it dies,
//                 after a backoff (1 s, 2 s, ... a minute; back to 1 s once one has run a minute); stopped with the
//                 platform (its stdin closed, then SIGTERM, then SIGKILL). Its stderr is its log, kept with what the
//                 platform says of it (started, ended, restarting) at <home>/apps/<name>/log, rotated past LOG_MAX
//                 (log.1, log.2, ...). One whose protocol is another major is refused, said in its log, and not
//                 started again.
//   Connection    its stdin and stdout speaking the protocol (galaxia_interface's protocol.py's Connection, Galaxia's
//                 side): the app's hello read first, Galaxia's sent after -- `refused` in it where the app speaks
//                 another major -- then requests both ways (@galaxia/protocol's Peer, Galaxia's ids even), each call the
//                 app makes served as it comes (its answers side by side), a request of Galaxia's given up on after its
//                 time ("timeout", the request cancelled); the other side gone -- its pipe closed, the process dead --
//                 fails every call waiting ("gone"), ends every stream, cancels every stream being answered.
//
// A handler's failure is an AppError of the status its kind says (refused 403, busy 409, not_found 404, invalid 400,
// gone 502; timeout 504), as an app in the platform's process raised one (backend.ts).
//
// Galaxia's Python -- what an app's `python` runs on where it has no environment of its own -- is the one the web
// service's declaration names (shared/python.ts), with this Galaxia's galaxia_app first on its path (built.ts's `sdk`,
// in a checkout); the platform's environment is the declaration's too, without what ties it to an agent's session (in
// Python, where that rule lives: supervised.py's `web_spec`): what an app is started with is the platform's own
// environment, its name (GALAXIA_APP) and unbuffered output added.
import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { failure, Peer, PROTOCOL, type GalaxiaError, type Incoming, type Message } from "@galaxia/protocol";
import { galaxiaPython, PYTHON_ENV } from "../../shared/app_python.ts";
import { encode, LineReader } from "./pipe.ts";

export const START_WAIT = 20; // seconds a started process has to say hello
export const CALL_WAIT = 300; // seconds a handler's answer is waited for (a tool call can take a while)
export const SCHEDULED_WAIT = 1800; // and a scheduled run's (a day's fetching)
export const STOP_WAIT = 5; // seconds a process has to end once its stdin is closed, and again after SIGTERM
export const BACKOFF = [1, 2, 4, 8, 15, 30, 60]; // seconds before each restart, one after another
export const STEADY = 60; // a process that ran this long restarts after the first again
export const LOG_MAX = 2_000_000; // bytes of an app's log before it is rotated
export const LOG_KEEP = 3; // rotated logs kept: log.1 (the newest) to log.3
export const PYTHONS = ["python", "python3"];
export const VERSION = PROTOCOL;
/** A failure's status, by its kind: the definition's (its `errors`: a test holds them the same), and a call's answer
 * not waited for longer. */
export const STATUS: Readonly<Record<string, number>> = {
  refused: 403,
  busy: 409,
  not_found: 404,
  gone: 502,
  invalid: 400,
  timeout: 504,
};

let serials = 0; // each connection's number in this process: no other connection's (protocol.py's `serial`)

/** An app's log (module doc): what its process writes on stderr, and the platform's lines about it. */
export class Log {
  readonly file: string;
  readonly limit: number;
  readonly keep: number;

  constructor(file: string, limit = LOG_MAX, keep = LOG_KEEP) {
    this.file = file;
    this.limit = limit;
    this.keep = keep;
  }

  write(data: Uint8Array): void {
    try {
      fs.mkdirSync(path.dirname(this.file), { recursive: true });
      let size = -1;
      try {
        size = fs.statSync(this.file).size;
      } catch {
        // (none yet)
      }
      if (size >= 0 && size + data.length > this.limit) this.rotate();
      fs.appendFileSync(this.file, data);
    } catch {
      // a log that can't be written loses a line, nothing else
    }
  }

  say(text: string): void {
    this.write(Buffer.from(`--- galaxia ${stamp(new Date())}: ${text}\n`, "utf8"));
  }

  private rotate(): void {
    for (let n = this.keep; n >= 1; n--) {
      const older = `${this.file}.${n}`;
      if (n === this.keep && fs.existsSync(older)) fs.rmSync(older);
      const newer = n === 1 ? this.file : `${this.file}.${n - 1}`;
      if (fs.existsSync(newer)) fs.renameSync(newer, older);
    }
  }
}

/** The local time as time.strftime('%Y-%m-%d %H:%M:%S') says it. */
function stamp(d: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

/** Seconds as Python's `{:g}` says them (1, 2.5, 0.1). */
export const g = (s: number): string => String(Number(s.toPrecision(6)));

/** The interpreter of the app's own environment, if it has one (the installer's venvs.py's `python`). */
export function ownPython(folder: string): string | null {
  for (const rel of [
    ["bin", "python"],
    ["Scripts", "python.exe"],
  ]) {
    const p = path.join(folder, ".venv", ...rel);
    try {
      if (fs.statSync(p).isFile()) return p;
    } catch {
      // (not there)
    }
  }
  return null;
}

/** The manifest's command as it is run: its `python` the app's own environment's, else Galaxia's. */
export function commandOf(command: readonly string[], folder: string, env: NodeJS.ProcessEnv = process.env): string[] {
  const cmd = [...command];
  if (cmd.length && PYTHONS.includes(cmd[0])) cmd[0] = ownPython(folder) ?? galaxiaPython(env);
  return cmd;
}

/** What an app's process is started with (module doc): in an environment of its own, nothing of Galaxia's path (it
 * has galaxia_app installed); on Galaxia's Python, this Galaxia's galaxia_app (`sdk`: null, a wheel's, installed
 * beside it) first on its path. */
export function environment(
  name: string,
  folder: string,
  sdk: string | null,
  base: NodeJS.ProcessEnv = process.env,
): NodeJS.ProcessEnv {
  const env: NodeJS.ProcessEnv = { ...base, GALAXIA_APP: name, PYTHONUNBUFFERED: "1" };
  delete env[PYTHON_ENV]; // (the platform's own word, not its apps')
  const own = ownPython(folder);
  if (own !== null) {
    delete env.PYTHONPATH;
    delete env.PYTHONHOME;
    env.VIRTUAL_ENV = path.dirname(path.dirname(own));
    env.PATH = [path.dirname(own), env.PATH ?? ""].join(path.delimiter);
  } else env.PYTHONPATH = [sdk ?? "", env.PYTHONPATH ?? ""].filter((p) => p).join(path.delimiter);
  return env;
}

/** A GalaxiaError of `kind`. */
const failed = (kind: string, message: string): GalaxiaError => failure(kind, message);

/** Why a side speaking protocol `mine` can't work with one speaking `theirs` (protocol.py's `refusal`); null: it can.
 * */
export function refusal(mine: string, theirs: unknown, who: string, me: string): string | null {
  const first = String(theirs ?? "").split(".", 1)[0];
  if (/^\s*[+-]?\d+\s*$/.test(first) && Number(first) === Number(mine.split(".")[0])) return null;
  return (
    `${who} speaks Galaxia's app protocol ${theirs || "(none)"} and ${me} speaks ${mine}: a different major ` +
    `version, so they refuse each other. Update whichever is older (the platform, or the app's galaxia_app).`
  );
}

/** What a call of the app's is served with: its name, its arguments, the call being answered, and the connection's
 * number (its `serial`: a process restarted is another). */
export type Serve = (
  call: string,
  args: Record<string, unknown>,
  incoming: Incoming,
  serial: number,
) => Promise<unknown>;

/** The app's process's connection (module doc): Galaxia's side of protocol.py's Connection. */
export class Connection {
  readonly serial = ++serials;
  readonly name: string;
  readonly peer: Peer;
  closed = false;
  why = "";
  /** the app's hello, once read */
  theirs: Record<string, unknown> | null = null;
  private child: ChildProcess;
  private hello: { resolve: (m: Message) => void; reject: (e: Error) => void } | null = null;
  private ends: ((why: string) => void)[] = [];

  constructor(child: ChildProcess, name: string, serve: Serve) {
    this.child = child;
    this.name = name;
    this.peer = new Peer({
      send: (m) => this.write(m),
      open: () => !this.closed,
      first: 2,
      what: name,
      serve: (call, args, incoming) => serve(call, args, incoming, this.serial),
      ready: () => this.drained(),
    });
    const reader = new LineReader();
    child.stdout?.on("data", (chunk: Buffer) => {
      if (this.closed) return;
      let got: Message[];
      try {
        got = reader.push(new Uint8Array(chunk.buffer, chunk.byteOffset, chunk.length));
      } catch (err) {
        this.lost(`the other side broke the protocol: ${(err as Error).message}`);
        return;
      }
      for (const m of got) this.take(m);
    });
    child.stdout?.on("end", () => this.lost("the other side ended"));
    child.stdout?.on("error", (err) => this.lost(`its input failed: ${err.message}`));
    child.stdin?.on("error", () => {}); // (a write to a process gone: its end is told by its output's)
  }

  private take(m: Message): void {
    if (this.hello) {
      const h = this.hello;
      this.hello = null;
      if (!m.hello || typeof m.hello !== "object") {
        this.lost("its first message was not a hello");
        h.reject(
          failed("invalid", `${this.name}: its first message was not a hello: ${JSON.stringify(m).slice(0, 200)}`),
        );
        return;
      }
      h.resolve(m);
      return;
    }
    if (!this.theirs) return; // (before its hello was asked for: nothing reads it)
    try {
      this.peer.take(m);
    } catch (err) {
      process.stderr.write(`${(err as Error).stack ?? err}\n`); // one message's trouble ends nothing
    }
  }

  private write(m: Message): void {
    if (this.closed) throw failed("gone", `${this.name} is closed (${this.why})`);
    let bytes: Uint8Array;
    try {
      bytes = encode(m);
    } catch (err) {
      throw failed("invalid", `not something the protocol carries: ${(err as Error).message}`);
    }
    this.child.stdin?.write(bytes);
  }

  private drained(): Promise<void> | null {
    const s = this.child.stdin;
    if (!s || !s.writableNeedDrain) return null;
    return new Promise((resolve) => {
      const done = () => {
        s.off("drain", done);
        s.off("close", done);
        resolve();
      };
      s.once("drain", done);
      s.once("close", done);
    });
  }

  /** The hellos, Galaxia's side (protocol.py's `exchange(first=False)`): the app's read, `check` reading it -- what it
   * says is why the app is refused, sent in Galaxia's hello as `refused` -> the app's hello. A GalaxiaError: refused,
   * gone (it ended before saying hello), invalid. */
  exchange(
    mine: Record<string, unknown>,
    check: (theirs: Record<string, unknown>) => string | null,
  ): Promise<Record<string, unknown>> {
    return new Promise<Message>((resolve, reject) => {
      if (this.closed) return reject(failed("gone", `${this.name}: it ended before saying hello`));
      this.hello = { resolve, reject };
      this.ends.push(() => {
        if (this.hello === null) return;
        this.hello = null;
        reject(failed("gone", `${this.name}: it ended before saying hello`));
      });
    }).then((m) => {
      const theirs = m.hello as Record<string, unknown>;
      const said = check(theirs);
      this.write({ hello: { ...mine, ...(said ? { refused: said } : {}) } });
      if (said) {
        this.lost(said);
        throw failed("refused", said);
      }
      this.theirs = theirs;
      return theirs;
    });
  }

  /** `call` asked of the app with `args`: its value, or {id, stream} (a stream); a GalaxiaError of its failure, or
   * "timeout" after `timeout` seconds with no answer (the request cancelled). */
  async request(
    call: string,
    args: Record<string, unknown>,
    timeout: number | null,
  ): Promise<{ value: unknown } | { id: number; stream: AsyncIterable<unknown> & { close(): void } }> {
    if (this.closed) throw failed("gone", `${call}: ${this.name} is closed (${this.why})`);
    const asked = this.peer.request(call, args);
    if (timeout === null) return asked as never;
    let timer: NodeJS.Timeout | undefined;
    const late = new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(failed("timeout", `${call}: no answer within ${g(timeout)} s`)), timeout * 1000);
    });
    try {
      return (await Promise.race([asked, late])) as never;
    } finally {
      clearTimeout(timer);
    }
  }

  /** Over from this side: the app sees its input end, every call waiting here fails ("gone"). */
  close(): void {
    this.lost("closed by this side");
  }

  /** Told once it ends (now, if it has). */
  onEnd(fn: (why: string) => void): void {
    if (this.closed) fn(this.why);
    else this.ends.push(fn);
  }

  private lost(why: string): void {
    if (this.closed) return;
    this.closed = true;
    this.why = why;
    this.peer.gone(`${this.name}: ${why}`);
    try {
      this.child.stdin?.end();
    } catch {
      // (closed already)
    }
    for (const fn of this.ends.splice(0)) {
      try {
        fn(why);
      } catch {
        // (its own)
      }
    }
  }
}

/** One app's process (module doc). `serve` answers what it asks; `calls` is what Galaxia's hello says it serves. */
export class AppProcess {
  readonly name: string;
  readonly folder: string;
  readonly command: string[];
  readonly serve: Serve;
  readonly calls: string[];
  readonly log: Log;
  readonly env: NodeJS.ProcessEnv | null;
  /** its manifest's label, said in the hello (the app's `galaxia.label`) */
  label = "";
  conn: Connection | null = null;
  proc: ChildProcess | null = null;
  /** its protocol another major: never started again */
  refused: string | null = null;
  /** why the last one ended, or failed to start */
  why = "";
  starts = 0;
  stopping = false;
  /** told each time a process is up (the desktop link, again) */
  readonly up: (() => void)[] = [];
  private supervising: Promise<void> | null = null;
  private changed: (() => void)[] = [];
  private stopWait: (() => void) | null = null;

  constructor(o: {
    name: string;
    folder: string;
    command: readonly string[];
    serve: Serve;
    calls: string[];
    log: Log;
    env?: NodeJS.ProcessEnv | null;
  }) {
    this.name = o.name;
    this.folder = o.folder;
    this.command = [...o.command];
    this.serve = o.serve;
    this.calls = o.calls;
    this.log = o.log;
    this.env = o.env ?? null;
  }

  get pid(): number | null {
    return this.proc?.pid ?? null;
  }

  /** Its connection, the process started if it isn't (and waited for, through a restart's backoff, `wait` seconds at
   * most). "gone": none came up; "refused": its protocol is another major. */
  async connection(wait = START_WAIT): Promise<Connection> {
    const end = Date.now() + wait * 1000;
    if (this.supervising === null && !this.stopping) this.supervising = this.supervise();
    for (;;) {
      if (this.refused) throw failed("refused", this.refused);
      if (this.conn !== null && !this.conn.closed) return this.conn;
      if (this.stopping) throw failed("gone", `${this.name}'s backend is stopped`);
      const left = end - Date.now();
      if (left <= 0) throw failed("gone", `${this.name}'s backend is not running` + (this.why ? `: ${this.why}` : ""));
      await this.change(Math.min(left, 500));
    }
  }

  async request(handler: string, args: Record<string, unknown>, timeout: number | null = CALL_WAIT) {
    return (await this.connection()).request(handler, args, timeout);
  }

  /** Stopped for good: its stdin closed, so it ends; else SIGTERM, else SIGKILL. */
  async stop(): Promise<void> {
    this.stopping = true;
    const proc = this.proc,
      conn = this.conn;
    this.stopWait?.();
    this.wake();
    conn?.close();
    if (proc) await end(proc);
    if (this.supervising) await Promise.race([this.supervising, sleep(STOP_WAIT * 3 * 1000)]);
  }

  // -- running it

  private async supervise(): Promise<void> {
    let tries = 0;
    while (!this.stopping) {
      const began = Date.now();
      await this.runOnce();
      if (this.stopping || this.refused) return;
      tries = (Date.now() - began) / 1000 >= STEADY ? 0 : tries;
      const delay = BACKOFF[Math.min(tries, BACKOFF.length - 1)];
      tries += 1;
      this.log.say(`restarting in ${g(delay)} s`);
      if (await this.pause(delay * 1000)) return;
    }
  }

  /** Waits `ms` -> whether it was stopped meanwhile. */
  private pause(ms: number): Promise<boolean> {
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        this.stopWait = null;
        resolve(this.stopping);
      }, ms);
      this.stopWait = () => {
        clearTimeout(timer);
        this.stopWait = null;
        resolve(true);
      };
    });
  }

  private async runOnce(): Promise<void> {
    const cmd = commandOf(this.command, this.folder, this.env ?? process.env);
    let proc: ChildProcess;
    try {
      proc = await started(cmd, this.folder, this.env ?? environment(this.name, this.folder, null));
    } catch (err) {
      this.why = `${cmd.join(" ")}: ${(err as Error).message}`;
      this.log.say(`could not start: ${this.why}`);
      this.wake();
      return;
    }
    this.starts += 1;
    this.log.say(`started: ${cmd.join(" ")} (pid ${proc.pid})`);
    const exited = new Promise<number | null>((resolve) =>
      proc.on("exit", (code, signal) => resolve(code ?? (signal ? -(osSignal(signal) ?? 0) : null))),
    );
    const logged = new Promise<void>((resolve) => {
      proc.stderr?.on("data", (chunk: Buffer) => this.log.write(chunk));
      proc.stderr?.on("end", () => resolve());
      proc.stderr?.on("error", () => resolve());
    });
    const conn = new Connection(proc, this.name, this.serve);
    this.proc = proc;
    let peer: Record<string, unknown> | null = null;
    let error: GalaxiaError | null = null;
    const hello = conn
      .exchange(
        {
          protocol: VERSION,
          calls: this.calls,
          app: this.name,
          ...(this.label ? { label: this.label } : {}),
        },
        (theirs) => refusal(VERSION, theirs.protocol, `${this.name} (its galaxia_app)`, "this Galaxia"),
      )
      .then(
        (p) => (peer = p),
        (e: GalaxiaError) => (error = e),
      );
    await Promise.race([hello, sleep(START_WAIT * 1000)]);
    if (peer !== null && !this.stopping) {
      this.why = "";
      const p = peer as Record<string, unknown>;
      this.log.say(`connected: ${String(p.library || "") || "its library unnamed"}, protocol ${String(p.protocol)}`);
      this.conn = conn;
      this.wake();
      for (const up of [...this.up]) setImmediate(() => up());
    } else {
      const err = error as GalaxiaError | null;
      if (err && err.kind === "refused") this.refused = err.message;
      this.why = err ? err.message : `it said no hello within ${g(START_WAIT)} s`;
      this.log.say(`not connected: ${this.why}`);
      conn.close();
      void end(proc);
    }
    const code = await exited;
    conn.close();
    await Promise.race([logged, sleep(2000)]);
    if (!this.why) this.why = `it ended (exit status ${code})`;
    this.log.say(`ended: exit status ${code}`);
    if (this.proc === proc) this.proc = null;
    if (this.conn === conn) this.conn = null;
    this.wake();
  }

  private change(ms: number): Promise<void> {
    return new Promise((resolve) => {
      const changed = this.changed;
      const done = () => {
        clearTimeout(timer);
        const at = changed.indexOf(done);
        if (at >= 0) changed.splice(at, 1);
        resolve();
      };
      const timer = setTimeout(done, ms);
      changed.push(done);
    });
  }

  private wake(): void {
    for (const fn of this.changed.splice(0)) fn();
  }
}

/** The process started (Popen's: its own session, its pipes) -> it, once it has; an Error: it could not be. */
function started(cmd: string[], cwd: string, env: NodeJS.ProcessEnv): Promise<ChildProcess> {
  return new Promise((resolve, reject) => {
    let proc: ChildProcess;
    try {
      proc = spawn(cmd[0], cmd.slice(1), { cwd, env, stdio: ["pipe", "pipe", "pipe"], detached: true });
    } catch (err) {
      reject(err);
      return;
    }
    proc.once("spawn", () => resolve(proc));
    proc.once("error", (err) => reject(err));
  });
}

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

function osSignal(name: NodeJS.Signals): number | undefined {
  return (
    { SIGHUP: 1, SIGINT: 2, SIGQUIT: 3, SIGKILL: 9, SIGTERM: 15, SIGABRT: 6, SIGSEGV: 11, SIGPIPE: 13 } as Record<
      string,
      number
    >
  )[name];
}

/** A process ended: its stdin closed first (it ends by itself), then SIGTERM, then SIGKILL -- its process group's,
 * else its own. */
export async function end(proc: ChildProcess): Promise<void> {
  const gone = () => proc.exitCode !== null || proc.signalCode !== null;
  const ended = new Promise<void>((resolve) => {
    if (gone()) resolve();
    else proc.once("exit", () => resolve());
  });
  try {
    proc.stdin?.end();
  } catch {
    // (closed already)
  }
  if (await within(ended, STOP_WAIT * 1000)) return;
  for (const [sig, wait] of [
    ["SIGTERM", STOP_WAIT * 1000],
    ["SIGKILL", null],
  ] as const) {
    try {
      process.kill(-(proc.pid as number), sig);
    } catch {
      try {
        proc.kill(sig);
      } catch {
        return;
      }
    }
    if (wait === null) {
      await ended;
      return;
    }
    if (await within(ended, wait)) return;
  }
}

function within(p: Promise<void>, ms: number): Promise<boolean> {
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), ms);
    p.then(() => {
      clearTimeout(timer);
      resolve(true);
    });
  });
}
