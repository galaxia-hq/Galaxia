/**
 * The request protocol's client in plain TypeScript, for Node and Bun with no dependencies -- imported by its path, as
 * galaxia/agents/execution/model_calls/reach.ts is, from a plugin running in a harness's own process (Python's: client.py,
 * aio.py; the frames, the hello and the answers: galaxia/utils/rpc/__init__.py's doc).
 *
 *     const client = new RpcClient(path, { interface: "context", version: "1.0" });
 *     const value = await client.call("op", { ...args }, { key, lane, timeoutMs });
 *     const feed = await client.feed("op", args);  for await (const item of feed) ...;  feed.cancel()
 *     await client.tell("op", args);  await client.ping();  client.close();
 *
 * It connects on its first call (within `connectMs`), says hello, and connects again on the next call once its
 * connection has ended. Calls go side by side, each answered by id. A call resolves with its answer's value, or
 * rejects with an RpcError of the kind it is answered with: "lost" where the connection ended first, "timeout" after
 * `timeoutMs` (the request cancelled on the way), "mismatch" where the server refuses this client's interface or
 * version. Each frame is a header line of JSON and then its body's bytes, read into a buffer of their size.
 */

import { type Socket, createConnection } from "node:net";

export const PROTOCOL = 1;
const CALL_WAIT_MS = 30_000;
const CONNECT_WAIT_MS = 2_000;
const HEADER_LIMIT = 1 << 16;
const EMPTY = Buffer.alloc(0);

export type Header = Record<string, unknown>;

export interface ClientOptions {
	/** the interface it speaks, and its version: the server refuses another */
	interface?: string;
	version?: string;
	/** the kind of caller it is, where the interface names kinds */
	caller?: string;
	/** more of its hello */
	hello?: Record<string, unknown>;
	/** how long a call waits for its answer, by default */
	timeoutMs?: number;
	/** how long a connection is tried for */
	connectMs?: number;
}

export interface CallOptions {
	key?: string;
	lane?: string;
	timeoutMs?: number;
}

/** A request refused or failed: its kind ("lost", "timeout", "mismatch", "invalid", "refused", ... or the
 * interface's own), its message and details. */
export class RpcError extends Error {
	readonly kind: string;
	readonly details: Record<string, unknown>;

	constructor(kind: string, message: string, details: Record<string, unknown> = {}) {
		super(message);
		this.name = "RpcError";
		this.kind = kind;
		this.details = details;
	}
}

type Message = { header: Header; body: Buffer };

/** A request's messages as they come: a call takes its first, a feed each. */
class Messages {
	private items: Message[] = [];
	private takers: ((m: Message) => void)[] = [];

	push(m: Message): void {
		const taker = this.takers.shift();
		if (taker) taker(m);
		else this.items.push(m);
	}

	next(): Promise<Message> {
		const m = this.items.shift();
		if (m) return Promise.resolve(m);
		return new Promise((resolve) => this.takers.push(resolve));
	}
}

function errorOf(header: Header): RpcError {
	const details = header.details && typeof header.details === "object" ? (header.details as Record<string, unknown>) : {};
	return new RpcError(String(header.error ?? "error"), String(header.message ?? header.error ?? "error"), details);
}

function valueOf(body: Buffer): unknown {
	return body.length ? JSON.parse(body.toString("utf8")) : null;
}

/** A feed's items as they come: `for await (const item of feed)`; `cancel()` when no longer wanted. */
export class RpcFeed<T> implements AsyncIterableIterator<T> {
	private client: RpcClient;
	private id: number;
	private messages: Messages;
	done = false;

	constructor(client: RpcClient, id: number, messages: Messages) {
		this.client = client;
		this.id = id;
		this.messages = messages;
	}

	[Symbol.asyncIterator](): AsyncIterableIterator<T> {
		return this;
	}

	async next(): Promise<IteratorResult<T>> {
		if (this.done) return { value: undefined, done: true };
		const { header, body } = await this.messages.next();
		if (header.item) return { value: valueOf(body) as T, done: false };
		this.done = true;
		this.client.forget(this.id);
		if ("error" in header) throw errorOf(header);
		return { value: undefined, done: true };
	}

