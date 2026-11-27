// WHAT THE LIST TAKES FROM THE PAGE AROUND IT (its link.ts's ListPage), in the Sidebar's frame: each part made of what
// a first party panel has -- the system tier's calls, what the page shows (layout.watch: frame/shown.ts), the home
// (frame/home.ts), the apps found (frame/apps.ts) -- or of the Sidebar's own:
//
//   page        the Sidebar's state (page/state.ts); no panes of its own, no snapshot, not an actor pane's frame
//   helpers     the marks and words it draws with (page/icons, dom, harness, avatar: what the page's were)
//   data        a short note in the page (notify.say); the home asked for whole again (its follower's again: after a
//               change of the list's own, as the page read its own again); the list drawn again
//   panes       what the page shows, as layout.watch says it -- the actors' panes in sight and the one in focus, its
//               own pane's away, the task selected, the tabs -- and what a press asks of it: an item shown by its tab
//               rules (layout.show), closed wherever it shows (layout.close), a coordinator agent started and shown;
//               a note said; none of the page's own layout work is the Sidebar's (it is the page's, behind those
//               calls). What starts actors -- the start boxes, the new actor's form, the start menus -- is not yet the
//               Sidebar's (step 11's last part): none offered in its frame till then
//   notify      an app's notification opened (notify.open) or dismissed (notify.settle)
//   appActors   an app's own agent (its role), its avatar from the dashboard's origin, an app's words in a message
//   appHost     the apps found (apps.list), an app's instance opened (apps.open)
import { askedIn, askedOfIn, roleOf, type AskingApp } from "@galaxia/ui/asked";
import { tildePath } from "@galaxia/ui/highlight";
import { key, parse as parseKey } from "@galaxia/ui/home/keys";
import type { ListPage, PanesPart } from "../list/link";
import type { AnyEvent, StartMenu } from "../list/host";
import type { Actor, AppManifest, Gatherer } from "../list/types";
import { avatarMode } from "../page/avatar";
import { BESIDE_KEY, MAC, el } from "../page/dom";
import { harnessBadge, harnessInfo, harnessLogo, harnessName } from "../page/harness";
import { ICONS, closeIcon, hideIcon, saveIcon, strokeIcon } from "../page/icons";
import { state } from "../page/state";
import { appMarkImg, appNamed, appsFound, appsLoaded, readApps } from "./apps";
import { galaxia } from "./features";
import * as S from "./shown";

/** What the Sidebar hands the page of a press: the keys held, as layout.show takes them. */
export const keysOf = (ev: AnyEvent | Record<string, never> | null | undefined) => {
  const e = (ev || {}) as { altKey?: boolean; shiftKey?: boolean; ctrlKey?: boolean; metaKey?: boolean };
  return { alt: !!e.altKey, shift: !!e.shiftKey, ctrl: !!e.ctrlKey, meta: !!e.metaKey };
};
const say = (text: string) => void galaxia.system.notify.say(text).catch(() => {});
const showItem = (group: string, item: string, ev?: AnyEvent | Record<string, never> | null, view?: string | null) =>
  galaxia.system.layout
    .show(group, item, { keys: keysOf(ev), ...(view ? { view } : {}) })
    .catch((e: unknown) => say(`Not shown: ${String((e as Error).message || e)}`));
/** An item's panes and panels closed wherever the page shows them, by its key (or the item named). */
const closeIn = async (k: string | null, item?: string | null): Promise<void> => {
  if (!k) return;
  const { group, id } = parseKey(k);
  await galaxia.system.layout.close(group, item || id).catch(() => {});
};
const apps = (): AskingApp[] => appsFound() as unknown as AskingApp[];

/** Where a group's new actor starts: its most recently active actor's directory ("": none). */
const startCwd = (g: { agents: Actor[] }): string => {
  const a = [...g.agents].filter((x) => x.cwd).sort((x, y) => (y.last || 0) - (x.last || 0))[0];
  return (a && a.cwd) || "";
};
const NO_START: StartMenu = { key: "", busy: false, off: true, label: "", head: "", items: [] };
const laidOut = new Set<string>();

/** The task key of an actor of group `gname` (read off the home's tasks): `${g}\0t<n>`, else its own. */
function taskKeyOf(gname: string, c: string): string {
  const t = (state.home?.tasks || {})[gname];
  const n = t && t.tasked[c];
  return n !== undefined && t.tasks.some((x) => x.id === n) ? key(gname, `t${n}`) : key(gname, c);
}

