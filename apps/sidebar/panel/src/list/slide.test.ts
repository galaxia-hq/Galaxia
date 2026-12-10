// The list's rows slid into their new places as it is drawn again: only those in view, before or after.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { listPlaces, slideList } from "./slide";

/** A row at `top` (moved by `to`), its animations recorded. */
function row(key: string, top: number) {
  const n = document.createElement("div");
  n.dataset.key = key;
  let at = top;
  n.getBoundingClientRect = () =>
    ({ top: at, bottom: at + 30, height: 30, left: 0, right: 0, width: 0, x: 0, y: at }) as DOMRect;
  const animate = vi.fn(() => ({ onfinish: null }) as unknown as Animation);
  n.animate = animate;
  return { n, animate, to: (v: number) => void (at = v) };
}

let root: HTMLElement;
beforeEach(() => {
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  vi.stubGlobal("innerHeight", 800);
  root = document.body.appendChild(document.createElement("aside"));
});
afterEach(() => {
  root.remove();
  vi.unstubAllGlobals();
});

describe("the list's slide", () => {
  it("moves the rows in view, before or after, and leaves those out of sight both times", () => {
    const shown = row("shown", 100),
      away = row("away", 3000),
      comes = row("comes", 5000),
      goes = row("goes", 500);
    root.append(shown.n, away.n, comes.n, goes.n);
    const was = listPlaces(root);
    shown.to(200);
    away.to(3100);
    comes.to(300);
    goes.to(4000);
    const fresh = row("fresh", 400),
      freshAway = row("fresh-away", 4500);
    root.append(fresh.n, freshAway.n);
    slideList(root, was);
    const from = (r: ReturnType<typeof row>) => (r.animate.mock.calls[0] as unknown[])[0];
    expect(from(shown)).toEqual([{ transform: "translateY(-100px)" }, { transform: "none" }]);
    expect(away.animate).not.toHaveBeenCalled();
    // from far out of sight: from just past the frame's edge
    expect(from(comes)).toEqual([{ transform: "translateY(800px)" }, { transform: "none" }]);
    expect(from(goes)).toEqual([{ transform: "translateY(-800px)" }, { transform: "none" }]);
    expect(from(fresh)).toEqual([{ opacity: 0 }, { opacity: 1 }]);
    expect(freshAway.animate).not.toHaveBeenCalled();
  });

  it("moves nothing for a reader who asks for less motion", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    const r = row("r", 100);
    root.append(r.n);
    const was = listPlaces(root);
    r.to(300);
    slideList(root, was);
    expect(r.animate).not.toHaveBeenCalled();
  });
});
