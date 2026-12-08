// The message box as tall as what is typed in it: a line, up to its CSS's most (then scrolling). Measured on a copy of
// it kept out of the page's layout (`boxSizer`), and its height set only when that changes -- in most keys, never. Set
// at every key (to "auto", to measure, then to its height), the whole Chat was laid out twice a key, the conversation a
// moment taller between: in Chrome 155 at a zoom of 110%, the chat and the page's top row flickered at every key.
// A box out of sight -- its pane's frame laid out at no size: its screen tab left (the pane held, display: none), or
// shown again and not yet placed -- measures 0. Fitted then (a send refused and its words put back, the pane told its
// actor again), it was made none high, and shown squished, its padding and border alone, till something fitted it
// again. It is left as it is, and fitted once it is laid out again (owed). And every box is fitted again as the frame is
// made narrower or wider: what is typed wraps anew (watchWidth).
import { el } from "../core/page/dom";

const BOX_COPIED = [
  "font-family",
  "font-size",
  "font-weight",
  "font-style",
  "line-height",
  "letter-spacing",
  "word-spacing",
  "text-transform",
  "tab-size",
  "white-space",
  "overflow-wrap",
  "word-break",
  "box-sizing",
  "padding-top",
  "padding-right",
  "padding-bottom",
  "padding-left",
  "border-top-width",
  "border-right-width",
  "border-bottom-width",
  "border-left-width",
];
let sizerBox: HTMLTextAreaElement | null = null;
function boxSizer(box: HTMLElement): HTMLTextAreaElement {
  if (!sizerBox || !sizerBox.isConnected) {
    sizerBox = el("textarea", {
      rows: "1",
      tabindex: "-1",
      "aria-hidden": "true",
      style:
        "position: fixed; left: -10000px; top: 0; visibility: hidden; pointer-events: none; contain: layout paint style; " +
        "height: auto; min-height: 0; max-height: none; overflow: hidden; border-style: solid; resize: none",
    });
    document.body.append(sizerBox);
  }
  const cs = getComputedStyle(box);
  for (const k of BOX_COPIED) sizerBox.style.setProperty(k, cs.getPropertyValue(k));
  sizerBox.style.width = `${box.offsetWidth}px`;
  return sizerBox;
}

/** Message box `box` made as tall as what is typed in it: out of sight (no size), once it is laid out again. */
export function fitBox(box: HTMLTextAreaElement | null | undefined): void {
  if (!box || !box.isConnected) return;
  watchWidth();
  if (!box.offsetWidth) return owe(box);
  paid(box);
  const sizer = boxSizer(box);
  sizer.value = box.value;
  const want = `${sizer.scrollHeight + box.offsetHeight - box.clientHeight}px`;
  if (box.style.height !== want) box.style.height = want;
}

// BOXES OWED A FIT, fitted out of sight: watched till they are laid out again, then fitted and no longer watched. A
// ResizeObserver tells a box as it is laid out again, before that frame is drawn: it is shown at its height at once.
// Told while still at no size (as it is first watched), it is watched on -- watched anew from within the observer's call,
// the browser would count it a loop ("ResizeObserver loop completed with undelivered notifications").
const owed = new Set<HTMLTextAreaElement>();
let owedWatch: ResizeObserver | null = null;
function owe(box: HTMLTextAreaElement): void {
  if (typeof ResizeObserver === "undefined") return;
  owedWatch ??= new ResizeObserver((told) => {
    for (const { target, contentRect } of told) {
      const b = target as HTMLTextAreaElement;
      if (b.isConnected && !contentRect.width) continue; // (still at no size)
      paid(b);
      fitBox(b);
    }
  });
  for (const b of owed) if (!b.isConnected) paid(b); // (boxes drawn over meanwhile: watched no longer)
  if (owed.has(box)) return;
  owed.add(box);
  owedWatch.observe(box);
}
/** Box `box` owed a fit no longer: fitted, or gone. */
function paid(box: HTMLTextAreaElement): void {
  if (owed.delete(box)) owedWatch?.unobserve(box);
}

// THE FRAME MADE NARROWER OR WIDER (its pane resized, the window): what is typed in a box wraps anew, and every box in
// it is fitted again -- at the next frame: fitted from within the observer's call, a box's new height would be told as a
// loop. At no size (out of sight), not: its boxes are owed their fits, and its width as it was is back with it.
let frameWidth = -1,
  refit = 0,
  widthWatch: ResizeObserver | null = null;
function watchWidth(): void {
  if (widthWatch || typeof ResizeObserver === "undefined") return;
  widthWatch = new ResizeObserver(() => {
    const now = document.documentElement.clientWidth;
    if (!now || now === frameWidth) return;
    frameWidth = now;
    cancelAnimationFrame(refit);
    refit = requestAnimationFrame(() => {
      for (const b of document.querySelectorAll<HTMLTextAreaElement>("textarea#composer-text")) fitBox(b);
    });
  });
  widthWatch.observe(document.documentElement);
}
