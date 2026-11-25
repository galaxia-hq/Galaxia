// The page's side of an app's panel (application_layer/app_kit/DESIGN.md, "Panels"; application_layer/app_kit/js/galaxia.js is
// the panel's side): an app's pane -- its iframe on the app's own origin (a port of its own: application_layer/dashboard/
// app_ports.py), with no head over it, and a small × over its top right corner that closes the panel (the list's row
// closes the app, attaches agents by its task, names it and moves it) -- and the bridge between them for what acts on
// the page: the panel's `galaxia.ui` calls come here by postMessage, from the app's origin only, and are answered as
// calls.ts says; and so do the old kit's calls (AgApp, deprecated), on to the dashboard's routes (/api/apps/...), which
// check them against the app's manifest. What the panel is told of the page (the theme, the agent in focus, the agents
// attached) goes back the same way. The rest of its calls, and its handlers' calls, go over its own connection to the
// dashboard (api/panel_socket.py): the page hands it a handler's call through the dashboard (`intent`).
// The layout (src/features/layout/app-panels.ts) keeps the pane among its others, as it keeps an actor's.
import { get, post } from "../../core/api/client";
import type { AppListed, Apps, Instance } from "../../core/api/types";
import { glyph } from "../../core/ui/glyphs";
import { stream, type Stream } from "../../core/api/stream";
import "./apps.css";
import { ANSWERS, isCall, STREAMS, uiServed } from "./calls";
import { PROTOCOL } from "./galaxia-calls.gen";
import { desktop, nativePanes, nativeSoon, stillDrawn, type NativePlace } from "./native";
import { THEME_VARS } from "./theme-vars";

/** The dashboard's theme, as a panel is told it (`galaxia.ui.theme`): its mode, and its colours. */
export interface AgTheme {
  mode: "light" | "dark";
  vars: Record<string, string>;
}
/** An app found, as the host lists it (/api/apps), and its open instance: as generated from the server's schema
 * (core/api/types.ts). */
export type AppInfo = AppListed;
export type { Instance } from "../../core/api/types";
export interface Selection {
  gatherer: string;
  channel: string;
}
type Listed = Apps;
/** What the page around a pane gives it. */
export interface PaneHooks {
  close: () => void;
  intent: (kind: string, data: Record<string, unknown>, from: AppPane) => Promise<void>;
  selection: () => Selection | null;
  /** The gatherer's actors, to attach: each one's channel and the name the list shows it by. */
  agents: (gatherer: string) => { channel: string; name: string }[];
  /** An actor as the page has it now (its status, whether its turn is over, what it asks, ...), else null. */
  agentState: (gatherer: string, channel: string) => AgentState | null;
  /** A message to an actor, as Chat sends one; its question answered, as Chat answers one. */
  send: (gatherer: string, channel: string, text: string) => Promise<unknown>;
  answer: (gatherer: string, channel: string, call: string, choice: unknown) => Promise<unknown>;
  interrupt: (gatherer: string, channel: string) => Promise<unknown>;
  /** The message box of an actor's pane focused, if one shows it (its keys taken back from a native page first). */
  focusAgent: (gatherer: string, channel: string) => void;
  /** The actors as the list shows them (an app asking `actors`): by gatherer, each one's name, avatar, folder and
   * status; and the dashboard's own folder and the home folder. */
  actors?: () => Actors;
  /** An app asking `message_actors`: a message to any actor of the gatherer, as Chat sends one ("gatherer": its
   * gatherer agent, started if it has none) -- the actor's channel; a new actor started on `harness` in `folder`, with
   * `text` its first message -- its channel; an actor shown in the pane in focus. */
  sendActor?: (gatherer: string, channel: string, text: string) => Promise<{ channel: string }>;
  startActor?: (
    gatherer: string,
    harness: string,
    folder: string,
    text: string,
    more?: { model?: string; name?: string },
  ) => Promise<{ channel: string }>;
  showActor?: (gatherer: string, channel: string) => Promise<unknown> | void;
  /** A press in its panel, which the page around it never hears: what floats over the page (a menu, Settings) closed. */
  pressed?: () => void;
  /** A link to something in an app (`ag://...`, the SDK's ag.links.open) opened, as a click on it in Chat opens it. */
  openLink?: (href: string, from: AppPane) => Promise<unknown> | void;
}
/** What a panel asking `actors` is told of them (the SDK's ag.actors). */
export interface Actors {
  gatherers: { name: string; agents: Record<string, unknown>[] }[];
  home_dir: string;
  cwd: string;
}
/** What a panel is told of an attached agent (the SDK's agents.state). */
export interface AgentState {
  channel?: string;
  status?: string;
  turn_over?: boolean;
  asking?: unknown;
  failing?: unknown;
  stopped?: unknown;
  session?: { session_id?: string; terminal?: boolean } | null;
  name?: string | null;
}
type Msg = Record<string, unknown> & { ag?: number; id?: number; op?: string };

