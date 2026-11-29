// ag/integrations/tools/ag_connection/ag_client.ts over the home's context server's socket (GALAXIA_CONTEXT_SOCKET):
// each request a line, its id, op and group first, answered by id in any order; a server not there, or gone mid-call,
// answers {error} at once and never blocks the call; a read cut off is told as a gap once connected again. The server is
// a stand-in on a socket of the test's. Run: node --test.

import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { type Server, type Socket, createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { test } from "node:test";

process.env.GALAXIA_CONTEXT_SOCKET = ""; // (set per test, before each client is made)
const { AgClient, SOCKET_ENV, contextSocket } = await import("../../ag/integrations/tools/ag_connection/ag_client.ts");

type Line = Record<string, any>;
/** A stand-in context server on the socket of a home of its own (AG_HOME its ag/, as an agent's environment has it):
 * what it was sent, as lines, and as raw text. */
function stand(answer: (line: Line, socket: Socket) => void) {
	const dir = mkdtempSync(join(tmpdir(), "agc-"));
	mkdirSync(join(dir, "run"));
	const path = join(dir, "run", "context.sock");
	process.env.AG_HOME = join(dir, "ag");
	const got: Line[] = [];
	const raw: string[] = [];
	const sockets: Socket[] = [];
	const server: Server = createServer((socket) => {
		sockets.push(socket);
		createInterface({ input: socket }).on("line", (text) => {
			raw.push(text);
			const line = JSON.parse(text);
			got.push(line);
			answer(line, socket);
		});
	});
	const listening = new Promise<void>((ok) => server.listen(path, ok));
	return {
		path, got, raw, sockets, listening,
		close: () => new Promise<void>((ok) => { for (const s of sockets) s.destroy(); server.close(() => ok()); }),
		cleanup: () => rmSync(dir, { recursive: true, force: true }),
	};
}

test("a request goes over the socket, its id, op and group first, and is answered by id", async () => {
	const s = stand((line, socket) => socket.write(`${JSON.stringify({ id: line.id, echo: line.events })}\n`));
	await s.listening;
	process.env[SOCKET_ENV] = s.path;
	const c = new AgClient("t");
	try {
		const [a, b] = await Promise.all([c.request("rewrite", { gatherer: "g", events: [1] }),
			c.request("insert", { gatherer: "h", events: [2] })]);
		assert.deepEqual([a.echo, b.echo], [[1], [2]]);
		assert.match(s.raw[0], /^\{"id":\d+,"op":"rewrite","gatherer":"g",/); // routed as it is
	} finally {
		c.stop();
		await s.close();
		s.cleanup();
	}
});

test("answers come in any order", async () => {
	const held: Array<[Line, Socket]> = [];
	const s = stand((line, socket) => {
		held.push([line, socket]);
		if (held.length === 2) for (const [l, sock] of held.reverse()) sock.write(`${JSON.stringify({ id: l.id, op: l.op })}\n`);
	});
	await s.listening;
	process.env[SOCKET_ENV] = s.path;
	const c = new AgClient("t");
	try {
		const [a, b] = await Promise.all([c.request("read", { gatherer: "g" }), c.request("latest", { gatherer: "g" })]);
		assert.deepEqual([a.op, b.op], ["read", "latest"]);
	} finally {
		c.stop();
		await s.close();
		s.cleanup();
	}
});

test("only its own home's socket: another's named is not used, a server of its own over stdio in its place", () => {
	const dir = mkdtempSync(join(tmpdir(), "agc-"));
	try {
		process.env.AG_HOME = join(dir, "ag");
		process.env[SOCKET_ENV] = "/elsewhere/run/context.sock"; // (an agent's, inherited by a test of its own home)
		assert.equal(contextSocket(), "");
		assert.equal(new AgClient("t").socketPath, "");
		process.env[SOCKET_ENV] = join(dir, "run", "context.sock");
		assert.equal(contextSocket(), join(dir, "run", "context.sock"));
	} finally {
		rmSync(dir, { recursive: true, force: true });
	}
});

test("no server there: {error} at once, never a wait", async () => {
	const dir = mkdtempSync(join(tmpdir(), "agc-"));
	process.env.AG_HOME = join(dir, "ag");
	process.env[SOCKET_ENV] = join(dir, "run", "context.sock");
	const c = new AgClient("t");
	const t0 = Date.now();
	const got = await c.request("rewrite", { gatherer: "g", events: [] });
	assert.match(got.error, /not reachable/);
	assert.ok(Date.now() - t0 < 2_000);
});

test("a read cut off by the server's end is {error}, and told as a gap once connected again", async () => {
	let first = true;
	const s = stand((line, socket) => {
		if (line.op === "rewrite" && first) {
			first = false;
			socket.destroy(); // the server restarted mid-call
			return;
		}
		if (line.op !== "gap") socket.write(`${JSON.stringify({ id: line.id, ok: true })}\n`);
	});
	await s.listening;
	process.env[SOCKET_ENV] = s.path;
	const c = new AgClient("t");
	try {
		const cut = await c.request("rewrite", { gatherer: "g", properties: { channel: "c" }, run: "r1", events: [1] });
		assert.match(cut.error, /connection ended/);
		const next = await c.request("ping", {});
		assert.equal(next.ok, true);
		await new Promise((ok) => setTimeout(ok, 100));
		const gap = s.got.find((l) => l.op === "gap");
		assert.ok(gap, "the gap was told");
		assert.equal(gap!.gatherer, "g");
		assert.deepEqual(gap!.properties, { channel: "c" });
		assert.equal(gap!.lost, "rewrite");
		assert.equal(gap!.run, "r1");
	} finally {
		c.stop();
		await s.close();
		s.cleanup();
	}
});

test("no answer in time: {error}, the call let go", async () => {
	const s = stand(() => {});
	await s.listening;
	process.env[SOCKET_ENV] = s.path;
	const c = new AgClient("t", 200);
	try {
		const got = await c.request("rewrite", { gatherer: "g", events: [] });
		assert.match(got.error, /no answer in 200 ms/);
	} finally {
		c.stop();
		await s.close();
		s.cleanup();
	}
});