	async return(): Promise<IteratorResult<T>> {
		this.cancel();
		return { value: undefined, done: true };
	}

	cancel(): void {
		if (this.done) return;
		this.done = true;
		this.client.cancel(this.id);
	}
}

/** A connection to a server (the file's doc). */
export class RpcClient {
	readonly path: string;
	readonly options: ClientOptions;
	server: Record<string, unknown> = {};
	private socket?: Socket;
	private connecting?: Promise<Socket>;
	private next = 1;
	private waiting = new Map<number, Messages>();
	private head: Buffer[] = [];
	private headLength = 0;
	private header?: Header;
	private body?: Buffer;
	private filled = 0;

	constructor(path: string, options: ClientOptions = {}) {
		this.path = path;
		this.options = options;
	}

	private hello(): Record<string, unknown> {
		const o = this.options;
		return {
			protocol: PROTOCOL,
			...(o.hello ?? {}),
			...(o.interface !== undefined ? { interface: o.interface } : {}),
			...(o.version !== undefined ? { version: o.version } : {}),
			...(o.caller !== undefined ? { caller: o.caller } : {}),
		};
	}

	/** Its connection, made and said hello on where there is none. */
	connect(): Promise<Socket> {
		if (this.socket && !this.socket.destroyed) return Promise.resolve(this.socket);
		if (this.connecting) return this.connecting;
		this.connecting = this.open().finally(() => {
			this.connecting = undefined;
		});
		return this.connecting;
	}

	private async open(): Promise<Socket> {
		const end = Date.now() + (this.options.connectMs ?? CONNECT_WAIT_MS);
		let socket: Socket | undefined;
		let why = "";
		while (!socket) {
			try {
				socket = await new Promise<Socket>((resolve, reject) => {
					const s = createConnection({ path: this.path });
					s.once("connect", () => {
						s.removeAllListeners("error");
						resolve(s);
					});
					s.once("error", reject);
				});
			} catch (err) {
				why = (err as Error).message;
				if (Date.now() >= end) throw new RpcError("lost", `nothing answers at ${this.path}: ${why}`);
				await new Promise((ok) => setTimeout(ok, 20));
			}
		}
		this.head = [];
		this.headLength = 0;
		this.header = undefined;
		this.body = undefined;
		socket.on("data", (chunk: Buffer) => this.take(socket, chunk));
		socket.on("error", () => {}); // its close answers what waits
		socket.once("close", () => this.lost(socket, `the connection to ${this.path} ended`));
		this.socket = socket;
		const id = this.next++;
		const messages = new Messages();
		this.waiting.set(id, messages);
		this.write(socket, { id, op: "hello" }, Buffer.from(JSON.stringify(this.hello())));
		const { header, body } = await messages.next();
		this.waiting.delete(id);
		if ("error" in header) {
			socket.destroy();
			throw errorOf(header);
		}
		this.server = (valueOf(body) ?? {}) as Record<string, unknown>;
		return socket;
	}

	private write(socket: Socket, header: Header, body: Buffer = EMPTY): void {
		const line = Buffer.from(`${JSON.stringify(body.length ? { ...header, bytes: body.length } : header)}\n`);
		socket.cork();
		socket.write(line);
		if (body.length) socket.write(body);
		socket.uncork();
	}

	private take(socket: Socket, chunk: Buffer): void {
		if (socket !== this.socket) return;
		let at = 0;
		while (at < chunk.length) {
			if (this.body && this.header) {
				const n = Math.min(this.body.length - this.filled, chunk.length - at);
				chunk.copy(this.body, this.filled, at, at + n);
				this.filled += n;
				at += n;
				if (this.filled === this.body.length) {
					const header = this.header;
					const body = this.body;
					this.header = undefined;
					this.body = undefined;
					this.dispatch(socket, header, body);
				}
				continue;
			}
			const nl = chunk.indexOf(10, at);
			if (nl < 0) {
				this.head.push(chunk.subarray(at));
				this.headLength += chunk.length - at;
				if (this.headLength > HEADER_LIMIT) socket.destroy();
				return;
			}
			this.head.push(chunk.subarray(at, nl));
			const line = Buffer.concat(this.head).toString("utf8");
			this.head = [];
			this.headLength = 0;
			at = nl + 1;
			let header: Header;
			try {
				header = JSON.parse(line) as Header;
			} catch {
				socket.destroy();
				return;
			}
			const size = typeof header.bytes === "number" ? header.bytes : 0;
			if (size > 0) {
				this.header = header;
				this.body = Buffer.allocUnsafe(size);
				this.filled = 0;
			} else this.dispatch(socket, header, EMPTY);
		}
	}

