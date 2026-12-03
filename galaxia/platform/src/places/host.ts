// What task_links.ts and access.ts read and do of the apps' instances (the Python server's app host: instances_of,
// instances, attached, attach, detach, tell_agent, apps' manifests) -- places/' own instances (instances.ts), or none
// where no app runs (the Python code's `host is None`: a task of actors alone, nothing attached).
import type { Manifest } from "@galaxia/protocol";

/** An app's instance, as the host keeps it (app_backend.py's Instance). */
export type Instance = {
  id: string;
  app: string;
  gatherer: string;
  folder: string | null;
  title: string;
  data: Record<string, unknown>;
  name: string;
};

/** An app as access reads it: its manifest's `access` ("task" | "group"), `on_task`, label, name, `instances`. */
export type AppSeen = Pick<Manifest, "name" | "label" | "access" | "on_task" | "instances">;

export interface Host {
  /** the group's open instances (of `app`), as they were opened: its records read first */
  instancesOf(group: string, app?: string | null): Promise<Instance[]>;
  /** an open instance by its id, as held now (no read) */
  held(id: string): Instance | undefined;
  /** the group's open instances held now, each with the agents attached to it (no read) */
  heldOf(group: string): [Instance, string[]][];
  /** the agents attached to an instance */
  agentsOf(id: string): string[];
  /** an agent attached (`by`: user, task, group, platform, access, adopted); an AppError for an instance not there */
  attach(group: string, id: string, channel: string, by?: string): Promise<void>;
  detach(group: string, id: string, channel: string, by?: string): Promise<void>;
  /** the app found by its name (null: none) */
  app(name: string): AppSeen | null;
  /** an agent told of a change of what it may use: a message in its conversation, its record kept beside it */
  tellAgent(group: string, channel: string, text: string, record: Record<string, unknown>): Promise<void>;
  /** the group's instance `id` (its records read first); an AppError 404 for none */
  instance(group: string, id: string): Promise<Instance>;
  /** the instance moved to group `to`, with its task's or folder's actors -> it, moved */
  regroup(group: string, id: string, to: string): Promise<Instance>;
  /** the instance closed (`by`: user, app, group): its backend told, its agents detached */
  closeInstance(group: string, id: string, by?: string): Promise<void>;
  /** the group `was` (its title `title`) merged into `instance`'s: what the app keeps for `was` carried there */
  folded(was: string, instance: Instance, title: string): Promise<void>;
}

/** An app's own agents (apps/' `own_agents`: the agent an app started for one of its instances): read here, written
 * by apps/ (step 15.5) -- `put` and `forget` none until then. */
export interface OwnAgents {
  /** {agent: [app, instance]} */
  every(): Map<string, [string, string]>;
  of(agent: string): [string, string] | null;
  ofInstance(instance: string): string[];
  put?(agent: string, app: string, instance: string): void;
  forget?(agent: string): void;
}
