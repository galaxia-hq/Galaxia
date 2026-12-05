// The ag desktop app (frontend/desktop/DESIGN.md): the platform in a window of its own. It works exactly as the platform in a
// browser does -- the same page, from the same server -- but for the Browser, whose tabs are native pages placed over
// its pane (browsers.ts). It finds or starts that server, holds its window, and keeps the Browsers' pages.
//
// A WINDOW ONTO A SERVER (DESIGN.md, "Step 27", 2): a page asking to open the address of one of this home's windows onto
// another machine's Galaxia (Settings' Connect: servers.ts) gets a window of the app's own onto it -- its title the
// machine's, its own Browser pages driven over its own link (that window's /api/desktop, its token), so a Browser of
// that Galaxia draws its pages here.
//
// AN ITEM IN A WINDOW OF ITS OWN (DESIGN.md, "Step 29"): a platform's page asking (its preload's agApp.openWindow: an
// actor's pane or an app's panel dragged out of its window, or "Open in new window") gets a window of the app's own
// holding that item alone -- its platform's page at the item's address (windows.ts), sharing the Browsers' pages and
// link of the window it came from, each Browser page drawn in whichever window shows its panel. Closing it closes the
// item (its pages handed back to that window, kept open).
//
// A SCREEN TAB IN A WINDOW OF ITS OWN (29.2): the same, a whole screen of the page's -- its tasks, as they were laid out
// -- its spec a tab's (windows.ts).
//
// DRAGGED OUT AS CHROME'S TABS ARE (29.2; drag-out.ts): while a pane, an item's row or a tab is dragged (the page's
// agApp.dragOut), a snapshot of it follows the pointer once it is out of the window, the window it would open loaded
// out of sight meanwhile (kept from the Browsers' pages till it is shown: `join`); let go out there, that window is shown
// at once where the snapshot is. Every way the drag ends puts the snapshot away and closes a window loaded for nothing.
//
// Every window of the app is opened in one place, `openWindow`, by what it shows: this home's Galaxia, another
// machine's, or an item or a tab of either's page.
//
// ITS CODE CHANGED (relaunch.ts): once its build (dist/, where this runs from: `galaxia update` builds it again where
// its commits change it) has settled with code other than what it runs, the app relaunches itself -- not while the
// user holds the mouse's button in one of its pages (a drag) or a site's permission ask waits on them -- its windows
// onto servers and its items' own kept, and opened again once this home's page is up.
import { app, BrowserWindow, ipcMain, Menu, nativeTheme, screen, shell, type WebContents } from "electron";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { appToken, Link, Pages, type Dialog, type Stage } from "./browsers.ts";
import { connect, DEFAULT_PORT, homeOf, loginEnv } from "./platform.ts";
import { appMenu } from "./keys.ts";
import { editItems, spellingItems, tidy } from "./menu.ts";
import { profileOf } from "./profile.ts";
import { serverWindowAt, type ServerWindow } from "./servers.ts";
import { notePage, show as showPlatform } from "./shown.ts";
import { itemAddress, itemSpecOf, LEAST, placeOf, sameItem, type Bounds, type ItemSpec } from "./windows.ts";
import { codeOf, keepReopen, takeReopen, watchCode, type Reopen } from "./relaunch.ts";
import { DragOut } from "./drag-out.ts";
import { dragAskOf } from "./drags.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));
/** the code this app runs: its build's, as it started (relaunch.ts) */
const RUNNING = codeOf(HERE);
const log = (...parts: unknown[]) => console.log(new Date().toISOString(), ...parts);

/** --home DIR and --port N, wherever they are among the arguments (Electron's own come first). */
function option(name: string): string | undefined {
  const argv = process.argv;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === name) return argv[i + 1];
    if (argv[i].startsWith(name + "=")) return argv[i].slice(name.length + 1);
  }
  return undefined;
}

const home = homeOf(process.env, option("--home"));
const port = Number(option("--port")) || DEFAULT_PORT;
const RETRY = "ag-retry:";
// The app's icon, the Galaxia mark as a macOS app's (drawn by frontend/packages/ui/art/logo.py): the Dock's, and the window's elsewhere.
const ICON = path.join(HERE, "..", "icon.png");

