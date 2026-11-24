// What the page does for each call a panel makes of its `galaxia` object (application_layer/app_kit/js/galaxia.js), by
// the definition's names (galaxia-calls.gen.ts, from galaxia_app's definition): each call onto what the dashboard does
// today -- its routes (/api/apps/..., which check it against the app's manifest again) and the page's hooks (Chat's
// sending, answering and stopping, the list's actors). `ANSWERS` answers a call once; `STREAMS` opens a stream of items
// until either side ends it. The kit answers `KIT_ANSWERS` itself, from what the page pushes it (the theme, the agent in
// focus, its backend's messages). Every call whose `where` is "both" or "panel" is in one of the three (calls.test.ts).
import { get, post } from "../../core/api/client";
import { stream } from "../../core/api/stream";
import { CALLS } from "./galaxia-calls.gen";
import type { AgentState, AppInfo, AppPane } from "./host";
import { desktop, nativePanes, nativeSoon, type NativePlace } from "./native";

type Args = Record<string, unknown>;
type Answer = (p: AppPane, a: Args) => unknown;
/** A stream opened: its items given to `item`, `end` once it is over from the page's side; returns how to close it. */
type Opener = (p: AppPane, a: Args, item: (v: unknown) => void, end: (error?: string) => void) => () => void;

/** What each capability lets an app do, as a refusal says it lacks it. */
const LACKS: Record<string, string> = {
  message_agents: "may not message its agents",
  message_actors: "may not message the actors",
  transcript: "may not read its agents' transcript",
  notify: "may not send notifications",
  native_view: "shows no native page",
  actors: "may not see the group's actors",
  docs: "may not use the shared files",
};

/** Refused unless the app's manifest asks `capability`: the checks the panel's calls make today, in one place.
 * TODO(Track A): once it merges, each panel call checked by galaxia_app's `capabilities.check(manifest, call, args,
 * attached, side="panel")` -- the one check of every app call, the backend's and the panel's, which the dashboard calls
 * through application_layer/dashboard/apps/capabilities.py -- at the server, in place of this. */
export function need(app: AppInfo, capability: string): void {
  const caps = (app.capabilities || {}) as unknown as Record<string, unknown>;
  if (!caps[capability]) throw new Error(`${app.label} ${LACKS[capability] || `may not use ${capability}`}`);
}

const text = (v: unknown) => String(v ?? "");
const opt = <T>(v: T | undefined | null): T | undefined => (v === null ? undefined : v);
/** Bytes a panel gives (a Uint8Array), as base64 for the dashboard's JSON. */
export function base64(b: unknown): string {
  const u = b instanceof Uint8Array ? b : b instanceof ArrayBuffer ? new Uint8Array(b) : null;
  if (!u) return typeof b === "string" ? b : "";
  let s = "";
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000));
  return btoa(s);
}
/** Base64 from the dashboard, as the bytes a panel is given. */
export function bytes(s: string): Uint8Array {
  const raw = atob(s);
  const u = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) u[i] = raw.charCodeAt(i);
  return u;
}

/** An agent as `agents.list` gives it: {channel, name, avatar, folder, status}, and what else the list has of it. */
function listed(a: Record<string, unknown>): Record<string, unknown> {
  const n = a.name as { text?: string } | string | null | undefined;
  const name = (typeof n === "string" ? n : n && n.text) || (a.last_user_message as string) || text(a.channel);
  const status = Array.isArray(a.status) ? a.status[0] : (a.status ?? null);
  return { ...a, channel: a.channel, name, avatar: a.avatar ?? null, folder: a.cwd ?? null, status };
}
function listAgents(p: AppPane, all: boolean): Record<string, unknown>[] {
  const g = p.instance.gatherer;
  const mine = all ? null : new Set(p.agents());
  const group = p.hooks.actors?.().gatherers.find((x) => x.name === g);
  if (group) return group.agents.filter((a) => !mine || mine.has(text(a.channel))).map(listed);
  return p.hooks
    .agents(g)
    .filter((a) => !mine || mine.has(a.channel))
    .map((a) => listed({ ...a, status: p.hooks.agentState(g, a.channel)?.status ?? null }));
}

/** A doc call: the dashboard's shared files (app_kit's Docs), as the host gives them an app asking `docs`. */
const doc =
  (name: string, prep: (a: Args) => Args = (a) => a): Answer =>
  (p, a) => {
    need(p.app, "docs");
    return post<{ value: unknown }>("/api/apps/docs", { ...p.where(), call: name, conn: p.conn, args: prep(a) }).then(
      (got) => got.value,
    );
  };
const updated = (a: Args): Args => ({ ...a, update: base64(a.update) });

