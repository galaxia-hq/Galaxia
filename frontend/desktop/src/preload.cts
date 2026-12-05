// In the app's platform page (frontend/desktop/DESIGN.md, "A tab in its pane"): tells the page it is in the app, and takes from
// the page where each native page goes -- the page works it out from what its apps' panels report (the panel
// kit's ui.nativePlace: frontend/compositor/src/features/apps/native.ts), each frame: where the panel's element is in the window, the page it
// asks shown there, whether something covers it, and whose it is (its app) -- so the app keeps that page over it, or,
// while something is over it (a native page would hide it), a still picture of the page in its place ("ag:still"),
// handed back to the page for the panel to draw. The panel says once it is drawn ("ag:still-drawn"), so the page is
// hidden only with its picture in its place.
//
// It also lets the page ask the spellchecker of the user's system (the one drawing the red underline under a word in a
// text box) about a word: whether it is misspelled, and its fixes (the panel kit's ui.spellingCheck, for apps' panels: a word
// clicked in a Notes line), and add one to the user's dictionary.
//
// It opens an item of the page -- an actor's pane, an app's panel, a screen tab (29.2) -- in a window of the app's own
// (step 29: main.ts's openWindow; the page's features/layout/windows.ts says what, and where its content goes), and
// closes the window it is in once its item is closed there; and, while one is dragged, has a snapshot of it follow the
// pointer out of the window (29.2: drag-out.ts).
//
// And it hands the page the app menu's tab keys (New Tab, Close Tab: keys.ts's appMenu), for its screen tabs; the
// user's presses on a native page, for it to close what floats over it (a menu, Settings), as a press on it would; and
// the releases of the mouse's button over one, for a drag of the page's own let go there to end.
import { contextBridge, ipcRenderer, webFrame } from "electron";

type Stage = { x: number; y: number; w: number; h: number; target: string; covered: boolean; app?: string; key?: string };
type Still = { target: string; url: string | null };

const stills = new Set<(still: Still) => void>();
ipcRenderer.on("ag:still", (_event, still: Still) => {
  for (const cb of stills) {
    try {
      cb(still);
    } catch {
      // (the page's own trouble)
    }
  }
});

// The app menu's tab keys (main.ts: New Tab, Close Tab), for the page to do on its screen tabs (07-new-tab.js's tabKey)
const tabKeys = new Set<(key: string) => void>();
ipcRenderer.on("ag:key", (_event, key: unknown) => {
  for (const cb of tabKeys) {
    try {
      cb(String(key));
    } catch {
      // (the page's own trouble)
    }
  }
});

// The user's press on a native page (browsers.ts's onPress), which the page never hears: for it to close what floats
// over it (07-panes.js's pressedAway)
const presses = new Set<() => void>();
ipcRenderer.on("ag:pressed", () => {
  for (const cb of presses) {
    try {
      cb();
    } catch {
      // (the page's own trouble)
    }
  }
});

// The mouse's button let go over a native page (browsers.ts's onRelease), which the page never hears: a drag of its
// own pressed on it and let go there ends (core/page/press-drag.ts)
const releases = new Set<() => void>();
ipcRenderer.on("ag:released", () => {
  for (const cb of releases) {
    try {
      cb();
    } catch {
      // (the page's own trouble)
    }
  }
});

const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const WORD_MAX = 100; // characters: longer is no word
const FIXES = 8; // the spellchecker's guesses given, at most
const aWord = (v: unknown) => (typeof v === "string" ? v.trim() : "");

contextBridge.exposeInMainWorld("agApp", {
  native: true,
  focusPlatform: () => ipcRenderer.send("ag:focus"), // the keys back to the platform from a native page
  raise: () => ipcRenderer.send("ag:raise"), // the window brought to the front (a notification of the page's clicked)
  place: (stages: unknown) => {
    const list: Stage[] = (Array.isArray(stages) ? stages : []).filter((s) => s && typeof s === "object").map((s) => ({
      x: num(s.x), y: num(s.y), w: num(s.w), h: num(s.h), target: String(s.target || ""), covered: !!s.covered,
      ...(typeof s.app === "string" ? { app: s.app } : {}), ...(typeof s.key === "string" ? { key: s.key } : {}),
    }));
    ipcRenderer.send("ag:stages", list);
  },
  onStill: (cb: (still: Still) => void) => {
    if (typeof cb === "function") stills.add(cb);
  },
  stillDrawn: (target: unknown) => ipcRenderer.send("ag:still-drawn", String(target || "")),
  spelling: (word: unknown) => {
    const w = aWord(word);
    if (!w || w.length > WORD_MAX || /\s/.test(w)) return null;
    const misspelled = webFrame.isWordMisspelled(w);
    return { misspelled, suggestions: misspelled ? webFrame.getWordSuggestions(w).slice(0, FIXES) : [] };
  },
  learn: (word: unknown) => ipcRenderer.send("ag:learn", aWord(word)),
  // (step 29) an item in a window of its own -> whether one shows it now; this window closed (an item's own)
  openWindow: (spec: unknown, at: unknown): Promise<boolean> =>
    ipcRenderer.invoke("ag:open-window", { spec, at }).then((ok) => ok === true, () => false),
  closeWindow: () => ipcRenderer.send("ag:close-window"),
  // (29.2) something dragged that may end in a window of its own: its snapshot under the pointer out of the window, the
  // window loaded meanwhile (drag-out.ts) -> whether it is followed; and its drag over, after any window it opened
  dragOut: (spec: unknown, shot: unknown, hold: unknown, size: unknown): Promise<boolean> =>
    ipcRenderer.invoke("ag:drag-out", { spec, shot, hold, size }).then((ok) => ok === true, () => false),
  dragOutEnd: () => ipcRenderer.send("ag:drag-out-end"),
  onKey: (cb: (key: string) => void) => {
    if (typeof cb === "function") tabKeys.add(cb);
  },
  onPressed: (cb: () => void) => {
    if (typeof cb === "function") presses.add(cb);
  },
  onReleased: (cb: () => void) => {
    if (typeof cb === "function") releases.add(cb);
  },
});
