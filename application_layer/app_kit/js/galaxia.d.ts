// The panel's `galaxia` object (application_layer/app_kit/js/galaxia.js, served to every panel at /_galaxia/galaxia.js), generated
// from galaxia_app's definition (application_layer/galaxia_app/galaxia_app/definition.py) by frontend/scripts/gen-kit.mjs:
// `pnpm gen:kit` writes it again, and `pnpm check:kit` fails when it is stale. Not edited by hand.
//
// The calls are the backend's `galaxia.at(instance)`'s, with the same names -- camelCase where the definition has
// snake_case -- bound to the instance the panel shows; `ui` is the panel's alone. A call's required parameters are its
// arguments, in order; its optional ones an object after them, by name. A call answered by a stream returns a
// GalaxiaStream: `for await` its items, or `.on(fn)` (a function as its last argument is the same), and `.close()`.

/** Protocol 1.3: within a major version only additions. */
export type GalaxiaProtocol = "1.3";
export type JSONObject = Record<string, unknown>;

/** A call's answer that comes as a stream of items, until either side ends it. */
export interface GalaxiaStream<T> extends AsyncIterable<T> {
  /** Each item, as it comes, given to `fn` too. */
  on(fn: (item: T) => void): GalaxiaStream<T>;
  /** Ended from the panel's side. */
  close(): void;
  /** Settled once it has ended, either side ending it; with why the page ended it, if it failed. */
  readonly done: Promise<Error | null>;
}

/** The instance a panel shows, which its calls are bound to. */
export interface GalaxiaInstance {
  app: string;
  label: string;
  group: string;
  id: string;
  title: string;
  folder: string | null;
}

/** A call's failure: its `kind` ("refused", "busy", "not_found", "invalid", "gone", or another), and, a request's, its HTTP status. */
export interface GalaxiaError extends Error {
  kind: string;
  status?: number;
}

/** galaxia.request's options: its method (POST with a body, else GET), its query, and whether it outlives the page (a last save as the panel goes). */
export interface GalaxiaRequestOptions {
  method?: string;
  query?: Record<string, string | number | boolean | null | undefined>;
  keepalive?: boolean;
  headers?: Record<string, string>;
}

/** One frame of a backend's Response.stream: its head (JSON) and its data (bytes, or none). */
export interface GalaxiaFrame {
  head: JSONObject;
  data: Uint8Array | null;
}

/** An event as the group's log has it (events.read, events.subscribe, events.on). */
export interface GalaxiaEvent {
  row_id: number;
  type: string;
  payload: JSONObject;
  text?: string | null;
  at?: number;
  properties?: JSONObject;
  [more: string]: unknown;
}

/** What galaxia.events.on returns: its place (the last row given), and close() to stop. */
export interface GalaxiaFollower {
  readonly position: number;
  close(): void;
}

