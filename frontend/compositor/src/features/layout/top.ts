// THE TOP ROW, as the actors' panes see it: above the panes, the apps' panels (app-panels.ts): whether it shows any
// (topShown), and each pane MINIMIZED under what is above it, each on its own (work.ts) -- Chat's panel told so, which
// draws its own small form (chat-frames.ts: its message box, the conversation's last lines, the actor's avatar, its
// ×); what is above or below it the rest. Offered where something of its task is above or below it; kept in its task's
// arrangement (the tab shown), so it is minimized again there; moved where nothing is, shown whole.
import { frames, snap } from "./common";
import { allPanes } from "./open";
import type { Pane } from "./types";
import { placeIfShown, placeWork, workPlacer } from "./work-area";
import { framedMin } from "./chat-frames";
import { markSeen } from "./seen";
import * as mainView from "../page/main-view";

/** Whether the top row shows any app's panel. */
export const topShown = (): boolean => !!frames.apps && frames.apps.some((p) => !p.held);
/** Drawn with a pane's view: the work area placed again if what it shows changed (another actor shown in a pane). */
export function topMount(): void {
  if (snap()) return;
  placeIfShown();
}
// A panel opened or closed in the top row: each pane drawn again (its panel told whether it can be minimized now).
export function topChanged(): void {
  if (snap()) return;
  placeWork();
  markSeen(); // an app's panel shown: its notifications seen
  for (const p of allPanes()) mainView.drawPane(p);
}
export const chatMin = (p: Pane | null | undefined): boolean =>
  !snap() && !!p && !!workPlacer && workPlacer.isMin(p.node);
export const canMinimize = (p: Pane | null | undefined): boolean =>
  !snap() && !!p && !chatMin(p) && !!workPlacer && workPlacer.canMin(p.node);
export function setChatMin(p: Pane, on: boolean): void {
  workPlacer?.setMin(p.node, on); // drawn so as it is placed (minChanged: paneMinimized)
}
/** A pane minimized now, or shown whole again: its panel told its mode (it draws its own small form), the work area
 * placed again with it. */
export function paneMinimized(node: HTMLElement): void {
  const p = allPanes().find((q) => q.node === node);
  if (!p) return;
  framedMin(p);
  topMount();
}
