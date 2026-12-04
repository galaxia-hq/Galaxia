// Groups: Manage groups' rows (model/rows.ts), the words a move says first (model/words.ts), and Manage groups drawn
// -- its switches asking first, each change made through Galaxia's calls and followed by the page, a new folder named
// in place, Esc closing the box being named or the question on top before the panel.
import { listFrom, withTitle } from "@galaxia/ui/home/list";
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CTX } from "./ctx";
import { endDrag } from "./drag";
import { Groups } from "./Manage";
import { buildManage } from "./model/rows";
import * as W from "./model/words";
import { closeGroups, openGroups } from "./groups";
import { useGroups } from "./store";
import { actor, gatherer, homeOf, playHost } from "./testing";

const lab = gatherer("lab", [actor("l1", { name: { text: "Lab one", by: "user" } })]);
const demo = gatherer("demo", [
  actor("d1", { name: { text: "Parser", by: "user" } }),
  actor("d2", { status: "closed" }),
  actor("crew", { role: "coordinator" }),
]);
const HOME = homeOf({
  gatherers: [demo, lab],
  ...listFrom({
    folders: { demo: { folders: [{ id: 5, parent: null, name: "Work" }], filed: { d1: 5 } } },
    places: { lab: { in: "demo", folder: 5 } },
  }),
});
const view = { folded: new Set<string>(), naming: null, inTask: () => false };

afterEach(() => {
  act(() => closeGroups());
  useGroups.setState({ move: null, naming: null, folded: new Set() });
  endDrag();
  cleanup();
});
const flush = () => act(async () => {});
const row = (text: string) =>
  [...document.querySelectorAll(".mg-dialog .mg-row")].find((r) =>
    r.querySelector(".mg-name")?.textContent?.includes(text),
  )!;
const question = () => document.querySelector("dialog.mv-dialog");

describe("Manage groups' rows", () => {
  it("lists each group, its folders and actors set in by depth, the closed counted", () => {
    playHost(HOME);
    const rows = buildManage(CTX, view);
    expect(rows.map((r) => [r.kind, r.key, r.depth])).toEqual([
      ["group", "demo", 0],
      ["folder", "demo/folder:5", 1],
      ["group", "lab", 2], // placed in Work: its own group there
      ["actor", "lab/l1", 3],
      ["actor", "demo/d1", 2],
      ["shut", "demo//shut", 1],
    ]);
    const folded = buildManage(CTX, { ...view, folded: new Set(["f:demo:5"]) });
    expect(folded.map((r) => r.key)).toEqual(["demo", "demo/folder:5", "demo//shut"]);
  });
});

describe("what a move between groups says first", () => {
  const a1 = actor("a1", { name: { text: "Parser", by: "user" } }),
    a2 = actor("a2", { name: { text: "Lexer", by: "user" }, status: "running", running: true });
  const home = homeOf({
    gatherers: [gatherer("g", [a1, a2]), gatherer("lab", [actor("b1")])],
    ...listFrom({ titles: { lab: "Lab" } }),
  });
  const w = (): W.Words => ({ ctx: CTX, label: (x) => (x === "browser" ? "Browser" : x) });
  it("who moves where, how many others each group has, who rebuilds, the apps going with them", () => {
    playHost(home);
    const lines = W.moveLines(w(), home.gatherers[0], home.gatherers[1], {
      actors: ["a1"],
      apps: [{ id: "i", app: "browser" }],
    });
    expect(lines[0]).toBe("Parser moves from the g group (1 other) to the Lab group (1 other).");
    expect(lines[2]).toBe("It rebuilds its context when it next runs.");
    expect(lines[3]).toBe("The app Browser goes with it.");
  });
  it("names those moving when they are more than one", () => {
    playHost(home);
    expect(W.moveNames(home.gatherers[0], ["a1"])).toBeNull();
    expect(W.moveNames(home.gatherers[0], ["a1", "a2"])).toEqual({ shown: ["Parser", "Lexer"], more: 0 });
  });
  it("one on its own: it leaves its group, with no coordinator agent", () => {
    playHost(home);
    expect(W.aloneLines(w(), home.gatherers[0], a1, false, "", [])).toEqual([
      "Parser leaves the g group (1 other) and works on its own. It won't share context with any other actor.",
      "It has no coordinator agent. Drag it into a group to bring it back.",
      "It rebuilds its context when it next runs.",
    ]);
  });
});

