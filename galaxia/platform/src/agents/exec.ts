// galaxia_exec (DESIGN.md, "Step 33"): an agent's tool calls as a Python program -- one of the platform's own tools,
// taken by agents/tools.ts's `call` as a kind of call of its own, and part of routing: every call the program makes is
// handed back to that same `call`, as the agent whose galaxia_exec call this is (`Caller`), so it is routed, checked
// and refused as the agent's own MCP call is.
//
// A program runs as a job of the supervisor (Jobs' `talk`: the platform starts no process itself), in a folder of its
// own, removed at its end: the watcher (exec/watch.py), outside the sandbox, which holds the limits -- its child's
// rlimits set before the sandbox starts, its memory watched on macOS -- and its one child the sandbox (sandbox.ts) with
// the library (exec/galaxia.py) in it. The job's stdin and stdout are the program's line protocol:
//
//     the start      {"start": {code, tools}} to it: the program, the tools the agent may call as it starts
//                    (tools.ts's `programTools`)
//     a call         {"id", "tool", "args"} from it -> {"id", "result": MCP's {content, isError}} -- or {"id",
//                    "error"}: refused before it was made (past the calls a program may make, or in flight, or a
//                    program from a program)
//     what it prints {"print": text} from it (its fds 1 and 2)
//     an image       {"show": {mime, data}} from it (galaxia.show; base64): an image part of the answer, after its
//                    text -- LIMITS.images at most, each LIMITS.image bytes at most, of IMAGE_TYPES; one past them
//                    said in what it printed instead (Shown)
//
// What it printed is the call's answer, cut past LIMITS.output -- with a line saying how it ended where it did not end
// well: an exit code, its time or memory passed, its call cancelled (the harness's Esc: MCP's `signal`). The job is
// killed then, its process group whole; an agent call it made still in flight cancelled with it (an app's tool
// already handed to its backend finishes, its answer dropped: apps/tools.ts takes no signal). Nothing of a program is
// kept for the next.
//
// What it did is recorded (33.2: DESIGN.md "Step 33", 7), in its agent's channel, through the `Recorder` tools.ts gives
// it -- records, never the conversation (galaxia/agents/model/event_types.py's EXEC_RECORDS):
//
//     exec_call   {run, n, tool, kind, short, input, ok, output (cut past KEPT_OUTPUT), took}: each call it made, as
//                 it came back (n: its place among the program's calls, from 1). A machine call is made with `call`
//                 `<run>:<n>` in its arguments (CALL_ID; any the program gave overridden, its input recorded as the
//                 program gave it): the id its executor's records of it (file_touched, executor.ran) and the history's
//                 row of it (knowledge/history/programs.py) share, so each is paired with its call; and without the
//                 `description` the platform gave its tool (DESCRIBED: a command's, for the user), which its input
//                 keeps
//     exec_ended  {run, code_sha256, ok, exit, took, calls}: the run, once it ended -- written, and flushed, before its
//                 answer goes back: the history reader pairs a galaxia_exec call with the latest run of its code
//                 before its result (knowledge/history/programs.py), so the run is there when the result is
//     task_started {task, kind "command", how "started", label, call, waited_on?}: a command its executor's `run` left
//                 running -- in the background, or past its wait (its answer `running`) -- its agent's background task
//                 from then on, as a harness's own record says one of its own (harnesses/base.py's Facts): `task` the
//                 executor's id of it, `label` its description (else its command), `call` its CALL_ID, which the
//                 executor's executor.ran of its end carries and which ends it (knowledge/state/step.py's `_ran`);
//                 `waited_on` as the program gave it (WAITED_ON), not given where it gave none. So Chat lists it
//                 among the agent's background tasks, and its status says it, until it ends
//
// The limits (the user's, 2026-12-06; constants until a setting has them): LIMITS -- each held outside the program:
// its time, calls and output here, its memory, CPU and files by the watcher, and its time by the watcher too, LIMITS.beyond
// seconds past it (TIME): so no program outlives its time where the platform is gone meanwhile (restarted) -- 6 of
// them did, for up to 21 hours, before (2026-12-08). No limit on the programs running at once, an agent's or in all
// (the user's, 2026-12-08): each ends at its time, and its agent can see and stop its own.
//
// What runs, the agent's own (the user's, 2026-12-08: a harness stops waiting for a long call -- Claude Code moves one
// past 120 s to the background -- while its program runs on): `running(agent)` lists the agent's programs running now
// (galaxia_running: tools.ts, with its commands), `kill(agent, id)` stops one (galaxia_kill) as Esc does -- its record
// says how it was stopped (exec_ended's `stopped`). A program that ends -- however: stopped, past its time, or
// done -- while a command of its is in flight (its executor's `run`, not left in the background) has that command
// stopped with it, found by its call's id among the executor's `running` and stopped with its `stop`; else its answer
// says why not. (A command it left running on purpose -- `background` -- is its agent's task: left running.)
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import readline from "node:readline";
import type { ListedTool } from "../interfaces/agents.ts";
import type { EventType, ToolResult } from "../interfaces/apps.ts";
import { NO_SUPERVISOR, type Jobs } from "../interfaces/services.ts";
import { rootFrom } from "../shared/build_paths.ts";
import { FLAGS, Sandboxes, type Made } from "./sandbox.ts";
import { endCommands, resultText, type RunningProgram } from "./running.ts";
export type { RunningProgram } from "./running.ts";

