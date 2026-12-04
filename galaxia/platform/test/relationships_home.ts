// The fixture the relationships/ tests share (relationships.test.ts, own_executor.test.ts): relationships/ built whole on
// a store of its own, over a fake agent service (its sessions and the host's records) and a fake apps/ (each app's
// backend titling an instance by its folder's name), what each is asked kept.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { Manifest } from "@galaxia/protocol";
import { Relationships } from "../src/relationships/relationships.ts";
import { Instances } from "../src/apps/instances.ts";
import type { AppsHost, Instance } from "../src/interfaces/relationships.ts";
import { Changes } from "../src/shared/changes.ts";
import { Store } from "../src/shared/store.ts";

const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "gxp-")));
let n = 0;

export type Row = Record<string, unknown>;

/** A fake agent service: the calls relationships/ makes, each answered from `rows` (its sessions) and `events` (the
 * host's
 * records it keeps, by group), every call kept. */
export function agentService(o: { rows?: Row[]; events?: Record<string, Row[]> } = {}) {
  const asked: [string, Row][] = [];
  const rows = o.rows ?? [];
  return {
    asked,
    call: async (op: string, args: Row = {}) => {
      asked.push([op, args]);
      if (op === "sessions") return rows;
      if (op === "group_names") return ["g", "h"];
      if (op === "scopes") return {};
      if (op === "has_calls") return true;
      if (op === "app_events") return (o.events ?? {})[String(args.group)] ?? [];
      return null;
    },
    feed: async () => {
      throw new Error("no feed");
    },
  };
}

export const manifest = (name: string, more: Partial<Manifest> = {}) =>
  ({
    name,
    label: name.toUpperCase(),
    instances: "many",
    access: "task",
    on_task: "join",
    replaces: [],
    slot: "panel",
    backend: { python: null, command: ["x"] },
    agent: { offered: false },
    ...more,
  }) as unknown as Manifest;

/** A fake apps/: every app of `apps` found, each with a backend that titles an instance by its folder's name; what it
 * records, tells and is told kept. */
export function appsHost(apps: Manifest[]) {
  const recorded: [string, string, Row, string | null][] = [];
  const told: [string, string, boolean][] = [];
  const found = new Map(apps.map((m) => [m.name, { manifest: m, failed: null as string | null }]));
  const host: AppsHost = {
    hosted: (app) => found.get(app) ?? null,
    apps: () => found,
    hasBackend: (app) => found.has(app),
    opened: async (i: Instance) => ({ title: path.basename(i.folder ?? "") || i.app, data: { n: 1 } }),
    closed: async () => undefined,
    sleep: async () => undefined,
    folded: async () => undefined,
    takesOver: async () => 0,
    tellBackend: (i, channel, attached) => void told.push([i.id, channel, attached]),
    tell: () => undefined,
    record: (i, kind, payload, channel) => void recorded.push([i.id, kind, payload, channel ?? null]),
    flush: async () => undefined,
    chosen: () => ({}),
    ownAgents: {
      every: () => new Map(),
      of: () => null,
      ofInstance: () => [],
      put: () => undefined,
      forget: () => undefined,
    },
  };
  return { host, recorded, told };
}

export function platform(
  o: { rows?: Row[]; events?: Record<string, Row[]>; apps?: Manifest[]; before?: (file: string) => void } = {},
) {
  const home = path.join(tmp, `home${++n}`);
  fs.mkdirSync(home, { recursive: true });
  o.before?.(path.join(home, "galaxia.db"));
  const store = new Store(path.join(home, "galaxia.db"));
  const changes = new Changes();
  const agents = agentService(o);
  const installed = {
    found: () => ({ apps: new Map(), broken: new Map() }),
    firstParty: () => false,
    origin: () => "home",
  };
  const apps = appsHost(
    o.apps ?? [manifest("pad", { instances: "per-folder" }), manifest("board", { access: "group" })],
  );
  const places = new Relationships({
    store,
    changes,
    agents,
    installed,
    settingsFile: path.join(home, "app_settings.json"),
    now: () => 1000,
    apps: apps.host,
    instances: (hooks, calls) => new Instances(store, calls, apps.host, hooks),
  });
  return { home, store, changes, agents, reader: places.marks, places, apps };
}
