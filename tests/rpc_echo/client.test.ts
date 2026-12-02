// galaxia/utils/rpc/client.ts, and the echo interface's generated client over it, against the Python server
// tests/test_rpc_ts.py serves (RPC_ECHO_SOCKET): calls side by side, large bodies, feeds and their cancel, errors by
// kind, a timeout, the hello's refusal, and a connection made again. Run by tests/test_rpc_ts.py: node --test.

import assert from "node:assert/strict";
import { test } from "node:test";

const { RpcClient, RpcError, RpcFeed } = await import("../../galaxia/utils/rpc/client.ts");
const { EchoClient } = await import("./echo_client.ts");

const path = process.env.RPC_ECHO_SOCKET || "";

test("calls go side by side, each answered by its id", async () => {
	const c = EchoClient.connect(path);
	try {
		const sums = await Promise.all(Array.from({ length: 50 }, (_, n) => c.add({ a: n, b: n })));
		assert.deepEqual(sums, Array.from({ length: 50 }, (_, n) => 2 * n));
		assert.equal(await c.add({ a: 7 }), 7); // its default put in by the server
		assert.equal(c.rpc.server.interface, "echo");
	} finally {
		c.rpc.close();
	}
});

test("large bodies there and back", async () => {
	const c = EchoClient.connect(path);
	try {
		for (const size of [160_000, 1_600_000, 16_000_000]) {
			const text = "é".repeat(size / 2);
			assert.equal(await c.echo({ data: text, key: "k", lane: "l" }), text);
		}
		const rows = Array.from({ length: 20_000 }, (_, n) => ({ n, text: "x".repeat(100) }));
		assert.deepEqual(await c.echo({ data: rows }), rows);
	} finally {
		c.rpc.close();
	}
});

test("a feed's items, and its cancel", async () => {
	const c = EchoClient.connect(path);
	try {
		const all: number[] = [];
		for await (const n of await c.count({ n: 5 })) all.push(n);
		assert.deepEqual(all, [0, 1, 2, 3, 4]);
		const some: number[] = [];
		for await (const n of await c.count({ n: 10_000, every: 0.005 })) {
			some.push(n);
			if (n === 2) break; // its return(): cancelled at the server
		}
		assert.deepEqual(some, [0, 1, 2]);
		const feed = await c.count({ n: 10_000, every: 0.005 });
		assert.ok(feed instanceof RpcFeed);
		feed.cancel();
		assert.equal(await c.add({ a: 1, b: 1 }), 2); // the connection goes on
	} finally {
		c.rpc.close();
	}
});

test("errors come back by their kinds; a timeout cancels the call", async () => {
	const c = EchoClient.connect(path, { caller: "test" });
	try {
		await assert.rejects(c.fail({ kind: "busy" }), (e: InstanceType<typeof RpcError>) => e.kind === "busy" && e.details.retry === 1);
		await assert.rejects(c.fail({ kind: "not_found" }), (e: InstanceType<typeof RpcError>) => e.kind === "not_found");
		await assert.rejects(c.rpc.call("add", { a: "x" }), (e: InstanceType<typeof RpcError>) => e.kind === "invalid");
		await assert.rejects(c.wait({ seconds: 5 }, { timeoutMs: 200 }), (e: InstanceType<typeof RpcError>) => e.kind === "timeout");
		assert.equal(await c.secret(), "the test's");
		const shape = { tag: "circle" as const, r: 1.5, color: "green" as const };
		assert.deepEqual(await c.shape({ shape }), ["it", shape]);
	} finally {
		c.rpc.close();
	}
});

test("a server that does not serve its version refuses it; nothing there is lost", async () => {
	const c = new RpcClient(path, { interface: "echo", version: "2.0" });
	await assert.rejects(c.ping(), (e: InstanceType<typeof RpcError>) => e.kind === "mismatch" && /2\.0/.test(e.message));
	const none = new RpcClient(`${path}.none`, { connectMs: 100 });
	await assert.rejects(none.ping(), (e: InstanceType<typeof RpcError>) => e.kind === "lost");
});

test("a closed connection is made again on the next call", async () => {
	const c = EchoClient.connect(path);
	try {
		assert.equal(await c.add({ a: 1 }), 1);
		const waiting = c.wait({ seconds: 5 });
		await new Promise((ok) => setTimeout(ok, 50)); // (sent)
		c.rpc.close();
		await assert.rejects(waiting, (e: InstanceType<typeof RpcError>) => e.kind === "lost");
		assert.equal(await c.add({ a: 2 }), 2);
	} finally {
		c.rpc.close();
	}
});
