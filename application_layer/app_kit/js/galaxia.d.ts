// The panel's `galaxia` object (application_layer/app_kit/js/galaxia.js, served to every panel at /_ag/galaxia.js), generated
// from galaxia_app's definition (application_layer/galaxia_app/galaxia_app/definition.py) by frontend/scripts/gen-kit.mjs:
// `pnpm gen:kit` writes it again, and `pnpm check:kit` fails when it is stale. Not edited by hand.
//
// The calls are the backend's `galaxia.at(instance)`'s, with the same names -- camelCase where the definition has
// snake_case -- bound to the instance the panel shows; `ui` is the panel's alone. A call's required parameters are its
// arguments, in order; its optional ones an object after them, by name. A call answered by a stream returns a
// GalaxiaStream: `for await` its items, or `.on(fn)` (a function as its last argument is the same), and `.close()`.

/** Protocol 1.2: within a major version only additions. */
export type GalaxiaProtocol = "1.2";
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

/** The panel's `galaxia` object: `await Galaxia.connect()`. */
export interface Galaxia {
  readonly protocol: GalaxiaProtocol;
  readonly instance: GalaxiaInstance;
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
  };
  readonly events: {
    /** its own types, the context types, and those its capability `reads` names; oldest first */
    read(types: unknown[], options?: { after?: number; channel?: string; limit?: number }): Promise<unknown[]>;
    /** each as it is stored */
    subscribe(
      types: unknown[],
      options?: { after?: number },
      each?: (item: JSONObject) => void,
    ): GalaxiaStream<JSONObject>;
    subscribe(types: unknown[], each: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** its own types, or context_stream / environment_update for an agent to see (channel: that agent) */
    insert(events: unknown[], options?: { channel?: string }): Promise<void>;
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
  readonly intents: {
    /** The panel's handler `intent`. */
    on(kind: string, fn: (data: JSONObject) => unknown): void;
  };
  readonly links: {
    /** The panel's handler `link`. */
    onOpen(fn: (form: string, values: JSONObject, part?: string) => unknown): void;
  };
}

/** `window.Galaxia`, which /_ag/galaxia.js sets. */
export interface GalaxiaGlobal {
  /** The panel connected to the page around it: its object, bound to the instance it shows. */
  connect(): Promise<Galaxia>;
}
