// An executor's note to an agent at work, followed to its turn's end (apps/note_follow.ts; apps.ts's `woken`): carried
// by a model call after it, else sent at last as the message that starts its next turn -- with the note's `cid`, which
// the policies read to leave the note out -- or let go of with its agent; on fake agent layers.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import { parseManifest } from "@galaxia/protocol";
import { parse as parseToml } from "smol-toml";
import { Apps } from "../src/apps/apps.ts";
import { carried, followNote, type Followed } from "../src/apps/note_follow.ts";
import { Messenger } from "../src/apps/own_agents.ts";
import type { AppPlaces } from "../src/interfaces/apps.ts";
import type { AgentCalls } from "../src/interfaces/services.ts";
import { Clock } from "../src/shared/clock.ts";
import { Home } from "../src/shared/home_folder.ts";
import { Store } from "../src/shared/store.ts";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
const TMP = os.tmpdir();
const NOTE =
  '(From the executor: background command) Background command "nope" failed (exit code 127, after 0 s; ' +
  "executor command executor-1): read its output to see what it printed.";
const SAID = { kind: "command_ended", fields: { command: "nope", how: "Failed", code: 127, result: "exit 127" } };

/** An agent layer whose agent is in each of `codes` in turn (the last kept), whose log holds `events` (each {row,
 * type, payload}: app_events' answer, those after `after`), and whose terminal refuses `refusals` sends first. */
function layer(o: { codes: string[]; events?: Record<string, unknown>[]; refusals?: number }) {
  const asked: [string, Record<string, unknown>][] = [];
  let look = 0;
  let refusals = o.refusals ?? 0;
  const agents: AgentCalls = {
    call: async (op: string, args: Record<string, unknown> = {}) => {
      asked.push([op, args]);
      if (op === "session") return { session_id: args.agent };
      if (op === "agent_now") return { code: o.codes[Math.min(look++, o.codes.length - 1)], as_of: 40 };
      if (op === "app_events")
        return (o.events ?? []).filter(
          (e) => Number(e.row) > Number(args.after) && (args.types as string[]).includes(String(e.type)),
        );
      if (op === "send") {
        if (refusals-- > 0) throw Object.assign(new Error("its box holds text"), { details: { box: "holds" } });
        return { queued: false };
      }
      return null;
    },
    feed: async () => ({}) as never,
  };
  return { agents, asked, messenger: new Messenger(agents, {} as never, () => ({}) as never) };
}

const followed: Followed = {
  gatherer: "g",
  channel: "c1",
  text: NOTE,
  sender: "executor",
  said: SAID,
  cid: "note-1",
  asOf: 40,
};
const note = (row: number, cid = "note-1") => ({ row, type: "context_stream", payload: { text: NOTE, cid } });
const call = (row: number) => ({ row, type: "model_call", payload: {} });