export const ANSWERS: Record<string, Answer> = {
  "agents.attached": (p) => p.agents(),
  "agents.list": (p, a) => {
    if (a.all) need(p.app, "actors");
    return listAgents(p, !!a.all);
  },
  "agents.attach": (p, a) => post("/api/apps/attach", { ...p.at(), channel: text(a.channel) }).then(() => null),
  "agents.detach": (p, a) => post("/api/apps/detach", { ...p.at(), channel: text(a.channel) }).then(() => null),
  "agents.state": (p, a) => {
    const ch = p.attachedAs(a.channel);
    if (ch) return p.hooks.agentState(p.instance.gatherer, ch);
    need(p.app, "actors");
    const got = p.hooks.agentState(p.instance.gatherer, text(a.channel));
    if (!got) throw new Error(`${text(a.channel)}: not an actor of ${p.instance.gatherer}`);
    return got;
  },
  "agents.send": async (p, a) => {
    const g = p.instance.gatherer,
      ch = p.attachedAs(a.channel),
      said = text(a.text);
    if (ch) {
      need(p.app, "message_agents");
      await p.hooks.send(g, ch, said);
      return { channel: ch };
    }
    if (!p.app.capabilities?.message_actors) p.mine(a.channel); // (not attached: refused, as before)
    need(p.app, "message_actors");
    if (!p.hooks.sendActor) throw new Error("no actor can be messaged from here");
    if (!said.trim()) throw new Error("an empty message");
    return p.hooks.sendActor(g, text(a.channel), said);
  },
  "agents.answer": (p, a) => {
    const g = p.instance.gatherer,
      ch = p.attachedAs(a.channel);
    if (ch) {
      need(p.app, "message_agents");
      return p.hooks.answer(g, ch, text(a.call), a.choice);
    }
    if (!p.app.capabilities?.message_actors) p.mine(a.channel);
    need(p.app, "message_actors");
    if (!p.hooks.agentState(g, text(a.channel))) throw new Error(`${text(a.channel)}: not an actor of ${g}`);
    return p.hooks.answer(g, text(a.channel), text(a.call), a.choice);
  },
  "agents.interrupt": (p, a) => {
    need(p.app, "message_agents");
    return p.hooks.interrupt(p.instance.gatherer, p.mine(a.channel));
  },
  "agents.transcript": (p, a) => {
    need(p.app, "transcript");
    const q = new URLSearchParams({ gatherer: p.instance.gatherer, channel: p.mine(a.channel) });
    if (Number(a.after) > 0) q.set("after", String(Number(a.after)));
    return get(`/api/transcript?${q}`);
  },
  "agents.start": async (p, a) => {
    const said = text(a.text);
    if (a.attach !== false) {
      // an agent of the app's own, attached to the instance: as its backend's start_agent starts one
      need(p.app, "message_agents");
      const got = await post<{ channel: string }>("/api/apps/agents/start", {
        ...p.where(),
        text: said,
        name: opt(a.name),
        harness: opt(a.harness),
        model: opt(a.model),
        folder: opt(a.folder),
      });
      return got.channel;
    }
    need(p.app, "message_actors"); // an actor of the group, attached to nothing: as a new actor is started in the list
    if (!p.hooks.startActor) throw new Error("no actor can be started from here");
    if (!said.trim()) throw new Error("a new actor's first message, please");
    const got = await p.hooks.startActor(p.instance.gatherer, text(a.harness), text(a.folder), said, {
      model: opt(a.model) as string | undefined,
      name: opt(a.name) as string | undefined,
    });
    return got.channel;
  },

  "events.read": async (p, a) => {
    const q = new URLSearchParams({
      ...p.where(),
      types: ([] as string[]).concat((a.types as string[]) || []).join(","),
      after: String(a.after || 0),
      limit: String(a.limit || 500),
      ...(a.channel ? { channel: text(a.channel) } : {}),
    });
    return (await get<{ events: unknown[] }>(`/api/apps/events?${q}`)).events;
  },
  "events.insert": (p, a) =>
    post("/api/apps/insert", { ...p.where(), events: a.events, channel: a.channel || null }).then(() => null),

  "tools.call": (p, a) => post("/api/apps/call", { ...p.where(), tool: a.tool, args: a.args || {} }),

  "notices.send": async (p, a) => {
    need(p.app, "notify");
    const n = { title: a.title, text: a.text, key: a.key, show: a.show, where: a.where };
    return (await post<{ id: string }>("/api/apps/notify", { ...p.where(), ...n })).id;
  },
  "notices.clear": (p, a) => {
    need(p.app, "notify");
    return post("/api/apps/notices/settle", { ...p.where(), which: a.which, by: "app" }).then(() => null);
  },

  "docs.listing": doc("listing"),
  "docs.about": doc("about"),
  "docs.create": doc("create"),
  "docs.files": doc("files"),
  "docs.edit": doc("edit", updated),
  "docs.aware": doc("aware", updated),
  "docs.hold": doc("hold"),
  "docs.state": doc("state"),
  "docs.view": doc("view"),
  "docs.put": doc("put"),
  "docs.save": doc("save"),
  "docs.settle": doc("settle"),
  "docs.clear_zone": doc("clear_zone"),
  "docs.branches": doc("branches"),
  "docs.approve": doc("approve"),
  "docs.decide": doc("decide"),
  "docs.changes": doc("changes"),
  "docs.writers": doc("writers"),

  "ui.focus": (p, a) => {
    p.hooks.focusAgent(p.instance.gatherer, p.mine(a.channel));
    return null;
  },
  "ui.show": async (p, a) => {
    need(p.app, "message_actors");
    const g = p.instance.gatherer;
    if (!p.hooks.agentState(g, text(a.channel))) throw new Error(`${text(a.channel)}: not an actor of ${g}`);
    await p.hooks.showActor?.(g, text(a.channel));
    return null;
  },
  "ui.intent": (p, a) => p.hooks.intent(text(a.kind), (a.data || {}) as Args, p).then(() => null),
  "ui.link": (p, a) => {
    if (!p.hooks.openLink) throw new Error("links to apps open only in the dashboard's own page");
    return Promise.resolve(p.hooks.openLink(text(a.href), p)).then(() => null);
  },
  "ui.native_place": (p, a) => {
    need(p.app, "native_view");
    if (!desktop()) throw new Error(`${p.app.label} shows no native page here: only in the desktop app`);
    const place = a.place as NativePlace | null;
    p.native = place && typeof place.target === "string" ? place : null;
    if (p.native) nativePanes.add(p);
    else nativePanes.delete(p);
    nativeSoon();
    return null;
  },
  "ui.native_release": (p) => {
    need(p.app, "native_view");
    desktop()?.focusDashboard?.();
    p.frame.focus();
    return null;
  },
  "ui.spelling_check": (_p, a) => {
    const d = desktop();
    return d?.spelling ? d.spelling(text(a.word)) : null;
  },
  "ui.spelling_learn": (_p, a) => {
    const d = desktop();
    if (!d?.learn) throw new Error("spelling: only in the desktop app");
    if (!navigator.userActivation?.isActive) throw new Error("spelling: a word is learnt only as the user clicks");
    d.learn(text(a.word));
    return null;
  },
  "ui.close": (p) => {
    p.hooks.close();
    return null;
  },
};

