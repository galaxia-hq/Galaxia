import { describe, expect, it } from "vitest";
import { agentsOn, executorOf, folderOn, LOCAL, machineLabel, machinesOf, machineTrouble } from "./executors";
import { listFrom } from "./list";
import { actorOf, openInstanceOf } from "./testing";
import type { Ctx, Home } from "./types";

const isExecutor = (app: string) => app === "executor";
const ctxOf = (home: Partial<Home>): Ctx =>
  ({ home: { gatherers: [], ...home }, now: () => 2000, apps: () => [] }) as unknown as Ctx;

describe("an agent's executor, as the home says it (step 25)", () => {
  const a1 = actorOf("a1", { cwd: "/w/one" }),
    a2 = actorOf("a2", { cwd: "/w/two" }),
    a3 = actorOf("a3", { cwd: "/w/three" });
  const instances = {
    x1: openInstanceOf("x1", "executor", "g", { folder: "~/one", machine: "vm", agent: "a1" }),
    x2: openInstanceOf("x2", "executor", "g", { folder: "/w/shared" }),
    x3: openInstanceOf("x3", "executor", "h", { folder: "/w/two", agent: "a2" }), // (another group's)
    p1: openInstanceOf("p1", "notepad", "g", { folder: "/w/two", agent: "a2" }),
  };
  const tree = listFrom({ tasks: { g: { tasks: [{ id: 1, name: null }], tasked: { a2: 1, "app:x2": 1 } } } });

  it("is its own executor window, else its task's that is no agent's own, else the Local one at its folder", () => {
    const ctx = ctxOf({ instances, ...tree });
    expect(executorOf(ctx, "g", a1, isExecutor)).toEqual({ id: "x1", machine: "vm", folder: "~/one", via: "own" });
    expect(executorOf(ctx, "g", a2, isExecutor)).toEqual({
      id: "x2",
      machine: LOCAL,
      folder: "/w/shared",
      via: "task",
    });
    expect(executorOf(ctx, "g", a3, isExecutor)).toEqual({
      id: null,
      machine: LOCAL,
      folder: "/w/three",
      via: "local",
    });
    // known by the channel it was started under, too
    const started = actorOf("b1", { session: { started_as: "a1" } as never });
    expect(executorOf(ctx, "g", started, isExecutor).id).toBe("x1");
  });

  it("lists the machines This Mac first, says what is wrong with one, and offers a folder on each", () => {
    expect(machinesOf({}).map((m) => m.name)).toEqual([LOCAL]);
    const machines = [
      { name: LOCAL, reach: [], home: "/h", state: "reachable", since: null, why: null, there: "/h" },
      { name: "box", reach: ["sh"], home: "~/.g", state: "reachable", since: null, why: null, there: "/r/.g" },
      {
        name: "vm",
        reach: ["ssh"],
        home: "~/.g",
        state: "unreachable",
        since: 1000,
        why: "its link ended",
        there: null,
      },
    ];
    expect(machinesOf({ machines }).map((m) => m.name)).toEqual([LOCAL, "box", "vm"]);
    expect([machineLabel(LOCAL), machineLabel("vm")]).toEqual(["This Mac", "vm"]);
    const ago = (t: number | null | undefined) => `${t} s`;
    expect(["local", "box", "vm", "gone"].map((n) => machineTrouble({ machines }, n, ago))).toEqual([
      "",
      "",
      "unreachable since 1000 s",
      "not listed any more",
    ]);
    expect([folderOn(a1, LOCAL), folderOn(a1, "vm"), folderOn(actorOf("z"), "vm")]).toEqual(["/w/one", "~/one", "~"]);
  });

  it("finds the agents whose own executor runs on a machine", () => {
    expect(agentsOn({ instances }, "vm", isExecutor)).toEqual([{ group: "g", channel: "a1" }]);
    expect(agentsOn({ instances }, LOCAL, isExecutor)).toEqual([{ group: "h", channel: "a2" }]);
  });
});
