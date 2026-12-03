// What places/ offers the other parts (DESIGN.md, step 15, section 2: `Places`): the list's tree folded into the home
// (home/, step 15.4), the tasks and titles, a coordinator agent started over a node (agents/' agents.coordinator,
// step 15.6), what is in a place of the list for an agent (gateway/'s platform_ls, step 15.8) -- and what it asks of
// apps/ for an app's instance (`AppsHost`, step 15.5: apps/' Host is one).
import type { Manifest } from "@galaxia/protocol";

type Row = Record<string, unknown>;

export interface Places {
  /** the agent layer's home (AgentAPI's `home_agents`) with the list's folders folded in: a new object (folders,
   * gatherer_folders, places; each coordinator agent's `over`; each group's `changed`) */
  join(home: Row): Row;
  /** how many changes of the folders have begun or ended: a home read whose count moved overlapped one */
  changes(): number;
  /** how many changes of groups the agent layer told of */
  changesTold(): number;
  /** {group: {tasks: [{id, name}], tasked: {item: task id}}} */
  tasks(): Record<string, { tasks: { id: number; name: string }[]; tasked: Record<string, number> }>;
  /** {group: the reader's title for it} */
  titles(): Record<string, string>;
  /** the coordinator agent over `node` ("all", "groups:<id>", "group:<name>" or a group's name, "folder:<id>"),
   * started if it has none -> its session, with the node it is over (`over`) */
  startCoordinator(node: string, cwd?: string | null, harness?: string | null): Promise<Row>;
  /** a session's row with the node its coordinator agent is over (`over`: null, its group's) */
  withOver(row: Row): Row;
  /** platform_ls: what is in one place of the list, as text an agent reads (an Error of the list's words for a place
   * not there) */
  treeText(actor: string, where?: string): Promise<string>;
}

/** An app's instance (app_backend.py's Instance; apps/' the same): its JSON is itself, in this order. */
export interface Instance {
  id: string;
  app: string;
  gatherer: string;
  folder: string | null;
  title: string;
  data: Record<string, unknown>;
  name: string;
}

/** What places/ asks of apps/ for an instance as it opens, closes, sleeps, moves and is attached (apps/' Host, step
 * 15.5): the apps hosted, their backends asked and told, the host's records written in order. */
export interface AppsHost {
  /** the app found of that name (null: none) */
  hosted(app: string): { manifest: Manifest; failed: string | null } | null;
  /** every app found, by name */
  apps(): Map<string, { manifest: Manifest; failed: string | null }>;
  /** whether the app has a backend */
  hasBackend(app: string): boolean;
  /** a new instance opened by its backend -> its title and data as the app sets them (none: as made) */
  opened(instance: Instance, args: Record<string, unknown>): Promise<{ title: string; data: Record<string, unknown> }>;
  /** the instance closed (by `by`): its backend told, its panels told it closed and by whom, its badges taken off */
  closed(instance: Instance, by: string): Promise<void>;
  /** its backend lets go of what runs for it */
  sleep(instance: Instance): Promise<void>;
  /** what the app keeps for group `was` carried into the instance's: its failure said, never thrown */
  folded(instance: Instance, was: string, title: string): Promise<void>;
  /** an instance of an app gone that `app` replaces: how much its backend wants it (0 on failure) */
  takesOver(app: string, instance: Instance): Promise<number>;
  /** its backend told agent `channel` was attached to the instance, or detached -- after, in order */
  tellBackend(instance: Instance, channel: string, attached: boolean): void;
  /** `message` to every open panel of the instance */
  tell(instance: Instance, message: unknown): void;
  /** the host's record `kind` of the instance, written behind, in order (a home's own instance: none) */
  record(instance: Instance, kind: string, payload: Record<string, unknown>, channel?: string | null): void;
  /** everything handed to be written so far, written */
  flush(): Promise<void>;
  /** an agent told of a change of the instances it may use: `text`, a message in its conversation from the stream
   * "Apps", and `record` kept beside it (`app_access`), both in its channel (app_host.py's `tell_agent`) */
  tellAgent?(group: string, channel: string, text: string, record: Record<string, unknown>): Promise<void> | void;
  /** {app: its value} of every app with a choice `key` kept (app_settings.py's `chosen`) */
  chosen(key: string): Record<string, unknown>;
  /** each app's own agents (own_agents.py) */
  ownAgents: {
    every(): Map<string, [string, string]>;
    of(agent: string): [string, string] | null;
    ofInstance(instance: string): string[];
    put(agent: string, app: string, instance: string): void;
    forget(agent: string): void;
  };
}
