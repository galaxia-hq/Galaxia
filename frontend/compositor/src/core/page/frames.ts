// THE FRAME HOST'S RECORDS: each panel's parts and frame -- nodes, which the layout's store never holds (it says what each
// shows: core/store/layout.ts) -- kept by its key: the page's own pane's (index.html's parts), each pane beside it by its
// id, each app's panel by its instance's id; read in the store's order (the panes beside as its layout wants them, the
// apps' panels as they were opened). The elements themselves are the frame host's (core/ui/FrameHost.tsx: made by React
// in their place, in the order made, never moved); the records hold them as their owners made them. A record's actor,
// view and width -- an app's panel's group, width, held out of sight, the tab it is kept for -- are the store's, read
// and set through it: the record is where the page reaches them from what it draws.
import * as M from "../model/layout";
import { layout, layoutState, setLayoutState, update, type AppOpen } from "../store/layout";
import type { AppPane, Pane, PaneParts } from "./types";

const otherRecords: Pane[] = []; // the panes beside made, in the page's order (their nodes')
const heldRecords: Pane[] = []; // the panes beside held out of sight (the store's heldPanes)
const appRecords = new Map<string, AppPane>();
let herePane: Pane | null = null;

/** The panes' and panels' records: the page's own pane (none before the layout starts), the panes beside it made (in
 * their nodes' order: as the store's layout wants them, once it is rendered) and the apps' panels open (held ones too,
 * in the store's order). */
export const frames = {
  get here(): Pane {
    return herePane as Pane;
  },
  get others(): readonly Pane[] {
    return otherRecords;
  },
  /** the panes beside held out of sight for a tab not shown (none of `others`) */
  get held(): readonly Pane[] {
    return heldRecords;
  },
  get apps(): readonly AppPane[] {
    const out: AppPane[] = [];
    for (const a of layoutState().apps) {
      const p = appRecords.get(a.id);
      if (p) out.push(p);
    }
    return out;
  },
};

const drawnNone = () => ({ main: null, who: null });
/** What an app's panel's record reads of the store -- its group, width, held out of sight, the tab it is kept for -- by
 * its key there. */
type Opened = Pick<AppOpen, "g" | "size" | "held" | "kept"> & { readonly key: string };

/** The page's own pane's record, of its parts (index.html's): its actor the store's selection, its view the page's
 * choice, its width the store's. */
export function hereFrame(parts: PaneParts): Pane {
  const p = Object.assign(parts, { id: "here", here: true, drawn: drawnNone() }) as Pane;
  Object.defineProperties(p, {
    g: { get: () => layoutState().selected?.[0] ?? null, enumerable: true },
    c: { get: () => layoutState().selected?.[1] ?? null, enumerable: true },
    view: {
      get: () => layoutState().hereView,
      set: (v: string) => setLayoutState({ hereView: v || "files" }),
      enumerable: true,
    },
    size: {
      get: () => layoutState().hereSize,
      set: (v: number) => setLayoutState({ hereSize: v }),
      enumerable: true,
    },
  });
  herePane = p;
  return p;
}

/** A pane beside's record, of its parts, put at place `at` among those made: its actor, view and width its entry's in
 * the store's layout (by `id`) -- as that entry last was, once it is no longer wanted (the record dropped next). */
export function paneFrame(id: string, parts: PaneParts, at: number): Pane {
  let last: M.PaneKept = { id, g: "", c: "" };
  const entry = (): M.PaneKept => {
    const e = layout().panes?.others.find((o) => o.id === id) || layoutState().heldPanes.find((o) => o.id === id);
    if (e) last = e;
    return last;
  };
  const p = Object.assign(parts, { id, here: false, drawn: drawnNone() }) as Pane;
  Object.defineProperties(p, {
    g: { get: () => entry().g, enumerable: true },
    c: { get: () => entry().c, enumerable: true },
    view: {
      get: () => entry().view || "files",
      set: (v: string) => {
        last = { ...entry(), view: v || undefined };
        update(M.paneSet, id, { view: v || undefined });
      },
      enumerable: true,
    },
    size: {
      get: () => Number(entry().size) || 1,
      set: (v: number) => {
        last = { ...entry(), size: v };
        update(M.paneSet, id, { size: v });
      },
      enumerable: true,
    },
  });
  otherRecords.splice(Math.max(0, Math.min(at, otherRecords.length)), 0, p);
  return p;
}
/** A pane beside's record gone (its parts and frame with it, the caller's), whether shown or held. */
export function paneGone(p: Pane): void {
  for (const list of [otherRecords, heldRecords]) {
    const i = list.indexOf(p);
    if (i >= 0) list.splice(i, 1);
  }
}
/** A pane beside held out of sight for tab `kept` (none of the panes beside till it is shown again): its record, its
 * entry the store's held panes'. */
