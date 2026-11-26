// What Groups reads of the home (home.watch's: the home as the dashboard's list has it, application_layer/server/
// data.py's), of the fields it follows -- each typed with what of it Groups reads, nothing more -- and what it reads
// besides: an app's manifest (apps.list's), an open instance with it.

/** A name the user or ag gave (data.py's `name`). */
export interface Name {
  text: string;
  by?: string;
}
/** A session the dashboard started or keeps, as far as an actor's status reads it (sessions.py's). */
export interface Session {
  status?: string;
  queued?: unknown[] | null;
  started_as?: string | null;
}
/** An actor of a group. */
export interface Actor {
  channel: string;
  harness: string | null;
  name: Name | null;
  status: string;
  last: number | null;
  last_user_message: string | null;
  running?: boolean;
  building?: boolean;
  avatar: string | null;
  session?: Session | null;
  /** "coordinator", or an app's own agent's role (its JSON: {app, key}) */
  role?: string;
  /** a coordinator agent's node: "all", "groups:<id>", "group:<name>", "folder:<id>" */
  over?: string;
}
/** A group (a gatherer), with its actors. */
export interface Gatherer {
  name: string;
  agents: Actor[];
  /** an actor on its own: a group of one ("self:<channel>") */
  alone?: boolean;
  last?: number | null;
  changed?: number | null;
}
/** A folder of a group's tree, or of the groups'. */
export interface Folder {
  id: number;
  parent: number | null;
  name: string;
  closed?: unknown;
}
/** A tree of folders: the folders, and where each item is filed (an actor by its channel, an app by its item). */
export interface Tree {
  folders: Folder[];
  filed: Record<string, number>;
}
export interface Task {
  id: number;
  name?: string | null;
}
/** A group's tasks: its tasks, and the task each item is in. */
export interface Tasks {
  tasks: Task[];
  tasked: Record<string, number>;
}
/** Where a group is placed: in a folder of another group (`folder` null: its top). */
export interface Place {
  in: string;
  folder: number | null;
}
/** An open instance of an app (home.watch's `instances`). */
export interface OpenInstance {
  id: string;
  app: string;
  gatherer: string;
  folder: string | null;
  title: string;
  name: string;
  attached: string[];
}
/** The home, as far as Groups follows it. */
export interface Home {
  merged: boolean;
  now?: number;
  gatherers: Gatherer[];
  hiding?: Record<string, string>;
  titles?: Record<string, string>;
  saved?: Record<string, Record<string, unknown>>;
  folders?: Record<string, Tree>;
  gatherer_folders?: Tree;
  places?: Record<string, Place>;
  tasks?: Record<string, Tasks>;
  seen?: Record<string, Record<string, number>> | null;
  harness_info?: Record<string, { label?: string; mark?: string }>;
  instances?: Record<string, OpenInstance>;
  apps_version?: number;
}
/** An app as its manifest says (apps.list's), what Groups reads of it. */
export interface AppManifest {
  name: string;
  label: string;
  /** how many instances: "one" (a group's), "per-folder", "per-checkout", "many" */
  instances?: string;
  /** what merging a group does with its instance ({from} and {to} in it; none: nothing said) */
  folded?: string;
}
/** An open instance of an app, with its manifest. */
export interface AppItem {
  app: AppManifest;
  id: string;
  title: string;
  /** the user's name for it ("": none) */
  name: string;
  folder: string | null;
  group: string;
}
/** What the derivations read besides their arguments: the home, the time, the apps open. */
export interface Ctx {
  readonly home: Home;
  /** the time now, in seconds (the home's own clock where it has one) */
  now(): number;
  /** a group's open app instances */
  apps(gname: string): AppItem[];
}
