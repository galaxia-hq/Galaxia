// What the layout reads of the page around it: the home (data.py's, the stream's `home`) as far as the panes, the tasks
// shown and the start boxes read it, the page's state, and the records the page keeps of its panes and the apps' panels.
// Declared here, not imported, as a feature's TypeScript may import only core/ and its own folder (application_layer/server/
// DESIGN.md's Rules, before step 12's phase 7) -- the apps' and the page's modules' own now imported where they are.
import type { AppListed, Instance } from "../../core/model/types";
import type { Held } from "../../core/ui/FrameHost";
import type { PageActor, PageGatherer, PageHome as Home, Pane as PagePane } from "../../core/page/types";

/** An actor's place: its gatherer and channel. */
export type At = [string, string];
/** A status as the list says it: [its class, its word] ("running", "Running"). */
export type Status = readonly [cls: string, label: string];

// What the server sends of the home, as generated from its schema (core/model/types.ts) and as the page has it
// (core/page/types.ts): a session, what an actor asks, a gatherer, folders, tasks.
export type { Ask as Asking, Folder, Tasks } from "../../core/model/types";
export type { PageSession as Session } from "../../core/page/types";

/** An actor of a gatherer, as the home has it (core/page/types.ts) -- and, read by app-hooks.ts, fields the server does
 * not send (always absent): kept so it reads them as it did. */
export type Actor = PageActor & { closed?: boolean; started_as?: string; asked_of?: unknown };

/** A gatherer, or group (data.py's), with its actors as the layout reads them. */
export type Gatherer = Omit<PageGatherer, "agents"> & { agents: Actor[] };

/** The home as the page has it (core/page/types.ts), its gatherers' actors as the layout reads them. */
export type PageHome = Omit<Home, "gatherers"> & { gatherers: Gatherer[] };

/** The page's state (core/page/state.js), as far as the layout reads and writes it. */
export interface PageState {
  home: PageHome | null;
  selected: At | null;
  paused: boolean;
}

/** An actor's pane (features/layout/pane-view.ts's record, core/page/types.ts's Pane): its parts, its actor, and what it
 * shows of it -- and its head watched for its height (heads.ts). */
export interface Pane extends PagePane {
  watch?: ResizeObserver;
}
/** A pane beside this page's own: its actor always given; its element the frame host's (pane.ts's newPane), let go of
 * once it is closed. */
export interface OtherPane extends Pane {
  g: string;
  c: string;
  held: Held;
}

/** An app as its manifest says (the app host's /api/apps), a path of `ag://<app>/...` links it opens, an open instance
 * of it: as generated from the server's schema (core/model/types.ts). */
export type AppManifest = AppListed;
export type AppLinkForm = AppListed["links"][number];
export type { Instance } from "../../core/model/types";

/** An app's panel's bridge to its frame (features/apps/host.ts's AppPane), as the layout calls it. */
export interface AppFrame {
  readonly node: HTMLElement;
  readonly frame: HTMLIFrameElement;
  /** Once its frame has loaded and its panel's own connection is open. */
  readonly started: Promise<void>;
  refresh(): Promise<string[]>;
  destroy(): void;
  intent(kind: string, data: Record<string, unknown>): void;
  selection(sel: { gatherer: string; channel: string } | null): void;
  agents(): string[];
  actorsChanged(): void;
  /** The layout's word (work.ts's minChanged): minimized now, or whole; able to be, or not -- drawn so, its panel told. */
  minimized(on: boolean, can: boolean): void;
  /** Its minimized form drawn again (its notices' count, on its bar). */
  drawMini(): void;
  /** Shown again after it was held out of sight: told again what it may not have drawn hidden (the theme). */
  shownAgain(): void;
  /** An agent pane's: its pane as it is now told to its panel, if that changed (ui.pane). */
  paneChanged(): void;
}
/** An app's panel (the page's record of it, frames.apps): its app and instance, its width, held out of sight or not (and
 * the tab it is kept for), its frame. */
export interface AppPanel {
  /** its key in the frame host and the store (core/page/frames.ts's appFrame) */
  readonly key: string;
  app: AppManifest;
  instance: Instance;
  g: string;
  size: number;
  held: boolean;
  kept?: string | null;
  panel: AppFrame;
  node: HTMLElement;
  frame: HTMLIFrameElement;
}

/** The panes' and panels' records (the frame host's, core/page/frames.ts): the page's own pane (made as the layout
 * starts), the panes beside it and the apps' panels open, in the layout's store's order. */
export interface Frames {
  readonly here: Pane;
  readonly others: readonly OtherPane[];
  /** the panes beside held out of sight for a tab not shown */
  readonly held: readonly OtherPane[];
  readonly apps: readonly AppPanel[];
}

/** An open instance of an app, as the list has it (its apps read). */
export interface AppItem {
  app: AppManifest;
  id: string;
  title: string;
  name: string;
  folder: string | null;
  /** its instance, as the apps' host gave it (app-panels.ts's instOf) */
  inst: unknown;
}
