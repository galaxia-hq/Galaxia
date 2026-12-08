// (Step 35) WHAT THIS BROWSER KEPT OF THE LIST BY GROUP, carried over once to the one tree (carry-model.ts says how),
// with the home as it first comes (its `became`, its folders): what is kept in this browser rewritten, the old keys
// dropped. Done once a browser.
import * as prefs from "../page/prefs";
import { carried } from "./carry-model";
import { FOLDERS_OPEN_KEY, foldersOpen } from "./folders";
import type { PageHome } from "./link";
import { FOLD_KEYS, foldOpen } from "./list";
import { BUSY_FOLDED_KEY, RAIL_AT_KEY, railReread } from "./modes";

const DONE_KEY = "ag-platform-list-one-tree";
// what it kept before alone
const COLLAPSED_KEY = "ag-platform-collapsed-gatherers";
const GF_FOLDED_KEY = "ag-platform-gatherer-folders-folded";

const strings = (key: string): string[] => ((prefs.list(key) as unknown[] | null) || []).map(String);

export function carryOver(home: PageHome): void {
  if (prefs.flag(DONE_KEY)) return;
  const now = carried(home as Parameters<typeof carried>[0], {
    foldersOpen: [...foldersOpen],
    folds: { Closed: [...foldOpen.Closed], Saved: [...foldOpen.Saved] },
    busyFolded: strings(BUSY_FOLDED_KEY),
    railAt: (prefs.json(RAIL_AT_KEY) as { at?: { g?: string; f?: number | null } } | null)?.at ?? null,
    collapsed: strings(COLLAPSED_KEY),
    gfFolded: ((prefs.list(GF_FOLDED_KEY) as unknown[] | null) || []).map(Number),
  });
  foldersOpen.clear();
  for (const k of now.foldersOpen) foldersOpen.add(k);
  prefs.keep(FOLDERS_OPEN_KEY, now.foldersOpen);
  for (const name of ["Closed", "Saved"] as const) {
    foldOpen[name].clear();
    for (const k of now.folds[name]) foldOpen[name].add(k);
    prefs.keep(FOLD_KEYS[name], now.folds[name]);
  }
  prefs.keep(BUSY_FOLDED_KEY, now.busyFolded);
  prefs.keep(RAIL_AT_KEY, { at: now.railAt });
  railReread();
  prefs.drop(COLLAPSED_KEY);
  prefs.drop(GF_FOLDED_KEY);
  prefs.setFlag(DONE_KEY, true);
}