export const EXEC = "galaxia_exec";
/** The agent's programs and commands still running (tools.ts answers it: `running` and its executor's). */
export const RUNNING = "galaxia_running";
/** One of them stopped, by its id (tools.ts answers it: `kill`, else its executor's `stop`). */
export const KILL = "galaxia_kill";
/** A program's records (module doc), and their types as the log is told them: in the agent's channel alone. */
export const EXEC_CALL = "exec_call";
export const EXEC_ENDED = "exec_ended";
export const EXEC_TYPES: readonly EventType[] = [EXEC_CALL, EXEC_ENDED].map((name) => ({
  name,
  properties: [{ name: "channel", required: true, identifies: true }],
}));
/** A command a program left running, its agent's background task (module doc): the harnesses' own record of one
 * (galaxia/agents/model/event_types.py's TASK_STARTED), declared as they have it. */
export const TASK_STARTED = "task_started";
const RECORD_TYPES: readonly EventType[] = [
  ...EXEC_TYPES,
  { name: TASK_STARTED, properties: [{ name: "channel", required: false, identifies: false }] },
];
/** The most of a command a task's label keeps (characters): a harness's own label's (claude/transcript.py's). */
const LABEL_CHARS = 160;
/** The most of a call's output an exec_call keeps (characters), the rest said cut. */
export const KEPT_OUTPUT = 20_000;
/** A program's call's id (module doc: `exec_call`): its run's, and its place in it. */
export const CALL_ID = (run: string, n: number): string => `${run}:${n}`;

/** Where a run's records go (tools.ts's: its agent's channel and group), and the wait for them to be written. */
export interface Recorder {
  record(kind: string, payload: Record<string, unknown>): void;
  flush(): Promise<void>;
}

/** The host's writer as a program's records use it (apps/' `write` and `flush`). */
interface Writes {
  write(
    group: string,
    properties: Record<string, unknown>,
    events: Record<string, unknown>[],
    types: EventType[],
  ): void;
  flush(): Promise<void>;
}

/** AgentToolsParts' `record` and `flushRecords` (main.ts's): a record written in its group, in the agent's channel,
 * behind and in order with the host's own writes, `at` the platform's clock. */
export function programRecords(apps: Writes, now: () => number) {
  return {
    record: (group: string, channel: string, kind: string, payload: Record<string, unknown>) =>
      apps.write(
        group,
        { channel },
        [{ type: kind, payload: { ...payload, at: now() } }],
        RECORD_TYPES.filter((t) => t.name === kind),
      ),
    flushRecords: () => apps.flush(),
  };
}
/** What the watcher says on stderr when it killed its program for its memory (exec/watch.py's MEMORY). */
export const MEMORY = "galaxia_exec: stopped: memory";
/** What the watcher says on stderr when it killed its program past its time (exec/watch.py's TIME): `beyond` seconds
 * after the platform's own stop should have -- the platform gone meanwhile, or late. */
export const TIME = "galaxia_exec: stopped: time";

