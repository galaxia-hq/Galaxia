// A PRESS ON THE LIST KEEPS WHAT IT IS ON. What comes to the list from elsewhere while a press is down -- a home, what the
// page shows, the apps found, their contributions (main.tsx) -- is taken and drawn once the press is over: released (a
// moment after, once its click has gone where it was pressed), or become a drag (carry.ts: once its dragstart has gone
// to the row or tile pressed). Drawn at once, a change could draw the row or tile pressed anew elsewhere -- a home that
// moves it to another folder: the rail's tiles are drawn under the names they are in -- and the press, on an element
// gone, would start no drag, or its click be lost. The press's own changes (what its click or its drag does) are drawn
// at once, as ever. Released where the frame never heard it (over a native page of the desktop app, outside the
// window): over at the next move with no button down, or PRESS_MAX_MS on at most.

/** The longest a press holds what comes: a release unheard and no move since. */
const PRESS_MAX_MS = 3000;

/** The pointer pressed on the list now, if one is. */
let down: number | null = null;
/** What waits for the press to be over, by what it is (the latest of each kind), in the order first asked. */
const waiting = new Map<string, () => void>();
let cap = 0;

/** `take` done now -- or, a press down, once it is over: of `kind`, the latest asked alone. */
export function whenUnpressed(kind: string, take: () => void): void {
  if (down === null) return take();
  waiting.delete(kind); // (asked again: after the others asked meanwhile)
  waiting.set(kind, take);
}

/** Whether a press is down on the list now (for tests). */
export const pressedNow = (): boolean => down !== null;

/** The press over: what waited for it taken, in turn. */
export function pressOver(): void {
  down = null;
  clearTimeout(cap);
  for (const [kind, take] of [...waiting]) {
    if (down !== null) return; // (pressed again meanwhile: the rest waits for that one)
    waiting.delete(kind);
    take();
  }
}

/** The frame's presses followed from now on. */
export function start(): void {
  document.addEventListener(
    "pointerdown",
    (ev) => {
      if (ev.button !== 0 || !ev.isPrimary) return;
      down = ev.pointerId;
      clearTimeout(cap);
      cap = window.setTimeout(pressOver, PRESS_MAX_MS);
    },
    true,
  );
  const up = (ev: PointerEvent) => {
    if (ev.pointerId !== down) return;
    down = null; // (a press after it holds anew)
    setTimeout(() => {
      if (down === null) pressOver();
    }, 0); // (its click first, on what it pressed)
  };
  document.addEventListener("pointerup", up, true);
  document.addEventListener("pointercancel", up, true);
  document.addEventListener(
    "pointermove",
    (ev) => {
      if (down !== null && ev.pointerId === down && !(ev.buttons & 1)) pressOver(); // (let go where the frame never heard it)
    },
    true,
  );
}
