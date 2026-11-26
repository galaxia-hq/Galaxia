// WHAT THE PAGE SHOWS, as the system tier's layout.watch tells an app of Galaxia's own (the Sidebar's marks of what is
// open, Notifications' "in front of the reader"): the screen's tabs, each with the tasks laid out in it and the one
// shown `here`; the actors' panes and the apps' panels in sight, the one in focus; and whether the page is in sight and
// in focus. Read from the layout's store (shadow.ts) and the panes as they are; followed by the store's changes and the
// page's own focus and sight, told once a go, and only where what it says changed.
import { key, parse as parseKey } from "../../core/model/keys";
import { panes } from "../../core/page/state";
import * as M from "./model";
import { focusedActor, openActors } from "./open";
import { shadow } from "./shadow";

/** An item of the home as the page keys it: its group, and the actor's channel, "app:<id>" or a task's "t<n>". */
export interface Item {
  group: string;
  item: string;
}
export interface Shown {
  tabs: { id: string; title: string; here: boolean; items: Item[] }[];
  shown: (Item & { focus: boolean })[];
  front: boolean;
}

const itemOf = (k: string): Item => {
  const { group, id } = parseKey(k);
  return { group, item: id };
};

/** What the page shows now. */
export function shown(): Shown {
  const l = shadow.now();
  const focused = l.focus ?? (focusedActor() ? key(...(focusedActor() as [string, string])) : null);
  const inSight: (Item & { focus: boolean })[] = [];
  const seen = new Set<string>();
  const add = (k: string) => {
    if (seen.has(k)) return;
    seen.add(k);
    inSight.push({ ...itemOf(k), focus: k === focused });
  };
  for (const [g, c] of openActors()) add(key(g, c));
  for (const p of panes.apps) if (!p.held) add(key(p.instance.gatherer || p.g, `app:${p.instance.id}`));
  return {
    tabs: l.tabs.map((t: M.Tab) => ({
      id: t.id,
      title: t.name || "",
      here: t.id === l.current,
      items: t.tasks.map(itemOf),
    })),
    shown: inSight,
    front: document.visibilityState === "visible" && document.hasFocus(),
  };
}

/** fn() each time what the page shows may have changed: the layout changed, the page came in sight or into focus, or
 * left -> what stops it. */
export function onShown(fn: () => void): () => void {
  const stop = shadow.follow(fn);
  const events = ["focus", "blur"] as const;
  for (const e of events) window.addEventListener(e, fn);
  document.addEventListener("visibilitychange", fn);
  return () => {
    stop();
    for (const e of events) window.removeEventListener(e, fn);
    document.removeEventListener("visibilitychange", fn);
  };
}
