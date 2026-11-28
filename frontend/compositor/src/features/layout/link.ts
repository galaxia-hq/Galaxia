// WHAT THE LAYOUT TAKES FROM THE PAGE AROUND IT: the page's core and shell (its state, its helpers, its data, the
// panes' views) and the other features' own (the list, the apps' host, Chat's), which a feature may not
// import (application_layer/server/DESIGN.md's Rules). src/app/links/layout.ts hands them over as the page starts (setLayoutPage,
// from app/start.ts, before any module starts), each a module's namespace, so a value one of them changes later (the
// list's mode, the row being dragged) is read as it is then; what the layout reads of each is typed here, and nothing
// else.
import { statusOf as homeStatusOf } from "./home";
import { homeDrawn } from "./home-drawn";
import type { Offered } from "../../core/features/contributions";
import type { PaneParts } from "./pane";
import type { Actor, AppFrame, AppManifest, At, Gatherer, Instance, Pane, Panes, PageState, Status } from "./types";

/** An app's panel's hooks into the page (features/apps/host.ts's PaneHooks), as the layout fills them. */
export interface AppFrameHooks {
  close: () => void;
  intent: (kind: string, data: Record<string, unknown>, from: { instance: Instance }) => Promise<void>;
  openLink: (href: string, from: { instance: Instance }) => Promise<unknown> | void;
  selection: () => { gatherer: string; channel: string } | null;
  agentState: (g: string, c: string) => Record<string, unknown> | null;
  focusAgent: (g: string, c: string) => void;
  actors: () => {
    gatherers: { name: string; agents: Record<string, unknown>[] }[];
    home_dir: string;
    cwd: string;
  };
  showActor: (g: string, c: string) => Promise<unknown> | void;
  /** its instance closed elsewhere (its app itself, another page): its panel closed here (apps/host.ts's PaneHooks) */
  closed?: () => void;
  pressed: () => void;
  /** Minimized (`on`), or whole again, with the panels beside it, where the layout lets it be: whether it is now. */
  setMin?: (on: boolean) => boolean;
  /** Its instance's notifications open, how many (on its bar, minimized). */
  notices?: () => number;
  /** An agent pane's (chat-frames.ts): its pane as told to its panel, its view picked, the page shim's. */
  pane?: () => {
    group: string | null;
    channel: string | null;
    view: string | null;
    minimizable: boolean;
    alone: boolean;
    focused: boolean;
    top: boolean;
    apps: string[];
    narrow: boolean;
  };
  setView?: (view: string) => void;
  setOpened?: (on: boolean) => void;
  appsSaid?: () => unknown[];
  move?: (what: string, x: number, y: number, alt: boolean) => boolean;
  /** (1.4) Its frame's menu -- what apps offer on it (the contribution point "panel") -- hung from `button` (its key). */
  menu?: (button: HTMLElement, head: string, items: Offered[], key: string) => void;
  /** (1.4) A slot's panel (slots.ts): the corner's height, as its app asks it (ui.compact_height) -> the one given. */
  slotHeight?: (px: number) => number;
  /** A slot's panel the page draws no × or minimize button over (the side's): what its own buttons there cover of its
   * top right corner, told it in their place (side.ts's HIDE_CORNER). */
  corner?: number;
  /** (1.4) What its panel dragged, let go on the page itself -> whether the page took it. */
  dropOnPage?: (item: Record<string, unknown> & { kind: string }, from: { instance: Instance }) => Promise<boolean>;
  /** (step 11) What its panel drags carried over the page as a drag of the page's own: a row of the Sidebar's. */
  carry?: (
    what: "start" | "over" | "drop" | "end",
    item: Record<string, unknown> & { kind: string },
    x: number,
    y: number,
    from: { app: { slot?: string | null } },
  ) => boolean;
  /** Its calls of the page answered only once this says so (true; false: never) -- a frame made before the apps found
   * say it is the app it was made for (slots.ts's placeSideAtStart). */
  vouched?: Promise<boolean>;
}

/** The apps' host (features/apps/host.ts): the apps found, their instances. */
export interface AppHostPart {
  load(gatherer?: string): Promise<unknown>;
  /** Once the apps found have been read (the page's start reads them). */
  loaded(): Promise<unknown>;
  found(): AppManifest[];
  slotted(): AppManifest[];
  inSlot(slot: string): AppManifest | null;
  named(name: string): AppManifest | undefined;
  open(app: string, gatherer: string, folder: string | null, channel?: string | null): Promise<Instance>;
  instanceOf(app: string, gatherer: string, id: string): Promise<Instance | null>;
  attachedTo(gatherer: string, channel: string): Promise<Instance[]>;
  /** A group's apps, as the host lists them (its instances, the agents attached to each, its tasks); null: none read. */
  groupApps(gatherer: string): Promise<unknown>;
  handlers(kind: string, mediaType?: string): AppManifest[];
  /** The panels in sight now, each once its frame has loaded and its connection is open. */
  startedInSight(): Promise<void>[];
}

/** A link to something in an app, read (features/apps/links.ts). */
export interface AppLinksPart {
  readonly FILE_FORM: string;
  parseHref(
    href: string,
  ): { app: string; path: string; href: string; instance?: string | null; part?: string | null } | null;
  isAppHref(href: string): boolean;
  matchPath(forms: AppManifest["links"], path: string): { values: unknown; form: unknown } | null;
  filePath(href: string): { path: string; line: number } | null;
  joinPath(from: string, path: string): string;
  fileHref(app: string, path: string, line?: number): string;
}

