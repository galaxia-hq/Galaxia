// Galaxia's system tier, as the panel's `galaxia.system` has it (frontend/packages/kit/src/galaxia.js), generated
// from the interface's definition (data/definition.json's `system`) by frontend/packages/kit/scripts/gen-kit.mjs:
// `pnpm gen:kit` writes it again, and `pnpm check:kit` fails when it is stale. Not edited by hand.
//
// What only Galaxia's own apps -- first party: shipped with it, in its repository's apps/ -- may call: versioned with
// Galaxia itself, no promise kept to any other app, free to change in any commit; any other app is refused each call,
// whatever its manifest asks. Declared apart from galaxia.d.ts, so that no other app's types show them. A system call
// named as a public one (agents.send) is the system tier's when such an app makes it: its own parameters, its reach.

import type { Galaxia, GalaxiaStream, JSONObject } from "./galaxia";

/** The system tier's calls, bound to the panel's instance, part by part: `galaxia.system`. */
export interface GalaxiaSystem {
  readonly agents: {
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
    /** what Chat shows of the agent, as the page's stream carries it: items {chat} -- its turns, the one opening, its current state, what waits, what Esc took back, and `version`: the same version, the same view -- at once and as it changes; and, `detail`, {detail} (agents.detail's) at once and as the agent changes; `chat` false: no {chat} (the Details view's: {detail} alone); and, `actor`, {actor} -- the agent as the home lists it (its session, its state, what it asks, what Esc took back; null: none) -- and {harnesses} ({info, default, terminals}: the harnesses' facts, as the home has them, and whether the dashboard runs agents' terminals) at once and as the home changes (capability `chat`) */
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
  };
  readonly history: {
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
  };
  readonly ui: {
    /** the agent pane the panel draws (its app's manifest's [panel] slot "agent": a panel for each agent pane, bound to no instance), as the page has it, as it changes, what is now first: {group, channel, view, minimizable, alone, focused} -- the agent it shows (group and channel null: none yet, the page's home not come), the view picked for it (kept with the pane by the layout), whether ui.set_mode("compact") would take now (something whole left above or below it), whether it is the page's own pane with no other beside it (its head then names no one: the list's selection does), and whether it is the pane in focus (capability `chat`) */
    pane(each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
    /** the view picked in the agent pane ("files", "terminal", "history", ...): kept with the pane by the layout, in its task's arrangement, and given back in ui.pane's items (capability `chat`) */
    setView(view: string): Promise<void>;
    /** every group's actors as the dashboard's list shows them, as they change, what is now first: {gatherers: [{name, agents}], harnesses, home_dir, cwd} -- the agent pane's: a message between actors names one of any group (a coordinator agent's) (capability `chat`) */
    allActors(each?: (item: JSONObject) => void): GalaxiaStream<JSONObject>;
  };
}

/** The panel's object for an app of Galaxia's own: `galaxia.system` too (`galaxia.has("system.agents.view")`). */
export interface GalaxiaFirstParty extends Galaxia {
  readonly system: GalaxiaSystem;
}