let listed: Listed = { apps: [], broken: [], instances: [], attached: {} };

/** The apps found, read again (the gatherer's instances too, given one). */
export async function load(gatherer?: string): Promise<AppInfo[]> {
  try {
    listed = await get<Listed>("/api/apps" + (gatherer ? `?gatherer=${encodeURIComponent(gatherer)}` : ""));
  } catch {
    listed = { apps: [], broken: [], instances: [], attached: {} };
  }
  return listed.apps;
}
export const found = (): AppInfo[] => listed.apps;
export const named = (name: string): AppInfo | undefined => listed.apps.find((a) => a.name === name);

/** The app's instance for a gatherer and folder (the open one, where it has one per folder), `channel` attached (an
 * app that joins tasks). `reuse`: of an app with any number, one open at `folder` and in no task, if there is one. */
export const open = (app: string, gatherer: string, folder: string | null, channel?: string | null, reuse = false) =>
  post<Instance>("/api/apps/open", {
    app,
    gatherer,
    folder,
    ...(channel ? { channel } : {}),
    ...(reuse ? { reuse } : {}),
  });

/** The instance, if it is still open in its gatherer. */
export async function instanceOf(app: string, gatherer: string, id: string): Promise<Instance | null> {
  const got = await get<Listed>(`/api/apps?gatherer=${encodeURIComponent(gatherer)}`).catch(() => null);
  return (got && got.instances.find((i) => i.id === id && i.app === app)) || null;
}

/** The instances an agent (gatherer, channel) is attached to, as the host has them (read at most once a second). */
const attachedRead = new Map<string, { at: number; got: Promise<Listed | null> }>();
export async function attachedTo(gatherer: string, channel: string): Promise<Instance[]> {
  let r = attachedRead.get(gatherer);
  if (!r || Date.now() - r.at > 1000) {
    r = { at: Date.now(), got: get<Listed>(`/api/apps?gatherer=${encodeURIComponent(gatherer)}`).catch(() => null) };
    attachedRead.set(gatherer, r);
  }
  const got = await r.got;
  return got ? got.instances.filter((i) => (got.attached[i.id] || []).includes(channel)) : [];
}

/** An app whose manifest starts an agent of its own ([agent] start): a new instance in `cwd`, and a new actor there
 * (on `harness`) attached to it -> the instance and the actor's session. */
export const start = (app: string, gatherer: string, cwd: string, harness: string) =>
  post<{ instance: Instance; session: { session_id: string; gatherer: string } }>("/api/apps/start", {
    app,
    gatherer,
    cwd,
    harness,
  });

/** The app that takes an intent of `kind` (for open-file: a file of that media type): one that names the type first,
 * else one that takes any -- the first found of each. */
export function handler(kind: string, mediaType?: string): AppInfo | undefined {
  return handlers(kind, mediaType)[0];
}

/** Every app that takes an intent of `kind`, in the order they are asked: those that name the type first, then those
 * that take any. */
export function handlers(kind: string, mediaType?: string): AppInfo[] {
  const names = (t: string) =>
    mediaType !== undefined && (t === mediaType || (t.endsWith("/*") && mediaType.startsWith(t.slice(0, -1))));
  return [
    ...listed.apps.filter((a) => a.handles.some((h) => h.intent === kind && h.types.some(names))),
    ...listed.apps.filter((a) => a.handles.some((h) => h.intent === kind && !h.types.length)),
  ];
}

export function theme(): AgTheme {
  const root = document.documentElement;
  const css = getComputedStyle(root);
  const picked = root.dataset.theme;
  const mode: AgTheme["mode"] =
    picked === "dark" || picked === "light"
      ? picked
      : matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
  return {
    mode,
    vars: Object.fromEntries(THEME_VARS.map((v) => [v, css.getPropertyValue(v).trim()]).filter(([, x]) => x)),
  };
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls: string, text?: string): HTMLElementTagNameMap[K] {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}

