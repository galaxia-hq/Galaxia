import { describe, expect, it } from "vitest";
import { listFrom } from "@galaxia/ui/home/list";
import { actorOf, gathererOf, openInstanceOf } from "@galaxia/ui/home/testing";
import {
  addBody,
  answerBody,
  defaultFolder,
  kindOf,
  missing,
  placesOf,
  runningOn,
  runsOn,
  stateOf,
  type Machine,
  type PanelHome,
} from "./model";

const machine = (name: string, more: Partial<Machine> = {}): Machine => ({
  name,
  reach: [],
  home: null,
  state: "reachable",
  since: null,
  why: null,
  there: null,
  local: name === "local",
  added_here: false,
  listed: true,
  ...more,
});

/** A home of group g: a task (4) of a1 and a2 with an executor window on box; a3 on its own; a coordinator; a closed
 * actor. */
function home(): PanelHome {
  const tree = listFrom({
    tasks: { g: { tasks: [{ id: 4, name: "Fix the tests" }], tasked: { a1: 4, a2: 4, "app:w1": 4 } } },
  });
  return {
    gatherers: [
      gathererOf("g", [
        actorOf("a1"),
        actorOf("a2"),
        actorOf("a3", { name: { text: "Alone", by: "user" } }),
        actorOf("crew", { role: "coordinator" }),
        actorOf("gone", { status: "closed" }),
      ]),
    ],
    ...tree,
    instances: {
      w1: { ...openInstanceOf("w1", "executor", "g", { folder: "/root/p" }), machine: "box" },
      w2: openInstanceOf("w2", "notes", "g"),
    },
  } as unknown as PanelHome;
}

describe("what a machine can be picked for", () => {
  it("each task with its executor window, and each actor on its own that is open (no coordinator)", () => {
    const got = placesOf(home());
    expect(got.map((p) => [p.key, p.name, p.task, p.actor, p.actors])).toEqual([
      ["g\u0000t4", "Fix the tests", 4, null, 2],
      ["g\u0000a3", "Alone", null, "a3", 1],
    ]);
    expect(got[0].executor?.id).toBe("w1");
    expect(runsOn(got[0])).toBe("box, in /root/p");
    expect(runsOn(got[1])).toBe("this Mac");
    expect(runningOn(got, "box").map((p) => p.name)).toEqual(["Fix the tests"]);
    expect(placesOf(null)).toEqual([]);
  });
});

describe("a machine, in words", () => {
  it("its kind, its state, the folder a task's commands run in there by default", () => {
    const all = [machine("local"), machine("vm", { kind: "gcloud" })];
    expect(
      kindOf(machine("c", { kind: "container", container: { name: "galaxia-c", host: "vm", image: "i" } }), all),
    ).toBe("a container on vm");
    expect(
      kindOf(machine("c", { kind: "container", container: { name: "galaxia-c", host: "local", image: "i" } }), all),
    ).toBe("a container on this Mac");
    expect(kindOf(machine("x", { reach: ["ssh", "x", "python3"] }))).toBe("ssh x python3"); // (not added here)
    expect(stateOf(machine("local"))).toBe("ready");
    expect(stateOf(machine("vm", { state: "unreachable" }))).toBe("unreachable");
    expect(stateOf(machine("vm", { listed: false }))).toBe("not added");
    expect(stateOf(machine("vm"))).toBe("connected");
    expect(stateOf(machine("vm", { since: Date.now() / 1000 }))).toMatch(/^connected since \d/);
    expect(defaultFolder(machine("c", { home_dir: "/root" }), null)).toBe("/root");
    expect(
      defaultFolder(
        machine("c", { home_dir: "/root", copied: { from: "/a", to: "/root/a", how: "git", files: 1, bytes: 1 } }),
        null,
      ),
    ).toBe("/root/a");
  });
});

describe("the form", () => {
  it("sends the kind's fields and what is filled in alone; says what it still needs", () => {
    expect(
      addBody("gcloud", { name: " vm ", zone: "z", instance: "i", project: "", host: "local", user: "me" }),
    ).toEqual({
      kind: "gcloud",
      name: "vm",
      zone: "z",
      instance: "i",
    });
    expect(addBody("container", { name: "c", on: "vm", host: "box", folder: "~/p" })).toEqual({
      kind: "container",
      name: "c",
      host: "vm", // (the machine it runs on: not a server's field)
      folder: "~/p",
    });
    expect(addBody("container", { name: "c" }).host).toBe("local");
    expect(addBody("ssh", { name: "s", host: "box", on: "vm" })).toEqual({ kind: "ssh", name: "s", host: "box" });
    expect(missing("ssh", { name: "s" })).toEqual(["Server"]);
    expect(missing("container", {})).toEqual(["Name"]);
  });

  it("answers what a job asks: into the folder there, another (a full path there), or no copy", () => {
    const job = { id: "j1" };
    expect(answerBody(job, "into")).toEqual({ job: "j1", choice: "into" });
    expect(answerBody(job, "skip")).toEqual({ job: "j1", choice: "skip" });
    expect(answerBody(job, "other", " /home/u/w2 ")).toEqual({ job: "j1", choice: "other", folder: "/home/u/w2" });
    expect(answerBody(job, "other", "w2")).toBeNull();
    expect(answerBody(job, "other")).toBeNull();
  });
});
