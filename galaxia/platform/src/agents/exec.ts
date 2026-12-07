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
//
// What it printed is the call's answer, cut past LIMITS.output -- with a line saying how it ended where it did not end
// well: an exit code, its time or memory passed, its call cancelled (the harness's Esc: MCP's `signal`). The job is
// killed then, its process group whole; an agent call it made still in flight cancelled with it (an app's tool
// already handed to its backend finishes, its answer dropped: apps/tools.ts takes no signal). Nothing of a program is
// kept for the next.
//
// The limits (the user's, 2026-12-06; constants until a setting has them): LIMITS -- each held outside the program:
// its time, calls and output here, its memory, CPU and files by the watcher.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import readline from "node:readline";
import type { ListedTool } from "../interfaces/agents.ts";
import type { ToolResult } from "../interfaces/apps.ts";
import { NO_SUPERVISOR, type Jobs } from "../interfaces/services.ts";
import { rootFrom } from "../shared/build_paths.ts";
import { FLAGS, Sandboxes, type Made } from "./sandbox.ts";

export const EXEC = "galaxia_exec";
/** What the watcher says on stderr when it killed its program for its memory (exec/watch.py's MEMORY). */
export const MEMORY = "galaxia_exec: stopped: memory";

/** A program's limits: its time (`wall` seconds by default, `most` at most), memory and a file's size (bytes), what it
 * prints (characters), its calls (all told, and at once), and programs at once (an agent's, and in all). */
export const LIMITS = {
  wall: 120,
  most: 600,
  memory: 1024 * 1024 * 1024,
  file: 1024 * 1024 * 1024,
  output: 30_000,
  calls: 1000,
  inFlight: 8,
  perAgent: 2,
  all: 16,
};
export type Limits = typeof LIMITS;

/** A tool a program may call, as the start lists it: its kind, and for an app's or the executor's, whose it is. */
export interface ProgramTool extends ListedTool {
  kind: "app" | "machine" | "agent" | "platform";
  app?: string;
  tool?: string;
}

/** A call a program makes, made as its agent's (tools.ts's `call`). */
export type Caller = (name: string, args: Record<string, unknown>, signal: AbortSignal) => Promise<ToolResult>;

const answer = (text: string, isError = false): ToolResult => ({ content: [{ type: "text", text }], isError });
/** A size in bytes, as an agent reads it. */
const sized = (n: number): string => (n >= 1024 ** 3 ? `${n / 1024 ** 3} GB` : `${Math.round(n / 1024 ** 2)} MB`);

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

export class Programs {
  private readonly jobs: Jobs | null;
  private readonly sandboxes: Sandboxes;
  private readonly folder: string;
  private readonly limits: Limits;
  private readonly tmp: string;
  private readonly running = new Map<string, number>();
  private all = 0;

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

  /** The galaxia_exec call of `agent` (`args`: {code, timeout}), its program given `tools` and making each call
   * through `call` -> what it printed, and how it ended (module doc). */
  async run(
    agent: string,
    args: Record<string, unknown>,
    tools: readonly ProgramTool[],
    call: Caller,
    signal?: AbortSignal,
  ): Promise<ToolResult> {
    const limits = this.limits;
    const code = typeof args.code === "string" ? args.code : "";
    if (!code.trim()) return answer(`${EXEC}: \`code\`, the Python program to run`, true);
    const timeout = args.timeout === undefined || args.timeout === null ? limits.wall : Number(args.timeout);
    if (!(timeout > 0 && timeout <= limits.most))
      return answer(`${EXEC}: \`timeout\` is seconds, more than 0 and ${limits.most} at most`, true);
    if ((this.running.get(agent) ?? 0) >= limits.perAgent)
      return answer(`${EXEC}: you have ${limits.perAgent} programs running already; wait for one to end`, true);
    if (this.all >= limits.all)
      return answer(`${EXEC}: ${limits.all} programs are running on this platform; try again`, true);
    const made = await this.sandboxes.made();
    if ("why" in made) return answer(`${EXEC}: this machine can't run a program in a sandbox: ${made.why}`, true);
    if (this.jobs?.talk === undefined) return answer(`${EXEC}: ${NO_SUPERVISOR}`, true);
    for (const file of ["galaxia.py", "watch.py"])
      if (!fs.existsSync(path.join(this.folder, file)))
        return answer(`${EXEC}: ${file} is missing from ${this.folder}`, true);
    const folder = fs.realpathSync(fs.mkdtempSync(path.join(this.tmp, "galaxia-exec-")));
    this.running.set(agent, (this.running.get(agent) ?? 0) + 1);
    this.all += 1;
    try {
      return await this.start(made, folder, code, timeout, tools, call, signal);
    } catch (err) {
      return answer(`${EXEC}: the program could not start: ${(err as Error)?.message ?? String(err)}`, true);
    } finally {
      const left = (this.running.get(agent) ?? 1) - 1;
      if (left > 0) this.running.set(agent, left);
      else this.running.delete(agent);
      this.all -= 1;
      fs.rmSync(folder, { recursive: true, force: true });
    }
  }