/** What a pane is called (its label, as a head named it before panes had none): the app, then the user's name for it,
 * else its own title (not the app's name again), else its folder's name -- as the list names it (features/list/list.ts's
 * appShown). */
export function paneName(app: AppInfo, i: Instance): string {
  const title = i.title !== app.label ? i.title : "";
  const n = i.name || title || (i.folder || "").split("/").filter(Boolean).pop() || "";
  return n ? `${app.label} · ${n}` : app.label;
}

/** One app's pane: its frame, and the bridge to the panel in it. */

/** A handler's call for the panel (the definition's panel handlers), from the page's own name for it: a link to
 * something in the app opened (its `link`), one of its notices clicked (`notice_opened`), any other intent (`intent`) --
 * handed to the panel over its own connection, by the dashboard (/api/apps/handle: api/panel_socket.py). */
function handlerOf(kind: string, data: Record<string, unknown>): [string, Record<string, unknown>] {
  if (kind === "link") return ["link", data];
  if (kind === "notice") return ["notice_opened", { where: data.where ?? null, id: data.id }];
  return ["intent", { kind, data }];
}

/** One app's pane: its frame, and the bridge to the panel in it. */
export class AppPane {
  readonly node: HTMLElement;
  readonly frame: HTMLIFrameElement;
  /** Its panel's own connection to the dashboard (api/panel_socket.py), as the panel names it once it is open. */
  private conn = "";
  private base: Stream | null = null;
  private streams = new Map<number, () => void>(); // a stream the panel opened, by its call's id: how to close it
  private agentsSeen = new Set<() => void>(); // told each time its agents' states may have changed
  private attached: string[] = [];
  private ready = false;
  private held: [string, Record<string, unknown>][] = []; // intents for a panel whose connection is not open yet
  private readonly onMessage = (ev: MessageEvent) => this.take(ev);
  private readonly onTheme = () => requestAnimationFrame(() => this.push("theme", { value: theme() }));
  /** Where its panel asks a native page of its app kept (galaxia.ui.nativePlace), in the frame's own coordinates. */
  native: NativePlace | null = null;

  constructor(
    readonly app: AppInfo,
    public instance: Instance,
    readonly hooks: PaneHooks,
  ) {
    this.node = el("section", "app-pane");
    this.node.dataset.app = app.name;
    this.node.setAttribute("aria-label", paneName(app, instance));
    const q = new URLSearchParams({ gatherer: instance.gatherer, instance: instance.id, host: location.origin });
    this.frame = el("iframe", "app-frame");
    this.frame.src = `${app.origin}/?${q}`;
    this.frame.title = `${app.label}${instance.title ? ` · ${instance.title}` : ""}`;
    this.frame.setAttribute(
      "sandbox",
      "allow-scripts allow-same-origin allow-forms allow-popups allow-downloads allow-modals",
    );
    // a page of its own may go full screen (pdf.js's presentation mode), as one on the dashboard's origin may: another
    // origin is let only as `allow` says (WebKit says a check it fails as an error of the page's)
    this.frame.setAttribute("allow", "fullscreen");
    // its panel closed (the app left open): a small × over its frame's top right corner, which the panel keeps clear
    // (application_layer/app_kit/js/galaxia.js's --ag-corner)
    const x = el("button", "app-x");
    x.append(glyph("x", 16));
    x.type = "button";
    x.title = x.ariaLabel = `Close ${app.label} panel (app stays open)`;
    x.addEventListener("click", (ev) => {
      ev.stopPropagation();
      hooks.close();
    });
    this.node.append(this.frame, x);
    window.addEventListener("message", this.onMessage);
    window.addEventListener("ag-theme", this.onTheme); // the theme changed: told to the panel
  }

  /** What the old page asks of a pane (the layout's `call`): the theme, which it tells every pane of. */
  call(what: string): void {
    if (what === "theme") this.onTheme();
  }
  private lastActors = "";
  /** The page's actors changed: told to a panel that asks for them, if what it is told changed. */
  actorsChanged(): void {
    if (!this.app.capabilities?.actors || !this.hooks.actors) return;
    const now = this.hooks.actors();
    const sig = JSON.stringify(now);
    if (sig === this.lastActors) return;
    this.lastActors = sig;
    this.push("actors", { value: now });
  }
  selection(sel: Selection | null): void {
    this.push("selection", { value: sel });
  }
  /** An intent for the panel (a link to it, one of its notices clicked, any other): held until its connection is open
   * (a pane just opened for it), then handed to it over that connection -- to the handler its panel registers for it
   * (galaxia.js). */
  intent(kind: string, data: Record<string, unknown>): void {
    if (this.conn) this.handle(kind, data);
    else this.held.push([kind, data]);
  }
  private handle(kind: string, data: Record<string, unknown>): void {
    const [handler, args] = handlerOf(kind, data);
    post("/api/apps/handle", { ...this.where(), conn: this.conn, handler, args }).catch((e: unknown) =>
      console.error(`${this.app.label}: ${handler} not handed to its panel: ${(e as Error).message}`),
    );
  }