describe("Manage groups", () => {
  it("draws its rows with their switches, and follows the home as it changes", () => {
    const p = playHost(HOME);
    render(<Groups />);
    act(() => openGroups());
    const panel = document.querySelector("dialog.mg-dialog")!;
    expect(panel.querySelector("h3")?.textContent).toBe("Manage groups");
    expect([...row("Work").querySelectorAll(".mg-opt")].map((b) => [b.textContent, b.className])).toEqual([
      ["demo", "mg-opt on"],
      ["Own group", "mg-opt"],
    ]);
    expect(row("lab").className).toBe("mg-row group defines");
    act(() => p.setHome({ ...HOME, ...withTitle(HOME, "lab", "The lab") }));
    expect(row("The lab")).toBeTruthy();
  });

  it("asks before a folder gets a group of its own, then makes it through tree.make_group and the page follows", async () => {
    const p = playHost(HOME, { "tree.make_group": { own: { group: "Work", actors: ["d1"], apps: [] } } });
    render(<Groups />);
    act(() => openGroups());
    fireEvent.click([...row("Work").querySelectorAll(".mg-opt")][1]);
    expect(question()?.querySelector("h3")?.textContent).toBe("Give Work a group of its own?");
    expect(question()?.querySelector(".mv-line")?.textContent).toContain(
      "Work becomes a group of its own, in place, with the settings of demo.",
    );
    expect(p.made).toEqual([]); // asked, nothing done
    const go = question()!.querySelector<HTMLButtonElement>("button[type=submit]")!;
    expect(document.activeElement).toBe(go); // its button in focus, once there is one
    fireEvent.submit(question()!.querySelector("form")!);
    await flush();
    expect(p.made).toEqual([{ call: "tree.make_group", args: ["folder:5", {}] }]);
    expect(p.follows).toEqual([{ group: "demo", to: "Work", actors: ["d1"], apps: [] }]);
    expect(p.said).toEqual(["Work is a group of its own"]);
    expect(question()).toBeNull();
    expect(document.querySelector("dialog.mg-dialog")).toBeTruthy(); // over the panel, which stays
  });

  it("a group inside a folder back in the group around it: the merge's plan asked, its question, then merged", async () => {
    const p = playHost(HOME, {
      "tree.merge": (_node: unknown, _into: unknown, o?: { plan?: boolean }) =>
        o?.plan ? { folder: "lab", apps: [] } : { merged: { folder: 60, actors: ["l1"], apps: [], joined: {} } },
    });
    render(<Groups />);
    act(() => openGroups());
    fireEvent.click([...row("lab").querySelectorAll(".mg-opt")][0]);
    await flush();
    expect(p.made).toEqual([{ call: "tree.merge", args: ["group:lab", "folder:5", { plan: true }] }]);
    expect(question()?.querySelector("h3")?.textContent).toBe("Make lab part of demo again?");
    fireEvent.submit(question()!.querySelector("form")!);
    await flush();
    expect(p.made.at(-1)).toEqual({ call: "tree.merge", args: ["group:lab", "folder:5"] });
    expect(p.follows).toEqual([
      { group: "lab", to: "demo", actors: ["l1"], apps: [], joined: {}, open: [5, 60] }, // where it went, shown
    ]);
  });

  it("a refusal said in the question, its button there to press again; a plan refused says why", async () => {
    const p = playHost(HOME, {
      "tree.make_group": () => {
        throw new Error("no such folder");
      },
      "tree.move": () => {
        throw new Error("not in the home's one database");
      },
    });
    render(<Groups />);
    act(() => openGroups());
    fireEvent.click([...row("Work").querySelectorAll(".mg-opt")][1]);
    fireEvent.submit(question()!.querySelector("form")!);
    await flush();
    expect(question()?.querySelector(".mv-note")?.textContent).toBe("Not made: no such folder");
    expect(question()?.querySelector("button[type=submit]")).toBeTruthy();
    expect(p.follows).toEqual([]);
  });

  it("names a new folder in a row: Enter makes it through tree.make; Esc closes the box, not the panel", async () => {
    const p = playHost(HOME, { "tree.make": { made: "folder:9" } });
    render(<Groups />);
    act(() => openGroups());
    fireEvent.click(row("Work").querySelector(".mg-add")!);
    const box = document.querySelector<HTMLInputElement>(".mg-input")!;
    expect(document.activeElement).toBe(box);
    expect(box.placeholder).toBe("Folder name");
    fireEvent.keyDown(box, { key: "Escape" });
    expect(document.querySelector(".mg-input")).toBeNull();
    expect(document.querySelector("dialog.mg-dialog")).toBeTruthy();
    expect(p.closed).toBe(0);
    fireEvent.click(row("Work").querySelector(".mg-add")!);
    const again = document.querySelector<HTMLInputElement>(".mg-input")!;
    fireEvent.input(again, { target: { value: "Drafts" } });
    fireEvent.keyDown(again, { key: "Enter" });
    await flush();
    expect(p.made).toEqual([{ call: "tree.make", args: ["Drafts", { parent: "folder:5" }] }]);
    expect(p.follows).toEqual([{ group: "demo", to: "demo", open: [5, 9] }]);
  });

  it("refuses a folder's name one beside it has, saying why, and makes a group at the top", async () => {
    const p = playHost(HOME, {
      "tree.make": {
        made: "group:Ideas",
        nodes: [{ id: "group:Ideas", kind: "group", parent: null, name: "", hidden: null, closed: null }],
      },
    });
    render(<Groups />);
    act(() => openGroups());
    fireEvent.click(row("demo").querySelector(".mg-add")!);
    const box = document.querySelector<HTMLInputElement>(".mg-input")!;
    fireEvent.input(box, { target: { value: "work" } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(p.said).toEqual(['A folder named "Work" is already there']);
    expect(p.made).toEqual([]);
    fireEvent.click(document.querySelector(".mg-new")!);
    const top = document.querySelector<HTMLInputElement>(".mg-input")!;
    expect(top.placeholder).toBe("Folder name (a new group)");
    fireEvent.input(top, { target: { value: "Ideas" } });
    fireEvent.keyDown(top, { key: "Enter" });
    await flush();
    expect(p.made).toEqual([{ call: "tree.make", args: ["Ideas", { kind: "group" }] }]);
    expect(p.said.at(-1)).toBe("Made the group Ideas");
  });

  it("Esc: the question on top closed first, then the panel -- by its host; while a change is under way, neither", async () => {
    let done: (v: unknown) => void = () => {};
    const p = playHost(HOME, { "tree.make_group": () => new Promise((r) => (done = r)) });
    render(<Groups />);
    act(() => openGroups());
    fireEvent.click([...row("Work").querySelectorAll(".mg-opt")][1]);
    fireEvent.keyDown(question()!, { key: "Escape" });
    expect(question()).toBeNull();
    expect(p.closed).toBe(0);
    fireEvent.click([...row("Work").querySelectorAll(".mg-opt")][1]);
    fireEvent.submit(question()!.querySelector("form")!);
    fireEvent.keyDown(question()!, { key: "Escape" });
    expect(question()).toBeTruthy(); // under way: kept
    await act(async () => done({ own: { group: "Work", actors: [], apps: [] } }));
    expect(question()).toBeNull();
    fireEvent.keyDown(document.querySelector("dialog.mg-dialog")!, { key: "Escape" });
    expect(p.closed).toBe(1);
  });

  it("folds what is under a group or a folder, kept in this browser", () => {
    const p = playHost(HOME);
    render(<Groups />);
    act(() => openGroups());
    expect(row("Parser")).toBeTruthy();
    fireEvent.click(row("Work").querySelector("button.mg-fold")!);
    expect(row("Parser")).toBeUndefined();
    expect(row("lab")).toBeUndefined(); // a group inside it, folded with it
    expect(p.host.kept.list("ag-platform-manage-groups-folded")).toEqual(["f:demo:5"]);
  });
});
