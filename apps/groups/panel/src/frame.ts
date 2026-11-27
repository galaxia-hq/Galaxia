// GROUPS' FRAME: what Groups asks of what is around it (groups/host.ts), answered in its own frame -- the overlay slot's
// -- by the panel's `galaxia` (the panel kit's, first party: its system tier as `galaxia.system`):
//
//   calls       galaxia.system's groups.* and folders.* (capability `organize`)
//   home        home.watch, followed (@galaxia/kit/home's followHome): the home whole, then its changes made into it
//               -- the fields Manage groups reads alone (TOPICS); a change that does not fit, or the stream's end, the
//               home asked whole again (at once, then a second later); after a change of Groups' own, asked whole
//               again too, as the page reads its home again after a change of its own
//   manifest    apps.list's manifests, read as the panel starts and again as the home's `apps_version` moves on
//   apps        the home's open instances (`instances`) of a group, each with its manifest
//   follow      layout.follow: the page's panes, panels and list following what a change took
//   say         notify.say: a short note in the page
//   close       ui.close: the overlay closed
//   avatarSrc   the dashboard's own origin's /avatars/<id>.svg (galaxia.origin)
//   kept        this origin's localStorage (what was folded: the page's was its own origin's)
import type { JSONObject } from "@galaxia/kit/galaxia";
import type { GalaxiaFirstParty } from "@galaxia/kit/galaxia-system";
import type { Follow, GroupsHost } from "./groups/host";
import type { AppManifest, Home } from "./groups/model/types";
import { followHome } from "@galaxia/kit/home";

export type PanelGalaxia = GalaxiaFirstParty;

/** The home's fields Manage groups reads (home.watch's `topics`): its records and changes alone are sent. */
export const TOPICS = [
  "merged",
  "gatherers",
  "hiding",
  "titles",
  "saved",
  "folders",
  "gatherer_folders",
  "places",
  "tasks",
  "seen",
  "harness_info",
  "instances",
  "apps_version",
];
/** The apps found, by name: what Groups reads of each manifest. */
async function manifests(g: PanelGalaxia): Promise<Map<string, AppManifest>> {
  const got = (await g.system.apps.list()) as { apps?: AppManifest[] };
  return new Map((got.apps || []).map((a) => [a.name, a]));
}

/** A call's options, those given (`undefined` and null left out: none). */
const given = (o: object): JSONObject =>
  Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== null));

/** Groups' host in its frame, over `g`: its home followed from now. */
export function frameHost(g: PanelGalaxia): GroupsHost {
  const told = new Set<() => void>();
  const tell = () => {
    for (const fn of told) fn();
  };
  let apps = new Map<string, AppManifest>();
  let appsAt: number | undefined = undefined;
  const readApps = () =>
    manifests(g)
      .then((m) => {
        apps = m;
        tell(); // (drawn again with them: their names, what a merge does with them)
      })
      .catch(() => {
        /* none known: their words by their names */
      });
  const home = followHome<Home>(g, TOPICS, (h) => {
    if (h.apps_version !== appsAt) {
      appsAt = h.apps_version;
      void readApps();
    }
    tell();
  });
  let kept: Storage | null = null;
  try {
    kept = window.localStorage;
  } catch {
    kept = null; // (storage off: kept for this page only)
  }
  return {
    calls: { groups: g.system.groups, folders: g.system.folders },
    home: () => home.home,
    onHome: (fn) => {
      told.add(fn);
      return () => told.delete(fn);
    },
    manifest: (name) => apps.get(name),
    apps: (gname) =>
      Object.values(home.home?.instances || {})
        .filter((i) => i.gatherer === gname)
        .map((i) => ({
          app: apps.get(i.app) || { name: i.app, label: i.app },
          id: i.id,
          title: i.title || "",
          name: i.name || "",
          folder: i.folder,
          group: i.gatherer,
        })),
    follow: async (f: Follow) => {
      home.again(); // (its home whole again, as the page reads its own again)
      await g.system.layout.follow(given(f));
    },
    say: (text) => void g.system.notify.say(text).catch(() => {}),
    close: () => void g.ui.close().catch(() => {}),
    avatarSrc: (id) => (id ? `${g.origin}/avatars/${encodeURIComponent(id)}.svg` : null),
    kept: {
      list: (key) => {
        try {
          const v = JSON.parse(kept?.getItem(key) || "null");
          return Array.isArray(v) ? v : null;
        } catch {
          return null;
        }
      },
      keep: (key, value) => {
        try {
          kept?.setItem(key, JSON.stringify(value));
        } catch {
          /* this page only */
        }
      },
    },
  };
}