export function paneHeld(p: Pane, kept: string): void {
  const i = otherRecords.indexOf(p);
  if (i < 0) return;
  const held = { id: p.id, g: p.g as string, c: p.c as string, view: p.view, size: p.size, kept };
  otherRecords.splice(i, 1);
  heldRecords.push(p);
  setLayoutState({ heldPanes: [...layoutState().heldPanes.filter((o) => o.id !== p.id), held] });
}
/** A pane held out of sight put back at place `at` among the panes beside (its entry the layout's again). */
export function paneBack(p: Pane, at: number): void {
  const i = heldRecords.indexOf(p);
  if (i < 0) return;
  heldRecords.splice(i, 1);
  otherRecords.splice(Math.max(0, Math.min(at, otherRecords.length)), 0, p);
  setLayoutState({ heldPanes: layoutState().heldPanes.filter((o) => o.id !== p.id) });
}
/** A held pane's entry gone from the store (its record dropped). */
export function heldGone(id: string): void {
  setLayoutState({ heldPanes: layoutState().heldPanes.filter((o) => o.id !== id) });
}

let appsMade = 0;
/** An app's panel's record, `rec` (its app, its instance, its panel's parts and frame, made next), keyed `key` (its
 * instance's id and a count: the same instance shown anew, in another group, is another record) -- its group, width,
 * held and the tab it is kept for the store's once it is open (`appOpened`), `open`'s till then. */
export function appFrame<T extends object>(rec: T, instance: string, open: Omit<AppOpen, "id" | "kept">): T & Opened {
  const id = `${instance}#${(appsMade++).toString(36)}`;
  let last: AppOpen = { id, kept: null, ...open };
  const entry = (): AppOpen => {
    const e = layoutState().apps.find((a) => a.id === id);
    if (e) last = e;
    return last;
  };
  const set = (s: Partial<AppOpen>) => {
    last = { ...entry(), ...s };
    setLayoutState({ apps: layoutState().apps.map((a) => (a.id === id ? { ...a, ...s } : a)) });
  };
  const p = rec as T & Opened;
  Object.defineProperties(p, {
    key: { value: id, enumerable: true },
    g: { get: () => entry().g, enumerable: true },
    size: { get: () => entry().size, set: (v: number) => set({ size: v }), enumerable: true },
    held: { get: () => entry().held, set: (v: boolean) => set({ held: v }), enumerable: true },
    kept: { get: () => entry().kept, set: (v: string | null) => set({ kept: v ?? null }), enumerable: true },
  });
  return p;
}
/** App panel `p` (appFrame's) open from now, at place `at` among the panels (none: last). */
export function appOpened(p: Opened, at = -1): void {
  const apps = layoutState().apps.filter((a) => a.id !== p.key);
  apps.splice(at < 0 ? apps.length : Math.min(at, apps.length), 0, {
    id: p.key,
    app: (p as unknown as { app: { name: string } }).app.name,
    g: p.g,
    size: p.size,
    held: p.held,
    kept: p.kept,
  });
  setLayoutState({ apps });
  appRecords.set(p.key, p as unknown as AppPane);
}
/** App panel `p`'s record gone: no longer open (its frame with it, the caller's). */
export function appGone(p: { key: string }): void {
  appRecords.delete(p.key);
  setLayoutState({ apps: layoutState().apps.filter((a) => a.id !== p.key) });
}
/** Back to a page not started (the unit tests'). */
export function resetFrames(): void {
  otherRecords.length = 0;
  heldRecords.length = 0;
  appRecords.clear();
  herePane = null;
}
