// THE PANELS' FRAMES HELD AT THEIR SIZE while a bar between panels is dragged (features/layout/place.ts) or the list's
// edge (features/layout/side.ts), until the pointer rests or the drag ends. Each panel's frame shows a page of another
// process (application_layer/server/api/apps.py's Origin-Agent-Cluster), and a frame given a new size is drawn by the
// page only once its own page has drawn itself at that size (Chrome's surface synchronization): the page's frame waits
// for it -- a round trip through the browser and the panel's next frame, however little the panel has to lay out -- and
// with it the page's next one. A frame resized at every move of the pointer so cost the page every second or third frame
// of the drag, though no process was busy (2026-12-02, a real home's copy at 120 Hz: 42% of the frames over 12 ms in the
// desktop app, 22-28% in Chrome; the frames held, 0-1.5%).
//
// So while the pointer moves, each frame keeps the size it had, and stays where it was on the screen: its box (the
// panel's element, moved and sized as the bar goes) clips it where the bar comes over it, and shows the frame's own
// colour where the bar moves away from it -- nothing stretched, nothing of the page under the panel seen. Once the
// pointer rests (REST_MS) or the drag ends, every frame takes its box's size at once: one wait, while nothing moves.
// A native page over a held frame (features/apps/native.ts: the desktop app's Browser) follows its box meanwhile:
// `frameBox` says where the frame will be, and the page's place in it stretches as much as the frame will have grown.
//
// A frame stays where it was on the screen where its box moved only on its side toward the bar -- the box's start edge
// moved, its end edge where it was: the frame kept against its end, its start cut or uncovered -- and otherwise stays
// at its box's start (its end cut or uncovered): along each of the two axes on its own.

/** ms with no move of the pointer before the frames held take their boxes' sizes: well past the time between a hand's
 * moves while it drags (a move a frame, 8-17 ms) and its slow moves' (a move every 80-100 ms: frames let go between
 * them cost the move after each a frame more, the page waiting on the frames taking their sizes), short enough that a
 * pointer at rest sees its panels drawn at their sizes a moment after. */
export const REST_MS = 150;

type Box = { left: number; top: number; width: number; height: number };
interface Hold {
  /** the frame's box (its parent element) when it was held, and the frame's insets in it */
  box: Box;
  inset: { left: number; top: number; right: number; bottom: number };
  /** the frame's size when it was held: kept */
  width: number;
  height: number;
  /** what the frame's own style had, to give back */
  was: Record<(typeof PROPS)[number], string>;
}
const PROPS = ["width", "height", "flex", "translate"] as const;
const held = new Map<HTMLIFrameElement, Hold>();
const rect = (e: Element): Box => {
  const r = e.getBoundingClientRect();
  return { left: r.left, top: r.top, width: r.width, height: r.height };
};
const near = (a: number, b: number): boolean => Math.abs(a - b) < 0.5;

/** The frames `frames` held at the sizes they have now, where they are (each one drawn, in a box: none out of sight).
 * All measured first, then held: one layout of the page for them all. */
export function holdFrames(frames: Iterable<HTMLIFrameElement>): void {
  const now: [HTMLIFrameElement, HTMLElement, Box, Box][] = [];
  for (const f of frames) {
    const box = f.parentElement;
    if (held.has(f) || !box || !f.isConnected) continue;
    const r = rect(f);
    if (r.width >= 1 && r.height >= 1) now.push([f, box, r, rect(box)]);
  }
  for (const [f, box, r, b] of now) {
    held.set(f, {
      box: b,
      inset: {
        left: r.left - b.left,
        top: r.top - b.top,
        right: b.left + b.width - (r.left + r.width),
        bottom: b.top + b.height - (r.top + r.height),
      },
      width: r.width,
      height: r.height,
      was: Object.fromEntries(PROPS.map((p) => [p, f.style.getPropertyValue(p)])) as Hold["was"],
    });
    f.style.setProperty("width", `${r.width}px`);
    f.style.setProperty("height", `${r.height}px`);
    f.style.setProperty("flex", "none");
    box.classList.add("frames-held");
  }
}

/** Whether frame `f` is held. */
export const frameHeld = (f: HTMLIFrameElement): boolean => held.has(f);

/** Each frame held kept where it was on the screen, or at its box's start, as its box is now (see above): the boxes
 * measured first, then the frames moved. */
export function followHeld(): void {
  if (!held.size) return;
  const end = (start: number, size: number, start0: number, size0: number): number =>
    !near(start, start0) && near(start + size, start0 + size0) ? size - size0 : 0;
  const moves: [HTMLIFrameElement, string][] = [];
  for (const [f, h] of held) {
    const box = f.parentElement;
    if (!box) continue;
    const b = rect(box);
    moves.push([
      f,
      `${end(b.left, b.width, h.box.left, h.box.width)}px ${end(b.top, b.height, h.box.top, h.box.height)}px`,
    ]);
  }
  for (const [f, t] of moves) if (f.style.getPropertyValue("translate") !== t) f.style.setProperty("translate", t);
}

/** Every frame held let go: each its box's size again, as the page lays it out. */
export function letGoFrames(): void {
  for (const [f, h] of held) {
    for (const p of PROPS) {
      if (h.was[p]) f.style.setProperty(p, h.was[p]);
      else f.style.removeProperty(p);
    }
    f.parentElement?.classList.remove("frames-held");
  }
  held.clear();
}

/** Where frame `f`'s page is drawn, as the page lays the frame out (its content box, in the page's pixels) -- held,
 * where it will be once let go: its box's place less the insets it had in it. */
export function frameBox(f: HTMLIFrameElement): { x: number; y: number; w: number; h: number } {
  const h = held.get(f),
    box = f.parentElement;
  if (!h || !box) {
    const r = f.getBoundingClientRect();
    return { x: r.left + f.clientLeft, y: r.top + f.clientTop, w: f.clientWidth, h: f.clientHeight };
  }
  const b = rect(box),
    w = b.width - h.inset.left - h.inset.right,
    ht = b.height - h.inset.top - h.inset.bottom;
  return {
    x: b.left + h.inset.left + f.clientLeft,
    y: b.top + h.inset.top + f.clientTop,
    w: w - (h.width - f.clientWidth),
    h: ht - (h.height - f.clientHeight),
  };
}

/** A drag that resizes the frames `frames()` gives: each held as the pointer first moves (call `moving` before the
 * move changes anything) and again after it rests, let go once it has rested REST_MS or the drag is over (`end`). */
export function holdWhileMoving(frames: () => Iterable<HTMLIFrameElement>): { moving(): void; end(): void } {
  let rest: ReturnType<typeof setTimeout> | undefined;
  return {
    moving() {
      if (!held.size) holdFrames(frames());
      clearTimeout(rest);
      rest = setTimeout(letGoFrames, REST_MS);
    },
    end() {
      clearTimeout(rest);
      letGoFrames();
    },
  };
}
