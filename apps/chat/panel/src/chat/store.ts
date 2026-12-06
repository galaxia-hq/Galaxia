// The Chat view's own state, kept across the page's draws and across views: which latest replies a click folded, which
// turns show all their earlier messages, the turns before the latest a click showed or folded against the setting, and
// "Collapse all" or "Expand all" pressed last; the first turn drawn, and the turn last brought into view; the turn whose
// files show in the panel at the left, the file picked, and the folders folded in the files' tree. Each actor's its own
// (`foldsOf`: every pane on the page shows its own actor's Chat): they start over when the pane's files feed does
// (`files`, made anew each time the pane is given the actor), as they did when they were kept in it. A change here
// draws that actor's Chat again (ChatMain.tsx reads it), nothing else of the page.
import { create, createStore, useStore, type StoreApi } from "zustand";

/** The latest turns drawn at first; and how many more each pull up past the top draws. */
export const TURNS_SHOWN = 5,
  TURNS_MORE = 5;

export interface Folds {
  /** the latest replies folded by a click, by their ids */
  closed: ReadonlySet<string>;
  /** the turns whose earlier messages are shown otherwise than `all` has them: all shown, or (expanded) folded again */
  opened: ReadonlySet<number>;
  /** the turns before the latest a click showed (true) or folded */
  flips: ReadonlyMap<number, boolean>;
  /** "Collapse all" or "Expand all" pressed last: every turn as it says, but those a click changed since; null, as the
   * setting "Chat's earlier turns" has them */
  all: "collapsed" | "expanded" | null;
  /** the turn whose files show in the panel at the left (a click on its message); null: no panel */
  filesAt: number | null;
  /** the first turn drawn: the latest few at first; then where the reader pulled it to, or the turn they picked */
  first: number | null;
  /** the file picked in a turn's files, shown beside the conversation, by the turn and its path; the folders folded in
   * the trees */
  sel: { n: number; path: string } | null;
  dirs: ReadonlySet<string>;
}

interface TurnsState extends Folds {
  /** the page's files feed the folds are of */
  files: object | null;
  /** the turn last brought into view (shownOf): once each time one is shown, the latest or one picked */
  shown: string | null;
  /** the folds of this files feed: started over for another (-> whether they were) */
  forFiles: (files: object) => boolean;
  /** a latest reply folded or opened by a click */
  fold: (id: string, open: boolean) => void;
  /** a turn's earlier messages all shown, or folded behind its + again */
  toggleOpened: (n: number) => void;
  /** a turn before the latest shown whole or folded by a click: kept so, until a click puts it back as the setting has it */
  flip: (n: number, whole: boolean, atFirst: boolean) => void;
  /** a turn shown whole, as a click on it would -- and, `all`, all its earlier messages too: something in it gone to
   * (pull.ts's showTurn) */
  showWhole: (n: number, all?: boolean) => void;
  /** the setting picked again: every turn as it has them */
  clearFlips: () => void;
  /** every turn before the latest folded to its message, each turn's earlier messages behind its +, the files under the
   * messages folded away; or every turn shown whole, all its messages */
  collapseAll: () => void;
  expandAll: () => void;
  /** a turn's files shown in the panel at the left, or the panel closed (`show`: which; else the other way) */
  showFiles: (n: number, show?: boolean) => void;
  setFirst: (first: number) => void;
  setShown: (at: string | null) => void;
  /** a file of turn `n`'s picked, or none */
  pick: (sel: { n: number; path: string } | null) => void;
  /** a folder of the tree folded, or opened again */
  foldDir: (path: string) => void;
}

const fresh = (): Folds => ({
  closed: new Set(),
  opened: new Set(),
  flips: new Map(),
  all: null,
  filesAt: null,
  first: null,
  sel: null,
  dirs: new Set(),
});

const makeFolds = () =>
  createStore<TurnsState>()((set, get) => ({
    ...fresh(),
    files: null,
    shown: null,
    forFiles: (files) => {
      if (get().files === files) return false;
      set({ ...fresh(), files });
      return true;
    },
    fold: (id, open) =>
      set((st) => {
        const closed = new Set(st.closed);
        if (open) closed.delete(id);
        else closed.add(id);
        return { closed };
      }),
    toggleOpened: (n) =>
      set((st) => {
        const opened = new Set(st.opened);
        if (opened.has(n)) opened.delete(n);
        else opened.add(n);
        return { opened };
      }),
    flip: (n, whole, atFirst) =>
      set((st) => {
        const flips = new Map(st.flips);
        if (!whole === atFirst) flips.delete(n);
        else flips.set(n, !whole);
        return { flips };
      }),
    showWhole: (n, all = false) =>
      set((st) => {
        const flips = new Map(st.flips).set(n, true);
        if (!all) return { flips };
        const opened = new Set(st.opened);
        if (st.all === "expanded") opened.delete(n);
        else opened.add(n);
        return { flips, opened };
      }),
    clearFlips: () => set({ flips: new Map(), all: null }),
    collapseAll: () => set({ all: "collapsed", flips: new Map(), opened: new Set(), filesAt: null, closed: new Set() }),
    expandAll: () => set({ all: "expanded", flips: new Map(), opened: new Set(), closed: new Set() }),
    showFiles: (n, show) =>
      set((st) => {
        const filesAt = (show ?? st.filesAt !== n) ? n : st.filesAt === n ? null : st.filesAt;
        // a file of a turn whose files close: closed with them
        return { filesAt, ...(st.sel && st.sel.n === n && filesAt !== n ? { sel: null } : {}) };
      }),
    setFirst: (first) => set({ first }),
    setShown: (shown) => set({ shown }),
    pick: (sel) => set({ sel }),
    foldDir: (path) =>
      set((st) => {
        const dirs = new Set(st.dirs);
        if (dirs.has(path)) dirs.delete(path);
        else dirs.add(path);
        return { dirs };
      }),
  }));

/** The turn shown, as `shown` has it: one picked, by its number; the latest (`picked` null), as the latest whichever it is
 * -- a turn come after it is not one shown, to bring into view: the conversation follows its end where the reader has
 * it there (follow.ts), and stays where they have it else. */
export const shownOf = (key: string, picked: number | null): string => `${key}:${picked ?? "latest"}`;

const folds = new Map<string, StoreApi<TurnsState>>();
/** Actor `key`'s Chat state (made the first time it is asked for). */
export function foldsOf(key: string): StoreApi<TurnsState> {
  let s = folds.get(key);
  if (!s) folds.set(key, (s = makeFolds()));
  return s;
}
/** Actor `key`'s Chat state, drawn again as it changes. */
export const useFoldsOf = (key: string): TurnsState => useStore(foldsOf(key));
/** The setting "Chat's earlier turns" picked again: every actor's turns as it has them. */
export function clearFlips(): void {
  for (const s of folds.values()) s.getState().clearFlips();
}

/** The actors whose frames are on the page now (mount.tsx): each pane's that shows Chat. One kept drawn off the page
 * stays as it was until shown again. */
export const useOnPage = create<{ keys: ReadonlySet<string> }>()(() => ({ keys: new Set<string>() }));
export const onPage = (key: string): boolean => useOnPage.getState().keys.has(key);

/** When this page first drew each turn opening (Pending.tsx's `seeing`), by the actor and its send: it grows in from then,
 * and the turn stored in its place goes on growing from there. */
export const turnsSeen = new Map<string, number>();
