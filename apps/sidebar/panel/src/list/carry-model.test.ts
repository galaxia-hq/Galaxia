// (Step 35) What this browser kept of the list by group, carried over to the one tree (carry-model.ts): folders open by
// their id, a group's box open as the folder it became, a folder of groups open unless it was folded, the saved and
// closed lines by their box's key, the rail's by id.
import { describe, expect, it } from "vitest";
import { carried, type KeptBefore } from "./carry-model";

const home = (gatherers: { name: string; became?: string }[], folders: [number, number | null][]) => ({
  gatherers,
  nodes: folders.map(([n, parent]) => ({
    id: `folder:${n}`,
    kind: "folder" as const,
    parent: parent === null ? null : `folder:${parent}`,
    name: `F${n}`,
    hidden: null,
    closed: null,
  })),
});
const nothing: KeptBefore = {
  foldersOpen: [],
  folds: { Closed: [], Saved: [] },
  busyFolded: [],
  railAt: null,
  collapsed: [],
  gfFolded: [],
};

describe("what this browser kept by group, carried over (step 35)", () => {
  // demo's and lab's boxes became folders 5 (in folder of groups 8) and 6; 3 is demo's folder; 8 and 9 folders of groups
  const h = home(
    [{ name: "default" }, { name: "demo", became: "folder:5" }, { name: "lab", became: "folder:6" }],
    [
      [5, 8],
      [6, null],
      [3, 5],
      [8, null],
      [9, null],
    ],
  );
  it("opens each group's folder as its box was, folders of groups unless folded, and a folder open by its id", () => {
    const now = carried(h, { ...nothing, collapsed: ["lab"], foldersOpen: ["demo\u00003"] });
    expect(now.foldersOpen.sort()).toEqual(["3", "5", "8"]); // 5: demo's box open; 6: lab's folded; 9: holds no box
    const folded = carried(h, { ...nothing, gfFolded: [8] });
    expect(folded.foldersOpen.sort()).toEqual(["5", "6"]); // 8 folded by the reader: folded still
  });
  it("keys the saved and closed lines by their box: a folder's, a group's top as its folder, the rest the list's top", () => {
    const folds = { Closed: ["demo", "demo\u0000f3", "\u0000alone", "default"], Saved: ["lab"] };
    expect(carried(h, { ...nothing, folds }).folds).toEqual({ Closed: ["f5", "f3", "top"], Saved: ["f6"] });
  });
  it("keys the rail's busy folders by id, and drilled into a group's top, the folder it became", () => {
    const now = carried(h, { ...nothing, busyFolded: ["demo\u00003"], railAt: { g: "lab", f: null } });
    expect([now.busyFolded, now.railAt]).toEqual([["3"], { f: 6 }]);
    expect(carried(h, { ...nothing, railAt: { g: "demo", f: 3 } }).railAt).toEqual({ f: 3 });
    expect(carried(h, { ...nothing, railAt: { g: "default", f: null } }).railAt).toBeNull();
  });
  it("on a home that had no group boxes, keeps what it had by id, and opens nothing more", () => {
    const plain = home(
      [{ name: "default" }],
      [
        [1, null],
        [2, null],
      ],
    );
    expect(carried(plain, { ...nothing, foldersOpen: ["2"] }).foldersOpen).toEqual(["2"]);
  });
});
