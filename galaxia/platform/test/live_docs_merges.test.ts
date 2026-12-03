// live_docs/: a large file's merges off the event loop (merges.ts; docs.ts's `queued`): an ask answered by the worker
// as at once; a small one at once, a slow room's by the worker; the worker's failure answered here instead; a large
// file's change on disk merged in a worker while another room's calls and the event loop go on -- the loop's stall
// measured with every merge on the event loop (as before) and with the worker -- its own room's next calls after it, in
// order.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import * as Y from "yjs";
import { answer, type Ask } from "@galaxia/livedocs/asks";
import { Rooms } from "../src/live_docs/rooms.ts";
import { INLINE_MAX, Merges, SLOW_MS } from "../src/live_docs/merges.ts";
import { drain, pageOf } from "./live_docs_pages.ts";

const TMP = fs.realpathSync(process.env.TMPDIR || os.tmpdir());

/** A text of `n` lines, as prose's: most different, every fourth blank and some a fence (lines that repeat: what makes
 * a diff slow). */
const textOf = (n: number): string =>
  Array.from({ length: n }, (_, i) =>
    i % 4 === 3 ? "\n" : i % 9 === 5 ? "```\n" : `line ${i} ${"word ".repeat(i % 23)}\n`,
  ).join("");

/** The longest the event loop was kept from a timer while `f()` ran and its promise settled: [its answer, ms]. */
async function stalled<T>(f: () => Promise<T>): Promise<[T, number]> {
  let last = performance.now();
  let most = 0;
  const timer = setInterval(() => {
    const now = performance.now();
    most = Math.max(most, now - last);
    last = now;
  }, 2);
  try {
    await new Promise((r) => setTimeout(r, 10));
    last = performance.now();
    const got = await f();
    most = Math.max(most, performance.now() - last);
    return [got, most];
  } finally {
    clearInterval(timer);
  }
}

describe("merges.ts: an ask answered at once or by the worker", () => {
  it("answers in the worker as at once: a merge, its edits, lines' opcodes", async () => {
    const merges = new Merges({ inlineMax: 0 }); // every ask the worker's
    try {
      const base = textOf(300);
      const mine = base.replace("line 10 ", "line 10 mine ");
      const theirs = base.replace("line 250 ", "line 250 theirs ");
      const asks: Ask[] = [
        { merge: [base, mine, theirs, [[3, 5]], [], false] },
        { edits: [base, theirs] },
        { opcodes: [base.split("\n"), mine.split("\n")] },
      ];
      for (const ask of asks) {
        const got = merges.answer(ask);
        assert.ok(got instanceof Promise);
        assert.deepEqual(await got, answer(ask));
      }
      assert.equal(merges.waiting, 0);
    } finally {
      merges.close();
    }
  });

  it("answers a small ask at once, a large one in the worker, and a slow room's there from then on", async () => {
    const merges = new Merges({ slowMs: 0 }); // (every ask answered at once is slow)
    try {
      const room = {};
      const small: Ask = { edits: ["a\n", "b\n"] };
      const text = textOf(20000);
      const big: Ask = { edits: [text, text.replace("line 5 ", "line 5 changed ")] };
      assert.ok(INLINE_MAX > 100_000 && SLOW_MS === 20);
      assert.ok(merges.answer(big) instanceof Promise);
      assert.deepEqual(merges.answer(small), [[0, 1, "b"]]); // at once (of no room)
      assert.deepEqual(merges.answer(small, room), [[0, 1, "b"]]); // at once: it was slow
      const again = merges.answer(small, room);
      assert.ok(again instanceof Promise); // its room's asks the worker's
      assert.deepEqual(await again, [[0, 1, "b"]]);
      assert.ok(!(merges.answer(small, {}) instanceof Promise)); // another room's: at once
    } finally {
      merges.close();
    }
  });

  it("answers here what a worker that ended was asked", async () => {
    const said: string[] = [];
    const merges = new Merges({ inlineMax: 0, say: (line) => said.push(line) });
    const ask: Ask = { edits: ["a\n", "b\n"] };
    const got = merges.answer(ask);
    merges.close(); // (its worker let go, with an ask not answered)
    assert.deepEqual(await got, [[0, 1, "b"]]);
    assert.deepEqual(said, []); // (closed: not a failure)
  });
});

