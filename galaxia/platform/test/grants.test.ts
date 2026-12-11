// (37.3a) Grants (agents/grants.ts): what lets the galaxia app act for an agent once the asking call is over -- each a
// row of galaxia.db, the authority: its token kept hashed; presented by its app alone, for its act and target alone;
// used once, a replay refused, after a restart too (the rows kept); revoked by its asker, by a discard of its asker or
// target (closed is not discarded), and as the platform says (a subagent the user touched); the handover's minted once
// per old watch.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import { CLAIM_STALE, CLOSE_ANSWERED, CLOSE_SELF, Grants, TELL_END } from "../src/agents/grants.ts";
import { Store } from "../src/shared/store.ts";
import { open } from "./db_service.ts";

function home(): { file: string; store: Store; clock: { t: number }; grants: Grants } {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "grants-"));
  const file = path.join(dir, "galaxia.db");
  const store = new Store(file, open);
  const clock = { t: 2_000_000_000 };
  return { file, store, clock, grants: new Grants(store, () => clock.t) };
}

const refusal = (why: RegExp) => (e: Error & { status?: number }) => e.status === 403 && why.test(e.message);

describe("grants.ts: the galaxia app's grants to act once a call is over", () => {
  it("lists only registered pending watches, across restart and until cancelled or used", () => {
    const { store, grants } = home();
    const seen: string[] = [];
    const reader = new Grants(store, undefined, (who) => {
      seen.push(who);
    });
    const unregistered = reader.mint("galaxia", TELL_END, "w1", "not registered");
    const used = reader.mint("galaxia", TELL_END, "w1", "t1");
    const cancelled = reader.mint("galaxia", TELL_END, "w1", "t2");
    assert.equal(grants.watchesOf("w1").length, 0);
    for (const token of [used, cancelled]) reader.sawWatch(reader.check("galaxia", token, TELL_END));
    assert.deepEqual(
      grants.watchesOf("w1").map((g) => g.target),
      ["t1", "t2"],
    );
    assert.equal(grants.watchesOf("other").length, 0);
    reader.done(reader.claim("galaxia", used, TELL_END));
    reader.revoke("galaxia", cancelled, "withdrawn", "w1");
    assert.equal(grants.watchesOf("w1").length, 0);
    assert.deepEqual(seen, ["w1", "w1", "w1", "w1"]);
    assert.equal(grants.find(unregistered)?.acked, false);
  });

  it("keeps a grant's token hashed, never in clear", () => {
    const { file, grants } = home();
    const token = grants.mint("galaxia", TELL_END, "w1", "t1");
    assert.match(token, /^g1_[A-Za-z0-9_-]{22}$/);
    assert.equal(fs.readFileSync(file).includes(Buffer.from(token)), false);
    const g = grants.find(token);
    assert.deepEqual([g?.app, g?.act, g?.asker, g?.target, g?.source], ["galaxia", TELL_END, "w1", "t1", "call"]);
  });

  it("is refused from another app, for another act or another target -- and unknown", () => {
    const { grants } = home();
    const token = grants.mint("galaxia", TELL_END, "w1", "t1");
    assert.throws(() => grants.check("notes", token, TELL_END, "t1"), refusal(/another app's/));
    assert.throws(() => grants.check("galaxia", token, CLOSE_SELF, "t1"), refusal(/for tell_end, not close_self/));
    assert.throws(() => grants.check("galaxia", token, TELL_END, "t2"), refusal(/about another agent/));
    assert.throws(() => grants.check("galaxia", "g1_" + "x".repeat(22), TELL_END), refusal(/no such grant/));
    assert.equal(grants.check("galaxia", token, TELL_END, "t1").asker, "w1");
  });

  it("is used once: a second use refused, a replay after a restart too", () => {
    const { store, clock, grants } = home();
    const token = grants.mint("galaxia", TELL_END, "w1", "t1");
    grants.done(grants.claim("galaxia", token, TELL_END, "t1"));
    assert.throws(() => grants.claim("galaxia", token, TELL_END, "t1"), refusal(/already used/));
    const again = new Grants(new Store(store.file, open), () => clock.t); // (the platform started again: the rows kept)
    assert.throws(() => again.claim("galaxia", token, TELL_END, "t1"), refusal(/already used/));
    assert.equal(again.all().length, 1);
  });

  it("lets one use at a time: claimed, another refused until it is done or given back, or left stale", () => {
    const { clock, grants } = home();
    const token = grants.mint("galaxia", TELL_END, "w1", "t1");
    const first = grants.claim("galaxia", token, TELL_END, "t1");
    assert.throws(() => grants.claim("galaxia", token, TELL_END, "t1"), refusal(/under way/));
    grants.release(first); // (its watcher's box busy: told at a later look)
    const second = grants.claim("galaxia", token, TELL_END, "t1");
    clock.t += CLAIM_STALE + 1; // (its app went mid-way)
    const third = grants.claim("galaxia", token, TELL_END, "t1");
    assert.equal(grants.done(second), false); // (no longer its claim: the stale one's word changes nothing)
    assert.equal(grants.done(third), true);
    assert.throws(() => grants.claim("galaxia", token, TELL_END, "t1"), refusal(/already used/));
  });

  it("is revoked by its asker alone, and then refused, saying why", () => {
    const { grants } = home();
    const token = grants.mint("galaxia", TELL_END, "w1", "t1");
    assert.throws(() => grants.revoke("galaxia", token, "withdrawn", "w2"), refusal(/another agent's/));
    assert.throws(() => grants.revoke("notes", token, "withdrawn", "w1"), refusal(/another app's/));
    grants.revoke("galaxia", token, "withdrawn", "w1");
    assert.throws(() => grants.claim("galaxia", token, TELL_END, "t1"), refusal(/revoked \(withdrawn\)/));
  });

  it("is revoked once its asker or target is discarded, the row kept; another's grants not", () => {
    const { store, grants } = home();
    const watched = grants.mint("galaxia", TELL_END, "w1", "t1");
    const watching = grants.mint("galaxia", TELL_END, "t1", "x9");
    const other = grants.mint("galaxia", TELL_END, "w2", "t2");
    store.told((db) => store.discardActor(db, "g", "t1"));
    assert.throws(() => grants.check("galaxia", watched, TELL_END), refusal(/revoked \(discarded\)/));
    assert.throws(() => grants.check("galaxia", watching, TELL_END), refusal(/revoked \(discarded\)/));
    assert.equal(grants.check("galaxia", other, TELL_END).asker, "w2");
    assert.equal(grants.all().length, 3);
  });

  it("revokes a subagent's close-once-answered grant as the platform says (the user touched it), the rest kept", () => {
    const { grants } = home();
    const close = grants.mint("galaxia", CLOSE_ANSWERED, "lead", "sub");
    const watch = grants.mint("galaxia", TELL_END, "lead", "sub");
    grants.revokeOf("sub", "touched by the user", CLOSE_ANSWERED);
    assert.throws(() => grants.check("galaxia", close, CLOSE_ANSWERED), refusal(/touched by the user/));
    assert.equal(grants.check("galaxia", watch, TELL_END).target, "sub");
  });

  it("hands a kept watch over once: minted from its watcher and target, again only until the app keeps it", () => {
    const { grants } = home();
    const [a] = grants.handOver("galaxia", [{ id: 7, watcher: "w1", target: "t1" }]);
    assert.equal(a.id, 7);
    assert.deepEqual(
      [grants.find(a.token)?.source, grants.find(a.token)?.asker, grants.find(a.token)?.target],
      ["handover", "w1", "t1"],
    );
    const [b] = grants.handOver("galaxia", [{ id: 7, watcher: "w1", target: "t1" }]); // (the app went before keeping it)
    assert.throws(() => grants.check("galaxia", a.token, TELL_END), refusal(/handed over again/));
    grants.handedOver("galaxia", [7]);
    assert.deepEqual(grants.handOver("galaxia", [{ id: 7, watcher: "w1", target: "t1" }]), []); // minted no more
    grants.done(grants.claim("galaxia", b.token, TELL_END, "t1"));
    assert.equal(grants.all().filter((g) => g.handed === 7).length, 2);
  });

  it("(37.3b) revokes a handed-over grant not kept once the agent layer no longer hands its watch out", () => {
    const { grants } = home();
    const [a] = grants.handOver("galaxia", [{ id: 7, watcher: "w1", target: "t1" }]);
    const [b] = grants.handOver("galaxia", [{ id: 8, watcher: "w1", target: "t2" }]); // (7 told there meanwhile)
    assert.throws(() => grants.check("galaxia", a.token, TELL_END), refusal(/no longer handed out/));
    assert.equal(grants.check("galaxia", b.token, TELL_END).handed, 8);
    grants.handedOver("galaxia", [8]);
    assert.deepEqual(grants.handOver("galaxia", []), []); // (a kept one is the app's: not revoked by an empty one)
    assert.equal(grants.check("galaxia", b.token, TELL_END).acked, true);
  });

  it("(37.3b) hands open subagents over once: none the user touched, none the app holds a grant for already", () => {
    const { grants } = home();
    const minted = grants.mint("galaxia", CLOSE_ANSWERED, "lead", "s0"); // (in its starter's call)
    const touched = new Set(["s2"]);
    const subs = [
      { id: "s0", by: "lead" },
      { id: "s1", by: "lead" },
      { id: "s2", by: "lead" },
    ];
    const [a] = grants.handOverSubagents("galaxia", subs, (id) => touched.has(id));
    assert.equal(a.id, "s1");
    const g = grants.find(a.token);
    assert.deepEqual([g?.act, g?.asker, g?.target, g?.source], [CLOSE_ANSWERED, "lead", "s1", "handover"]);
    const [b] = grants.handOverSubagents("galaxia", subs, (id) => touched.has(id)); // (not kept yet: anew)
    assert.throws(() => grants.check("galaxia", a.token, CLOSE_ANSWERED), refusal(/handed over again/));
    grants.handedOverSubagents("galaxia", ["s1"]);
    assert.deepEqual(
      grants.handOverSubagents("galaxia", subs, (id) => touched.has(id)),
      [],
    ); // (kept: minted no more)
    assert.equal(grants.check("galaxia", b.token, CLOSE_ANSWERED).acked, true);
    assert.equal(grants.check("galaxia", minted, CLOSE_ANSWERED).target, "s0");
  });

  it("(37.3b) lets its asker's withdrawal lose to a use under way, and the platform's revocation not", () => {
    const { grants } = home();
    const t = grants.mint("galaxia", TELL_END, "w1", "t1");
    const claimed = grants.claim("galaxia", t, TELL_END, "t1"); // (being told)
    assert.equal(grants.revoke("galaxia", t, "withdrawn", "w1").revoked_at, null); // (unwatch: no watch waiting)
    grants.done(claimed);
    const u = grants.mint("galaxia", TELL_END, "w1", "t2");
    grants.claim("galaxia", u, TELL_END, "t2");
    assert.notEqual(grants.revoke("galaxia", u, "discarded").revoked_at, null); // (the platform's: at once)
  });
});
