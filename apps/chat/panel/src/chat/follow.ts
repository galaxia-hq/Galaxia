// The conversation kept where the reader has it, whatever happens to its box: at its end, or with the turn at its top
// where it was -- as the box changes size (the window made shorter or narrower, the files and commands opened beside
// it, the message box grown with what is typed), is hidden and shown again (its pane out of sight while another screen
// tab shows, a file shown beside it in a narrow window), or is taken from the page and put back (another actor shown in
// its pane, its pane minimized: the box is kept, and a box put back on the page starts at its top). The page follows
// the end only when it draws (frame/place.ts's keepingPlace), and a size change is no draw; and a box made smaller keeps
// its top where it was, so its end would go out of sight under the message box. And kept at its end as what it holds
// grows by itself -- a reply streaming in, a turn growing in, the actor done under it -- which react-virtuoso follows
// only for a turn added (Turns.tsx's followOutput): what it holds is watched too (`followContent`), and its end followed
// in the same frame, before it is painted cut off.
//
// The place is the reader's, each actor's its own (`places`): where they scrolled to -- at its end if within END_PX of
// it, as keepingPlace has it, else the first turn whose bottom is in sight and how far below the box's top that turn's
// top is -- or where Chat itself put it (`placed`, `placeAt`: the end, a turn picked brought to its top, a message kept
// where it was as its turn folded). A turn, not a number of pixels: put back, its box's width and what is drawn above it
// may have changed. Put back as the box is sized (shown, put back on the page, resized), and held there a moment after
// (HOLD_MS), as what it holds is measured again at its size and react-virtuoso puts on the page what is in sight. Only
// a scroll of a box laid out at the size it was last told moves it -- not those the browser and react-virtuoso make as
// the box is hidden, shown at a passing size or put back on the page, before its size is told -- and while it is held,
// only one the reader makes: that follows their wheel, finger, key or press in the frame.
export const END_PX = 40;
/** How long after its box is sized the place is put back again, as what it holds changes size. */
export const HOLD_MS = 400;
/** How long after the reader's wheel, touch, key or press a scroll of the box is taken to be theirs (a key's smooth
 * scroll, a wheel's run on); a pointer held down, as long as it is (the scrollbar dragged, a selection carried). */
export const READER_MS = 600;

/** Where the reader is in a conversation: at its end; or turn `turn`'s top `y` pixels below the box's top (above it: less
 * than 0); or, no turn drawn in it (the actor waving hello), scrolled `y` pixels down. */
export type Place = { end: true } | { end: false; turn: number | null; y: number };

const places = new Map<string, Place>(); // each actor's, by its key
interface Box {
  key: string;
  /** the size it was last told, laid out (null: hidden, or taken from the page) */
  size: string | null;
  /** turn `n` brought `y` below the top where it is not drawn (Turns.tsx: react-virtuoso's scrollToIndex) */
  bring: ((n: number, y: number) => void) | null;
  /** until when it is put back again as what it holds changes size (performance.now()'s), and on each frame (`holding`) */
  holdTill: number;
  holding: boolean;
}
const boxes = new WeakMap<Element, Box>();
const listened = new WeakSet<Element>();
const holds = new WeakMap<Element, HTMLElement>(); // a part of what a box holds, watched: its box
let sizes: ResizeObserver | null = null;

const atEnd = (n: HTMLElement) => n.scrollHeight - n.scrollTop - n.clientHeight < END_PX;
const sizeOf = (n: HTMLElement) => (n.isConnected && n.clientHeight ? `${n.clientWidth}x${n.clientHeight}` : null);
const turnOf = (n: HTMLElement, turn: number) => n.querySelector<HTMLElement>(`:scope .fl-item > #fl-turn-${turn}`);

/** Where the reader is in `n` now, as laid out. */
function measure(n: HTMLElement): Place {
  if (atEnd(n)) return { end: true };
  const top = n.getBoundingClientRect().top;
  for (const t of n.querySelectorAll<HTMLElement>(":scope .fl-item > [id^='fl-turn-']")) {
    const r = t.getBoundingClientRect();
    if (r.bottom > top + 1) return { end: false, turn: Number(t.id.slice(8)), y: Math.round(r.top - top) };
  }
  return { end: false, turn: null, y: n.scrollTop };
}

/** `n` put at `place`, if it is laid out -- brought there where its turn is not drawn (`bring`). */
function putAt(n: HTMLElement, place: Place, bring = true): void {
  if (!sizeOf(n)) return;
  if (place.end) n.scrollTop = n.scrollHeight;
  else if (place.turn === null) n.scrollTop = place.y;
  else {
    const t = turnOf(n, place.turn);
    if (t) n.scrollTop += t.getBoundingClientRect().top - n.getBoundingClientRect().top - place.y;
    else if (bring) boxes.get(n)?.bring?.(place.turn, place.y);
  }
}

// The reader's own: when they last wheeled, touched, typed or pressed in this frame, and whether a pointer is held down.
// A scroll of a box soon after is theirs.
let readAt = -Infinity,
  pressing = false;
function listenForReader(): void {
  const read = () => (readAt = performance.now());
  const opts = { capture: true, passive: true };
  for (const t of ["wheel", "touchstart", "touchmove", "keydown"]) document.addEventListener(t, read, opts);
  document.addEventListener("pointerdown", () => ((pressing = true), read()), opts);
  for (const t of ["pointerup", "pointercancel"])
    document.addEventListener(t, () => ((pressing = false), read()), opts);
}
const readerScrolls = () => pressing || performance.now() - readAt < READER_MS;