  destroy(): void {
    window.removeEventListener("message", this.onMessage);
    window.removeEventListener("ag-theme", this.onTheme);
    this.native = null;
    nativePanes.delete(this);
    nativeSoon();
    this.base?.close();
    for (const close of this.streams.values()) close();
    this.streams.clear();
    this.agentsSeen.clear();
  }

  private push(kind: string, body: Record<string, unknown>): void {
    if (!this.ready || !this.frame.contentWindow) return;
    this.frame.contentWindow.postMessage({ ag: 1, push: kind, ...body }, this.app.origin);
  }

  private reply(id: number | undefined, ok: boolean, value: unknown, error?: string): void {
    if (id === undefined || !this.frame.contentWindow) return;
    this.frame.contentWindow.postMessage({ ag: 1, re: id, ok, value, error }, this.app.origin);
  }

  /** The app, the instance's group and its id: what the dashboard's /api/apps routes name an instance by. */
  where(): { app: string; gatherer: string; instance: string } {
    return { app: this.app.name, gatherer: this.instance.gatherer, instance: this.instance.id };
  }
  at(): { gatherer: string; instance: string } {
    return { gatherer: this.instance.gatherer, instance: this.instance.id };
  }

  private take(ev: MessageEvent): void {
    if (ev.source !== this.frame.contentWindow || ev.origin !== this.app.origin) return;
    const m = ev.data as Msg;
    if (!m || m.ag !== 1 || typeof m.op !== "string") return;
    const args = (m.args && typeof m.args === "object" ? m.args : {}) as Record<string, unknown>;
    const answered = m.stream
      ? Promise.resolve().then(() => this.openStream(Number(m.id), m.op as string, args))
      : Promise.resolve().then(() => this.answer(m.op as string, args));
    answered.then(
      (v) => {
        this.reply(m.id, true, v ?? null);
        if (m.op === "_ready") for (const [kind, data] of this.held.splice(0)) this.handle(kind, data);
      },
      (e: unknown) => this.reply(m.id, false, null, String((e as Error).message || e)),
    );
  }

  /** A call of the panel's: the definition's (calls.ts answers it), or the kit's own ("_..."). */
  private answer(op: string, a: Record<string, unknown>): unknown {
    if (isCall(op) && ANSWERS[op]) return ANSWERS[op](this, a);
    switch (op) {
      case "_hello":
        return this.hello();
      case "_ready": // its own connection open: its id, to hand it what is asked of it; its backend's word followed
        this.conn = String(a.conn || "");
        this.openBase();
        return null;
      case "_close":
        this.streams.get(Number(a.stream))?.();
        this.streams.delete(Number(a.stream));
        return null;
      case "_drawn":
        stillDrawn(String(a.target || ""));
        return null;
      case "_pressed":
        this.hooks.pressed?.();
        return null;
      case "_key":
        document.dispatchEvent(
          new KeyboardEvent("keydown", {
            key: String(a.key),
            code: String(a.code || ""),
            metaKey: !!a.meta,
            ctrlKey: !!a.ctrl,
            shiftKey: !!a.shift,
            altKey: !!a.alt,
            bubbles: true,
            cancelable: true,
          }),
        );
        return null;
      default:
        throw new Error(`${op}: no such call`);
    }
  }

  /** A stream the panel asked for: its items pushed as they come, until either side ends it. */
  private openStream(id: number, op: string, a: Record<string, unknown>): null {
    const open = isCall(op) ? STREAMS[op] : undefined;
    if (!open) throw new Error(`${op}: no such stream`);
    let over = false;
    const close = open(
      this,
      a,
      (value) => {
        if (!over) this.push("item", { stream: id, value });
      },
      (error) => {
        if (over) return;
        over = true;
        this.streams.delete(id);
        this.push("end", { stream: id, error: error || null });
      },
    );
    if (over) close();
    else
      this.streams.set(id, () => {
        over = true;
        close();
      });
    return null;
  }