/** A program's limits: its time (`wall` seconds by default, `most` at most; the watcher's own stop `beyond` seconds
 * after it), memory and a file's size (bytes), what it prints (characters), its calls (all told, and at once), and the
 * images it shows (galaxia.show: how many, and each one's bytes). None on how many run at once (module doc). */
export const LIMITS = {
  wall: 120,
  most: 600,
  beyond: 10,
  memory: 1024 * 1024 * 1024,
  file: 1024 * 1024 * 1024,
  output: 30_000,
  calls: 1000,
  inFlight: 8,
  images: 5,
  image: 5 * 1024 * 1024,
};
export type Limits = typeof LIMITS;
/** The images a program may show (galaxia.show; the models' APIs take these), by their MIME types. */
export const IMAGE_TYPES: readonly string[] = ["image/png", "image/jpeg", "image/gif", "image/webp"];

/** A tool a program may call, as the start lists it: its kind, and for an app's or the executor's, whose it is. */
export interface ProgramTool extends ListedTool {
  kind: "app" | "machine" | "agent" | "platform";
  app?: string;
  tool?: string;
  /** The executor's `run`, its arguments DESCRIBED and WAITED_ON the platform's own (OWN_ARGS), never the tool's:
   * taken off before the call is made (`machineArgs`). */
  described?: boolean;
}

/** The argument a program gives a command for the user (DESCRIBED_ARG: Bash's `description`, the user's choice
 * 2026-12-07) -- what Chat shows as its line (knowledge/history/programs.py's `view`, calls.py's `label`); the
 * platform's, added to the executor's `run` as a program is given it (`described`), recorded in the exec_call's input
 * and never sent to the executor. */
export const DESCRIBED = "description";
const DESCRIBED_ARG = {
  type: "string",
  description:
    "What the command does, in a few words for the user, in the active voice ('Run the tests'): Chat shows it as " +
    "the command's line. Never sent to the executor.",
};

/** The argument a program gives a command it leaves running (WAITED_ON_ARG: the stand-in Bash's `waited_on`, the
 * user's two kinds, 2026-12-07): whether its agent waits on its result -- tests, a build -- or leaves it running once its
 * work is done -- a server, a watcher (Chat's "left running once its work was done"). The platform's, as DESCRIBED is:
 * recorded with its task (task_started) and the exec_call's input, never sent to the executor. Not required. */
export const WAITED_ON = "waited_on";
const WAITED_ON_ARG = {
  type: "boolean",
  description:
    "With background=True: True if you need its result (tests, a build, a script whose output you need), even if " +
    "you end your turn while it runs; False only if it is meant to keep running after your work is done (a server, " +
    "a preview, a watcher you start for the user). Chat lists it as one or the other while it runs; you are told in " +
    "your conversation when it ends. Never sent to the executor.",
};
/** The executor's `run`'s arguments the platform's own, as a program is given it (`described`), in their order. */
const OWN_ARGS: readonly [string, object][] = [
  [DESCRIBED, DESCRIBED_ARG],
  [WAITED_ON, WAITED_ON_ARG],
];

/** `schema` with OWN_ARGS among its properties, last (a program's positions of the rest unchanged). */
export function described(schema: unknown): ListedTool["inputSchema"] {
  const s = (schema && typeof schema === "object" ? schema : { type: "object" }) as Record<string, unknown>;
  const properties = (s.properties && typeof s.properties === "object" ? s.properties : {}) as Record<string, unknown>;
  const out = { type: "object", ...s, properties: { ...properties, ...Object.fromEntries(OWN_ARGS) } };
  return out as unknown as ListedTool["inputSchema"];
}

/** The arguments a machine call is made with: the program's, OWN_ARGS taken off where the platform gave the tool them
 * (`described`: never the executor's -- with them or without, the same arguments), and `call` its CALL_ID. */
function machineArgs(given: Record<string, unknown>, tool: ProgramTool, id: string): Record<string, unknown> {
  const out = { ...given };
  if (tool.described) for (const [name] of OWN_ARGS) delete out[name];
  out.call = id;
  return out;
}

/** The executor's id of the command a `run` answered still running (its answer `{id, running: true, ...}`: in the
 * background, or past its wait); null for one that ended, or an answer not the executor's. */
