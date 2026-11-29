// The layout's rules for THE PANES and THE APPS' PANELS (core/model/layout.ts's Layout: `panes`, `apps`): the panes beside
// the page's own wanted, each with an id of this page's, its view and width; the apps' panels wanted above them. Pure,
// as the rest of the model (which re-exports these).
import type { AppKept, Layout, PaneKept, PanesKept } from "./layout";

/** The page's panes, and the apps' panels above them, as it shows them now (none: none beside its own pane; none). */
export const keptPanes = (l: Layout, panes: PanesKept | null): Layout => {
  const out = { ...l };
  if (panes) out.panes = panes;
  else delete out.panes;
  return out;
};
export const keptApps = (l: Layout, apps: AppKept[] | null): Layout => {
  const out = { ...l };
  if (apps && apps.length) out.apps = apps;
  else delete out.apps;
  return out;
};
const panesOf = (l: Layout): PanesKept => l.panes ?? { here: null, others: [] };
const samePane = (o: PaneKept, g: string, c: string) => o.g === g && o.c === c;
let panesMade = 0;
/** A new pane's id, this page's. */
export const newPaneId = (): string => `p${(panesMade++).toString(36)}`;
/** Pane `o` with an id of this page's (one read as kept, or newly wanted, has none). */
export const withId = (o: PaneKept): PaneKept => (o.id ? o : { ...o, id: newPaneId() });
/** The panes beside as this page has them: each with an id. */
export function paneIds(l: Layout): Layout {
  const p = l.panes;
  return p && p.others.some((o) => !o.id) ? { ...l, panes: { ...p, others: p.others.map(withId) } } : l;
}
/** The panes beside as this browser keeps them: their ids (this page's) left out. */
export function panesToKeep(p: PanesKept): PanesKept {
  return {
    ...p,
    others: p.others.map((o) => {
      const kept = { ...o };
      delete kept.id;
      return kept;
    }),
  };
}
/** An actor's pane wanted beside the page's own, at place `at` among the others (if it is not one of them already). */
export function wantPane(l: Layout, pane: PaneKept, at: number): Layout {
  const p = panesOf(l);
  if (p.others.some((o) => samePane(o, pane.g, pane.c))) return l;
  const others = [...p.others];
  others.splice(Math.max(0, Math.min(at, others.length)), 0, withId(pane));
  return { ...l, panes: { ...p, others } };
}
/** The panes beside wanted now, in order: each as it was where it was wanted already (its id, its width), else new. */
export function setPanes(l: Layout, want: PaneKept[]): Layout {
  const p = panesOf(l);
  const others = want.map((o) => {
    const was = p.others.find((x) => samePane(x, o.g, o.c));
    return withId({ ...(was || {}), ...o, size: was?.size || o.size || 1 });
  });
  return { ...l, panes: { ...p, others } };
}
/** Pane `id`'s view, or width, as it is now. */
export function paneSet(l: Layout, id: string, set: { view?: string; size?: number }): Layout {
  const p = panesOf(l);
  if (!p.others.some((o) => o.id === id)) return l;
  return { ...l, panes: { ...p, others: p.others.map((o) => (o.id === id ? { ...o, ...set } : o)) } };
}
/** The panes beside for which `drop` says so no longer wanted. */
export function unwantPanes(l: Layout, drop: (o: PaneKept) => boolean): Layout {
  const p = panesOf(l);
  return p.others.some(drop) ? { ...l, panes: { ...p, others: p.others.filter((o) => !drop(o)) } } : l;
}
/** The pane of actor `c` of `g` showing actor `to` in its place (as wide). */
export function retargetPane(l: Layout, g: string, c: string, to: { g: string; c: string; view?: string }): Layout {
  const p = panesOf(l);
  if (!p.others.some((o) => samePane(o, g, c))) return l;
  return { ...l, panes: { ...p, others: p.others.map((o) => (samePane(o, g, c) ? { ...o, ...to } : o)) } };
}
/** The page's own pane (its actor, its width) and the pane in focus, as the page has them (each pane beside's view and
 * width: its entry's here already). */
export function panesNoted(l: Layout, here: [string, string] | null, size: number, focus: number): Layout {
  return { ...l, panes: { ...panesOf(l), here, size, focus } };
}

/** App panel `app` wanted above the panes (last, if it is not already; its size kept, if given). */
export function wantApp(l: Layout, app: AppKept): Layout {
  const apps = l.apps || [];
  const at = apps.findIndex((a) => a.instance === app.instance);
  if (at < 0) return { ...l, apps: [...apps, app] };
  if (app.size === undefined || apps[at].size === app.size) return l;
  return { ...l, apps: apps.map((a, i) => (i === at ? { ...a, size: app.size } : a)) };
}
/** The app panels for which `drop` says so no longer wanted. */
export function unwantApps(l: Layout, drop: (a: AppKept) => boolean): Layout {
  const apps = (l.apps || []).filter((a) => !drop(a));
  return keptApps(l, apps);
}
/** App panel `instance` the one of `app` now (the same instance in another group, or the group's own one). */
export const swapApp = (l: Layout, instance: string, app: AppKept): Layout =>
  (l.apps || []).some((a) => a.instance === instance)
    ? { ...l, apps: (l.apps || []).map((a) => (a.instance === instance ? { ...app, size: a.size } : a)) }
    : l;