describe("note_follow.ts: an executor's note followed to its agent's turn's end", () => {
  it("says a note is carried by a model call stored after it, not one before; not yet stored, null", async () => {
    assert.equal(await carried(layer({ codes: [], events: [call(41), note(42), call(43)] }).agents, followed), true);
    assert.equal(await carried(layer({ codes: [], events: [call(41), note(42)] }).agents, followed), false);
    assert.equal(
      await carried(layer({ codes: [], events: [note(42, "note-other"), call(43)] }).agents, followed),
      null,
    );
    const { agents, asked } = layer({ codes: [], events: [] });
    await carried(agents, followed);
    assert.deepEqual(asked[0], [
      "app_events",
      { group: "g", types: ["context_stream", "model_call"], after: 40, agent: "c1", limit: 500 },
    ]);
  });

  it("sends it, its cid with it, where the turn it came in ended with no call after it -- the race", async () => {
    const { agents, asked, messenger } = layer({ codes: ["running", "running", "idle"], events: [call(41), note(42)] });
    assert.equal(await followNote(agents, messenger, followed, { every: 1 }), "sent");
    const sent = asked.filter(([op]) => op === "send").map(([, a]) => a);
    assert.deepEqual(sent, [
      { agent: "c1", text: NOTE, sender: "executor", said: SAID, group: null, fullscreen: null, cid: "note-1" },
    ]);
  });

  it("sends nothing where a call after it carried it, whether its turn runs on or is over", async () => {
    for (const codes of [["idle"], ["running"]]) {
      const { agents, asked, messenger } = layer({ codes, events: [note(42), call(43)] });
      assert.equal(await followNote(agents, messenger, followed, { every: 1, most: 2000 }), "carried");
      assert.ok(!asked.some(([op]) => op === "send"), codes.join());
    }
  });

  it("tries a refused wake again, lets go of an agent closed or failed, and stops with the platform", async () => {
    const busy = layer({ codes: ["idle"], events: [note(42)], refusals: 2 });
    assert.equal(await followNote(busy.agents, busy.messenger, followed, { every: 1 }), "sent");
    assert.equal(busy.asked.filter(([op]) => op === "send").length, 3);
    for (const code of ["closed", "failed"]) {
      const gone = layer({ codes: ["running", code], events: [note(42)] });
      assert.equal(await followNote(gone.agents, gone.messenger, followed, { every: 1 }), "gone");
      assert.ok(!gone.asked.some(([op]) => op === "send"));
    }
    const stop = new AbortController();
    const runs = layer({ codes: ["running"], events: [note(42)] });
    const ended = followNote(runs.agents, runs.messenger, followed, { every: 5, signal: stop.signal });
    stop.abort();
    assert.equal(await ended, "left");
    const late = layer({ codes: ["idle"], events: [] }); // (its note never stored: left, not sent)
    assert.equal(await followNote(late.agents, late.messenger, followed, { every: 1 }), "left");
  });

  it("is what the host does with a note to an agent at work: kept with a cid, and sent with it once the turn ends", async () => {
    const MANIFEST = parseManifest(
      parseToml(fs.readFileSync(path.join(ROOT, "apps", "executor", "app.toml"), "utf8")) as Record<string, unknown>,
    );
    const i = { id: "e1e1e1e1e1e1e1e1", app: "executor", gatherer: "g", folder: "/w", title: "", data: {}, name: "" };
    const written: Record<string, unknown>[] = [];
    const events: Record<string, unknown>[] = [call(41)];
    const { agents, asked } = layer({ codes: ["running", "running", "running", "idle"], events });
    const host = new Apps({
      home: new Home(fs.mkdtempSync(path.join(TMP, "gx-follow-"))),
      clock: new Clock(),
      installed: {
        found: () => ({ apps: new Map([["executor", MANIFEST]]), broken: new Map() }),
        firstParty: () => true,
        origin: () => "path",
      },
      agents,
      log: { call: async () => ({ rows: [] }), feed: async () => ({}) as never },
      store: new Store(path.join(fs.mkdtempSync(path.join(TMP, "gx-follow-db-")), "galaxia.db")),
      serve: async () => null,
      callsServed: () => [],
      origin: () => null,
    });
    host.places = { get: () => i, agentsOf: () => ["c1"] } as unknown as AppPlaces;
    host.notes.every = 1;
    host.write = (_g, _props, got) => {
      written.push(...got); // (the log: stored after the call that was running)
      for (const e of got) events.push({ row: 42, type: e.type, payload: e.payload });
    };
    const outcome = new Promise((done) => (host.notes.followed = done));
    const payload = { stream: "Executor", author: "executor", text: NOTE, said: SAID };
    await host.insert("executor", i, [{ type: "context_stream", payload }], "c1");
    assert.equal(await outcome, "sent");
    const cid = (written[0].payload as Record<string, unknown>).cid;
    assert.ok(typeof cid === "string" && cid.startsWith("note-"));
    const sent = asked.filter(([op]) => op === "send").map(([, a]) => a);
    assert.deepEqual(sent, [
      { agent: "c1", text: NOTE, sender: "executor", said: SAID, group: null, fullscreen: null, cid },
    ]);
    await host.close();
  });
});
