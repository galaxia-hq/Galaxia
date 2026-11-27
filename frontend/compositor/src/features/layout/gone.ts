// An actor discarded (the list's discardSession): the panes showing it closed -- the page's own, the next pane's actor
// moved into it, or with none, its group's first actor shown, else the first group's. Through the panes' and the page's
// shell's parts of the page's core (core/features/), the page's home as the layout reads it (home.ts).
import { layout, shell } from "../../core/features";
import { panes, state } from "../../core/page/state";
import { firstAgent, isHidden } from "./home";
import { select } from "./items";
import type { Gatherer } from "./types";

/** The panes showing session `sid` closed, it having gone. */
export function shownGone(sid: string): void {
  for (const p of [...panes.others]) if (p.c === sid) layout.closePane(p);
  const sel = state.selected;
  if (!sel || sel[1] !== sid) return;
  if (panes.others.length) {
    layout.closeHere();
    return;
  }
  const groups = (state.home ? state.home.gatherers : []) as unknown as Gatherer[];
  const shown = groups.filter((g) => g.agents.length && !isHidden(g));
  const g = shown.find((x) => x.name === sel[0]) || shown[0];
  const first = g && firstAgent(g);
  if (g && first) {
    void select(g.name, first.channel);
    return;
  }
  state.selected = null;
  layout.savePanes();
  shell.connect();
  shell.render(true);
}
