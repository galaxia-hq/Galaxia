// frontend/desktop/src/windows.ts: a window of a page's own -- its spec checked, its address, its place.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import {
  aroundOf,
  CASCADE,
  grownBy,
  LEAST,
  nextTo,
  opening,
  placeOf,
  sameSpec,
  START,
  windowAddress,
  windowSpecOf,
} from "../src/windows.ts";

const spec = { kind: "item", group: "demo", item: "ch1", task: "demo\u0000ch1", view: "files", name: "Fixes" };

describe("an item's spec, as the page gives it", () => {
  test("kept whole: strings alone, of kind item, naming a group, an item and its task", () => {
    assert.deepEqual(windowSpecOf(spec), spec);
    assert.deepEqual(windowSpecOf({ ...spec, shut: undefined }), spec);
  });

  test("anything else: none", () => {
    for (const bad of [
      null,
      "item",
      [spec],
      { ...spec, kind: "tab" },
      { ...spec, kind: "other" },
      { ...spec, group: "" },
      { ...spec, task: undefined },
      { ...spec, view: 3 },
      { ...spec, name: "x".repeat(3000) },
      Object.fromEntries(Array.from({ length: 20 }, (_, i) => [`k${i}`, "v"]).concat(Object.entries(spec))),
    ])
      assert.equal(windowSpecOf(bad), null, JSON.stringify(bad)?.slice(0, 60));
  });

  test("its window's address carries it whole, and one item is one item whatever else is said of it", () => {
    const u = new URL(windowAddress("http://127.0.0.1:4200", windowSpecOf(spec)!));
    assert.equal(u.origin, "http://127.0.0.1:4200");
    assert.equal(u.pathname, "/");
    assert.deepEqual(JSON.parse(u.searchParams.get("window")!), spec);
    assert.ok(sameSpec(windowSpecOf(spec)!, windowSpecOf({ ...spec, view: "terminal", name: "Other" })!));
    assert.ok(!sameSpec(windowSpecOf(spec)!, windowSpecOf({ ...spec, item: "ch2" })!));
  });
});

describe("a screen tab's spec (29.2)", () => {
  const tab = { kind: "tab", tab: "t1", layout: JSON.stringify({ tab: { id: "t1", tasks: [] }, tasks: {} }), name: "Fixes" };
  test("kept whole: a tab's id and its layout, the layout longer than any other field may be", () => {
    assert.deepEqual(windowSpecOf(tab), tab);
    const long = { ...tab, layout: "x".repeat(50_000) };
    assert.deepEqual(windowSpecOf(long), long);
  });
  test("none without its id or its layout, nor with a layout past the page's own limit", () => {
    for (const bad of [{ ...tab, tab: "" }, { ...tab, layout: undefined }, { ...tab, layout: "x".repeat(200_001) }])
      assert.equal(windowSpecOf(bad), null);
  });
  test("the same tab whatever its layout says now, never an item's", () => {
    const t = windowSpecOf(tab)!;
    assert.ok(sameSpec(t, windowSpecOf({ ...tab, layout: "{}", name: "" })!));
    assert.ok(!sameSpec(t, windowSpecOf({ ...tab, tab: "t2" })!));
    assert.ok(!sameSpec(t, windowSpecOf(spec)!));
    assert.ok(!sameSpec(windowSpecOf(spec)!, t));
  });
});

describe("a window's layout kept (29.3: a relaunch opens it again so)", () => {
  const kept = { kind: "kept", layout: JSON.stringify({ tabs: [{ id: "t1", tasks: ["g\u0000c1"] }], current: "t1" }) };
  test("kept whole: its layout, as long as a tab's may be", () => {
    assert.deepEqual(windowSpecOf(kept), kept);
    assert.deepEqual(windowSpecOf({ ...kept, layout: "x".repeat(200_000) })?.kind, "kept");
  });
  test("none without its layout, nor past the limit; never the same as another window's", () => {
    for (const bad of [{ kind: "kept" }, { ...kept, layout: "" }, { ...kept, layout: "x".repeat(200_001) }])
      assert.equal(windowSpecOf(bad), null);
    assert.ok(!sameSpec(windowSpecOf(kept)!, windowSpecOf(kept)!));
  });
});