export function leftRunning(answer: string): string | null {
  try {
    const got = JSON.parse(answer) as { id?: unknown; running?: unknown };
    return got && got.running === true && typeof got.id === "string" && got.id ? got.id : null;
  } catch {
    return null;
  }
}

/** A command's background task as a program left it running (module doc: task_started), `call` its CALL_ID. */
export function commandTask(task: string, given: Record<string, unknown>, call: string): Record<string, unknown> {
  const said = [given[DESCRIBED], given.command].find((t) => typeof t === "string" && t.trim()) as string | undefined;
  const waited = given[WAITED_ON];
  return {
    task,
    kind: "command",
    how: "started",
    label: (said ?? "").split(/\s+/).filter(Boolean).join(" ").slice(0, LABEL_CHARS),
    call,
    ...(typeof waited === "boolean" ? { waited_on: waited } : {}),
  };
}

/** How a program was stopped, its exec_ended's `stopped`: Esc (its call cancelled), galaxia_kill, past its time, past
 * its memory. */
export type Stopped = "cancelled" | "killed" | "time" | "memory";

/** A program running now (`Programs.live`): whose, what `running` says of it, and how to stop it. */
interface Live {
  agent: string;
  description: string | null;
  began: number;
  timeout: number;
  calls: number;
  last: string | null;
  inFlight: number;
  kill: () => void;
  /** galaxia_kill came before its job had started (`kill` not yet the job's): stopped as soon as it has */
  killed: boolean;
  done: Promise<void>;
}

/** The most of a call's label `running` shows (characters). */
const LAST_CHARS = 120;
/** A call as `running` shows it: its tool, and what it was for -- its description, else its command or path. */
function lastCall(tool: string, given: Record<string, unknown>): string {
  const said = [given[DESCRIBED], given.command, given.path, given.page].find((t) => typeof t === "string" && t.trim());
  const line = typeof said === "string" ? said.split(/\s+/).filter(Boolean).join(" ") : "";
  return (line ? `${tool}: ${line}` : tool).slice(0, LAST_CHARS);
}

/** How long galaxia_kill waits for a program it stopped to end (ms): its commands stopped with it (`run`'s end). */
export const KILL_WAIT = 15_000;

/** A call a program makes, made as its agent's (tools.ts's `call`). */
export type Caller = (name: string, args: Record<string, unknown>, signal: AbortSignal) => Promise<ToolResult>;

const answer = (text: string, isError = false): ToolResult => ({ content: [{ type: "text", text }], isError });
/** A size in bytes, as an agent reads it. */
const sized = (n: number): string =>
  n >= 1024 ** 3 ? `${n / 1024 ** 3} GB` : n >= 1024 ** 2 ? `${Math.round(n / 1024 ** 2)} MB` : `${n} bytes`;

/** The folder of what a program runs: exec/ beside the platform's source (galaxia.py, the library; watch.py). */
export function execFolder(root: string = rootFrom(import.meta.dirname)): string {
  return path.join(root, "galaxia", "platform", "exec");
}

/** What a program printed, kept to `most` characters: its start and its end, what was between them counted. */
class Printed {
  private head = "";
  private tail = "";
  private cut = 0;
  private readonly most: number;
  constructor(most: number) {
    this.most = most;
  }

  add(text: string): void {
    const half = Math.floor(this.most / 2);
    if (this.head.length < half) {
      const room = half - this.head.length;
      this.head += text.slice(0, room);
      text = text.slice(room);
    }
    this.tail += text;
    if (this.tail.length > half) {
      this.cut += this.tail.length - half;
      this.tail = this.tail.slice(this.tail.length - half);
    }
  }

  text(): string {
    return this.cut ? `${this.head}\n... [${this.cut} characters cut] ...\n${this.tail}` : this.head + this.tail;
  }
}

/** An image part of an answer (MCP's). */
interface ImagePart {
  type: "image";
  data: string;
  mimeType: string;
}

/** The images a program showed (galaxia.show's {"show": {mime, data}}), each its answer's image part after its text:
 * `most` at most, of IMAGE_TYPES, each `bytes` at most -- one past them said in what it printed instead. */