	private dispatch(socket: Socket, header: Header, body: Buffer): void {
		if ("op" in header) {
			if (!header.tell) this.write(socket, { id: header.id, error: "refused", message: "this client answers no requests" });
			return;
		}
		const id = header.id as number;
		const messages = this.waiting.get(id);
		if (!messages) return; // (answered after it was given up on)
		if (!header.feed && !header.item) this.waiting.delete(id);
		messages.push({ header, body });
	}

	private lost(socket: Socket, why: string): void {
		if (this.socket !== socket) return;
		this.socket = undefined;
		const waiting = this.waiting;
		this.waiting = new Map();
		for (const [id, messages] of waiting) messages.push({ header: { id, error: "lost", message: why }, body: EMPTY });
	}

	forget(id: number): void {
		this.waiting.delete(id);
	}

	cancel(id: number): void {
		this.waiting.delete(id);
		if (this.socket && !this.socket.destroyed) this.write(this.socket, { cancel: id });
	}

	private async ask(op: string, args: object, options: CallOptions, tell = false) {
		let socket = await this.connect();
		if (socket.destroyed || socket !== this.socket) socket = await this.connect(); // (closed meanwhile)
		const id = this.next++;
		const header: Header = { id, op };
		if (options.key !== undefined) header.key = options.key;
		if (options.lane !== undefined) header.lane = options.lane;
		if (tell) header.tell = true;
		const messages = new Messages();
		if (!tell) this.waiting.set(id, messages);
		const body = args && Object.keys(args).length ? Buffer.from(JSON.stringify(args)) : EMPTY;
		this.write(socket, header, body);
		return { id, messages };
	}

	private async first(op: string, id: number, messages: Messages, options: CallOptions): Promise<Message> {
		const wait = options.timeoutMs ?? this.options.timeoutMs ?? CALL_WAIT_MS;
		let timer: ReturnType<typeof setTimeout> | undefined;
		const timeout = new Promise<Message>((resolve) => {
			timer = setTimeout(() => {
				this.cancel(id);
				resolve({ header: { id, error: "timeout", message: `${op}: no answer in ${wait} ms` }, body: EMPTY });
			}, wait);
		});
		try {
			return await Promise.race([messages.next(), timeout]);
		} finally {
			clearTimeout(timer);
		}
	}

	/** `op` asked with `args`: its answer's value (an RpcFeed where it answers with one). */
	async call(op: string, args: object = {}, options: CallOptions = {}): Promise<unknown> {
		const { id, messages } = await this.ask(op, args, options);
		const { header, body } = await this.first(op, id, messages, options);
		if (header.feed) return new RpcFeed<unknown>(this, id, messages);
		this.waiting.delete(id);
		if ("error" in header) throw errorOf(header);
		return valueOf(body);
	}

	/** `op` asked, answered by a feed. */
	async feed(op: string, args: object = {}, options: CallOptions = {}): Promise<RpcFeed<unknown>> {
		const got = await this.call(op, args, options);
		if (!(got instanceof RpcFeed)) throw new RpcError("invalid", `${op} answered no feed`);
		return got;
	}

	/** `op` asked, answered by nothing: resolved once it is written. */
	async tell(op: string, args: object = {}, options: CallOptions = {}): Promise<void> {
		await this.ask(op, args, options, true);
	}

	/** The server's hello, and that it answers. */
	async ping(options: CallOptions = {}): Promise<Record<string, unknown>> {
		return (await this.call("ping", {}, options)) as Record<string, unknown>;
	}

	/** Its connection closed: what waits rejects "lost". It connects again on a later call. */
	close(): void {
		const socket = this.socket;
		if (socket) {
			this.lost(socket, "closed by its client");
			socket.destroy();
		}
	}
}