  private async start(
    made: Made,
    folder: string,
    code: string,
    timeout: number,
    tools: readonly ProgramTool[],
    call: Caller,
    signal?: AbortSignal,
  ): Promise<ToolResult> {
    const limits = this.limits;
    const sandboxed = this.sandboxes.command(made, path.join(this.folder, "galaxia.py"), folder);
    const held = { cpu: Math.ceil(timeout) + 1, memory: limits.memory, file: limits.file };
    const watcher = [made.python.executable, ...FLAGS, path.join(this.folder, "watch.py"), JSON.stringify(held), "--"];
    const job = await (this.jobs as Required<Jobs>).talk([...watcher, ...sandboxed.argv], {
      wait: timeout,
      env: sandboxed.env,
      cwd: folder,
    });
    const printed = new Printed(limits.output);
    const calls = new AbortController(); // the calls in flight, cancelled as the program ends
    let cancelled = false;
    let callsMade = 0;
    let inFlight = 0;
    const send = (message: unknown) => {
      if (!job.io.destroyed && job.io.writable) job.io.write(JSON.stringify(message) + "\n");
    };
    const cancel = () => {
      cancelled = true;
      void job.stop();
    };
    signal?.addEventListener("abort", cancel, { once: true });
    if (signal?.aborted) cancel();
    job.io.on("error", () => {}); // (written to after its end: the program is gone)
    readline.createInterface({ input: job.io, crlfDelay: Infinity }).on("line", (line) => {
      if (cancelled) return; // (what it prints while it is torn down -- Linux's sandbox ends a moment after -- dropped)
      let said: { id?: unknown; tool?: unknown; args?: unknown; print?: unknown };
      try {
        said = JSON.parse(line) as typeof said;
      } catch {
        return printed.add(line + "\n"); // (not the library's: what the program printed before it took the line)
      }
      if (typeof said.print === "string") return printed.add(said.print);
      const id = said.id;
      const tool = typeof said.tool === "string" ? said.tool : "";
      const given =
        said.args && typeof said.args === "object" && !Array.isArray(said.args)
          ? (said.args as Record<string, unknown>)
          : {};
      callsMade += 1;
      if (tool === EXEC) return send({ id, error: `${EXEC}: a program can't run another program` });
      if (callsMade > limits.calls)
        return send({ id, error: `${tool}: a program may make ${limits.calls} calls at most` });
      if (inFlight >= limits.inFlight)
        return send({ id, error: `${tool}: a program may have ${limits.inFlight} calls in flight at most` });
      inFlight += 1;
      call(tool, given, calls.signal)
        .then((result) => send({ id, result }))
        .catch((err: unknown) => send({ id, error: `${tool}: ${(err as Error)?.message ?? String(err)}` }))
        .finally(() => (inFlight -= 1));
    });
    send({ start: { code, tools } });
    const end = await job.done;
    signal?.removeEventListener("abort", cancel);
    calls.abort();
    const memory = end.stderr.split("\n").includes(MEMORY);
    const stderr = (cancelled ? "" : end.stderr)
      .split("\n")
      .filter((l) => l !== MEMORY)
      .join("\n")
      .trim();
    if (stderr) printed.add(stderr + "\n");
    let text = printed.text() || "(no output)";
    if (end.timedOut) text += `\n(stopped: it ran past its ${timeout} s)`;
    else if (memory) text += `\n(stopped: it used more than ${sized(limits.memory)} of memory)`;
    else if (cancelled) text += "\n(stopped: its call was cancelled)";
    else if (end.code === null) text += "\n(killed)";
    else if (end.code !== 0) text += `\n(exit code ${end.code})`;
    return answer(text, end.timedOut || memory || cancelled || end.code !== 0);
  }
}
