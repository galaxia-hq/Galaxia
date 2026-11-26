// The page's side of an app's panel (DESIGN.md, "Apps: the platform"; frontend/packages/kit/src/galaxia.js is
// the panel's side): an app's pane -- its iframe on the app's own origin (a port of its own: application_layer/server/
// app_ports.py), with no head over it, and a small × over its top right corner that closes the panel (the list's row
// closes the app, attaches agents by its task, names it and moves it) -- and the bridge between them for what acts on
// the page: the panel's `galaxia.ui` calls come here by postMessage, from the app's origin only, and are answered as
// calls.ts says. What the panel is told of the page (the theme, the agent in focus, the group's actors, a native page's
// still picture) goes back the same way. The rest of its calls, and its handlers' calls, go over its own connection to
// the dashboard (api/panel_socket.py): the page hands it a handler's call through the dashboard (`intent`).
// The layout (src/features/layout/app-panels.ts) keeps the pane among its others, as it keeps an actor's -- and
// MINIMIZES it by the rules an actor's pane is minimized by (features/layout/mins.ts; protocol 1.3), telling it so here
// (`minimized`): its panel told its mode (ui.mode), and drawn either in its own small form (its manifest's `[panel]
// compact`: its frame as tall as it asks, ui.compact_height) or, any other, as the page's one-line bar -- the app's
// mark, its name, its notices' count -- its frame kept as it is but not drawn, so whole again at once; the way back
// and its × beside either. Its button (beside its ×, where it can be minimized) and its own ask (ui.set_mode) go to
// the layout. Its POPUPS (ui.popup) are popups.ts's.
import { MARK, PROTOCOL } from "@galaxia/protocol";
import { get, post } from "../../core/api/client";
import { contributions, type Offered } from "../../core/features";
import type { AppListed, Apps, Instance } from "../../core/api/types";
import { glyph } from "@galaxia/ui/glyphs";
import { stream, type Stream } from "../../core/api/stream";
import "./apps.css";
import { ANSWERS, isCall, uiServed } from "./calls";
import { checked, isShell, SHELL, SHELL_STREAMS, shellServed } from "./shell-calls";
import { dragEnd, dragMove, openPanes, type DragItem } from "./drag";
import { desktop, nativePanes, nativeSoon, type NativePlace } from "./native";
import { anchorHovered, closeById, closePopupOf, pageKey, panelGone, panelOpened, pressedIn, WithPort } from "./popups";
import { paneTheme, theme, type AgTheme } from "./theme-vars";