app.setName("Galaxia"); // the name it shows: its menu's About, Hide and Quit (the Dock's is its bundle's)
// The app's own files go in Galaxia's home, as the platform's do (profile.ts).
app.setPath("userData", profileOf(home));

/** A window of the app's: the platform's page in it, its Browsers' native pages, and their link to the platform. Each
 * window made here has its own (`made`); one platform has one desktop link, so a window of a platform another window
 * already shows (an item dragged out: step 29) would share that one's Pages and Link -- and not stop or forget them as
 * it closes. */
interface Shown {
  w: BrowserWindow;
  /** what it shows: this home's Galaxia, a server's, or an item of either's page (`of`'s) */
  kind: Showing["kind"];
  pages: Pages | null;
  link: Link | null;
  /** the server whose Galaxia it shows (null: this home's own) */
  server: ServerWindow | null;
  /** an item's: the window whose platform's page it is an item of -- its Pages and Link -- and its spec */
  of: Shown | null;
  item: ItemSpec | null;
  /** an item's loaded out of sight (a drag out: 29.2): its joining its Pages, once shown -- the stages its page told
   * meanwhile, placed then -- and whether it has been drawn */
  join?: (() => void) | null;
  staged?: Stage[] | null;
  ready?: boolean;
}
/** What a window is opened for (`openWindow`): this home's Galaxia, the app's main window; another machine's (27.2); an
 * item of the page `of` shows, at `place` on the screen (29). */
type Showing =
  | { kind: "home" }
  | { kind: "server"; server: ServerWindow; place?: Bounds }
  | { kind: "item"; of: Shown; spec: ItemSpec; place: Bounds; hidden?: boolean };

let win: BrowserWindow | null = null; // this home's window
let platform: URL | null = null;
const shown = new Set<Shown>(); // every window that holds a platform's page: this home's, and each onto a server
let quitting = false;

/** The window whose platform page `sender` is. */
const shownBy = (sender: WebContents): Shown | null => [...shown].find((s) => s.w.webContents === sender) ?? null;

if (!app.requestSingleInstanceLock()) app.quit(); // one app per home: a second start shows the first one's window
app.on("second-instance", () => {
  if (!win) return void openWindow({ kind: "home" });
  if (win.isMinimized()) win.restore();
  win.focus();
});

// ---- the window's place, kept between runs ------------------------------------------------------------------------

const placeFile = () => path.join(app.getPath("userData"), "window.json");

function savedPlace(): Partial<Bounds> {
  try {
    return JSON.parse(readFileSync(placeFile(), "utf8")) as Bounds;
  } catch {
    return { width: 1440, height: 900 };
  }
}

function keepPlace(w: BrowserWindow): void {
  const save = () => {
    try {
      writeFileSync(placeFile(), JSON.stringify(w.getNormalBounds()));
    } catch {
      // nowhere to keep it: the next window opens at the default place
    }
  };
  w.on("resized", save);
  w.on("moved", save);
  w.on("close", save);
}

// ---- links: the platform's own in the app, the rest in the user's browser -----------------------------------------

/** Whether `url` is of origin `own` (null: none yet). */
function sameOrigin(url: string, own: string | null): boolean {
  try {
    return own !== null && new URL(url).origin === own;
  } catch {
    return false;
  }
}

function outside(url: string): void {
  if (/^(https?|mailto):/i.test(url)) void shell.openExternal(url);
}

/** A window's links: its own platform's pages in the app (`own`: its origin), a window onto a server in a window of
 * its own, the rest in the user's browser. */
