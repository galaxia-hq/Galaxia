// An agent's own executor (step 25) in relationships/ whole (relationships_home.ts's fixture): opened for it alone at
// its folder, in a task of the two; each agent of one task running its machine tools in its own; going with its agent
// into a task and out of one; kept as one agent's own in its record; closed with an agent discarded.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import type { Manifest } from "@galaxia/protocol";
import { heldExecutor } from "../src/relationships/access/serving.ts";
import type { Instance } from "../src/interfaces/relationships.ts";
import { manifest, platform, type Row } from "./relationships_home.ts";

describe("an agent's own executor (relationships/)", () => {
  it("opens an agent's own executor for it alone, in a task of the two, and keeps it with it (step 25)", async () => {
    const rows: Row[] = [
      { session_id: "c1", gatherer: "g", cwd: "" },
      { session_id: "c2", gatherer: "g", cwd: "" },
      { session_id: "c3", gatherer: "g", cwd: "" },
    ];
    const executor = manifest("executor", { instances: "per-folder", executor: true } as Partial<Manifest>);
    const { places, home, apps } = platform({ rows, apps: [executor, manifest("pad", { instances: "per-folder" })] });
    const work = path.join(home, "work");
    fs.mkdirSync(work);
    for (const r of rows) r.cwd = work;
    const ins = places.instances;
    const tasked = () => places.tasksKept.of("g").tasked;
    const one = (await places.serving.openOwn(rows[0])) as Instance;
    assert.deepEqual([one.agent, one.folder], ["c1", work]);
    assert.equal(tasked()[`app:${one.id}`], tasked().c1, "a task of the two");
    assert.deepEqual(ins.agentsOf(one.id), ["c1"]);
    const two = (await places.serving.openOwn(rows[1])) as Instance;
    assert.notEqual(two.id, one.id, "the same folder: each agent its own");
    assert.equal((await places.serving.openOwn(rows[1]))?.id, two.id, "its own again");
    const free = await ins.open("executor", "g", work); // (the user's: no one agent's)
    assert.ok(![one.id, two.id].includes(free.id), "no one agent's: another");
    // c2 put in c1's task: its executor goes with it, and each runs its own agent's machine tools
    await places.taskChange({ gatherer: "g", do: "add", to: "c1", items: ["c2"], name: "Both" });
    assert.equal(tasked()[`app:${two.id}`], tasked().c1);
    const named = places.tasksKept.of("g").tasks.find((t) => t.id === tasked().c1);
    assert.equal(named?.name, "Both", "made of an agent with its executor alone: named as asked");
    const known = places.tasksKept.of("g");
    assert.deepEqual(
      rows.map((r) => heldExecutor(ins, r, known)?.id ?? null),
      [one.id, two.id, free.id], // (c3, started before: none of its own -- its Local one, at its folder)
    );
    // taken out of the task, the agent and its executor a task again
    await places.taskChange({ gatherer: "g", do: "out", items: ["c2"] });
    assert.equal(tasked()[`app:${two.id}`], tasked().c2);
    assert.notEqual(tasked().c2, tasked().c1);
    // kept as one agent's own: its record says so
    const kept = apps.recorded.find(([id, kind]) => id === two.id && kind === "app_opened");
    assert.equal((kept?.[2].instance as Row).agent, "c2");
    // a discarded agent's own executor closed, out of its task
    await places.application.agentDiscarded("g", "c2");
    assert.equal(ins.get(two.id), null);
    assert.equal(tasked()[`app:${two.id}`], undefined);
  });
});