class Shown {
  readonly parts: ImagePart[] = [];
  private readonly most: number;
  private readonly bytes: number;
  private readonly printed: Printed;
  constructor(most: number, bytes: number, printed: Printed) {
    this.most = most;
    this.bytes = bytes;
    this.printed = printed;
  }

  take(given: unknown): void {
    const g = (given && typeof given === "object" ? given : {}) as { mime?: unknown; data?: unknown };
    const mime = typeof g.mime === "string" ? g.mime : "";
    const data = typeof g.data === "string" ? g.data : "";
    const size = Buffer.from(data, "base64").length;
    const why = !IMAGE_TYPES.includes(mime)
      ? `not one of ${IMAGE_TYPES.join(", ")}`
      : size === 0
        ? "no bytes"
        : size > this.bytes
          ? `${sized(size)}, past the ${sized(this.bytes)} an image may be`
          : this.parts.length >= this.most
            ? `a program shows ${this.most} images at most`
            : "";
    if (why) return this.printed.add(`(galaxia.show: an image not shown: ${why})\n`);
    this.parts.push({ type: "image", data, mimeType: mime });
  }
}

export class Programs {
  private readonly jobs: Jobs | null;
  private readonly sandboxes: Sandboxes;
  private readonly folder: string;
  private readonly limits: Limits;
  private readonly tmp: string;
  /** the programs running now, by their runs' ids */
  private readonly live = new Map<string, Live>();

  /** `jobs`: the supervisor's (none: no program runs, every call refused saying so); `folder`: exec/'s. */
  constructor(
    o: { jobs?: Jobs | null; sandboxes?: Sandboxes; folder?: string; limits?: Partial<Limits>; tmp?: string } = {},
  ) {
    this.jobs = o.jobs ?? null;
    this.sandboxes = o.sandboxes ?? new Sandboxes({ jobs: this.jobs });
    this.folder = o.folder ?? execFolder();
    this.limits = { ...LIMITS, ...o.limits };
    this.tmp = o.tmp ?? os.tmpdir();
  }

  /** The programs of `agent` running now (galaxia_running), the oldest first. */
  running(agent: string): RunningProgram[] {
    const now = Date.now();
    return [...this.live.entries()]
      .filter(([, l]) => l.agent === agent)
      .map(([id, l]) => ({
        id,
        description: l.description,
        seconds: seconds(now - l.began),
        timeout: l.timeout,
        calls: l.calls,
        last: l.last,
        waiting: l.inFlight > 0,
      }));
  }

  /** The program `id` of `agent` stopped, as Esc stops one (galaxia_kill) -> whether it ended within `wait` ms (its
   * commands in flight stopped with it: `start`'s end); null: no program of `agent`'s runs with that id -- another
   * agent's the same as none. */
  async kill(agent: string, id: string, wait = KILL_WAIT): Promise<boolean | null> {
    const l = this.live.get(id);
    if (l === undefined || l.agent !== agent) return null;
    l.kill();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const late = new Promise<boolean>((r) => (timer = setTimeout(() => r(false), wait)));
    const ended = await Promise.race([l.done.then(() => true), late]);
    clearTimeout(timer);
    return ended;
  }