function wire(w: BrowserWindow, own: () => string | null): void {
  w.webContents.setWindowOpenHandler(({ url }) => {
    const server = serverWindowAt(home, url);
    if (server) {
      openWindow({ kind: "server", server });
      return { action: "deny" };
    }
    // A platform page a link opens in a new tab: a window of its own, as in a browser -- with no preload, so a Browser
    // shown there streams as in a browser (only a platform's own window holds native pages).
    if (sameOrigin(url, own())) return { action: "allow", overrideBrowserWindowOptions: { webPreferences: { preload: "" } } };
    outside(url);
    return { action: "deny" };
  });
  w.webContents.on("did-create-window", (child) => wire(child, own));
  // Right-click: a browser's menu (Electron shows none of its own), with the spellchecker's fixes for a misspelled word
  // -- in any text box of the page, its apps' panels' too. Where the page has a menu of its own, it shows that instead.
  w.webContents.on("context-menu", (_e, p) => {
    const items = tidy([...spellingItems(w.webContents, p), ...editItems(p)]);
    if (items.length) Menu.buildFromTemplate(items).popup({ window: w });
  });
  w.webContents.on("will-navigate", (event, url) => {
    if (url.startsWith(RETRY)) {
      event.preventDefault();
      void show(w);
    } else if (!sameOrigin(url, own()) && !url.startsWith("data:")) {
      event.preventDefault();
      outside(url);
    }
  });
}

// ---- the windows ---------------------------------------------------------------------------------------------------

/** A short page of the app's own in the window: while the platform starts, or why it couldn't -> once its load is over,
 * however it ended (cut off by another load: that one's). */
function note(w: BrowserWindow, text: string, retry = false): Promise<void> {
  return w.loadURL(notePage(text, nativeTheme.shouldUseDarkColors, retry ? RETRY : undefined)).catch(() => {});
}

/** The platform in the window: its page once it is found -- or started -- and the note shown meanwhile has loaded
 * (shown.ts: one load at a time). */
function show(w: BrowserWindow): Promise<void> {
  return showPlatform({
    note: (text, retry) => note(w, text, retry),
    find: async () => {
      // Opened from the Finder or the Dock, the app has none of the user's shell's environment: a platform it starts
      // gets the login shell's (PATH, API keys), as one started in a terminal would.
      const url = await connect(home, port, () => (process.env.SHLVL ? process.env : loginEnv(process.env)));
      platform = new URL(url);
      const s = shownBy(w.webContents);
      if (s && !s.link && s.pages) {
        s.link = new Link(s.pages, `ws://${platform.host}/api/desktop`, () => appToken(home), log);
        s.link.start();
      }
      return url;
    },
    load: (url) =>
      w.loadURL(url).then(() => {
        if (w === win) reopen(); // (this home's page up: the windows a relaunch kept opened again)
      }),
  }, home);
}

/** A window brought in front of the user's. */
function raise(w: BrowserWindow): void {
  if (w.isMinimized()) w.restore();
  w.show();
  w.focus();
}

/** The origin of the platform whose page window `s` shows (an item's: its window's), if known yet. */
const originOf = (s: Shown): string | null => (s.of ? originOf(s.of) : s.server ? s.server.origin : (platform?.origin ?? null));

/** THE ONE PLACE a window of the app is opened, by what it shows (module doc) -> its window, or none. */
function openWindow(what: Showing): Shown | null {
  if (what.kind === "home") return openHome();
  if (what.kind === "server") return openServer(what.server, what.place);
  return openItem(what.of, what.spec, what.place, what.hidden);
}

/** A platform's window: `title`'s, its Browsers' pages in it, their downloads in `folder`'s apps' data folders. */
function made(title: string, folder: string, server: ServerWindow | null, place: Partial<Bounds>): Shown {
  const w = new BrowserWindow({
    ...place,
    title,
    icon: ICON,
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#1b1b1d" : "#fafafa",
    webPreferences: { contextIsolation: true, sandbox: true, preload: path.join(HERE, "preload.cjs") },
  });
  const pages = new Pages(w, log, (target, url) => !w.isDestroyed() && w.webContents.send("ag:still", { target, url }), {
    pagePreload: path.join(HERE, "page-preload.cjs"),
    downloads: (name: string) => path.join(folder, "apps", name, "data", "downloads"), // its data folder's: it may serve them
    permissions: path.join(app.getPath("userData"), "permissions.json"),
    profiles: path.join(app.getPath("userData"), "profiles.json"),
  }, () => (w.isDestroyed() ? 1 : w.webContents.getZoomFactor()));
  pages.onPress = () => !w.isDestroyed() && w.webContents.send("ag:pressed");
  pages.onRelease = () => !w.isDestroyed() && w.webContents.send("ag:released");
  pages.keysHome(w.webContents); // the keys given back to it from a page that took them unasked (an agent's at work)
  const s: Shown = { w, kind: server ? "server" : "home", pages, link: null, server, of: null, item: null };
  shown.add(s);
  followPresses(w);
  // its items' windows closed before it -- their pages handed back to it as each closes (Pages.dropWindow) -- on a Mac
  // only as the app quits (closing it hides it, they stay: openHome)
  w.on("close", () => {
    if (process.platform === "darwin" && s.kind === "home" && !quitting) return;
    for (const x of [...shown]) if (x.of === s && !x.w.isDestroyed()) x.w.close();
  });
  w.on("closed", () => {
    s.link?.stop();
    s.pages?.forget();
    s.link = null;
    s.pages = null;
    shown.delete(s);
  });
  return s;
}

