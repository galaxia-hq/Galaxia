// Where apps/ is not here yet (step 15.5): what places/ asks of the apps for an instance, answered as far as it can be
// without running one -- the apps found (the installer's finding), an app with no backend opened, closed, attached as
// any; an app with a backend "not here yet"; nothing written of what is done (the host's records are apps/' writes),
// so an instance lives as long as this process. main.ts hands apps/' Host in its place once apps/ is built.
import type { Manifest } from "@galaxia/protocol";
import type { InstalledApps } from "../protocols/installer.ts";
import type { AppsHost, Instance } from "../protocols/places.ts";
import { AppError } from "../protocols/gate.ts";
import { notHereYet } from "../shared/phases.ts";
import type { Store } from "../shared/store.ts";
import type { AppPolicy } from "./app_policy.ts";
import { OwnAgentsRead } from "./own_agents.ts";

export function noApps(installed: InstalledApps, store: Store, policy: AppPolicy): AppsHost {
  const hosted = (app: string) => {
    const m = installed.found().apps.get(app);
    return m ? { manifest: m, failed: null } : null;
  };
  const backend = (m: Manifest) => !!(m.backend.python || m.backend.command.length);
  const own = new OwnAgentsRead(store);
  return {
    hosted,
    apps: () =>
      new Map([...installed.found().apps].map(([n, m]) => [n, { manifest: m, failed: null as string | null }])),
    hasBackend: (app) => {
      const h = hosted(app);
      return !!h && backend(h.manifest);
    },
    opened: (instance: Instance) => {
      const h = hosted(instance.app);
      if (h && backend(h.manifest))
        return Promise.reject(new AppError(notHereYet(`${instance.app}'s backend`, "apps"), 501, "not_found"));
      return Promise.resolve({ title: instance.title, data: instance.data });
    },
    closed: () => Promise.resolve(),
    sleep: () => Promise.resolve(),
    folded: () => Promise.resolve(),
    takesOver: () => Promise.resolve(0),
    tellBackend: () => undefined,
    tell: () => undefined,
    record: () => undefined,
    flush: () => Promise.resolve(),
    chosen: (key) => (key === "on_task" ? policy.chosen() : {}),
    ownAgents: {
      every: () => own.every(),
      of: (agent) => own.of(agent),
      ofInstance: (instance) => own.ofInstance(instance),
      put: () => undefined,
      forget: () => undefined,
    },
  };
}
