// What the pane's parts share of the home and of the frame (core/page/): the home's types generated from the server's
// schema (core/api/types.ts), with what the page adds to them; the agent's pane.
import type * as api from "../api/types";

/** An actor's place: its gatherer (group) and channel. */
export type At = [string, string];

/** A session the page started or keeps (sessions.py's). */
export type PageSession = api.Session;

/** What an actor's turn does now (Chat's backend's work.ts `summary`): what it runs, what it ran last, how its last
 * call ended. */
export type Work = api.Work;

/** An actor of a gatherer (data.py's), as the home has it -- and the page's key for it, its gatherer and channel
 * (features/list/seen.ts's takeHome sets it). */
export type PageActor = api.Actor & { key?: string };

/** An app instance's notifications, as a gatherer has them (data.py's `app_notices`), and one of them. */
export type AppNotices = api.AppNotices;
export type AppNotice = AppNotices["notices"][number];

/** A gatherer, or group (data.py's), with its actors as the page has them. */
export type PageGatherer = Omit<api.Gatherer, "agents"> & { agents: PageActor[] };

/** A harness, as the platform describes it (data.py's harness_info, from harness_kit). */
export type PageHarness = api.HarnessInfo;

/** What of the home only a running platform sends (server.py's `read_home`): a snapshot's home has none of it. */
type Served = "app_groups" | "cwd" | "permission_modes" | "terminals" | "harnesses" | "home_dir" | "app_requests";

/** The home as the page has it: the server's (/api/home, the stream's `home`), its actors keyed by the page -- or a
 * snapshot's, without what only a running platform sends. */
export type PageHome = Omit<api.Home, Served | "gatherers"> &
  Partial<Pick<api.Home, Served>> & { gatherers: PageGatherer[] };

/** What ag recorded of an actor's calls (agents.view's detail, as Details follows it), or why there is none ({error}). */
export type AgentCalls = api.Agent | api.Failed;

/** A snapshot's data (index.html's `window.AG_SNAPSHOT`): the home, each actor's calls, the avatars' pictures. */
export interface Snapshot {
  home: PageHome;
  agents: Record<string, AgentCalls | null>;
  avatars?: Record<string, string>;
}

/** A pane's parts, as the frame draws into them (index.html's). */
export interface PaneParts {
  node: HTMLElement;
  top: HTMLElement;
  head: HTMLElement;
  who: HTMLElement;
  controls: HTMLElement;
  close: HTMLButtonElement;
  main: HTMLElement;
}

/** The agent's pane (frame/pane.ts): its parts, its actor, and what it shows of it. */
export interface Pane extends PaneParts {
  /** this page's own pane (its actor the page's selection) */
  here: boolean;
  g: string | null;
  c: string | null;
  /** its width among the panes */
  size: number;
  /** the view picked */
  view: string;
  /** Details open beside it */
  details: boolean;
  /** what ag recorded of its actor's calls, drawn again as `agentVersion` moves on */
  agent: AgentCalls | null;
  agentVersion: number;
  /** Chat's files feed */
  files: unknown;
  /** what its message box sends with: the latest draw's */
  chatSend: (...args: unknown[]) => Promise<boolean>;
  /** what was last drawn: its view's signature, its head's */
  drawn: { main: string | null; who: string | null };
}