/** Each part of the page the layout takes, by the module it comes from. */
export interface LayoutPage {
  /** core/page/state.js: the page's state, its panes, whether it is a snapshot, how many panes fit */
  page: {
    readonly state: PageState;
    readonly panes: Panes;
    readonly SNAPSHOT: unknown;
    readonly MAX_PANES: number;
  };
  /** core/page/helpers.js: the page's marks, built as nodes */
  helpers: {
    readonly ICONS: Readonly<Record<string, string>>;
    readonly HUE_MAIN: Readonly<Record<string, string>>;
    readonly MAC: boolean;
    el(tag: string, attrs?: Record<string, unknown>, ...kids: (Node | string | null | undefined)[]): HTMLElement;
    strokeIcon(d: string, size?: number): SVGElement;
    harnessBadge(h: string | null | undefined): Node;
    harnessLogo(h: string | null | undefined): Node;
    harnessInfo(h: string | null | undefined): { mcp?: boolean } | null;
    harnessName(h: string | null | undefined): string;
    runsHere(h: string): boolean;
    runnableNames(join: string): string;
    bareAvatar(a: Actor | null): string | null | undefined;
    doneCheck(): Node;
    restDelay(a: Actor | null, turn: unknown): string | null;
  };
  /** features/page/data.js: the home and each pane's actor, loaded; what the page says in passing; Chat's drafts */
  data: {
    loadHome(): Promise<unknown>;
    setAbout(open: boolean): void;
    setLive(text: string): void;
    fitBox(box: HTMLTextAreaElement): void;
    /** the home read again and the page drawn; the page drawn (`now`: at once) */
    refresh(now?: boolean): Promise<unknown>;
    render(now?: boolean): void;
    /** what the page drew the home's parts from last, and what it would draw them from now */
    readonly drawn: { agents: unknown };
    listSignature(): unknown;
  };
  /** features/page/panel.ts: each pane's actor on the page's stream */
  panel: { connect(): void };
  /** features/page/main-view.js and pane-view.js: a pane drawn, made, found */
  mainView: { drawPane(p: Pane, later?: boolean): void };
  paneView: {
    allPanes(): Pane[];
    makePane(
      parts: PaneParts,
      here: boolean,
      opts: { g?: string; c?: string; view?: string | null; size?: number },
    ): Pane;
    paneAt(node: EventTarget | null | undefined): Pane | null;
    paneBox(p: Pane | null): HTMLTextAreaElement | null;
    paneInfo(p: Pane | null): Actor | null;
    paneOf(g: string, c: string): Pane | null;
  };
  /** features/apps: an app's own agent; the Apps page; the apps' host; links to apps */
  appActors: {
    actorLogo(a: Actor): Node;
    appAsked(a: Actor, text: string): string | null | undefined;
    appAskedOf(text: string): unknown;
    appRole(a: Actor | undefined): { app: string; key: string } | null;
  };
  /** features/apps/settings-app.ts: Settings (apps/settings) opened at a place in it; a home's requests to install an
   * app handed to it; the apps installed read again */
  settingsApp: {
    openSettings(where?: string): Promise<void>;
    homeCame(requests: readonly { id: string }[]): void;
    appsChanged(): Promise<void>;
  };
  appHost: AppHostPart;
  /** an app's panel made (host.ts's AppPane), for an app the host found */
  newPanel(app: AppManifest, instance: Instance, hooks: AppFrameHooks): AppFrame;
  /** the Sidebar's frame in a snapshot that carries its panel (apps/snapshot-side.ts), its shape asked by `setMin`, its
   * corner what the page's buttons cover of it (as AppFrameHooks's); null, none carried */
  snapshotPanel(hooks: { setMin(on: boolean): boolean; corner: number }):
    | (Pick<AppFrame, "node" | "frame" | "destroy"> & {
        minimized(on: boolean, can: boolean): void;
      })
    | null;
  appLinks: AppLinksPart;
  /** features/apps/native.ts: `then` once the ag app's native pages under `node` are out of sight (`wait` at the most)
   * -> what cancels it */
  native: { onceUncovered(node: Element, wait: number, then: () => void): () => void };
}

/** The page's parts, once setLayoutPage has handed them over (before any module of the page starts). */
export let L: LayoutPage = null as unknown as LayoutPage;
/** The page's state and its panes: core/page/state.js's objects, the same from start to end. */
export let state: PageState = null as unknown as PageState;
export let panes: Panes = null as unknown as Panes;

export function setLayoutPage(link: LayoutPage): void {
  L = link;
  state = link.page.state;
  panes = link.page.panes;
}

/** Whether the page is a snapshot (its data inside it, no server), and how many actors' panes fit side by side. */
export const snap = (): boolean => !!L.page.SNAPSHOT;
export const maxPanes = (): number => L.page.MAX_PANES;
/** The page's parts that read the home drawn again (home-drawn.ts): the top bar's counts, the work area's blocks, the
 * screen tabs' marks. */
export const renderAgents = (): void => homeDrawn();
/** A gatherer of the home now, by its name. */
export const gathererNamed = (name: string): Gatherer | null =>
  state.home?.gatherers.find((x) => x.name === name) ?? null;
/** An actor's status, as the list says it (home.ts's, @galaxia/ui/home's rules). */
export const statusOf = (a: Actor): Status => homeStatusOf(a);
/** Whether `sel` is actor `c` of `g`. */
export const isAt = (
  sel: At | readonly [string | null, string | null] | null | undefined,
  g: string,
  c: string | null,
) => !!sel && sel[0] === g && sel[1] === c;