describe("docs.ts: a large file's merge off the event loop", () => {
  let tmp = "";
  let big = "";
  let small = "";
  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(TMP, "gx-merges-"));
    big = path.join(tmp, "big.txt");
    small = path.join(tmp, "small.txt");
    fs.writeFileSync(big, textOf(20000)); // ~0.9 MB
    fs.writeFileSync(small, "a\nb\n");
  });
  afterEach(() => fs.rmSync(tmp, { recursive: true, force: true }));

  /** The large file's change on disk taken in by a look, a page having typed in it: the event loop's longest stall
   * meanwhile, and what another room's call waited. */
  async function merged(merges: Merges): Promise<{ stall: number; other: number; text: string; theirs: string }> {
    fs.writeFileSync(big, textOf(20000));
    const editors = new Rooms({ watch: false, merges });
    try {
      const { room, conn } = await editors.join(big, tmp, "p1", 1);
      const page = pageOf(drain(conn)[0][1]);
      const before = Y.encodeStateVector(page.doc);
      page.text.insert(0, "typed here\n");
      await editors.edit(big, tmp, "p1", Y.encodeStateAsUpdate(page.doc, before));
      const { conn: other } = await editors.join(small, tmp, "p2", 2);
      drain(other);
      const theirs = fs.readFileSync(big, "utf8").replace("line 18000 ", "line 18000 changed on disk ");
      fs.writeFileSync(big, theirs);
      let other_ = -1;
      const [, stall] = await stalled(async () => {
        const start = performance.now();
        const look = editors.look();
        await editors.state(small, tmp); // another room's call, meanwhile
        other_ = performance.now() - start;
        await look;
      });
      return { stall, other: other_, text: room.text.toString(), theirs };
    } finally {
      editors.close();
    }
  }

  it("keeps the event loop and another room's calls going; the same merge either way", async () => {
    const onLoop = await merged(new Merges({ inlineMax: Number.MAX_SAFE_INTEGER })); // every merge at once (before)
    const inWorker = await merged(new Merges());
    console.log(
      `a 0.9 MB file's change merged: the event loop stalled ${onLoop.stall.toFixed(0)} ms with the merge on it, ` +
        `${inWorker.stall.toFixed(0)} ms with it in the worker; another room's call answered in ` +
        `${onLoop.other.toFixed(0)} / ${inWorker.other.toFixed(0)} ms`,
    );
    assert.equal(inWorker.text, "typed here\n" + inWorker.theirs);
    assert.equal(inWorker.text, onLoop.text);
    assert.ok(onLoop.stall > 150, `on the loop: ${onLoop.stall} ms`);
    assert.ok(inWorker.stall < 100, `in the worker: ${inWorker.stall} ms`);
    assert.ok(inWorker.other < 50, `another room's call: ${inWorker.other} ms`);
  });

  it("runs a room's calls in order: one asked during its merge after it", async () => {
    const editors = new Rooms({ watch: false, merges: new Merges({ inlineMax: 0 }) });
    try {
      const { conn } = await editors.join(big, tmp, "p1", 1);
      const page = pageOf(drain(conn)[0][1]);
      const { conn: seen } = await editors.join(big, tmp, "p2", 2); // another page, which is sent both
      drain(seen);
      fs.writeFileSync(big, fs.readFileSync(big, "utf8").replace("line 2 ", "line 2 on disk "));
      const look = editors.look();
      const before = Y.encodeStateVector(page.doc);
      page.text.insert(0, "typed meanwhile\n");
      const edit = editors.edit(big, tmp, "p1", Y.encodeStateAsUpdate(page.doc, before));
      const room = editors.rooms.get(big)!;
      assert.equal(editors.queuedOps(room), 2); // the look's merge in the worker, the edit waiting for it
      assert.ok(room.text.toString().startsWith("line 0 \nline 1 ")); // (not applied yet)
      await Promise.all([look, edit]);
      const sent = drain(seen).filter(([name]) => name === "update");
      assert.deepEqual(
        sent.map(([, v]) => !!v.disk),
        [true, false],
      ); // the disk's change, then the page's edit
      const text = room.text.toString();
      assert.ok(text.startsWith("typed meanwhile\nline 0 ") && text.includes("line 2 on disk "));
      assert.equal(editors.queuedOps(room), 0);
    } finally {
      editors.close();
    }
  });
});
