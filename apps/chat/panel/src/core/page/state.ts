// The frame's state, which the pane's parts share (the page's core/page/state.ts, for one pane): the agent the page
// tells the panel it shows (`selected`, ui.pane's), what is known of the home here (`home`: the harnesses' facts as
// Chat's stream sends them, every group's actors as ui.all_actors does), and the pane itself (`panes.here`, the one; no
// other beside it in a frame).
import type { At, Pane, PageHome, Snapshot } from "./types";
// what the context's groups are (core/model/items.ts): the other modules import them from here
export { GROUP_ORDER, NOT_COUNTED, PREAMBLE, label, uncounted } from "../model/items";

/** A snapshot's data -- none: a panel is always a running dashboard's (a snapshot draws no frame). */
export const SNAPSHOT: Snapshot | null = null;

/** The pane the panel draws (frame/pane.ts makes it), and none beside it. */
export const panes: { here: Pane | null; others: Pane[] } = { here: null, others: [] };

/** What the pane's parts read of the page around them, as the frame has it. */
export const state: { home: PageHome | null; selected: At | null; paused: boolean } = {
  home: null,
  selected: null,
  paused: false,
};
