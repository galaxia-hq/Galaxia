// Chat's backend's files of an agent's latest turn asked again as the turn goes on (chat/<agent>/files: keep.ts's
// `files`, @galaxia/turns' turnFiles): its own events read on from the newest read, not the whole turn again -- what a
// backend reading the turn whole gives, a result come after its call was read and a new call's touch among it.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import { FakeGalaxia } from "@galaxia/app/testing";
import { chats, setup } from "./backend.ts";
import type { PageAsk } from "@galaxia/turns/types";
import { AGENT, Log, NOW } from "./views.fixture.ts";

const FOLDER = path.resolve(import.meta.dirname, "..", ".."); // apps/chat: its app.toml
process.env.GALAXIA_FIRST_PARTY_APPS = path.dirname(FOLDER);
const CWD = "/w";

describe("Chat's backend's files of a turn going on", () => {
  let tmp: string, log: Log;
  const started: FakeGalaxia[] = [];
  /** A backend of its own data folder, its agent's events paged from `log`. */
  const start = async (name: string) => {
    const home = path.join(tmp, name);
    fs.mkdirSync(home);
    const data = path.join(home, "galaxia", "apps", "chat", "data");
    const fake = await FakeGalaxia.start((g) => setup(g, { chats: { saveMs: 10 } }), { folder: FOLDER, home, data });
    started.push(fake);
    const answers = fake.platform.answers;
    answers["agents.events"] = (a: PageAsk) => log.page(a);
    answers["agents.event_body"] = () => ({ value: null });
    answers["agents.watch_events"] = (a: PageAsk) => ({ page: log.page(a) });
    answers["agents.now"] = () => ({ now: NOW });
    return fake;
  };
  const files = async (fake: FakeGalaxia) => {
    const [status, got] = await fake.json(null, "GET", `chat/${AGENT}/files`, undefined, {
      query: { group: "g", cwd: CWD },
    });
    assert.equal(status, 200, JSON.stringify(got));
    return got as { files: unknown[]; commands: unknown[] };
  };
  /** The reads of the turn's own events (from its directory, its touches among them) since the last look. */
  const ownReads = () => {
    const got = log.asked.filter((a) => {
      const o = a as PageAsk & { cwd?: string; calls?: unknown };
      return o.cwd === CWD && !o.calls && !o.types && !(o.skip || []).includes("file_touched");
    });
    log.asked = [];
    return got;
  };
  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(os.tmpdir(), "chat-files-"));
    log = new Log();
    log.user("Hello.");
    log.add("agent_message", [{ kind: "text", role: "assistant", text: "Hi." }]);
  });
  afterEach(async () => {
    await chats?.close();
    for (const fake of started.splice(0)) await fake.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  });

  it("reads the latest turn's events on from the newest read: what a whole read gives", async () => {
    const start_ = log.user("Read a, then write b.").row;
    log.add("tool_call", [{ kind: "call", id: "t1", name: "Read", input: {}, files: { read: `${CWD}/a.ts` } }]);
    log.add("file_touched", [], { payload: { call: "t1", path: `${CWD}/a.ts`, how: "read", checked: true } });
    const fake = await start("one");
    const first = await files(fake);
    assert.deepEqual(
      ownReads().map((a) => a.after),
      [start_ - 1],
    );
    // the turn goes on: the read's result, its call read before; a write with its touch and result
    const newest = log.events.length;
    log.add("tool_output", [{ kind: "result", id: "t1", error: false, text: "a's lines" }]);
    log.add("tool_call", [{ kind: "call", id: "t2", name: "Write", input: {}, files: { writes: [`${CWD}/b.ts`] } }]);
    log.add("file_touched", [], { payload: { call: "t2", path: `${CWD}/b.ts`, how: "write", checked: true } });
    log.add("tool_output", [{ kind: "result", id: "t2", error: false, text: "written" }]);
    const again = await files(fake);
    assert.deepEqual(
      ownReads().map((a) => a.after),
      [newest - 1],
    ); // (on from the newest read: not the turn again)
    assert.notDeepEqual(again, first);
    assert.ok(again.files.length >= 1 && again.commands.length >= 2); // (the read's file; both calls)
    // what a backend of its own -- nothing of the turn kept -- reads whole
    await chats?.close();
    const whole = await files(await start("two"));
    assert.deepEqual(
      ownReads().map((a) => a.after),
      [start_ - 1],
    );
    // (its files and commands, which the turn's events make: the turns listed beside them are its view's, which the
    // first backend follows by its stream -- not pushed by the fake platform)
    assert.deepEqual([again.files, again.commands], [whole.files, whole.commands]);
  });
});
