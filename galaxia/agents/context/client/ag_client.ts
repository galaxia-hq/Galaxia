/**
 * The harness side's client of the context manager's server, for plugins that
 * run in Node or Bun (ag_client.py is the same for hooks in Python). Where
 * GALAXIA_CONTEXT_SOCKET names the home's context server (a Galaxia home's:
 * galaxia/agents/context/server.py, which the supervisor runs, one for every
 * harness) -- the home GALAXIA_HOME is in, its socket where that home keeps it,
 * never another's (`contextSocket`) -- it connects there -- on first use, again once the connection has
 * ended; otherwise it starts `python -m galaxia.agents.context.worker` on first use,
 * again if it has exited, over its stdin and stdout. Either way it sends one
 * JSON line per request and matches each answer line to its request by id,
 * in whatever order they come (the server answers sessions side by side). The
 * protocol is galaxia/agents/context/worker/__init__.py's; `harness` only names a
 * server's log.
 *
 * A request never rejects: it resolves with the answer, or with `{error}` when
 * the server is not there (its socket refuses, within CONNECT_WAIT_MS), goes
 * away, exits, cannot start, keeps exiting (three starts in a minute), or does
 * not answer in time -- so a broken server never blocks a model call. A read
 * cut off by the connection's end (the server restarted mid-call) is told it
 * once connected again, as a gap in its read log (the context server's `gap`).
 *
 * Environment: GALAXIA_CONTEXT_SOCKET; else GALAXIA_PYTHON (default python3),
 * GALAXIA_HOME (default ~/.galaxia), and a server's stderr goes to
 * <home>/agents/logs/<harness>_server.log. How long a call waits is the
 * constructor's `timeoutMs` (default 300000 ms).
 */

