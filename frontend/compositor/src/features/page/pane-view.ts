// ------------------------------------------------------------------ an actor's pane
// Each actor's pane is a part of this page (features/layout/pane.ts: its head and its main view), its view drawn by
// Chat's panel in a frame of its own in it (features/layout/chat-frames.ts) for the actor it is given. Its RECORD
// (core/page/types.ts's Pane), kept by the panes (core/page/state.ts's `panes`: this page's own, `here`, then the others
// beside it): its parts; its actor (`g`, `c` -- this page's own pane's is the page's selection, state.selected); the
// view picked (`view`); its width among the panes (`size`); and what was last drawn in it (`drawn`: its view's
// signature and its head's).
import { panes, state } from "../../core/page/state";
import { gathererNamed } from "../../core/page/home";
import type { At, PageActor, Pane, PaneParts } from "../../core/page/types";

/** A pane's record, made of its parts: this page's own (`here`, its actor the page's selection), or one beside it. */
export function makePane(
  parts: PaneParts,
  here: boolean,
  {
    g = null,
    c = null,
    view = null,
    size = 1,
  }: { g?: string | null; c?: string | null; view?: string | null; size?: number } = {},
): Pane {
  const p = Object.assign(parts, {
    here,
    size,
    view: view || "files",
    drawn: { main: null, who: null },
  }) as Pane;
  if (here)
    Object.defineProperties(p, {
      g: { get: () => (state.selected ? state.selected[0] : null), enumerable: true },
      c: { get: () => (state.selected ? state.selected[1] : null), enumerable: true },
    });
  else Object.assign(p, { g, c });
  return p;
}
/** Every pane, this page's own first. */
export const allPanes = (): Pane[] => (panes.here ? [panes.here, ...panes.others] : []);
/** A pane's actor: [gatherer, channel], and its key; none before it has one (this page's, no actor yet). */
export const paneSel = (p: Pane | null | undefined): At | null => (p && p.g && p.c ? [p.g, p.c] : null);
/** A pane's actor as the home has it now. */
export const paneInfo = (p: Pane | null | undefined): PageActor | null => {
  if (!p || !p.c || !state.home) return null;
  return (gathererNamed(p.g) || { agents: [] as PageActor[] }).agents.find((x) => x.channel === p.c) || null;
};
/** The pane holding `node`; none. */
export const paneAt = (node: Node | null | undefined): Pane | null =>
  node ? allPanes().find((p) => p.node.contains(node)) || null : null;
