// frontend/desktop/src/windows.ts: a window of the app's own for one item -- its spec checked, its address, its place.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { itemAddress, itemSpecOf, LEAST, placeOf, sameItem } from "../src/windows.ts";

const spec = { kind: "item", group: "demo", item: "ch1", task: "demo\u0000ch1", view: "files", name: "Fixes" };

describe("an item's spec, as the page gives it", () => {
  test("kept whole: strings alone, of kind item, naming a group, an item and its task", () => {
    assert.deepEqual(itemSpecOf(spec), spec);
    assert.deepEqual(itemSpecOf({ ...spec, shut: undefined }), spec);
  });

  test("anything else: none", () => {
    for (const bad of [
      null,
      "item",
      [spec],
      { ...spec, kind: "tab" },
      { ...spec, group: "" },
      { ...spec, task: undefined },
      { ...spec, view: 3 },
      { ...spec, name: "x".repeat(3000) },
      Object.fromEntries(Array.from({ length: 20 }, (_, i) => [`k${i}`, "v"]).concat(Object.entries(spec))),
    ])
      assert.equal(itemSpecOf(bad), null, JSON.stringify(bad)?.slice(0, 60));
  });

  test("its window's address carries it whole, and one item is one item whatever else is said of it", () => {
    const u = new URL(itemAddress("http://127.0.0.1:4200", itemSpecOf(spec)!));
    assert.equal(u.origin, "http://127.0.0.1:4200");
    assert.equal(u.pathname, "/");
    assert.deepEqual(JSON.parse(u.searchParams.get("window")!), spec);
    assert.ok(sameItem(itemSpecOf(spec)!, itemSpecOf({ ...spec, view: "terminal", name: "Other" })!));
    assert.ok(!sameItem(itemSpecOf(spec)!, itemSpecOf({ ...spec, item: "ch2" })!));
  });
});

describe("a screen tab's spec (29.2)", () => {
  const tab = { kind: "tab", tab: "t1", layout: JSON.stringify({ tab: { id: "t1", tasks: [] }, tasks: {} }), name: "Fixes" };
  test("kept whole: a tab's id and its layout, the layout longer than any other field may be", () => {
    assert.deepEqual(itemSpecOf(tab), tab);
    const long = { ...tab, layout: "x".repeat(50_000) };
    assert.deepEqual(itemSpecOf(long), long);
  });
  test("none without its id or its layout, nor with a layout past the page's own limit", () => {
    for (const bad of [{ ...tab, tab: "" }, { ...tab, layout: undefined }, { ...tab, layout: "x".repeat(200_001) }])
      assert.equal(itemSpecOf(bad), null);
  });
  test("one window per tab: the same tab whatever its layout says now, never an item's", () => {
    const t = itemSpecOf(tab)!;
    assert.ok(sameItem(t, itemSpecOf({ ...tab, layout: "{}", name: "" })!));
    assert.ok(!sameItem(t, itemSpecOf({ ...tab, tab: "t2" })!));
    assert.ok(!sameItem(t, itemSpecOf(spec)!));
    assert.ok(!sameItem(itemSpecOf(spec)!, t));
  });
});

describe("its place on the screen", () => {
  const content = { x: 100, y: 50, width: 1400, height: 900 };
  const area = { x: 0, y: 25, width: 2560, height: 1415 };

  test("where the page said, in the screen's points: the asking window's content's place plus its page's, zoomed", () => {
    assert.deepEqual(placeOf({ x: 300, y: 200, w: 640, h: 500 }, content, 1, area), {
      x: 400,
      y: 250,
      width: 640,
      height: 500,
    });
    assert.deepEqual(placeOf({ x: 300, y: 200, w: 640, h: 500 }, content, 1.25, area), {
      x: 475,
      y: 300,
      width: 800,
      height: 625,
    });
  });

  test("let go past the window: there, kept whole on its display", () => {
    assert.deepEqual(placeOf({ x: 1600, y: 300, w: 640, h: 500 }, content, 1, area), {
      x: 1700,
      y: 350,
      width: 640,
      height: 500,
    });
    assert.deepEqual(placeOf({ x: 2700, y: 1500, w: 640, h: 500 }, content, 1, area), {
      x: 2560 - 640,
      y: 25 + 1415 - 500,
      width: 640,
      height: 500,
    });
    assert.deepEqual(placeOf({ x: -400, y: -300, w: 640, h: 500 }, content, 1, area), {
      x: 0,
      y: 25,
      width: 640,
      height: 500,
    });
  });

  test("at least LEAST, at most the display's; nonsense read as nothing", () => {
    assert.deepEqual(placeOf({ x: 0, y: 0, w: 10, h: 10 }, content, 1, area), {
      x: 100,
      y: 50,
      ...LEAST,
    });
    const small = { x: 0, y: 0, width: 800, height: 600 };
    assert.deepEqual(placeOf({ x: 0, y: 0, w: 5000, h: 5000 }, content, 1, small), {
      x: 0,
      y: 0,
      width: 800,
      height: 600,
    });
    assert.deepEqual(placeOf("nonsense", content, Number.NaN, area), { x: 100, y: 50, ...LEAST });
  });
});