export { theme, type AgTheme };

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
  /** An actor as the page has it now (its status, whether its turn is over, what it asks, ...), else null. */
  agentState: (gatherer: string, channel: string) => AgentState | null;
  /** The message box of an actor's pane focused, if one shows it (its keys taken back from a native page first). */
  focusAgent: (gatherer: string, channel: string) => void;
  /** The actors as the list shows them (an app asking `actors`): by gatherer, each one's name, avatar, folder and
   * status; and the dashboard's own folder and the home folder. */
  actors?: () => Actors;
  /** An actor shown in the pane in focus (an app asking `message_actors`: ui.show). */
  showActor?: (gatherer: string, channel: string) => Promise<unknown> | void;
  /** A press in its panel, which the page around it never hears: what floats over the page (a menu, Settings) closed. */
  pressed?: () => void;
  /** A link to something in an app (`ag://...`, the panel's galaxia.ui.link) opened, as a click on it in Chat opens it. */
  openLink?: (href: string, from: AppPane) => Promise<unknown> | void;
  /** The panel minimized (`on`), or whole again, with those beside it, where the layout lets it be (its button, its
   * bar, its own ask): whether it is minimized now. None: never (a phone's width). */
  setMin?: (on: boolean) => boolean;
  /** Its instance's notifications open, how many: on its bar, minimized. */
  notices?: () => number;
  /** Its instance closed elsewhere -- by its app itself (galaxia's instances.close), another page -- not by a move of
   * its group, which shows it anew itself: its panel gone, as the reader's × closes it. */
  closed?: () => void;
  /** AN AGENT PANE's (a panel of the app whose manifest's [panel] slot is "agent": Chat's): the pane it draws as the page
   * has it -- its agent, the view picked, whether it can be minimized, whether it is alone (ui.pane's item). */
  pane?: () => PaneSaid;
  /** The view picked in it (ui.set_view): kept with the pane by the layout. */
  setView?: (view: string) => void;
  /** The page shim (apps/chat's frame/shim.ts): a word on the page's status line ("_say"), and the installed apps'
   * [asked], their labels and marks, for a message an app wrote ("apps_said"), until notify and contributions (step 5). */
  say?: (text: string) => void;
  appsSaid?: () => unknown[];
  /** Its pane moved by its head, as a panel's head moves one (ui.move): a drag begun, at (x, y) of the page's, dropped
   * there (`alt` held), given up; its menu at (x, y) -> whether it can go anywhere (dropped: whether a drop took it). */
  move?: (what: string, x: number, y: number, alt: boolean) => boolean;
  /** (1.4) Its frame's menu -- what apps offer on it (the contribution point "panel") -- hung from `button` (`key`). */
  menu?: (button: HTMLElement, head: string, items: Offered[], key: string) => void;
  /** (1.4) A slot's panel (the layout's slots.ts): the corner's height, as its app asks it -> the height given. */
  slotHeight?: (px: number) => number;
  /** (1.4) What its panel dragged (ui.drag) let go on the page itself: an actor shown, a link or a file opened, as a
   * click on it would -> whether the page took it. */
  dropOnPage?: (item: DragItem, from: AppPane) => Promise<boolean> | boolean;
}
/** An agent pane as the page tells its panel (ui.pane's item). */
export interface PaneSaid {
  group: string | null;
  channel: string | null;
  view: string | null;
  minimizable: boolean;
  alone: boolean;
  focused: boolean;
  top: boolean;
}
/** The routes of the dashboard's an agent pane reads through the page shim until Chat's backend serves them (GET, or POST
 * with a body): the History view's records, the reader's own chat views. */
const SHIM_ROUTES = /^\/api\/(extracts|views|history\/record|history\/delete)(\?|$)/;
/** A panel's own small form's height (ui.compact_height), the least and the most the page gives it, and before it says. */
export const COMPACT = { least: 28, most: 240, first: 48 } as const;
/** What the page's buttons over a panel's top right corner cover: its × alone; its minimize button too; (1.4) its
 * frame's menu ("⋯"), where apps offer something on it, a button more. */
const CORNER = { x: 40, both: 72, more: 32 } as const;
/** What a panel asking `actors` is told of them (galaxia.ui.actors). */
export interface Actors {
  gatherers: { name: string; agents: Record<string, unknown>[] }[];
  home_dir: string;
  cwd: string;
}
/** An actor as the page has it (PaneHooks' agentState): whether one is there, for ui.show. */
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
type Msg = Record<string, unknown> & { ag?: number; id?: number; op?: string; stream?: boolean };