export const STREAMS: Record<string, Opener> = {
  /** Rows of `types` after `after`, each once -- a stream opened again starts from `after` again -- as they come. */
  "events.subscribe": (p, a, item) => {
    const types = ([] as string[]).concat((a.types as string[]) || []);
    const q = new URLSearchParams({ ...p.where(), types: types.join(","), after: String(a.after || 0), messages: "0" });
    const s = stream(`/api/apps/stream?${q}`);
    let last = Number(a.after || 0);
    s.addEventListener("event", (ev) => {
      const row = JSON.parse((ev as MessageEvent).data);
      if (row.row_id <= last) return;
      last = row.row_id;
      item(row);
    });
    return () => s.close();
  },
  /** Each agent's state as the page has it, first as it is now, then each change: {channel, state} (null: gone). */
  "agents.states": (p, a, item) => {
    if (a.all) need(p.app, "actors");
    let told: Record<string, string> = {};
    const look = () => {
      const now = p.statesOf(!!a.all);
      const said = Object.fromEntries(Object.entries(now).map(([c, s]) => [c, JSON.stringify(s)]));
      for (const [c, s] of Object.entries(said)) if (told[c] !== s) item({ channel: c, state: now[c] });
      for (const c of Object.keys(told)) if (!(c in said)) item({ channel: c, state: null });
      told = said;
    };
    look();
    return p.onAgents(look);
  },
  /** A file open, shared live: its stream's events (app_kit's docs), each {event, data}, a Yjs update as bytes. */
  "docs.open": (p, a, item) => {
    need(p.app, "docs");
    const q = new URLSearchParams({
      ...p.where(),
      path: text(a.path),
      root: text(a.root),
      client: String(Number(a.client) || 0),
      hold: text(a.hold || "merge"),
      conn: p.conn,
    });
    const s = stream(`/api/apps/docs/open?${q}`);
    for (const name of ["init", "update", "aware", "left", "state", "failed"])
      s.addEventListener(name, (ev) => item({ event: name, data: withBytes(JSON.parse((ev as MessageEvent).data)) }));
    return () => s.close();
  },
};

/** An open file's event's Yjs updates (base64 from the dashboard) as bytes. */
function withBytes(v: unknown): unknown {
  if (!v || typeof v !== "object") return v;
  const o = { ...(v as Args) };
  for (const k of ["update", "aware"]) {
    if (typeof o[k] === "string") o[k] = bytes(o[k] as string);
    else if (Array.isArray(o[k])) o[k] = (o[k] as unknown[]).map((x) => (typeof x === "string" ? bytes(x) : x));
  }
  return o;
}

/** The calls the kit answers itself, from what the page pushes it. */
export const KIT_ANSWERS = new Set(["ui.selection", "ui.theme", "ui.on_message"]);

/** A call a panel may make: one of the definition's, its `where` "both" or "panel". */
export const isCall = (op: string): boolean => op in CALLS && !KIT_ANSWERS.has(op);
export type { AgentState };
