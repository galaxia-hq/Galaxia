// THE COMMAND PALETTE (protocol 1.4): every command an app lists there (its manifest's `palette`), found by typing its
// title or its app's name, run with Enter or a click -- given nothing but that it was picked in the palette ({point:
// "palette"}). Opened by its key, ⌘⇧Space on a Mac and Ctrl+Shift+Space elsewhere -- no browser's and no key of the
// page's own: not ⌘K (Firefox's search), ⌘⇧P (Firefox's private window), ⌘⇧A (Chrome's tab search), F1 (help) --
// pressed on the page or in a panel (the panel kit hands the page its keys with ⌘ or Ctrl), or by the top bar's button;
// closed by Esc, a press outside it, or a command run.
import { createElement } from "react";
import { flushSync } from "react-dom";
import type { Offered } from "../../core/features/contributions";
import { mountIn } from "../../core/ui/mounts";
import { Palette } from "./PaletteBox";

export const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
/** The palette's key, as the reader reads it. */
export const KEY_SAID = IS_MAC ? "⌘⇧Space" : "Ctrl+Shift+Space";

/** Whether a key press is the palette's. */
export const isPaletteKey = (ev: Pick<KeyboardEvent, "code" | "key" | "shiftKey" | "altKey" | "metaKey" | "ctrlKey">) =>
  (ev.code === "Space" || ev.key === " ") &&
  ev.shiftKey &&
  !ev.altKey &&
  (IS_MAC ? ev.metaKey && !ev.ctrlKey : ev.ctrlKey && !ev.metaKey);

/** The commands whose title, or app's name, holds every word typed -- a title starting so first. */
export function matching(all: Offered[], typed: string): Offered[] {
  const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
  const said = (o: Offered) => `${o.title} ${o.label}`.toLowerCase();
  const found = all.filter((o) => words.every((w) => said(o).includes(w)));
  const first = (o: Offered) => (words.length && o.title.toLowerCase().startsWith(words[0]!) ? 0 : 1);
  return found
    .map((o, i) => [o, i] as const)
    .sort((a, b) => first(a[0]) - first(b[0]) || a[1] - b[1])
    .map(([o]) => o);
}

let open: { done: () => void } | null = null;

export const isOpen = (): boolean => !!open;

/** The palette closed, if it is open. */
export function closePalette(): void {
  open?.done();
}

/** The palette opened (again: left as it is): drawn by React (PaletteBox.tsx, a mount of the page's root in the page's
 * body), the focus given back where it was once it closes. */
export function openPalette(): void {
  if (open) return;
  const was = document.activeElement as HTMLElement | null;
  const mount = mountIn(document.body);
  const done = (back = true) => {
    if (!open) return;
    open = null;
    mount.unmount();
    if (back && was && was.isConnected) was.focus();
  };
  open = { done: () => done() };
  flushSync(() => mount.render(createElement(Palette, { done })));
}

/** Its key heard, on the page and from panels (the kit's keys: a keydown the page dispatches). */
export function startPalette(): void {
  document.addEventListener(
    "keydown",
    (ev) => {
      if (!isPaletteKey(ev) || ev.defaultPrevented) return;
      ev.preventDefault();
      ev.stopPropagation();
      if (open) closePalette();
      else openPalette();
    },
    true,
  );
}
