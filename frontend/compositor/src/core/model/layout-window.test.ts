import { describe, expect, it } from "vitest";
import { load } from "./layout";
import { isAppItem, queryOf, specIn, specOf, windowLayout, type WindowSpec } from "./layout-window";

const actor: WindowSpec = {
  kind: "item",
  group: "demo",
  item: "ch1",
  task: "demo\u0000ch1",
  view: "terminal",
  name: "Fixes",
};
const app: WindowSpec = {
  kind: "item",
  group: "demo",
  item: "app:i7",
  task: "demo\u0000t3",
  app: "notepad",
  shut: "ch1",
};

describe("a window's spec", () => {
  it("goes over its address and back whole", () => {
    expect(specIn(`?${queryOf(actor)}`)).toEqual(actor);
    expect(specIn(`?${queryOf(app)}`)).toEqual(app);
    expect(specIn("")).toBeNull();
    expect(specIn("?window=not-json")).toBeNull();
  });

  it("is checked field by field: a kind, a group, an item and its task; an app's item names its app", () => {
    expect(specOf(null)).toBeNull();
    expect(specOf({ ...actor, kind: "tab" })).toBeNull();
    expect(specOf({ ...actor, group: "" })).toBeNull();
    expect(specOf({ ...actor, task: 3 })).toBeNull();
    expect(specOf({ ...app, app: undefined })).toBeNull();
    expect(specOf({ ...app, item: "app:" })).toBeNull();
    expect(specOf({ ...actor, item: "x".repeat(3000) })).toBeNull();
  });

  it("keeps only what its kind of item has: an actor's view, an app's app and the actor it keeps out of sight", () => {
    expect(specOf({ ...actor, app: "notepad", shut: "ch2" })).toEqual(actor);
    expect(specOf({ ...app, view: "files" })).toEqual(app);
    const unshut: WindowSpec = { ...app };
    delete unshut.shut;
    expect(specOf({ ...app, shut: "app:i8" })).toEqual(unshut); // (an actor, never an app's item)
    expect(isAppItem(app)).toBe(true);
    expect(isAppItem(actor)).toBe(false);
  });
});

describe("a window's layout", () => {
  it("is one tab showing the actor's task, its pane alone, in the view it showed", () => {
    const l = windowLayout(actor, 5);
    expect(l.tabs).toEqual([{ id: "w", name: "", tasks: [actor.task], screen: null, focus: actor.task }]);
    expect(l.current).toBe("w");
    expect(l.tasks[actor.task].left).toMatchObject({
      actors: ["ch1"],
      apps: [],
      focus: "ch1",
      views: { ch1: "terminal" },
    });
    expect(l.panes).toEqual({ here: ["demo", "ch1"], others: [] });
    expect(l.apps).toEqual([]);
  });

  it("is one tab showing the app's task, its panel alone: its task's actor out of sight", () => {
    const l = windowLayout(app, 5);
    expect(l.tasks[app.task].left).toMatchObject({
      actors: [],
      apps: [{ app: "notepad", id: "i7" }],
      focusApp: "i7",
      shut: "ch1",
    });
    expect(l.panes).toEqual({ here: null, others: [] });
    expect(l.apps).toEqual([{ app: "notepad", instance: "i7", g: "demo" }]);
  });

  it("reads as a layout kept: what the page starts from", () => {
    const l = windowLayout(actor, 5);
    const read = load((k) => (k === "ag-platform-layout" ? JSON.stringify(l) : null));
    expect(read.tabs).toEqual(l.tabs);
    expect(read.tasks).toEqual(l.tasks);
    expect(read.panes).toEqual(l.panes);
  });
});
