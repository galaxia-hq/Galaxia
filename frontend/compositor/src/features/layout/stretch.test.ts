// The panels' frames stretched while a bar between them is dragged (stretch.ts): each panel told what its pane shows of
// its frame, and only then its frame made as large as its pane can grow, held against its pane's far side; told again
// at each move as its pane changes; let go, its frame as it was and its panel told nothing.
import { afterEach, describe, expect, it } from "vitest";
import { openPanes } from "../apps/drag";
import type { AppPane } from "../apps/host";
import { stretch } from "./stretch";

type Shown = { w: number; h: number; endX: boolean; endY: boolean } | null;
/** A panel in a box `size` px, its frame all of it: what it is told, and its word held till `say()`. */
function panel(size: { w: number; h: number }) {
  const box = document.createElement("section"),
    frame = document.createElement("iframe");
  frame.className = "app-frame";
  box.append(frame);
  document.body.append(box);
  Object.defineProperty(box, "clientWidth", { get: () => size.w });
  Object.defineProperty(box, "clientHeight", { get: () => size.h });
  frame.checkVisibility = () => true;
  const told: Shown[] = [];
  const waiting: (() => void)[] = [];
  const pane = {
    frame,
    visible: (v: Shown) => {
      told.push(v);
      return new Promise<boolean>((r) => waiting.push(() => r(true)));
    },
  } as unknown as AppPane;
  openPanes.add(pane);
  return { box, frame, told, say: () => waiting.splice(0).forEach((r) => r()), pane };
}
const settle = () => new Promise((r) => setTimeout(r, 0));

afterEach(() => {
  openPanes.clear();
  document.body.replaceChildren();
});

describe("a bar dragged: the frames beside it stretched", () => {
  it("tells each panel what shows, makes its frame larger once it says so, and tells it again at each move", async () => {
    const left = { w: 300, h: 200 },
      right = { w: 500, h: 200 },
      a = panel(left),
      b = panel(right);
    const s = stretch("row", [
      { el: a.box, end: false, grow: 500 },
      { el: b.box, end: true, grow: 300 },
    ]);
    expect(a.told).toEqual([{ w: 300, h: 200, endX: false, endY: false }]);
    expect(b.told).toEqual([{ w: 500, h: 200, endX: true, endY: false }]);
    await settle();
    expect(a.frame.style.width).toBe(""); // (not yet: its panel has not said it lays itself out so)
    a.say();
    b.say();
    await settle();
    expect([a.frame.style.position, a.frame.style.left, a.frame.style.width, a.frame.style.height]).toEqual([
      "absolute",
      "0px",
      "800px",
      "100%",
    ]);
    expect([b.frame.style.right, b.frame.style.width]).toEqual(["0px", "800px"]); // (held against its pane's right)
    expect(a.box.classList.contains("frames-stretched")).toBe(true);
    expect(a.box.style.position).toBe("relative"); // (a box with none: given one, to hold its frame in)
    // the bar moved 40 px right: each told what shows now
    left.w = 340;
    right.w = 460;
    s.follow();
    s.follow(); // (nothing changed: nothing told)
    expect(a.told.at(-1)).toEqual({ w: 340, h: 200, endX: false, endY: false });
    expect(b.told.at(-1)).toEqual({ w: 460, h: 200, endX: true, endY: false });
    expect(a.told.length).toBe(2);
    s.end();
    expect([a.frame.getAttribute("style"), b.frame.getAttribute("style")]).toEqual([null, null]);
    expect(a.box.classList.contains("frames-stretched")).toBe(false);
    expect(a.box.style.position).toBe("");
    expect([a.told.at(-1), b.told.at(-1)]).toEqual([null, null]);
  });

  it("leaves a frame as it is if the drag ends before its panel says it lays itself out so", async () => {
    const p = panel({ w: 300, h: 200 });
    const s = stretch("col", [{ el: p.box, end: true, grow: 100 }]);
    s.end();
    p.say();
    await new Promise((r) => setTimeout(r, 200));
    expect(p.frame.getAttribute("style")).toBe(null);
    expect(p.told).toEqual([{ w: 300, h: 200, endX: false, endY: true }, null]);
  });
});