describe("its place on the screen", () => {
  const content = { x: 100, y: 50, width: 1400, height: 900 };
  const area = { x: 0, y: 25, width: 2560, height: 1415 };

  test("where the page said, in the screen's points: the asking window's content's place plus its page's, zoomed", () => {
    assert.deepEqual(placeOf({ x: 300, y: 200, w: 1000, h: 700 }, content, 1, area), {
      x: 400,
      y: 250,
      width: 1000,
      height: 700,
    });
    assert.deepEqual(placeOf({ x: 300, y: 200, w: 1000, h: 700 }, content, 1.25, area), {
      x: 475,
      y: 300,
      width: 1250,
      height: 875,
    });
  });

  test("let go past the window: there, kept whole on its display", () => {
    assert.deepEqual(placeOf({ x: 1450, y: 300, w: 1000, h: 700 }, content, 1, area), {
      x: 1550,
      y: 350,
      width: 1000,
      height: 700,
    });
    assert.deepEqual(placeOf({ x: 2700, y: 1500, w: 1000, h: 700 }, content, 1, area), {
      x: 2560 - 1000,
      y: 25 + 1415 - 700,
      width: 1000,
      height: 700,
    });
    assert.deepEqual(placeOf({ x: -400, y: -300, w: 1000, h: 700 }, content, 1, area), {
      x: 0,
      y: 25,
      width: 1000,
      height: 700,
    });
  });

  test("opened at least START (29.3: its list beside what it shows), at most the display's; nonsense read as nothing", () => {
    assert.deepEqual(placeOf({ x: 0, y: 0, w: 10, h: 10 }, content, 1, area), { x: 100, y: 50, ...START });
    const small = { x: 0, y: 0, width: 800, height: 500 };
    assert.deepEqual(placeOf({ x: 0, y: 0, w: 5000, h: 5000 }, content, 1, small), {
      x: 0,
      y: 0,
      width: 800,
      height: 500,
    });
    assert.deepEqual(placeOf("nonsense", content, Number.NaN, area), { x: 100, y: 50, ...START });
    const tiny = { x: 0, y: 0, width: 200, height: 100 };
    assert.deepEqual(opening({ x: 0, y: 0, width: 10, height: 10 }, tiny), { x: 0, y: 0, ...LEAST });
  });

  test("(29.7) from a menu or a link: as big as the window it is opened from, a little down and right of it", () => {
    assert.deepEqual(nextTo({ x: 200, y: 100, width: 1400, height: 900 }, area), {
      x: 200 + CASCADE,
      y: 100 + CASCADE,
      width: 1400,
      height: 900,
    });
  });

  test("(29.7) that window filling its display: smaller, to stay whole on it; never less than START", () => {
    assert.deepEqual(nextTo({ x: 0, y: 25, width: 2560, height: 1415 }, area), {
      x: CASCADE,
      y: 25 + CASCADE,
      width: 2560 - CASCADE,
      height: 1415 - CASCADE,
    });
    // past the display's corner: as small as START, moved back to be whole on it
    assert.deepEqual(nextTo({ x: 2000, y: 1000, width: 1400, height: 900 }, area), {
      x: 2560 - START.width,
      y: 25 + 1415 - START.height,
      ...START,
    });
    const small = { x: 0, y: 0, width: 800, height: 500 };
    assert.deepEqual(nextTo({ x: 0, y: 0, width: 800, height: 500 }, small), { x: 0, y: 0, width: 800, height: 500 });
  });

  test("what it shows where it was let go, the window's list and bars around it (zoomed)", () => {
    const around = aroundOf({ l: 260, t: 80, r: 0, b: 4 });
    assert.deepEqual(grownBy({ x: 1000, y: 400, width: 500, height: 600 }, around, 1), {
      x: 740,
      y: 320,
      width: 760,
      height: 684,
    });
    assert.deepEqual(grownBy({ x: 1000, y: 400, width: 500, height: 600 }, around, 2), {
      x: 480,
      y: 240,
      width: 1020,
      height: 768,
    });
    assert.deepEqual(aroundOf("nonsense"), { l: 0, t: 0, r: 0, b: 0 });
    assert.deepEqual(aroundOf({ l: -5, t: 1e9, r: "x", b: 3 }), { l: 0, t: 4000, r: 0, b: 3 });
  });
});
