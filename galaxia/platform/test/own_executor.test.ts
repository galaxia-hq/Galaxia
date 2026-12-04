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
import type { MachineSeen } from "../src/interfaces/machines.ts";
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

  it("moves an agent's own executor to another machine and folder, the one before closed (step 25.3)", async () => {
    const rows: Row[] = [
      { session_id: "c1", gatherer: "g", cwd: "" },
      { session_id: "c2", gatherer: "g", cwd: "" },
    ];
    const executor = manifest("executor", { instances: "per-folder", executor: true } as Partial<Manifest>);
    const { places, home } = platform({ rows, apps: [executor, manifest("pad", { instances: "per-folder" })] });
    const work = path.join(home, "work");
    fs.mkdirSync(work);
    for (const r of rows) r.cwd = work;
    const ins = places.instances;
    const tasked = () => places.tasksKept.of("g").tasked;
    const one = (await places.serving.openOwn(rows[0])) as Instance;
    const two = (await places.serving.openOwn(rows[1])) as Instance;
    const pad = await ins.open("pad", "g", work);
    await places.taskChange({ gatherer: "g", do: "add", to: "c1", items: [`app:${pad.id}`] });
    const task = tasked().c1;
    // to another machine: its window there for c1 alone, in its task; the one before closed and out of it
    const far = await places.moveOwn(rows[0], { machine: "vm", folder: "~/work" });
    assert.deepEqual([far.machine, far.folder, far.agent], ["vm", "~/work", "c1"]);
    assert.equal(ins.get(one.id), null);
    assert.equal(tasked()[`app:${one.id}`], undefined);
    assert.equal(tasked()[`app:${far.id}`], task, "in the agent's task, with its pad");
    assert.equal(tasked()[`app:${pad.id}`], task);
    assert.equal(heldExecutor(ins, rows[0], places.tasksKept.of("g"))?.id, far.id, "its machine tools there now");
    assert.equal(heldExecutor(ins, rows[1], places.tasksKept.of("g"))?.id, two.id, "another agent's: its own");
    // the same place again: the same window, nothing closed
    assert.equal((await places.moveOwn(rows[0], { machine: "vm", folder: "~/work" })).id, far.id);
    assert.ok(ins.get(far.id));
    // back to this machine, at another folder
    const back = await places.moveOwn(rows[0], { machine: null, folder: path.join(home, "other") });
    assert.deepEqual([back.machine ?? "local", back.folder, back.agent], ["local", path.join(home, "other"), "c1"]);
    assert.equal(ins.get(far.id), null);
    // a machine listed no more: each agent's own executor there closed -- its machine tools on this machine again
    const there = await places.moveOwn(rows[1], { machine: "vm", folder: "/srv/work" });
    const user = await ins.open("pad", "g", "/srv/pad", {}, "user", "vm"); // (no agent's own: left as it is)
    let listed = ["local", "vm"];
    const told: ((name: string) => void)[] = [];
    const said: string[] = [];
    places.followMachines(
      { onChange: (fn) => void told.push(fn), list: () => listed.map((name) => ({ name }) as MachineSeen) },
      (line) => void said.push(line),
    );
    told[0]("vm"); // (unreachable, say: still listed)
    await new Promise((ok) => setTimeout(ok, 20));
    assert.ok(ins.get(there.id));
    listed = ["local"];
    told[0]("vm"); // removed
    for (let i = 0; i < 50 && ins.get(there.id); i++) await new Promise((ok) => setTimeout(ok, 10));
    assert.equal(ins.get(there.id), null);
    assert.deepEqual(await places.closeOwnOn("vm"), [], "none left there");
    assert.deepEqual(said, []);
    assert.equal(tasked()[`app:${there.id}`], undefined);
    assert.ok(ins.get(user.id));
    assert.ok(ins.get(back.id), "another machine's: kept");
    assert.equal(heldExecutor(ins, rows[1], places.tasksKept.of("g")), null, "c2: none of its own, its Local one next");
  });
});
