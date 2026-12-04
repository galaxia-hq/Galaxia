// A GROUP'S APPS, as the page reads them (the apps' host's list of a group: its open instances, the agents attached to
// each, its tasks with them -- which an app is in): kept once for the page (core/model/home-read.ts), read again at most
// every APPS_READ ms (`now`: at once; -> once read), the page drawn again where they changed (home.ts's homeDrawn). What
// the layout knows of a group's apps -- a task's panels, a tab's, an app's place -- it reads here. (The Sidebar reads
// its own, apps.list of a group, in its frame.)
import { hasPanel } from "@galaxia/ui/home/tasks";
import type { Apps, Instance } from "../../core/model/types";
import { appsKnown, appsRead, newerTree, type Known } from "../../core/model/home-read";
import type { PageHome } from "../../core/page/types";
import { renderAgents, snap, state } from "./common";
import type { AppItem } from "./types";
import * as appHost from "../apps/host";

const APPS_READ = 2000;

export { appsKnown };
/** Group `gname`'s apps read again (`now`: whatever the time since they were last). */
export function readApps(gname: string, now = false): Promise<void> {
  if (snap()) return Promise.resolve();
  // none found: none installed, or not read yet -- a reload's home can come first, a tab's apps then asked of a group
  // read as having none -- so asked again once they have been read
  if (!appHost.found().length)
    return appHost.loaded().then(() => (appHost.found().length ? readApps(gname, now) : undefined));
  if (!now && Date.now() - (appsRead.get(gname) || 0) < APPS_READ) return Promise.resolve();
  appsRead.set(gname, Date.now());
  return appHost
    .groupApps(gname)
    .then((answer) => {
      if (!answer || !state.home) return;
      const got = answer as Apps;
      const is = JSON.stringify({ instances: got.instances || [], attached: got.attached || {} });
      const had = JSON.stringify([state.home.nodes || [], state.home.items || {}]);
      if (newerTree(got)) Object.assign(state.home, { nodes: got.nodes, items: got.items || {} }); // read with the apps
      const moved = had !== JSON.stringify([state.home.nodes || [], state.home.items || {}]);
      if (!moved && JSON.stringify(appsKnown.get(gname) || null) === is) return;
      appsKnown.set(gname, JSON.parse(is) as Known);
      appsFollowHome(state.home as unknown as PageHome); // read before a move the home has since: where the home has it
      renderAgents();
    })
    .catch(() => {
      /* none known: none shown */
    });
}

// The instances a home's `app_groups` has (the host's open ones), as the last home had them: one there then and not now
// was closed -- by its app itself (galaxia's instances.close), another page, a group's merge -- and its group's apps
// read again at once (its panel, where one shows it, closed by its own stream's word: apps/host.ts's `closed`). Only
// what went from one home to the next: a home read as the host starts does not have every group's yet.
let groupsBefore: Record<string, string> | null = null;
export function appsGone(home: PageHome): void {
  const where = home && home.app_groups;
  if (!where) return;
  const before = groupsBefore;
  groupsBefore = { ...where };
  if (!before) return;
  const groups = new Set(
    Object.keys(before)
      .filter((id) => where[id] === undefined)
      .map((id) => before[id]),
  );
  for (const g of groups) if (appsKnown.has(g)) void readApps(g, true);
}

/** Each app where the home says it is (its `app_groups`, the server's app host's: read with the actors): one read under
 * another group -- moved since with its task or folder -- taken over to that one, its agents with it. */
export function appsFollowHome(home: PageHome): void {
  const where = home && home.app_groups;
  if (!where) return;
  for (const [g, known] of [...appsKnown]) {
    const gone = (known.instances || []).filter((i) => where[i.id] !== undefined && where[i.id] !== g);
    if (!gone.length) continue;
    const ids = new Set(gone.map((i) => i.id)),
      attached = known.attached || {};
    appsKnown.set(g, {
      ...known,
      instances: known.instances.filter((i) => !ids.has(i.id)),
      attached: Object.fromEntries(Object.entries(attached).filter(([id]) => !ids.has(id))),
    });
    for (const i of gone) {
      const to = where[i.id],
        there = appsKnown.get(to) || { instances: [], attached: {} };
      appsKnown.set(to, {
        ...there,
        instances: [...(there.instances || []).filter((x) => x.id !== i.id), { ...i, gatherer: to }],
        attached: { ...(there.attached || {}), [i.id]: attached[i.id] || [] },
      });
    }
  }
}

/** An open instance as the page has it -- {app (its manifest), id, title, name (the user's), folder, inst} -- null: of an
 * app not found here, or one the page shows no instance of (@galaxia/ui's `hasPanel`): one in a place of the screen's
 * own (its slot, a first party app's: always there, no item), or (step 25.3) one with no panel -- an agent's own
 * executor -- no box of a tab's map, no panel of its task's, its task's still. */
function appOf(i: Instance, gname: string): AppItem | null {
  const app = appHost.named(i.app);
  return app && hasPanel(app)
    ? ({
        app,
        id: i.id,
        title: i.title || "",
        name: i.name || "",
        folder: i.folder || null,
        group: gname,
        inst: i,
      } as AppItem)
    : null;
}
/** Group `gname`'s open apps, as last read. */
export const gathererApps = (gname: string): AppItem[] =>
  snap()
    ? []
    : ((appsKnown.get(gname) || { instances: [] }).instances || [])
        .map((i) => appOf(i, gname))
        .filter((o): o is AppItem => !!o);
/** One of them, by its instance's id; null: none open. */
export const appInfo = (gname: string, id: string): AppItem | null =>
  gathererApps(gname).find((o) => o.id === id) || null;
