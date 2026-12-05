// A WINDOW OF THE APP'S OWN FOR ONE THING (DESIGN.md, step 29): what main.ts's openWindow needs settled before it opens
// one for something of a platform's page -- an actor's pane or an app's panel the page took out of its window, or a
// screen tab taken off its bar (29.2) (the compositor's features/layout/windows.ts, through the preload's
// agApp.openWindow): its spec, checked as it came from the page (the page reads it whole again, from the window's
// address: core/model/layout-window.ts); the window's address; and its place on the screen, from where the page said
// its content goes. No Electron here.

/** What a window of its own shows, as the page describes it -- an ITEM of a group's: its group, the item (an actor's
 * channel, an app's "app:<id>"), its task's key, and what else the page says of it (its view, its app, its name...); or
 * a screen TAB: its id in the window it came from, and its layout (the tab and its tasks' records, as JSON). Another kind
 * is one more case here and in `itemSpecOf`. */
export type ItemSpec = (
  | { kind: "item"; group: string; item: string; task: string }
  | { kind: "tab"; tab: string; layout: string }
) &
  Record<string, string>;
export type Bounds = { x: number; y: number; width: number; height: number };

const MAX_FIELD = 2000; // characters a field may have, at most
const MAX_LAYOUT = 200_000; // a tab's layout's (the page's own limit: layout-window.ts's MAX_LAYOUT)
const MAX_FIELDS = 16;
/** The least a window of its own is, in the screen's points: Chat's narrow form still whole in it. */
export const LEAST = { width: 360, height: 280 } as const;

/** `raw` as a window's spec, if it is one: an object of strings alone, none too long (a tab's layout, longer), of kind
 * "item", naming a group, an item and its task, or of kind "tab", naming a tab and holding its layout. Anything else:
 * null (no window). */
export function itemSpecOf(raw: unknown): ItemSpec | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const entries = Object.entries(raw as Record<string, unknown>);
  if (entries.length > MAX_FIELDS) return null;
  const out: Record<string, string> = {};
  for (const [k, v] of entries) {
    if (v === undefined) continue;
    if (typeof v !== "string" || v.length > (k === "layout" ? MAX_LAYOUT : MAX_FIELD)) return null;
    out[k] = v;
  }
  if (out.kind === "tab") return out.tab && out.layout ? (out as ItemSpec) : null;
  if (out.kind !== "item" || !out.group || !out.item || !out.task) return null;
  return out as ItemSpec;
}

/** The address of a window showing `spec`, on the platform at `origin`: its page with the spec in its query. */
export const itemAddress = (origin: string, spec: ItemSpec): string =>
  `${origin}/?${new URLSearchParams({ window: JSON.stringify(spec) })}`;

/** Whether two specs are of the same item, or the same tab: one window for it at a time. */
export const sameItem = (a: ItemSpec, b: ItemSpec): boolean =>
  a.kind === "tab" || b.kind === "tab"
    ? a.kind === b.kind && a.tab === b.tab
    : a.group === b.group && a.item === b.item;

const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const clamp = (v: number, lo: number, hi: number): number => Math.max(lo, Math.min(hi, v));

/** Where a window of its own goes on the screen, and how big its content is: `at` -- where the page said its content goes,
 * {x, y, w, h} in its own pixels, from its viewport's top left -- in the screen's points (`content`: the asking window's
 * content's bounds on the screen; `zoom`: its page's), at least LEAST, and kept whole on `area` (the work area of the
 * display there). */
export function placeOf(at: unknown, content: Bounds, zoom: number, area: Bounds): Bounds {
  const a = (at && typeof at === "object" ? at : {}) as Record<string, unknown>;
  const z = Number.isFinite(zoom) && zoom > 0 ? zoom : 1;
  const width = Math.round(clamp(num(a.w) * z, LEAST.width, Math.max(LEAST.width, area.width)));
  const height = Math.round(clamp(num(a.h) * z, LEAST.height, Math.max(LEAST.height, area.height)));
  const x = Math.round(clamp(content.x + num(a.x) * z, area.x, area.x + Math.max(0, area.width - width)));
  const y = Math.round(clamp(content.y + num(a.y) * z, area.y, area.y + Math.max(0, area.height - height)));
  return { x, y, width, height };
}
