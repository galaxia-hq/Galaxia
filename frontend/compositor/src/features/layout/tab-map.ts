// A SCREEN TAB'S MAP, before its name in the tabs' bar (tabs.ts): a small picture of the tab's panels as they are laid
// out, each a box of its own -- an actor's tinted in its avatar's hue, its face in it if it has room; an app's grey, its
// mark in it -- so a tab reads as a screen of panels, never as a web page's tab (a Browser's tabs have a page's icon).
// The tab shown's map is taken from where its panels are each time they are placed (snapshot), and kept with the tab: a
// tab not shown shows the one it was left with -- or, its tasks changed since (one taken out, one put in) or none kept,
// one box for each task, side by side (cellsFor). Each task's state is marked on its lead's box (its first actor's).
import type { Cell } from "../../core/model/layout";
import type { Rect } from "../../core/model/tree";

export type { Cell };

/** What a panel's box shows (the page says): an app's (grey, its mark) or an actor's (its hue, its face); none: grey. */
export interface CellLook {
  app?: boolean;
  hue?: string | null;
  src?: string | null;
}
/** A box as the bar draws it: where it is, what it shows, and (its task's lead's) its task's state and words. */
export interface Drawn {
  x: number;
  y: number;
  w: number;
  h: number;
  app: boolean;
  hue: string | null;
  src: string | null;
  mark: string;
  title: string;
}

// the map's inside (place.css's .lay-map, less its frame and a hair all round), in px
const IN_W = 36,
  IN_H = 20;
export const FACE = 14, // a face at most, in a box
  FACE_LEAST = 7; // a box with less room shows its hue alone
const r3 = (n: number): number => Math.round(n * 1000) / 1000;

/** The tab shown's map: its panels (`items`, by their ids in the tree) where they are placed (`rects`), as shares of the
 * box round them all. */
export function snapshot(
  rects: Map<string, Rect>,
  items: Map<string, { key: string | null; item: string }> | undefined,
): Cell[] {
  const placed = [...(items || [])].flatMap(([id, it]) => {
    const r = rects.get(id);
    return r && r.w > 0 && r.h > 0 ? [{ it, r }] : [];
  });
  if (!placed.length) return [];
  const x0 = Math.min(...placed.map((p) => p.r.x)),
    y0 = Math.min(...placed.map((p) => p.r.y));
  const w = Math.max(...placed.map((p) => p.r.x + p.r.w)) - x0 || 1,
    h = Math.max(...placed.map((p) => p.r.y + p.r.h)) - y0 || 1;
  return placed.map(({ it, r }) => ({
    item: it.item,
    key: it.key ?? "",
    x: r3((r.x - x0) / w),
    y: r3((r.y - y0) / h),
    w: r3(r.w / w),
    h: r3(r.h / h),
  }));
}

/** A tab's map now: the one kept (`kept`), its tasks' keys as they are now (`canon`), if it holds just the tab's tasks
 * (`tasks`) -- else one box for each task, side by side, its lead's (`lead`: its item). */
export function cellsFor(
  kept: Cell[] | undefined,
  tasks: string[],
  canon: (key: string) => string | null,
  lead: (task: string) => string,
): Cell[] {
  const now = (kept || []).map((c) => (c.key ? { ...c, key: canon(c.key) ?? "\u0000gone" } : c));
  const keys = new Set(now.filter((c) => c.key).map((c) => c.key));
  if (now.length && keys.size === tasks.length && tasks.every((k) => keys.has(k))) return now;
  const w = 1 / Math.max(1, tasks.length);
  return tasks.map((k, i) => ({ item: lead(k), key: k, x: r3(i * w), y: 0, w: r3(w), h: 1 }));
}

/** The boxes as the bar draws them: each its look (`look`), and its task's state (`said`) on its lead's box -- the task's
 * first actor's, top left first, else its first box. */
export function drawnCells(
  cells: Cell[],
  look: (key: string, item: string) => CellLook | null,
  said: (key: string) => { mark: string; title: string },
): Drawn[] {
  const looks = cells.map((c) => look(c.key, c.item) || {});
  const order = cells.map((_, i) => i).sort((a, b) => cells[a].y - cells[b].y || cells[a].x - cells[b].x);
  const lead = new Map<string, number>();
  for (const i of order) if (cells[i].key && !lead.has(cells[i].key) && !looks[i].app) lead.set(cells[i].key, i);
  for (const i of order) if (cells[i].key && !lead.has(cells[i].key)) lead.set(cells[i].key, i);
  return cells.map((c, i) => {
    const s = lead.get(c.key) === i ? said(c.key) : { mark: "", title: "" };
    return {
      x: c.x,
      y: c.y,
      w: c.w,
      h: c.h,
      app: !!looks[i].app,
      hue: looks[i].hue || null,
      src: looks[i].src || null,
      mark: s.mark,
      title: s.title,
    };
  });
}

/** A box's corners in the map, in whole px (its inside's): as the bar draws it (TabBar.tsx's TabMap). */
export function corners(c: { x: number; y: number; w: number; h: number }): number[] {
  return [c.x * IN_W, c.y * IN_H, (c.x + c.w) * IN_W, (c.y + c.h) * IN_H].map(Math.round);
}
/** Whether two maps look the same: the same panels, each box on the same pixels. */
export function sameMap(a: Cell[], b: Cell[]): boolean {
  const look = (m: Cell[]): string => JSON.stringify(m.map((c) => [c.item, c.key, ...corners(c)]));
  return look(a) === look(b);
}
