// What Notifications reads of the home (the system tier's home.watch, its fields TOPICS) and of the apps found
// (apps.list): only these, typed here as the server sends them (application_layer/server/models.py's Home, Gatherer,
// Actor, AppNotices, Notice, OpenInstance, AppListed), so it reads nothing of whoever draws it.

/** The home's fields followed (home.watch's `topics`). */
export const TOPICS = ["gatherers", "titles", "seen", "instances", "harness_info", "harness_default", "apps_version"];

export interface Ask {
  kind?: string | null;
  call?: string | null;
  at?: number | null;
  questions?: { question?: string | null; header?: string | null }[] | null;
}

export interface Actor {
  channel: string;
  name?: { text?: string | null } | null;
  last_user_message?: string | null;
  avatar?: string | null;
  harness?: string | null;
  status?: string | null;
  asking?: Ask | null;
  stopped?: { at?: number | null; text?: string | null } | null;
  failing?: { at?: number | null; error?: string | null } | null;
  /** the session the dashboard runs for it, as far as its status reads it */
  session?: { status?: string | null; queued?: unknown[] | null } | null;
}

export interface Notice {
  id: string;
  key?: string | null;
  title?: string | null;
  text?: string | null;
  /** where it pops up: some of "ag", "system"; none, only listed */
  show?: string[] | null;
  where?: unknown;
  at?: number | null;
}

export interface AppNotices {
  app?: string | null;
  notices?: Notice[];
  last?: number | null;
}

export interface Group {
  name: string;
  alone?: boolean | null;
  agents: Actor[];
  /** each open instance's open notifications, by its id */
  apps?: Record<string, AppNotices> | null;
}

/** An open app instance (`instances`): the user's name for it, what it shows. */
export interface Instance {
  id: string;
  app: string;
  gatherer: string;
  title?: string | null;
  name?: string | null;
}

export interface Home {
  gatherers: Group[];
  titles?: Record<string, string> | null;
  /** when the reader last looked at each item: {group: {item: last}}, an item an actor's channel or "app:<id>" */
  seen?: Record<string, Record<string, number>> | null;
  instances?: Record<string, Instance> | null;
  harness_info?: Record<string, { label?: string | null; mark?: string | null }> | null;
  harness_default?: string | null;
  /** one more each time the apps installed change: the apps found read again */
  apps_version?: number | null;
}

/** An app as the apps found list it (apps.list), as far as its words read it. */
export interface AppFound {
  name: string;
  label: string;
  mark?: boolean | null;
  /** how a message it writes is known (the manifest's [asked]) */
  asked?: { when?: string; pattern?: string; otherwise?: string } | null;
}

/** What the page shows, as layout.watch tells it, as far as Notifications reads it. */
export interface Shown {
  shown: { group: string; item: string; focus?: boolean }[];
  /** the page in sight and in focus */
  front: boolean;
}
