// The page's side of Groups' host (features/groups/host.ts; DESIGN.md, "The end", step 10's port): what Manage groups
// asks of what is around it, filled here from the page's own -- the one place it meets the page. In its frame (apps/
// groups) its frame fills it instead: the panel's galaxia.system for the calls, home.watch for the home, apps.list
// for the manifests, the system tier's layout.follow, notify.say and ui.close for the page. And the settings panel's
// "Manage groups" button opens it.
import * as prefs from "../../core/prefs";
import { galaxia, shell } from "../../core/features";
import { state } from "../../core/page/state";
import { useDashboard } from "../../core/store";
import * as appHost from "../../features/apps/host";
import { closeGroups, openGroups, startGroups } from "../../features/groups/groups";
import { setGroupsHost } from "../../features/groups/host";
import { drawGroups } from "../../features/groups/mount";
import type { AppManifest, Home } from "../../features/groups/model/types";
import { follow } from "../../features/list/group-moves";
import { CTX } from "../../features/list/list";
import { setLive } from "../../features/page/data";

const manifest = (a: { name: string; label: string; instances?: string; folded?: string }): AppManifest => ({
  name: a.name,
  label: a.label,
  instances: a.instances,
  folded: a.folded,
});

export function linkGroups(): void {
  setGroupsHost({
    calls: { groups: galaxia.system.groups, folders: galaxia.system.folders },
    home: () => state.home as unknown as Home | null,
    onHome: (fn) => useDashboard.subscribe((s, was) => s.home !== was.home && fn()),
    manifest: (name) => {
      const a = appHost.named(name);
      return a ? manifest(a) : undefined;
    },
    apps: (gname) =>
      CTX.apps(gname).map((o) => ({
        app: manifest(o.app),
        id: o.id,
        title: o.title,
        name: o.name,
        folder: o.folder,
        group: o.group,
      })),
    follow: (f) => follow(f),
    say: (text) => setLive(text),
    close: () => closeGroups(),
    avatarSrc: (id) => (id ? `/avatars/${id}.svg` : null),
    kept: { list: (key) => prefs.list(key), keep: (key, value) => void prefs.keep(key, value) },
  });
  document.getElementById("manage-groups")?.addEventListener("click", () => {
    shell.setAbout(false);
    openGroups();
  });
  startGroups(drawGroups);
}