const panes: PanesPart = {
  actorPanes: () => [],
  shownGone: () => {},
  appClosed: () => {},
  appMarkImg: (app) => appMarkImg(app),
  appPaneTask: () => null,
  appPanelMenu: () => {},
  appSelected: S.appSelected,
  appsAtWork: () => {},
  appsOnlyKey: S.appsOnlyKey,
  appsSelected: () => {},
  cardStart: () => null,
  cardStartPress: () => {},
  closeAppPane: () => {},
  closePane: () => {},
  closePop: () => {},
  closePops: () => {},
  closedInTabs: closeIn,
  cwdOf: (a) => (a as Actor).cwd || (a as Actor).session?.cwd || "",
  drawWho: () => {},
  enterAppTask: () => {},
  focusPane: () => {},
  focusedActor: S.focusedActor,
  isAt: (sel, g, c) => !!sel && sel[0] === g && sel[1] === c,
  isAway: () => S.shown.away,
  openedActor: S.openedActor,
  moveEnd: () => {},
  newForm: () => document.createDocumentFragment(),
  noHarness: () => "No harness runs here",
  openActors: S.openActors,
  openCoordinator: (g, node) =>
    void galaxia.system.agents
      .coordinator(node)
      .then((s) => {
        const got = s as { gatherer?: string; session_id?: string };
        if (got.gatherer && got.session_id) return showItem(got.gatherer, got.session_id);
      })
      .catch((e: unknown) => say(`Not started: ${String((e as Error).message || e)}${g ? "" : ""}`)),
  openPop: () => {},
  openTaskBeside: (gname, k) => {
    const { id } = parseKey(k);
    return showItem(gname, id, { metaKey: true } as never);
  },
  paneNote: say,
  paneGiven: () => Promise.resolve(),
  openTaskHere: () => Promise.resolve(),
  pick: (gname, c, ev) => {
    S.pressed(gname, c); // (marked the one shown at once: the page's word follows)
    return showItem(gname, c, ev);
  },
  pickBeside: (gname, c, ev) => {
    if (!MAC || !(ev as MouseEvent).ctrlKey) return;
    (ev as MouseEvent).preventDefault?.();
    void showItem(gname, c, { ctrlKey: true } as never);
  },
  placeIfShown: () => {},
  popButton: () => null,
  railNewBox: () => ({}),
  rekeyTask: () => {},
  rememberTask: () => {},
  retarget: () => {},
  rowPop: { key: "", el: null },
  savePanes: () => {},
  selectAppPane: () => {},
  selectedTask: S.selectedTask,
  show: (gname, c, view) => showItem(gname, c, null, view),
  showActorsApp: () => {},
  showAppPanel: () => {
    throw new Error("the page's, not the Sidebar's");
  },
  shownPanels: () => [],
  startCwd: (g) => startCwd(g as { agents: Actor[] }),
  startMenu: () => NO_START,
  startSession: () => Promise.reject(new Error("starting is the page's, for now")),
  startable: () => [],
  swapAppPane: () => {},
  taskAppsOpening: null,
  taskKey: (gname, c) => taskKeyOf(gname, c),
  taskLayout: () => null,
  get tasksLaidOut() {
    return laidOut;
  },
  viaTabs: () => Promise.resolve(false),
  workPlacer: { tabs: { where: S.tabWhere, draw: () => {} } },
};

/** The actor's avatar, its harness's badge at the corner (an app's actor: its app's mark at the other); one with none,
 * its harness's mark alone. */
function actorLogo(a: Actor): Node {
  if (!a.avatar) return harnessLogo(a.harness);
  const r = roleOf(a.role ?? null);
  const app = r ? appNamed(r.app) : undefined;
  const mark = app && app.mark ? appMarkImg(app) : null;
  if (mark) mark.className = "app-badge";
  return el(
    "span",
    { class: "logo avatar" + (mark ? " app-agent" : "") },
    el("img", { src: `${galaxia.origin}/avatars/${a.avatar}.svg`, alt: "", draggable: "false" }),
    mark,
    harnessBadge(a.harness),
  );
}

/** The list's page, in the frame. */
export function framePage(redraw: () => void, again: () => void): ListPage {
  return {
    page: {
      get state() {
        return state;
      },
      panes: { others: [], apps: [] },
      SNAPSHOT: null,
      PANE: null,
    },
    helpers: {
      BESIDE_KEY,
      MAC,
      ICONS,
      get avatarMode() {
        return avatarMode;
      },
      closeIcon,
      saveIcon,
      hideIcon,
      strokeIcon,
      harnessBadge,
      harnessLogo,
      harnessInfo,
      harnessName,
    },
    code: { tildePath: (p, home) => tildePath(p, home) },
    data: {
      drawn: {},
      listSignature: () => null,
      loadHome: () => {
        again();
        return Promise.resolve();
      },
      redrawList: redraw,
      setLive: say,
      setAbout: () => {},
      refresh: () => Promise.resolve(),
      render: () => {},
    },
    panes,
    newTab: { refreshNewTab: () => {} },
    panel: { connect: () => {} },
    notify: {
      openNotice: (gname, id, n) =>
        void galaxia.system.notify
          .open(gname, id, String((n as { id?: string; key?: string }).id ?? ""))
          .catch(() => {}),
      dismissNotice: (gname, id, n) =>
        void galaxia.system.notify
          .settle(gname, id, String((n as { id?: string; key?: string }).id ?? ""))
          .catch(() => {}),
      dropGone: () => {},
    },
    appActors: {
      appRole: (s) => roleOf(s && s.session && s.session.role),
      actorLogo: (a) => actorLogo(a),
      appAsked: (_a, text) => askedIn(apps(), text),
      appAskedOf: (text) => askedOfIn(apps(), text),
    },
    settingsApp: { appsChanged: () => readApps(), homeCame: () => {} },
    native: {
      onceUncovered: (_node, _wait, then) => {
        then();
        return () => {};
      },
    },
    appHost: {
      found: appsFound,
      loaded: appsLoaded,
      named: (name) => appNamed(name),
      instanceOf: (_app, _g, id) => Promise.resolve((state.home?.instances || {})[id] || null),
      groupApps: (gname) => galaxia.system.apps.list({ group: gname }).catch(() => null),
      open: (app, gname, folder, _key, reuse) =>
        galaxia.system.apps
          .open(app, gname, { ...(folder ? { folder } : {}), ...(reuse ? { reuse: true } : {}) })
          .then((i) => i as unknown as { id: string }),
    },
  };
}
export type { AppManifest, Gatherer };
