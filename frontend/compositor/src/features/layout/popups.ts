// A DROP-DOWN of the page's -- a panel's moves, what apps offer on a tab or a panel's frame -- hung from a button (`key`,
// that button's data-pop, so found again after it is drawn again): Radix's (Pops.tsx), which closes it by its button
// pressed again, a press elsewhere, Esc, the page resizing, or the page or a box holding its button scrolling. `rowPop`:
// what is open -- its button's key, and its content.
import { type Offered } from "../../core/features";
import { contributions } from "../contributions/provide";

import { popShown, showPop, type Pop, type PopItem, type PopMenu } from "./Pops";
import * as pageData from "./page-data";

export type { PopItem, PopMenu };
/** What a button opens: a menu (popMenu). */
export type PopWhat = { menu: PopMenu };

export const rowPop: { key: string; el: unknown } = { key: "", el: null };
export const popButton = (): HTMLElement | null =>
  (rowPop.key && document.querySelector<HTMLElement>(`[data-pop="${CSS.escape(rowPop.key)}"]`)) || null;
/** The one open, closed: its button told; an Esc's, the focus back on its button. */
export function popClosed(pop: Pop, how: "esc" | "chosen" | "away" = "away"): void {
  if (rowPop.key !== pop.key) return;
  const button = popButton() || pop.anchor;
  Object.assign(rowPop, { key: "", el: null });
  button.setAttribute("aria-expanded", "false");
  if (how === "esc" && button.isConnected) button.focus();
}
export function closePop(): void {
  const pop = popShown();
  if (!pop) return;
  showPop(null);
  popClosed(pop);
}
/** `what` hung from `button`. The same menu's button pressed again: closed. */
export function openPop(key: string, button: HTMLElement, what: PopWhat): void {
  const again = rowPop.key === key;
  closePop();
  if (again) return;
  const pop: Pop = { key, anchor: button, menu: what.menu };
  Object.assign(rowPop, { key, el: null });
  button.setAttribute("aria-expanded", "true");
  showPop(pop);
  rowPop.el = document.querySelector(".br-menu.row-menu[role=menu]") || {};
}
/** A drop-down's choices (Pops.tsx's menu): its heading, then an item for each choice -- its mark, what it is, and a note
 * under it. `sub`: a second line under its heading, muted (where a new actor would work); `cls`, a class of its own (the
 * new-tab page's: one that scrolls). */
export function popMenu(
  head: string,
  items: PopItem[],
  title?: string | null,
  sub?: string | null,
  cls?: string,
): { menu: PopMenu } {
  return { menu: { head, items, title, sub, cls } };
}
/** (1.4) What apps offer at a contribution point the page draws (a tab's menu, a panel's frame's), hung from `button`
 * (its data-pop `key`): each its command's icon and title, its app under it -- picked, run by its app. */
export function offeredMenu(
  key: string,
  button: HTMLElement,
  head: string,
  items: Offered[],
  more: PopItem[] = [],
): void {
  button.dataset.pop = key;
  openPop(
    key,
    button,
    popMenu(head, [
      ...items.map((o): PopItem => ({
        mark: contributions.icon(o.icon, 16) || document.createElement("span"),
        text: o.title,
        note: o.label,
        run: () => void o.run(),
      })),
      ...more,
    ]),
  );
}
/** Every drop-down of the page's open closed: the one hung from a button by openPop. */
export function closePops(): void {
  closePop();
}
/** A press this page never hears -- in an app's panel (its `pressed`), a native page of the ag app (agApp.onPressed), the
 * focus gone into a frame: what floats over the page and closes on a press elsewhere (Settings, a row's drop-down,
 * History's types) closed, as such a press on the page closes it. */
export function pressedAway(): void {
  pageData.setAbout(false);
  closePop();
  const types = document.getElementById("hist-types") as HTMLDetailsElement | null;
  if (types && types.open) types.open = false;
}