  /** The panel connected: what it is bound to, and what the page has now for it. */
  private hello(): unknown {
    this.ready = true;
    const w = this.where();
    return {
      protocol: PROTOCOL,
      instance: {
        app: w.app,
        label: this.app.label,
        group: w.gatherer,
        id: w.instance,
        title: this.instance.title,
        folder: this.instance.folder,
      },
      attached: this.attached,
      native: !!desktop() && !!this.app.capabilities?.native_view,
      spelling: !!desktop()?.spelling,
      calls: uiServed(this.app), // (its kit's galaxia.has: the `ui` calls served here)
      states: this.statesOf(false),
      selection: this.hooks.selection(),
      theme: theme(),
      actors: this.app.capabilities?.actors && this.hooks.actors ? this.hooks.actors() : null,
    };
  }

  /** The page's own stream of the instance's word: its name and the agents attached to it, told to the panel too.
   * (What its backend tells its panels, and a tool its panel answers, reach the panel over its own connection.) Open
   * once that connection is, while the pane is. */
  private openBase(): void {
    if (this.base) return;
    const p = new URLSearchParams({ ...this.where(), types: "", messages: "1" });
    const s = stream(`/api/apps/stream?${p}`);
    s.addEventListener("message", (ev) => {
      const value = JSON.parse((ev as MessageEvent).data);
      if (!value || value.ag !== "instance") return;
      if (typeof value.name === "string") {
        this.instance = { ...this.instance, name: value.name };
        this.node.setAttribute("aria-label", paneName(this.app, this.instance));
      }
      this.setAttached(value.attached || []);
    });
    this.base = s;
  }

  private setAttached(now: string[]): void {
    const changed = now.join("\n") !== this.attached.join("\n");
    this.attached = now;
    if (changed) this.push("attached", { value: now });
    this.agentsChanged();
  }

  /** The agents attached to it, as it was last told. */
  agents(): string[] {
    return [...this.attached];
  }

  /** A native page's still picture for its panel (the desktop app's, while something covers it), or none. */
  still(target: string, url: string | null): void {
    this.push("still", { value: { target, url } });
  }

  /** A channel a panel names, if it is one of its attached agents' (or a codex agent's thread its channel became);
   * else null. */
  attachedAs(channel: unknown): string | null {
    const ch = String(channel || "");
    if (this.attached.includes(ch)) return ch;
    const now = this.attached.find((c) => this.hooks.agentState(this.instance.gatherer, c)?.channel === ch);
    return now ? ch : null;
  }
  /** As `attachedAs`, refused if it is none. */
  mine(channel: unknown): string {
    const ch = this.attachedAs(channel);
    if (ch === null) throw new Error(`${String(channel || "")}: not an agent attached to this ${this.app.label}`);
    return ch;
  }

  /** Its agents' states, as the page has them now: those attached; `all`, every agent of its group. */
  statesOf(all: boolean): Record<string, AgentState> {
    const g = this.instance.gatherer;
    const chans = all ? this.hooks.agents(g).map((a) => a.channel) : this.attached;
    const out: Record<string, AgentState> = {};
    for (const c of chans) {
      const s = this.hooks.agentState(g, c);
      if (s) out[c] = s;
    }
    return out;
  }
  /** `fn` told each time its agents' states may have changed, until what this returns is called. */
  onAgents(fn: () => void): () => void {
    this.agentsSeen.add(fn);
    return () => this.agentsSeen.delete(fn);
  }
  /** The page's actors changed: each stream of its agents' states looks again (calls.ts's `agents.states`). */
  agentsChanged(): void {
    for (const fn of [...this.agentsSeen]) fn();
  }

  /** Its agents, as the host has them now: read again and given (the page opens the first below it). A panel that
   * connected before the read came back was told the agents known then (none, for a pane just made: its hello comes
   * as soon as its frame loads), and the host's stream tells only of agents attached or detached later -- so a list
   * that differs is told it here, as that stream tells it. */
  async refresh(): Promise<string[]> {
    const got = await get<Listed>(`/api/apps?gatherer=${encodeURIComponent(this.instance.gatherer)}`).catch(() => null);
    if (got) this.setAttached(got.attached[this.instance.id] || []);
    return [...this.attached];
  }
}
