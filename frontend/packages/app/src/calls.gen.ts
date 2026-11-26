// The `galaxia` object's calls as an app's backend in TypeScript makes them (@galaxia/app), generated from the
// interface's definition (application_layer/interface/galaxia_interface/data/definition.json) by
// frontend/packages/app/scripts/gen-app.mjs: `pnpm gen:app` writes it again, and `pnpm check:app` fails when it is
// stale. Not edited by hand.
//
// A call's required parameters are its arguments, in order; its optional ones an object after them, by name; one
// answered by a stream returns a GalaxiaStream. Its failure rejects with a GalaxiaError of its kind (errors.ts).
import type { GalaxiaStream } from "@galaxia/protocol";

export type JSONObject = Record<string, unknown>;

/** Protocol 1.4: within a major version only additions. */
export const PROTOCOL = "1.4";
/** The media type of a stream of frames (a request answered with Response.stream). */
export const FRAMES = "application/vnd.galaxia.frames";
/** The calls of the unbound object: the app's own, not one instance's. */
export const UNBOUND: readonly string[] = ["instances.list", "data.folder", "data.home", "settings.get", "status.set"];

/** The calls bound to one instance (`galaxia.at(instance)`): `agents.*`. */
export interface HereAgents {
  /** the channels of the agents attached to the instance */
  attached(): Promise<unknown[]>;
  /** the agents, as the dashboard lists them: {channel, name, avatar, folder, status} -- and (1.2) hue (its avatar's), said (the first line of its latest message from the user), last (when it last did something), harness, role ("coordinator" for a group's coordinator agent); all: the group's */
  list(options?: { all?: boolean }): Promise<unknown[]>;
  /** the harnesses an agent can be started on here (agents.start's `harness`), the default first: [{name, label}]. 1.2 */
  harnesses(): Promise<unknown[]>;
  /** an agent attached to the instance */
  attach(channel: string): Promise<void>;
  detach(channel: string): Promise<void>;
  /** {status, turn_over, asking, failing, stopped, name}: what it is doing */
  state(channel: string): Promise<JSONObject>;
  /** each agent's state as it changes: items {channel, state} */
  states(options?: { all?: boolean }, each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
  states(each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
  /** a message to it, as the user, as Chat sends one -> {channel}; an agent not attached: capability message_actors -- "gatherer" its group's coordinator agent, started if it has none (1.2) (capability `message_agents`) */
  send(channel: string, text: string): Promise<JSONObject>;
  /** what it asks answered, as the user (capability `message_agents`) */
  answer(channel: string, call: string, choice: JSONObject): Promise<void>;
  /** its turn stopped (Esc) (capability `message_agents`) */
  interrupt(channel: string): Promise<void>;
  /** what it said and did after a row: {items: [{row_id, type, parts}]} (capability `transcript`) */
  transcript(channel: string, options?: { after?: number }): Promise<JSONObject>;
  /** a new agent of the group, its first message `text` as the user -> its channel; attached unless attach=False (capability message_actors) (capability `message_agents`) */
  start(
    text: string,
    options?: { name?: string; harness?: string; model?: string; folder?: string; attach?: boolean },
  ): Promise<string>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `badges.*`. */
export interface HereBadges {
  /** one of the manifest's [[badges]] set on an actor -- on an agent attached to the instance, or, the app asking `actors`, any agent of the instance's group: `value` the few characters it shows (16 at most; none, or "": the badge taken off), `tip` what a pointer on it reads. Drawn where the actor's row is; kept until set again or taken off, or the instance closes. 1.4 */
  set(badge: string, channel: string, options?: { value?: string; tip?: string }): Promise<void>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `data.*`. */
export interface HereData {
  /** its own folder: <home>/galaxia/apps/<name>/data */
  folder(): Promise<string>;
  /** the home the dashboard runs on: its folder (a home copied elsewhere is another). 1.2 */
  home(): Promise<string>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `docs.*`. */
export interface HereDocs {
  /** (capability `docs`) */
  listing(dir: string, root: string, options?: { since?: number }): Promise<JSONObject>;
  /** (capability `docs`) */
  about(path: string, root: string): Promise<JSONObject>;
  /** (capability `docs`) */
  create(path: string, root: string, options?: { folder?: boolean }): Promise<JSONObject>;
  /** (capability `docs`) */
  files(dir: string, root: string): Promise<JSONObject>;
  /** the open file's stream: init, update, aware, left, state, failed (Yjs updates as bytes) (capability `docs`) */
  open(
    path: string,
    root: string,
    client: number,
    options?: { hold?: string },
    each?: (item: JSONObject) => void,
  ): GalaxiaStream<JSONObject>;
  open(path: string, root: string, client: number, each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
  /** (capability `docs`) */
  edit(path: string, root: string, update: Uint8Array): Promise<JSONObject>;
  /** (capability `docs`) */
  aware(path: string, root: string, update: Uint8Array): Promise<void>;
  /** (capability `docs`) */
  hold(path: string, root: string, how: string): Promise<JSONObject>;
  /** (capability `docs`) */
  state(path: string, root: string): Promise<JSONObject>;
  /** (capability `docs`) */
  view(path: string, root: string, options?: { channel?: string }): Promise<string>;
  /** (capability `docs`) */
  put(path: string, root: string, seen: string, wanted: string, by: JSONObject, how: string): Promise<JSONObject>;
  /** (capability `docs`) */
  save(path: string, root: string): Promise<JSONObject>;
  /** (capability `docs`) */
  settle(
    path: string,
    root: string,
    conflict: string,
    take: string,
    options?: { text?: string; theirs?: string; mine?: string },
  ): Promise<JSONObject>;
  /** (capability `docs`) */
  clearZone(path: string, root: string): Promise<JSONObject>;
  /** (capability `docs`) */
  branches(root: string): Promise<unknown[]>;
  /** (capability `docs`) */
  approve(session: string, on: boolean): Promise<void>;
  /** (capability `docs`) */
  decide(session: string, path: string, take: string): Promise<void>;
  /** (capability `docs`) */
  changes(channel: string, path: string, since: number, options?: { cwd?: string }): Promise<JSONObject>;
  /** (capability `docs`) */
  writers(dirs: unknown[], since: number): Promise<JSONObject>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `events.*`. */
export interface HereEvents {
  /** its own types, the context types, and those its capability `reads` names; oldest first */
  read(types: unknown[], options?: { after?: number; channel?: string; limit?: number }): Promise<unknown[]>;
  /** each as it is stored; channel (1.2): those in that agent's channel alone */
  subscribe(
    types: unknown[],
    options?: { after?: number; channel?: string },
    each?: (item: JSONObject) => void,
  ): GalaxiaStream<JSONObject>;
  subscribe(types: unknown[], each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
  /** its own types, or context_stream / environment_update for an agent to see (channel: that agent) -- the context types need capability `context` (1.2) */
  insert(events: unknown[], options?: { channel?: string }): Promise<void>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `instances.*`. */
export interface HereInstances {
  /** the app's open instances, in every group */
  list(): Promise<unknown[]>;
  /** the instance ended by its own app (a shell that exited): closed as the user closes one -- its agents detached, its `close` handler told, out of its task. 1.3 */
  close(): Promise<void>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `notices.*`. */
export interface HereNotices {
  /** -> its id (capability `notify`) */
  send(title: string, options?: { text?: string; key?: string; show?: unknown[]; where?: JSONObject }): Promise<string>;
  /** by id, or every one of a key (capability `notify`) */
  clear(which: string): Promise<void>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `panels.*`. */
export interface HerePanels {
  /** to every open panel of the instance (its ui.on_message) */
  tell(message: JSONObject): Promise<void>;
  /** how many panels of the instance are open */
  count(): Promise<number>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `settings.*`. */
export interface HereSettings {
  /** {name: value} of each of its manifest's [[settings]]: the user's, else its default. 1.2 */
  get(): Promise<JSONObject>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `status.*`. */
export interface HereStatus {
  /** one of the manifest's [[status]] items set in the top bar: `text` what it shows (40 characters at most; none, or "": hidden), `tip` what a pointer on it reads. The app's own, not an instance's; kept until set again, or the app is uninstalled. 1.4 */
  set(item: string, options?: { text?: string; tip?: string }): Promise<void>;
}

/** The calls bound to one instance (`galaxia.at(instance)`): `tools.*`. */
export interface HereTools {
  call(tool: string, args: JSONObject): Promise<JSONObject>;
}

/** The calls bound to one instance (`galaxia.at(instance)`), part by part. */
export interface HereCalls {
  readonly agents: HereAgents;
  readonly badges: HereBadges;
  readonly data: HereData;
  readonly docs: HereDocs;
  readonly events: HereEvents;
  readonly instances: HereInstances;
  readonly notices: HereNotices;
  readonly panels: HerePanels;
  readonly settings: HereSettings;
  readonly status: HereStatus;
  readonly tools: HereTools;
}

/** The app's own calls, bound to no instance (`galaxia`): `data.*`. */
export interface GalaxiaData {
  /** its own folder: <home>/galaxia/apps/<name>/data */
  folder(): Promise<string>;
  /** the home the dashboard runs on: its folder (a home copied elsewhere is another). 1.2 */
  home(): Promise<string>;
}

/** The app's own calls, bound to no instance (`galaxia`): `instances.*`. */
export interface GalaxiaInstances {
  /** the app's open instances, in every group */
  list(): Promise<unknown[]>;
}

/** The app's own calls, bound to no instance (`galaxia`): `settings.*`. */
export interface GalaxiaSettings {
  /** {name: value} of each of its manifest's [[settings]]: the user's, else its default. 1.2 */
  get(): Promise<JSONObject>;
}

/** The app's own calls, bound to no instance (`galaxia`): `status.*`. */
export interface GalaxiaStatus {
  /** one of the manifest's [[status]] items set in the top bar: `text` what it shows (40 characters at most; none, or "": hidden), `tip` what a pointer on it reads. The app's own, not an instance's; kept until set again, or the app is uninstalled. 1.4 */
  set(item: string, options?: { text?: string; tip?: string }): Promise<void>;
}

/** The app's own calls, bound to no instance (`galaxia`), part by part. */
export interface GalaxiaCalls {
  readonly data: GalaxiaData;
  readonly instances: GalaxiaInstances;
  readonly settings: GalaxiaSettings;
  readonly status: GalaxiaStatus;
}

/** The system tier's calls (`system.at(here)`), Galaxia's own apps' alone: `agents.*`. */
export interface SystemAgents {
  /** the user's own message to any agent of the home, as Chat sends it -> {channel, queued, terminal}: `cid` the send's id, which agents.view's turns tell the message it became by; a terminal it opens cols x rows, `fullscreen`; `group`, an agent's not started here. Refused while its message box can't take it (busy) (capability `chat`) */
  send(
    channel: string,
    text: string,
    options?: { cid?: string; cols?: number; rows?: number; fullscreen?: boolean; group?: string },
  ): Promise<JSONObject>;
  /** what any agent of the home asks answered, as the user (capability `chat`) */
  answer(channel: string, call: string, choice: JSONObject): Promise<void>;
  /** any agent's turn stopped as Chat's Esc stops it: Esc typed into the terminal the dashboard runs for it, only while it works or asks, or a message opens its turn -- refused while it starts or is idle, where Esc would answer its harness's menu, or rewind (capability `chat`) */
  interrupt(channel: string): Promise<void>;
  /** {status, turn_over, asking, failing, stopped, name} of any agent of the home (capability `chat`) */
  state(channel: string): Promise<JSONObject>;
  /** what any agent of the home said and did after a row, or before one: {items: [{row_id, type, parts}]} (capability `chat`) */
  transcript(channel: string, options?: { after?: number; before?: number; group?: string }): Promise<JSONObject>;
  /** what Chat shows of the agent, as the page's stream carries it: items {chat} -- its turns, the one opening, its current state, what waits, what Esc took back, and `version`: the same version, the same view -- at once and as it changes; and, `detail`, {detail} (agents.detail's) at once and as the agent changes; `chat` false: no {chat} (the Details view's: {detail} alone); and, `actor`, {actor} -- the agent as the home lists it (its session, its state, what it asks, what Esc took back; null: none) -- and {harnesses} ({info, default}: the harnesses' facts, as the home has them) at once and as the home changes (capability `chat`) */
  view(
    channel: string,
    options?: { group?: string; detail?: boolean; chat?: boolean; actor?: boolean },
    each?: (item: JSONObject) => void,
  ): GalaxiaStream<JSONObject>;
  view(channel: string, each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
  /** what ag recorded of the agent: its calls and reads, what is pending, its tasks and builds (the Details view's) (capability `chat`) */
  detail(channel: string, options?: { group?: string }): Promise<JSONObject>;
  /** a file pasted into a message (an image), kept in the home for its agent to read -> {path}, which the message names ([Image: <path>], as Chat writes it); its media type `type`, else guessed from `name` (capability `chat`) */
  upload(data: Uint8Array, options?: { type?: string; name?: string }): Promise<JSONObject>;
  /** the agent's terminal, cols x rows -- `open`: opened, started if it has none (`fullscreen`: the screen its settings choose); else the one open now, resized (0 x 0: left as it is) -- and what it prints, from all that is kept: items {data (bytes), at (where they end), reset (they start over: a full screen drawn again)}, then {exit: its code} once its process ends ({exit: null, none: true}: it had none) (capability `chat`) */
  terminal(
    channel: string,
    cols: number,
    rows: number,
    options?: { open?: boolean; fullscreen?: boolean; group?: string },
    each?: (item: JSONObject) => void,
  ): GalaxiaStream<JSONObject>;
  terminal(channel: string, cols: number, rows: number, each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
  /** what was typed in the agent's terminal, as typed (UTF-8) (capability `chat`) */
  type(channel: string, data: Uint8Array): Promise<void>;
  /** the agent's terminal's new size (capability `chat`) */
  resize(channel: string, cols: number, rows: number): Promise<void>;
  /** the agent's turns and the files and commands of each -- `turn`'s, paths relative to `cwd` (capability `chat`) */
  files(channel: string, options?: { group?: string; turn?: number; cwd?: string }): Promise<JSONObject>;
  /** the agent's changes to the file since then (epoch seconds): {path, changes, home} (capability `chat`) */
  fileChanges(
    channel: string,
    path: string,
    since: number,
    options?: { group?: string; cwd?: string },
  ): Promise<JSONObject>;
  /** the image a call's result holds, as stored in event `row`: {type, data (bytes)} (capability `chat`) */
  image(row: number, call: string, options?: { group?: string }): Promise<JSONObject>;
  /** the agent's own events from row `first` (to `last`), each clipped -- to its newest, what its model answered that no call has stored yet (the Messages view's) (capability `chat`) */
  history(channel: string, first: number, options?: { last?: number; group?: string }): Promise<JSONObject>;
  /** the context one model call (`read`) was given: each item, in order (Details) (capability `chat`) */
  context(read: number, options?: { group?: string }): Promise<JSONObject>;
  /** the user's name for the agent ("": none), given to its harness too -> {name, store, error, terminal} (capability `chat`) */
  rename(
    channel: string,
    name: string,
    options?: { group?: string; harness?: string; cwd?: string },
  ): Promise<JSONObject>;
  /** the agent closed, as the list's × closes it: its process ended (its turn cut off) (capability `chat`) */
  close(channel: string): Promise<void>;
  /** a closed agent started again with no message: its terminal opened, cols x rows (the Terminal view's Open again) (capability `chat`) */
  reopen(
    channel: string,
    options?: { cols?: number; rows?: number; fullscreen?: boolean; group?: string },
  ): Promise<void>;
  /** an agent that never started -- no process, no conversation -- forgotten (capability `chat`) */
  discard(channel: string): Promise<void>;
}

/** The system tier's calls (`system.at(here)`), Galaxia's own apps' alone: `commands.*`. */
export interface SystemCommands {
  /** a command the user picked, run: app `app`'s `command` handler given `target` ({point, ...}: what it was picked on, of the shape that point gives) -> what it answers. Refused unless the app offers that command there: in the palette, by a [[menus]] entry at that point, or on its [[status]] item (capability `contributions`) */
  run(app: string, command: string, target: JSONObject): Promise<unknown>;
}

/** The system tier's calls (`system.at(here)`), Galaxia's own apps' alone: `contributions.*`. */
export interface SystemContributions {
  /** what the apps found add to the shared screen (README.md, "Contributions"), now, then again each time it changes: {commands: [{app, label, name, title, icon, palette}], menus: [{app, command, on, when}], badges: [{app, label, badge, title, icon, group, channel, value, tip}], status: [{app, label, item, title, icon, command, text, tip}]} -- for whoever draws a contribution point to draw what is offered there (capability `contributions`) */
  watch(each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
}

/** The system tier's calls (`system.at(here)`), Galaxia's own apps' alone: `history.*`. */
export interface SystemHistory {
  /** the group's events after a row (the agent's alone, with `channel`), light, with ag's tasks of them and each agent's latest build (capability `chat`) */
  outline(options?: { group?: string; channel?: string; after?: number }): Promise<JSONObject>;
  /** one event, as the transcript shows it, in parts (capability `chat`) */
  event(row: number, options?: { group?: string }): Promise<JSONObject>;
  /** the events whose words hold `q` (the agent's alone, with `channel`): {hits: [{row_id, snippet}], more} (capability `chat`) */
  search(q: string, options?: { group?: string; channel?: string }): Promise<JSONObject>;
  /** ag asked to build the agent's history now: what its group's policy says came of it (capability `chat`) */
  build(channel: string, options?: { group?: string }): Promise<JSONObject>;
  /** picked events (each a row, or a [first, last] run) as a file to save: {name, text} -- one Markdown transcript ("md") or the events as stored ("json") (capability `chat`) */
  export(rows: unknown[], options?: { format?: string; group?: string }): Promise<JSONObject>;
  /** the group's model run, in the background, over picked events, `instruction` its system message and `request` before the events, logged as `purpose`: the job as it is given -- {id, rows, messages, turns, channels, dirs, tokens, prompt_tokens, running}; refused when the history is too long for one call (capability `chat`) */
  complete(
    rows: unknown[],
    instruction: string,
    options?: { request?: string; purpose?: string; group?: string },
  ): Promise<JSONObject>;
  /** a history.complete job as it is once it is over, or `wait` seconds (60 at most) have passed: as it was given, and running, model, output, error, finished (capability `chat`) */
  job(job: string, options?: { wait?: number }): Promise<JSONObject>;
  /** a history.complete job stopped (capability `chat`) */
  stop(job: string): Promise<void>;
  /** what the model made -- `kind` agents (an AGENTS.md), memory or skill; `made` {output, memories, name} -- saved where `harness` reads it: `target` dir (the sessions of `directory`) or user (every one). Without `version` the plan: {files: [{path, action, text}], where, note, home, harness, version}; with the plan's, written -> {saved, where}, refused if a file changed since (capability `chat`) */
  save(
    kind: string,
    made: JSONObject,
    target: string,
    options?: { directory?: string; harness?: string; version?: string },
  ): Promise<JSONObject>;
}

/** The system tier's calls (`system.at(here)`), Galaxia's own apps' alone, part by part. */
export interface SystemCalls {
  readonly agents: SystemAgents;
  readonly commands: SystemCommands;
  readonly contributions: SystemContributions;
  readonly history: SystemHistory;
}