/** The panel's `galaxia` object: `await Galaxia.connect()`. */
export interface Galaxia {
  readonly protocol: GalaxiaProtocol;
  readonly instance: GalaxiaInstance;
  /** Its backend's /api/<path> for this instance: its JSON answer (null for none). `body` is sent as JSON (POST, unless `method` says) -- a Blob, ArrayBuffer or typed array as it is, for a raw route; a non-2xx answer rejects with a GalaxiaError: the backend's {"error": kind, "message"}. 1.2 */
  request<T = unknown>(path: string, body?: unknown, options?: GalaxiaRequestOptions): Promise<T>;
  /** Its backend's Response.stream: each frame {head, data} as it comes, over an HTTP connection of its own. 1.2 */
  stream(path: string, query?: Record<string, string | number | boolean>): GalaxiaStream<GalaxiaFrame>;
  /** The URL of its backend's /api/<path> for this instance, as galaxia.request asks it: for what the page loads by itself (an <img src>, a link to download, a video), which names no panel. 1.2 */
  url(path: string, query?: Record<string, string | number | boolean | null | undefined>): string;
  /** Whether this dashboard serves the call `name` here: named as this object has it ("agents.interrupt", "ui.nativePlace") or as the definition does ("ui.native_place"). 1.2 */
  has(name: string): boolean;
  readonly agents: {
    /** the channels of the agents attached to the instance */
    attached(): Promise<unknown[]>;
    /** the agents, as the dashboard lists them: {channel, name, avatar, folder, status} -- and (1.2) hue (its avatar's), said (the first line of its latest message from the user), last (when it last did something), harness, role ("coordinator" for a group's coordinator agent); all: the group's */
    list(options?: { all?: boolean }): Promise<unknown[]>;
    /** the harnesses an agent can be started on here (agents.start's `harness`), the default first: [{name, label}]. 1.2 */
    harnesses(): Promise<unknown[]>;
    /** an agent attached to the instance */
    attach(channel: string): Promise<void>;
    detach(channel: string): Promise<void>;
    /** {status, turn_over, asking, failing, stopped, name}: what it is doing; (1.3, capability chat) any agent of the home */
    state(channel: string): Promise<JSONObject>;
    /** each agent's state as it changes: items {channel, state} */
    states(options?: { all?: boolean }, each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    states(each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** a message to it, as the user, as Chat sends one -> {channel}; an agent not attached: capability message_actors -- "gatherer" its group's coordinator agent, started if it has none (1.2). (1.3, capability chat) the user's own message, as Chat's pane sends it, to any agent of the home -> {channel, queued, terminal}: `cid` the send's id, which agents.view's turns tell the message it became by; a terminal it opens cols x rows, `fullscreen`; `group` an agent's not started here (capability `message_agents`) */
    send(
      channel: string,
      text: string,
      options?: { cid?: string; cols?: number; rows?: number; fullscreen?: boolean; group?: string },
    ): Promise<JSONObject>;
    /** what it asks answered, as the user; (1.3, capability chat) any agent of the home (capability `message_agents`) */
    answer(channel: string, call: string, choice: JSONObject): Promise<void>;
    /** its turn stopped, as Chat's Esc stops it: Esc typed into the terminal the dashboard runs for it, only while it works or asks (refused while it starts or is idle: Esc would answer its harness's menu, or rewind); (1.3, capability chat) any agent of the home (capability `message_agents`) */
    interrupt(channel: string): Promise<void>;
    /** what it said and did after a row (before?: before one, 1.3): {items: [{row_id, type, parts}]}; (1.3, capability chat) any agent of the home, `group` its group (capability `transcript`) */
    transcript(channel: string, options?: { after?: number; before?: number; group?: string }): Promise<JSONObject>;
    /** a new agent of the group, its first message `text` as the user -> its channel; attached unless attach=False (capability message_actors) (capability `message_agents`) */
    start(
      text: string,
      options?: { name?: string; harness?: string; model?: string; folder?: string; attach?: boolean },
    ): Promise<string>;
    /** what Chat shows of the agent, as the page's stream carries it: items {chat} -- its turns, the one opening, its current state, what waits, what Esc took back, and `version`: the same version, the same view -- at once and as it changes; and, `detail`, {detail} (agents.detail's) at once and as the agent changes. 1.3 (capability `chat`) */
    view(
      channel: string,
      options?: { group?: string; detail?: boolean },
      each?: (item: JSONObject) => void,
    ): GalaxiaStream<JSONObject>;
    view(channel: string, each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** what ag recorded of the agent: its calls and reads, what is pending, its tasks and builds (the Details view's). 1.3 (capability `chat`) */
    detail(channel: string, options?: { group?: string }): Promise<JSONObject>;
    /** a file pasted into a message (an image), kept in the home for its agent to read -> {path}, which the message names ([Image: <path>], as Chat writes it); its media type `type`, else guessed from `name`. 1.3 (capability `chat`) */
    upload(data: Uint8Array, options?: { type?: string; name?: string }): Promise<JSONObject>;
    /** the agent's terminal, cols x rows -- `open`: opened, started if it has none (`fullscreen`: the screen its settings choose); else the one open now, resized -- and what it prints, from all that is kept: items {data (bytes), at (where they end), reset (they start over: a full screen drawn again)}, then {exit: its code} once its process ends ({exit: null, none: true}: it had none). 1.3 (capability `chat`) */
    terminal(
      channel: string,
      cols: number,
      rows: number,
      options?: { open?: boolean; fullscreen?: boolean; group?: string },
      each?: (item: JSONObject) => void,
    ): GalaxiaStream<JSONObject>;
    terminal(channel: string, cols: number, rows: number, each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** what was typed in the agent's terminal, as typed (UTF-8). 1.3 (capability `chat`) */
    type(channel: string, data: Uint8Array): Promise<void>;
    /** the agent's terminal's new size. 1.3 (capability `chat`) */
    resize(channel: string, cols: number, rows: number): Promise<void>;
    /** the agent's turns and the files and commands of each -- `turn`'s, paths relative to `cwd`. 1.3 (capability `chat`) */
    files(channel: string, options?: { group?: string; turn?: number; cwd?: string }): Promise<JSONObject>;
    /** the agent's changes to the file since then (epoch seconds): {path, changes, home}. 1.3 (capability `chat`) */
    fileChanges(
      channel: string,
      path: string,
      since: number,
      options?: { group?: string; cwd?: string },
    ): Promise<JSONObject>;
    /** the image a call's result holds, as stored in event `row`: {type, data (bytes)}. 1.3 (capability `chat`) */
    image(row: number, call: string, options?: { group?: string }): Promise<JSONObject>;
    /** the agent's own events from row `first` (to `last`), each clipped -- to its newest, what its model answered that no call has stored yet (the Messages view's). 1.3 (capability `chat`) */
    history(channel: string, first: number, options?: { last?: number; group?: string }): Promise<JSONObject>;
    /** the context one model call (`read`) was given: each item, in order (Details). 1.3 (capability `chat`) */
    context(read: number, options?: { group?: string }): Promise<JSONObject>;
    /** the user's name for the agent ("": none), given to its harness too -> {name, store, error, terminal}. 1.3 (capability `chat`) */
    rename(
      channel: string,
      name: string,
      options?: { group?: string; harness?: string; cwd?: string },
    ): Promise<JSONObject>;
    /** the agent closed, as the list's × closes it: its process ended (its turn cut off). 1.3 (capability `chat`) */
    close(channel: string): Promise<void>;
    /** a closed agent started again with no message: its terminal opened, cols x rows (the Terminal view's Open again). 1.3 (capability `chat`) */
    reopen(
      channel: string,
      options?: { cols?: number; rows?: number; fullscreen?: boolean; group?: string },
    ): Promise<void>;
    /** an agent that never started -- no process, no conversation -- forgotten. 1.3 (capability `chat`) */
    discard(channel: string): Promise<void>;
    /** `text` in the context of the agent `channel`, or of each attached one: a context_stream from `source` (the app's label), at `timestamp` (now), its `id` one told again is stored once by. 1.2 */
    tell(
      text: string,
      options?: { channel?: string; source?: string; author?: string; timestamp?: number; id?: string },
    ): Promise<void>;
  };
  readonly events: {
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
    /** fn(event) for each event of `types`, those after `after` first (0: every one), then each as it is stored -- subscribed again as the panel's connection opens again. 1.2 */
    on(
      types: string[],
      fn: (event: GalaxiaEvent) => void,
      options?: { channel?: string; after?: number },
    ): GalaxiaFollower;
  };
  readonly tools: {
    call(tool: string, args: JSONObject): Promise<JSONObject>;
    /** The panel's handler `panel_tool`. */
    handle(
      tool: string,
      fn: (args: JSONObject, caller: JSONObject) => JSONObject | string | Promise<JSONObject | string>,
    ): void;
  };
  readonly notices: {
    /** -> its id (capability `notify`) */
    send(
      title: string,
      options?: { text?: string; key?: string; show?: unknown[]; where?: JSONObject },
    ): Promise<string>;
    /** by id, or every one of a key (capability `notify`) */
    clear(which: string): Promise<void>;
    /** The panel's handler `notice_opened`. */
    onOpen(fn: (where: JSONObject, id: string) => unknown): void;
  };
  readonly docs: {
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
  };
  readonly settings: {
    /** {name: value} of each of its manifest's [[settings]]: the user's, else its default. 1.2 */
    get(): Promise<JSONObject>;
    /** The panel's handler `settings_changed`: the user changed the app's settings on the Apps page: all of them now, as settings.get answers; told to its backend and to each of its open panels. 1.2 */
    onChange(fn: (settings: JSONObject) => unknown): void;
  };
  readonly ui: {
    /** the agent in focus, as it changes */
    selection(each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** the group's actors as the dashboard's list shows them, as they change: {agents: [{channel, name, avatar, status: [kind, words], harness, cwd, role, saved, asking, asked_of, ...}], harnesses: [{name, label}] (those a new actor can start on), start_cwd (where one starts), home_dir, cwd}. 1.2 (capability `actors`) */
    actors(each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** {mode, vars}, as it changes */
    theme(each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** an attached agent's message box focused */
    focus(channel: string): Promise<void>;
    /** an actor's Chat shown (capability `message_actors`) */
    show(channel: string): Promise<void>;
    /** what the backend's panels.tell sends */
    onMessage(each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** something asked of whichever app handles it */
    intent(kind: string, options?: { data?: JSONObject }): Promise<void>;
    /** any app's link opened */
    link(href: string): Promise<void>;
    /** a native page kept over the panel, in the desktop app: {target, x, y, w, h, covered} in the panel's own coordinates, `covered` while something of the panel's is over it; null: none. Refused outside the desktop app (capability `native_view`) */
    nativePlace(place: JSONObject): Promise<void>;
    /** (capability `native_view`) */
    nativeRelease(): Promise<void>;
    /** the still picture of the native page the panel placed, while something covers it, as the desktop app sends it: items {target, url} (url null: none, the page shown again). The panel draws it where the page is, under what covers it, then ui.native_drawn. 1.2 (capability `native_view`) */
    nativeStills(each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** the still picture of native page `target` drawn in the panel: the desktop app hides the page. 1.2 (capability `native_view`) */
    nativeDrawn(target: string): Promise<void>;
    spellingCheck(word: string): Promise<JSONObject>;
    spellingLearn(word: string): Promise<void>;
    /** the panel closed */
    close(): Promise<void>;
    /** the keyboard asked for: the page focuses the panel's frame (a frame's script can't take focus from the page in every browser: Firefox's). 1.1 */
    requestFocus(): Promise<void>;
  };
  readonly instances: {
    /** the instance ended by its own app (a shell that exited): closed as the user closes one -- its agents detached, its `close` handler told, out of its task. 1.3 */
    close(): Promise<void>;
  };
  readonly history: {
    /** the group's events after a row (the agent's alone, with `channel`), light, with ag's tasks of them and each agent's latest build. 1.3 (capability `chat`) */
    outline(options?: { group?: string; channel?: string; after?: number }): Promise<JSONObject>;
    /** one event, as the transcript shows it, in parts. 1.3 (capability `chat`) */
    event(row: number, options?: { group?: string }): Promise<JSONObject>;
    /** the events whose words hold `q` (the agent's alone, with `channel`): {hits: [{row_id, snippet}], more}. 1.3 (capability `chat`) */
    search(q: string, options?: { group?: string; channel?: string }): Promise<JSONObject>;
    /** ag asked to build the agent's history now: what its group's policy says came of it. 1.3 (capability `chat`) */
    build(channel: string, options?: { group?: string }): Promise<JSONObject>;
    /** picked events (each a row, or a [first, last] run) as a file to save: {name, text} -- one Markdown transcript ("md") or the events as stored ("json"). 1.3 (capability `chat`) */
    export(rows: unknown[], options?: { format?: string; group?: string }): Promise<JSONObject>;
    /** the group's model run, in the background, over picked events, `instruction` its system message and `request` before the events, logged as `purpose`: the job as it is given -- {id, rows, messages, turns, channels, dirs, tokens, prompt_tokens, running}; refused when the history is too long for one call. 1.3 (capability `chat`) */
    complete(
      rows: unknown[],
      instruction: string,
      options?: { request?: string; purpose?: string; group?: string },
    ): Promise<JSONObject>;
    /** a history.complete job as it is once it is over, or `wait` seconds (60 at most) have passed: as it was given, and running, model, output, error, finished. 1.3 (capability `chat`) */
    job(job: string, options?: { wait?: number }): Promise<JSONObject>;
    /** a history.complete job stopped. 1.3 (capability `chat`) */
    stop(job: string): Promise<void>;
    /** what the model made -- `kind` agents (an AGENTS.md), memory or skill; `made` {output, memories, name} -- saved where `harness` reads it: `target` dir (the sessions of `directory`) or user (every one). Without `version` the plan: {files: [{path, action, text}], where, note, home, harness, version}; with the plan's, written -> {saved, where}, refused if a file changed since. 1.3 (capability `chat`) */
    save(
      kind: string,
      made: JSONObject,
      target: string,
      options?: { directory?: string; harness?: string; version?: string },
    ): Promise<JSONObject>;
  };
  readonly intents: {
    /** The panel's handler `intent`. */
    on(kind: string, fn: (data: JSONObject) => unknown): void;
  };
  readonly links: {
    /** The panel's handler `link`. */
    onOpen(fn: (form: string, values: JSONObject, part?: string) => unknown): void;
  };
}

/** `window.Galaxia`, which /_galaxia/galaxia.js sets. */
export interface GalaxiaGlobal {
  /** The panel connected to the page around it: its object, bound to the instance it shows. */
  connect(): Promise<Galaxia>;
}
