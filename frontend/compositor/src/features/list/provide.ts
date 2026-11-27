// What the list does for the other features (core/features/list.ts): filled as the page starts (app/start.ts), before
// any feature starts. The list's own types are its reading of the same home, actors and apps: handed over as the
// page's.
import { failure } from "@galaxia/protocol";
import { list, provide, type Keys, type ListApp } from "../../core/features";
import { appInstance, key, taskNumber } from "../../core/model/keys";
import type { PageActor, PageGatherer } from "../../core/page/types";
import { aimStart } from "./folders";
import { follow } from "./group-moves";
import { L, S } from "./link";
import {
  actorTitle,
  appFace,
  appInfo,
  appTitle,
  firstAgent,
  isHidden,
  moveHidingToServer,
  plainFace,
  openTask,
  readApps,
  renderAgents,
  selectApp,
  staleNames,
  titleOf,
} from "./list";
import { cardDraw, hover, select } from "./modes";
import { markSeen, seen, statusOf, takeHome } from "./seen";
import type { Actor, AppItem, Gatherer, ListHome } from "./types";

const asActor = (a: PageActor) => a as unknown as Actor;
const asGroup = (g: PageGatherer) => g as unknown as Gatherer;
const asApp = (o: ListApp) => o as AppItem;

/** The keys held as a click, as a row's click event has them: what the page's tab rules read (task-acts.ts's). */
const click = (k: Keys) => ({ altKey: !!k.alt, shiftKey: !!k.shift, ctrlKey: !!k.ctrl, metaKey: !!k.meta });

/** An item shown as a click on its row shows it (core/features/list.ts's showItem): an app's (its row's selectApp), a
 * task's (openTask), an actor's (the layout's pick, then its pane on `view`) -- one the page has not had yet read with
 * the home first. None such: not_found. */
async function showItem(g: string, item: string, keys: Keys, view: string | null): Promise<void> {
  const ev = click(keys) as unknown as Parameters<typeof selectApp>[2];
  const id = appInstance(item);
  if (id !== null) {
    let o = appInfo(g, id);
    if (!o) {
      await readApps(g, true);
      o = appInfo(g, id);
    }
    if (!o) throw failure("not_found", `${item}: no such app open in ${g}`);
    return selectApp(g, o, ev);
  }
  const n = taskNumber(item);
  if (n !== null) return openTask(g, n, null, ev);
  const has = () => {
    const group = S().home?.gatherers.find((x) => x.name === g);
    return !!group?.agents.some((a) => a.channel === item);
  };
  if (!has()) await L.data.loadHome(); // (one started a moment ago, the page's stream not come with it yet: read now)
  if (!has()) throw failure("not_found", `${item}: no such actor of ${g}`);
  await L.panes.pick(g, item, click(keys) as unknown as Parameters<typeof L.panes.pick>[2]);
  if (view) await L.panes.show(g, item, view);
}

/** An item's panes and panels closed wherever the page shows them, as its row's × closes them there (the screen tabs:
 * enter.ts's closedInTabs) -- a task's whole. */
function closeItem(g: string, item: string): Promise<void> {
  if (taskNumber(item) !== null) return L.panes.closedInTabs(key(g, item));
  return L.panes.closedInTabs(L.panes.taskKey(g, item) ?? key(g, item), item);
}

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
    showItem,
    closeItem,
    follow,
  });
}
