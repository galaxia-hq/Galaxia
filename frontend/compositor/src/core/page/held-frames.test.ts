// The panels' frames held at their sizes while a bar is dragged (held-frames.ts): each kept as large as it was, where it
// was on the screen as its box moves on its side toward the bar, its box's start otherwise; where it will be once let go
// (a native page over it follows that); let go once the pointer rests or the drag is over, its own style as it was.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { followHeld, frameBox, frameHeld, holdFrames, holdWhileMoving, letGoFrames, REST_MS } from "./held-frames";

type R = { left: number; top: number; width: number; height: number };
/** An element whose box is `r` (a function: as it is when measured), as the browser would measure it (jsdom lays
 * nothing out). */
function boxed<T extends HTMLElement>(e: T, r: () => R): T {
  e.getBoundingClientRect = () => {
    const { left, top, width, height } = r();
    return { left, top, width, height, right: left + width, bottom: top + height, x: left, y: top } as DOMRect;
  };
  return e;
}

let pane: R;
let box: HTMLElement;
let frame: HTMLIFrameElement;
beforeEach(() => {
  // a panel 400 x 300 at (100, 50), its frame all of it but a bar 20 px tall above it
  pane = { left: 100, top: 50, width: 400, height: 300 };
  box = boxed(document.createElement("section"), () => pane);
  frame = document.createElement("iframe");
  boxed(frame, () => {
    if (frameHeld(frame)) {
      const t = (frame.style.translate || "0px 0px").split(" ").map(parseFloat);
      return {
        left: pane.left + t[0],
        top: pane.top + 20 + t[1],
        width: parseFloat(frame.style.width),
        height: parseFloat(frame.style.height),
      };
    }
    return { left: pane.left, top: pane.top + 20, width: pane.width, height: pane.height - 20 };
  });
  Object.defineProperty(frame, "clientWidth", { get: () => frame.getBoundingClientRect().width });
  Object.defineProperty(frame, "clientHeight", { get: () => frame.getBoundingClientRect().height });
  frame.style.setProperty("flex", "1 1 auto");
  box.append(frame);
  document.body.append(box);
});
afterEach(() => {
  letGoFrames();
  box.remove();
  vi.useRealTimers();
});

describe("a frame held while a bar is dragged", () => {
  it("keeps the size it had, its box clipping it", () => {
    holdFrames([frame]);
    expect(frameHeld(frame)).toBe(true);
    expect([frame.style.width, frame.style.height, frame.style.flexGrow, frame.style.flexShrink]).toEqual([
      "400px",
      "280px",
      "0",
      "0",
    ]);
    expect(box.classList.contains("frames-held")).toBe(true);
    pane = { ...pane, width: 520 }; // (wider, at its right: the bar there dragged right)
    followHeld();
    expect(frame.style.width).toBe("400px");
    expect(frame.style.translate).toBe("0px 0px"); // (at its box's start)
  });

  it("stays where it was on the screen as its box moves on its start side, against its end", () => {
    holdFrames([frame]);
    pane = { left: 160, top: 50, width: 340, height: 300 }; // (narrower at its left: the bar before it dragged right)
    followHeld();
    expect(frame.style.translate).toBe("-60px 0px");
    expect(frame.getBoundingClientRect().left).toBe(100); // (where it was)
    pane = { left: 100, top: 10, width: 400, height: 340 }; // (taller at its top, back at its left)
    followHeld();
    expect(frame.style.translate).toBe("0px 40px");
    expect(frame.getBoundingClientRect().top).toBe(70);
  });

  it("says where it will be once let go, and how much larger: its box's place less its insets", () => {
    expect(frameBox(frame)).toEqual({ x: 100, y: 70, w: 400, h: 280 });
    holdFrames([frame]);
    pane = { left: 160, top: 10, width: 340, height: 340 };
    followHeld();
    expect(frameBox(frame)).toEqual({ x: 160, y: 30, w: 340, h: 320 });
  });

  it("is let go with its own style as it was", () => {
    holdFrames([frame]);
    followHeld();
    letGoFrames();
    expect(frameHeld(frame)).toBe(false);
    expect([frame.style.width, frame.style.height, frame.style.translate, frame.style.flex]).toEqual([
      "",
      "",
      "",
      "1 1 auto",
    ]);
    expect(box.classList.contains("frames-held")).toBe(false);
  });

  it("is not held out of sight (no size)", () => {
    pane = { ...pane, width: 0, height: 0 };
    holdFrames([frame]);
    expect(frameHeld(frame)).toBe(false);
  });

  it("is held as the pointer moves, let go once it rests or the drag is over", () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const drag = holdWhileMoving(() => [frame]);
    drag.moving();
    expect(frameHeld(frame)).toBe(true);
    vi.advanceTimersByTime(REST_MS - 10);
    drag.moving(); // (moved again before resting: held still)
    vi.advanceTimersByTime(REST_MS - 10);
    expect(frameHeld(frame)).toBe(true);
    vi.advanceTimersByTime(20); // (at rest)
    expect(frameHeld(frame)).toBe(false);
    pane = { ...pane, width: 300 };
    drag.moving(); // (held again, at the size it has now)
    expect(frame.style.width).toBe("300px");
    drag.end();
    expect(frameHeld(frame)).toBe(false);
  });
});
