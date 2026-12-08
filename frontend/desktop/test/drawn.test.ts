// frontend/desktop/src/drawn.ts: a window made out of sight, shown once its page says it is drawn -- DRAWN_WAIT after
// its first paint, READY_WAIT at most -- once; a window gone first, never.
import assert from "node:assert/strict";
import { describe, test, type TestContext } from "node:test";
import { DRAWN_WAIT, READY_WAIT, whenDrawn, type Said } from "../src/drawn.ts";

/** A window as Electron's makes its first paint heard, played: `paint()` paints it, `gone` closes it. */
function windowPlayed() {
  const heard = new Set<() => void>();
  const w = {
    gone: false,
    once: (_: "ready-to-show", fn: () => void) => void heard.add(fn),
    off: (_: "ready-to-show", fn: () => void) => void heard.delete(fn),
    isDestroyed: () => w.gone,
    paint: () => {
      const fns = [...heard];
      heard.clear();
      for (const fn of fns) fn();
    },
    listening: () => heard.size,
  };
  return w;
}
/** whenDrawn on a played window: how many times it was shown, and whether it is settled. */
function waited(t: TestContext, said: Said = {}) {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const w = windowPlayed();
  let shown = 0;
  let settled = false;
  void whenDrawn(w, said, () => void shown++).then(() => (settled = true));
  return { w, said, shown: () => shown, settled: async () => (await Promise.resolve(), settled) };
}

describe("a window made out of sight", () => {
  test("shown as soon as its page says it is drawn, once", async (t) => {
    const x = waited(t);
    x.w.paint();
    t.mock.timers.tick(300);
    assert.equal(x.shown(), 0);
    x.said.whenDrawn?.(); // (ag:window-drawn)
    assert.equal(x.shown(), 1);
    assert.equal(await x.settled(), true);
    assert.equal(x.said.whenDrawn, null); // (no longer waited on: said again, nothing)
    t.mock.timers.tick(READY_WAIT);
    assert.equal(x.shown(), 1);
    assert.equal(x.w.listening(), 0);
  });

  test("its page said it is drawn already: shown at once", async (t) => {
    const x = waited(t, { drawn: true });
    assert.equal(x.shown(), 1);
    assert.equal(await x.settled(), true);
  });

  test("its page never saying so: shown DRAWN_WAIT after it first painted, not before", async (t) => {
    const x = waited(t);
    t.mock.timers.tick(500);
    x.w.paint();
    t.mock.timers.tick(DRAWN_WAIT - 1);
    assert.equal(x.shown(), 0);
    t.mock.timers.tick(1);
    assert.equal(x.shown(), 1);
    t.mock.timers.tick(READY_WAIT);
    assert.equal(x.shown(), 1);
  });

  test("painted before it was waited on: DRAWN_WAIT from then", (t) => {
    const x = waited(t, { ready: true });
    t.mock.timers.tick(DRAWN_WAIT - 1);
    assert.equal(x.shown(), 0);
    t.mock.timers.tick(1);
    assert.equal(x.shown(), 1);
  });

  test("never painting: shown READY_WAIT after it was made, at most", (t) => {
    const x = waited(t);
    t.mock.timers.tick(READY_WAIT - 1);
    assert.equal(x.shown(), 0);
    t.mock.timers.tick(1);
    assert.equal(x.shown(), 1);
    assert.equal(x.w.listening(), 0);
  });

  test("painted late: READY_WAIT still holds", (t) => {
    const x = waited(t);
    t.mock.timers.tick(READY_WAIT - 200);
    x.w.paint();
    t.mock.timers.tick(200);
    assert.equal(x.shown(), 1);
  });

  test("gone before it is drawn: never shown, done waiting", async (t) => {
    const x = waited(t);
    x.w.gone = true;
    x.w.paint();
    t.mock.timers.tick(DRAWN_WAIT);
    assert.equal(x.shown(), 0);
    assert.equal(await x.settled(), true);
  });
});
