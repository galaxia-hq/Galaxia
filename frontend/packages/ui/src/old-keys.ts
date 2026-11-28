// WHAT THIS BROWSER KEPT UNDER THE PLATFORM'S OLD NAME (DESIGN.md, "The rename"): the page's and the first-party panels'
// keys in localStorage and sessionStorage were "ag-dashboard-<name>" before the platform was named so. Imported first
// by the page's entry and by each such panel's, so it runs before anything reads them: each is moved, once, to
// "ag-platform-<name>" (where that holds nothing yet; else the old one is dropped). Per browser, and only what each
// origin kept: no data of the home's. To remove once the user's browsers have each loaded the page after the rename.

export const OLD = "ag-dashboard-";
export const NEW = "ag-platform-";

/** `store`'s keys under OLD moved to NEW, the old ones dropped -> the new keys that took a value. */
export function moveOldKeys(store: Storage): string[] {
  const old: string[] = [];
  for (let i = 0; i < store.length; i++) {
    const k = store.key(i);
    if (k !== null && k.startsWith(OLD)) old.push(k);
  }
  const moved: string[] = [];
  for (const k of old) {
    const to = NEW + k.slice(OLD.length);
    const value = store.getItem(k);
    if (value !== null && store.getItem(to) === null) {
      store.setItem(to, value);
      moved.push(to);
    }
    store.removeItem(k);
  }
  return moved;
}

for (const store of ["localStorage", "sessionStorage"] as const) {
  try {
    moveOldKeys(window[store]);
  } catch {
    // storage off, or full: left for the next load (prefs.ts's pages go on as if nothing were kept)
  }
}
