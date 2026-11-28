// What the panes, their tasks and the work area do for the other features (core/features/layout.ts), and what the page's
// own home does for them (core/features/home.ts): filled as the page starts (app/start.ts), before any feature starts.
// Each read through its module's namespace when called.
import { home, layout, provide } from "../../core/features";
import type { PageActor, PageGatherer } from "../../core/page/types";
import * as chatFrames from "./chat-frames";
import { focusBoxOf } from "./chat-frames";
import * as groupApps from "./group-apps";
import * as H from "./home";
import { homeDrawn } from "./home-drawn";
import * as items from "./items";
import { panelMenuAt } from "./moves";
import * as newTab from "./new-tab";
import { openAppLink } from "./pane-links";
import { settingsAhead, showSettings } from "./settings-page";
import * as panes from "./panes";
import * as seen from "./seen";
import * as shown from "./shown";
import * as slots from "./slots";
import * as top from "./top";

export function provideLayout(): void {
  provide(layout, {
    actorPanes: () => panes.actorPanes(),
    openActors: () => panes.openActors(),
    isAt: (sel, g, c) => panes.isAt(sel, g, c),
    pick: (g, c) => panes.pick(g, c, {}),
    focusedPane: () => panes.focusedPane(),
    focusPane: (p) => panes.focusPane(p),
    closePane: (p) => panes.closePane(p),
    closeHere: () => panes.closeHere(),
    closeHerePane: () => panes.closeHerePane(),
    savePanes: () => panes.savePanes(),
    restorePanes: () => panes.restorePanes(),
    taskKey: (g, c) => panes.taskKey(g, c),
    drawWho: (p) => panes.drawWho(p),
    paneSig: () => panes.paneSig(),
    paneNote: (text) => panes.paneNote(text),
    watchTop: (node, who) => panes.watchTop(node, who),
    linkClicked: (href, ev, p) => panes.linkClicked(href, ev, false, p),
    setAutoShown: (k) => panes.setAutoShown(k),
    startTabs: () => panes.startTabs(),
    startPlacing: () => panes.startPlacing(),
    showActorsApp: (g, c) => panes.showActorsApp(g, c),
    restoreAppPanes: () => panes.restoreAppPanes(),
    appClosed: (id) => panes.appClosed(id),
    openAppTab: (gname, app, cwd) => panes.openAppTab(gname, app, cwd),
    openAppLink: (gname, href) => openAppLink(gname, null, href),
    showSettings: (href) => showSettings(href),
    settingsAhead: () => settingsAhead(),
    workPlacer: () => panes.workPlacer,
    placeSlots: () => slots.placeSlots(),
    overlayApps: () => slots.overlayApps(),
    openOverlay: (name) => slots.openOverlay(name),
    warmOverlay: (name, on) => slots.warmOverlay(name, on),
    overlayShown: () => slots.overlayShown(),
    closeOverlay: () => slots.closeOverlay(),
    topChanged: () => top.topChanged(),
    topMount: () => top.topMount(),
    topShown: () => top.topShown(),
    chatMin: (p) => top.chatMin(p),
    canMinimize: (p) => top.canMinimize(p),
    framedPane: (p) => chatFrames.framedPane(p),
    framed: () => chatFrames.framed(),
    agentApp: () => chatFrames.agentApp()?.name ?? null,
    startPlace: () => newTab.startPlace(),
    ntGroup: (p) => newTab.ntGroup(p),
    realGroups: () => newTab.realGroups(),
    startHarness: () => newTab.keptValue(newTab.START_HARNESS_KEY),
    shown: () => shown.shown(),
    onShown: (fn) => shown.onShown(fn),
    shownChanged: () => shown.shownChanged(),
    newTab: () => newTab.newTabShown(),
    onNewTab: (fn) => newTab.onNewTab(fn),
    setNewTabDraft: (text) => newTab.setNewTabDraft(text),
    setStart: (pick) => newTab.setStart(pick),
    focusBox: () => focusBoxOf(panes.focusedPane()),
    panelMenu: (g, item, x, y) => panelMenuAt(g, item, x, y),
    showItem: (g, item, keys, view) => items.showItem(g, item, keys, view),
    closeItem: (g, item) => items.closeItem(g, item),
    follow: (f) => items.follow(f),
    appInfo: (gname, id) => groupApps.appInfo(gname, id),
    readApps: (gname, now) => groupApps.readApps(gname, now),
    selectApp: (gname, o) => items.selectApp(gname, o as Parameters<typeof items.selectApp>[1]),
    filling: async (run) => {
      const tabs = panes.workPlacer?.tabs;
      tabs?.filling(true);
      try {
        return await run();
      } finally {
        tabs?.filling(false);
      }
    },
  });
}

/** The page's own home's part (core/features/home.ts): its takes, its reads, what the reader has seen. */
export function provideHome(): void {
  const asGroup = (g: PageGatherer) => g as unknown as Parameters<typeof H.firstAgent>[0];
  provide(home, {
    takeHome: (h) => seen.takeHome(h as unknown as Parameters<typeof seen.takeHome>[0]),
    seenAt: () => seen.seen.at,
    markSeen: () => seen.markSeen(),
    firstAgent: (g) => H.firstAgent(asGroup(g)) as PageActor | undefined,
    isHidden: (g) => H.isHidden(asGroup(g)),
    staleNames: () => H.staleNames(),
    moveHidingToServer: () => seen.moveHidingToServer(),
    renderAgents: () => homeDrawn(),
  });
}
