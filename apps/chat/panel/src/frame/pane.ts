// THE PANE: the one agent pane the panel draws -- index.html's parts (its head: whose it is, its view's controls, its ×;
// its view) -- and its record, as the page's own pane's was (the page's features/page/pane-view.ts): its actor (`g`,
// `c`: the agent the page tells the panel, ui.pane, kept as the state's `selected`), and what it shows of it -- the view
// picked (`view`, kept with the pane by the page's layout: ui.set_view), Details open beside it (`details`), what ag
// recorded of the actor's calls (`agent`, from Chat's own stream: its `detail`), Chat's files feed (`files`), the send
// its message box calls (`chatSend`), and what was last drawn in it (`drawn`).
import { panes, state } from "../core/page/state";
import { key } from "../core/model/keys";
import { recordOf } from "../chat/data";
import type { At, PageActor, Pane, PaneParts } from "../core/page/types";
import type { Pane as ChatPane } from "../chat/link";

const $ = (id: string) => document.getElementById(id)!;

/** The pane's parts (index.html's). */
export function paneParts(): PaneParts {
  return {
    node: $("pane-here"),
    top: $("pane-here").querySelector<HTMLElement>(":scope > .pane-top")!,
    head: $("pane-head"),
    who: $("pane-who"),
    controls: $("controls"),
    close: $("pane-close") as HTMLButtonElement,
    main: $("main"),
  };
}

/** The pane's record, made of its parts: its actor the state's `selected` (the page's word, ui.pane). */
export function makePane(parts: PaneParts): Pane {
  const p = Object.assign(parts, {
    here: true,
    size: 1,
    view: "files",
    details: false,
    agent: null,
    agentVersion: 0,
    files: null,
    chatSend: async () => false,
    drawn: { main: null, who: null },
  }) as unknown as Pane;
  Object.defineProperties(p, {
    g: {
      get: () => (state.selected ? state.selected[0] : null),
      enumerable: true,
    },
    c: {
      get: () => (state.selected ? state.selected[1] : null),
      enumerable: true,
    },
  });
  panes.here = p;
  return p;
}

/** The pane, alone (as the page's every pane was a list). */
export const allPanes = (): Pane[] => (panes.here ? [panes.here] : []);
/** Its actor: [gatherer, channel], and its key; none before it has one. */
export const paneSel = (p: Pane | null | undefined): At | null => (p && p.g && p.c ? [p.g, p.c] : null);
export const paneKey = (p: Pane | null | undefined): string | null => (p && p.g && p.c ? key(p.g, p.c) : null);
/** Its actor as Chat's stream lists it (the frame has no home of its own: agents.view's {actor}). */
export const paneInfo = (p: Pane | null | undefined): PageActor | null => {
  const k = paneKey(p);
  return k ? (recordOf(k) as unknown as PageActor | null) : null;
};
/** The pane, if it holds `node`, shows actor `c` of `g`, or session `c`. */
export const paneAt = (node: Node | null | undefined): Pane | null =>
  node ? allPanes().find((p) => p.node.contains(node)) || null : null;
export const paneOf = (g: string | null, c: string | null): Pane | null =>
  allPanes().find((p) => p.g === g && p.c === c) || null;
export const paneWith = (c: string | null): Pane | null => allPanes().find((p) => p.c === c) || null;
/** Its message box (the Chat view's, or another view's), if it shows one. */
export const paneBox = (p: Pane | null | undefined): HTMLTextAreaElement | null =>
  p ? p.main.querySelector<HTMLTextAreaElement>("textarea#composer-text") : null;
// The pane being drawn now -- what the reader's own views draw for (chat/own-views.ts) -- else the pane.
let drawingNow: Pane | null = null;
export const drawingPane = (): Pane => (drawingNow || panes.here) as Pane;
/** `draw` run as the pane's draw. */
export function drawingIn<T>(p: Pane, draw: () => T): T {
  const was = drawingNow;
  drawingNow = p;
  try {
    return draw();
  } finally {
    drawingNow = was;
  }
}

/** The pane as Chat reads its record (chat/link.ts's Pane: the same record, its parts typed as Chat draws them). */
export const forChat = (p: Pane): ChatPane => p as unknown as ChatPane;
