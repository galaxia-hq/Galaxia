// A shell that ended, or an actor discarded (the list's discardSession): the panes showing it closed -- the page's own,
// the next pane's actor moved into it, or with none, its group's first actor shown, else the first group's. Through the
// panes', the list's and the page's shell's parts of the page's core (core/features/).
import { layout, list, shell } from "../../core/features";
import { panes, state } from "../../core/page/state";

/** The panes showing session (or shell) `sid` closed, it having ended. */
export function shownGone(sid: string): void {
  for (const p of [...panes.others]) if (p.c === sid) layout.closePane(p);
  const sel = state.selected;
  if (!sel || sel[1] !== sid) return;
  if (panes.others.length) {
    layout.closeHere();
    return;
  }
  const shown = state.home ? state.home.gatherers.filter((g) => g.agents.length && !list.isHidden(g)) : [];
  const g = shown.find((x) => x.name === sel[0]) || shown[0];
  const first = g && list.firstAgent(g);
  if (g && first) {
    void list.select(g.name, first.channel);
    return;
  }
  state.selected = null;
  layout.savePanes();
  shell.connect();
  shell.render(true);
}