/** This home's window: the app's main one, its place kept between runs. */
function openHome(): Shown {
  const s = made("Galaxia", home, null, savedPlace());
  const w = (win = s.w);
  keepPlace(w);
  wire(w, () => platform?.origin ?? null);
  // Closing the window is not quitting (frontend/desktop/DESIGN.md): on a Mac it is hidden, its Browsers' pages kept open (the
  // agent may be using them), until Cmd+Q; its Dock icon shows it again.
  w.on("close", (event) => {
    if (process.platform === "darwin" && !quitting) {
      event.preventDefault();
      w.hide();
    }
  });
  w.on("closed", () => (win = null));
  void show(w);
  return s;
}

/** A window onto a server's Galaxia (module doc): the one open shown, else one made -- its page loaded, its link to that
 * window's platform started with its token. Closing it closes it (its Browsers' pages pause until it is opened again). */
function openServer(server: ServerWindow, place: Bounds | Partial<Bounds> = { width: 1440, height: 900 }): Shown {
  const had = [...shown].find((s) => s.kind === "server" && s.server?.machine === server.machine);
  if (had && had.server?.origin === server.origin) {
    raise(had.w);
    return had;
  }
  had?.w.close(); // (one onto that machine's window from before: its address has changed)
  const s = made(`Galaxia · ${server.machine}`, server.folder, server, place);
  s.w.on("page-title-updated", (event) => event.preventDefault()); // (its title names the server)
  wire(s.w, () => server.origin);
  s.link = new Link(s.pages as Pages, `ws://${new URL(server.origin).host}/api/desktop`, () => appToken(server.folder), log);
  s.link.start();
  void s.w.loadURL(`${server.origin}/`).catch((err: Error) => note(s.w, `${server.machine}'s Galaxia: ${err.message}`));
  return s;
}

/** An item of the page window `of` shows, in a window of its own at `place` (module doc): the one showing it already
 * brought in front, else one made -- its page at the item's address, the Browsers' pages `of`'s, each drawn in this
 * window while its panel is here. Closed, its pages go back to `of`'s window, kept open; its item closed with it.
 * `hidden`: made out of sight (none if one shows it already), joining the Browsers' pages once shown (`reveal`). */
