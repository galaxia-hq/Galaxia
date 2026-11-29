// ------------------------------------------------------------------ an actor's pane
// Each actor's pane is a part of this page (features/layout/pane.ts: its head and its main view), its view drawn by
// Chat's panel in a frame of its own in it (features/layout/chat-frames.ts) for the actor it is given. Its RECORD
// (core/page/types.ts's Pane), kept by the frame host (core/page/frames.ts: this page's own, `here`, then the others
// beside it): its parts; its actor (`g`, `c` -- this page's own pane's is the page's selection), the view picked
// (`view`), its width among the panes (`size`) -- the layout's store's, read through it --; and what was last drawn in
// it (`drawn`: its view's signature and its head's).
import { state } from "../../core/page/state";
import { frames } from "../../core/page/frames";
import { gathererNamed } from "../../core/page/home";
import type { At, PageActor, Pane } from "../../core/page/types";

/** Every pane, this page's own first. */
export const allPanes = (): Pane[] => (frames.here ? [frames.here, ...frames.others] : []);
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
