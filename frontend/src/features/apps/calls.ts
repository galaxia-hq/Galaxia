// What the page answers of a panel's calls (application_layer/app_kit/js/galaxia.js), by the definition's names
// (galaxia-calls.gen.ts, from galaxia_app's definition). Most of a panel's calls go over its own connection to the
// dashboard (api/panel_socket.py), served as its backend's are: every call whose `where` is "both", and ui.on_message
// (ON_SOCKET). The page answers the rest of `ui` -- what acts on the page in front of the user -- and, until the seven
// apps' panels move to the `galaxia` object, the old kit's calls (AgApp, deprecated: COMPAT), each onto what the
// dashboard does today: its routes (/api/apps/..., which check it against the app's manifest again) and the page's
// hooks (Chat's sending, answering and stopping, the list's actors). `ANSWERS` answers a call once; `STREAMS` opens a
// stream of items until either side ends it. The kit answers `KIT_ANSWERS` itself, from what the page pushes it (the
// theme, the agent in focus, the group's actors). calls.test.ts checks every `ui` call is answered one way, and the old kit's alone are.
import { get, post } from "../../core/api/client";
import { stream } from "../../core/api/stream";
import { CALLS } from "./galaxia-calls.gen";
import type { AgentState, AppInfo, AppPane } from "./host";
import { desktop, nativePanes, nativeSoon, stillDrawn, type NativePlace } from "./native";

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

/** Refused unless the app's manifest asks `capability` (or, `alsoBy`, that one): the old kit's calls' checks, as galaxia_app's
 * capabilities.py words them. The `galaxia` object's calls are checked at the server, over the panel's connection, by
 * the one check of every app call (application_layer/dashboard/apps/capabilities.py's `check`, side "panel"); this path
 * goes with the old kit, once the seven apps' panels have moved. */
export function need(app: AppInfo, capability: string, alsoBy?: string): void {
  const caps = (app.capabilities || {}) as unknown as Record<string, unknown>;
  if (!caps[capability] && !(alsoBy && caps[alsoBy]))
    throw new Error(`${app.label} ${LACKS[capability] || `may not use ${capability}`}`);
}

const text = (v: unknown) => String(v ?? "");
const opt = <T>(v: T | undefined | null): T | undefined => (v === null ? undefined : v);
export const ANSWERS: Record<string, Answer> = {
  "agents.attach": (p, a) => post("/api/apps/attach", { ...p.at(), channel: text(a.channel) }).then(() => null),
  "agents.detach": (p, a) => post("/api/apps/detach", { ...p.at(), channel: text(a.channel) }).then(() => null),
  "agents.send": async (p, a) => {
    const g = p.instance.gatherer,
      ch = p.attachedAs(a.channel),
      said = text(a.text);
    if (ch) {
      need(p.app, "message_agents", "message_actors"); // (an app that may message any actor: its own too)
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
      need(p.app, "message_agents", "message_actors");
      return p.hooks.answer(g, ch, text(a.call), a.choice);
    }
    if (!p.app.capabilities?.message_actors) p.mine(a.channel);
    need(p.app, "message_actors");
    if (!p.hooks.agentState(g, text(a.channel))) throw new Error(`${text(a.channel)}: not an actor of ${g}`);
    return p.hooks.answer(g, text(a.channel), text(a.call), a.choice);
  },
  "agents.interrupt": (p, a) => {
    need(p.app, "message_agents", "message_actors");
    return p.hooks.interrupt(p.instance.gatherer, p.mine(a.channel));
  },
  "agents.transcript": (p, a) => {
    need(p.app, "transcript");
    const q = new URLSearchParams({ gatherer: p.instance.gatherer, channel: p.mine(a.channel) });
    if (Number(a.after) > 0) q.set("after", String(Number(a.after)));
    return get(`/api/transcript?${q}`);
  },
  "agents.start": async (p, a) => {
    // (the old kit's actors.start: an actor of the group, attached to nothing -- an agent of the app's own goes over the
    // panel's connection)
    if (a.attach !== false) throw new Error("agents.start: over the panel's connection (galaxia.agents.start)");
    need(p.app, "message_actors");
    if (!p.hooks.startActor) throw new Error("no actor can be started from here");
    const said = text(a.text);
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
  /** A native page's still picture drawn in the panel (ui.native_stills brought it): the desktop app hides the page. */
  "ui.native_drawn": (p, a) => {
    need(p.app, "native_view");
    stillDrawn(text(a.target));
    return null;
  },
  /** The keyboard, asked for by the panel: its frame focused (a frame's own script can't take focus from the page in
   * every browser: Firefox's). */
  "ui.request_focus": (p) => {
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
};

/** The calls the kit answers itself, from what the page pushes it (the actors: to an app asking `actors` alone). */
export const KIT_ANSWERS = new Set(["ui.selection", "ui.theme", "ui.actors", "ui.native_stills"]);
/** The panel's calls that go over its own connection, not to the page: every one for both sides, and ui.on_message. */
export const ON_SOCKET = new Set([
  ...Object.entries(CALLS)
    .filter(([, c]) => c.where === "both")
    .map(([n]) => n),
  "ui.on_message",
]);
/** The old kit's calls (AgApp, deprecated), which the page answers until its panels move to the `galaxia` object. */
export const COMPAT = new Set([
  "agents.attach",
  "agents.detach",
  "agents.send",
  "agents.answer",
  "agents.interrupt",
  "agents.transcript",
  "agents.start",
  "agents.states",
  "events.read",
  "events.subscribe",
  "events.insert",
  "tools.call",
  "notices.send",
  "notices.clear",
]);

/** The `ui` calls a panel of `app` is served here, as the page's hello tells its kit (galaxia.has): each the page or
 * the kit answers -- the native views only in the desktop app, to an app asking `native_view`; spelling only where the
 * desktop app has it -- and ui.on_message, over the panel's own connection. */
export function uiServed(app: AppInfo): string[] {
  const d = desktop();
  const native = !!d && !!app.capabilities?.native_view;
  return Object.keys(CALLS).filter(
    (n) =>
      n.startsWith("ui.") &&
      (n.startsWith("ui.native_") ? native : n.startsWith("ui.spelling_") ? !!d?.spelling : true),
  );
}

/** A call the page answers: one of the definition's, the page's (`ui`) or the old kit's. */
export const isCall = (op: string): boolean =>
  op in CALLS && !KIT_ANSWERS.has(op) && (op.startsWith("ui.") ? !ON_SOCKET.has(op) : COMPAT.has(op));
export type { AgentState };
