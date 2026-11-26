// ------------------------------------------------------------------ an actor's pane, drawn
// A pane's view is its actor's -- Chat's panel draws it (apps/chat: the agent slot's app), in a frame of its own in the
// pane (features/layout/chat-frames.ts): its conversation, its other views, Details, its small form minimized. The page
// draws only where there is no actor yet in it (its home not come) or no Chat to draw it (its app not found: its panel
// not built). The apps' panels are above the panes, in the top row (features/layout/top.ts).
import { SNAPSHOT, state } from "../../core/page/state";
import { el } from "../../core/page/dom";
import type { Pane } from "../../core/page/types";
import { mainSignature } from "./data";
import { link } from "./link";
import { patch } from "./patch";
import { allPanes, drawingPane } from "./pane-view";

/** Pane `p`'s view drawn: Chat's panel told it, or a word of the page's own where there is no panel to draw it. */
export function renderPane(p: Pane): void {
  const { layout } = link;
  layout.topMount();
  if (layout.framedPane(p)) return; // drawn by Chat's panel (features/layout/chat-frames.ts)
  // no panel: no actor in it yet (its home not come), or no Chat here to draw it
  p.controls.replaceChildren();
  const why = SNAPSHOT
    ? "A snapshot keeps the list alone: open the dashboard to see an actor's conversation."
    : !state.home || !link.apps.readYet()
      ? "Loading…"
      : !p.c
        ? "No actors yet. Run a harness through ag and it appears here."
        : "Chat isn't here: its panel is not built (python -m application_layer.server.page_build).";
  patch(p.main, [el("div", { class: "empty", text: why })]);
}
/** A pane drawn again; every pane, by drawPanes. */
export function drawPane(p: Pane): void {
  renderPane(p);
  p.drawn.main = mainSignature(p);
}
export const drawPanes = (): void => {
  for (const p of allPanes()) drawPane(p);
};
/** The page's own pane, drawn (what the list's select() and the old callers draw). */
export const renderMain = (): void => renderPane(drawingPane());

export { patch };