export {
  load,
  readYet,
  found,
  slotted,
  inSlot,
  loaded,
  named,
  open,
  instanceOf,
  attachedTo,
  start,
  handler,
  handlers,
} from "./found";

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
  private attached: string[] = [];
  private ready = false;
  private held: [string, Record<string, unknown>][] = []; // intents for a panel whose connection is not open yet
  /** its streams of the page's open (the system tier's layout.watch, notify.system), by its id: what stops each */
  private readonly streams = new Map<number, () => void>();
  private readonly onMessage = (ev: MessageEvent) => this.take(ev);
  private readonly onTheme = () => requestAnimationFrame(() => this.push("theme", { value: this.themeNow() }));
  /** The theme it is told: an agent pane's with how an actor at work is drawn (the system tier's ui.theme). */
  private themeNow(): AgTheme {
    return this.agentPane ? paneTheme() : theme();
  }
  /** Where its panel asks a native page of its app kept (galaxia.ui.nativePlace), in the frame's own coordinates. */
  native: NativePlace | null = null;
  /** MINIMIZED, as the layout last said (`minimized`), and whether it can be; its small form's height. */
  private mini = false;
  private compactPx: number = COMPACT.first;
  private told = { mode: "whole", corner: CORNER.x as number };
  private readonly minBtn: HTMLButtonElement;
  private miniBar: HTMLElement | null = null;
  /** An agent pane's (its app's manifest's [panel] slot "agent": Chat's): bound to no instance, told the pane it draws
   * (`paneChanged`); its head, its × and its small form its own -- none of the page's drawn over it. */
  readonly agentPane: boolean;
  private toldPane = "";
  /** (1.4) Its frame's menu's button ("⋯"): shown while apps offer something on it (the contribution point "panel"). */
  private readonly moreBtn: HTMLButtonElement;
  private canMin = false;
  private readonly offChange: () => void;
  /** (1.4) Its panel takes what is dropped on it (it registered a `drop` handler: galaxia.ui.onDrop). */
  takesDrops = false;

  constructor(
    readonly app: AppInfo,
    public instance: Instance,
    readonly hooks: PaneHooks,
  ) {
    this.agentPane = app.slot === "agent";
    this.node = el("section", "app-pane");
    this.node.dataset.app = app.name;
    if (this.agentPane) this.node.classList.add("agent-pane");
    this.node.setAttribute("aria-label", paneName(app, instance));
    const q = this.agentPane
      ? new URLSearchParams({ host: location.origin }) // (bound to no instance: its pane's agent told it)
      : new URLSearchParams({ gatherer: instance.gatherer, instance: instance.id, host: location.origin });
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
    // (frontend/packages/kit/src/galaxia.js's --ag-corner)
    const x = el("button", "app-x");
    x.append(glyph("x", 16));
    x.type = "button";
    x.title = x.ariaLabel = `Close ${app.label} panel (app stays open)`;
    x.addEventListener("click", (ev) => {
      ev.stopPropagation();
      hooks.close();
    });
    // minimized by its button, beside its ×, where the layout lets it be (as an actor's pane's: "Minimize the chat")
    this.minBtn = el("button", "app-min");
    this.minBtn.append(glyph("minimize", 16));
    this.minBtn.type = "button";
    this.minBtn.title = this.minBtn.ariaLabel = `Minimize ${app.label}`;
    this.minBtn.hidden = true;
    this.minBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      hooks.setMin?.(true);
    });
    this.moreBtn = el("button", "app-more");
    this.moreBtn.type = "button";
    this.moreBtn.title = this.moreBtn.ariaLabel = `Apps' commands for ${app.label}`;
    this.moreBtn.hidden = true;
    this.moreBtn.append(contributions.icon?.("list", 15) || document.createTextNode("⋯"));
    this.moreBtn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const items = this.offered();
      if (items.length) hooks.menu?.(this.moreBtn, paneName(app, this.instance), items, `panel:${this.instance.id}`);
    });
    this.node.style.setProperty("--compact-h", `${this.compactPx}px`);
    if (this.agentPane) {
      // an agent pane draws its head, its × and its minimize button itself (Chat's): none of the page's over it
      this.told.corner = 0;
      this.node.append(this.frame);
    } else this.node.append(this.frame, this.moreBtn, this.minBtn, x);
    this.offChange = contributions.onChange?.(() => this.drawMore()) || (() => {});
    openPanes.add(this);
    this.drawMore(); // (what apps offer on it now)
    // (1.4) the page's own drags onto its panel, if it takes drops: drag.ts's, by where the pointer is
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
    if ((!this.app.capabilities?.actors && !this.agentPane) || !this.hooks.actors) return;
    const now = this.hooks.actors();
    const sig = JSON.stringify(now);
    if (sig === this.lastActors) return;
    this.lastActors = sig;
    this.push("actors", { value: now });
  }
  selection(sel: Selection | null): void {
    this.push("selection", { value: sel });
  }
  /** An agent pane's: the pane it draws as the page has it now told to its panel, if that changed (ui.pane). */
  paneChanged(): void {
    if (!this.agentPane || !this.hooks.pane) return;
    const now = this.hooks.pane(),
      sig = JSON.stringify(now);
    if (sig === this.toldPane) return;
    this.toldPane = sig;
    this.push("pane", { value: now });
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

  /** (1.4) What apps offer on its frame: their [[menus]] at "panel" whose `when` holds of it (`app`, the app whose
   * panel it is; `own`, the offering app's own), each given the panel ({app, instance, group}) alone. */
  offered(): Offered[] {
    if (!contributions.at) return [];
    const name = this.app.name;
    return contributions.at("panel", (by) => ({ app: name, own: by === name }), {
      app: name,
      instance: this.instance.id,
      group: this.instance.gatherer,
    });
  }
  /** Its "⋯" shown or not, as apps offer something on it now; what the page's buttons cover told the panel. */
  drawMore(): void {
    const any = !this.mini && !this.agentPane && this.offered().length > 0; // (an agent pane: none of the page's)
    this.moreBtn.hidden = !any;
    this.node.classList.toggle("min-shown", !this.minBtn.hidden);
    this.tellCorner();
  }
  private tellCorner(): void {
    const corner =
      this.mini || this.agentPane
        ? 0
        : (this.canMin ? CORNER.both : CORNER.x) + (this.moreBtn.hidden ? 0 : CORNER.more);
    if (corner !== this.told.corner) this.push("corner", { value: corner });
    this.told = { ...this.told, corner };
  }

  /** (1.4) `item` dropped on its panel at (`x`, `y`), its own coordinates: handed to its `drop` handler over its own
   * connection (through the dashboard) -> whether it took it. */
  async drop(item: DragItem, x: number, y: number): Promise<boolean> {
    if (!this.conn) return false;
    const got = await post<{ value?: unknown }>("/api/apps/handle", {
      ...this.where(),
      conn: this.conn,
      handler: "drop",
      args: { item, x: Math.round(x), y: Math.round(y) },
    });
    return got?.value === true;
  }

  destroy(): void {
    this.offChange();
    openPanes.delete(this);
    panelGone(this); // (its popup closed)
    window.removeEventListener("message", this.onMessage);
    window.removeEventListener("ag-theme", this.onTheme);
    this.native = null;
    nativePanes.delete(this);
    nativeSoon();
    this.base?.close();
    for (const stop of [...this.streams.values()]) stop();
    this.streams.clear();
  }

  private push(kind: string, body: Record<string, unknown>): void {
    if (!this.ready || !this.frame.contentWindow) return;
    this.frame.contentWindow.postMessage({ ag: MARK, push: kind, ...body }, this.app.origin);
  }

  private reply(id: number | undefined, ok: boolean, value: unknown, error?: string, kind?: string): void {
    if (id === undefined || !this.frame.contentWindow) return;
    if (value instanceof WithPort) {
      // (a popup's answer: the panel's end of their port handed with it)
      this.frame.contentWindow.postMessage({ ag: MARK, re: id, ok, value: value.value }, this.app.origin, [value.port]);
      return;
    }
    this.frame.contentWindow.postMessage(
      { ag: MARK, re: id, ok, value, error, ...(kind ? { kind } : {}) },
      this.app.origin,
    );
  }

  /** A stream of the page's the panel opened (@galaxia/protocol's PageCalls.stream): checked, then its items sent as
   * they come until it ends -- the page's side ending it says so, refused or failed by its kind -- or the panel closes
   * it (`_close`), or the pane goes. */
  private openStream(id: number | undefined, op: string, a: Record<string, unknown>): void {
    if (id === undefined) return;
    const send = (m: Record<string, unknown>) =>
      this.frame.contentWindow?.postMessage({ ag: MARK, re: id, ...m }, this.app.origin);
    let over = false;
    const end = (e: Error | null) => {
      if (over) return;
      over = true;
      this.streams.delete(id);
      send({ end: true, ...(e ? { error: e.message, kind: (e as { kind?: string }).kind || "refused" } : {}) });
    };
    try {
      const fn = SHELL_STREAMS[op];
      if (!fn) throw Object.assign(new Error(`${op}: no stream of the page's`), { kind: "not_found" });
      checked(this, op, a);
      const stop = fn(this, a, (v) => !over && send({ item: v }), end);
      if (over) stop();
      else
        this.streams.set(id, () => {
          over = true;
          stop();
        });
    } catch (e) {
      end(e as Error);
    }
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
    if (!m || m.ag !== MARK || typeof m.op !== "string") return;
    const args = (m.args && typeof m.args === "object" ? m.args : {}) as Record<string, unknown>;
    if (m.stream) return this.openStream(m.id, m.op, args);
    Promise.resolve()
      .then(() => this.answer(m.op as string, args))
      .then(
        (v) => {
          this.reply(m.id, true, v ?? null);
          if (m.op === "_ready") for (const [kind, data] of this.held.splice(0)) this.handle(kind, data);
          if (m.op === "_hello" && this.agentPane) this.push("apps_said", { value: this.hooks.appsSaid?.() || [] });
        },
        (e: unknown) =>
          this.reply(m.id, false, null, String((e as Error).message || e), (e as { kind?: string })?.kind),
      );
  }

  /** A call of the panel's: the definition's (calls.ts answers it), or the kit's own ("_..."). */
  private answer(op: string, a: Record<string, unknown>): unknown {
    if (isCall(op) && ANSWERS[op]) return ANSWERS[op](this, a);
    if (isShell(op) && SHELL[op]) {
      checked(this, op, a); // (the system tier's of the page's: an app of Galaxia's own asking its capability)
      return SHELL[op](this, a);
    }
    switch (op) {
      case "_hello":
        return this.hello();
      case "_ready": // its own connection open: its id, to hand it what is asked of it; its backend's word followed
        this.conn = String(a.conn || "");
        if (!this.agentPane) this.openBase(); // (an agent pane's is bound to no instance)
        return null;
      case "_say": // the page shim's (an agent pane's): a word on the page's status line
        if (!this.agentPane) throw new Error(`${op}: no such call`);
        this.hooks.say?.(String(a.text ?? ""));
        return null;
      case "_route": // the page shim's: a route of the dashboard's read for it, its answer pushed back ("routed")
        if (!this.agentPane) throw new Error(`${op}: no such call`);
        this.route(Number(a.id), String(a.path || ""), a.body);
        return null;
      case "_pressed": // (a press on its popup's anchor leaves the popup open)
        pressedIn(this, Number(a.x ?? -1), Number(a.y ?? -1));
        this.hooks.pressed?.();
        return null;
      case "_key":
        pageKey(a);
        return null;
      case "_drops": // (1.4) its panel takes drops now (galaxia.ui.onDrop)
        this.takesDrops = !!a.on;
        this.node.classList.toggle("takes-drops", this.takesDrops);
        return null;
      case "_drag": // the pointer of its drag (ui.drag), as it moves
        return dragMove(this, a);
      case "_drag_end": // let go, or given up: where it went
        return dragEnd(this, a);
      case "_popup_hover": // a hover popup's: the pointer on its anchor, or not
        anchorHovered(this, String(a.id), !!a.on);
        return null;
      case "_popup_close":
        closeById(this, String(a.id));
        return null;
      case "_close": // a stream of the page's no longer wanted
        this.streams.get(Number(a.id))?.();
        this.streams.delete(Number(a.id));
        return null;
      default:
        throw new Error(`${op}: no such call`);
    }
  }

  /** The page shim's route (an agent pane's): one of SHIM_ROUTES, read on the page's origin, its answer pushed back. */
  private route(id: number, path: string, body: unknown): void {
    const said = (value: Record<string, unknown>) => this.push("routed", { value: { id, ...value } });
    if (!SHIM_ROUTES.test(path)) return said({ ok: false, error: `${path}: not a route the page reads for a panel` });
    (body === undefined ? get(path) : post(path, body)).then(
      (value) => said({ ok: true, value }),
      (e: unknown) => said({ ok: false, error: String((e as Error).message || e) }),
    );
  }

  /** The panel connected: what it is bound to, and what the page has now for it. */
  private hello(): unknown {
    this.ready = true;
    panelOpened(this); // (a frame of its popup page kept ready, an app that has popups)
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
      native: !!desktop() && !!this.app.capabilities?.native_view,
      spelling: !!desktop()?.spelling,
      calls: [...uiServed(this.app), ...shellServed(this.app)], // (its kit's galaxia.has: the `ui` calls served
      // here, and the system tier's of the page's to an app of Galaxia's own)
      selection: this.hooks.selection(),
      theme: this.themeNow(),
      actors: (this.app.capabilities?.actors || this.agentPane) && this.hooks.actors ? this.hooks.actors() : null,
      mode: this.told.mode,
      corner: this.told.corner,
      ...(this.agentPane ? { pane: this.paneNow() } : {}),
    };
  }
  /** An agent pane's pane as it is told now (ui.pane's first item). */
  private paneNow(): PaneSaid | null {
    const now = this.hooks.pane ? this.hooks.pane() : null;
    this.toldPane = JSON.stringify(now);
    return now;
  }

  // ---- MINIMIZED (protocol 1.3: the layout's rules, features/layout/mins.ts)

  /** The layout's word: minimized now (`on`), or whole; able to be (`can`), or not -- drawn so, and its panel told its
   * mode, and what the page's buttons cover of its corner. Minimized, its popup goes. */
  minimized(on: boolean, can: boolean): void {
    this.mini = on;
    this.node.classList.toggle("mini", on);
    this.node.classList.toggle("compact", on && !!this.app.compact);
    this.minBtn.hidden = on || !can || this.agentPane;
    this.drawMini();
    if (on) closePopupOf(this, "gone");
    this.canMin = can;
    const mode = on ? "compact" : "whole";
    this.paneChanged(); // (an agent pane: whether it can be minimized, told with its pane)
    if (mode !== this.told.mode) this.push("mode", { value: mode });
    this.told = { ...this.told, mode };
    this.drawMore(); // (its "⋯" and the corner the page's buttons cover)
  }
  /** The height its own small form needs (ui.compact_height) -> the height it is given, clamped. */
  compact(px: number): number {
    if (this.app.slot === "corner" && this.hooks.slotHeight) return this.hooks.slotHeight(px); // (1.4: its height)
    if (!this.app.compact)
      throw new Error(`${this.app.label}'s manifest says no [panel] compact: minimized, the page shows its bar`);
    if (!Number.isFinite(px)) throw new Error("ui.compact_height: a number of pixels");
    this.compactPx = Math.round(Math.min(COMPACT.most, Math.max(COMPACT.least, px)));
    this.node.style.setProperty("--compact-h", `${this.compactPx}px`); // (placed again as it changes: place.ts)
    return this.compactPx;
  }
  /** Whole or minimized, as the panel asks (ui.set_mode), where the layout lets it be -> the mode it has now. */
  askMode(mode: string): string {
    if (mode !== "whole" && mode !== "compact") throw new Error('ui.set_mode: "whole" or "compact"');
    const on = this.hooks.setMin ? this.hooks.setMin(mode === "compact") : false;
    return on ? "compact" : "whole";
  }
  /** Its minimized form's own parts, drawn (again: its notices changed) -- the page's bar, for an app with no small form
   * of its own: its mark, its name and its notices' count, pressed to show it whole; and either way, the way back and
   * its ×, at its right. None, whole. */
  drawMini(): void {
    if (!this.mini || this.agentPane) {
      this.miniBar?.remove();
      this.miniBar = null;
      return;
    }
    const bar = this.miniBar || el("div", "app-mini");
    const whole = () => this.hooks.setMin?.(false);
    const parts: HTMLElement[] = [];
    if (!this.app.compact) {
      const say = el("button", "app-mini-say");
      say.type = "button";
      say.title = `Show ${this.app.label} again`;
      const mark = this.app.mark
        ? Object.assign(el("img", "app-mini-mark"), {
            src: `/apps/mark/${encodeURIComponent(this.app.name)}.svg`,
            alt: "",
            draggable: false,
          })
        : el("span", "app-mini-mark", (this.app.label || this.app.name).slice(0, 1).toUpperCase());
      const n = this.hooks.notices?.() || 0;
      say.append(mark, el("span", "app-mini-name", paneName(this.app, this.instance)));
      if (n) {
        const count = el("span", "app-mini-count", String(n));
        count.title = `${n} notification${n === 1 ? "" : "s"}`;
        say.append(count);
      }
      say.addEventListener("click", whole);
      parts.push(say);
    }
    const back = el("button", "app-mini-back");
    back.type = "button";
    back.title = back.ariaLabel = `Show ${this.app.label} again`;
    back.append(glyph("restore", 14));
    back.addEventListener("click", whole);
    const x = el("button", "app-mini-x");
    x.type = "button";
    x.title = x.ariaLabel = `Close ${this.app.label} panel (app stays open)`;
    x.append(glyph("x", 16));
    x.addEventListener("click", () => this.hooks.close());
    bar.replaceChildren(...parts, back, x);
    if (!this.miniBar) this.node.append(bar);
    this.miniBar = bar;
  }

  // ---- POPUPS (protocol 1.3: popups.ts)

  /** A popup of its own placed again, or closed: told its panel (its handle's events). */
  popupSaid(v: Record<string, unknown>): void {
    this.push("popup", { value: v });
  }
  /** A call of its popup's page answered as its own (popups.ts's THROUGH_OPENER: what acts on the page). */
  answerFor(op: string, a: Record<string, unknown>): unknown {
    if (!isCall(op) || !ANSWERS[op]) throw new Error(`${op}: no such call`);
    return ANSWERS[op](this, a);
  }

  /** The page's own stream of the instance's word: its name and the agents attached to it. (What its backend tells
   * its panels, and a tool its panel answers, reach the panel over its own connection.) Open once that connection is,
   * while the pane is. */
  private openBase(): void {
    if (this.base) return;
    const p = new URLSearchParams({ ...this.where(), types: "", messages: "1" });
    const s = stream(`/api/apps/stream?${p}`);
    s.addEventListener("message", (ev) => {
      const value = JSON.parse((ev as MessageEvent).data);
      if (!value || value.ag !== "instance") return;
      if (value.closed && value.closed !== "group") return this.hooks.closed?.(); // (a group's merge: its move's)
      if (typeof value.name === "string") {
        this.instance = { ...this.instance, name: value.name };
        this.node.setAttribute("aria-label", paneName(this.app, this.instance));
      }
      this.attached = value.attached || [];
    });
    this.base = s;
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

  /** Its agents, as the host has them now: read again and kept (the page opens the first below it) -- the host's
   * stream tells only of agents attached or detached later. */
  async refresh(): Promise<string[]> {
    const got = await get<Listed>(`/api/apps?gatherer=${encodeURIComponent(this.instance.gatherer)}`).catch(() => null);
    if (got) this.attached = got.attached[this.instance.id] || [];
    return [...this.attached];
  }
}
