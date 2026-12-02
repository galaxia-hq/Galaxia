// The look at where the native pages go (native.ts): one loop of looks, however it is asked for -- each frame, and
// the 250 ms interval that keeps it going while frames stop -- and what covers a page.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AppPane } from "./host";

let waiting: Map<number, FrameRequestCallback>;
let next: number;
let looks: number;
let placed: unknown[];

/** Every frame asked for so far, run once. */
function frame(): void {
  const due = [...waiting.values()];
  waiting.clear();
  for (const cb of due) cb(0);
}

/** A panel's frame, all of it showing, with a native page asked kept over all of it. */
function pane(): AppPane {
  const f = {
    isConnected: true,
    checkVisibility: () => true,
    getBoundingClientRect: () => ({ left: 0, top: 0 }),
    clientLeft: 0,
    clientTop: 0,
    clientWidth: 400,
    clientHeight: 300,
  };
  return {
    native: { target: "t1", x: 0, y: 0, w: 400, h: 300, covered: false },
    nativeFor: { x: 0, y: 0, w: 400, h: 300 },
    frame: f,
    app: { name: "browser" },
    instance: { id: "i1" },
    still: () => {},
  } as unknown as AppPane;
}

describe("native pages' look", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "setTimeout", "clearTimeout"] });
    vi.resetModules();
    waiting = new Map();
    next = 0;
    looks = 0;
    placed = [];
    vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => {
      waiting.set(++next, cb);
      return next;
    });
    vi.stubGlobal("cancelAnimationFrame", (id: number) => waiting.delete(id));
    (window as unknown as { agApp: unknown }).agApp = { native: true, place: (s: unknown) => placed.push(s) };
    document.elementFromPoint = () => {
      looks++;
      return null;
    };
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    delete (window as unknown as { agApp?: unknown }).agApp;
  });

  it("keeps one frame asked for, however long the interval runs beside the frames", async () => {
    const { nativePanes, nativeSoon } = await import("./native");
    nativePanes.add(pane());
    nativeSoon();
    for (let i = 0; i < 40; i++) {
      // ten seconds: the interval every 250 ms, a frame between
      vi.advanceTimersByTime(250);
      frame();
      expect(waiting.size).toBe(1);
    }
    looks = 0;
    frame();
    expect(looks).toBe(25); // one look: its 5 x 5 points, once
    expect(placed.length).toBe(1); // told the app once: nothing moved since
  });

  it("goes on by the interval alone while no frame comes, still one frame asked for", async () => {
    const { nativePanes, nativeSoon } = await import("./native");
    nativePanes.add(pane());
    nativeSoon();
    looks = 0;
    vi.advanceTimersByTime(250 * 8); // the window hidden: no frames, the interval's looks only
    expect(looks).toBe(8 * 25);
    expect(waiting.size).toBe(1);
  });

  it("stops once no pane has a native page", async () => {
    const { nativePanes, nativeSoon } = await import("./native");
    nativePanes.add(pane());
    nativeSoon();
    vi.advanceTimersByTime(1000);
    nativePanes.clear();
    frame();
    expect(waiting.size).toBe(0);
  });

  it("covers a page with a card floating over it, which no point's look finds: the pointer passing through it", async () => {
    const { nativePanes, nativeSoon } = await import("./native");
    const card = Object.assign(document.createElement("div"), { className: "floats" });
    let showing = true;
    card.checkVisibility = () => showing;
    // over the page's corner only, between the grid's points (elementFromPoint finds nothing anywhere here)
    card.getBoundingClientRect = () => ({ left: 380, top: 280, right: 680, bottom: 400 }) as DOMRect;
    document.body.append(card);
    const covered = () => (placed.at(-1) as { covered: boolean }[])[0].covered;
    try {
      nativePanes.add(pane());
      nativeSoon();
      frame();
      expect(covered()).toBe(true);
      showing = false; // the card put away
      frame();
      expect(covered()).toBe(false);
    } finally {
      card.remove();
    }
  });

  /** The hidden list, floating: at the page's left, 100 px wide -- slid `by` px from there (its own translation). */
  function slidingList(by: () => number): HTMLElement {
    const side = Object.assign(document.createElement("div"), { className: "floats" });
    side.checkVisibility = () => true;
    side.getBoundingClientRect = () => ({ left: by(), top: 0, right: 100 + by(), bottom: 300 }) as DOMRect;
    const computed = window.getComputedStyle;
    vi.stubGlobal("getComputedStyle", (n: Element) =>
      n === side
        ? ({ transform: by() ? `matrix(1, 0, 0, 1, ${by()}, 0)` : "none" } as CSSStyleDeclaration)
        : computed(n),
    );
    document.body.append(side);
    return side;
  }
  const covered = () => (placed.at(-1) as { covered: boolean }[])[0].covered;

  it("covers a page where a sliding float comes to rest, from before it is over it to after it has left", async () => {
    const { nativePanes, nativeSoon } = await import("./native");
    let by = -100; // out of sight, left of the page: about to slide out over it
    const side = slidingList(() => by);
    try {
      nativePanes.add(pane());
      nativeSoon();
      frame();
      expect(covered()).toBe(true);
      by = -40; // half way, back or out
      frame();
      expect(covered()).toBe(true);
      side.className = ""; // floating no more
      frame();
      expect(covered()).toBe(false);
    } finally {
      side.remove();
    }
  });

  it("lets the list out once the page under where it goes is out of sight under its picture, a few frames on", async () => {
    const { nativePanes, nativeSoon, onceUncovered, stillDrawn } = await import("./native");
    nativePanes.add(pane());
    nativeSoon();
    frame(); // its place known, uncovered
    const side = slidingList(() => -100);
    let out = false;
    try {
      onceUncovered(side, 400, () => (out = true));
      frame(); // told covered: the app takes its picture
      expect(covered()).toBe(true);
      frame();
      expect(out).toBe(false);
      stillDrawn("t1"); // drawn in its panel: the app hides the page
      frame();
      expect(out).toBe(false);
      frame();
      expect(out).toBe(true);
      // again while it is out of sight still: at once
      let again = false;
      onceUncovered(side, 400, () => (again = true));
      expect(again).toBe(true);
      // uncovered: no more pictured
      side.className = "";
      frame();
      side.className = "floats";
      again = false;
      onceUncovered(side, 400, () => (again = true));
      expect(again).toBe(false);
    } finally {
      side.remove();
    }
  });

  it("lets the list out after its wait if the page is never pictured; at once with no page under it", async () => {
    const { nativePanes, nativeSoon, onceUncovered } = await import("./native");
    nativePanes.add(pane());
    nativeSoon();
    frame();
    let by = -100;
    const side = slidingList(() => by);
    let out = false;
    try {
      onceUncovered(side, 400, () => (out = true));
      frame();
      vi.advanceTimersByTime(399);
      expect(out).toBe(false);
      vi.advanceTimersByTime(1);
      expect(out).toBe(true);
      // a list resting away from the page (below it): nothing to wait for
      by = 0;
      side.getBoundingClientRect = () => ({ left: 0, top: 400, right: 100, bottom: 500 }) as DOMRect;
      let away = false;
      onceUncovered(side, 400, () => (away = true));
      expect(away).toBe(true);
    } finally {
      side.remove();
    }
  });

  it("keeps a page shown while a bar beside it is dragged: what holds its frame, the pointer let by, covers nothing", async () => {
    const { nativePanes, nativeSoon } = await import("./native");
    const { followPress } = await import("../../core/page/press-drag");
    // the work area holding the panel's frame, all of it showing
    const work = document.createElement("div");
    const iframe = document.createElement("iframe");
    work.append(iframe);
    document.body.append(work);
    for (const [k, v] of Object.entries({ clientLeft: 0, clientTop: 0, clientWidth: 400, clientHeight: 300 })) {
      Object.defineProperty(iframe, k, { value: v });
      Object.defineProperty(work, k, { value: v }); // (the frame's box: all of it the frame)
    }
    iframe.getBoundingClientRect = () => ({ left: 0, top: 0 }) as DOMRect;
    work.getBoundingClientRect = () => ({ left: 0, top: 0 }) as DOMRect;
    iframe.checkVisibility = () => true;
    let passing = false; // the frame letting the pointer by (place.css's .work[data-resizing] iframe)
    const computed = window.getComputedStyle;
    vi.stubGlobal("getComputedStyle", (n: Element) =>
      n === iframe ? ({ pointerEvents: passing ? "none" : "auto" } as CSSStyleDeclaration) : computed(n),
    );
    const card = document.createElement("div");
    document.body.append(card);
    let hit: Element = work; // what each point's look finds: the work area, under the frame
    document.elementFromPoint = () => hit;
    const p = pane();
    (p as unknown as { frame: HTMLIFrameElement }).frame = iframe;
    try {
      nativePanes.add(p);
      nativeSoon();
      frame();
      expect(covered()).toBe(true); // (no drag: the frame not found where it shows, something is over it)
      const bar = document.createElement("div");
      const end = followPress(bar, { pointerId: 1 } as PointerEvent, { move: () => {}, end: () => {} });
      passing = true; // a bar dragged
      frame();
      expect(covered()).toBe(false);
      hit = card; // something over the frame meanwhile
      frame();
      expect(covered()).toBe(true);
      hit = work;
      end(); // let go, the frame taking the pointer again
      passing = false;
      frame();
      expect(covered()).toBe(true);
    } finally {
      work.remove();
      card.remove();
    }
  });

  it("lets the list out at once outside the desktop app", async () => {
    delete (window as unknown as { agApp?: unknown }).agApp;
    const { onceUncovered } = await import("./native");
    let out = false;
    onceUncovered(document.body, 400, () => (out = true));
    expect(out).toBe(true);
  });

  it("follows its panel's box -- its frame stretched larger as a bar beside it is dragged -- before its panel tells where the page goes now", async () => {
    const { nativePanes, nativeSoon } = await import("./native");
    // a panel's box 400 x 340 at (100, 50), its frame all of it; the panel's page laid over all of it but a bar 40 px
    // tall at its top
    let box = { left: 100, top: 50, width: 400, height: 340 },
      frameBox = box;
    const panel = document.createElement("section"),
      iframe = document.createElement("iframe");
    panel.append(iframe);
    document.body.append(panel);
    const r = (b: typeof box) => ({ ...b, right: b.left + b.width, bottom: b.top + b.height }) as DOMRect;
    panel.getBoundingClientRect = () => r(box);
    Object.defineProperty(panel, "clientWidth", { get: () => box.width });
    Object.defineProperty(panel, "clientHeight", { get: () => box.height });
    iframe.getBoundingClientRect = () => r(frameBox);
    Object.defineProperty(iframe, "clientWidth", { get: () => frameBox.width });
    Object.defineProperty(iframe, "clientHeight", { get: () => frameBox.height });
    iframe.checkVisibility = () => true;
    document.elementFromPoint = () => iframe;
    const { laidOut } = await import("./native");
    const p = pane();
    Object.assign(p, { frame: iframe, native: { target: "t1", x: 0, y: 40, w: 400, h: 300, covered: false } });
    p.nativeFor = laidOut(iframe);
    const at = () => (placed.at(-1) as { x: number; y: number; w: number; h: number }[])[0];
    try {
      nativePanes.add(p);
      nativeSoon();
      frame();
      expect(at()).toMatchObject({ x: 100, y: 90, w: 400, h: 300 });
      // a bar at its left pressed: its frame made 200 px wider, held against the box's right (stretch.ts), its panel
      // laid out to the box, where it shows (the kit): told so, at the frame's new place
      frameBox = { ...box, left: -100, width: 600 };
      p.native = { ...p.native!, x: 200 };
      p.nativeFor = laidOut(iframe);
      frame();
      expect(at()).toMatchObject({ x: 100, y: 90, w: 400, h: 300 });
      // the bar moved 60 px left: the box wider at its left, the panel not yet told
      box = { ...box, left: 40, width: 460 };
      frame();
      expect(at()).toMatchObject({ x: 40, y: 90, w: 460, h: 300 });
      // let go: the frame its box again, the panel not yet told; then told
      frameBox = box;
      frame();
      expect(at()).toMatchObject({ x: 40, y: 90, w: 460, h: 300 });
      p.native = { ...p.native!, x: 0, w: 460 };
      p.nativeFor = laidOut(iframe);
      frame();
      expect(at()).toMatchObject({ x: 40, y: 90, w: 460, h: 300 });
    } finally {
      panel.remove();
    }
  });
});
