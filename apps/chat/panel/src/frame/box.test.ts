// The message box fitted out of sight and back (box.ts): left as it is while it has no size, fitted once the observer
// tells it laid out again, and every box fitted again as the frame's width changes. jsdom lays nothing out: the sizes
// box.ts reads are set here -- a box's width, the frame's, and the sizer's scrollHeight (20px a line, its lines wrapped
// at 10px a letter) -- and the ResizeObserver is one the test tells.
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

class FakeObserver {
  static all: FakeObserver[] = [];
  watched = new Set<Element>();
  constructor(readonly told: (entries: { target: Element; contentRect: { width: number } }[]) => void) {
    FakeObserver.all.push(this);
  }
  observe(n: Element) {
    this.watched.add(n);
  }
  unobserve(n: Element) {
    this.watched.delete(n);
  }
  disconnect() {
    this.watched.clear();
  }
}
/** The observer watching `n`, if one is. */
const watching = (n: Element) => FakeObserver.all.find((o) => o.watched.has(n));
/** `n` told laid out at `width` by the observer watching it. */
const tell = (n: Element, width: number) => watching(n)?.told([{ target: n, contentRect: { width } }]);

let fitBox: (box: HTMLTextAreaElement) => void;
let frameWidth = 800;
beforeAll(async () => {
  vi.stubGlobal("ResizeObserver", FakeObserver);
  vi.stubGlobal("requestAnimationFrame", (f: FrameRequestCallback) => (f(0), 1));
  Object.defineProperty(document.documentElement, "clientWidth", { configurable: true, get: () => frameWidth });
  // the sizer's height: its lines, each wrapped at its width (10px a letter), 20px a line
  Object.defineProperty(HTMLTextAreaElement.prototype, "scrollHeight", {
    configurable: true,
    get(this: HTMLTextAreaElement) {
      const width = parseFloat(this.style.width) || 1;
      const rows = this.value.split("\n").reduce((n, l) => n + Math.max(1, Math.ceil((l.length * 10) / width)), 0);
      return 20 * rows;
    },
  });
  ({ fitBox } = await import("./box"));
});

/** A message box in the page, `width` wide (0: out of sight), `text` typed in it. */
function boxOf(text: string, width: number) {
  const box = document.createElement("textarea");
  box.id = "composer-text";
  box.value = text;
  let w = width;
  Object.defineProperty(box, "offsetWidth", { configurable: true, get: () => w });
  document.body.append(box);
  return { box, laidOut: (to: number) => (w = to) };
}

beforeEach(() => {
  frameWidth = 800;
});
afterEach(() => {
  document.body.replaceChildren();
});

describe("fitBox", () => {
  it("fits a box laid out: as tall as its lines", () => {
    const { box } = boxOf("one\ntwo", 400);
    fitBox(box);
    expect(box.style.height).toBe("40px");
  });

  it("leaves a box out of sight as it is, and fits it once it is laid out again", () => {
    const { box, laidOut } = boxOf("one", 400);
    fitBox(box);
    expect(box.style.height).toBe("20px");
    laidOut(0); // its pane's frame out of sight: every size 0
    box.value = "one\ntwo\nthree"; // (a send refused: its words put back)
    fitBox(box);
    expect(box.style.height).toBe("20px"); // not made none high
    expect(watching(box)).toBeTruthy();
    tell(box, 0); // told while still at no size: watched on, not fitted
    expect(box.style.height).toBe("20px");
    expect(watching(box)).toBeTruthy();
    laidOut(400);
    tell(box, 400); // laid out again: fitted, and watched no longer
    expect(box.style.height).toBe("60px");
    expect(watching(box)).toBeUndefined();
  });

  it("watches a box owed a fit no longer once it is fitted, or drawn over", () => {
    const a = boxOf("one", 0);
    fitBox(a.box);
    expect(watching(a.box)).toBeTruthy();
    a.laidOut(400);
    fitBox(a.box); // fitted by its own draw: owed no longer
    expect(watching(a.box)).toBeUndefined();
    a.laidOut(0);
    fitBox(a.box);
    a.box.remove(); // drawn over: another box in its place
    const b = boxOf("two", 0);
    fitBox(b.box);
    expect(watching(a.box)).toBeUndefined();
    expect(watching(b.box)).toBeTruthy();
  });

  it("fits every box again as the frame is made narrower or wider", () => {
    const { box, laidOut } = boxOf("x".repeat(60), 800); // 600px of letters: a line at 800
    fitBox(box);
    expect(box.style.height).toBe("20px");
    tell(document.documentElement, 800);
    laidOut(250); // narrower: three lines
    frameWidth = 300;
    tell(document.documentElement, 300);
    expect(box.style.height).toBe("60px");
    laidOut(800); // wider again
    frameWidth = 850;
    tell(document.documentElement, 850);
    expect(box.style.height).toBe("20px");
  });
});