function openItem(of: Shown, spec: ItemSpec, place: Bounds, hidden = false): Shown | null {
  const origin = originOf(of);
  if (!origin || of.w.isDestroyed()) return null;
  const had = [...shown].find((s) => s.of === of && s.item && !s.w.isDestroyed() && sameItem(s.item, spec));
  if (had) {
    if (hidden) return null;
    if (had.join) void reveal(had, had.w.getContentBounds()); // (loaded out of sight for a drag: shown where it is)
    else raise(had.w);
    return had;
  }
  const w = new BrowserWindow({
    ...place,
    show: !hidden,
    useContentSize: true,
    minWidth: LEAST.width, // (no smaller: its item's panel whole in it, Chat's narrow form at the least)
    minHeight: LEAST.height,
    title: spec.name || "Galaxia",
    icon: ICON,
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#1b1b1d" : "#fafafa",
    webPreferences: { contextIsolation: true, sandbox: true, preload: path.join(HERE, "preload.cjs") },
  });
  const s: Shown = { w, kind: "item", pages: of.pages, link: of.link, server: of.server, of, item: spec };
  shown.add(s);
  followPresses(w);
  w.once("ready-to-show", () => (s.ready = true));
  const tell = (channel: string, ...args: unknown[]) => !w.isDestroyed() && w.webContents.send(channel, ...args);
  const join = () =>
    of.pages?.addWindow(w, w.webContents, {
      zoom: () => (w.isDestroyed() ? 1 : w.webContents.getZoomFactor()),
      still: (target, url) => tell("ag:still", { target, url }),
      pressed: () => tell("ag:pressed"),
      released: () => tell("ag:released"),
    });
  if (hidden) s.join = join;
  else join();
  wire(w, () => originOf(of));
  w.on("close", () => of.pages?.dropWindow(w)); // (its views still to be had: before it is gone)
  w.on("closed", () => shown.delete(s));
  void w.loadURL(itemAddress(origin, spec)).catch((err: Error) => note(w, `${spec.name || "This item"}: ${err.message}`));
  return s;
}

/** ms an item's window loaded out of sight has, once let go, to be drawn before it is shown anyway */
const READY_WAIT = 3000;
/** Item window `s`, loaded out of sight (a drag out), shown with its content at `place` -- its Browsers' pages its
 * own from now on -- once it is drawn (READY_WAIT at most) -> once it is. */
function reveal(s: Shown, place: Bounds): Promise<void> {
  s.w.setContentBounds(place);
  const join = s.join;
  s.join = null;
  if (join) {
    join();
    if (s.staged) s.pages?.place(s.staged, s.w);
    s.staged = null;
  }
  return new Promise((resolve) => {
    let done = false;
    const go = () => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      if (!s.w.isDestroyed()) raise(s.w);
      resolve();
    };
    const timer = setTimeout(go, READY_WAIT);
    if (s.ready) go();
    else s.w.once("ready-to-show", go);
  });
}

/** Where an item's window goes, asked by window `from`'s page (`at`: its content's place in that page's pixels): on the
 * display under that point, kept whole there (windows.ts's placeOf). */
function itemPlace(from: Shown, at: unknown): Bounds {
  const content = from.w.getContentBounds(),
    zoom = from.w.webContents.getZoomFactor();
  const anywhere = { x: -1e6, y: -1e6, width: 2e6, height: 2e6 };
  const point = placeOf(at, content, zoom, anywhere);
  return placeOf(at, content, zoom, screen.getDisplayNearestPoint({ x: point.x, y: point.y }).workArea);
}

// ---- relaunched as its code changes (module doc) -----------------------------------------------------------------

/** The windows whose platform page the user holds the mouse's button in now (a drag of the page's own, in any of its
 * frames): no relaunch till they let go. */
const pressing = new Set<number>();
function followPresses(w: BrowserWindow): void {
  const id = w.webContents.id;
  w.webContents.on("before-mouse-event", (_e, m) => {
    const held = m.type === "mouseDown" || (m.type !== "mouseUp" && (m.modifiers || []).includes("leftbuttondown"));
    if (held) pressing.add(id);
    else pressing.delete(id);
  });
  w.on("closed", () => pressing.delete(id));
}
/** Whether the user is in the middle of something a relaunch would cut: a drag, a site's permission ask. */
const busy = (): boolean => pressing.size > 0 || Pages.prompting > 0 || dragging !== null;
const reopenFile = () => path.join(app.getPath("userData"), "reopen.json");
/** ms between looks at whether the user is still busy, before a relaunch */
const BUSY_AGAIN = 1000;

