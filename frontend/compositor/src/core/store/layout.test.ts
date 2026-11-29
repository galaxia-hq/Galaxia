// The layout's store (./layout.ts): changed by the model's rules, read by its tasks' keys as they are now, kept in this
// browser under one key -- what is this page's alone left out -- and not while a bar is being dragged.
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import * as M from "../model/layout";
import * as store from "./layout";

const kept = () => JSON.parse(localStorage.getItem(M.KEY) || "null");

describe("the layout's store", () => {
  beforeEach(() => {
    localStorage.clear();
    store.resetLayout();
  });
  afterEach(() => store.keysWith((k) => [k]));

  it("starts from what was kept, and is changed by the model's rules", () => {
    const was = M.open(M.empty("t1"), "g\u0000a");
    localStorage.setItem(M.KEY, JSON.stringify(was));
    store.startLayout();
    expect(M.shown(store.now())).toEqual(["g\u0000a"]);
    store.update(M.open, "g\u0000b", true);
    expect(M.shown(store.now())).toEqual(["g\u0000a", "g\u0000b"]);
  });

  it("reads each task by its key now: an item joined a task as the task, a task that lost one as itself and it", () => {
    store.startLayout(() => null);
    store.update(M.open, "g\u0000a");
    store.update(M.open, "g\u0000t1", true);
    store.keysWith((k) => (k === "g\u0000a" ? ["g\u0000t2"] : k === "g\u0000t1" ? ["g\u0000t1", "g\u0000c"] : [k]));
    expect(M.shown(store.now())).toEqual(["g\u0000t2", "g\u0000t1", "g\u0000c"]);
    store.update(M.closeHere, "g\u0000c"); // a rule applied to the keys as they are now
    expect(M.shown(store.layout())).toEqual(["g\u0000t2", "g\u0000t1"]);
  });

  it("keeps the layout under one key, but what is the page's alone; not while a bar is dragged", () => {
    store.startLayout(() => null);
    store.update(M.open, "g\u0000a");
    store.update(M.focusOn, "g\u0000a", true);
    store.update(M.setEntered, "g\u0000a");
    store.update(M.layOut, "g\u0000a", true);
    store.persist();
    const k = kept();
    expect(k.tabs[0].tasks).toEqual(["g\u0000a"]);
    for (const page of M.PAGE_ONLY) expect(k).not.toHaveProperty(page);
    store.dragging(true);
    store.update(M.open, "g\u0000b", true);
    store.persist();
    expect(kept().tabs[0].tasks).toEqual(["g\u0000a"]); // (each move of the bar would write it all)
    store.dragging(false);
    store.persist();
    expect(kept().tabs[0].tasks).toEqual(["g\u0000a", "g\u0000b"]);
  });

  it("drops the keys of before once it keeps its own", () => {
    const old = { tabs: [{ id: "s1", tasks: ["g\u0000a"] }], current: "s1" };
    localStorage.setItem("ag-platform-screen-tabs", JSON.stringify(old));
    store.startLayout();
    expect(M.shown(store.now())).toEqual(["g\u0000a"]);
    store.persist();
    expect(localStorage.getItem("ag-platform-screen-tabs")).toBeNull();
    expect(kept().current).toBe("s1");
  });

  it("keeps the panes beside without their ids, which it gives each as it reads them", () => {
    store.startLayout(() => null);
    store.update(M.wantPane, { g: "g", c: "a" }, 0);
    const id = store.layout().panes!.others[0].id;
    expect(id).toBeTruthy();
    store.persist();
    expect(kept().panes.others).toEqual([{ g: "g", c: "a" }]);
    store.resetLayout();
    store.startLayout();
    expect(store.layout().panes!.others[0]).toMatchObject({ g: "g", c: "a" });
    expect(store.layout().panes!.others[0].id).toBeTruthy();
  });

  it("is one zustand store: a change of the layout told to who follows it, a read of the keys unchanged not", () => {
    store.startLayout(() => null);
    let told = 0;
    const stop = store.useLayout.subscribe(() => told++);
    store.now();
    expect(told).toBe(0); // (each task read as it was: nothing changed)
    store.update(M.open, "g\u0000a");
    expect(told).toBe(1);
    stop();
  });
});
