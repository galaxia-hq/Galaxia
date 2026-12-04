// THE APPS of each gatherer (apps.list of its group: the host's): its open instances, and its tasks with them (which an app is in) --
// read again as the list is drawn, at most every APPS_READ ms (`now`: at once; -> once read) -- the list drawn again if
// they changed.
import type { Apps, Instance } from "../core/api/types";
import { as } from "./calls";
import { L, S, inPane, snap, type PageHome } from "./link";
import { renderAgents } from "./list";
import { takeTree } from "./seen";
import { hasPanel } from "./tasks";
import type { AppItem } from "./types";

/** An instance of an app, as the host lists it. */
export type { Instance } from "../core/api/types";
/** What the list knows of a gatherer's apps: its instances, and the agents attached to each. */
export interface Known {
  instances: Instance[];
  attached: Record<string, string[]>;
}
const APPS_READ = 2000;
export const appsKnown = new Map<string, Known>();
const appsRead = new Map<string, number>();
export function readApps(gname: string, now = false): Promise<void> {
  if (inPane() || snap()) return Promise.resolve();
  // none found: none installed, or not read yet -- a reload's home can come first, a tab's apps then asked of a list
  // read as having none -- so asked again once they have been read
  if (!L.appHost.found().length)
    return L.appHost.loaded().then(() => (L.appHost.found().length ? readApps(gname, now) : undefined));
  if (!now && Date.now() - (appsRead.get(gname) || 0) < APPS_READ) return Promise.resolve();
  appsRead.set(gname, Date.now());
  return L.appHost
    .groupApps(gname)
    .then((answer) => {
      if (!answer) return;
      const got = as<Apps>(answer);
      const state = S();
      const is = JSON.stringify({ instances: got.instances || [], attached: got.attached || {} });
      const had = JSON.stringify([state.home!.nodes || [], state.home!.items || {}]);
      takeTree(got); // the list's tree as it was read with the apps, unless the page's is newer
      const moved = had !== JSON.stringify([state.home!.nodes || [], state.home!.items || {}]);
      if (!moved && JSON.stringify(appsKnown.get(gname) || null) === is) return;
      appsKnown.set(gname, JSON.parse(is) as Known);
      appsFollowHome(state.home!); // read before a move the home has since: where the home has it
      renderAgents();
    })
    .catch(() => {
      /* none known: none shown */
    });
}
// The instances a home's `app_groups` has (the host's open ones), as the last home had them: one there then and not now
// was closed -- by its app itself (galaxia's instances.close), another page, a group's merge -- and its group's apps
// are read again at once, its row gone as the reader's × makes it go (its panel, where one shows it, closed by its own
// stream's word: apps/host.ts's `closed`); one there now and not then was opened -- by the page (an intent, a link),
// an agent, another page -- and its group's apps read again at once too, its row there as it opens (not once the list
// is next drawn more than APPS_READ after its last read). Only what went from one home to the next: a home read as the
// host starts does not have every group's yet.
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
  const came = new Set(
    Object.keys(where)
      .filter((id) => before[id] === undefined)
      .map((id) => where[id]),
  );
  for (const g of came) if (g && !groups.has(g) && home.gatherers.some((x) => x.name === g)) void readApps(g, true);
}
// Each app where the home says it is (its `app_groups`, the server's app host's: read with the actors): one read under
// another group -- moved since with its task or folder -- taken over to that one, its agents with it. Else the list
// draws it twice for a moment: in its task in the new group, and alone in the old one, as last read there.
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
// an open instance as the list has it -- {app (its manifest), id, title, name (the user's), folder, inst} -- null: of an
// app not found here, or one the list shows no instance of (`hasPanel`): (1.4) one in a place of the screen's own (its
// slot, a first party app's), there always; (step 25.3) one with no panel -- an agent's own executor -- its task's still
function appOf(i: Instance, gname: string): AppItem | null {
  const app = L.appHost.named(i.app);
  return app && hasPanel(app)
    ? { app, id: i.id, title: i.title || "", name: i.name || "", folder: i.folder || null, group: gname, inst: i }
    : null;
}
export const gathererApps = (gname: string): AppItem[] =>
  inPane() || snap()
    ? []
    : ((appsKnown.get(gname) || { instances: [] }).instances || [])
        .map((i) => appOf(i, gname))
        .filter((o): o is AppItem => !!o);
export const appInfo = (gname: string, id: string): AppItem | null =>
  gathererApps(gname).find((o) => o.id === id) || null;