/** The windows a relaunch opens again: each onto a server, each an item's own, where each is. */
function keptWindows(): Reopen {
  const at = (w: BrowserWindow): Bounds => {
    const [x, y] = w.getPosition(),
      [width, height] = w.getContentSize();
    return { x, y, width, height };
  };
  const live = [...shown].filter((s) => !s.w.isDestroyed());
  return {
    at: Date.now(),
    servers: live.filter((s) => s.kind === "server" && s.server).map((s) => ({ origin: s.server!.origin, bounds: s.w.getBounds() })),
    items: live
      .filter((s) => s.kind === "item" && s.item && s.of && !s.join)
      .map((s) => ({ of: s.of!.server?.machine ?? "", spec: s.item!, bounds: at(s.w) })),
  };
}
let relaunching = false;
/** The app relaunched on its new code: once the user isn't busy, its windows kept, then quit and started again. */
function relaunch(): void {
  if (relaunching) return;
  if (busy()) return void setTimeout(relaunch, BUSY_AGAIN);
  relaunching = true;
  log("its code changed: relaunching");
  keepReopen(reopenFile(), keptWindows());
  quitting = true;
  app.relaunch();
  app.quit();
}
let reopened = false;
/** The windows the last relaunch kept, opened again (once): each server's (its window still serving), then each item's
 * own, of this home's page or of a server's opened again. */
function reopen(): void {
  if (reopened) return;
  reopened = true;
  const r = takeReopen(reopenFile());
  if (!r) return;
  for (const s of r.servers) {
    const server = serverWindowAt(home, `${s.origin}/`);
    if (server) openWindow({ kind: "server", server, place: s.bounds });
  }
  const mine = [...shown].find((s) => s.kind === "home");
  for (const i of r.items) {
    const of = i.of ? [...shown].find((s) => s.kind === "server" && s.server?.machine === i.of) : mine;
    const spec = itemSpecOf(i.spec);
    if (of && spec) openWindow({ kind: "item", of, spec, place: i.bounds });
  }
}

// ---- dragged out (module doc; drag-out.ts) -------------------------------------------------------------------------

/** The drag out of a window going on, if one is: the window it came from, its following, the window it would open --
 * loaded out of sight once the pointer was out -- whether that was shown (`taken`), and once it is up. */
let dragging: { from: Shown; out: DragOut; prepared: Shown | null; taken: boolean; up?: Promise<void> } | null = null;
/** The drag out over, however it ended: its snapshot put away (once the window shown in its place is up), a window
 * loaded for it and never shown closed. */
function endDrag(): void {
  const d = dragging;
  dragging = null;
  if (!d) return;
  d.out.end(d.up);
  if (d.prepared && !d.taken && !d.prepared.w.isDestroyed()) d.prepared.w.destroy();
}
// A platform's page dragging something that may end in a window of its own (its preload's agApp.dragOut: drags.ts's
// ask) -> whether it is followed, once what it drags is pictured.
ipcMain.handle("ag:drag-out", async (event, asked: unknown) => {
  const from = shownBy(event.sender),
    ask = dragAskOf(asked);
  if (!from || !ask || from.kind === "item") return false;
  endDrag();
  const out: DragOut = new DragOut(ask, from.w, {
    pictures: (rect) => from.pages?.picturesIn(from.w, rect) ?? Promise.resolve([]),
    prepare: (place) => {
      const d = dragging;
      if (d?.out !== out || d.prepared) return;
      d.prepared = openWindow({ kind: "item", of: from, spec: ask.spec, place, hidden: true });
    },
    gone: () => dragging?.out === out && endDrag(),
  });
  dragging = { from, out, prepared: null, taken: false };
  await out.pictured; // (the page's marks of the drag kept off it till then: windows.ts's dragOutStart)
  return true;
});
// Its drag over (let go, given up), from the page that asked: after any window it opened.
ipcMain.on("ag:drag-out-end", (event) => {
  if (dragging && dragging.from.w.webContents === event.sender) endDrag();
});

