// What Manage groups shows besides the home: whether it is open, what the user folded (kept in this browser), the new
// folder being named, and the question a change of groups asks first -- one store (zustand), Manage.tsx drawing from
// it and the home (CTX), drawn again as either changes.
import { create } from "zustand";
import { host } from "./host";

/** A move's question, as it stands: its label, whether its change is under way; its title and lines, the actors that
 * move by name, a note (working it out, under way, refused), and its button -- none until it is worked out. */
export interface MoveAsk {
  label: string;
  busy: boolean;
  title: string;
  lines: string[];
  names: { shown: string[]; more: number } | null;
  note: string;
  go: (() => void) | null;
  goLabel: string;
}
/** A name typed in place: a new group's (`g` null), or -- `rename` -- that group's new title. (`parent`: unread since
 * step 35, Manage groups no longer making folders.) */
export interface Naming {
  g: string | null;
  parent: number | null;
  value: string;
  n: number;
  rename?: string | null;
}
interface State {
  open: boolean;
  folded: ReadonlySet<string>;
  naming: Naming | null;
  move: MoveAsk | null;
  /** one more each time the home changes: what is drawn from it drawn again */
  home: number;
}

/** What Manage groups has folded: "g:<group>", "f:<group>:<folder id>", "alone" (those on their own at the top). */
export const FOLDED_KEY = "ag-platform-manage-groups-folded";

export const useGroups = create<State>(() => ({ open: false, folded: new Set(), naming: null, move: null, home: 0 }));
const set = (s: Partial<State>) => useGroups.setState(s);
const now = () => useGroups.getState();

/** What the user folded, read once Groups has its host (in this browser's storage). */
export function readFolded(): void {
  set({
    folded: new Set(((host().kept.list(FOLDED_KEY) as string[] | null) || []).filter((k) => typeof k === "string")),
  });
}
/** `key` folded or opened (`open`; flipped, left out), and kept so. */
export function toggle(key: string, open?: boolean): void {
  const was = now().folded,
    fold = open === undefined ? !was.has(key) : !open;
  if (fold === was.has(key)) return;
  const folded = new Set(was);
  if (fold) folded.add(key);
  else folded.delete(key);
  host().kept.keep(FOLDED_KEY, [...folded]);
  set({ folded });
}

export const isOpen = (): boolean => now().open;
export function setOpen(open: boolean): void {
  if (open === now().open) return;
  set(open ? { open } : { open, naming: null, move: now().move?.busy ? now().move : null });
}
/** The home changed: what is drawn from it drawn again. */
export const homeChanged = (): void => set({ home: now().home + 1 });

// ---- a new folder named in place
let namings = 0;
export function startNaming(g: string | null, parent: number | null, key: string | null): void {
  if (key) toggle(key, true);
  set({ naming: { g, parent, value: "", n: ++namings } });
}
/** Group `name`'s title typed in its row's box, `title` in it to begin with. */
export function startRenaming(name: string, title: string): void {
  set({ naming: { g: name, parent: null, value: title, n: ++namings, rename: name } });
}
export const naming = (): Naming | null => now().naming;
export function typed(value: string): void {
  const n = now().naming;
  if (n) set({ naming: { ...n, value } });
}
/** The box left: what it named, taken out of the store. */
export function namingTaken(): Naming | null {
  const n = now().naming;
  if (n) set({ naming: null });
  return n;
}

// ---- the question a move asks first
/** It opened, labelled `label`: nothing in it yet. */
export function askOpen(label: string): void {
  set({ move: { label, busy: false, title: "", lines: [], names: null, note: "", go: null, goLabel: "" } });
}
/** What it shows, as it stands now (open still: a question closed meanwhile is not opened again). */
export function askDraw(shown: Partial<Omit<MoveAsk, "label" | "busy">> & { title: string }): void {
  const m = now().move;
  if (!m) return;
  set({
    move: { ...m, lines: [], names: null, note: "", go: null, goLabel: "", ...shown },
  });
}
export function askBusy(busy: boolean): void {
  const m = now().move;
  if (m) set({ move: { ...m, busy } });
}
/** Closed -- not while its change is under way, unless `done`. */
export function askClose(done = false): void {
  const m = now().move;
  if (m && (!m.busy || done)) set({ move: null });
}
export const asking = (): MoveAsk | null => now().move;