  /** The galaxia_exec call of `agent` (`args`: {code, timeout} -- and its `description`, the user's, told.ts's:
   * Chat's line for the program, and galaxia_running's), its program given `tools` and making each call
   * through `call` -> what it printed, and how it ended (module doc); what it did recorded through `recorder` (none:
   * not recorded -- a test's). */
  async run(
    agent: string,
    args: Record<string, unknown>,
    tools: readonly ProgramTool[],
    call: Caller,
    signal?: AbortSignal,
    recorder?: Recorder,
  ): Promise<ToolResult> {
    const limits = this.limits;
    const code = typeof args.code === "string" ? args.code : "";
    if (!code.trim()) return answer(`${EXEC}: \`code\`, the Python program to run`, true);
    const timeout = args.timeout === undefined || args.timeout === null ? limits.wall : Number(args.timeout);
    if (!(timeout > 0 && timeout <= limits.most))
      return answer(`${EXEC}: \`timeout\` is seconds, more than 0 and ${limits.most} at most`, true);
    const made = await this.sandboxes.made();
    if ("why" in made) return answer(`${EXEC}: this machine can't run a program in a sandbox: ${made.why}`, true);
    if (this.jobs?.talk === undefined) return answer(`${EXEC}: ${NO_SUPERVISOR}`, true);
    for (const file of ["galaxia.py", "watch.py"])
      if (!fs.existsSync(path.join(this.folder, file)))
        return answer(`${EXEC}: ${file} is missing from ${this.folder}`, true);
    const folder = fs.realpathSync(fs.mkdtempSync(path.join(this.tmp, "galaxia-exec-")));
    const run = crypto.randomUUID();
    let ended = () => {};
    const said = typeof args.description === "string" ? args.description.split(/\s+/).filter(Boolean).join(" ") : "";
    const live: Live = {
      agent,
      description: said || null,
      began: Date.now(),
      timeout,
      calls: 0,
      last: null,
      inFlight: 0,
      kill: () => void (live.killed = true), // (its job not started yet: `start` stops it once it has)
      killed: false,
      done: new Promise<void>((r) => (ended = r)),
    };
    this.live.set(run, live);
    try {
      return await this.start(run, live, made, folder, code, timeout, tools, call, signal, recorder);
    } catch (err) {
      return answer(`${EXEC}: the program could not start: ${(err as Error)?.message ?? String(err)}`, true);
    } finally {
      this.live.delete(run);
      ended();
      fs.rmSync(folder, { recursive: true, force: true });
    }
  }