function scrolled(n: HTMLElement) {
  const b = boxes.get(n);
  // in a box laid out at the size it was last told (one shown, put back or resized just now is put back as its size's
  // change is told, which comes after its scroll); while it is held there, the reader's alone
  if (!b || !b.size || sizeOf(n) !== b.size) return;
  const reader = readerScrolls();
  if (!reader && performance.now() < b.holdTill) return;
  places.set(b.key, measure(n));
  if (reader) b.holdTill = 0; // (the reader moved it: not put back to where it was)
}

function resized(seen: ResizeObserverEntry[]) {
  for (const { target } of seen) {
    const box = holds.get(target);
    if (box) {
      keepEnd(box); // what it holds grew or shrank
      const b = boxes.get(box),
        place = b && places.get(b.key);
      if (b && place && !place.end && performance.now() < b.holdTill) putAt(box, place, false);
    } else sized(target as HTMLElement);
  }
}

/** Box `n` laid out at the size it has now: put at its place, and held there a moment, if that size is another than it
 * was last told -- or, `again`, whatever it is. Hidden, or taken from the page: its place kept as it is till it is shown. */
function sized(n: HTMLElement, again = false) {
  const b = boxes.get(n);
  if (!b) return;
  const size = sizeOf(n);
  if (size === b.size && !again) return;
  b.size = size;
  const place = places.get(b.key);
  if (!size || !place) return;
  putAt(n, place);
  b.holdTill = performance.now() + HOLD_MS;
  holdOn(n, b);
}

// The frame's window resized: each box put at its place again, whether or not its own size is another now. A frame put
// out of sight (its pane's tab left) lays nothing out, so its boxes are not told they are hidden, nor, shown again, that
// they are not; and as it is shown its window may pass through another size first -- a frame drawn before its pane is
// placed -- that the browser lays its boxes out at, moving what is in sight, then back to the size its boxes were told.
const live = new Set<WeakRef<HTMLElement>>();
function windowResized() {
  for (const r of live) {
    const n = r.deref();
    if (n) sized(n, true);
    else live.delete(r);
  }
}

/** The place put back on each frame after `n` is sized, while it is held: what it holds measured again at its size,
 * react-virtuoso putting on the page what is in sight. */
function holdOn(n: HTMLElement, b: Box) {
  if (b.holding || typeof requestAnimationFrame === "undefined") return;
  b.holding = true;
  const frame = () => {
    const place = places.get(b.key);
    if (!place || performance.now() >= b.holdTill || !sizeOf(n)) {
      b.holding = false;
      return;
    }
    putAt(n, place, false);
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

/** Where Chat has just put `node` -- the end, a turn brought into view, a message kept where it was -- as a scroll the
 * reader made would say. */
export function placed(node: HTMLElement): void {
  const b = boxes.get(node);
  if (!b || !sizeOf(node)) return;
  places.set(b.key, measure(node));
  b.holdTill = 0;
}

/** Where Chat is putting `node` -- the end, a turn at a place -- before it is there: react-virtuoso brings it. */
export function placeAt(node: HTMLElement, place: Place): void {
  const b = boxes.get(node);
  if (!b) return;
  places.set(b.key, place);
  b.holdTill = 0;
}

/** The place kept for actor `key` (null: none yet -- not shown in this frame). */
export const placeOf = (key: string): Place | null => places.get(key) ?? null;

/** Whether `node` is at its end, as the reader or Chat last put it. */
export const isAtEnd = (node: HTMLElement | null): boolean => {
  const b = node && boxes.get(node);
  return !!b && !!places.get(b.key)?.end;
};

/** `node` at its end again, if it was put there: what it holds has grown since. */
export function keepEnd(node: HTMLElement): void {
  if (sizeOf(node) && isAtEnd(node)) node.scrollTop = node.scrollHeight;
}

/** `node`, actor `key`'s conversation, kept where the reader has it (`bring`: a turn of it not drawn brought into view
 * by the list) -- put there as it is sized, and kept at its end, if they had it there, as what it holds grows. As it is
 * made, and again once followed no longer. */
export function followEnd(node: HTMLElement, key: string, bring: Box["bring"] = null): void {
  const b = boxes.get(node);
  if (b) Object.assign(b, { key, bring });
  else boxes.set(node, { key, size: null, bring, holdTill: 0, holding: false }); // (put at its place, if any, once sized)
  if (!listened.has(node)) {
    listened.add(node);
    node.addEventListener("scroll", () => scrolled(node), { passive: true });
    live.add(new WeakRef(node));
  }
  if (typeof ResizeObserver === "undefined") return; // (jsdom, as Bubble.tsx's)
  watch().observe(node);
}

/** The boxes' and their parts' sizes watched, the frame's window's, and the reader's doings: from the first box on. */
function watch(): ResizeObserver {
  if (sizes) return sizes;
  sizes = new ResizeObserver(resized);
  listenForReader();
  window.addEventListener("resize", windowResized);
  return sizes;
}

/** `box` kept at its end as `part` of what it holds changes size, if it was there. */
export function followContent(box: HTMLElement, part: Element): void {
  if (typeof ResizeObserver === "undefined") return;
  holds.set(part, box);
  watch().observe(part);
}

/** `node` no longer followed -- or, given `parts`, those parts of what it holds alone: its conversation let go of
 * (Talk.tsx), a turn's box taken from the list (Turns.tsx). Its actor's place is kept: a box made for it again is put
 * there. */
export function unfollow(node: HTMLElement, parts: Element[] = []): void {
  if (!parts.length) {
    sizes?.unobserve(node);
    boxes.delete(node);
  }
  for (const p of parts) {
    sizes?.unobserve(p);
    holds.delete(p);
  }
}
