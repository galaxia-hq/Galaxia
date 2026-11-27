// What the Monitor reads of the home (home.watch's, of the fields it follows: home.ts's TOPICS -- data.py's shapes, as
// far as it reads them) and of an actor's latest turn (home.monitor's: monitor.py's `actor`).
import type { StageActor, Work } from "@galaxia/ui/stage/model";

/** A session the dashboard started or keeps (sessions.py's): what its agent is doing, said before what data.py decided. */
export interface Session {
  status?: string | null;
  queued?: unknown[] | null;
  /** the channel it was started under (an actor saved or filed under it) */
  started_as?: string | null;
}

/** What an actor waits on the reader for (data.py's `asking`). */
export interface Ask {
  kind: string;
  at?: number | null;
  tool?: string;
  said?: string;
  /** a permission's call, as its harness reads it */
  view?: unknown;
  /** a dialog's: its title; a menu shown as it starts */
  title?: string;
  menu?: boolean;
  questions?: { question?: string | null }[];
}

/** An actor of a group, as the home has it -- and its key, its group and channel (home.ts gives it). */
export interface Actor extends StageActor {
  channel: string;
  key?: string;
  status?: string | null;
  running?: boolean | null;
  building?: boolean | null;
  session?: Session | null;
  last?: number | null;
  events?: number | null;
  role?: string | null;
  name?: { text: string; by?: string | null } | null;
  last_user_message?: string | null;
  real_tokens?: number | null;
  sent_tokens?: number | null;
  harness?: string | null;
  cwd?: string | null;
  asking?: Ask | null;
  failing?: { error?: string | null; attempts: number; at?: number | null } | null;
  stopped?: { text?: string | null; at?: number | null } | null;
  background?: { id: string; kind?: string | null; label?: string | null }[] | null;
  recap?: { text: string; at?: number | null } | null;
}

/** A group (gatherer) and its actors: one on its own (`alone`) a group of one. */
export interface Gatherer {
  name: string;
  alone?: boolean | null;
  last?: number | null;
  changed?: number | null;
  agents: Actor[];
}

/** A group's folders (folders.py's): the folders, and where each item is filed (an actor by its channel). */
export interface Folder {
  id: number;
  name: string;
  parent: number | null;
}
export interface Tree {
  folders: Folder[];
  filed: Record<string, number>;
}

/** A harness, as the home describes it (data.py's harness_info): its name for a person, its mark (an SVG). */
export interface Harness {
  label?: string | null;
  mark?: string | null;
}

/** The home's fields the Monitor follows, and `now` (the server's clock). */
export interface Home {
  now?: number;
  gatherers: Gatherer[];
  hiding?: Record<string, string> | null;
  titles?: Record<string, string> | null;
  saved?: Record<string, Record<string, unknown>> | null;
  folders?: Record<string, Tree> | null;
  /** when the reader last looked at each actor ({group: {channel: last}}); null: no dashboard kept a look yet */
  seen?: Record<string, Record<string, number>> | null;
  harness_info?: Record<string, Harness> | null;
}

/** What home.monitor read of an actor's turn (monitor.py's `actor`): {turns: 0} before its first message, {error} where
 * it could not be read. */
export interface MonData {
  gatherer?: string;
  channel?: string;
  turns?: number;
  /** when its latest turn began */
  at?: number | null;
  asked?: string | null;
  more?: number;
  said?: string | null;
  now?: { kind: string; text?: string | null } | null;
  work?: Work;
  steps?: { text: string; running: boolean; error: boolean }[];
  calls?: number;
  files?: Record<string, number>;
  error?: string;
}

/** A status as the list says it: [its class, its word] ("running", "Running"). */
export type Status = readonly [cls: string, label: string];