import { type ChildProcess, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, openSync, realpathSync } from "node:fs";
import { type Socket, createConnection } from "node:net";
import { homedir, tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

export const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..", "..", ".."); // <root>/ag/integrations/tools/ag_connection/this file
export const HOME = resolve((process.env.GALAXIA_HOME || join(homedir(), ".galaxia")).replace(/^~(?=$|\/)/, homedir()));
const TIMEOUT_MS = 300_000;
export const SOCKET_ENV = "GALAXIA_CONTEXT_SOCKET"; // the home's context server (the doc above)
const CONNECT_WAIT_MS = 1_000;
const READS = new Set(["read", "rewrite", "compaction"]); // what is told as a gap when cut off
const GAPS_KEPT = 100;

const SOCKET_MAX = 104; // sun_path's size on macOS (Linux: 108), its NUL among them

/** The home's context server's socket, where GALAXIA_CONTEXT_SOCKET names it and it is the one of the home GALAXIA_HOME is
 * in (Galaxia's home holds ag's as its ag/; its socket where galaxia/core/home.py's `context_socket` puts it); else "". */
export function contextSocket(env: NodeJS.ProcessEnv = process.env): string {
	const given = env[SOCKET_ENV] || "";
	if (!given || !env.GALAXIA_HOME) return "";
	const home = resolve(env.GALAXIA_HOME.replace(/^~(?=$|\/)/, homedir()));
	const sock = join(home, "run", "context.sock");
	let real = home;
	try {
		real = realpathSync(home);
	} catch {
		return "";
	}
	let expected = sock;
	if (Buffer.byteLength(join(real, "run", "context.sock")) >= SOCKET_MAX) {
		const key = createHash("sha256").update(real).digest("hex").slice(0, 16);
		expected = join(tmpdir(), `galaxia-${key}-context.sock`);
	} else if (Buffer.byteLength(sock) >= SOCKET_MAX) expected = join(real, "run", "context.sock");
	return given === expected ? given : "";
}

export type Answer = Record<string, any>;
type Pending = { resolve: (a: Answer) => void; timer: ReturnType<typeof setTimeout>; gap?: Answer };

/** The server process for one harness: started on first use, again if it has exited. */
export class AgClient {
	private child?: ChildProcess;
	private next = 1;
	private pending = new Map<number, Pending>();
	private starts: number[] = [];
	private socket?: Socket;
	private connecting?: Promise<string | undefined>;
	private gaps: Answer[] = [];
	readonly socketPath = contextSocket();

	readonly harness: string;
	readonly timeoutMs: number;

	constructor(harness: string, timeoutMs: number = TIMEOUT_MS) {
		this.harness = harness;
		this.timeoutMs = timeoutMs;
	}

	get log(): string {
		return join(HOME, "agents", "logs", `${this.harness}_server.log`); // the context side's logs
	}

	private start(): ChildProcess | undefined {
		const now = Date.now();
		this.starts = this.starts.filter((t) => now - t < 60_000);
		if (this.starts.length >= 3) return undefined; // exits at once, over and over: give up
		this.starts.push(now);
		mkdirSync(dirname(this.log), { recursive: true });
		const child = spawn(process.env.GALAXIA_PYTHON || "python3", ["-m", "galaxia.agents.context.worker"], {
			cwd: REPO,
			env: { ...process.env, PYTHONPATH: [REPO, process.env.PYTHONPATH].filter(Boolean).join(":") },
			stdio: ["pipe", "pipe", openSync(this.log, "a")],
		});
		createInterface({ input: child.stdout! }).on("line", (line) => {
			let answer: Answer;
			try {
				answer = JSON.parse(line);
			} catch {
				return;
			}
			const waiting = this.pending.get(answer.id);
			if (!waiting) return; // answered after its request timed out
			this.pending.delete(answer.id);
			clearTimeout(waiting.timer);
			waiting.resolve(answer);
		});
		const gone = (why: string) => {
			if (this.child === child) this.child = undefined;
			for (const [id, waiting] of this.pending) {
				clearTimeout(waiting.timer);
				waiting.resolve({ id, error: why });
			}
			this.pending.clear();
		};
		child.on("exit", (code, signal) => gone(`server exited (${signal ?? code}); see ${this.log}`));
		child.on("error", (err) => gone(`server failed to start: ${err.message}`));
		child.stdin!.on("error", () => {}); // a write after exit: the exit handler answers
		return child;
	}

	/** Connected to the home's context server: undefined, or why not. */
	private connect(): Promise<string | undefined> {
		if (this.connecting) return this.connecting;
		this.connecting = new Promise<string | undefined>((resolve) => {
			const socket = createConnection({ path: this.socketPath });
			const timer = setTimeout(() => {
				socket.destroy();
				resolve(`the context server is not reachable at ${this.socketPath}: no answer`);
			}, CONNECT_WAIT_MS);
			socket.once("error", (err) => {
				clearTimeout(timer);
				resolve(`the context server is not reachable at ${this.socketPath}: ${err.message}`);
			});
			socket.once("connect", () => {
				clearTimeout(timer);
				socket.removeAllListeners("error");
				socket.on("error", () => {}); // its end answers what waits ("close")
				this.socket = socket;
				createInterface({ input: socket }).on("line", (line) => this.answered(line));
				socket.once("close", () => this.lost(socket));
				for (const gap of this.gaps.splice(0)) socket.write(`${JSON.stringify({ ...gap, id: this.next++, op: "gap" })}\n`);
				resolve(undefined);
			});
		}).finally(() => {
			this.connecting = undefined;
		});
		return this.connecting;
	}

	private answered(line: string): void {
		let answer: Answer;
		try {
			answer = JSON.parse(line);
		} catch {
			return;
		}
		const waiting = this.pending.get(answer.id);
		if (!waiting) return; // answered after its request timed out (or a gap told)
		this.pending.delete(answer.id);
		clearTimeout(waiting.timer);
		waiting.resolve(answer);
	}

	private lost(socket: Socket): void {
		if (this.socket === socket) this.socket = undefined;
		for (const [id, waiting] of this.pending) {
			clearTimeout(waiting.timer);
			if (waiting.gap) this.gaps = [...this.gaps, waiting.gap].slice(-GAPS_KEPT);
			waiting.resolve({ id, error: `the context server's connection ended (${this.socketPath}): sent unmanaged` });
		}
		this.pending.clear();
	}

	private async requestSocket(op: string, body: Answer, timeoutMs: number): Promise<Answer> {
		if (!this.socket || this.socket.destroyed) {
			const why = await this.connect();
			if (why) return { error: why };
		}
		const socket = this.socket;
		if (!socket) return { error: `the context server's connection ended (${this.socketPath})` };
		const id = this.next++;
		const gap = READS.has(op)
			? {
					...Object.fromEntries(["gatherer", "properties", "process", "run"].filter((k) => k in body).map((k) => [k, body[k]])),
					at: new Date().toISOString(),
					lost: op,
				}
			: undefined;
		return new Promise((resolve) => {
			const timer = setTimeout(() => {
				this.pending.delete(id);
				resolve({ id, error: `no answer in ${timeoutMs} ms` });
			}, timeoutMs);
			this.pending.set(id, { resolve, timer, gap });
			// its id, op and group first: the context server routes it as it is
			socket.write(`${JSON.stringify({ id, op, gatherer: body.gatherer, ...body, id: id, op: op })}\n`);
		});
	}

	/** One request; resolves with the answer, or with `{error}` -- never rejects. */
	request(op: string, body: Answer = {}, timeoutMs = this.timeoutMs): Promise<Answer> {
		if (this.socketPath) return this.requestSocket(op, body, timeoutMs);
		if (!this.child || this.child.exitCode !== null) this.child = this.start();
		const child = this.child;
		if (!child) return Promise.resolve({ error: "the server keeps exiting; not restarted" });
		const id = this.next++;
		return new Promise((resolve) => {
			const timer = setTimeout(() => {
				this.pending.delete(id);
				resolve({ id, error: `no answer in ${timeoutMs} ms` });
			}, timeoutMs);
			this.pending.set(id, { resolve, timer });
			child.stdin!.write(`${JSON.stringify({ id, op, ...body })}\n`);
		});
	}

	/** Close the server's stdin: it finishes what it is answering and exits (the home's context server: this
	 * connection closed, the server left running). */
	stop(): void {
		this.socket?.end();
		this.socket = undefined;
		this.child?.stdin?.end();
		this.child = undefined;
	}
}
