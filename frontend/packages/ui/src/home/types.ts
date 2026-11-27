// THE HOME as its rules read it (the server's data.py, as home.watch and the page's stream send it): each part typed
// with what of it the rules read, nothing more -- the page's own types (generated from the server's schema) and a
// panel's are wider, and fit these. Generic over the group (`G`) and the open app (`O`) a caller has, so what a rule
// hands back is the caller's own: the actors of a group it was given, the groups of its home, its apps.

/** A name the user or ag gave (data.py's `name`). */
export interface Name {
  text: string;
  by?: string | null;
}
/** A session the dashboard started or keeps (sessions.py's), as far as the rules read it. */
export interface Session {
  session_id?: string;
  status?: string | null;
  queued?: unknown[] | null;
  terminal?: unknown;
  pid?: number | null;
  kept?: unknown;
  turns?: number;
  started_as?: string | null;
  since?: number | null;
}
/** An actor of a group. */
export interface Actor {
  channel: string;
  /** its key, `${group}\0${channel}` (keys.ts), where its home gave it one */
  key?: string;
  harness?: string | null;
  name?: Name | null;
  status?: string | null;
  last?: number | null;
  created?: number | null;
  last_user_message?: string | null;
  running?: boolean | null;
  building?: boolean | null;
  events?: number | null;
  reads?: number | null;
  chattable?: boolean | null;
  session?: Session | null;
  /** "coordinator", or an app's own agent's role (its JSON: {app, key}) */
  role?: string | null;
  /** a coordinator agent's node: "all", "groups:<id>", "group:<name>", "folder:<id>" */
  over?: string | null;
}
/** A group (a gatherer), with its actors. */
export interface Group<A extends Actor = Actor> {
  name: string;
  agents: A[];
  /** an actor on its own: a group of one ("self:<channel>") */
  alone?: boolean | null;
  last?: number | null;
  changed?: number | null;
  /** its apps' open notifications, by instance: the latest's time, and those open */
  apps?: Record<string, { last?: number | null; notices?: readonly unknown[] | null } | undefined> | null;
}
/** A folder of a group's tree, or of the groups'. */
export interface Folder {
  id: number;
  parent: number | null;
  name: string;
  closed?: string | null;
}
/** A tree of folders: the folders, and where each item is filed (an actor by its channel, an app by its item; a group
 * by its name, in the tree of folders of groups). */
export interface Tree {
  folders: Folder[];
  filed: Record<string, number>;
}
export interface Task {
  id: number;
  name: string | null;
}
/** A group's tasks: its tasks, and the task each item is in. */
export interface Tasks {
  tasks: Task[];
  tasked: Record<string, number>;
}
/** Where a group is placed: in a folder of another group (`folder` null: its top). */
export interface Place {
  in: string;
  folder?: number | null;
}
/** The home, as far as the rules read it. */
export interface Home<G extends Group = Group> {
  merged?: boolean | null;
  now?: number | null;
  gatherers: G[];
  hiding?: Record<string, string> | null;
  titles?: Record<string, string> | null;
  saved?: Record<string, Record<string, unknown>> | null;
  folders?: Record<string, Tree> | null;
  gatherer_folders?: Tree | null;
  places?: Record<string, Place> | null;
  tasks?: Record<string, Tasks> | null;
  seen?: Record<string, Record<string, number>> | null;
}
/** An app as its manifest says (apps.list's), as far as the rules read it. */
export interface AppManifest {
  name: string;
  label: string;
  /** how many instances: "one" (a group's), "per-folder", "per-checkout", "many" */
  instances?: string;
  /** who may use its instances: "task", "group" */
  access?: string;
  /** what adding it to a task does, as the user chose it: "join", "folder", "no" */
  on_task?: string;
}
/** An open instance of an app, with its manifest. */
export interface AppItem {
  app: AppManifest;
  id: string;
  title: string;
  /** the user's name for it ("": none) */
  name: string;
  folder: string | null;
  /** its group's name (where the caller has it) */
  group?: string;
}
/** A status, as the list says it: [its class, its word] ("running", "Running"). */
export type Status = readonly [cls: string, label: string];

/** What the rules read besides their arguments: the home; the time; a group's open apps; and, where the caller has
 * them, what the reader has seen (by key: else the home's `seen`), the actors whose turn a pane saw open before ag stored
 * it, whether there is no server (a snapshot). */
export interface Ctx<G extends Group = Group, O extends AppItem = AppItem> {
  readonly home: Home<G>;
  /** the time now, in seconds (the home's own clock where it has one: its `now`) */
  now(): number;
  /** a group's open app instances */
  apps(gname: string): O[];
  /** when the reader last looked at each item, by its key; none: the home's `seen` */
  readonly seenAt?: Readonly<Record<string, number>>;
  /** whether the actor's harness opened a turn a pane shows before ag stored it (Chat's `opened`) */
  opened?(a: Actor): boolean;
  /** a snapshot of the page: no server, nothing to press */
  readonly snapshot?: boolean;
}
/** The actors of group `G`. */
export type ActorOf<G extends Group> = G["agents"][number];