  private async start(
    run: string,
    live: Live,
    made: Made,
    folder: string,
    code: string,
    timeout: number,
    tools: readonly ProgramTool[],
    call: Caller,
    signal?: AbortSignal,
    recorder?: Recorder,
  ): Promise<ToolResult> {
    const limits = this.limits;
    const began = live.began;
    const listed = new Map(tools.map((t) => [t.name, t]));
    // each call as it came back (module doc), recorded before the program is answered, so before its next call
    const recorded = (n: number, tool: string, input: unknown, ok: boolean, output: string, since: number) =>
      recorder?.record(EXEC_CALL, {
        run,
        n,
        tool,
        kind: listed.get(tool)?.kind ?? null,
        short: listed.get(tool)?.tool ?? null,
        input,
        ok,
        output: kept(output),
        took: seconds(Date.now() - since),
      });
    const sandboxed = this.sandboxes.command(made, path.join(this.folder, "galaxia.py"), folder);
    const held = {
      cpu: Math.ceil(timeout) + 1,
      memory: limits.memory,
      file: limits.file,
      wall: timeout + limits.beyond,
    };
    const watcher = [made.python.executable, ...FLAGS, path.join(this.folder, "watch.py"), JSON.stringify(held), "--"];
    const job = await (this.jobs as Required<Jobs>).talk([...watcher, ...sandboxed.argv], {
      wait: timeout,
      env: sandboxed.env,
      cwd: folder,
    });
    const printed = new Printed(limits.output);
    const shown = new Shown(limits.images, limits.image, printed);
    const calls = new AbortController(); // the calls in flight, cancelled as the program ends
    let stopped: "cancelled" | "killed" | null = null;
    let callsMade = 0;
    let inFlight = 0;
    const commands = new Map<number, string>(); // its executor `run`s in flight, not in the background: their labels
    const send = (message: unknown) => {
      if (!job.io.destroyed && job.io.writable) job.io.write(JSON.stringify(message) + "\n");
    };
    const stop = (why: "cancelled" | "killed") => {
      if (stopped !== null) return;
      stopped = why;
      void job.stop();
    };
    const cancel = () => stop("cancelled");
    live.kill = () => stop("killed");
    if (live.killed) stop("killed"); // (galaxia_kill while its job was starting)
    signal?.addEventListener("abort", cancel, { once: true });
    if (signal?.aborted) cancel();
    job.io.on("error", () => {}); // (written to after its end: the program is gone)
    readline.createInterface({ input: job.io, crlfDelay: Infinity }).on("line", (line) => {
      if (stopped !== null) return; // (what it prints while it is torn down -- Linux's sandbox ends a moment after -- dropped)
      let said: { id?: unknown; tool?: unknown; args?: unknown; print?: unknown; show?: unknown };
      try {
        said = JSON.parse(line) as typeof said;
      } catch {
        return printed.add(line + "\n"); // (not the library's: what the program printed before it took the line)
      }
      if (typeof said.print === "string") return printed.add(said.print);
      if (said.show !== undefined) return shown.take(said.show);
      const id = said.id;
      const tool = typeof said.tool === "string" ? said.tool : "";
      const given =
        said.args && typeof said.args === "object" && !Array.isArray(said.args)
          ? (said.args as Record<string, unknown>)
          : {};
      callsMade += 1;
      const n = callsMade;
      live.calls = callsMade;
      live.last = lastCall(tool, given);
      const since = Date.now();
      const refused = (error: string) => {
        recorded(n, tool, given, false, error, since);
        send({ id, error });
      };
      if (tool === EXEC) return refused(`${EXEC}: a program can't run another program`);
      if (callsMade > limits.calls) return refused(`${tool}: a program may make ${limits.calls} calls at most`);
      if (inFlight >= limits.inFlight)
        return refused(`${tool}: a program may have ${limits.inFlight} calls in flight at most`);
      inFlight += 1;
      live.inFlight = inFlight;
      const its = listed.get(tool);
      if (its?.kind === "machine" && its.tool === "run" && given.background !== true)
        commands.set(n, lastCall("command", given).replace(/^command: /, ""));
      call(tool, its?.kind === "machine" ? machineArgs(given, its, CALL_ID(run, n)) : given, calls.signal)
        .then((result) => {
          const text = resultText(result);
          recorded(n, tool, given, !result.isError, text, since);
          const task = its?.described && !result.isError ? leftRunning(text) : null;
          if (task !== null) recorder?.record(TASK_STARTED, commandTask(task, given, CALL_ID(run, n)));
          send({ id, result });
        })
        .catch((err: unknown) => refused(`${tool}: ${(err as Error)?.message ?? String(err)}`))
        .finally(() => {
          inFlight -= 1;
          live.inFlight = inFlight;
          commands.delete(n);
        });
    });
    send({ start: { code, tools, image: limits.image } }); // (`image`: past it, galaxia.show shrinks one first)
    const end = await job.done;
    signal?.removeEventListener("abort", cancel);
    calls.abort();
    const lines = end.stderr.split("\n");
    const memory = lines.includes(MEMORY);
    const late = end.timedOut || lines.includes(TIME);
    const stderr = (stopped !== null ? "" : end.stderr)
      .split("\n")
      .filter((l) => l !== MEMORY && l !== TIME)
      .join("\n")
      .trim();
    if (stderr) printed.add(stderr + "\n");
    const why: Stopped | null = late ? "time" : memory ? "memory" : stopped;
    let text = printed.text() || "(no output)";
    if (why === "time") text += `\n(stopped: it ran past its ${timeout} s)`;
    else if (why === "memory") text += `\n(stopped: it used more than ${sized(limits.memory)} of memory)`;
    else if (why === "cancelled") text += "\n(stopped: its call was cancelled)";
    else if (why === "killed") text += `\n(stopped: ${KILL})`;
    else if (end.code === null) text += "\n(killed)";
    else if (end.code !== 0) text += `\n(exit code ${end.code})`;
    for (const said of await endCommands(run, commands, tools, call)) text += `\n(${said})`;
    const failed = why !== null || end.code !== 0;
    if (recorder !== undefined) {
      // the run, written before its answer goes back (module doc): its result is never read before it
      recorder.record(EXEC_ENDED, {
        run,
        code_sha256: crypto.createHash("sha256").update(code, "utf8").digest("hex"),
        ok: !failed,
        exit: end.code,
        took: seconds(Date.now() - began),
        calls: callsMade,
        ...(why !== null ? { stopped: why } : {}),
      });
      await recorder.flush().catch(() => {}); // (a write that failed is the writer's to say: the answer goes back)
    }
    return { ...answer(text, failed), content: [{ type: "text", text }, ...shown.parts] };
  }
}

/** `text` kept to KEPT_OUTPUT characters, what was cut said. */
function kept(text: string): string {
  return text.length <= KEPT_OUTPUT
    ? text
    : `${text.slice(0, KEPT_OUTPUT)}\n... [${text.length - KEPT_OUTPUT} characters cut] ...`;
}

const seconds = (ms: number): number => Math.round(ms) / 1000;