// Where a window's Browser panes are, from its preload: each pane's page placed over it (scaled by the page's zoom: the
// page tells them in its own pixels) -- a window loaded out of sight's, kept till it is shown.
ipcMain.on("ag:stages", (event, stages: Stage[]) => {
  const s = shownBy(event.sender);
  if (s?.join) s.staged = stages;
  else s?.pages?.place(stages, s.w);
});
// A platform's page asking for an item of its own in a window of its own (its preload's agApp.openWindow: windows.ts's
// spec, where its content goes) -> whether one shows it now. An item window's page asks for its platform's window. One
// it was dragging out, loaded out of sight: shown where the drag's snapshot is.
ipcMain.handle("ag:open-window", (event, asked: unknown) => {
  const from = shownBy(event.sender);
  const a = (asked && typeof asked === "object" ? asked : {}) as { spec?: unknown; at?: unknown };
  const spec = itemSpecOf(a.spec);
  if (!from || !spec) return false;
  const d = dragging;
  if (d && d.from === from && d.prepared?.item && !d.prepared.w.isDestroyed() && sameItem(d.prepared.item, spec)) {
    d.taken = true;
    d.up = reveal(d.prepared, d.out.place() ?? itemPlace(from, a.at));
    return true;
  }
  return openWindow({ kind: "item", of: from.of ?? from, spec, place: itemPlace(from, a.at) }) !== null;
});
// An item window's page asking to be closed: its item closed in it (its ×, Close Tab).
ipcMain.on("ag:close-window", (event) => {
  const s = shownBy(event.sender);
  if (s?.kind === "item") s.w.close();
});
// A pane's still picture drawn by the platform (preload.cts): its page may now be hidden under it.
ipcMain.on("ag:still-drawn", (event, target: unknown) => {
  shownBy(event.sender)?.pages?.drawn(String(target));
});
// A Browser page's alert, confirm or prompt (page-preload.cts): the page waits until ag answers it (Pages.dialog) -- the
// window's whose page it is.
ipcMain.on("ag:dialog", (event, d: Dialog) => {
  const pages = [...shown].map((s) => s.pages).find((p) => p && p.idOf(event.sender) !== undefined) ?? null;
  if (pages) pages.dialog(event, d);
  else event.returnValue = d.type === "confirm" ? false : null;
});
// A word added to the user's dictionary, from a platform's page (an app's panel offering a misspelled word's fixes:
// the page asks it only as the user clicks): the system's own, as Add to Dictionary in the right-click menu adds it.
ipcMain.on("ag:learn", (event, word: unknown) => {
  const s = shownBy(event.sender);
  if (!s || typeof word !== "string") return;
  const w = word.trim();
  if (w && w.length <= 100 && !/\s/.test(w)) s.w.webContents.session.addWordToSpellCheckerDictionary(w);
});
// A platform's page asking for the keys back from a native page (a pick made: the message box next).
ipcMain.on("ag:focus", (event) => {
  shownBy(event.sender)?.w.webContents.focus();
});
// A platform's page asking for its window in front: one of its notifications clicked (the page's own, the system's).
ipcMain.on("ag:raise", (event) => {
  const w = shownBy(event.sender)?.w;
  if (!w) return;
  if (w.isMinimized()) w.restore();
  w.show();
  w.focus();
  app.focus({ steal: true });
});

// The menu: Cmd+T and Cmd+W the platform's screen tabs' (keys.ts's appMenu) -- the page's, in a platform's window; in a
// window of a platform page a link opened (no preload, so no tabs of its own), Close Tab closes it, as a browser's last
// tab.
function menu(): void {
  Menu.setApplicationMenu(Menu.buildFromTemplate(appMenu(process.platform === "darwin", (key, w) => {
    const bw = w instanceof BrowserWindow ? w : BrowserWindow.getFocusedWindow();
    if (!bw || bw.isDestroyed()) return;
    const s = shownBy(bw.webContents);
    // (an item's window: its item alone, so a new tab is its platform's window's)
    const to = s?.kind === "item" && key === "newTab" && s.of && !s.of.w.isDestroyed() ? s.of : s;
    if (to) {
      if (to !== s) raise(to.w);
      to.w.webContents.send("ag:key", key);
    } else if (key === "closeTab") bw.close();
  })));
}

app.whenReady().then(() => {
  app.dock?.setIcon(ICON); // (Electron's own, unpackaged, else)
  menu();
  openWindow({ kind: "home" });
  watchCode(HERE, RUNNING, relaunch);
});
app.on("before-quit", () => (quitting = true)); // Cmd+Q: the window closes, its pages with it (the Browsers pause)
app.on("activate", () => {
  if (!win) openWindow({ kind: "home" });
  else win.show();
});
app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
