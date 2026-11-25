// What the list does for the other features (core/features/list.ts): filled as the page starts (app/start.ts), before
// any feature starts. The list's own types are its reading of the same home, actors and apps: handed over as the
// page's.
import { list, provide, type ListApp } from "../../core/features";
import type { PageActor, PageGatherer } from "../../core/page/types";
import { aimStart } from "./folders";
import {
  actorTitle,
  appFace,
  appInfo,
  appTitle,
  closeShell,
  firstAgent,
  isHidden,
  moveHidingToServer,
  plainFace,
  readApps,
  renderAgents,
  selectApp,
  staleNames,
  titleOf,
} from "./list";
import { cardDraw, hover, select } from "./modes";
import { markSeen, seen, statusOf, takeHome } from "./seen";
import type { Actor, AppItem, Gatherer, ListHome, Shell } from "./types";

const asActor = (a: PageActor) => a as unknown as Actor;
const asGroup = (g: PageGatherer) => g as unknown as Gatherer;
const asApp = (o: ListApp) => o as AppItem;

export function provideList(): void {
  provide(list, {
    takeHome: (home) => takeHome(home as unknown as ListHome),
    statusOf: (a) => statusOf(asActor(a)),
    seenAt: () => seen.at,
    markSeen,
    firstAgent: (g) => firstAgent(asGroup(g)) as PageActor | undefined,
    isHidden: (g) => isHidden(asGroup(g)),
    staleNames: () => staleNames(),
    moveHidingToServer: () => moveHidingToServer(),
    titleOf: (g) => titleOf(asGroup(g)),
    actorTitle: (a) => actorTitle(asActor(a)),
    appInfo: (gname, id) => appInfo(gname, id),
    appTitle: (o) => appTitle(asApp(o)),
    plainFace: (a) => plainFace(asActor(a)),
    appFace: (o) => appFace(asApp(o)),
    readApps: (gname, now) => readApps(gname, now),
    selectApp: (gname, o) => selectApp(gname, asApp(o), {} as Parameters<typeof selectApp>[2]),
    renderAgents: () => renderAgents(),
    changed: () => {
      renderAgents();
      if (hover.shown) cardDraw();
    },
    aimStart: (gname, folder) => aimStart(gname, folder),
    select: (g, c) => select(g, c),
    closeShell: (id) => closeShell({ id } as Shell),
  });
}
