# Galaxia: design

Galaxia runs coding agents (Claude Code, Codex, Antigravity, OpenCode, Pi) and the applications around them: the
platform, its apps, and the tools agents call. It is built on **ag**, the context manager, which it runs agents with.

This repository started as a copy of `actor-gatherer`, with ag inside it. The plan below moves the code into two layers.
From stage 8 (step 14) ag and `harness_kit` were a dependency, a repository of their own, github.com/szeighami/ag
(actor-gatherer's two packages with their history, and the changes made here), at a tag; since step 16 they are back
in this repository, with that history (`ag/`, `harness_kit/`, their tests `ag_tests/`), until steps 17-19 move them
into the agent layer and core ("Steps 16-21: one repo, the plan").

## Glossary

One name for each concept of the agent layer (step 20c: the inventory's glossary, the user's decisions of 2026-11-30).
Code, internal docs and AgentAPI use these words; what the user and agents see keeps its own ("actor" in the Sidebar,
Chat and `galaxia actors`; "gatherer" in the settings, folders, columns, variables and flags step 21's home move
renames). A term's type, where it has one, is the model's (galaxia/agents/model/agent.py): `AgentId`, `GroupId` (plain
`str`), `HarnessName` (a NewType of `str`), `Role` and `RunPhase` (str enums, their words what the store, the log and
AgentAPI's wire say: step 21's harness type cleanup).

| Term | What it is | Not called |
|---|---|---|
| **agent** | A harness session the agent layer runs, or has seen in the log. | actor (but in what users see), session (as an agent), channel (as an agent), crew |
| **agent id** (`AgentId`) | The id an agent is kept under in the log: its `channel` property. | session_id, channel_key (outside the store's columns) |
| **harness session** | The harness's own id for the session (Claude Code's session, codex's thread, agy's conversation). | harness_id, started_as (outside the store) |
| **group** (`GroupId`, its name) | The agents that share context. An agent alone is a group of one, `self:<its id>`. | gatherer (but in the policy interface's public names: `gatherer_id`, `GathererStore`, `Gatherers`) |
| **group title** | The user's words for a group: the platform's. | title (alone) |
| **coordinator** | An agent with the coordinator role. | gatherer agent, crew, manager |
| **role** (`Role`) | What an agent is for besides its messages: coordinator (`Role.COORDINATOR`), or none (None). | (an attachment in `role`) |
| **scope** | Whom a coordinator coordinates: all, groups, agents, and the platform's label for it. | over, node (the platform's) |
| **attachment** | The platform's: an app instance an agent may use (its task's, or its group's), and the one an app's own agent was started for. The agent layer has none. | role JSON, app/key |
| **watch** | An agent's request to be told when another stops working (`galaxia actors when`). | when |
| **event** | One row of the log, read: its row, type, time, agent, payload, text, properties. | row, entry, item (as rows) |
| **record** | An event that is not the conversation: a hook's, a harness's record's, the runtime's, coordination's, the platform's. | fact (but a harness's record's: `Facts`) |
| **event type** / **property** | A declared kind of event (the agent layer's catalog, `model/event_types.py`), and a value it carries (`p_<name>`). | type_id (outside the store and the policy interface) |
| **log** | The events and their types: core's. | ag's log, context.db, the gatherer's database |
| **model call** | One request a harness makes to its model (`model_call`), with its answer or failure. | read (as a call), call |
| **context read** | What the context manager built for one model call (`_reads`); `read_id` is its id. | read (alone) |
| **part** | A piece of an event, read by its harness's transcript rules (`Part`, of a `Kind`). | piece, item |
| **build** | The policy's rebuild of an agent's history. | analysis |
| **history task** | A span of an agent's history the policy names (the policy's `tasks`). | task (the policy's) |
| **context job** / **model job** | The worker's background work / a `complete` call to the group's context model. | job (alone) |
| **task** | The platform's: agents and app instances worked on together. | — |
| **background task** | Work a harness started and went on without. | Task (AgentAPI's `types.Task`), Background |
| **harness** (`HarnessName`, its name) | A kind of agent program Galaxia runs (Claude Code, Codex, Antigravity, pi, opencode): one plugin, its info and its parts (step 20c). An agent's is never empty: the store gives the default (`DEFAULT_HARNESS`, Claude Code) to one nothing recorded a harness for, and StartSpec to a start that names none. | harness_kit, rules, kinds, facts |
| **hook** | A harness's proxy hook in a hook server. | context manager (as a hook: its class names stay until step 21, which hook servers are started by) |
| **policy** | A context-management plugin (`ag_interface`, `context/interface/` from step 21). | context manager (as a policy) |
| **context manager** | The service that runs a group's policy: the manager and its worker. | the Gatherer (as a service) |
| **context model** | The model a policy calls (`[policies.llm]` until step 21). | the Gatherer |
| **context source** | An app's part asked before each model call (step 20). | poller |
| **settings** | `config.toml` and a group's `gatherer.toml` (`groups/<g>.toml` from step 21), parsed by `settings/` alone (step 20c's phase 6). | config, entry, section |
| **home** | Galaxia's home folder: core's. | AG_HOME, ag home (outside step 21's move) |
| **status** | What the reducer says an agent is doing (`StatusCode`). | code, the runtime's status |
| **run phase** (`RunPhase`, `Agent.status`) | The runtime's phase of an agent's process: starting, running, idle, terminal, stopped, failed. | status (the runtime's) |
| **ask** | What an agent waits on the user for: a question, a plan, a permission, a menu. | asking, dialog, shown |
| **agent state** | The reducer's state of one agent. | Tracked, memory |
| **terminal** | The pty an agent runs in, and its screen. | — |
| **runtime queue** / **harness queue** / **sent message** | Sends kept for the turn's end (the runtime's) / the harness's own queue (`message_queued`) / a message sent from Chat (`chat_sent`). | queue, queued (alone) |
| **app** / **app instance** | An installed app / one opened copy of it. | — |
| **launch contributions** | What the platform gives an agent at launch: its tools, its edit guard, its instructions. | contributions (alone: the apps' commands, menus, badges and status are the platform's) |
| **name** / **title** / **label** | An agent's display name / a group's (the user's) / a kind's display name (a harness's, an app's). | — |
| **feed** | The agent layer's change notifications. | ring, doorbell, notify, rings |

## Two layers

```
Browser (frontend/)            one React app over one store
   │  HTTP + one WebSocket     the front end talks only to the application layer
   ▼
Application layer              application_layer: the platform, its apps' host, the tools agents call
   │  AgentAPI                 the only way across
   ▼
Agent layer                    agent_layer (this repo) on top of ag (imported, unchanged)
   │
   ▼
Agents                         processes the agent layer runs, in a terminal or headless
```

**Rules**, checked by `tests/test_layers.py`:

1. The front end talks only to the application layer.
2. The application layer reaches the agent layer only through `agent_layer.api`, and imports nothing of ag or
   `harness_kit`, which lie beneath the agent layer (but the test harness, which builds a test's home with ag's own
   code: listed in the test), nor of
   `home_kit`, the agent layer's kit for the home: its data is its own (step 13a).
3. The agent layer imports nothing of the application layer. It reaches it only through what it is given when it
   starts an agent (its *contributions*: tool servers, hooks, instructions, pollers).
4. ag imports nothing of Galaxia.
5. The top level holds no Python package but `agent_layer`, `application_layer`, `home_kit` and `tests`. Galaxia
   comes with no app: each is a repository of its own.

The one path that does not go through `AgentAPI`: agents call app tools at the application layer's `/mcp`, with a token
the agent layer gave them. The application layer asks the agent layer who the token belongs to (`whoami`).

## The agent layer

ag stays as it is and keeps doing what it does today: knowing each harness (`harness_kit`, adaptors, launchers),
capturing what agents do (hook servers, proxy hooks, session-file followers), building each model call's context
(policies, pollers, builds), and keeping the event log (`~/.ag/context.db`).

`agent_layer/` is new and sits on top of it, in five modules:

| Module | What it does | Where it comes from |
|---|---|---|
| `runtime` | Starts, messages, stops and answers agents. One runner per agent with its own command queue; a terminal driver (pty) and a headless driver; the groups merged into others. | `ag_dashboard/sessions.py` (rewritten), `merges.py`, `naming.py` |
| `state` | What each agent is doing now: one reducer, `step(state, event) -> state`, over the event log; an agent state per agent (AgentAPI's `AgentNow` since step 20c's protocol 7); a feed of changes by version. | Replaces the status code in `data.py`, `chat_view._state`, `live.py`, `sessions.py`'s flags and the front end's |
| `coordination` | The organization tree (everything → folders of groups → groups → folders → agents), coordinators over a node of it, messages between agents, watches. | `coordination.py`, `coordinators.py`, `groups.py`, `placement.py`, `folders.py`, `gatherer_folders.py` |
| `log` | Every read of ag's tables (events, turns, transcript, a call's context, files touched, search), and `insert`, the one way anything writes to the log. | The SQL in `data.py`, `history.py`, `files.py`, `chat_view.py` |
| `api` | `AgentAPI`, a token per agent, and the daemon that runs the layer as one long-lived process. | New |

How they connect:

- `runtime` launches agents through ag's launchers, so ag captures them as it does today. It writes what it does
  (started, message sent, keys typed, process ended) into ag's log as events.
- `state` hears ag's doorbell, reads the new events in row order, and updates its records. It never touches a process.
  `runtime` learns that a turn ended from `state`'s feed, so it can send the next queued message; the daemon connects
  the two, and neither imports the other.
- `coordination` acts on `state` (watches) and through `runtime` (send, start).
- `log` is the only module that reads ag's tables, and the one that writes them: what the application gives it to
  write (AgentAPI's `insert`: an app's events, the apps' host's records) and what the agent layer writes of its own (an
  agent's name, what the platform did -- a message sent from Chat, an answer, keys typed --, its facts, its groups'
  and folders' records): with ag's own code, in the agent layer's process (`log/writer.py`), as `ag home insert` did --
  one thread, in the order asked, nothing of ag's database held open between inserts (step 13b).
- What the agent layer knows of each harness (`harness_kit`) stays in it: the application asks AgentAPI (`harnesses`,
  `start` with no harness named), and gives an agent its edit guard as a url the agent layer asks, from a guard of its
  own run as the agent's harness takes one (`runtime/edit_guard.py`; step 13b).
- The layer's own data (the sessions it started, folders, watches, state snapshots) is in its own folder of Galaxia's
  home, `<home>/agent_layer/` (`agent.db` and beside it: "Step F as built"; the home's layout: "As built (Galaxia's
  own home)"), which the application never opens.

**The home's reads** (2026-11-27). What the list shows of each agent -- its events and when, its reads and their sizes,
its last message, its recap, name, harness, process -- is kept per database by `log/home_index.py` and brought up to
date at each read of the home from the rows written since, by row id (ag never deletes one): a read costs what changed,
not the database. Before, `data.Kept` re-read the channels ag's notifications named, read a group whole on any write
that named none, and read every group whole again every 30 s in the background for what time alone changes; on a home
of 400 actors and 3.4 GB that background read took longer than its 30 s, so it never stopped. What it caught, and how
each is caught now: a notification lost (the rows after the last one read, at the next read; the files' check rings
within 5 s); an in-place change -- the events withdrawn and sent again, the tasks saved (each compared by a cheap mark
per read), a read's sizes counted after its call (ag's "counts", which `Kept.changed` passes on); a process that ended
with no word (each recorded process asked at every read; those seen running watched, `live.watch_processes`, and rung
once one has ended); a turn gone stale (the reducer's, rung at its due time: `wake_at`, as before); an actor moved
(its group's members read with each read, placement.py's, as before). The index keeps a snapshot in agent.db
(`home_index`, `home_index_channels`) while the layer serves, so a restart reads only what came after it; its first
build on a home is one pass over the log. `GALAXIA_HOME_INDEX_CHECK=1` compares every answer with the SQL read
(`data._agents`), which one-off reads (`home()` with no `Kept`: a snapshot, a command) still use.

What else a read did once per group or per session, as a home grows in groups, sessions and apps (home-read, measured
on big_home.py's home given a real one's shape by tests/probe/home_shape.py: a dozen groups, 25 actors on their own, a
session row each, 40 app instances and 3,000 notifications, 60 answers from the page): a read opens each database once
(`data._Reading`: in the home's one database every group's is that file), in one read transaction, and works out its
placement once (placement.py's members and instances of each group, kept with the placement it read); the sessions'
stored answers are read for all of them at once, by the type's index, from the newest read on (`answers_given`), where
each session's newest facts were read by its channel's index -- a long session's every event -- on the first read
after any start; what an answer became (`answer_result`) is looked for again only once its agent has a newer row, then
among the rows since alone -- the index keeps each channel's newest row and what its answers came to, in its snapshot
too (VERSION 2) -- where a permission's, which no tool's result carries, was a scan of its session's every tool result
on every read. The apps' open
notifications are the server's (application_layer/server/app_notices.py's `Kept`): the host's records read on from
the newest one read, one `app_events` call a read, where `home_agents` carried every notification ever sent, in every
group's `app_records`, read and parsed once per group -- the server asks it with no `app_record_types` (a snapshot
still does). The app host's first list of every group's apps reads the one database's records once, not once a group, and only
those its instances' load uses (app_host.py's `load_groups`, LOADED). The socket's encoding passes JSON's own values
by their exact type first (types.py's `plain`). On that home (tests/probe/home_speed.py's `server`, a loaded machine): a
warm GET /api/home 3.2-4.0 s, 0.76-1.35 s of the daemon's CPU, before; 37-59 ms, 28-46 ms of it, after; the first
home.watch item 3.5-4.3 s before, 56-117 ms after; a first start's first /api/home 110 s before, 24 s after, a second
start's 79 s before, 1 s after. A first start still replays the log through the reducer (state's follower)
and builds the index -- one pass each, about 12 s and 9 s on that home -- before its first read can answer; a second
start reads both snapshots and what came after. A home's read takes no read transaction before the index's own (its
snapshot taken under the index's lock): one older than the index is taken for a database made again, read from its
start.

## The application layer

`application_layer/` holds the platform's server (`server/`: its routes, the apps' host, the tool gateway, the page it
serves), the installer (`installer/`: finding, installing and updating apps, each app's own environment, Galaxia's
index, a home's first run), the interface -- `interface/`, `galaxia_interface`: the contract between Galaxia and its
apps as data, with its test vectors and the Python both sides share ("Apps: the contract") -- what apps are written with
-- `sdk/`, `galaxia_app`, the library an app in its own process is written with (each its own package and pyproject,
standard library only: the `galaxia` object, carried over the app's stdin and stdout), and the panel kit the server
serves every panel (`frontend/packages/kit`'s build, in `server/panel_kit/`) -- and `testing/`, what an app's repository
tests itself with; the page is `frontend/compositor/`. Galaxia ships only its first party apps (`apps/` at the
repository's root, none yet: "Apps: the contract"); the apps a home starts with (Files, Notes, the Browser, the LaTeX
editor, DocWriter, Paper news, Slack, Terminal) are repositories of their own (github.com/szeighami/galaxia-<app>),
listed by Galaxia's index (`installer/index.toml`) and installed from git by a home's first run
(`installer/first_run.py`) into Galaxia's home, `<home>/apps/`; the file editor Files and the LaTeX editor build on is a library of its own (galaxia-fileedit, its
Python package with its panel's code inside, which an app's backend serves its panel: "The end"). How apps run in it:
"Apps: the platform".

| Module | What it does | Where it comes from |
|---|---|---|
| `server` | HTTP routes, the middleware (Host check on every request, writes from its own page only), the WebSocket sync hub (snapshots and patches by topic), uploads | `server.py`, `app.py`, `api/` |
| `views` | What the screen shows, built from `AgentAPI`: the list (adding Finished and Saved, which depend on what you have seen), Chat, History and its extracts, Files, Details, the monitor, Settings | `data.py`'s home assembly, `chat_view.py`, `history.py`, `files.py`, `monitor.py`, `settings.py` |
| `prefs` | Your UI choices: tasks, hidden, titles, seen, saved, avatars | `tasks.py`, `task_links.py`, `hiding.py`, `titles.py`, `seen.py`, `saved.py`, `avatars.py` |
| `apps` | The apps: host, catalog, schedules, notices, live docs, the gateway (`/mcp`); each app's backend a process of its own, its calls checked by its capabilities in one place (`server/apps/`); plain shells are the Terminal app's (an app like any other) | `app_host.py`, `app_*.py`, `apps/`, `livedocs.py`, `tool_gateway.py`, `access.py`, `mcp.py` |
| `agents` | The only caller of `AgentAPI`: the client, the contributions every agent is started with, the feeds into `views`, the terminal relay | New |

What the application keeps is its own, at the top of Galaxia's home (`server/galaxia_home.py`: the home's layout), apart
from ag's home in it (`<home>/ag/`): `server/store.py` keeps its database there, `galaxia.db`, and its files are
beside it (step 13a, "The end"; "As built (Galaxia's own home)"). A change reaches the screen in one path: the agent layer's feed arrives
at `agents`, `views` recompute the records it affects, and the server's sync hub sends a patch to the pages subscribed
to that topic.

## AgentAPI

One Python interface in `agent_layer/api`. It runs in-process first; once the agent layer is its own process, the same
calls go as JSON lines over `~/.ag/agent.sock`.

| Group | Calls |
|---|---|
| Agents | `start`, `send`, `stop`, `answer`, `close`, `reopen`, `discard`, `rename`; `agents`, `state`, `agent_now`, `detail`, `harnesses`, `models` |
| An agent's terminal | `open_terminal`, `type`, `resize`, `output` |
| What agents ask of one another | `actors_list`, `actors_coordinators`, `actors_show`, `actors_who`, `actors_send`, `actors_new`, `actors_apps`, `actors_when`, `actors_watches`, `actors_unwatch`; the platform's alone, `actors_reach`, `actors_find` -- an agent's galaxia actors, straight to the agent service, each answered as its asker (step 22.4b: actors_op gone) |
| Organization | `make_group`, `rename_group`, `merge_groups`, `split_group`, `move`; `set_scope`, `scopes`, `covering`. A coordinator is `start` with `role="coordinator"`, then whom it coordinates `set_scope` (step 19b, phase 4: the list's folders are the platform's). |
| History | `events`, `event_body`, `event`, `transcript`, `read`, `group_events`, `tasks`, `find`, `picked_events`, `image`, `build`, `complete`, `save_for_harness` |
| Apps' events | `app_events` |
| Settings, identity | `config`, `set_model`, `set_defaults`, `save_config`, `whoami`, `contribute` |
| Feeds | `changes(since)`, `new_events(after)`, `output(terminal)` |

- Every command answers `v`, the version at which its effect appears in `changes`. The application layer passes it on
  to the browser, which shows the change at once and confirms it when that version's patch arrives.
- `changes(since)` replays everything after `since`, or starts with a snapshot when `since` is too old.
- Errors are `NotFound`, `Refused` (with its reason), `Gone` (the process ended) and `Invalid`.
- `StatusCode` holds only what the agent layer knows: starting, running, background, asking, idle, stopped, failed,
  error, closed. Statuses that depend on the person using the platform (Finished, Saved) are the application layer's.
- A call's arguments and its answer go as JSON by the types they are declared with (`types.py`'s `plain` and
  `typed`): dataclasses as objects, enums as their values, tuples as lists, bytes as base64 text. A dict's keys are
  text. An error the agent layer did not mean to raise comes back as `AgentAPIError` itself, its text kept.
- **Described as data** (step 13b): `data/agent_api.json` (its format `data/agent_api.schema.json`, read by
  `definition.py`), as the app interface is: every call -- AgentAPI's by the groups above, those not served yet marked
  so, and the transitional ones with the stage that removes each -- with its parameters in order (their types, their
  defaults, those named alone), its answer and whether a feed answers it; every type they take and answer (aliases,
  enums, records with their fields and defaults, the tagged union of the application's changes of groups); the errors;
  and what crosses the other way: the services the application registers (each call, and what the daemon does with it
  while no application is connected), the event it tells, the daemon's own calls. `PROTOCOL_VERSION` is its
  `protocol`. Generated of it (`python -m agent_layer.api.generate`; `--check`): `calls.py` -- the AgentAPI Protocol
  (`protocol.py` names it), the client's calls (`Calls`, which the loopback and the socket client are: each call a
  method handing its arguments, by name, to `_call`) and the tables each side types a call's arguments and answer by
  (`CALLS`: what the loopback and the daemon serve, no other; `CALLBACKS`, `AWAY`, `TOLD`: what the daemon calls back;
  `DAEMON`). Written by hand and held to it (tests/test_agent_api.py): LocalAgentAPI's calls, types.py's and
  application.py's types, errors.py, the services' interfaces, and DESIGN.md's tables (this one, the transitional
  calls', the boundary's). Enough for a client in another language: a TypeScript one comes with step 15.
- `loopback.py` sends every call through `json.dumps` and `json.loads` to a `LocalAgentAPI`, in one process; the
  platform uses it with `GALAXIA_AGENT_API=loopback`. A feed answers an iterator of JSON-safe items.
- `client.py` sends them over the home's daemon's socket ("The socket", below): how the platform reaches its agents
  by default ("The switch").


## The boundary

What crosses between the two layers, call by call (stage 7's first step: every one of them works through the
loopback). Nothing live crosses: no object of the other layer, no context manager, no lock, no hub.

**The application's calls of the agent layer.** Each takes and answers what its row says ("dict" is JSON's object,
of today's shape; `v` is `Version`, an int). "JSON at 187eb9b": whether it went through JSON as it was before this
step; "now" what changed.

| Calls | Take | Answer | JSON at 187eb9b | Now |
|---|---|---|---|---|
| `start` | `StartSpec` | `Started` | yes | |
| `send` | agent, text; sender, cid, group, cols, rows, fullscreen | `Sent` | yes | |
| `stop`, `discard` | agent | `v` | yes | |
| `answer` | agent, ask_id, choice: dict | `v` | yes | |
| `rename` | agent, name; group, harness, cwd | `Renamed` | yes | |
| `detail` | agent; group | dict | yes | |
| `models` | harness | dict | yes | |
| `harnesses` | nothing | [`Harness`] | new | step 13b: what the server knew of harnesses itself (harness_kit's: those an app's agent may start on, the default one), as plain data; `start` with no harness named ("") starts on the default |
| `open_terminal` | agent, cols, rows; fullscreen, group | the terminal's id | yes | |
| `type` | terminal, data: bytes | nothing | no: bytes | bytes as base64 |
| `resize` | terminal, cols, rows | nothing | yes | |
| `make_group`, `merge_groups`, `split_group`, `move` | names, agents | dict (what was made, what moved) | yes | step 19b, phase 4: no folder in them (before: folder nodes, `under`, `to_folder`, `here`) -- the platform files what moved in its folders after |
| `set_scope`, `scopes`, `covering` | coordinator and `Scope`, or agent | `v`, {agent: `Scope`}, [`Covering`] | new | step 19b, phase 4: whom a coordinator agent coordinates, as the platform makes it of its folders; the coordinator agents over an agent, the nearest first |
| `make_folder()`, `rename_folder()`, `move_folder()`, `close_folder()`, `file()`, `delete_folder()`, `reopen_folder()`, `folders_in_groups()`, `folders_of_groups()`, `places()`, `place_group()`, `groups_op()`, `tree_text()`, `tree()` | folder nodes, names, agents, groups | the folders, `v` | yes | gone, step 19b, phase 4: the list's folders are the platform's (application_layer/server/folders/: kept where they were by kept.py until step 21), `ag groups` and platform_ls with them; a folder closed is AgentAPI's `stop` and `discard` of its agents |
| `transcript`, `read`, `build` | agent or a read's id; group | dict | yes | |
| `group_events`, `tasks`, `find`, `picked_events` | group; agent, after, limit, preview, a query, around, or rows | dict | new | step 19b, phase 3b: the view's general reads of a group's history -- its events light after a row, ag's tasks and each agent's latest build, the events whose words hold a query (each one's words around the match), the rows picked whole in parts with their agents' working directories and user messages -- of which Chat's backend makes the History view (apps/chat/backend/src/history/) |
| `outline`, `search`, `history_text` | group; agent, after, a query, or rows | dict, text | yes | gone, step 19b, phase 3b: the History view's layout -- its outline, a search's snippets, the Markdown transcript -- is Chat's backend's, of the reads above |
| `files`, `file_changes` | agent, turn, path, since; group | dict | yes | gone, step 11b: a turn's files and a file's changes are Chat's backend's (apps/chat/backend: view/files.ts), asked by the platform through its app host (application_layer/server/chat_turns.py) |
| `image` | row, call_id; group | (media type, bytes) | no: bytes | bytes as base64 |
| `complete` | group, prompt, instruction; purpose, agent | the job's id | yes | step 19b, phase 3b: given the prompt, which Chat's backend makes of the rows picked (before: the rows, and `request` before them) |
| `save_for_harness` | kind, made: dict, target; directory, harness, version | dict: the plan, or what was written | yes | new: what the History view's extracts did with harness_kit's `saves` (application_layer/server/extracts.py's `plan`, `save`), done where the harnesses are known (agent_layer/runtime/saves.py) |
| `insert` | group, events: [dict]; agent, properties, types: [`EventTypeSpec`] | `v` | yes | gone, step 19: the platform writes apps' events to the log service itself, after its capability check (application_layer/server/events_log.py); before, types as AgentAPI's own `EventTypeSpec` (a name, its `PropertySpec`s: plain data), of which ag makes its EventTypes; the application made ag's types of the manifest's before, importing ag. Step 13b: written with ag's own code in the agent layer's process (`log/writer.py`), not `ag home insert` |
| `app_events` | group, types; after, agent, agents, properties, limit | [`Event`] | yes | |
| `events`, `event_body`, `agent_now` | agent, group; after, before, types, skip, turns, limit, preview, stored, reads_after -- or a row and a path | `EventPage`, a value, `AgentNow` | new | step 11b: an agent's events from a cursor, one body of one whole, and what is its own beside them as the home lists it ("Step 11b: the plan") |
| `config`, `set_defaults`, `save_config` | the file's text and version, or defaults | dict | yes | |
| `set_model` | model; api_base, key_env | `ModelSet` | yes | |
| `sessions`, `session` | (agent) | [dict], dict: a session's row | yes | |
| `home_records` | group, agents | [dict] | yes | |
| `put_away` | agent, unused_since | bool | yes | |
| `actors_op` | actor, op, body: dict | dict | yes | gone, step 22.4b (AgentAPI 9): `galaxia actors`' calls each its own, below |
| `actors_reach`, `actors_find` | ref, ownable; actor | `Reach`, `ActorShown` | new | step 22.4b: whom an agent reaches, and the agent a name names for it -- what the platform asks for its own `galaxia actors folders`, `folder`, `move`, `save`, `unsave`, `alone`, as the platform for the agent (`actor`); the rest of `galaxia actors` is the agent's own calls (`actors_list`, ...: "What agents ask of one another", above), made of the agent service by the command itself, which the platform's /api/actors/<op> passes on for one release |
| `read_by_kind`, `agent_history`, `event_parts` | a read's id, agent and rows, or a row; group | dict | yes | |
| `stored_events` | group, rows | [dict] | yes | |
| `job`, `stop_job` | job's id; wait | dict, nothing | yes | |
| `output_after` | terminal, since, wait | (bytes, end, reset, exit code) or None | no: bytes | bytes as base64 |
| `move_plan`, `merge_plan` | groups, agents | dict | yes | step 19b, phase 4: no folder in them |
| `runs_under`, `has_calls`, `group_names` | group, or agent and group | text, bool, [text] | yes | |
| `set_role(agent, role)` | agent, role | `v` | yes | gone, step 20c phase 5 (AgentAPI 7): an app's own agent is the platform's to record, the agent layer's role coordinator or none |
| `writers` | directories, since | {path: [dict]} | yes | |
| `has_log`, `merged` | group, or nothing | bool | new | gone, step 19: the home's paths, core's (galaxia/core/home.py's `log_db`), read by the platform itself; before, step 13a: what the apps' host read of ag's files itself (home_kit's `db_path`, `merged`): whether a group has its log yet, to write its records held till then; whether the home's groups are in its one database, to name a context event's group |
| `start_watching`, `serve_at`, `listening`, `shutdown` | (url) | nothing, text | yes | `shutdown` also ends every feed |
| `home_agents` | app_record_types | dict | yes | read with no change of groups half made; names due typed as it reads |
| `start_options`, `snapshot` | (app_record_types) | dict | yes | |
| `chat_view` | agent, group | dict | yes | gone, step 11b: Chat's view is Chat's backend's, of `events` and `agent_now` |
| `hub()` | nothing | the hub: an object | no: live | gone: `rings(since)`, a feed of `Ring` {v, group, agent, what} that the application's own hub (`application_layer/server/hub.py`) is rung with |
| `rings` | since: `v` | an iterator of `Ring` | new | the agent layer's changes, each as it comes, until it shuts down (`agent_layer/api/local/rings.py`) |
| `settled()` | nothing | a context manager, held across the home read | no: live | gone: `home_agents` reads under it itself; the application reads its records again if it was told of a change of groups meanwhile (`ApplicationSide.changes_told`) |
| `renames_due(home)` | the whole home, back | nothing | yes, but the whole home went back | gone: done by `home_agents` |
| the Server's `sessions`, `crew`, `known`, `calls`, `listener`, `fallback` | nothing | the agent side's objects (tests read them) | no: live | gone: tests reach them through `agent_layer.api.local.testing` |

83 calls before this step (39 of AgentAPI, 44 transitional) and the agent side's objects: three calls were not JSON-safe
by their types (bytes: `type`, `image`, `output_after`), two handed out something live (`hub`, `settled`), one sent the
whole home back (`renames_due`), and the application reached the agent side's objects twice (`.parts.branches`,
`_start_branched`) besides the Server's properties for tests. Now 81 calls (39 and 42: `rings` for `hub`; `settled` and
`renames_due` gone), every one through JSON. Then the live documents' crossing made four more of what the
application had called on the Branches object: 85. Agent branches -- an actor in a git worktree of its own, what it
changed merged into the project's files -- were removed later, and 13 calls with them (`projects`, `set_projects`,
`branches`, `set_approval`, `decide`, `opened`, `settle`, `pending`, `waiting`; the transitional `session_on_branch`,
`branch_row`, `listed_branch`, `home_branches`), and the live documents the agent layer was given at build: the rows
above are what is left.

**What crosses the other way at build.** `build(live_updates, contributions, application)` hands the agent layer two
things of the application's, which it calls back. Over the socket each becomes a call the daemon makes of the
application (answered), or an event it sends (not answered): the services the application registers as it connects
("The socket", below). (A third, the live documents, which agents' branches merged into by path, went with them.)

| Given at build | Calls the agent layer makes of it | JSON now | Over the socket |
|---|---|---|---|
| Contributions (`tool_gateway.PROVIDER`) | `launch(session) -> Contributions` (an edit's guard an EDIT hook's url, which the agent layer asks from a guard of its own: step 13b), `listed(session, server) -> when` | yes (a session's row; dataclasses) | `launch`: a call back, as an agent is launched. `listed`: an event the application sends when its MCP server lists its tools, which the daemon keeps |
| The application's side (`ApplicationSide`) | reads: `group_titles`, `saved`, `tasks`, `runs_apps`, `apps`, `app_instances`; writes: `give_title`, `save`, `unsave`, `start_app_agent`; told: `groups_changed(GroupMade or AgentsMoved or GroupMerged)`, `agent_discarded(group, agent)` (step 13a: an agent that never started, forgotten -- the application's own rows of it in its own database now, which the agent layer's discard reached before) | yes: `App`, `AppInstance`, `AppAgent` and the changes are `types.Base`, each change tagged (its `TAG`) | reads and writes: calls back, answered. `groups_changed`: a call back made while the change holds its lock, answered (a refusal reaches the change's caller), so the application must answer it without calling the daemon back on anything that waits for that lock |

Also given, not called back: `data.GROUP_TITLES` is the side's `group_titles`. Shared code, not calls: the application
runs `environment.without_agent`, `roles` and `where` in its own process -- `where`: the home the agent layer keeps to
in that process, under which the application keeps its own folder, and ag's key of a group's name (step 13a). (What a file of text is and how its lines merge
three ways, which the agents' branches shared, is the live documents' own again: `livedocs.py`.)

## The socket

`agent_layer/api/wire.py`: JSON lines over the Unix socket `<home>/agent.sock` (mode 0600), both ways on one
connection -- but for a home whose real path is too long for a socket's (AF_UNIX's 104 bytes on macOS, 108 on Linux),
whose socket is `galaxia-<hash of that path>.sock` in the temporary folder (`wire.paths`, which the daemon and every
application of the home find it by, however each spells the home's path). Either side asks the other:

| Message | What it is |
|---|---|
| `{"hello": {protocol, pid, ...}}` | each side's first: the application's (its `services`), then the daemon's (its `version`, the `rings` version it is at), with `refused` when it refuses |
| `{"ready": true}` | the daemon's, once it has told the application what was queued for it (below) |
| `{"id", "service", "call", "args"}` | a request; `id` is the asker's own number |
| `{"reply": id, "value"}` / `{"reply": id, "error", "message", "details"}` | its answer, or its error as `errors.py` has it |
| `{"reply": id, "feed": true}`, then `{"reply": id, "item"}` each, then `{"reply": id, "end": true}` | a feed: an answer that is an iterator (`rings`), its items as they come |
| `{"cancel": id}` | a feed no longer wanted (the side serving it stops at its next item) |
| `{"event", "service", "args"}` | a call answered by nothing |

- Values go as the loopback's do: by their declared types (`types.py`'s `plain`, `typed`). A dataclass one of a Union
  of several names itself with its class's `TAG` (`{"tag": ...}`): the application's group changes.
- The application asks the service `agents` (AgentAPI's calls, as `LocalAgentAPI` declares them) and `daemon` (its
  own: `leave`, the connection no longer counted, how many others are left; `version`, how far its `rings` have gone). The daemon asks the services the application registered
  (`callbacks.py`): `contributions` and `application`, each an interface of `agent_layer/api` whose method hints type
  its values.
- Each request is answered in a thread of its own, so that a call back made while a call waits (the application's side
  asked while the daemon answers its call) is answered meanwhile. Events are told in order, on a thread of their own.
- `PROTOCOL_VERSION` is checked on connect, by both sides: a daemon and a platform of different versions refuse each
  other, both saying the same (`wire.refusal`): which speaks which, and to stop the daemon and start the platform
  again from the same code. A platform never stops a daemon of another protocol itself: its agents would end.

**The callbacks.** What the daemon calls back, and what each does while no application is connected:

| Service | Call | Over the socket | With no application connected |
|---|---|---|---|
| `contributions` | `launch(session)` | a call back, as an agent is launched | none given (`Contributions()`), said in the daemon's log: its tools would be served by the application, which is not there; an agent launched then starts as one with no app installed |
| | `listed(session, server)` | answered by the daemon, from the event `listed {url, at}` the application sends as each of its tool servers lists its tools (`tool_gateway.Provider.tell_through`) | what was told before: the kept times stay |
| `application` | `group_titles`, `saved`, `tasks`, `runs_apps`, `apps`, `app_instances` | calls back | the last answer seen to the same call with the same arguments, else no application's (`NoApplication`: no titles, nothing saved, no tasks, no apps). They name and place things -- a coordinator after its group's title, what moves with an agent --, and the daemon's own work goes on with what it last knew rather than failing |
| | `give_title`, `save`, `unsave` | calls back | queued: told, in order, to the next application to connect, before it is ready |
| | `groups_changed(change)` | a call back, made under the change's lock: the application answers it without calling the daemon on anything that waits for that lock (`home_agents`, which waits `SETTLE_SECONDS` at most) | queued, as the writes. It is told once the change is made in ag's records and the agent layer's own: a refusal would not undo that, and the application, which brings its records along when told, would never be. A change with no application comes of a call whose platform went before its answer. The application then is told before its first read (it says it is ready only after), and its pages read their home again |
| | `agent_discarded(group, agent)` | a call back, once the agent layer's own rows of the agent are gone | queued, as the writes: the application lets go of its own rows of it when it connects |
| | `start_app_agent(...)` | a call back | Refused: only the application starts an app |

A call back that finds the application gone before it answers does as with none (a queued one told again later: the
application's handling bears being told twice). One that is not answered in `CALL_BACK_WAIT` while connected is
refused (a read: as last seen). With several applications connected (two platforms on one home), the newest is called
back; when it goes, the one before it.

## The daemon

`python -m galaxia.agents.service --home H` (`galaxia/agents/service.py`, `agent_layer/daemon.py` until step 18): the
agent layer in its own process, the agent service. It builds the agent side (`side.py`'s `build`) with the callbacks
over the socket, follows ag (`start_watching`), and serves AgentAPI on `<home>/agent.sock`. Under the supervisor
(`galaxia start`, since step 18: "As built (step 18)", under "Steps 16-21") its agents' processes and terminals are the
supervisor's, and it restarts without ending any; started alone (below: the tests', the platform's where it finds
none), it holds them itself, so that a platform's restart ends none.

- **Started** by the supervisor (`galaxia start`), or, alone, by a platform not run by one (`client.py`) when it
  connects and none runs: detached, in a session of its own, its output in its log, so it outlives the platform. Its
  arguments: `--no-live-updates` for a platform served without them. By hand: `python -m galaxia.agents.service --home H`.
- **One per home**: it holds `<home>/agent-daemon.lock` (flock) while it runs and writes its pid in
  `<home>/agent-daemon.pid`. Another started for the home exits at once (`ALREADY_RUNS`), saying which runs; two
  platforms starting at once share the one that took the lock.
- **Logs** to `<home>/logs/agent-daemon.log`: what it does (connections, refusals, calls back with no application) and
  its output and errors.
- **Stops** on SIGTERM (SIGINT, SIGHUP), or `python -m galaxia.agents.service --home H --stop`, which sends it and waits;
  also when its socket or its lock is gone (its home removed, or another daemon in its place). Stopping, it closes its connections
  and shuts the agent side down -- every agent's process ended, as the platform's end did before -- and removes its
  socket and pid file. The platform's end does not stop it: the client's `shutdown` ends only its connection.
- **Answers itself**, of AgentAPI's transitional calls: `start_watching` (it follows ag from its start), `serve_at`
  (where agents' `ag actors` reach the platform: the newest application that said so; when it goes, the one
  before it, else the last address, where a platform started again would serve) and `shutdown` (refused).

**The platform as its client** (`agent_layer/api/client.py`, `SocketAgentAPI`): it connects as the Server is made,
starting the daemon if none runs, and registers its services (`tool_gateway.PROVIDER`, its `ApplicationSide`). When
the connection ends while the platform runs -- the daemon restarted, or stopped -- it connects again (starting one if
none runs, unless its home was removed), registers again, and its `rings` say everything changed: its hub reads
every page's home again. A call
made meanwhile waits `CONNECT_WAIT` for it, then is refused; one in flight when it ended is refused (`wire.Lost`).

**The switch.** The platform (`galaxia`, `python -m application_layer.server`) reaches its agents over the home's daemon,
starting it if none runs, so a platform restarted leaves them running. `GALAXIA_AGENT_API` overrides it: `in-process`
runs the agent layer inside the platform's process (its agents end with it), `loopback` the same with every call
through JSON. A Server made otherwise -- as the Python tests make them -- runs in-process unless the variable says
`socket`; the browser tests' server (`tests/web_home.py --serve`) is the platform's, socket by default. The default is
an argument (`server.serve(agents=...)`), not the variable: the platform's agents inherit its environment, and a test
suite one of them runs is not to change mode by it.

`GALAXIA_DAEMON_STOPS_WITH_PLATFORM=1` makes a test's daemon stop with its platform: as one closes, when no other
connection is left (its `leave`), or `ALONE_GRACE` seconds after the last connection went, for a platform killed
without saying it leaves. The test suite in socket mode and the browser tests run with it, so each daemon ends with
its scratch home.

**After a pull.** The daemon runs the code it started with, and outlives the platform: a restarted platform runs the
new code, its agents' side the old, until the agent service is started again -- under the supervisor `galaxia restart
--agents`, its agents going on; alone, stopped (`python -m galaxia.agents.service --home H --stop`, which ends its
agents) and started again by the next platform. A change of the protocol between them (`PROTOCOL_VERSION`) makes the
two refuse each other, saying so.

## The front end

`main.tsx` mounts `<App>`; `app/` is the only folder that imports features. `core/` holds the API client, the sync
client (one WebSocket: subscribe and unsubscribe by topic, apply patches), the store (records, the layout slice whose
actions are the layout plans, a UI slice), the actions, pure helpers and shared UI. `layout/` places keyed panels from
the layout tree, so an app's iframe never moves to another parent. Each feature imports only `core/`.

### Moving the page to React (stage 6)

Done:

- **6a.** The stream sends the home whole once, then as patches (`application_layer/server/sync/`); the page makes its home from
  them (`core/store/home.ts`).
- **6b.** One React root. `main.tsx` makes it and draws `app/App.tsx`: TanStack Query's provider, then every part React
  draws, each a mount (`core/ui/mounts.tsx`) rendered through a portal into the node the hand-built page gives it. The
  App's effect starts the hand-built features in the order the page's script ran them (`app/start.ts`), so the CSS
  cascade and the start order are unchanged. What one feature calls of another is that feature's part of
  `core/features/`, filled by the feature itself (`provide.ts`); `app/links/` still hands the list, Chat and the layout
  whole module namespaces and the views beside Chat. `react-dom/client` is imported only by `main.tsx` (ESLint).

Next, one step each, in this order. Each step keeps every Playwright spec, screenshots included, passing unchanged.

1. **The page's data into the store** (`features/page/data.ts`, `stream.ts`). Each pane's actor's calls and the feed
   its view draws from become records of the store, and the stream moves into `core/` as the sync client. The page's
   `render()` stops comparing signatures to choose what to draw again, since components subscribe to what they show.
   First, because every later step needs its components to read their data from the store rather than be handed it
   by a hand-built draw. Nothing on the screen changes.
2. **The pane** (`features/page/main-view.ts`, `pane-view.ts`, `patch.ts`, `chat/chat.ts`'s card assembly). One
   `<Pane>` component per pane, rendered into the pane's node, holds its head's controls, its card, its view's frame,
   Details. Today each of those is a mount of its own. Second, because about half of the mounts
   (cards, frames, heads, minimized lines, Details) and all of the "kept drawn off the page" rules are
   per pane, and because `patch()` and `keepingPlace()` exist only to keep React's nodes in hand-drawn DOM. Chat's link
   to the page goes with it. A view of the reader's own (`<home>/galaxia/views/`) keeps building nodes; the pane puts
   them in place (`compat/`).
3. **The list's column** (`features/list/list.ts`'s `renderAgents`, `modes.ts`, `hover-card.ts`, `drag.ts`,
   `pick-bar.tsx`). The list, rail, monitor and hover card are React already; only the code that decides when to draw
   them and where the card goes is not. That code becomes components that read the store. Third, because it is mostly
   done, and because its link (the panes', Chat's and the terminal's namespaces) shrinks to nothing once steps 1 and 2
   are in.
4. **The layout** (`features/layout/`: the work area, the screen tabs, the top row, a new tab, the apps' panels). The
   layout tree becomes the store's layout slice, its plans the slice's actions (`model.ts`, `plan.ts`, `tree.ts` are
   pure already). Panels are rendered keyed in one stable parent and placed by position (`place.ts`'s numbers), so an
   app's iframe is never moved to another parent: a browser reloads a moved iframe. Fourth, because it is the largest
   (10,000 lines) and the riskiest part, and it needs panes that are components (step 2). The layout's link goes with
   it.
5. **The page's frame** (`index.html`'s top bar, settings panel and side column; `features/page/look.ts`). The frame
   becomes the App's JSX, and the theme becomes a provider over `core/store/theme.ts`. Then `app/links/` is empty and
   goes, and the only portals left are a reader's own views' nodes.

## Testing

Every test on every change no longer fits: the last full run (2026-12-03) was 75 minutes of browser tests on the Python
server in three engines, 30 of the Python suite, 25 of browser tests on the TypeScript platform, and the context side on
macOS (billed tenfold) -- about 300 billed minutes, on GitHub's free plan of 2,000 a month. So the tests a change can
affect are chosen by the parts it touches, as VS Code's pull requests are (microsoft/vscode's `pr.yml`: a "Detect
Changes" job deciding by path which groups of checks run, a "PR Gate" job requiring each passed or skipped because the
change cannot affect it, and the full matrix after merging as the safety net) -- at Galaxia's size a declared map of
parts, not a graph of every declaration. The code: `tests/selection/` (the standard library alone: CI's plan job runs
it with nothing installed).

### The map of parts

`tests/selection/parts.toml`: 82 parts, each its source paths and the parts it depends on --

| Kind | Parts |
|---|---|
| the agent layer | `agents.model`, `protocols`, `context_client` (the context service's Python client), `settings`, `shared` (db.py, log.py), `organization`, `knowledge`, `runtime`, `model_calls`, `harnesses` and one per harness's folder (claude, codex, pi, opencode, agy, stub), `context` and its store, policies, sources, models, interface, home; `agents.service` |
| core, utilities, the command | `core`, `core.services`, `core.log`, `core.supervisor`; `utils`, `utils.files`, `processes`, `rpc`, `terminal`; `cli` |
| the platform (TypeScript) | its eleven (`platform.front` ... `platform.installer`), `platform.shared` (src/shared, src/protocols) and `platform.main` |
| the Python platform (until 15.12) | `py.server`, `py.installer`, `py.interface`, `py.sdk` |
| the front end | `compositor`, `desktop`, one per package of frontend/packages/ (`fe.app`, `kit`, `livedocs`, `protocol`, `tokens`, `turns`, `ui`, `vendor`) |
| the shipped apps | one per app (`app.chat`: its manifest, what is no package) and one per panel and backend package (`app.chat.panel`, `app.chat.backend`, ...) |
| contracts | `contract.agent_api` (agent_api.json and the TypeScript generated of it), `contract.context`, `contract.log`, `contract.interface` (the apps' interface data and vectors) |

How a part's dependencies are known:

- **Python: declared**, and held to the code: `tests/test_selection.py` fails on an import from one part into another
  that the map does not declare (at any depth in a module, as tests/test_layers.py reads imports). The declarations
  began as the imports found, so they say what is true, and only what the code does adds to them.
- **TypeScript: derived** -- a package's workspace dependencies (package.json's `workspace:*`) and its files' imports
  (so the platform's parts, one package, each by its own imports).
- **Contracts**: a file two processes or two languages share is a part of its own, which its provider and consumers
  depend on. A change to agent_api.json selects the agent layer's tests and the platform's link's; a change behind it
  -- the agent service's internals -- does not reach the platform's.
- **A composition root** (`wires = true`: `platform.main`, main.ts, which alone imports the parts and hands each what it
  needs) is not reached through the parts it wires: a change to `platform.places` selects the tests of places, not
  every test of the platform through main.ts; a change to main.ts itself selects every test tagged with it.
- Anything else is declared (`deps`): the harnesses' registry finding each harness's folder by name, a package's
  generated module checked against the interface's data.

### Each test's parts

314 tests: 152 of the Python suite (each module of tests/, the conformance suite one per part of the platform), 48 of
the context side's (tests/context/, its TypeScript plugins' one), 20 packages' own checks (each package's typecheck,
unit tests and formatting: `node:<package>`), 7 checks of the repository (lint, the generated files, the builds), 80
browser test files of the page, 6 of the desktop app, 1 of a test app.

- **A unit test: by what it imports** -- its own imports and those of the test modules and helpers it imports, resolved
  to files and so to parts. A package's tests: its own parts.
- **A black-box test -- a browser test, one starting a platform, a conformance scenario -- by the map's tags**
  (`[[tag]]`: globs over test ids, each with its reason), 53 of them, not by editing the spec files: every page test is
  `@page` (the compositor, the Sidebar, the platform's frame); one that sends to an agent `@agent` (Chat, the
  platform's agents part, the runtime, the stub harness, the service); groups' and folders' tests `platform.places` and
  `agents.organization`; a conformance scenario its part of the platform and `@stack` (the command, the supervisor,
  the services, the agent service, the server). A test crossing parts is tagged with each. A Python test importing the
  harness (application_layer.testing) starts a platform: `@stack` besides its imports.
- **Always**: the whole repository's rules (tests/test_layers.py, tests/context/test_layout.py, test_agent_parts, the
  map's own test) run on any change but docs.

### What a change selects

| A change to | selects |
|---|---|
| docs (`*.md`) alone | nothing -- but a test that reads one (`[docs] checked_by`: DESIGN.md's AgentAPI section, test_agent_api) |
| the shared base: the CI workflow, the lockfile, pyproject.toml, build.mjs, the harness (application_layer/testing), lint and format configuration, the selection and the quarantine | every test |
| a suite's runner (playwright.config.ts, scripts/e2e.mjs, e2e/test.ts) | that suite's every test |
| a test's own file (a test module, a spec, a package's `*.test.ts`, a spec's screenshots) | that test |
| a test helper (a module of tests/, an e2e helper) | the tests importing it, those `[[support]]` names, else those whose files name its folder; a removed helper no test names: nothing |
| a part's file | the part, every part depending on it at any depth, and the tests with any of them among their parts |
| a file of no part | every test (and the map's test fails on it) |

The plan lists, per suite, what runs and why ("platform.link depends on utils.rpc, utils.rpc changed"), the nearest to
the change first (a run stopping at its first failure stops soonest):

```
python -m tests.selection plan --base origin/main [--head HEAD] [--json] [--tests] [--out-dir DIR]
python -m tests.selection run --base origin/main [--suite python] [--failfast] [--first-failure] [--dry-run]
python -m tests.selection why pw:frontend/compositor/e2e/tasks.spec.ts [--base REF]
python -m tests.selection check | deps [PART] | replay [-n 200] [--window 45]
```

`run` is a worker's check before landing: the change since the base it branched from, each selected suite here, one
after another (the Python suites in the worktree's own .venv, the live home's variables unset; the browser tests in
Chromium on the TypeScript platform; the desktop app's, `--suite desktop-e2e`, on a Mac).

### The tiers

| Where | When | What |
|---|---|---|
| here (`run`) | before landing | the change's selected tests |
| here (`golive`) | before going live (update-platform.sh) | the selected tests of the commits going live, on the target, in a worktree of their own |
| CI, selected | a pull request; a dispatch with base and head | the selected tests: Linux; the browser tests in Chromium on the TypeScript platform; the Python suite's black-box tests on both platforms (python, python-ts) |
| CI, full | weekly (Sundays 05:17 UTC; in December 2026 Dec 6 and 20 alone, without macOS), or a dispatch with `full` | every test: the browser tests in all three engines on the TypeScript platform and in Chromium on the Python server (until 15.12), the context side on macOS too |

No run on a push. A newer run of the same ref cancels an older one. macOS (billed tenfold) and the Python server's
browser leg run in full runs alone; the Python job's own run of the conformance suite on the Python server stays (it
is cheap). December 2026 (the user's choice, the month's minutes nearly spent): the scheduled run is the full one
without macOS on Dec 6 and 20, and rests on Dec 13 and 27 (the plan job alone, under a minute) -- the plan job's first
step, deleted after Dec 27; from 2027-01-01 every Sunday's is the full run with macOS. A dispatch with `full` runs
everything, macOS too.

**The gate** (`.github/workflows/tests.yml`'s `gate` job, VS Code's PR Gate): passes when each job passed or was
skipped because the plan gave it nothing; a failed or cancelled job, or a plan that failed, fails it. It is the one
check to require.

**Going live is checked here** (the user's choice: no billed minutes): before update-platform.sh changes the live
checkout, it runs `python -m tests.selection golive --repo <live checkout> --base <live> --head <target>` -- the
target's own copy, read out of git -- and stops, changing nothing, unless it passes; `--force` skips it, `--check`
prints its plan, `--ci` asks CI's word too (the Tests workflow dispatched for the range, its gate required green).
`golive` (tests/selection/golive.py): one at a time (a lock); a worktree of its own, `<checkout>-worktrees/golive`,
checked out detached at the target -- never the live checkout, whose files change only after the tests passed -- with
its own .venv and node_modules, installed again when pyproject.toml or the lockfile changed; the target's selector
plans and `run`s the range's tests (the quarantine; the browser tests in Chromium on the TypeScript platform in
parallel workers, screenshots ignored as CI's job; the live home's variables unset, every process on a scratch home,
every platform at a free port); a summary -- each step, its tests, its time, passed or failed, the tests that failed
-- and the log of everything (`<worktree>-logs/`); exit 0, 1, or 2 when it did not run. Measured (2026-12-03): a
two-commit range (Settings' panel, DESIGN.md: 22 tests, 12 of them browser tests) 2 minutes 7 (2 minutes 44 the first
time, its .venv and node_modules made); a break in Chat's backend (64 tests, 46 browser tests) failed in 6 minutes 23,
naming the two tests of Chat's records that failed; planning a go-live's range of 45 commits, 4 seconds -- such a range selects
everything (the replay below), about 27 minutes here (the Python suite about 14, the browser tests 4, the packages'
and the repository's checks 4, the TypeScript platform's Python tests 3, the rest 2: estimated).

### Quarantine

`tests/quarantine.toml`: a test that fails without a change to blame -- each with why and the day -- still runs, but
its failure fails no job; the job's summary lists how each quarantined test did. A Python entry may hold on one
platform's job alone (`platform = "python"`). The map's test checks each entry names a test there is. Seeded
(2026-12-03): test_galaxia_supervised's platform switch (about 1 run in 20), the agents part of the conformance suite
on the Python job, test_platform's `--out` command test (CI only), Manage groups' keys test (groups-app.spec, in
combined runs), the desktop app's tab opened while its pane shows something else.

### The minutes

GitHub bills each job's minutes rounded up, macOS's tenfold. A job's set-up (install, build) is half a minute to two;
its tests the rest. Measured on the last full run: the Python suite 28.5 minutes of tests, the TypeScript platform's
Python tests 4.6, the context side 1.5 (macOS 2.5-15 wall, 30-150 billed), the front end's checks 4.8, the desktop app
0.4, the browser tests in Chromium 28 on the TypeScript platform (one at a time; in parallel workers since, about 10).

Main's last 200 commits through the selector (`replay -n 200`; 2026-11-30 to 12-03, steps 15 and 22: restructures
that moved every part), the share of each suite a commit's change selects:

| suite | mean | median | p90 | selects none | selects all |
|---|---|---|---|---|---|
| python | 58% | 81% | 100% | 0 | 63 |
| context | 51% | 28% | 100% | 41 | 87 |
| node (packages) | 37% | 5% | 100% | 84 | 63 |
| checks | 46% | 29% | 100% | 67 | 68 |
| playwright (the page) | 58% | 100% | 100% | 64 | 105 |
| all tests | 55% | 66% | 100% | 0 | 63 |

63 select everything: 32 a change to the shared base (the harness 10, the workflow 7, pyproject.toml 5, the lockfile
3, ...), 31 files that are no longer there (step 22's ag/, agent_layer/, galaxia/agents/api/: no part maps a path gone).
The other 137 select 35% of the tests (median 31%, p90 77%). No commit selects nothing: a docs change selects the test
reading DESIGN.md. The page's browser tests are the least divisible: every one loads the compositor, the Sidebar and
the platform's frame, so a change to any of them -- or to `@galaxia/ui`, `kit`, `tokens`, `protocol` under them, or
`utils/rpc` under the link -- selects all 80.

Ten deliberate breaks, each in a scratch commit (2026-12-03), and the selected tests alone run, nearest first: each
break failed one of them -- the agent layer's organization (the conformance suite's places part), the platform's
places (@galaxia/platform's tests), Chat's backend, the Sidebar's panel, @galaxia/protocol, the compositor (each its
package's unit tests), galaxia/utils/files (test_file_activity), core's home (test_services), agent_api.json
(test_agent_api), the Python server's titles (test_application_store).

Billed minutes (estimated from the selections, each job's tests counted evenly; GitHub rounds each job up):

- **A selected run** of one commit's change: 35 on average over the 200 (median 42), 31 without the 31 whose paths are
  gone, 24 for the 137 that select less than everything (median 19, p90 48); everything selected on Linux, 59.
  Measured (the browser tests then one at a time, 28 minutes for Chromium's all): a change to Settings' panel alone,
  16 (54 browser tests, 73 Python tests, the front end's checks of it).
- **The weekly full run**: about 122 -- the browser tests in three engines on the TypeScript platform 32, in Chromium
  on the Python server 13, the Python suite 30, macOS's context tests 30 (15 wall minutes, as on 2026-12-03, make it
  150: then about 240), the rest 17. About 530 a month.
- **Going live**: checked here, so no minutes (the alternative, CI's run per go-live: main had about 67 commits a day
  on 12-01 to 12-03, a go-live's range about 45 commits, each of the 150 such ranges replayed -- `replay --window 45`
  -- selected everything: 59 a go-live, about 2,650 a month at 1.5 a day, over the free plan's 2,000 with the weekly
  runs). `--ci` buys CI's word on one go-live for about 59.
- **A month**: the weekly runs, about 530 (December's two without macOS, about 180), and what pull requests and
  dispatches add -- a selected run each, 35 on average.

The browser tests' minutes are estimates since they run in parallel workers (2 on CI's 2 vCPUs; Chromium's all about
3.5 minutes on 4 workers here, so about 10 there, three engines about 30): the first runs measure them
(`COSTS` in tests/selection/__main__.py).

## Plan

Each stage keeps everything working and the test suites passing.

0. **Copy.** This repository from `actor-gatherer`, with its history; packaged as `galaxia`; this design; layer checks.
1. **AgentAPI.** Its types and calls in `agent_layer/api`, and an in-process implementation that delegates to today's
   code. During the move, `agent_layer/api/local/` is the one part allowed to import `ag_dashboard`.
2. **The application layer calls agents only through AgentAPI**, one area at a time.
3. **Agent-side code moves into `agent_layer`** behind the API, `agent_layer/api/local/` then importing no
   `ag_dashboard`. In two steps:
   - *The move* (one commit, git renames): `home.py` and `store.py`, which both layers use, to a shared kit
     `home_kit/` (like `harness_kit` and `app_kit`: it imports neither layer); `data.py`, `chat_view.py`,
     `history.py`, `files.py`, `git_found.py`, `work.py` to `agent_layer/log/`; `live.py` to `agent_layer/state/`;
     `sessions.py`, `branches.py`, `merges.py`, `answers.py`, `actions.py`, `migrating.py` to
     `agent_layer/runtime/`; `coordination.py`, `coordinators.py`, `groups.py`, `group_admin.py`, `placement.py`,
     `folders.py`, `gatherer_folders.py`, `naming.py` to `agent_layer/coordination/`. What they still import of the
     application is listed in `tests/test_layers.py`.
   - *The untangling*, by cluster, each crossing turned around: the home's assembly (`data.home` folding in hidden,
     titles, saved, seen, tasks, avatars) split into the application's views; `sessions` given what agents are
     launched with by the application (contributions) instead of importing the gateway; `branches` given the
     application's live documents through an interface the agent layer defines; coordination and groups given the
     application's side (titles, seen, saved, tasks, app agents, access) through an interface handed in, and
     telling it of changes to groups instead of changing its records.
4. **`state`.** The reducer runs in shadow mode beside `data.py`, every disagreement logged, then replaces it. It reads
   ag's events and the runtime's facts (`agent_layer/runtime/facts.py`: `session_made`, `session_state`,
   `session_discarded`, beside `actions.py`'s `chat_sent`, `answer_given`, `terminal_input`), never the runtime's table.
5. **`runtime`.** A runner per agent replaces `sessions.py`'s one lock. Plain shells become the Terminal app. The
   runtime keeps writing the same facts, in the same order, for `state`.
6. **Sync and the React app.** Patches by topic instead of the whole home; one React root over one store. Its steps:
   "Moving the page to React", above.
7. **The daemon.** The agent layer in its own process, behind `~/.ag/agent.sock`. Restarting the platform then stops
   no agent. First, in one process, the boundary made ready for the socket ("The boundary"): every call works through
   JSON (`agent_layer/api/loopback.py`, which the platform uses with `GALAXIA_AGENT_API=loopback`), and nothing live
   crosses -- the application keeps its own hub, rung by the agent layer's `rings`. Then the socket and the daemon
   ("The socket", "The daemon"), with the contributions and the application's side called back over it: opt-in with
   `GALAXIA_AGENT_API=socket`. Then the live documents' calls by path, carried the same way; then socket mode the
   default for the platform ("The switch"). Not done: the daemon supervising ag's hook servers (ag's launcher still
   starts them), and `ag actors` reaching the daemon (it reaches the platform, whose `actors_op` asks it): stage 8's.
8. **ag out.** `ag/` and `harness_kit/` deleted from this repository: a dependency, their own repository
   (github.com/szeighami/ag), at a tag; actor-gatherer is not changed. As built: "As built (step 14)", under "The
   plan". Changes made in this repository's copy of ag while it was here, each carried to that repository by its own
   commit: the three imports of the moved packages (`ag/cli/main.py`'s two of `application_layer.server`, the
   platform's server, named `application_layer.dashboard` until 2026-11-25; `ag/ag_harness/home/__init__.py`'s of
   `application_layer.installer`'s finding, app_kit's until then), and `READER` (`ag/ag_harness/store/migrate.py`),
   which also knew Galaxia's server (`python -m application_layer.server`, and an older one's
   `application_layer.dashboard`) and agent daemon as readers of ag's database, so that a migration does not wait
   for them -- all three then turned around there (step 14). And, as the host stopped naming apps: `ag actors new
   --<app>` for any app that offers an agent, and `ag actors apps` (`ag/cli/actors.py`); `ag preview` removed, one
   app's command (`ag/cli/preview.py`, `main.py`, `usage.py`, `config.py`'s RESERVED), with the paragraph on it in
   every actor's guide (`ag/ag_policies/proactive_context_manager/core/prompts.py`); agapps' examples
   (`ag/cli/pylib/agapps.py`). And, as agent branches were removed, `ag actors new --branch [--approve]`
   (`ag/cli/actors.py`: the two flags, their usage and help, and what it said of the branch made) -- the platform
   refuses either from an ag that still sends them. And Codex's `session_env` (`harness_kit/codex.py`): the
   variables Codex sets for each command it runs (`CODEX_THREAD_ID`, `CODEX_TOOL_CALL_ID`, `CODEX_SANDBOX`,
   `CODEX_SANDBOX_NETWORK_DISABLED`), which a session started inside one, or an app's shell, must not inherit. And
   the root's package.json, ag's pi extension's manifest, which was also the front end's pnpm workspace root here
   (step 2): its peer, pi, marked optional (`peerDependenciesMeta`), so a workspace install fetches no pi; the rest
   of it the workspace's own (`packageManager`, its scripts and tools), not carried -- and here the root's
   package.json is now the workspace's alone. And where ag finds the platform outside an agent (no AG_PLATFORM):
   Galaxia's platform keeps its address in its own folder (step 13a), so `ag actors` (`ag/cli/actors.py`'s
   `platform_url`, by `config.py`'s `dashboard_address` (gone since), and AG_PLATFORM's help there) and agapps
   (`ag/cli/pylib/agapps.py`'s `platform`, its doc) read `<home>/galaxia/address.json`, not `dashboard/address.json`
   (actor-gatherer's); `ag home merge`'s check that nothing uses the home (`ag/ag_harness/store/merge.py`'s
   `busy`) reads both, as either actor-gatherer or Galaxia may run on a shared home. (Step F, the agent layer's data in its own folder
   of the home, changed nothing of ag: it reads none of what moved.) And, at ag's v0.2.0, made in its repository for
   Galaxia's own home: where a platform serving a home names itself, `<home>/platform.json` (`ag/ag_harness/platform.py`:
   `serving`, `stopped`, `named`, `running`), which `ag actors` (`platform_url`), agapps and `ag home merge`'s `busy`
   read instead of `galaxia/address.json` and `dashboard/address.json` (config.py's `dashboard_address` gone, ag's words
   for none found no longer pointing at `ag dashboard`); and `migrate.READER`, its patterns of actor-gatherer's
   own commands, removed, `migrate.reader()` kept. And, at ag's v0.3.0, the rename ("The rename", below): its words
   the platform's, not a dashboard's -- `ag/cli/actors.py`'s `platform_url` and PLATFORM_VAR, AG_PLATFORM;
   agapps' `platform`; the tool `ag tasks` and agapps' `tasks` ask for, platform_ls, and dashboard_ls, its old name,
   where a platform refuses it (`OLD_LS`, removed at v0.3.1, after the restart). Not done: the daemon supervising
   ag's hook servers (ag's launcher still starts them), and `ag actors` reaching the daemon (it reaches the platform,
   whose `actors_op` asks it).

### Apps: plan

After stage 7, everything around agents becomes an app, written against one interface (`galaxia_app`), each in its
own process. In order; each step keeps everything working and the suites passing:

A. **The protocol and the library.** The `galaxia` object defined once (`application_layer/galaxia_app/galaxia_app/
   definition.py`), carried over each app's stdin and stdout (JSON lines, raw bytes, streams); the library apps
   import; the platform running every app as its own process, checking each call's capability in one place;
   versions guarded by a schema test; the test app `notepad` on it.
B. **The panel's side.** `Galaxia.connect()` with the same calls; each app's panel on a port of its own (not
   `<name>.localhost`, which Safari can't reach), talking to the server directly over one WebSocket on that origin --
   the same messages as the backend's stdin and stdout, the same dispatcher and capability check -- and to the
   platform's page only for `galaxia.ui`, what acts on the page itself; the browser tests in Chromium, Firefox and
   WebKit.
C. **The seven apps onto the library** (Browser, DocWriter, Files, LaTeX, Notes, Paper news, Slack), each with its tests
   -- Python and browser -- in its own folder, using the test Galaxia and a browser-test harness Galaxia ships; the
   host's own tests on `notepad`; the host naming no app. **Done** (2026-11-25), in two passes: each app moved onto the
   library as it was (its backend a process of its own, its panel on `Galaxia.connect()`, its tests in its folder, run
   by CI's `apps` job); then the platform pass, protocol 1.2 ("Apps: the contract", below) -- the backend a plain
   program, routes, `events.on`, settings, panels' own connections, `galaxia.request` / `stream` / `url` -- with its app
   step, each app a package on 1.2's calls, after which what 1.2 replaced was removed. Done first, so each app's move is
   about it alone: what a process app needed that the in-process ones had (a file served from disk, `Response.file_at`;
   an editor seat of the shared files per connection; `ui.request_focus`: protocol 1.1); the host naming no app, and
   running with none (`tests/test_platform_apps.py`; a platform with no app in the browser tests, `no-apps.spec.ts`);
   the host's tests on the test apps (`tests/apps/`: Notepad, Scribe, an app that starts an agent, Shelf, an app of the
   group's); the harness (`application_layer/testing/`, its README) and the app author's guide
   (`application_layer/galaxia_app/README.md`). The browser tests run on two platforms: the host's, with the test apps
   alone, and the apps' own specs', with the seven too, until each leaves with its specs.
D. **Each app its own repository** (`galaxia-<app>`, from its folder with its history), its tests passing against an
   installed Galaxia. Each folder stands alone (2026-11-25): its Node packages its own (`package.json`,
   `pnpm-lock.yaml`), its CI (`.github/workflows/tests.yml`: Galaxia checked out with a read-only deploy key, the
   secret `GALAXIA_DEPLOY_KEY`; without it the run says so and stops, passing), a README; split out with `git subtree
   split --prefix=ag_apps/<app>`, each split's tests passing from a clone of its own.
E. **Galaxia's index lists them; a new home installs them on its first run.** `ag_apps/` leaves this repository.
   **Done** (2026-11-25). A home's apps are installed in Galaxia's own folder of it, `<home>/galaxia/apps/<name>/`, each
   with its data folder (`data/`), its process's log and its agent's folder: `<home>/apps/` is actor-gatherer's, whose
   platform on a shared home finds its own apps there and lets one there take over its own of the same name -- and
   Galaxia's data/ and agent/ were its paths too. An app's data folder, the first time it is asked for, takes over a copy
   of what it kept in `<home>/apps/<name>/data` (copied, never moved: actor-gatherer's goes on using its own). The index,
   `application_layer/installer/index.toml`, lists the seven from their repositories, each `default`; `galaxia` on a
   home without its mark (`<home>/galaxia/first_run.json`) installs the defaults from git in the background, the
   platform usable at once, the Apps page showing each waiting, installing, or failed with why (no network, no access to
   a private repository) with a Retry; the mark is written once every default was tried, so an app uninstalled after is
   not installed again. `GALAXIA_APPS_INDEX` names another index ("" none): Galaxia's tests, its test harness and its
   browser tests read none, and its first run's test installs the test apps from file:// repositories. Gone with
   `ag_apps/`: the built-in apps and their mechanism (`BUILTIN`, `restore`, config.toml's `[apps] removed`, the "comes
   with ag" refusal), `slack_sdk` in the platform extra, CI's `apps` job (each repository runs its own). The harness
   gives an app's own tests what they reached into the platform for (`d.data_folder`, `d.in_task`, `d.schedules`,
   `d.adopt_actors`), and the panel lint (`python -m application_layer.testing.lint_panels`).
F. **A database for each layer.** `dashboard.db` split: the agent layer's tables in its own file, the application's in
   its own; `home_kit/` gone. (Built with step 13 but for `home_kit/`: "Step 13a as built", "Step F as built".)
G. **Chat as an app.** The agent's conversation view -- Chat, with its turns, its message box, questions and
   permissions answered, pasted files, its files and commands -- an app like any other, opened for an agent as a
   pane is now. What it needs of `galaxia` beyond today's calls: an agent's turns as Chat shows them, as they change
   (today's `chat_view` stream); the agent's terminal (its output and keys); uploads; renaming, closing, reopening
   and discarding an agent. These come as calls of the definition, each behind a capability (`chat`) only a first
   party app may ask. Then the page itself holds no agent view of its own: panes are apps. Built ahead of it, so
   minimizing and popups are the page's for every panel (protocol 1.3, panel modes; the test apps use them): any
   panel of a task minimized by the rules an agent's pane is (its button, the bar above or below it dragged past its
   least, panels side by side together, never with nothing whole left above or below:
   frontend/compositor/src/features/layout/mins.ts), told its mode (`ui.mode`) and drawn in a small form of its own as tall as
   it asks (`[panel] compact`, `ui.compact_height`) or as the page's one-line bar, its frame kept; and popups
   (`[panel] popups`, `ui.popup`): the app's own page in a second frame the page places outside the panel and closes
   on Esc, a press away or the pointer off it, the two frames talking over a port of their own, one kept loaded per
   app so it opens at once (frontend/compositor/src/features/apps/popups.ts). Chat's minimized strip and its hover card are the
   first to move onto them.
   In three steps:
   1. **The protocol** (built, 2026-11-25). In the public contract, protocol 1.3: `instances.close` (an app ends an
      instance of its own: the Terminal app's shell that exits). In the system tier (below, "Apps: the contract"):
      the capability `chat` and behind it the pane's calls, of any agent of the home, each answered by what answers
      the page's own route (`server/apps/pane.py`; where a route did more than one AgentAPI call, that work is one
      function both use, `server/agent_pane.py`): `agents.view` (the stream's `chat`, and `agent` as `detail`),
      `send` (Chat's own: its `cid`, the terminal it opens), `answer`, `interrupt` (Esc as Chat types it, only while
      the agent works -- the public `agents.interrupt` now so too), `state`, `transcript`, `upload`, `terminal` /
      `type` / `resize`, `files`, `file_changes`, `image`, `history`, `context`, `detail`, `rename`, `close` (the
      list's ×: `/api/stop`), `reopen` (the Terminal's Open again), `discard`; `history.outline`, `event`, `search`,
      `build`, `export`, the group's model run over picked history (`complete`, `job`, `stop`) and what it made saved
      where a harness reads it (`history.save`: AgentAPI's `save_for_harness`, agent_layer/runtime/saves.py, which
      the page's extracts use too). The page is unchanged.
   2. **The Chat app** (`apps/chat/`): its panel on those calls, and a small backend of its own for
      what only Chat keeps, which moves into it then: the History view's extract records (`server/extracts.py`,
      `/api/history/extract`, `save`, `delete`, `<home>/galaxia/extracts/`) and the reader's own chat views
      (`/api/views`, `/views/<name>`, `<home>/galaxia/views/`). The hot path -- the view, send, Esc, the terminal,
      the files -- goes panel to platform to agent layer, never through its backend.
   3. **The page's own pane gone**: an agent's pane is the Chat app's panel.
H. **The app manager as an app.** The Apps page -- what is installed, installing, updating, uninstalling, what each
   app may do and costs, the open choices -- an app behind a capability (`manage_apps`) only a first party app may
   ask, its calls those of `installing.py` and the catalog.

Chat and the app manager ship with Galaxia (in this repository, `apps/`), installed on every home
and not uninstallable; "first party" is an app shipped so. What is left of the page after G and H is a shell: the
list, the layout of panes and tabs, and the frames apps draw in.

### The end: Galaxia as a platform, a compositor and apps

Decided 2026-11-25. Every piece of UI is either the compositor or an app; both reach the application layer only through
the `galaxia` interface. The application layer is the platform and nothing else.

**The interface, two tiers.** The *public contract* (protocol 1.x: additions only, each minor recorded in
tests/galaxia_schema) is what any app may use, with the capabilities the user approves at install. The *system tier* is
for first-party apps alone (shipped in `apps/`), versioned with Galaxia itself -- it may change in any commit, since
its only users are built and tested here: `chat`, `home`, `organize`, `layout`, `config`, `manage_apps`,
`notifications` (not `notify`, the public capability of an app's own notices). A
system call moves into the public contract once another app needs it (reading the home, `layout.show` are likely first).

**The compositor** (`frontend/compositor/`) is what is left of the page: the layout (tasks as blocks of panels,
splits, moving panels, minimizing), the tab bar, the top bar (logo, tabs, counts, full screen), focus and keys (the
global shortcuts, keys passed between frames), popups, drags (`ui.drag`) and slots for every app, link routing, the
frame host (a panel's frame never moves in the DOM), the desktop app's shell. It reads the home through `home.watch`,
as the sidebar does: no private routes.

**The first-party apps** (`apps/`, shipped with Galaxia, not uninstallable), each a manifest, a panel and (Chat) a
backend:

| App | Was | Draws in |
|---|---|---|
| Chat | the agent pane: Chat, Terminal, History, Messages, Transcript, Details; History's extracts and the reader's chat views (its backend) | a panel per agent |
| Sidebar | the list, the rail, hover cards, the selection bar, renaming, the new-actor form, drag and drop | the `side` slot |
| Monitor | every actor's latest turn, full screen | the `overlay` slot |
| Groups | Manage groups: who shares context; merging, splitting, moving | the `overlay` slot |
| Launcher | the new-tab page and start boxes; a coordinator agent started | `new_tab` |
| Notifications | what wants the reader; pop-ups; system notifications (`notify.system`) | the `corner` slot |
| Settings | config.toml, the look, notifications' choices, and the app manager (installed apps, installing, each app's settings and capabilities) | a panel |

A manifest's `[panel] slot` says where an app draws: `side`, `overlay`, `corner`, `panel` (default), `new_tab`; one
app per system slot.

**Contributions** (decided 2026-11-25): what an app adds to the shared screen without a panel, declared in its
manifest and drawn by whoever owns the place -- as VS Code's `contributes`. `[[commands]]` (a name, a title, an icon:
run by the app's `commands.handle(name, fn(target))`, listed in a command palette), `[[menus]]` (a command offered at a
contribution point, with a `when`), `[[badges]]` (a mark on things, its value set by `badges.set`) and `[[status]]` (an
item of the top bar, set by `status.set`). The contribution points are Galaxia's, a fixed and documented list: an
actor's row and pane menus and its badges, a task's menu, a tab's menu, a panel frame's menu, the top bar's status, the
command palette, a notification's actions. Each is drawn by its surface's owner: the compositor's own (the top bar,
the palette, tabs, frames), or a first-party app's (the Sidebar's actor menus and badges, Chat's pane menu,
Notifications' actions), which reads them through the system tier. A contribution only adds -- it never changes, hides
or restyles another's -- is shown at install, and its handler is told only what the user picked it on (the click the
consent); a badge or status says only what the app may reach. No app draws into another app's panel, and apps define no
contribution points of their own (not until a need shows).

**Apps elsewhere:** galaxia-browser, -docwriter, -files, -latex, -notes, -paper-news, -slack, -terminal (each its own
repository, installed on a home's first run, from the index); galaxia-fileedit, the file editor Files and LaTeX build
on (a library: its Python package and its panel), at a pinned version. Galaxia keeps the primitives it is built on:
live shared documents (`galaxia.docs`), the edit guard, files served (`Response.file_at`).

As built (step 2e): galaxia-fileedit (github.com/szeighami/galaxia-fileedit, private) is the Python package
`galaxia_fileedit` -- `FileEdit(galaxia, ...)`, importing only `galaxia_app` and `galaxia_interface`, neither a
dependency (an app is given Galaxia's copies) -- with its panel's code inside it as package data (`panel/`: the ES
modules, the stylesheets, CodeMirror and Yjs bundled, pdf.js's viewer; their build in `panel-src/`, Galaxia's
highlighter taken from a Galaxia checkout), its tests (Python, on FakeGalaxia and the test harness's platform, and
Playwright in three engines on its test app Filer) and its CI. An app serves the editor's panel itself: `FileEdit`
registers the route `fileedit/<path...>`, answering `Response.file_at` under the package's folder (a root: the app asks
`docs`), so a panel loads `/api/fileedit/...` from its own origin; Galaxia serves no `/_galaxia/fileedit/` and no
pdf.js. Files and LaTeX name it in their pyproject's dependencies, a git URL at a tag (`galaxia-fileedit @
git+https://github.com/szeighami/galaxia-fileedit@v0.1.0`): installed into the app's own environment as it is
installed (installer/venvs.py), with the user's git access, as the app itself was fetched; their CI reaches the private
repository with a deploy key of its own (the secret GALAXIA_FILEEDIT_DEPLOY_KEY), git's `url.insteadOf` turning that URL
into SSH for pip. The panel lint follows a library its backend serves where it is installed (`--served URL=FOLDER`)
and lints one in its own repository (`--modules FOLDER`). Galaxia's tests of the primitives are on its test app Shelf
(`docs` over a panel's connection, `file_at` under a root).

#### The structure

```
agent_layer/          agents and their context (the ag package beneath)
application_layer/    the platform only
  interface/          galaxia_interface: the contract as data (data/: the definition of both tiers, the manifest's
                      JSON Schema, the capabilities, the error kinds) and the test vectors any implementation passes
                      (vectors/); the Python both sides share: the wire's codecs, frames, links, schedules, events,
                      the manifest's reader and the capability check; its README the specification
  sdk/                galaxia_app: what Python apps are written with -- connect()/run(), typed calls (generated),
                      helpers, FakeGalaxia, conformance; the moved modules re-exported under their old names
  installer/          installing apps: finding, git, each app's environment, the index, first run
  server/             the running platform: app processes, the one capability check, panels' connections, services
                      (instances, tasks, access, schedules, settings, notices, live documents, the edit guard, apps
                      starting agents, the tool gateway), the system tier's calls, the home stream, what the reader
                      keeps (tasks, saved, hidden, seen, names, avatars)
  testing/            the harness an app's repository tests with: Python, Playwright, panel lint
frontend/             browser code that is no app's
  compositor/         the page
  desktop/            the Electron app
  packages/ui/        Markdown, highlighting, the avatar stage, icons, live times
  packages/tokens/    the theme as CSS variables, terminal colours too: one source for the compositor, first-party
                      panels and kit.css
  packages/kit/       the panel kit: galaxia.js, kit.js, kit.css, public and system types
  packages/app/       @galaxia/app: what an app's backend in TypeScript is written with (Node), as sdk/ a Python one's
apps/                 first-party apps: chat, sidebar, monitor, groups, launcher, notifications, settings
tests/
```

Each package and app has its own tests; the boundaries between packages are linted (a relative import across one
fails).

#### The plan

| # | Step | Result |
|---|---|---|
| 1 | Merge the agent-branch removal, the panel modes (public 1.3: compact form, popups, any panel minimizes) and Chat's step 1 (the system tier, `chat`, `instances.close`); the page's plain shells removed (Terminal is an app, a default) | 1.3 public done; the system tier exists |
| 2 | The restructure, one mechanical pass: `dashboard` (the server's package's name then) -> `server`; `galaxia_app` -> `interface` + `sdk`; `app_kit` dissolved (installer, the kit to `frontend/packages/kit`, its internals to `server`, its aliases deleted, its design doc merged here); `fileedit` out to galaxia-fileedit (Files and LaTeX on it; Galaxia's tests on a test app of the primitives); `frontend/` packages and the boundary lint; `apps/`. And, for the server's port (step 15): the test harness black-box (the server a process of its own, reached only over HTTP and the protocol, a test-only control endpoint for what tests need: time and schedules, actors adopted, an app's data folder), the app repositories off `d.host`; the interface as data (the calls and handlers of both tiers, the manifest's JSON Schema, the capability table, the error kinds, the frames' format), Python and TypeScript generated from it; one TypeScript workspace at the repository's root, the protocol's core a package that runs in Node as in a browser | the structure above, but for what moves later; any server passes or fails the same tests |
| 3 | An in-page `galaxia` client (the generated client over the page's connection) and a JavaScript FakeGalaxia; the Terminal view ported (as built: below) | a feature ported to the interface before it moves into a frame |
| 4 | Chat (step G): ported, then a panel and a small backend -- in TypeScript, on a Node SDK for app backends sharing the protocol's core -- measured (switching agents, a pane's first open, typing, Esc, focus across the frame, memory with four panes), switched | `apps/chat/`; the page's agent pane gone |
| 5 | The system tier grows: `home`, `organize`, `layout`, `config`, `manage_apps`, `notifications`; slots; `ui.drag`; a panel's streams over its WebSocket (not HTTP: the browser's six connections to an origin); contributions (commands, menus, badges, status) in the public contract, at Galaxia's contribution points, the compositor's drawn by it and a command palette | what the shell's apps need; an app present on the shared screen without a panel |
| 6-11 | Notifications, Settings (with the app manager: step H), Monitor, Launcher, Groups, Sidebar: each ported, framed, switched | `apps/` whole |
| 11b | Chat's view in Chat (decided 2026-11-28; after the user's switch to Galaxia, before 12): the agent layer knows no conversation, only events. AgentAPI lets an app query an agent's events (after a cursor, by type, a range of rows; large bodies such as a command's output fetched on their own) beside what is the agent's and not an event (its status as the home lists it, the runtime's queue for its terminal, what its terminal shows). Chat takes the agent's status from there, the one the home lists (follow.py's states, as_read), and keeps no reducer of its own: today chat_view.py replays the reducer itself, from its own read and its own look at the process, so Chat and the Sidebar, Monitor and Notifications can disagree for a moment; Chat adds only its own (a send shown before it is stored, a turn Esc took back). Chat's TypeScript backend makes from them everything Chat shows: turns, files and commands, bubbles, messages sent mid-turn, sends shown before stored, the window of latest turns, the reader's chat views; kept from a cursor, and on disk, as the agent layer keeps them now. agent_layer/log's chat_view.py and the turn-building of files.py leave the agent layer; a long session's pane, cold and warm, on a copy of the user's real data, no slower. In three phases: "Step 11b: the plan", below | the agent layer's log is events and queries over them; Chat owns its view |
| 12 | The compositor's cleanup: one layout store, frames that never move, React chrome; the glue and `core/api` gone; the home read through `home.watch` | `frontend/compositor/` as above |
| 13 | A database for each layer (step F), and Galaxia's data in `<home>/galaxia/`: dashboard.db split; app_settings.json, app_schedules.json and desktop-token, still shared with actor-gatherer, moved; no `home_kit` in the application layer; AgentAPI described as data, its clients (Python now, TypeScript for step 15) generated | nothing shared with actor-gatherer; the server's port unblocked |
| 14 | ag out (stage 8): ag and harness_kit a dependency, a repository of their own (github.com/szeighami/ag: actor-gatherer's, with their history); the changes listed in stage 8 carried there; ag knowing nothing of Galaxia but where its address is (as built: below) | Galaxia holds only its own code |
| 15 | The server in TypeScript (decided 2026-11-25): the platform's one process -- HTTP and WebSocket, app processes, the protocol and the capability check, panels' connections, instances, tasks, access, services, live documents (Yjs: the update format the browser and pycrdt share), the tool gateway (MCP's TypeScript SDK), the system tier, the home stream, what the reader keeps, the installer -- built beside the Python one until it passes every black-box suite (Playwright, conformance, the harness, the app repositories' own), then in its place. Stays Python: the agent layer, its daemon, ag, harness_kit, the Python app SDK and its harness | one language for Galaxia's own code but the agent layer |
| 16 | One repo (decided 2026-11-28; the plan: "Steps 16-21: one repo, the plan" below): ag and harness_kit back in, with their history, from github.com/szeighami/ag -- undoing step 14's dependency; ag's tests their own CI job; the `ag` command kept until 21 | no ag dependency |
| 17 | Harness classes: one folder and one class per harness (claude, codex, agy, pi, opencode, a stub for tests), one launch path each; the runtime calls the context code directly (no `ag new`, `ag home hold`, `ag home build`); the stub class in place of the AG_COMMAND stand-in (as built: "As built (step 17)", under "Steps 16-21") | three launch paths become one |
| 18 | The supervisor (core: processes, agents' terminals as rings), the agent service apart from it and reattaching with a redraw, one context server per home on `run/context.sock` (the TypeScript plugins on it), hook servers supervised, exit when the home disappears, the copied-home switch (as built: "As built (step 18)", under "Steps 16-21") | every process owned |
| 19 | The log service, on the existing database: every event write through it (insert, insert_at, withdraw / revive, record_counts, declaring), group commit, `follow` for the doorbell, the platform's insert path, the read schema declared, the 14 files' SQL in its raw queries or the query library; AgentAPI keeps `events` (as built: "As built (step 19, the log service)", under "Steps 16-21") | one writer of events |
| 19b | The agent layer restructured, and folders out of it (decided 2026-11-29; the plan: "Step 19b: the agent layer restructured, the plan" below): typed records (`model`), its tables' owners (`store`), `runtime`, `state`, `coordination`, `context`, and a VIEW, the one place information about agents leaves the layer, with AgentAPI over the view and the operations; no cycles between its parts; groups and coordinators' scopes, the list's folders the platform's; the History view's layout to Chat | the agent layer modular, and nothing in it designed for apps |
| 20 | `galaxia/utils/`, the plain libraries of no layer, first (decided 2026-11-29; the plan: "Utilities: `galaxia/utils/`, the plan" below); `context_source` (protocol 1.5) and pollers removed; FILE ACTIVITY an app: `apps/file_activity/` (no panel, hosted by the supervisor) records `file_touched` from agents' calls and folders and is the `files_changed` context source, its records read through the agents' view; `galaxia/utils/files/` a library (a tool call's files, `rules.json`) | pollers an app kind; nothing of files in the agent layer |
| 20b | `state/` the reducer alone (decided 2026-11-30; the plan: "Step 20b: `state/` the reducer alone, the plan" below): `state/records.py` to `store/`, `state/live.py`'s hub to `view/feed.py`, `view/replay.py` to `state/`; moves, nothing rewritten (as built: "As built (step 20b)", in its plan below -- `view/replay.py` left in the view: it lists the home as the view does) | `state/` works out what each agent is doing, `view/` publishes it |
| 20c | The agent layer's data model (decided 2026-11-30, revised after its inventory with the user's three decisions; the plan: "Step 20c: the agent layer's data model, the plan" below): the agent layer owns the event types; the policy interface unchanged; "group" in code; the harness one plugin (`info` and six parts); `model/` the domain, the store returning it, no dicts past it, pyright; wire types typed and generated; settings read in one place | each concept defined once |
| 21 | Commands, environment and the home move, as one release: `galaxia` only (`ag` gone), `GALAXIA_*`, settings as in the plan's 3.11, the split into `log.db` and `agents/context.db` with the attach, the overlay's change, the context side's feed, AG'S CODE INTO `galaxia/agents/context/` and `ag/` gone (decided 2026-11-30; the plan: "Step 21: ag's code into the agent layer, the plan" below), the one-time move (a script outside the repo), szeighami/ag archived (as built, on the branch `step21`: "As built (step 21)", in its plan below) | one repo, one command, no `ag/` |
| 22 | The agent layer by its parts (decided 2026-12-02; the plan: "Step 22: the agent layer by its parts, the plan" below): `utils/rpc` (one request protocol) and `core/services` (declared services, pools, jobs) under every service; four parts -- execution, context, organization, knowledge -- with one API in front (`service/`, for the platform and agents alike) and every contract between them in `protocols/`; the hook relay and the model-call path in execution, the context service a pool of 4; the context audit's moves, splits and fixes (as built: the "As built" paragraphs under its plan below; done 2026-12-02, live with one full restart, full-restart-22.sh) | a part per job, a declared contract per link, no process code outside core |

Steps 16-21 (the one-repo plan, approved by the user on 2026-11-28) run in order, each its own restart but 16 and 17 together. Step 12 ran beside them, and was finished after step 21's release (its phase 6's frame host, landed 2026-12-02); step 15 comes after both, and ports only the application layer (core and the agent layer stay Python). Step 22 (decided 2026-12-02) comes before 15: 15's TypeScript platform uses its declared protocols and their generated TypeScript clients. The plan's choices (its section 7) are the user's: each is asked before the step that needs it -- 6 (who holds agents' terminals) before 18; 1, 5 and 7 before 21.

Step 19b comes right after 19 (it rewrites the same coordination files 19 moves SQL out of), before 20 and 21 (21's home move carries the folder tables to the platform) and before 15 (the TypeScript server ports the platform's folder code once). Step 13 can run beside the others any time after step 2, and comes before 15. The user's switch from actor-gatherer to Galaxia (a one-time copy of their home, by hand, no code here) comes after 11, 13 and 14, with Galaxia's own home and command, and before 11b, 12 and 15 (decided 2026-11-28). The actor-gatherer repository is never
changed: step 14 made ag a repository of its own, and step 16 brought it back (as built: "As built (step 16, one
repo)", under "Steps 16-21"); a change of ag a step needs is made here.

As built (step 14, ag out): **ag and harness_kit are a dependency**, github.com/szeighami/ag (private): the distribution
`ag` -- the packages `ag` and `harness_kit`, the console script `ag`, no extras of actor-gatherer's -- named in pyproject.toml at
a tag, `ag @ git+ssh://git@github.com/szeighami/ag.git@v0.1.0` (the `codex` extra: `ag[codex]` at the same). That
repository was made from a fresh clone of actor-gatherer's main (104ca85f) with git-filter-repo: `ag/`, `harness_kit/`,
the tests that test only them (50 of its test modules, three of them less their tests of actor-gatherer's own, and their helpers,
tests/ts/, the harness fixtures with what reads them, tests/probe/reading.py and rewrite.py), the pi extension's
package.json and the LICENSE, with their history -- the names they had before too (`cli/`, `integrations/`). On it,
Galaxia's 14 commits to those paths since the copy (actor-gatherer's 32a493e3), as they were (`git am`; none met what
actor-gatherer changed after, file touches' check.py and harness_kit's shell.py: every stage 8 entry above is one of
them), then its own:

- *No `ag dashboard` command.* `ag` alone shows its help; `ag dashboard [restart]` (actor-gatherer's) are gone, and
  "dashboard" no longer a name a harness may not have.
- *The apps' pollers*, which ag found by importing the installer's `finding`: an entry point group of ag's,
  `ag.pollers` (`ag/ag_harness/home`'s POLLER_SOURCES), each a function of the home's folder giving
  {owner: {"<owner>.<name>": a catalog entry}}, asked each time a gatherer's pollers are read (loaded once a process).
  Galaxia's pyproject.toml gives one, `galaxia = application_layer.installer.finding:ag_pollers`: an installed app's
  pollers run in every gatherer where Galaxia is installed beside ag (an install, editable or not, registers it; a
  checkout on PYTHONPATH alone does not) -- tests/test_app_pollers.py.
- *READER*, which named Galaxia's processes: any reader of ag's databases says it is one, `migrate.reader(home)`
  writing `<home>/readers/<pid>` (when the process started, so one left behind or a pid reused is nothing; removed as it
  exits), which `older` does not wait for. Galaxia's server and agent daemon say so as they start
  (`agent_layer.api.where.reading`). READER itself keeps actor-gatherer's own commands alone (`ag` alone,
  `ag dashboard`, `-m ag_dashboard`), which says nothing and may share a home.
- *Its own*: the platform's parts of three mixed tests left to Galaxia (test_antigravity's, test_read_log's,
  test_preamble's), harness_kit's import check of `ag` alone, the suite on a home of its own (tests/_suite_home), its
  pyproject.toml, README and CI (the Python suite and tests/ts on Linux and macOS).

What ag still knew of Galaxia: where its address is, `<home>/galaxia/address.json`, which `ag actors` (`apps`, `tasks`,
`groups`) and agapps read outside an agent (config.py's `dashboard_address`) and `ag home merge`'s `busy` reads beside
actor-gatherer's `dashboard/address.json` -- since Galaxia's own home, ag's `<home>/platform.json` instead ("As built
(Galaxia's own home)"); AG_PLATFORM, by that name,
and the routes those commands ask (`/api/actors`, `/api/apps/agent`, `/api/groups/manage`); words of its texts ("the
platform"). **Here**: `galaxia`, the console script, is the server's main (`python -m application_layer.server` as
before; `ag-dashboard`, its name then, gone), which the desktop app starts (`galaxia --no-open --port N`); a restart is `python -m
application_layer.server.restart` until `galaxia` has subcommands (since Galaxia's own home: `galaxia restart`, and the
desktop app starts `galaxia start --no-open --port N`). The tests that moved are gone; the helpers Galaxia's
took from ag's test_core.py and test_server.py are tests/scripted.py; test_layers.py and test_platform_apps.py read
ag's files where it is installed; the probe (tests/probe/probe.py) writes a harness's fixtures into a clone of ag
(AG_CHECKOUT), whose reading.py reads them. CI fetches ag with a read-only deploy key, the secret AG_DEPLOY_KEY (each
app repository's CI too, installing Galaxia); an editable ag beside Galaxia: README.md, "Develop".

As built (Galaxia's own ag): **the ag Galaxia runs is its own Python's**, not the PATH's first `ag` (the user's
`~/.local/bin/ag` was actor-gatherer's, which their agents, hook server and ag servers ran): `ag_command`
(agent_layer/runtime/launch.py) is AG_COMMAND, else `python -P -m ag.cli` where this Python's installation has ag
(`own_ag`, asked with no PYTHONPATH or working directory; -P: an agent's folder may be another ag's checkout), else the
PATH's, said once in the log with its version and folder. An agent gets the same (`agent_env`):
`<home>/agent_layer/bin/`, holding a script `ag` alone (not the venv's bin: its python and pip), first on its PATH, and
no folder holding another ag (a checkout, an `agapps`) on its PYTHONPATH; with AG_COMMAND set, neither changes. A
running daemon, and a hook server it started, keep the ag they started with until stopped. `galaxia actors|tasks|groups`
and the daemon (client.py's `start_daemon`) run with -P too, as the test harness runs ag, its server and its daemon.
Tests: tests/test_runtime_ag.py, test_daemon.py's OwnAgTest, test_galaxia_command.py.

As built (Galaxia's own home): **Galaxia has a home of its own** -- GALAXIA_HOME, else `~/.galaxia`, or `galaxia
--home DIR` (`agent_layer.api.where`: `home()`, `ag_home()`, `point_at`; home_kit's home.py) -- apart from the user's
own ag (AG_HOME, `~/.ag`), which Galaxia never reads (tests/test_suite_home.py checks its code for a read of either),
and from actor-gatherer's. **ag's home is inside it, `<home>/ag/`**: AG_HOME of every agent Galaxia starts (and
GALAXIA_HOME, so `ag` and `galaxia` in an agent's shell find the platform's home), of the platform's own processes
(the server sets both as it starts: its apps' processes, a Terminal's shell), and what the agent layer reads of ag's
files. What was in `<home>/galaxia/` is at the top of Galaxia's home, laid out (`server/galaxia_home.py`'s docstring,
the one place it is written):

```
<home>/                 GALAXIA_HOME, else ~/.galaxia
  ag/                   ag's home: the groups' databases, config.toml, listeners/, hook_server/, logs/, readers/,
                        platform.json (where this platform listens, as ag reads it: below)
  galaxia.db            the reader's records (store.py)
  app_settings.json, app_schedules.json, app_ports.json, desktop-token, uploads/, test_schedules.json
  address.json          where the platform that last started here listens: {url, pid, host, cwd}
  logs/                 restart.log, desktop.log, agent-daemon.log
  apps/                 the apps installed, each <name>/ with its data/, its log, its environment; first_run.json beside
  agent_layer/          the agent layer's own: agent.db, gatherer_agent.md, logs/<session>.log, bin/ag (the ag its
                        agents run) (home_kit/own.py)
  agent.sock, agent-daemon.lock, agent-daemon.pid   the home's agent daemon (`--home` is Galaxia's home)
  desktop/              the desktop app's profile
```

**ag finds the platform generically**: ag (v0.2.0; pyproject.toml pins v0.2.1, which only fixes its tests on macOS) defines where a platform serving its
home names itself, `<ag home>/platform.json` ({url, pid, started}: ag's `ag/ag_harness/platform.py`), which `ag actors`
(`apps`, `tasks`, `groups`) and agapps read outside an agent (AG_PLATFORM first, as before) and `ag home merge`'s
`busy` asks; ag reads no platform's own files (address.json) and knows nothing of Galaxia's layout. The server writes it
as it starts serving -- beside its own address.json, with live updates, as before -- and takes it back as it stops
(`where.serving`, `where.stopped`, ag's code run by the agent layer's shared `where`, as `reading` is). ag's
`migrate.READER`, the commands that told actor-gatherer as a reader on a shared home, is gone: a reader says
so (`migrate.reader`). The home record's `home` (`/api/home`, data.home) is Galaxia's home, which the desktop app and
`galaxia_home.serves` compare; the desktop app finds it as `galaxia` does (GALAXIA_HOME, else `~/.galaxia`) and starts
the platform with it. An app's poller source (`finding.ag_pollers`) is called by ag with ag's home: Galaxia's apps when
that is a Galaxia home's `ag/`, none for any other. **Nothing is imported from older places** (the user's own data is
moved by hand, outside Galaxia): galaxia_home's and home_kit/own.py's `copy_once` and their marks (`copied.json`), both
stores' `copy_in` and the table hooks only the copy ran (`made`: folders.py's from saved.py's folders; `copied`: its
numbering apart), the installer's `took_over` of `<home>/apps/<name>/data`, the desktop app's profile copy
(`desktop-copied.json`), Chat's backend's copy of `extracts/` and `views/` (copied.ts) -- and their tests, the byte for
byte checks of actor-gatherer's files with them: separate homes keep them apart. Kept: each store's own schema steps (a
column added since, MIGRATIONS), which are a database's own, not an import. The suite runs on scratch homes for both
GALAXIA_HOME and AG_HOME (tests/_suite_home; ag's then that home's `ag/`), as does the test harness
(`application_layer/testing`: HomeBase's `self.home` Galaxia's, `self.ag_home` ag's in it; Platform serves
GALAXIA_HOME's).

**`galaxia`, one command** (`application_layer/cli`, the console script; its help says "platform"): `galaxia [start]`
the server (`python -m application_layer.server`, which `start` runs; the desktop app starts it as `galaxia start
--no-open --port N`); `galaxia stop`, `restart`, `status`, the platform this home's address.json names (`restart` is
restart.py's, `python -m application_layer.server.restart` its worker alone now; `stop` the SIGTERM a restart sends, its
agents left running in the home's daemon; `status` the platform's address and process and the daemon's, exit 1 for
none); `galaxia apps list | install | uninstall | update` through the running platform's Apps page routes, as ag's `ag
apps` client does them (`list` its `list --all`; each said and asked first, `--yes` not); `galaxia actors | tasks |
groups ...` ag's own commands (`python -m ag.cli`) with AG_HOME this home's `ag/` and AG_PLATFORM the platform's
address, so they work from a terminal outside an agent (`--as <actor>`); `galaxia home` Galaxia's home and ag's. `--home
DIR` goes before the command (or among start's, stop's, restart's, status's, home's own). With no platform running, the
commands that need one say so and run nothing (tests/test_galaxia_command.py).

As built (step 3): **the page's own connection** is a WebSocket from the page to its own origin's `/_galaxia/ws`
(application_layer/server/api/page_socket.py), carrying the messages a panel's does: panel_socket.py's connection is
split into `ProtocolSocket` (the protocol: hellos, a message's bytes after it, calls served in threads by calls.py's
`serve`) and `PanelSocket` (an instance's); `PageSocket` is the page's. Its calls are the **compositor's**
(apps/compositor.py): a principal of its own (capabilities.py's `Principal`, which an app's name also resolves to) --
Galaxia's own, trusted as a first party app asking every system capability, bound to no instance unless a call names
one -- making the system tier's calls and the public calls that need no instance (`agents.harnesses`), each checked by
the one capability check; any other is refused as none it makes (404). Checked as the page's stream socket is
(`own_page`: from the page's origin, to this host as named). The pane's calls work with no instance: the agent's group
named, else its session's; `agents.terminal` at 0 x 0 leaves the terminal's size as it is (a view not drawn yet). The
test harness opens it as `Panel.page(d)`. **The client** (frontend/compositor/src/core/api/galaxia.ts) is built from
the protocol package and the definition's tables as the kit's is: `@galaxia/protocol` now holds the `Connection` (the
WebSocket, its hellos and bytes, opened again 1 s, 2, 4 ... 10 s after it goes; a call made while it opens waits for
it), `bindCall`/`bindParts` (the object from the tables), the kit's own `follow` and `tell`, and the capability check in
TypeScript (`capabilities.ts`, passing the interface's vectors; gen-kit.mjs generates `TYPED`, every call of both tiers
with its parameters' types) -- the kit's galaxia.js is built on the same. It is typed `PageGalaxia`, a part of a first
party panel's `GalaxiaFirstParty` (the system tier, `agents.harnesses`), handed to features through the registry
(core/features/galaxia.ts, filled as the page starts; `window.agPage.galaxia`). **The fake**: `@galaxia/kit/testing`'s
`FakeGalaxia` (the kit's README), an in-memory `galaxia` for a panel's and a ported feature's unit tests -- each call
checked by the same check, answered by the test's answers or defaults, recorded; streams the test pushes into; handlers
driven; the connection dropped and opened again -- and the compositor's tests' `fakeGalaxia()` (core/api/testing.ts),
the fake as the server plays the compositor. **The Terminal view** (features/terminal/term.ts) reaches its terminal
through it alone: `agents.terminal` (opened at its fitted size and followed: what is kept first, drawn anew where it
starts over), `agents.type` (bytes, as typed, a call at a time), `agents.resize`, listened to again a second after the
connection goes; Chat's Esc is `agents.interrupt`. Measured (tests/probe/terminal_speed.py, the page's own code each
way in Chrome): keystroke to echo 2.2 -> 1.6 ms median (p95 4.0 -> 2.7), 1.3 -> 1.0 ms on a quieter machine;
throughput 2.1-2.4 MB/s either way, bounded by the pty. The old routes (POST /api/terminal, its input and resize, GET
/api/terminal) stay, for tests/probe's drivers and the Python suite's, until Chat's step 4 removes them.

As built (step 4a, the Chat view): **Chat reaches the server through the page's `galaxia` alone**
(frontend/compositor/src/features/chat/). It follows each actor a pane shows itself (watch.ts): `agents.view` with
`actor` -- its conversation (`chat`), the actor as the home lists it (`actor`: its session, state, what it asks, what Esc
took back; the system call's new part, read from the same home read the page's stream makes: the host's `home_view`) and
the harnesses' facts (`harnesses`) -- opened as its card is drawn, let go of once no pane shows the actor, none while the
page is paused or a snapshot (an action of the reader's then reads it once), opened again a second after the platform
ends it. What it draws of an actor is its own record once that has come, the page's until then (data.ts's `infoOf`). A
turn's files are `agents.files` (cached by a TanStack client of Chat's own, as before), a call's image `agents.image`
(a Blob's URL), a message `agents.send` (its `busy` refusal: the terminal's box could not take it), a pasted image
`agents.upload`, an answer `agents.answer`, Esc `agents.interrupt`. The page's stream no longer carries `chat` for the
page (`/api/stream?chat=0`; the route keeps it by default): with the Details view's `agent=0`, it is the home alone, no
`actor` events; Details' follow of the picked actor starts once Chat's own stream has brought and drawn its view
(Chat's `viewCame`), or LOAD_WAIT_MS on. The reader's own chat views
are still read with the page's routes, through the host (`ownViews`, `loadOwnView`), for Chat's backend to serve in 4c.

**What Chat asks of the page** is one interface, `ChatHost` (features/chat/link.ts; filled by app/links/chat.ts), each
member saying what it becomes when Chat is a frame -- three parts:

| Part | Members | In a frame (4c) |
|---|---|---|
| the page around Chat | `chatMin`, `canMinimize`, `setChatMin` | `ui.mode` ("compact"), `ui.set_mode` (whether compact would take: ui.mode's item to say) |
| | `miniView` (the minimized form: box, lines, avatar), `meMarks` | `ui.compact_height`; the lines' hover card a `ui.popup` of Chat's own |
| | `say` (the status line) | `notify.say` (system tier, `notifications`: step 5) |
| | `earlierTurns` (a setting), `avatarMode` (the look) | `settings.get` (Chat's own), `ui.theme` (its `avatar`) |
| | `actors` (who a message between actors names) | `ui.actors` (every group's, for a coordinator: to add) |
| | `icons`, `statusOf`, `turnStatus`, `crewFace`, `envelope` | @galaxia/ui's (the Sidebar's words and faces the same) |
| | `appWords` (an app's own message block) | the app's contribution (step 5) |
| | `fitBox`, `topShown` | Chat's own (the frame has no page head) |
| the agent pane's other views | `platformCommand`, `setDetails`, `detailsTip`, `historyOpened`, `terminalOpens`, `PermissionCall`, `callTitle`, `feeds`, `otherViews`, `reader` | the same app's code (apps/chat): no call |
| the page drawing Chat | `snapshot`, `live`, `pageHarnesses`, `here`, `panes`, `shownActors`, `paneKey`, `paneInfo`, `paneOf`, `paneWith`, `paneAt`, `drawPane`, `renderPane`, `redraw`, `savePanes` | the frame: one agent, Chat drawing itself (its turn list does already) |
| | `ownViews`, `loadOwnView` | Chat's backend |

The links in Chat's messages and files go through the page's own link routing (pane-links.ts), `ui.link` in a frame.
Measured (tests/probe/chat_speed.py: each checkout's page and server on a scratch home, in Chrome, the page's own
clock; 12-24 samples each, step 3's main -> this, median (p90)): a pane's first open (the page loaded to its actor's
conversation drawn) 109 (349) -> 91 (142) ms; switching to an actor not shown on the page yet 36.5 (117) -> 31.9 (53)
ms, to one shown before 5.8 -> 5.6 ms; a sent message drawn 8.4 -> 5.9 ms, in the server's view of the conversation
41.2 -> 41.0 ms; Esc to the platform's answer 156 -> 158 ms (the same call before and after: agents.interrupt).

**Step 13a as built** (2026-11-25): Galaxia's data its own, and no `home_kit` in the application layer.

- *Where it is.* Everything the application keeps is in Galaxia's folder of the home, `<home>/galaxia/`
  (`server/galaxia_home.py`): `galaxia.db`, its own database (`server/store.py`: the tables `saved`, `seen`,
  `avatars`, `tasks`, `tasked`, `tasks_grouped`, `hiding`, `titles`, each declared by the module that keeps it and made
  at its first write; the schema's version in the file, `PRAGMA user_version`, and `MIGRATIONS` by version, none yet);
  `app_settings.json`, `app_schedules.json`, `app_ports.json`, `desktop-token`, `extracts/`, `views/`, `uploads/`,
  `address.json` (what `python -m application_layer.server.restart` restarts), `logs/restart.log`, `test_schedules.json`; and, as
  before, `apps/` and `first_run.json`. The desktop app reads its token there, logs to `galaxia/logs/desktop.log`, and
  saves an app's downloads in its data folder, `galaxia/apps/<app>/data/downloads` (`<home>/apps/`, actor-gatherer's,
  before).
- *Copied once.* The first time Galaxia runs on a home that is there -- a platform as it starts, before anything of
  the application's is read; `galaxia --out` -- what it kept before in actor-gatherer's places is copied in:
  `dashboard.db`'s eight tables of the application's (the columns both have; `tasks`' sequence carried on, its ids
  never used again), and `dashboard/`'s `app_settings.json`, `app_schedules.json`, `app_ports.json`, `extracts/`,
  `views/` -- each that Galaxia's folder has not; then the mark, `galaxia/copied.json`, so it is never done again, by
  any process (a read never copies). Copied, never moved nor changed: actor-gatherer goes on with its own
  (tests/test_galaxia_home.py: its files byte for byte after Galaxia's first run and use). Not copied: the desktop
  token (made anew), uploads (messages name them where they are), the address, logs.
- *The address.* `<home>/dashboard/address.json` is actor-gatherer's (its `ag dashboard restart`, its `ag actors` run
  outside an agent): Galaxia no longer writes it, and keeps its own. The agents Galaxia runs are told its address
  (AG_PLATFORM); where AG_PLATFORM is unset, Galaxia's copy of ag reads Galaxia's, `galaxia/address.json` (`ag
  actors`, agapps, `ag home merge`'s check that the home is not in use), never actor-gatherer's: listed in stage 8.
- *What crosses.* The home is the agent layer's: `agent_layer.api.where` (shared code) says which, `--home` points the
  agent layer of the process at one, and the application's folder is under it. What the application read itself of
  the agent layer's side of the home now comes through AgentAPI: whether a group has its log yet and whether the home
  has one database (`has_log`, `merged`), config.toml for an app setting's first value (`config`), ag's key of a
  group's name (`where.group_key`); and the agent layer tells the application of an agent discarded
  (`agent_discarded`), as its own discard no longer reaches the application's rows. The installer takes the home from
  its caller (`FirstRun(host, home, told)`).
- *Left in `dashboard.db`*, all the agent layer's (`home_kit/store.py`'s OWNERS): `sessions`, `merged_groups`,
  `folders`, `filed`, `folders_in_home`, `gatherer_folders`, `gatherers_filed`, `git_read`, `git_found`, `watches`,
  `agent_states`, `agent_state_rows`, `runtime_facts_kept` -- most with names actor-gatherer keeps its own
  under in the same file; and of the agent layer's in `dashboard/` and `logs/dashboard/`, `gatherer_agent.md` (the
  coordinator's instructions, the user's) and the sessions' logs. Also still shared: the desktop app's own folder,
  `<home>/desktop/` (Electron's profile). All moved since: "Step F as built".

**Step F as built** (2026-11-26): the agent layer's data its own, and the desktop app's profile in Galaxia's folder:
nothing of Galaxia's shared with actor-gatherer.

- *Whose each was.* ag reads and writes none of what was left shared: its code opens only its own databases, its
  config.toml, its listeners, its hook servers' records and its logs, and names `<home>/dashboard/` only for
  actor-gatherer's address (`ag home merge`'s check). So each table above, `gatherer_agent.md`, the sessions' logs and
  the desktop profile are the platform's, and moved. What stays shared, on purpose, is ag's, since both run
  the same agents' context: the home's one database or each group's -- in a merged home with the groups, their folders
  and what is placed where as its records, and the runtime's facts as its events --, `config.toml` (its `[dashboard]`
  `chat` too, `[platform]` since 2026-11-28), `listeners/`, `hook_server/`, `logs/llm/`, `logs/gatherers/`. Galaxia's own already, left where they are:
  the daemon's `agent.sock`, `agent-daemon.lock`, `agent-daemon.pid` and `logs/agent-daemon.log` (actor-gatherer has no
  daemon; its lock moved, a daemon of before and one of now could run on a home at once).
- *Where it is.* The agent layer's own folder, `<home>/galaxia/agent_layer/` (`home_kit/own.py`): `agent.db`, its
  database (`home_kit/store.py`, its tables as before), `gatherer_agent.md` (`coordination.instructions`),
  `logs/<session>.log` (`sessions.log_path`), and `copied.json`. In Galaxia's folder, so that all Galaxia keeps of a
  home is one folder, apart from ag's and actor-gatherer's; a folder of its own there, so that whose it is is one rule:
  the application never opens it. Only home_kit names it, which the application never imports, and no module of the
  application names the folder or its database (tests/test_layers.py).
- *Copied once*, by the agent layer's own code, as its side is built (`side.build`: in the platform's process or the
  daemon's), before anything of it is read; and for `galaxia --out` (`local.alone(starting=True)`). `dashboard.db`
  read once, read-only, into a file aside (`VACUUM INTO`: a consistent copy whatever actor-gatherer writes meanwhile),
  every table not the agent layer's dropped from it -- the application's, actor-gatherer's own (its branches) -- then
  put in place (`store.copy_in`): each table as it was, its rows, its indexes, its sequence, its columns of before (one
  added since is added at its first write, its fix-up run, as it would have been in `dashboard.db`); folders.py's
  folders made in the copy from saved.py's of before where the old file has not made them. Then
  `dashboard/gatherer_agent.md`, and the log of each session the copy has (not `restart.log`, nor a log of a session no
  longer kept). Then the mark, under a lock held across processes (flock), so that a platform's agent layer and the
  daemon starting at once copy it once. A copy that fails is said and tried again by the next process, as 13a's (the
  agent layer writing its database meanwhile, the next copies what it does not have). Never moved nor changed:
  tests/test_galaxia_home.py checks actor-gatherer's files byte for byte -- `dashboard.db` whole now, `dashboard/`,
  `logs/dashboard/`, `desktop/` -- after the application's first run and use, the agent layer's (sessions made,
  messaged, discarded; folders, folders of groups, merges) and with the daemon and an in-process agent layer starting
  at once and a platform using the daemon's.
- *The desktop app's profile*: `<home>/galaxia/desktop/` (`frontend/desktop/src/profile.ts`), copied by the app as it
  starts, before Electron opens it, once: its mark `galaxia/desktop-copied.json`, its lock `galaxia/.desktop-copying`
  (made exclusively, naming its holder: Node has no flock). Not copied: its caches, and Electron's `Singleton*` files,
  which name the process holding the profile (copied, the app would take actor-gatherer's running one for its own first
  instance, and quit). Electron's one-instance lock is the profile's, so the two apps on one home no longer exclude
  each other.
- *What it changes for actor-gatherer and Galaxia on one home.* Each keeps its own sessions, folders (in a home not merged),
  folders of groups, merges and watches from the copy on: an agent one started is not the other's to run (the other
  lists it as any agent ag records, and can adopt it); a group merged in one is still listed in the other. In a merged
  home the groups and their folders are ag's records, shared as before. In a home not merged yet, each numbers the
  folders it makes after the copy by a sequence of its own, and at `ag home merge` each copies its own into the home's
  records, keyed by number, the second's of a number the first used skipped as the same folder: so the copy numbers the
  agent layer's on a million past actor-gatherer's (`store.copy_in` runs a table's `copied`: folders.py's
  `_numbered_apart`), and every actor of either is in its own folder after the merge, whichever copies first
  (tests/test_platform_groups.py).
- *After a pull.* A daemon still running the code from before keeps actor-gatherer's places until it is stopped; the
  first agent layer of this code to run on the home copies them.

**Step 13b as built** (2026-11-26): the application reaches the agent layer only through AgentAPI, and AgentAPI is
data.

- *No `harness_kit` in the server.* What the server knew of harnesses itself it asks: AgentAPI's `harnesses` (declared
  before, served now) answers a `Harness` for each the home can start -- its label, whether it runs in a terminal and
  headless, the default first -- of which an app's `agents.harnesses` is made; `start` with no harness named ("")
  starts on the agent layer's default, so app_agents.py, api/apps.py and apps/calls.py name none. The edit guard is the
  agent layer's (`agent_layer/runtime/edit_guard.py`, the server's app_guard.py before): the tool gateway gives an
  agent attached to an app asking `edit_guard` an EDIT hook with a url alone (`/api/apps/guard`); the agent layer runs
  its guard for the agent's harness, as that harness takes one (launch.py's `contributed_args`) -- the file an edit
  would change, and the words of a refusal, are harness_kit's there. tests/test_layers.py's
  APPLICATION_STILL_IMPORTS_AG holds the test harness alone (testing/home.py, testing/apps.py).
- *Apps' events written in the agent layer's process.* AgentAPI's `insert` ran `ag home insert` per batch. The log's
  writer does what that command does, with ag's own code: the group's log or NotFound (none made of a name), ag's
  manager of the group as its config says, the types declared, the events made as ag's server makes an insert's
  (`Server.events_of`), each stored in its own transaction and the doorbell rung after it -- the same events, in the
  same order, the same refusals (NotFound for a group with no log yet, Refused in ag's words). Every insert of the
  process is done on one thread, in the order asked, its caller waiting; ag's paths are pointed at the home the agent
  layer keeps to while it writes (as AG_HOME pointed the command), as they were after; that thread's connections are
  let go after each insert, so nothing
  of ag's database is held open between them -- what ag's migration takes the daemon and the server to be
  (migrate.py's READER: readers that never open the file as ag does) holds but for an insert's moment. The in-process
  API's and the daemon's alike. Measured (a batch of 1 and of 10 events of an app's
  type, 30 each, through the in-process API and over the daemon's socket, with none, 8 and 28 busy loops on 14 cores;
  medians, p90 in brackets, ms; other workers' tests running): with the machine's load at 10-40, 250-260 (260-280)
  -> 9-11 (12-53) with no busy loop, 265-315 (285-390) -> 8-11 (12-40) with 8, 380-590 (460-690) -> 7-11 (11-150)
  with 28; back to back, twice, at a load of 40-110, 310-3020 (365-4620) -> 9-14 (11-63) with none, 540-3140
  (770-5090) -> 8-19 (11-151) with 8, 940-3200 (1340-4320) -> 8-11 (11-33) with 28. The tail left (a few at 130-450)
  is the machine's: in a profile the same runs are slow inside ag's own write and in a thread waiting to run.
- *The agent layer's own writes too* (its follow-up). What it still put in through `ag home insert`, a subprocess
  each, goes through the writer: an agent's name (naming.py's `record`, waited for, NamingError in ag's words), what
  keeps state in a group (actions.py's `insert`: groups' and folders' records, the runtime's facts; waited for, its
  rows answered, RuntimeError in ag's words) and what the platform did (actions.py's `record`: a message sent from
  Chat, an answer, keys typed, a permission settled; not waited for -- the writer's `put`, its group said on the
  writer's thread -- now in the order taken; a new group's tried again every 2 s for 30 s, any other failure a line in
  the log, as before). No `ag home insert` is left in the agent layer. Measured with tests/probe/chat_speed.py (Chrome,
  the page's clock; a session whose harness is a stand-in that says when it read what; each version run back to back
  from its own folder, 2 x 7 rounds; medians, the worst in brackets, ms; other workers' tests running), over the
  daemon's socket, with the machine's load at 28-48 and none of the probe's busy loops: a message sent from Chat drawn
  7.5-10 -> 7-8, in the server's view 54-58 -> 44-45, in the harness's terminal 9-11 (26-80) -> 7-10 (43-47), its
  `chat_sent` kept 450-540 (940-950) -> 19-20 (73-97); a question answered, the platform's answer 15-19 (44-63) ->
  5-9 (15-19), the key in the terminal 10-16 -> 4-7, its `answer_given` kept 400-440 (1000-1300) -> 10-16 (31-47); Esc
  to the platform's answer 12-19 (28-172) -> 5-7 (24-47). With 14 busy loops (load 22-52) the same: `chat_sent` kept
  315 -> 16, `answer_given` 325 -> 12, the answer 7.6 (500) -> 5.9 (25). With the platform's agents in its own
  process (`--agents in-process`, the test harness's default), `chat_sent` kept 920 -> 55, `answer_given` 700 -> 22,
  Esc 19 (700) -> 10 (120). What `ag home insert` cost was not its own wait -- each was in the background -- but the
  process it forked for each event in the agent layer's: Esc's reads (`session`, `state`) waited on it.
- *Esc's path* (profiled: the server timed each step of `agents.interrupt`; in-process, and over the socket). It is
  `session`, `state` (and `chat_view` where the state says no turn), then `type` of Esc, which the runner does on its
  thread, in order: (1) with a message typed into the harness's box just before, in-process: 130 ms before (`state`
  86, `session` 32, `type` 15), 16 after (8, 1, 1) -- the fork above; over the socket 5 ms either way (`state` 2.5,
  `session` 0.9, `type` 0.6, the page's WebSocket and the server's thread ~1). (2) Where the message just sent has to
  wait for the harness's box (a screen that does not show it empty: step 4a's stand-in, a dialog, a draw), Esc waited
  ~500 ms behind that send in the runner's queue -- its `at_box` watches the screen for BOX_SETTLE (0.5 s) before it
  types or refuses. Since then (esc-direct) a key that stops a turn goes to the terminal at once (the registry's
  `type`), not behind the runner's commands; the terminal holds it as it held it while the platform's own keys go in,
  and now also while a command that types -- a message, an answer, keys, a rename -- is handed to the runner and not
  done (`Runner.keys_ahead`): typed after the message and its Enter, the message whole, the turn marked stopped when it
  goes in; after the send's refusal, where the dialog stays up; after keys queued before it (tests/
  test_platform_sessions.py's mid-send tests). Measured (chat_speed.py, each version from its own folder, 2 x 7 rounds
  with the box shown, 2 x 5 with none; load 12-47; medians, the worst in brackets, ms): with no empty box shown, over
  the daemon 563 (1929) -> 29 (122) -- `type`'s share 534 -> 0.7 --, in-process 534 (687) -> 42 (150) -- 492 -> 0.5;
  with the box shown, over the daemon 13 (438) -> 6.7 (20), in-process 4.6 (13) -> 3.1 (7.5). What is left where no box
  shows is the reads before it: `state` (the follower caught up: up to ~100 ms) and `chat_view`, read where the state
  says no turn.
- *AgentAPI as data*: "AgentAPI", above. `PROTOCOL_VERSION` 1 -> 2 (`harnesses` served; an EDIT hook with a url
  alone): a daemon of the code before and a platform of this refuse each other, saying so.
- ag's copy and harness_kit unchanged.

As built (step 4b, first half): **a Node SDK for an app's backend**, `@galaxia/app` (`frontend/packages/app/`, in the
workspace's packages: built on `@galaxia/protocol` beside it, linted and checked with them; its README the guide,
following the Python one's examples). `connect()` takes the process's stdin and stdout as `@galaxia/app` is first
imported in a process the platform started (GALAXIA_APP, taken out of its environment): the protocol's pipes held on
descriptors of their own (`/dev/fd`, close-on-exec), descriptor 1 reopened as the log (stderr's), 0 as /dev/null -- so
`console.log` and a child given the process's stdout write to the log, and no child inherits the pipes -- and its clock
held back by GALAXIA_CLOCK_BEHIND. The hellos, then the protocol's `Peer` over a `Pipe` (lines and their bytes as the
interface's wire vectors pin them). The object is the definition's: `galaxia.at(instance)`'s calls and the unbound
object's typed from it (`src/calls.gen.ts`, generated by `scripts/gen-app.mjs`, `pnpm check:app`), named and bound as
the panel's (`bindCall`), each failure a GalaxiaError of its kind's class (`Busy` a `Refused`); the system tier apart,
`@galaxia/app/system`'s `system.at(here)`; the registrations camelCase (`tools.handle`, `instances.onOpen`,
`requests.get/post/route/handle` with `Response.json/fileAt/stream/events/chunks`, `events.on`, ...); `run()` resolves
as the platform closes the connection. The protocol's `Peer` now answers with streams too (`Streamed`: a request's
frames, the desktop link), takes the asker's own items on them (`Incoming.upstream`: `protocol.echo`), cancels and
events, and asks for a value-or-stream (`request`, its stream held for its first reader) -- what a server in TypeScript
(step 15) needs as well. **Its fake**: `@galaxia/app/testing`'s `FakeGalaxia` -- the app connected over the protocol,
through in-memory pipes, to a fake platform answering every call of both tiers, each checked by the protocol's
capability check, its app.toml read (smol-toml) -- as galaxia_app.testing's. **A TypeScript app runs as one built
file**: its build bundles its program with `@galaxia/app` and every other dependency into one ES module, its manifest's
command `node dist/backend.mjs`, run on the Node on PATH; installing it installs nothing (its `node_modules` are not
copied: `installing.NOT_COPIED`), unlike a Python app's environment -- no npm, install scripts or network at install,
and what runs is what its tests ran. **Memo** (`tests/apps/memo/`, a workspace package) is Notepad's backend ported:
its own unit tests on the fake, the conformance check, `tests/test_app_node.py` (a platform running it, its install),
and `frontend/compositor/e2e/app-node.spec.ts`; Galaxia's tests build it first (`tests/node_apps.py`, the e2e's
`scripts/e2e.mjs`, the test home's `tests/web_home.py`). Left: the SDK as a package outside the workspace (built, with
its declarations) for apps in repositories of their own; Chat's backend on it (step 4's second half).

As built (step 4a, the pane's other views): **History, Details, Messages and the Transcript** reach the server through
the page's `galaxia` alone. The Transcript's feed is `agents.transcript`; Messages' `agents.history`; Details'
`agents.context`, and the agent's detail followed through `agents.view` with `chat` false (its detail alone, a
parameter added to the system tier: what Chat shows is not read for it) for each actor the panes show
(features/details/agent.ts), handed to the panes as the page's stream's `agent` was -- which the page no longer asks
for (/api/stream's `agent=0`). History: `history.outline`, `search`, `event`, `build`, `export`; a message's whole text
`agents.history`; what the Gatherer's model makes is run by the view itself -- `history.complete` with its kind's system
message (features/history/kinds.ts, as extracts.py has them, until 4c removes the old route), waited for with
`history.job` a minute at a time by whichever page shows it, memories checked -- and saved where a harness reads it with
`history.save`. What History needs of what is around it is one interface, its host (features/history/host.ts), filled
by the page (app/links/views.ts): `shown` (in a frame: Chat's own view and `ui.mode`), `paused` (none: a frame's
streams are its own), `home` (`home.watch`, step 5) and `records` -- list, get, delete, save a record, over GET
/api/extracts, GET and POST /api/history/record and POST /api/history/delete now, Chat's backend in 4c. Details' host is
`showView` (Chat's own: a view picked); the Transcript and Messages take only what Chat's registry hands its views. What
they still take of the page's core, for 4c to carry: the frame and mount machinery (core/ui/frame, mounts, node), the
pure models (core/model/items, keys, harness), core/prefs and the query cache (core/api/query), and the snapshot's data
(window.AG_SNAPSHOT); a frame must allow downloads (an export) and clipboard-write (a record copied). Measured
(tests/probe/views_speed.py, Chrome, the browser tests' home, the press to the first frame showing it, medians of 15
rounds, before -> after, other test runs going on the machine): a pane's first open 47 -> 52 ms, switching actors 14 ->
14, and back 14 -> 13, Details 17 -> 17, History 30 -> 30, History switched to the other actor 12 -> 13, the
Transcript 31 -> 29, Messages 30 -> 30; Esc and a sent message's Chat are not these views' (untouched). The detail's
follow starts once the picked actor's Chat has come and been drawn (or 400 ms on), as the page's stream read Chat
before the agent: started at once, it read the detail beside Chat and the first open was 48 -> 62 ms.

As built (step 4c, Chat's backend): **what only Chat keeps, in a backend of its own** (`apps/chat/backend/`, a package
of the workspace on `@galaxia/app`, laid out as Memo is; `apps/chat/app.toml`'s `[backend] command = ["node",
"backend/dist/backend.mjs"]`), in Chat's data folder, `<home>/galaxia/apps/chat/data/`: the History view's records
(`records/<id>.json`; records.ts, extracts.py's keeping: list, get, put, delete -- a record put running marked its
platform's, the process that started the backend, and listed failed once that one is gone or the model's time is past)
and the reader's own chat views (`views/*.js`, where a reader now puts one; views.ts). What `<home>/galaxia/extracts/`
and `views/` held is copied in the first time either is read, once (`copied.json`), never moved (copied.ts). Its
panel's routes, none needing an instance: GET `records?group=G`, GET and DELETE `records/<id>`, POST `records`
{record}; GET `views`, GET `views/<name>` (the script, text/javascript, for a `<script src>` at `galaxia.url`). The
model's run, the memories' check and the saving where a harness reads it stay the History view's own (4a: the system
tier): the backend asks Galaxia for nothing but its data folder and the home. Tested by its own tests (FakeGalaxia:
extracts.py's record cases, the routes, the views, the copy), the conformance check, and a platform running it from
apps/ (`tests/test_app_chat.py`). **Built with the front end**, by page_build.py (`--filter ./apps/**`: each
`apps/<name>/backend/` package's `build`, its `dist/backend.mjs` part of what `wrong()` checks), so `galaxia` in a
checkout builds it when it is missing or older than its source, and a wheel's build before it copies apps/ into the
package (MANIFEST.in keeps its node_modules out of an sdist); Galaxia's tests build it as they build Memo
(`tests/node_apps.py`'s `CHAT_BACKEND`, `scripts/e2e.mjs`, `tests/web_home.py`). There because a first party app is
versioned and tested with Galaxia: its build is the front end's -- one workspace, lockfile and Node -- at the two moments
a checkout or a wheel needs the page built; nothing is built as an app is installed, and nothing built is kept in git.
The server's routes (`/api/extracts`, `/api/history/record`, `extract`, `delete`, `save`; `/api/views`,
`/views/<name>`), extracts.py and galaxia_home.py's views stay, marked, until Chat's frame points its hosts at the
backend (the switch); then they go.

As built (step 5a, its interface): **the system tier's calls of the shell's apps**, in the definition, each in place of
a route or a part of the page the step 6-11 apps and the compositor use now (the interface's README lists them by
capability). Six system capabilities after `chat`: `home` (the home read and followed -- `home.watch`: the home whole,
then its changes as the page's stream makes them, by its records, `topics` naming the fields followed -- the apps found
and open, each actor's latest turn, what the user looked at), `organize` (actors started with no message and saved;
`groups.*`, `folders.*`, `tasks.*`; apps opened, started, renamed, put to sleep and closed), `layout` (what the page
shows, followed, shown and closed; and the frame host's `apps.watch`, `apps.handle`), `config` (config.toml and the
page's look), `manage_apps` (the app manager) and `notifications` -- not `notify`, the public capability of an app's own
`notices.*` (`notify.*`: a note in the page, a notification dismissed or opened, one on the computer and its leave).
The page's own (`where` "panel": `layout.*`, `config.look`, `notify.say`, `open`, `system`, `leave`) are the
compositor's to answer for the frame that asks, as `ui.*` is. An item of the home is named as the page keys it: an
actor's channel, an app's instance "app:<id>", a task of several "t<n>"; `layout.show` takes the keys held on the
click, the page's tab rules applied where they are now. Not mapped, as no feature that moves into an app calls them:
`/api/gatherers`, `/api/groups/manage` (`ag groups`), `/api/models`, GET `/api/sessions` and `/api/apps/requests`
(the home has them), `/api/actors/*` (agents' `ag actors`), `/api/apps/attach`, `detach`, `events`, `notify`, `call`
(tests', agents'); Chat's own (`/api/views`, the records) are its backend's (4c). The Sidebar asks `chat` too (an
actor renamed, closed, discarded: `agents.*`), the Launcher too (its first message: `agents.send`).

As built (step 4c, Chat's panel and the switch): **every agent pane is Chat's panel.** Chat is Galaxia's first first
party app, `apps/chat/` (shipped in `apps/`, found by the installer last -- `finding.SHIPPED`, so no app of its name
takes it over -- never uninstalled: `origin` "galaxia"; an app in a slot of the screen's own -- 1.4's `[panel] slot`,
"agent" added to its places -- is the page's own part, not an app the reader opens nor one agents are given: /api/apps
lists it with its `slot`, the page apart from the apps it opens (host.ts's `slotted`), and the Apps page, the menus and
the agents' tools leave it out, app_host's `offered`): its manifest (`app.toml`: its panel, its setting `earlier_turns`,
`chat`) and its panel (`panel/`, a package of the workspace, `@galaxia/app-chat`: Vite into `panel/dist/`, which
page_build builds with the page and the wheel ships; linted and tested with the workspace; its types of the server's
answers generated beside the page's). The panel is the pane the page drew: Chat, Terminal, History, Messages, the
Transcript and Details, carried out of the compositor (`frontend/compositor/src/features/{chat,
details,history,transcript,terminal}` gone) with the frame they now draw in (`panel/src/frame/`: one pane, its head, its
draws, its minimized form, its links), on the panel kit's `galaxia` and @galaxia/{kit,ui,tokens,protocol} alone. *How it
fits the instance/task/layout model:* the pane stays the layout's item -- its actor (`group\0channel`) in its task, tab
and arrangement, its view kept with it -- and the frame is the pane's: one for each pane (the page's own pane's too,
aimed at the actor the list picks, not made anew), a panel of the app whose manifest's `[panel] slot` is "agent" (a
system slot: a first party app's alone, refused to any other at install and found broken; the TypeScript check the
same), **bound to no instance** (the panel socket admits such an app's panel naming none: its calls made as the
compositor's are, bound to one only where they name one -- the pane's calls name their agent). Chat keeps nothing an
instance would hold, and an instance per pane or per agent would have put records in every group, a list row to hide,
and a frame to load at each switch. *What the page tells it* (the system tier, answered by the page, `where` "panel"):
`ui.pane` -- its agent, the view picked, whether it can be minimized, alone, in focus, an app's panel above (its head
then in the files bar), the page at a phone's width (its sheets' `:root.page-narrow` rules then) -- `ui.set_view` (the
view picked, kept by the layout), `ui.set_opened` (its agent's turn opened before ag stored it, as its view says: the
list's row running meanwhile, as long as the pane shows it), `ui.all_actors` (whom a message between
actors names), `ui.theme` (the public one's items with the look's `avatar`), `ui.move` (its head or the files bar's grip
dragged or right-clicked: the page's move and menu, until `ui.drag` -- the drag the frame's own, its pointer kept while
pressed, which the page plays over itself as a drag and drop, its drops unchanged: a browser's own drag out of a frame
is not every engine's to carry over the page, nor a test's to play; and a drag of the page's own, a row of the list or a
tab, goes over Chat's frames, the work area shielded from them while it lasts); minimized through the 1.3 panel modes
(`ui.mode`, `ui.set_mode`, `ui.compact_height`: its own small form, the strip as it was), the lines' hover card a popup
of its own (`[panel] popups = ["lines"]`, the card's page handed what it draws over their port); a link in it `ui.link`
(a file's path made a file:// URL from the actor's folder; a web page the page opens in a Browser of the actor's task,
else a tab); the pane closed `ui.close`; a press in it tells the page (the pane focused -- marked so in the frame as the press
comes, and on the page as the frame takes the focus, where the engine gives it); the frame focused, its message box
takes the keys; Esc and Ctrl/⌘ keys it leaves go to the page as any panel's, the page's own shortcuts (⌃T/⌃W on a Mac,
⌃Tab, the palette's key) kept from the box's own editing (`frame/keys.ts`). Chat's own agents.view asks `detail`
too: Details' separate follow gone. *The page shim* (`panel/src/frame/shim.ts`, the page's host.ts), till what apps
contribute does it: `appWords` (the installed apps' [asked], labels and marks pushed, `apps_said`: a message an app
wrote drawn with its mark). `say`, a short note in the page, is the system tier's `notify.say` (5a's: Chat asks
`notifications`). *Its menu* ("⋯" in its head or files bar: 1.4's point `actor.pane`, Chat's to draw): Chat asks
`contributions`, follows contributions.watch, offers the `[[menus]]` there whose `when` holds of its actor -- status,
harness, coordinator, and `attached`: in a task with the app, which ui.pane's `apps` says -- and runs a pick with
commands.run, given {point, channel, group} alone. *Chat's backend* (`apps/chat/backend`, step 4c's other half) keeps
what only Chat keeps, which its panel asks of it, naming no instance: History's records (`records`, `records/<id>`) and
the reader's own views (`views`; a view's script `galaxia.url("views/<name>")`, from Chat's origin). The page: its
stream the home alone, opened once (no longer at each pick); with no Chat found (its panel not built) or in a snapshot
(no server), the pane says so -- a snapshot keeps the list alone. Removed with the pane: its code, POST /api/upload;
with Chat's backend in its place, the records' routes and module (/api/extracts, /api/history/record, extract, delete,
save: extracts.py, models.py's Extract) and the views' (/api/views, /views/<name>: galaxia_home.py's view_names) -- what
<home>/galaxia/ kept of them stays, copied from actor-gatherer's folder as before, for Chat's backend to copy on once.
The routes the pane alone read (/api/agent, context, event, files, files/changes, history, image, outline, read, search,
terminal and its input and resize, transcript, answer) are kept for the Python suite, compare_servers and the probes,
which drive them, till those move onto the system calls. Measured (tests/probe: the page's own pane and Chat's panel on
this branch, one build, Chrome, a loaded machine; chat_speed 10 rounds, views_speed 7; medians, p90): a pane's first
open 159 (254) -> 185 (348) ms; switching to an actor not shown 42.9 (89.5) -> 40.6 (83.5), to one shown 13.0 -> 12.5; a
sent message drawn 9.6 -> 8.0, in the server's view 47.0 -> 46.6; Esc 148 -> 150; a key typed in the box to the frame
showing it 10.7 (16.4) -> 10.0 (16.2); ⌃T in the box to the new tab 30.6 -> 31.6; a press in a pane to the page marking
it focused 5.4 -> 20.2; four panes: the renderers' memory 264 -> 278 MB, the page's JS heap 10.8 -> 17.1 MB.
views_speed: an actor first opened 47.6 -> 62.5, switched 14.4 -> 31.1, back 13.9 -> 30.2, History switched 13.3 -> 30.2
-- one frame more where the pick goes through a screen tab (the home's actors each in a tab of its own: the page sets
its selection in a task just before a frame is drawn, the panel's message after it) -- Details 15.8 -> 16.6, History
30.9 -> 26.1, the Transcript 30.4 -> 27.0, Messages 30.3 -> 27.6.

As built (a long session's pane): **what a pane reads of a session is kept, and read on from where it was.** A pane's
open read the whole session twice -- Chat's view (chat_view.py: files.py's pass over every event, and the reducer
replayed from the first) and its latest turn's files -- with a dozen reads of the channel's newest facts, each the
channel's index read whole, and sent every turn's head: on a made-up session of 100k events (tests/probe/
long_session.py), 6.5 s and 7.3 MB for the files, 14 s and 6.9 MB for the view, at every open and every change. Now
(in memory, in the process the agent layer runs in, by the database's file): files.py keeps what its pass left of a
session's earlier turns (`_Carry`: their heads, each file's lines as last seen, what a later event may name), a read
reading the events from the latest TAIL_TURNS turns on and passing over them on top of it -- the same as a pass from
the start, which it falls back to where a later event changed an earlier turn (a late result or file touched of its
call, an earlier event withdrawn, its message held by the harness: `_Stale`; tests/test_chat_long.py holds the two
equal as a session grows and in every recorded run); chat_view.py keeps the reducer's memory of a channel
(`replayed`); data.py's `_newest` (and `_harness`) the channel's newest facts, read on by rows. The view and the files
give the latest files.WINDOW turns (`turns_from`, `turns_count`); Chat fetches the earlier as the reader scrolls to them
(the system tier's `agents.turns`, AgentAPI's chat_view with `turns_from`, `turns_to`: apps/chat's earlier.ts, a turn
not fetched yet drawn loading). The first read after the agent layer starts still passes over the whole session (kept
on disk: not yet). Measured: tests/probe/chat_long_speed.py (in Chrome), the report of the branch chat-long.

As built (a long session's pane, cold): **what a pane reads of a session is kept on disk too, and read a stretch at
a time.** After the agent layer started -- every time the platform starts -- the first read of a session passed over all
of it again, holding every event and file touched at once (a session of 700k events: past 4 GB), and an earlier turn's
files were read from the session's start every time. Now files.py's carry and chat_view.py's reducer memory are kept
on disk in the agent layer's own folder (`own.folder()`/chat_kept/, `disk_keep`, `disk_kept`), read back where nothing
is kept in memory and read on from as before; dropped by chat-long's rules (`_Stale`, the database made again: its row
kept up to no longer the same) and on any change of the code that made them (`disk_format`, a digest of the log and
state modules and harness_kit). A read with nothing kept moves what is kept on through the session CHUNK_ROWS rows at a
time (`_chunked`, each stretch read between its own rows: by their order where dense, `DENSE`), and the reducer's
replay from the start a batch at a time the same way (tail.events_after's `upto`). What is kept moves on MARK_TURNS
turns at most at a time, leaving a mark (`_Mark`), and an earlier turn's files are read from the mark before it to the
mark after it (`_older`). Chat's view asks for the turns alone (NO_TURN) and so never reads `_git`, which a database's
first read reads by ag's hook's touch ids, from the index alone (`_git_far`); data.py's newest conversation event, failed
calls and user's messages of a channel are read on by rows (`_conversation_since`, `_rows_of`). Measured on a read-only
snapshot of a real home and tests/probe/long_session.py's sessions: the report of the branch chat-cold.

As built (step 5a, the server and the page): **each call answered**, but Settings' (`config.*`, `manage_apps`'s
`apps.*`: the Settings piece's). The server's, a module of `apps/` for each capability, each what answers the page's
route: `home.py`, `organize.py` (the routes' bodies moved there, api/home.py, sessions.py and apps.py handing it
theirs: one implementation), `layout.py` (the frame host's two), `notifications.py`. *The home lists every open
instance* and its agents (`instances`, a record kind of its own for its patches): the host rings the home as an
instance's word changes, and a call that follows the instances reads every group's apps once first (the host's
`load_groups`, as the page's list of each group's apps reads them; the home's read itself has no side effects), so
nothing polls `apps.list`, kept as a one-shot read. *`home.watch`* is the page's stream's home: woken by the hub, one
read for every stream, the changes made once for every stream at a base (sync's `Version`); `topics` cuts the whole
home and each change to the fields followed (sync/topics.py), from those shared changes -- no diff of its own, so it
costs a filter. *`apps.watch` is kept* beside the home's instances: its word comes as the host tells it, not after a
read of the whole home, and says who closed an instance -- a group's merge, whose move shows the panel anew -- which
the home, where it is gone either way, cannot. *The page's own* (`where` panel) go from a frame to the page by
postMessage as `ui` does: the kit routes them (a stream as one of the page's: @galaxia/protocol's `PageCalls.stream`,
`_close` from the panel's side), the page's hello lists those an app may make, the page checks each by the one check
(the server's listing of apps now says `first_party`) and answers it through its core (features/apps/shell-calls.ts:
the layout's `shown`, followed by its store's changes and the page's focus and sight; the list's `showItem` and
`closeItem`, a row's click and ×; notify's `openNotice`, a new part of the core). *A panel's streams of frames* go over
its own connection where its hello lists `requests.stream` (the connection's own call: each frame an item), so
`galaxia.stream` holds none of the six connections a browser keeps to an origin -- a frame between its calls', no longer
apart from them -- and *the panel's hello says the platform's origin* (`galaxia.origin`, for an avatar's or a mark's
<img>). Both are additions to the panel's side of the contract, unversioned yet: the next minor's `added` names them.

As built (step H, Settings): **Settings is the first party app** `apps/settings` -- its manifest (`instances = "one"`,
`access = "group"`, `on_task = "no"`, the default panel slot; [[links]] `general`, `model`, `apps`, `apps/<name>`,
`request/<id>`; capabilities `config`, `manage_apps`, `notifications`, and `organize`, `layout` for an app opened from
its details) and its panel, a package of the workspace (`apps/settings/panel`: React, zustand, Radix; @galaxia/kit, ui,
tokens and protocol alone), built into `panel/dist/` with the page (page_build's `panels()`, beside its `backends()`),
linted, typechecked and tested with the workspace (its unit tests on @galaxia/kit/testing's FakeGalaxia). Two parts:
General -- the page's look (`config.look`: the theme, the avatar at work) and ag's settings (`config.read`, `model`,
`defaults`, `save`: the model, a new group's defaults, the harnesses, config.toml in a dialog) -- and Apps, the app
manager (`apps.*`), its install view's list of what an app may do and gives agents a component of its own
(`apps/ItCan.tsx`, with 5b's `Adds.tsx` in it: what an app adds to the shared screen, shown before it is installed and
in its details). **The server** answers `config.*` and
`manage_apps.*` (`application_layer/server/apps/config.py`, `manage_apps.py`, each a module of its own, checked by the
one check): what the routes answered, `apps.catalog` listing the agents' requests waiting too (`requests`, each with
`who`: the agent as the home names it) for Settings to put to the reader; `/api/apps/settings` (the harness's) through
the same `manage_apps.choose`. Removed, Settings' alone: `/api/settings` (and `model`, `defaults`, `file`),
`/api/apps/updates`, POST `/api/apps/requests/<id>`, `/api/apps/install`'s `retry`; kept for `ag apps` and the harness:
the catalog, stage, install, discard, uninstall, GET requests, `/api/apps/settings`. **Shipped:** the installer finds
`apps/` last (`finding.SHIPPED`: none taken over by an app of the same name; origin "galaxia"), never uninstalls one;
the apps listing says `first_party`, which the page keeps out of its menus of apps (a group's "+ ⋯", a new tab's "Or
open", a task's "+") and its list's and rail's rows; agents are told of a first party app only if it gives them
something (tool_gateway's `on`: a tool, instructions). **The page:** its own Settings and Apps page go
(features/settings/, features/apps/catalog*, apps-page.ts); the logo's menu keeps what the interface gives a frame no
call for -- Chat's earlier turns, the notifications' choices and the computer's leave, the hook servers, Manage
groups, live and Pause, the home -- and opens Settings (features/apps/settings-app.ts: "Open Settings", "Manage apps",
a new tab's "Apps…", a home with no model set at its first home, an agent's request as the home lists it) in a tab of
its own, at a link to a place in it (the page's link routing, openAppLink, now the layout's). `config.look` is the
page's to answer, as step 5a's other page calls are (features/apps/shell-calls.ts's SHELL: the shell's `look`,
features/page/look.ts); a panel held out of sight is told the theme again as it is shown again (a theme picked in
Settings' tab meanwhile: Firefox draws a hidden frame's with no styles to read). Measured (tests/probe/settings_speed.py: main's checkout and
this one side by side, Chrome, the browser tests' home, from the press to the first frame showing it, medians (p90) of 9
rounds, two runs -- main beside the port in the page, then beside Settings' panel -- the machine loaded, its load
average 30 to 65): Settings opened 26.7 (29.2) ms (main: the logo's press to its popover's model's box) -> 27.3 (34.8)
(the port) -> 85.3 (365) (Settings' panel: "Open Settings" pressed to its frame's model's box, its frame loaded and the
group's instance opened first; the logo's menu a press before it, main's 28.0 beside it); the app manager, from Settings
shown to its apps listed, 30.2 -> 29.3 -> 33.1 (main 29.9); an app from a folder checked 30.3 -> 30.3 -> 26.2 (main
26.8), installed (to its note and its row) 48.5 -> 48.1 -> 37.7 (main 48.4: Settings waits on no read of the page's,
which follows the home's apps_version itself), uninstalled 30.7 -> 30.6 -> 29.6 (main 29.9). Settings' open cut
since (25 rounds, the same probe, its home instance's): 85.3 (365) -> 48.5 (49.9) ms, main's 25.5 (27.8) beside it --
where it went (Chrome, a press to the model shown, Settings' frame on the page's own thread as a frame of the same site
is): ~10 ms the /api/apps/open before the frame was made (now its instance is opened as the logo's menu opens, a
press before "Open Settings": no frame -- not as the page idles, which every test and app recording the page's opens
would see); the frame made only once the tab was drawn (now put in the work area's box at once, hidden, loading meanwhile); its
connection and `config.read` only once its script had run (now asked from its head, `window.settingsEarly`, as the
script loads: ~10 ms); a 337 KB script (now 240 KB: the app manager, Radix with it, fetched apart once General is drawn
-- not React's `lazy`, whose reveal waited up to 300 ms). What is left: its document and script (~15 ms parsed and run),
its connection and read (~10 ms, the page's thread answering its hello), React drawing General (~7 ms). The rest,
the same or faster: the app manager's apps listed 27.5 (main 31.6), checked 28.7 (30.5), installed 30.2 (35.2),
uninstalled 29.4 (30.9).

**Instances of the home's own** (step H): Settings, and every app of the shell's, belongs to the home, not to a group --
a home with no group has it. An app that comes with Galaxia (first party) opens an instance in no group: `apps.open`
(and `apps.close`) with `group` "" -- app_host.py's `HOME` -- opened, kept and closed as a group's are, listed in the
home's `instances` (its `gatherer` ""), its panel connected and its calls checked as any panel's (`/api/apps/handle`
hands it a link as any). Kept in the application's database, not in a group's records (`home_instances.py`: a table of
store.py's, read once, written as one opens, is named, closes), so no group's merge, move or discard reaches it. No
agent is attached to it (`agents.attach`, `/api/apps/attach`: refused) and no event of it kept; an app not first party
never has one (`apps.open` refuses it, 403). The page opens Settings so -- in a tab of its own, a page of the
platform's (`features/layout/settings-page.ts`: the tab's page "settings", its frame in the work area's box for a tab
showing nothing, made at its first open and kept there, hidden while another tab shows, its × closing the tab), its
instance opened as the logo's menu opens (no frame made till it is opened) -- and the slots' apps (slots.ts). A home with
no model set opens Settings at the model's box as it starts, no group needed (the browser tests' first run:
`e2e/fresh-first-run.spec.ts`, a platform of its own on an empty home, `serve.py --empty`). The app manager opens an
app where things start -- the group at work last, at the folder a new actor starts in (`home.read`; Settings asks
`home` for it) -- and shows it (`layout.show`).
As built (step 8, the Monitor): **every actor's latest turn, full screen, is a first party app** (`apps/monitor/`: its
manifest, `[panel] slot = "overlay"`, capabilities `home`, `layout`, `notifications`; no backend), in two moves. *Ported
first, in the page*: the page's monitor followed the home itself with `home.watch` -- the fields it reads alone
(`gatherers`, `hiding`, `titles`, `saved`, `folders`, `seen`, `harness_info`), its changes made into it by the home's
patch applier -- not the page's stream's home; read each card's turn with `home.monitor` (in place of GET /api/monitor);
showed a card's actor as `layout.show` does (the list's `showItem`), said what could not be done as `notify.say` does,
marked the cards open from what `layout.watch` tells. *Then its panel* (`apps/monitor/panel/`, a package of the
workspace, built by Vite into `dist/` with the page -- page_build's `panels`, its check, the wheel, the sdist, as Chat's
panel is -- linted and tested with it): the page's monitor carried (`Monitor.tsx`, `model.ts`) with
the list's rules it reads (`rules.ts`: an actor's status and the list's group of it, saved, a group hidden or named, the
folder an actor is filed in, what the reader has seen -- the same as the list's, from the home it follows), the stage's
and the monitor's styles as the page had them; on `@galaxia/kit`, `ui`, `tokens` and `protocol` alone. The home's patch
applier is `@galaxia/protocol`'s now (`applyHomePatch`: the page's `core/api/home-patch.ts` its re-export, its tests
the server's cases still), shared by whatever follows `home.watch`; the avatars' origin (`setAvatarOrigin`) and an
agent's words (`@galaxia/ui/words`: what a turn's file was to it, a background task's kind, a permission's verb) are
`@galaxia/ui`'s, as Chat's. The panel draws as the home changes, in sight or not, so it opens as it is; a card's
turn is read once the card is in sight (an IntersectionObserver: a frame out of sight has none), again when its actor
changes, at most every second; each column's fold kept in its own origin's storage; the look's actor at work told it
with the theme (`ui.theme`'s `avatar`, which the page gives an app of Galaxia's own as it gives an agent pane:
features/apps/theme-vars.ts's `paneTheme`, told again as the look changes). A card pressed closes the overlay (`ui.close`) and shows its actor as a
click on its row shows it (`layout.show`, the keys held: ⌘ or Ctrl beside the one shown; a Mac's Ctrl+click too),
saying why when it can't (`notify.say`).

*The switch*: the page's own monitor is gone (`Monitor.tsx`, `monitor-feed.ts`, `monitor-model.ts`, its box in
index.html, its styles; the list's `full` shape: the list is "list" or "folded"), and the top bar's button opens and
closes the Monitor app over the screen (`layout.openOverlay("monitor")`, `closeOverlay`), pressed while it is open
(slots.ts tells the window "ag-overlay" as the overlay opens or closes; the layout's `overlayShown`), its being open
kept with the list's shape as before (`{mode: "full", from}`), so a reload opens it again; the tabs of the top bar are
out of sight while an app is over the screen, as they were over the monitor. GET /api/monitor and its models are gone
(monitor.py stays: `home.monitor`'s). Found on every home as Chat is (the installer's SHIPPED, on its search path;
never uninstalled) and, a system slot's, *offered to no one* (the app host's `offered`: not in the Apps page, the task
menus, what agents are told of the apps; the page lists it apart, `slotted`); its instance, the overlay's, the home's own
(in no group: step H's home instances), opened as every page starts -- first opened in the first group, there being
none of the home's then, which the browser tests that count a group's instances or the apps opened set aside; no longer. The command palette's button shows for an app's own commands, not
for the overlay's "Open <app>" alone (each has its way in: the Monitor's, the top bar's button), so it is not on every
page. The browser tests drive the Monitor's frame (list.spec: opened, its cards and their turns, closed by its button
and by Esc from the frame, a card picked showing its actor and marked the next time), its unit tests the panel's
(Monitor.test, model.test, app.test on `@galaxia/kit/testing`'s FakeGalaxia).

Measured (tests/probe/monitor_speed.py: two checkouts' platforms on the browser tests' home in Chrome, a round of each in
turn, 12 rounds, medians (p90), ms; the press, or the request sent, to the first frame showing it where the Monitor
draws), each pair its own run: *main -> the ported page*: opened (its cards drawn) 26.0 (31.5) -> 24.6 (39.1), each
card's turn drawn 196 (272) -> 189 (479), an update arriving (the group hidden, its cards gone) 96.2 (126) -> 79.1 (128),
(shown again) 91.1 (149) -> 77.1 (113), a card pressed to its actor shown 15.3 (20.4) -> 14.8 (20.1), opened again 12.2
(15.2) -> 11.1 (13.2); *the ported page -> the frame*: opened 25.0 (27.3) -> 30.2 (31.5), the turns drawn 177 (181) ->
197 (198), hidden 48.7 (63.3) -> 49.5 (62.5), shown again 49.3 (49.7) -> 50.0 (52.2), a card pressed 14.2 (15.6) -> 29.6
(31.2), opened again 14.6 (15.1) -> 31.4 (32.6); *main -> the frame*: opened 27.5 (28.9) -> 30.9 (31.9), the turns drawn
181 (182) -> 198 (200), hidden 61.5 (64.4) -> 48.6 (61.6), shown again 49.5 (66.2) -> 50.0 (63.5), a card pressed 14.9
(15.4) -> 29.6 (30.7), opened again 14.9 (16.2) -> 31.4 (33.5). A press in the Monitor's frame acting on the page, and the page showing the frame again, cost one
frame more (input comes at a frame's start, a frame's message to the page after it; a frame out of sight is drawn again
a frame after it is shown), as Chat's own frame does.

As built (step 6, Notifications): **what wants the reader is a first party app** (`apps/notifications/`: its manifest and
its panel, no backend), drawn in the screen's corner. *Ported first*, in the page, onto its `galaxia` (step 1's commit):
it follows the home itself -- `home.watch` of the fields it reads (the groups, their actors and apps' notices, titles,
seen, instances, the harnesses, `apps_version`), each patch made into it with `applyHomePatch`, now
`@galaxia/protocol`'s (`home-patch.ts`, the page's `core/api/home-patch.ts` naming it) -- reads the apps found
(`apps.list`: their labels and marks) and what apps offer on a notification (`contributions.watch`: the point `notice`,
run with `commands.run`), and asks what is around it of a host (`notify.ts`'s NotifyHost: what the page shows, the
reader's choices, a notification opened, an actor shown, the computer's notification, a word said, where the pop-ups
draw); its words and faces from the home (`words.ts`; @galaxia/ui's `asked.ts`, moved from the page). *The panel*
(`apps/notifications/panel/`, a package of the workspace: Vite, React, on @galaxia/kit, ui, tokens and protocol alone)
is that code, its host the frame's (`frame.ts`): `layout.watch` (followed again a second after it ends), `notify.open`
(the app's panel shown, handed where it said), `layout.show` (an actor), `notify.system` (closed once clicked),
`notify.say`, `ui.compact_height` (the pop-ups' height and a margin for their shadows; 0, none). An app's notification
gets the actions apps offer at `notice` (a `[[menus]]` entry `on = "notice"` whose `when` holds of `app` and `own`),
buttons under its words, the target {point, app, instance, notice}. The reader's choices (actors' pop-ups too, the
computer's too) are its `[[settings]]` (`actors`, `system`): the page's own menu sets them (POST /api/apps/settings, to
the corner's app: `apps.inSlot("corner")`), showing the pick as this browser last made it, and gives the choices this
browser kept before, once (`ag-platform-notify-carried`); the computer's leave stays the page's (Leave.tsx: its
permission is the page origin's, which `notify.leave` tells the app). **The corner** draws its app's own: no box of the
page's (its border, shadow, background and clip gone; its frame transparent, the pop-ups each a card), over everything
but a dialog (`--z-toast`), and with none asked it is out of sight but laid out (`data-empty`: visibility hidden, not
display none), so the panel measures what it would draw before asking for it. *Shipped* as Chat's panel is
(`finding.SHIPPED`, page_build's `panels`; the e2e's `scripts/panels.mjs` builds every shipped panel), found on every
home, listed with its slot and offered to no one (app_host's `offered`; the page's `found` leaves it out, `inSlot`
finds it). *What stays in the page* (`features/notify/page.ts`): its answers (`notify.open`'s `openNotice`,
`notify.system`, `notify.leave`, `notify.say`), the list's dismissal (a card's ×: `notify.settle` now, POST
/api/apps/notices/settle left the tests' way), the choices' buttons and the leave; the pop-ups, `want.ts` and the
heeding are gone from it. The corner's instance is the home's own, as the Monitor's is (`apps.open(app, "")`),
opened through the page's galaxia (the system tier's `apps.open`, not POST /api/apps/open: what the page opens for its
own places is not among the opens a test or an app follows). Measured (tests/probe/notify_speed.py: each checkout's
platform on the browser tests' home, Chrome, 15 rounds each in turn, medians (p90), ms): main before step 6, the port
and the frame -- Notifications ready after a page load (the page's: its list drawn from the first home; the frame: its
own first home) 167 (212), 154 (184), 240 (275); an app's notification sent to its pop-up drawn 72 (85), 59 (73), 71
(91); the pop-up pressed to the app's panel shown 16.7 (19.6), 17.6 (19.7), 31.3 (34.2); and again after main took
Chat's frame (main at f324d3ee, the page's own pop-ups -> the frame): ready 130 (187) -> 250 (419), a notification to
its pop-up 73 (119) -> 76 (92), the press to the panel 15.7 (19.7) -> 29.5 (32.2); the panel's JS heap 19-24 MB. The
press costs a frame more: the panel's messages reach the page 12-15 ms after a press into it (postMessage at rest:
0.1-0.2 ms), before any code of the page's runs; nothing a person sees waits on the time to ready (only what comes
after the first home is said).

As built (step 10, Groups): **Manage groups is Groups' panel** (`apps/groups/`: its manifest asks `home`, `organize`,
`layout`, `notifications`; `[panel] slot = "overlay"`), in a frame of its own over the screen below the top bar,
opened by the settings panel's "Manage groups" (features/list/manage.ts: `layout.openOverlay("groups")`) or the
palette, closed by Esc, a press beside it or its × (`ui.close`). *Ported first, in the page* (features/groups/, its
first commit): every change through Galaxia's calls -- `groups.move_plan`, `move`, `merge_plan`, `merge`, `own`,
`split`, `alone`, `place`, `create`; `folders.create`, `move`, `file` -- the home and the page through one host
(groups/host.ts), then moved as it was into the panel (apps/groups/panel/src/groups/), its host the frame's
(frame.ts): the calls `galaxia.system`'s, the home `home.watch` followed (the fields it reads alone; whole, then its
changes made into it -- the page's home-patch.ts, copied -- one that does not fit, or a change of its own, the home
asked whole again), the apps' manifests `apps.list` (read again as `apps_version` moves), a group's apps the home's
`instances`, what was done `notify.say`. Its own copies of what it reads of the list's rules and words (groups/model/:
the folders, statuses, groups, tasks, a drag's rules, a move's words, its rows -- the list's own stay the Sidebar's),
and its own drags within it, a change of group asked first as before; the list keeps its drops at once by the default
rule (features/list/group-moves.ts, no question left in it). **`layout.follow`** (system tier, `layout`, the page's to
answer): what a change made in Groups took -- the actors and apps' instances that went from one group to another, an
app closed for the other group's own, the folders to show open -- followed by the page as it follows its own list's
(group-moves.ts's `follow`: the home read again, panes and panels shown in the new group, the selection, the list
open where it went); Groups had no other way to have the page's panes follow a move. **An overlay app is kept laid out
while what opens it is in sight** (`layout.warmOverlay`, slots.css's data-warm: `visibility: hidden`, inert, not
`display: none`; Groups' while the settings panel shows its button): a browser throttles a frame of none -- its first
frame drawn one after the page shows it, Manage groups opened two frames late (13 -> 30 ms) -- where one laid out is
drawn in the page's own first frame; not always, as a laid-out panel works as if shown (the Monitor's cards read as
they come in sight). A slot's pane holds no stream of its instance's word (the home's own: nothing of it to follow). A hidden Manage groups takes no focus as it is drawn (a frame's
`focus()` took the page's in WebKit). Its instance is the home's own, as the Monitor's (`apps.open("groups", "")`: in no
group); it is found, offered to no one and built as the other shipped apps are (SHIPPED, `offered`, `first_party`,
page_build's `panels`, the browser tests' build). Removed: the
page's Manage groups and move question (features/list/ManageGroups.tsx, manage-model.ts, move-plan.ts, their styles),
the list's `ask` on its drags; /api/groups stays (the list's drops use it: its `plan`, `merge_plan`, `own`, `above` and
`alone`'s `here` are now only the calls'; the route went with the list, step 11's switch). The browser tests drive the frame: e2e/manage.ts routes Groups' own
connection -- its calls taken (`groupsCalls`), its home.watch and apps.list changed as the list's home is
(`groupsHome`). What is kept in this browser (what was folded) is the panel's origin's now, not the page's. Measured
(tests/probe/groups_speed.py: Chrome, a merged home with a group Lab and a folder Work, the browser's one clock, 11
rounds each, median (p90), ms; main -> ported in the page -> Groups' frame, the machine shared, its load 10-30): opened
(the press to its rows drawn) 15.0 (18.8) -> 14.2 (18.3), then 15.1 (17.3) -> 15.3 (15.8); a move's question (a row's
drop to its lines, with the server's plan) 13.0 (26.4) -> 12.0 (12.9), then 13.2 (28.9) -> 13.5 (14.2); a folder
named (Enter to its row, the server's answer and the home it changed) 309 (339) -> 306 (338), then 310 (343) -> 337
(551) on the same server; a rename made elsewhere arriving 332 (347) -> 334 (408), then 330 (378) -> 350 (546) -- those
two the server's, the frame's own part in them a call on its connection and the home whole again (on main's server
since, with chat-writes' inserts in process: 37 (52) and 61 (72)).

As built (step 11, the Sidebar; ported, its model shared, its app built -- not switched): **the list of actors reaches
the server only through the system tier** (features/list/calls.ts: groups.hide, title, create, move, split, merge, alone,
place; folders.*; tasks.add, out, rename; agents.save, rename, close, discard; apps.rename, sleep, close; home.seen), the
browser tests taking its calls on the page's own connection (e2e/list-calls.ts) -- but a group's open apps, read
through the page's apps host (its /api/apps?gatherer=, which the app repositories' browser tests fake an instance by,
and the layout knows a group's instances from; apps.list of the group in the Sidebar's frame). **The home's
rules are one module**, `@galaxia/ui/home/*` -- keys, session, types, status, tree (folders), groups, tasks, drags --
generic over the caller's group and app (what a rule hands back is the caller's own; an actor's status by its key, or by
its group's name where its home gave none): the list re-exports them, the page's core/model/keys and session are them,
and Groups' model/home.ts and rules.ts (its forks) are gone for them. **The home is followed one way**,
`@galaxia/kit/home`'s followHome (whole, then each change made into it with applyHomePatch, each actor keyed; a change
that does not fit asked whole again at once, the stream ended a second later; again(), stop()): Groups, the Monitor and
Notifications follow with it, and the Sidebar. (The Monitor's rules.ts is a fork of the list's rules too, left.)
**`apps/sidebar`**: its manifest (`[panel] slot = "side"`, compact: its mode "compact" the rail; capabilities home,
organize, layout, notifications, chat, contributions) and its panel, the list's modules moved as they were
(panel/src/list/) on what a first party panel has (panel/src/frame/: the home's fields the list reads followed with
followHome, layout.watch, apps.list, contributions.watch; a row pressed shown by layout.show and marked at once, an item
closed with layout.close; the fold button ui.set_mode, drawn at once) and the page's marks and words it drew with
(panel/src/page/; the server's types as gen-types writes them for Chat's panel). Drawn in the list's own column
(`.side`: its width, folding, hiding and sliding out the page's, the hide button over the frame's corner) where the page
asks for it -- `?sidebar` in its address, or ag-platform-sidebar-frame "1" kept in this browser (slots.ts's
sideFramed); there the page draws only the top bar's counts and its own parts. **layout.watch** says besides what the
rows read of the page (`own`, `away`, `task`, `apps_only`, `opened`), told again as the page's list is drawn
(shownChanged). Not the Sidebar's yet: its hover card (drawn in its frame, clipped -- a popup next: `ui.popup`'s place
"below" anchored at the column's right edge, as 1.4 has it, placed again once its height is said), its menus (Radix's,
inside the frame), drags out to the page (`ui.drag`) and in from it, the start boxes and menus (after the Launcher:
its start rules and its pick calls, layout.new_tab's `start` and layout.set_start).

Measured (tests/probe/sidebar_speed.py: each checkout's platform on the browser tests' home, Chrome, the browser's one
clock, 9 rounds, medians (p90), ms; the long list 302 actors, 5 rounds). *Main -> ported* (the page's own list): the
same within noise -- first draw 102.5 (119) -> 102.7 (146), a row pressed to its actor's Chat drawn 30.5 -> 29.6, its
row marked 13.2 -> 13.4, a change arriving in a row 45.9 -> 45.7, the hover card 276 -> 277 and the next 11.7 -> 8.1,
fold 14.9 -> 14.9, unfold 14.9 -> 14.8; long: first 282 -> 272, pick 207 -> 207, its row 177 -> 177, a change 100 ->
100. *Main's page list -> the Sidebar's frame*: first draw **115 (131) -> 281 (317)**, a row pressed to its actor's Chat
drawn 29.3 -> 30.0 (a press in the Sidebar's frame acting on Chat's costs no frame more than one in the page: the second
frame's message goes out with the first's -- measured apart, a press in frame A told to the page that tells frame B
draws in B two frames on, as a press in the page does), its row marked 12.2 -> 12.3, a change arriving 60.8 -> 59.2 and
61.6 -> 46.3, fold 14.7 -> 13.0, unfold 15.1 -> 13.9; long: first **281 (446) -> 544 (591)**, pick 205 -> 138, its row
173 -> 18.5 (the page no longer draws three hundred rows again as it shows the actor), a change 109 -> 95. The first
draw is the frame's to come: the frame made once the apps found are read and its instance opened (~100 ms in), its
460 KB script (~65 ms), its connection, home.watch and draw (~107 ms). **Stopped before the switch** (the shell apps'
stop rule: clearly worse, 2.4x, on every page load). What would bring it in: the side frame made as the page starts
(its instance the home's own, kept: remembered from the last load, checked as the apps found come), its connection and
home.watch asked from its head as its script loads (as Settings' are), its script split (the card, the rail, menus
later).

As built (step 11, the Sidebar's first draw: the three fixes; stopped again): **the side frame made as the page starts**
(slots.ts's placeSideAtStart, from the layout's start), from what the last load placed, kept in this browser
(`ag-platform-side-app`: its manifest as the apps found had it, and its instance, the home's own) -- its calls of the
page answered only once the apps found say it is the app kept, its manifest the same (an app pane's `hooks.vouched`:
till then a frame of whatever has that origin now, another home's app, is told nothing); its instance opened again the
one it was bound to, else put anew bound to that one; not the app kept, taken away and placed as the apps found say
(e2e/sidebar-start.spec.ts). **Connected, and its home asked, from its panel's head** (apps/sidebar/panel/index.html:
Galaxia.connect and home.watch of src/frame/topics.ts's fields, which vite.config.ts writes in, while the panel's script
still loads), the follower adopting that stream (`@galaxia/kit/home`'s followHome `adopt`: an EarlyWatch, its items so
far first). **The rail and the card chunks of their own** (modes-mount.tsx's loadRail, loadCard: once the list is first
drawn, the rail at once where it starts folded; 459 KB -> 317 KB and a shared 117 KB). Radix's menus stay in the first
chunk. Measured (tests/probe/sidebar_speed.py --only-first, now each round a browser that loaded the page before -- its
localStorage kept, --fresh for none; Chrome, medians (p90), ms; main's page list -> the Sidebar's frame; the machine
shared, its load ~10-20): before the fixes (fresh) 137 (180) -> 329 (396), long 292 (565) -> 483 (896); the frame made
as the page starts 113 (123) -> 246 (279), long 366 (597) -> 343 (491); and connected from its head 103 (106) -> 203
(211), long 364 (545) -> 338 (367); and its script split 102 (108) -> 200 (212), long 363 (523) -> 317 (403) -- under a
load of ~20 157 (189) -> 197 (286) and 170 (243) -> 191 (250), the page's own slowed more. The long list now draws
sooner in the frame than in the page; the plain home's first draw is still ~2x the page's on a quiet machine. **Why**
(the frame's moments from the page's navigation, median of 7 loads): every app's frame is on the page's origin's site
(127.0.0.1, any port), so in Chrome all are in the page's renderer process and share its one main thread -- the page's
own script (~30 ms), then Chat's, the Launcher's, Notifications', the Monitor's and Groups' frames each evaluating its
script (7-18 ms each) as the Sidebar's is -- and each hop of the Sidebar's way to its home waits behind them: before,
made 123, its kit 160, connect 186, socket open 207, the server's hello 229, connected (the page told its id, `_ready`)
288, the home 294, rows 309; made at start: 68 / 81 / 101 / 141 / 161 / 182 / 196 / 224; connected from its head 71 /
86 / 90 / 115 / 145 / 160 / 189 / 214 (an idle server answers the socket, its hello and home.watch in ~3 ms: the
waits are the shared thread's and the server's at page load). Measured besides, not built (beyond the three): the
panel kit's connect opening its socket as it says hello to the page, and resolving once the socket's hello is in
(`_ready` sent, not waited for) -- the socket open 92, the panel's script done 112, connected 115, the home 142, rows
160 (-54); the probe under a load of ~22: 139 (208) -> 171 (190).

As built (each panel's start, after step 11's first draw; tests/probe/panel_start_speed.py, busy_app.py): three
changes to what every panel pays as the page loads. **The panel kit's connect pipelined** (frontend/packages/kit's
galaxia.js): its own connection opened as it says hello to the page, connected once both hellos are in, the page told
the connection's id (`_ready`) and not waited for; the page's hello refused or never answered, the connection closed
(another made for a later connect). **Each app's panel in a process of its own**: every answer of an app's origin says
`Origin-Agent-Cluster: ?1` (api/apps.py's `_framed`) -- every app's origin is 127.0.0.1's site whatever its port, so
Chrome had put the page and every panel in one renderer process, on one main thread (a trace of a load: one main thread
busy 455 ms in the first 1.5 s running every document; keyed by origin, the page's 223 ms and each app's apart). Chrome
and the desktop app (Electron) give each app's origin a process: 3 renderers -> 9 with the shipped panels (the desktop
app 1 -> 7). Firefox and WebKit keep a site's origins in one process whatever is asked (a busy panel slows them as
before). What it costs: every shipped panel open, the renderers' footprint 162 -> 341 MB in Chrome, 189 -> 378 MB in
the desktop app (~25 MB an app). What it gives, the Sidebar's frame spinning 200 ms of every 300 (medians, ms; Chrome
before -> after; the desktop app's): the page's press 51 -> 10 (129 -> 7), Chat's press 455 -> 11 (156 -> 7), a key in
Chat 101 -> 12 (178 -> 6); unbusy, Chat's press 26 -> 16. Playwright's pointer in Chrome (DevTools' Input domain, sent
to the frame under it) crosses into and out of a frame of another process without the events a hand's brings -- the
page hears no pointerleave, a drag's capture is not kept, the frame left is not told; a plain cross-site iframe the
same -- nor does its clock reach such a frame: the nine spec files whose hovers, drags and pulls cross frames call
`oneProcess()` (e2e/test.ts: their Chrome launched with --disable-features=OriginIsolationHeader), every other runs as
shipped, and e2e/isolated.spec.ts checks the processes and a busy Sidebar not holding up the page or Chat. **The places
out of sight later** (features/layout/slots.ts's placeLater): the overlay's apps, the corner's and the new tab's (while
no tab showing nothing is in sight) placed once every panel in sight has started (`AppPane.started`: its frame loaded,
its connection open) and the page is idle after, or 2 s on; one asked for meanwhile placed at once (an overlay opened,
a tab showing nothing in sight -- the Launcher then given the keyboard again once started). **Their processes started
as the page starts** (slots.ts's `reserve`): in Chromium (Chrome, the desktop app) the first frame of an origin to load
starts that origin's process's part of the page, which, told the page has the keyboard, gives it to the frame it knows
has it -- none known, the page's own (Blink's FocusController); it is told which frame has it only if one does as the
frame comes (crbug.com/802156's fix). So a press in the list in the page's first second or two, as one of these
loaded, put the keyboard in the Sidebar's frame and lost it again a moment later: the row not in focus, a box or menu
opened there closed (every time, with that process busy as it starts: e2e/focus-on-load.spec.ts). Now each app placed
later has the platform's blank page on its origin (`/_galaxia/blank.html`: no script, framed as the app's own pages)
loaded at once in a frame out of sight, before anything can be pressed, and taken away once its panel has started: its
panel joins a process that knows where the keyboard is. No panel's own script took it (none calls focus() as it
starts). **A new tab's Launcher** the same way: a frame focused before its page has come has a claim on the keyboard
that its page makes as it comes, so the page gives the Launcher's frame the keyboard once its page has started
(new-tab.ts's ntFocus, `launcherStarted`) -- and then only where the keyboard is as it was when the tab asked, or
nowhere; the Launcher focuses its box only while its frame has the keyboard (`document.hasFocus()`): a box opened in
the list meanwhile keeps it. Measured (Chrome, 9 rounds
each a browser that loaded the page before, medians (p90), ms from the navigation; main -> connect pipelined -> each
app a process -> out of sight later; the machine's load ~6):

| First draw | main | 1 | 2 | 3 |
|---|---|---|---|---|
| the page's tab | 77 (83) | 79 (83) | 77 (79) | 76 (80) |
| the page's own list | 107 (117) | 107 (124) | 103 (113) | 102 (108) |
| Chat's pane (the page's list) | 255 (271) | 243 (275) | 208 (219) | 187 (208) |
| the Sidebar's rows (`?sidebar`) | 308 (316) | 310 (323) | 215 (260) | 168 (172) |
| Chat's pane (`?sidebar`) | 278 (304) | 283 (285) | 208 (223) | 183 (186) |
| a new tab opened at 1.5 s, "+" to its box | 31 (32) | 31 (47) | 31 (33) | 30 (32) |
| the same as soon as the list and Chat are drawn | 31 (32) | | 32 (33) | 31 (75) |
| the Monitor opened | 32 (33) | 32 (34) | 33 (34) | 32 (34) |
| Settings opened (made then: a process anew) | 48 (51) | 49 (51) | 54 (68) | 57 (70) |

The pipelined connect alone changed nothing measurable here (the shared main thread the wait; its connected moments
within the noise); with the panels apart (the header alone -> with it too), Chat connected 163 -> 140 and drawn 220 ->
209, the Sidebar unchanged (216: it connects from its head already). The processes apart gave the most. The Sidebar's first draw is now ~1.6x the page's own list's (168 /
102), from ~3x. The hidden frames are made at ~155 ms rather than ~90; waiting 100 ms more (~255 ms, after the Sidebar
and Chat had drawn) gave them 6-10 ms more but a new tab opened that soon 31 -> 92 ms: not kept.

As built (step 11, the Sidebar's popups, its task row pressed, its drags; not switched): **the hover card is a popup
of the Sidebar's own** ("card", list/card-popup.ts): hung from a point on the list's column's right edge, level with its
row -- below a point at the row's top where the row is in the frame's upper half, else above one at its bottom (the
page turns it to the other side where there is no room) -- 300 wide (302, its box's edge counted: it keeps its height);
another row hovered, a popup anew at that row's place (a popup hangs where it opened); the same row's card drawn again,
handed what it draws now; the list scrolled under it, put away. Its page (popup/card.tsx: the popup's page is the
panel's again, `?popup=1`, its own chunk with the card's) draws the list's own Card from what the panel hands it
(list/card-wire.ts's CardWire: the home as the card reads it, its group's alone; when the reader looked at each item,
the actors a pane saw open a turn, the group's apps, the apps found; and the card's queries answered by the panel --
the tab its item is open in, who named the actor, what "+" adds, the start buttons, the folder's question) and hands
back what the reader does (CardSaid: the card host's call of that name, its arguments by id; the pointer on it, the
focus in it, its menu open), which the panel runs as before. **The rows' menus are the popup "menu"**
(list/menu-popup.ts, popup/menu.tsx: a group's and a folder's "+" and "⋯", a task's "+", what apps offer on an actor's
row, the selection bar's Move to…): below their button, 300 wide, their keys the popup's (the first item in focus,
arrows, Home/End, a letter; Esc the page's, the button given its keys back), the item chosen run by the panel; a menu
of the card's own (its "+") opens in place under its button, in the card. Radix's DropdownMenu left the panel (its
first chunk 306 KB, was 317 and a shared 117). A popup's page asks the page for the keys again till its frame has them
(WebKit gives a frame its body a moment after). **A task's row is marked as it is pressed** (frame/shown.ts's
pressed(): the item's task taken as the one selected, a task's row itself). **Drags are the pointer's**
(list/carry.ts): what the list drags is `data-carry`, not draggable; a press moved 4 px picks it up -- its own
dragstart, as the list's views handle it -- played over the frame as the browser's drag was (its events sent to what is
under the pointer: the list's drops as before), and over the page as the Sidebar's ui.drag ("sidebar.row" {group,
items, channel, label}; "sidebar.folder", "sidebar.groups"), which the page carries as a row of its own list (a panel's
hooks' `carry`, the side slot's app's: layout/moves.ts's carriedRowDrag, played over the page as a pane's head is --
the work area offering its task beside the ones shown, work-area.ts reading carriedRow() as it reads the list's drag).
Onto a tab: nothing, as a row of the page's own list (only a task's card head goes into a tab). The page's drags onto
it -- an actor's pane by its head (moves.ts's carried(): ITEM_TYPE "actor"), a screen tab (tabs.ts: "galaxia.tab"
{tab, label, tasks}) -- are the side slot's panel's alone (ITEM_DRAG "side": its frame alone let through), given to
its drop handler, which plays them over the frame as the list's own drag of those items (drag.ts's carriedIn), so a
folder's line or a gatherer's row takes them as it takes a row -- new: the page's own list takes neither. Measured
(tests/probe/sidebar_speed.py, main afc36e80's page list -> the Sidebar's frame, Chrome, 9 rounds, medians (p90), ms;
the card now counted where the page shows it, its popup placed and sized, and the probe's pointer on the frame's row --
a frame's row's box is in the page's coordinates already): the hover card **277 (280) -> 309 (312)** (both with its
250 ms wait: the popup's part ~59 against ~27), the next row's **9.3 (13) -> 58 (63)** (a popup anew: opened, its page
drawn and measured, then shown -- three or four frames); first draw 103 (111) -> 183 (202); a row pressed to its
actor's Chat 29.8 -> 30.7, its row marked 13.6 -> 12.7; a change arriving 61 -> 57, 47 -> 47; fold 15.3 -> 13.4,
unfold 15.4 -> 14.0.

As built (step 11, the Sidebar's start pieces and its snapshot; not switched): **what starts things is the Sidebar's**
(frame/starts.ts, on `@galaxia/ui/start-rules` as the Launcher's are): a group's and a folder's "+" (an actor on each
harness that runs here, then the apps -- an app with an agent of its own "…", its box first), the hover card's "+ actor"
and "+ ⋯", the list head's "+" for an actor on its own, the list's form for a new actor (where no directory is known, or
starting there failed), and what starts each -- agents.create (added to a task: its join), apps.start, apps.open. What
starts is filed where it was aimed, shown as a click on its row shows it (layout.show, view "files") with its message
box given the keys -- **`layout.show`'s `focus`**, added to the system tier (the page focuses the box of the pane then in
focus, as its own starts and a new tab's do: a frame can't) -- and where it started kept as this browser's start pick
(layout.set_start {place, harness}, as the page's list kept it), which the next new tab starts from. A box that asks
first is the Sidebar's **popup "start"** (list/start-popup.ts, popup/start.tsx: its directory box, the folders a click
away, a button for each harness, Enter the one it names; the panel starts what is chosen and closes it, or tells it why
not), one at a time with its menus -- an app's box opened from the "+" menu takes the menu's place; from the hover card
the drop-down and the box hang where the card did (openMenu hangs from a button or a place, `Hung`), the card gone as
they open. **A snapshot's list is the Sidebar's**: the panel's snapshot build (`vite build --mode snapshot`: snapshot.html,
src/snapshot.ts, one script and one stylesheet, no chunks -- a page standing alone has no server to load one from) is
carried inside it (server.py's side_snapshot: SNAPSHOT.side; page_build counts it among the panels' builds), and its
frame made of it (srcdoc, the page's own origin) in the list's column (slots.ts's placeSnapshotSide, the side slot's as
a live panel's), connected to **the kit's fake galaxia** (`@galaxia/kit/snapshot`'s snapshotConnect: FakeGalaxia fed the
snapshot's home, every call whose `where` is "panel" asked of the page's SnapshotHost, features/apps/snapshot-side.ts --
layout.watch, show, close, notify.say as shell-calls.ts answers a panel's, the theme, its shape, the keys -- and its
popups placed as a panel's are, a frame of the build kept waiting as a live page keeps one); the frame reads the
snapshot's data as the page's list did (snap(): its avatars' pictures, nothing to start, its cards not live). The page
draws no list of its own there (sideFramed() in a snapshot that carries it; else, a build without it, the page's own as
before). In a snapshot the actor shown is the one in focus (shown.ts: it keeps no layout of tasks). Measured (Chrome,
the browser tests' home): the snapshot 1.09 MB -> 1.62 MB; the list's first draw 84 -> ~140 ms; a row's card 311 -> ~430
ms (the probe's hover to the card shown; the snapshot's popup itself ~25 ms of it); the Sidebar's first chunk 306 -> 319
KB (the start pieces). The screenshot of a snapshot the same (its list head's two buttons where a framed list has them).

As built (step 11's switch, in progress: the frame the default; the page's list not yet removed): **the layout reads
the page's own home by the home's rules** (features/layout/home.ts: `@galaxia/ui/home` over state.home and a group's
open apps, group-apps.ts -- what the read state is kept once for the page, core/model/home-read.ts), not the list: a
task's members, lead, apps and name, an app's place and state, an item shown, closed and followed (items.ts: the system
tier's layout.show, layout.close, layout.follow are the layout's), the top bar's counts and what else of the page reads
the home drawn again (home-drawn.ts, Totals.tsx). **An app's panel's menu** (where it moves, "Close panel") stays the
page's, opened at a point of the asking frame: the system tier's new `layout.panel_menu {group, item, x, y}` (the
Sidebar's app rows and its task card's, the card's point moved into the panel's by where the page placed it); a task's
"+" app items are shown by layout.show. **The Sidebar's frame is the list everywhere** (slots.ts's sideFramed(); the
"platform" projects' server too: its test Dock is a panel app now), the browser tests driving it through Galaxia's shipped
helpers (application_layer/testing/e2e/sidebar.ts; a popup counted once placed and grown in -- popups.ts takes `grow`
off once grown) and the platform's own (e2e/panel-as.ts's panelRouted: one route of a panel's connection a page, which
homeAs, homeRouted, listCalls, listAppsAs and appsFoundAs add to). The drop of a Chat pane by its head, or of a screen
tab, onto a folder or a group in the Sidebar files that actor there: **the Sidebar's own addition** (the page's list
never took either), kept as a normal part of it. Its coordinator button shows the coordinator its list has over the node
before it starts one; a group's apps are read at once when an instance comes into the home's app_groups.

As built (step 11's switch, its browser tests green in three engines; the page's list not yet removed): **what the
frame had wrong, found by the tests moved onto it** -- the panel's copy of the page's styles kept the page's phone rules
(`max-width: 760px`), which the frame's own width, the column's, always met: the rail laid across, its tiles off the
frame (now only where the frame is a strip across a phone's top: wider than tall); a popup's page asked the page for
the keys though it had them (the page focuses a frame as a whole, which takes the focus from what had it there: the
card's name box left as it opened) -- now asked only when it has none, a blur meanwhile not the reader's; the card's
question gives Cancel the keys, as the list's does; what the reader does in the card runs though an act just before
put it away (its × hides it, then closes the app); the card never opens over a menu or a start box of the Sidebar's just
opened (a row's "⋯" pressed while its card was on its way: Firefox, every time); the Sidebar's own moves between groups
are followed by the page (layout.follow, as Groups' are: the panes' stubs in the frame did nothing); an app's
notifications are marked seen as its panel is in front by layout.watch's `front` -- the page's, told again on a press in
any panel (host.ts's `_pressed`) and a moment after its blur -- not by the Sidebar's own frame's focus. **The page**:
layout.show of a task it does not know yet reads the home first (the Sidebar's home can come before the page's); an
app shown in the task its item's own just joined (the Sidebar's "+") keeps that task laid out under its new key, as the
page's own list did (items.ts's retaskEntered, in selectApp alone -- run on every change of the home, it took a task
shown by chance, whose app came from elsewhere, for one laid out); a snapshot's popup drops `grow` once grown, as a live
one's. **layout.follow's `open`** (the folders a change of Groups' went into) reaches the Sidebar as layout.watch's
`open_folders` {group, folders, n} -- the page keeps the last (shown.ts's foldersToOpen), the Sidebar opens each
change's once, as it comes (frame/shown.ts's followedFolders, list/group-moves.ts's openFollowed); no stream added.
**The tests**: drag() (e2e/sidebar.ts) the pointer's, in steps, pressed near a row's left (its right-hand buttons start
no drag), for every drag of the Sidebar's -- Playwright's dragTo is too quick for a drag that a press moved 4 px picks
up; groupsHome changes the Sidebar's home too and sends it again once one of Groups' calls is answered; panelRouted's
`still` and `anew()` (the Sidebar's home held, as a test holds the page's stream, then followed anew); a test that
fakes the apps found, a group's apps or a link's app fakes them for the Sidebar too. `oneProcess()` is shipped with
Galaxia's helpers (application_layer/testing/e2e/test.ts) for apps' own tests, and called by 22 spec files, each of
which fails with every app's origin a process of its own: the pointer going from the page into the Sidebar's frame or
its popups, a drag's moves passing over the page's covers while the Sidebar's drag lasts, or main's nine; nine files
that had it pass without it and run as shipped. One check stays engine-bound: in WebKit, chat-frame-page's press is
made from the page's focus, as with the list the page's (WebKit tells the page nothing as the focus goes from one frame
to another till that frame's own word comes). pane-close's "a minimized Chat has its ×" fails on main too (2 of 3
runs); not chased.

As built (step 11's switch done: the page's own list removed): **the page draws no list of its own.** features/list is
gone -- its modules, its styles, its link (app/links/list.ts) and the core part `list` -- with the start pieces only it
used (features/layout's starts.ts, StartBoxes.tsx, new-form.ts, crew.ts, and Pops.tsx's boxes: the Launcher and the
Sidebar start things, the page's drop-downs are menus alone) and the page's state's fields for it (adding, renaming,
folderEdit, starting). What the page still does around the list is the layout's: **the list's column** (side.ts,
SideButtons.tsx: its shape, the Sidebar's mode, kept in this browser; its width and the rail's, dragged at its edge;
hidden and sliding out; the hide button over the frame's corner -- where the page's own list had it, last of the head's
buttons, the frame told what it covers as its corner (HIDE_CORNER: the head's buttons end right before it), over the rail
from the column's middle, the frame's fold up to there -- the Monitor's button in the top bar); **the page's own
home** taken and what the reader has seen (seen.ts: each home's actors keyed, its tasks the newest answer's, the looks
kept by the server, the hiding this browser kept before handed to it -- the core part `home`, core/features/home.ts,
which the shell, Notifications and Settings call); Manage groups' button (manage.ts); the page's menus' look
(menus.css). Its index.html's `.side` holds the Sidebar's frame, the hide button and the grip (no #agents, no #rail).
The list's unit tests moved with its modules into the Sidebar's panel (apps/sidebar/panel/src/list/*.test.*, with its
own Vitest setup and fixtures, src/core/api/testing.ts), but for what the panel does otherwise now (a menu of Radix's:
the panel's are popups; the card's place: the page places the popup). The panel's dead stubs went (frame/page.ts's
retarget, paneGiven, swapAppPane, closeAppPane, savePanes, panel.connect; task-acts' retask). **Routes**: POST
/api/groups and POST /api/apps/sleep, the page's list's alone, are gone -- their calls stay (groups.*, apps.sleep:
apps/organize.py's group_change and sleep_app; the route's tests call group_change itself); every other route the list
once used stays, the platform's local HTTP API that `ag`, the tests and the app repositories' tests use
(/api/apps?gatherer= among them: they fake a group's apps by it). **A snapshot's scripts**: what goes inside a page's
<script> escapes "<!--" and "<script" too, not only "</script" (server.py's _in_script), and the home embedded every
"<" -- the page's bundle, without the list's code, kept a "<!--" of the highlighter's rules open ahead of a "<script" in
a string, so the HTML parser took the module's own </script> for its markup's, and a snapshot drew nothing. Measured
(tests/probe/sidebar_speed.py: main 6f0758d7's page list -> the Sidebar's frame, the page's list gone; Chrome, 9
rounds, medians (p90), ms; the long list 302 actors; the machine shared, its load 8-19): first draw **113 (129) -> 148
(280)**, with 302 actors 331 (622) -> 226 (443); a row pressed to its actor's Chat drawn 15.0 (29) -> 12.2 (25), its
row marked 13.7 -> 12.7, with 302 actors 123 -> 28 and 107 -> 11; a change arriving 60 (77) -> 53 (55) and 47 -> 46,
with 302 actors 95 -> 81 and 98 -> 79; fold 14.7 -> 11.8, unfold 15.0 -> 13.4; the hover card 276 (278) -> 291 (307),
the next row's **10.6 (19) -> 41 (53)** (a popup anew: opened, drawn, measured, shown). Every shipped panel open
(busy_app.py --memory, each checkout's own page, 3 rounds): the renderers 9 -> 10, their footprint 351 -> 390 MB (the
Sidebar's process).
Galaxia's shipped test helpers, as the app repositories' tests met the Sidebar: `oneProcess()` is one fixture for
every file that asks it (made anew in each, Playwright kept the next such file from the worker the last ran in:
"inconsistent test.use() options"), and `sidebarHomeAs` sends a home asked as the test ends to no one. Those apps'
tests find the list where Galaxia draws it -- the Sidebar's frame, its menus the Sidebar's popups -- or, a Galaxia
from before it, the page; a file whose pointer goes from the page into the Sidebar's frame calls `oneProcess` where
Galaxia ships it (DocWriter's, the Browser's, the LaTeX editor's).
**The home that came first**: the home the panel's head asked, come before the panel's script ran (on a loaded
machine, often: the tests' open() then waited on an empty `#agents`), is handed to the follower at once as it adopts
that stream -- which main.tsx did before it gave the list its page, so takeHome threw (caught, logged as "the
Sidebar's list") and nothing drew the list till the home next changed, for as long as it stayed the same. The home is
now followed last, once the list has its page and has started, as a home that comes later finds it
(e2e/sidebar-start.spec.ts holds the panel's script till its home has come, the homes after it held back).

#### Step 11b: the plan

Decided 2026-11-28 (the plan's row 11b). Today the agent layer builds what Chat shows: chat_view.py makes the view --
turns from files.py's pass over the session (`files_of`, its `_Carry`, `_chunked`, the `_Mark`s every MARK_TURNS turns,
kept in memory and in chat_kept/ on disk), the sends from Chat linked to the messages they became, what waits, what Esc
took back -- and works the agent's status out again itself (`_status`: `replayed`, the reducer over the channel's
events read there, with its own look at the process and the terminal), so Chat and the Sidebar, the Monitor and
Notifications, which read the home's status (follow.py's follower, `as_read`), can disagree for a moment. After 11b the
agent layer keeps no conversation: ag's log is events, and AgentAPI queries them; Chat's backend makes the view.

Three phases, each its own branch, each merged before the next starts.

**Phase 1, the agent layer's side, nothing removed** (branch `11b-events`).
- AgentAPI's **events** (group History; served by `agent_layer/api/local/events.py`, read by `agent_layer/log/events.py`):
  `events(agent, group=, after=0, before=None, types=None, turns=None, limit=EVENTS_LIMIT, preview=PREVIEW,
  reads_after=None) -> EventPage`. The agent's events after row `after` (its cursor), before row `before` (a range),
  of `types` alone (by the types' index where those are few in a long channel, as data.py's `_by_type`), `limit` at
  most -- or, `turns`, from the `turns`-th newest message that opens a turn (a user message of the kind USER or
  USER_COMMAND, as harness_kit reads it: a long session's first read is its latest turns' rows, not its every event;
  a note stored just ahead of an opening message is before it, so one asks a turn more). Each event an `Event` as
  `app_events` has them -- row, type, at (seconds), text, payload, properties (ag's `p_*` but the channel) -- and
  `parts`, the conversation's events as their harness's rules read them (data.py's `parts`, whole: the one place
  harness_kit is read), with the bodies cut to `preview` characters (a string longer, a list past it): a tool's
  output, a call's input, a note, a record's payload, the readable text -- but the user's and the model's words and
  its thinking, never; where each was cut, `cut` ([`Cut`]: its path in the event, its whole size, what was kept).
  `preview` None: nothing cut. The page: `first` (the row it began at), `next` (the cursor: every event of the agent
  up to it is in this page or before), `more` (rows past `limit`: read on from `next`), `newest` (the database's
  newest row, read first, the page bounded by it, so a row stored as it read is in the next page), `remade` (fewer
  rows than `after`: the database made again -- read it from its start), `withdrawn` (the agent's events ag withdrew
  now, [`Withdrawn`]: row, read, when -- what changes in place, and so sent whole with every page), and `reads` (the
  agent's model calls of ag's read log, [`Read`]: id, at, the row it answered; after read `reads_after`, `reads_next`
  the cursor; -1 from the read before `first`; None: none) -- what Esc's hang-ups are read by.
  `event_body(agent, row, path, group=)`: one body whole, by its path in the event (a `Cut`'s).
- AgentAPI's **agent_now(agent, group=) -> AgentNow** (group Agents): what is the agent's and not an event, from the
  home's one source -- its record as the home lists it (data.py's `actors`: the home's index, follow.py's state,
  `as_read`, `_with_state`): status in the page's words and the reducer's own (`state`: {code, stopped, cut, stop},
  now on every agent of the home, from the same `as_read`), turn_over, stopped, failing, asking, background, running,
  taken_back, wake; the runtime's: its queue for the terminal (`queued`), the sends from Chat as each came (`sent`),
  when its process ended (`ended`), and what its terminal shows (`terminal`: open, the dialog it shows, its message
  box since a stop key -- `box`, now on the session's row the home carries, as chat_row had it -- when a stop key and
  any key were last typed). `AgentNow.from_record(group, record)` (types.py) makes it of a home record: one
  projection for the agent layer's answer and the application's.
- **The system tier** (definition.json's `system`, apps/pane.py; capability `chat`): `agents.events` (a page),
  `agents.watch_events` (a stream: the pages from its cursor, or its latest `turns`, to the newest, then a page each
  time new rows are stored -- woken by the hub, as agents.view is, and every KEEPALIVE -- or the withdrawn rows
  change), `agents.event_body`, and `agents.now` (a stream: {now} at once and as it changes -- the agent's record in
  the host's home read, the one home.watch carries to the Sidebar; AgentAPI's agent_now where the host has none).
- **Checked by**: tests/test_agent_events.py -- the calls' semantics (after, before, types, turns, limit, previews and
  `event_body`, withdrawn, reads), the cursor's continuity as rows are appended (every event once, in order, whatever
  the limit), the status equal to the home's (agent_now against home_agents' record, and agents.now against the host's
  home read, across states), and the first read's cost bounded on tests/probe/long_session.py's session (the rows it
  reads a few turns' worth, not the session's). Measured on a copy of the user's real data: below, "As built (step
  11b, phase 1)".

**Phase 2, Chat's backend makes the view** (nothing switched: the panel still draws agents.view's `chat`).
- apps/chat/backend: per agent shown, a view kept from its cursor and on disk (Chat's data folder): the session's turn
  heads from its user messages and the facts that decide which open a turn (`types`: user_message, message_sent,
  message_queued, message_withdrawn -- cheap at any length), its latest window's turns from `turns` = WINDOW + a few,
  then `agents.watch_events` from the cursor; files.py's turn-building (`_turn_starts`, `_pass` for NO_TURN: turns,
  more, replies, now, last, stopped, calls, sent) and chat_view.py's view (the sends linked to their messages,
  opening, waiting, taken_back, the `unsent` turn) ported to TypeScript, `current` from `agents.now` (chat_view's
  `_state` over the home's record: no reducer of its own); the earlier turns by range (`before` the window's first
  row), a turn's files and commands by its range with `preview` None; the reader's chat views as now.
- Checked by: a comparison run, event for event, of chat_view.view and the backend's view -- every recorded run of
  tests/chat_replay.py step by step, the long synthetic session as it grows, and the real copy -- each difference
  found fixed or listed; the backend's own tests (FakeGalaxia).

**Phase 3, the switch and the removal.**
- Chat's panel takes its view from its backend, and its status from `agents.now`; agents.turns and agents.files the
  backend's. Gone: chat_view.py, files.py's turn-building (`files_of`, `_pass`, `_Carry`, `_chunked`, `_Mark`, chat_kept's
  "files" and "replay"), AgentAPI's transitional `chat_view` and `files`, agents.view's `chat`, and the planned `turns`
  call and its `Turn` (the agent layer knows no turn).
- Checked by: every check, and a long session's pane cold (the platform just started) and warm on a copy of the
  user's real data, no slower than the phase 1 baseline of chat_view's (below).

As built (step 11b, phase 1; nothing removed, nothing calls it yet): **an agent's events are AgentAPI's to query**, as
the plan has them. A page is read between its rows by the cheapest index -- the rows' own order where fewer than NEAR
(5,000) of every channel came since its cursor (a follow-up), the channel's index else, the types' where a few types
are fewer than half the channel's rows (any channel's length: data.py's `_by_type`'s 50k floor is not kept) -- and
bounded by the newest row, read first. A first read (`turns`) costs its latest turns' rows: its opening messages are
read by the type's index where cheaper, and its harness taken from its own newest model call (kept per channel,
`harness_of`) -- each had read every row of the channel first. Its records made again from JSON had cost more than
the read (typing.get_type_hints for each of thousands: types.py's `_record`, worked out once a class). What the
home's records gained for it: `state` on every agent, and `box` on the session's row; the protocol is not bumped (an
older daemon has neither: AgentNow takes the code of the status word). Tests: tests/test_agent_events.py (the log's,
AgentAPI's through JSON), test_galaxia_pane.py's (the system tier's on a live platform). Measured on a copy of the
user's home (`sqlite3 -readonly .backup`, 3.4 GB, 760k rows; session c66d4911: 94k rows, 193 messages, its latest 24
turns 17k rows of which 80% file touches, model calls and task activity, 37 MB of the 42 MB), its newest 2,000 rows
held back and stored again 200 at a time for the follow-ups; the reads alone in a process of their own, a loaded
machine (load 2-4); scratchpad/11b/measure.py. **Chat's view today** (chat_view.of, its latest 20 turns, 0.2 MB):
first ever (nothing kept) 8.4 s, after a restart (kept on disk) 0.57 s, warm 0.05-0.08 s, a follow-up 0.05-0.09 s.
**The events** (AgentAPI through the loopback, a process just started): the latest 24 turns, every type, 15,617
events 0.70 s cold / 0.83 s warm, 15.5 MB; without file touches, model calls and task activity (what the view reads)
3,103 events 0.17 / 0.20 s, 3.8 MB -- and without the answers' streamed parts, previews of 1,000, 1,967 events 0.12 /
0.13 s, 1.6 MB; the session's opening messages and their facts (396 events) 0.04 s; a follow-up page 2-8 ms;
agent_now 12 ms, then 2 ms, over a started follower (as the daemon's; caught up from the log's start in 3.4 s), 1.2-4 s
in a process with none (each read replays the channel, as a one-off read of the home does). Phase 2's backend keeps
its view from a cursor: its pane's warm read is its own, its first one these pages.

As built (step 11b, phase 2; nothing switched, nothing removed: the panel still draws agents.view's `chat`): **Chat's
backend makes Chat's view of an agent from its events**, apps/chat/backend/src/view/, chat_view.py and files.py's
turn-building for the view ported: heads.ts (`_turn_starts`, `_pass` for no turn's files, `_Carry` moved on as
files.py's `_boundary` and `_carried` move it, `_held_earlier`), esc.ts (data.py's `on_esc`, `sent_again`,
`withdrawn_reads`, `taken_back`; files.py's `_kept`, `_stops`), chat.ts (`view`, `windowed`, `unstored`; `current`
chat_view's `_state` over agents.now's record: no reducer), store.ts (the records by type, every user message, the
read log, the withdrawn rows), text.ts (Python's ways with text: code points, its whitespace, `_said`, `_clip`).
agent.ts keeps one agent's: its cursor, its records, its earlier turns carried, its latest turns' events -- its first
read the records and user messages by type (preview none), the latest WINDOW + 4 turns but file touches, model calls
and task activity, the answer's pieces and model calls after the conversation's newest row, and the rows before those
where its 24 newest opening messages open fewer turns (many joined a running turn); the earlier turns known by their
messages (a `bare` carry) until read (`fill`, after the first view); what is kept found stale (a held message matched
with an earlier turn's, an earlier row withdrawn or no longer), the session read again (`refill`). keep.ts serves it:
per agent asked for, agents.now's stream, agents.watch_events from the cursor, each change in turn (one lock), the view
again at a time alone changes it (an opening unseen, a take-back's wait), written to <data>/chats/<group>/<agent>.json
a second after it changes (64 kept, 32 in memory; one unasked 120 s has its streams closed). Routes `chat/<agent>`
(`from`, `to`: earlier turns) and `chat/<agent>/watch` (server-sent views). What it needed beside phase 1's: the
events' parts say what the harness's rules say of them (events.py's `_read`: a call's `label` and `doing`, a result's
`spawned`, a `reply_part`'s parts, a user message stored before ag kept its kind and words read by its harness's rules),
AgentNow its `harness` and that harness's `esc_takes_back` and `queue_ends_with_process` (the home record's `state`);
and **a first party app's backend makes system calls bound to no instance** (calls.py's `serve`; `system.of(galaxia)`
in both SDKs): Chat's panels are bound to none, so its backend had no instance to bind agents.events to. **Checked**,
the two views the same JSON (`version` aside, each its own): tests/chat_backend.py runs the backend in Node
(view/driver.ts) beside chat_view.view on one database, its pages answered by events.py through EventPage, agents.now
made as the home makes it of chat_view's own replay; tests/test_chat_backend.py, every moment of every recorded run
(chat_runs, esc_runs: in time, each source late, typed, what is kept moved on every turn; read on, read first and
filled, read back from what was written: 8,760 moments, none different) and a long made-up session as it grows;
every view test_chat_view, test_chat_runs and test_chat_long make, made by the backend too (3,846, none different);
five long sessions' shapes, up to 70k rows and 360 turns, 25-60 points each as they grow (203, none); test_app_chat's,
in a platform, through the system tier unbound; chat.test.ts (FakeGalaxia: the routes, the watch, a restart reading on
from its cursor). On the copy of the user's home: session c66d4911 (96.6k rows), its newest 3,000 rows held back and
stored again 150 at a time, and its earlier turns 40 at a time: 28 of 29 views the same; every one of its 997
sessions as it stands, first read and filled: 1,993 of 1,994. **Different on purpose**: a first read's view before its earlier turns
are read names no subagent one of them started (its report's name ""; codex's report handed back later shown in the
turn it came in) -- the one difference found, gone once filled (~1 s); `current` is the home's record (agents.now:
the follower's state, as the Sidebar shows it), where chat_view replays the reducer itself -- the same `as_read`, so
they differ only for the moment one has read a row the other has not; a user message stored before ag kept its kind
read by its own harness's rules (files.py's `_turn_starts` read it by the default harness's). **Measured** on that
copy (Python answering the pages as AgentAPI does, no platform between: its hop is two JSON passes and a socket a page
more): chat_view's view first ever 8.6-9.2 s, warm 0.03-0.04 s, a follow-up 0.04 s (0.08 at most); the backend's first
view, nothing kept, 0.36-0.60 s (18-20 pages), its earlier turns read after it 1.5-1.6 s in all (95 pages); after a
restart, what it kept read back 11 ms (2.7-3.0 MB) and its view 17-21 ms; warm 4 ms; a follow-up 5 ms (12 at most).
Node's memory 160-240 MB at most (heap 30-65 MB). **Through a live platform** (tests/probe's long session, 94k rows,
309 turns, in a scratch home: never the copy, which no platform may serve): the same views; warm 2 ms (chat_view
through the page's stream 30 ms); the first view after the platform starts 2.0 s (chat_view 1.9 s) -- and **slower
where the pane waits after a restart**: 0.19-0.27 s, chat_view's 0.04-0.05 s, the home read already (as the page reads
it as it loads): Chat's backend started on its first request (~70 ms: the app host starts a backend the first time it is
needed), what it kept read back (~60-100 ms: the data folder's first call, the JSON), the first view in a process just
started (~60-100 ms: Node's code not yet compiled); before the home's first read, agents.now's first item waits on it
(1.4 s on that home: the Sidebar's read, shared). The first view had waited on the read of the earlier turns too,
queued ahead of it on the agent's lock (2.4 s of 2.8): read after the first view now, apart. **Not done**: a turn's files and commands (agents.files) stay files.py's:
they need what the backend has no reading of -- harness_kit's shell (what a command read, changed, patched; git run),
codex's scripts' own results, git's changes across every session (`_git`), difflib's counts -- phase 3's to give it
(the agent layer's readings of each call, as `_read` gives `doing`) before files.py goes.

As built (step 11b, phase 3: switched and removed): **Chat's panel takes its view from Chat's backend, and the agent
layer knows no turn.** Decided 2026-11-28 for it: a turn's files and commands are the backend's too, the agent layer
giving each call's reading of files in the call's own parts, as phase 2 gave `doing`; 55b81804 kept (the capabilities
section above); Chat's backend started with the platform, a lighter form kept on disk. **The readings**
(agent_layer/log/readings.py, what files.py read inside its pass, moved out as facts about events): AgentAPI's `events`
takes `cwd`, the session's directory as the reader names it -- each call's part then has `files` (readings.py's
`call_reading`: its line from that directory, a Read's file, a write's, an edit's or a patch's changes resolved,
harness_kit.shell's reading of a command -- `shell_changes`, and `shell_reads` with no output yet --, whether it runs
git, the work trees it adds, the files it says it writes, a codex script's calls each read as itself), each result's
`files` (`result_reading`: a Read's numbered lines, a command's `shell_reads` of its output, a search's hits, a
script's calls each with its own result), each file touch the event's `reading` (`touch_reading`: in ag's home,
git's changes of the same kind to the file by other calls with when and whether in this session, the work trees git
made it is in -- by this call, the session's own -- from `git`, files.py's `_git` moved there with git_found.py);
and `calls`: a call's file touches by their ids, wherever stored (an older gatherer's, copied in after the rest).
**The backend's files** (apps/chat/backend/src/view: files.ts the pass -- files.py's `_pass` for one turn --,
files-read.ts a turn's events read, file-lines.ts, file-record.ts, file-readings.ts): the turn's events
read with the session's directory, the notes stored ahead of its message, the touches of its calls by their ids,
results that came after its end looked for through LATE_TURNS (2) turns, the answer's pieces not stored yet (the
latest turn); then the pass -- the lines known of each file, an edit not checked placed among them, a change counted
as difflib counts it (its matching blocks, ported), git's changes told apart, each file's lines cut to MAX_ROWS --
served at `chat/<agent>/files` (`turn`, `cwd`) and `chat/<agent>/changes` (`path`, `since`, `cwd`: files.py's
`changes`). What a file's lines were, for an edit ag's hook did not check, is what its turn read and wrote of it, and
the KNOWN_TURNS (8) turns before where such a change needs them (files.py carried every file's lines over the whole
session: the coordinator's chat_kept pickles were 140 MB). **Compared** with files.py's, event for event
(tests/chat_backend.py's `files`; scratch probes files_diff.py, shadow_files.py, real_files.py in scratchpad/11b-events):
every recorded run's every turn at every moment (450 reads, none different); every files read the test suite made of
files.py (test_platform_files, test_chat_long, test_app_chat and ten more: 321, 6 different -- 2 a fixture's that
reuses call ids across turns, where files.py showed the session's last result of an id; 4 test_chat_long's, an edit
placed by lines read more than KNOWN_TURNS turns before it); on the copy of the user's home, every turn of 60
sessions picked at random (242) and the latest 12 of the 6 longest (72): none different. **The switch**: watch.ts
follows each actor shown by Chat's backend's `chat/<agent>/watch` (frames now: galaxia.stream over the panel's own
connection, requests.stream serving an agent pane's panel bound to no instance) beside agents.view for the actor,
the harnesses' facts and its detail; earlier.ts asks `chat/<agent>?from=&to=`, files.ts `chat/<agent>/files`. What the
platform answers of a turn besides Chat's panel it asks Chat's backend through the app host, bound to no instance
(application_layer/server/chat_turns.py): GET /api/chat (new: the view, its ChatView model the page's types),
/api/files, /api/files/changes, docs.changes (the file editors' "what this actor changed": app_docs.py) and
home.monitor (monitor.py). Esc's "at work" (apps/calls.py) takes a message sent to the terminal in the last 15 s as
opening a turn, as the state counts one, not Chat's view; coordination's latest turn of an actor (`ag actors show`,
a watch's update) is read from its events (its latest opening message, what was said and called since, the files the
hook found changed or an unchecked call says it writes). **Removed**: agent_layer/log/chat_view.py; files.py's
turn-building and chat_kept (files.py keeps `image` and `writers`, 2,082 lines to 160); AgentAPI's `chat_view`,
`files`, `file_changes`, the planned `turns` and `Turn` (ActorState's `turn`: the reducer keeps its turn in its own
memory); the system tier's agents.files, agents.turns, agents.file_changes and agents.view's `chat`; the page
stream's `chat`; registry.py's `chat_row`; work.py's `summary` and `ok` (Chat's work.ts); data.py's `meanwhile` -- in
all 2,832 lines of the agent layer removed, 705 added (readings.py's 520 most of them). AgentAPI's protocol is 3.
The tests that held Chat's view to chat_view.py's hold it to itself: kept from a cursor, read first and filled, read
back from what it wrote (whole, and in its lighter form unfilled), what is kept moved on every turn, each the same as
the view read fresh (test_chat_backend.py); those of chat_view's and files.py's views read the backend's
(tests/chat_backend.py's `view`, `of`, `files`, `changes`, a `Host` for the platform's asks); the unit checks of
chat_view's `_took` and `_stop_on` and of work.py's `summary` and `ok` are the backend's own tests (esc.test.ts,
work.test.ts); test_chat_long.py is test_data_long.py, data.py's checks alone. **The restart**: Chat's backend
started with the platform (`galaxia`'s, and the e2e's: `serve(warm=)`), the home read once then; what it keeps of an
agent written in a lighter form (its earlier turns but the latest WINDOW by their messages alone, as a first read's
bare carry: `bareBefore`), read again from the events once the view is made, an earlier turn asked for waiting on
that one read; as it starts it reads back the latest WARM (8) views it kept and follows them from their cursors.
**Measured** on a copy of the user's home (`.backup`, 3.6 GB, deleted after; session c66d4911, 169 turns, its newest
3,000 rows held back and stored again 150 at a time; Python answering the pages as AgentAPI does, the agent's now
made apart, as the home's follower keeps it; scratchpad/11b-events/measure3.py, real3.json): the first view, nothing
kept, 1.84 s (phase 1's chat_view: 8.4 s; the copy's pages read cold), its earlier turns read after it 1.4 s; warm 5-6
ms (0.05-0.08 s); after a restart, its lighter form read back (1.8 MB, 6 ms) and the view 29 ms (0.57 s), its earlier
turns read again after it 1.4 s; a follow-up 8.5 ms median, 16 ms at most (0.05-0.09 s); an earlier page 6-7 ms; the
latest turn's files 21 ms (0.14 s the first ever: git's found read first, as files.py's), an earlier turn's 48 ms;
Node's memory 213 MB at most (heap 75 MB). **Through a live platform** (tests/probe's long session, 94k rows, 375
turns, in a scratch home; platform_probe3.py, platform3c.json): first ever 1.03 s; warm 3-14 ms; the latest turn's
files 0.40 s first, 0.06-0.15 s after; and after a restart, **Chat's first view 0.037 s asked as soon as the platform
listens, 0.028 s after the home's first read, 0.032 s 15 s on, 0.071 s 2 s on** (its earlier turns being read again
then) -- phase 2's 0.19-0.27 s, chat_view's 0.04-0.05 s. **Slower**: an earlier turn asked for within the first
seconds after a restart waits for the earlier turns' read (2-4 s on that session); after it, 2 ms. **Different on
purpose**: an edit ag's hook did not check is placed among the lines its turn and the 8 before it saw (files.py: the
whole session's); a call's result looked for at most 2 turns after its turn's end; the turns of /api/files the view's
(their calls' lines from no directory, where files.py's were from the session's); the Monitor's card of an agent of a
group with no log yet `{turns: 0}`, no error; coordination's turns are its opening messages (files.py's folded a
message the harness held into the turn before).

#### Step 12: the plan

Decided 2026-11-28 (the plan's row 12), with three standing rules: what the browser keeps stays in the page's own
storage (screen tabs, layouts, the theme, folds, the start pick -- no home-kept store of the reader's choices: on hold);
nothing the reader sees changes, and the page is no slower; the tab bar stays the compositor's.

**What is there** (a survey of frontend/compositor/src at 239e126a: 21.7k lines, 4.7k of them types.gen.ts; 4.2k lines
of unit tests beside):

- *Glue from before the apps.* The layout reaches the rest of the page as `L` (features/layout/link.ts's LayoutPage):
  app/links/layout.ts hands it whole module namespaces -- the page's state and helpers, features/page's data, panel,
  main and pane views, the apps' actors, Settings' opener, the apps' host, links and native pages -- typed apart from
  them, so a reference through `L` is no reference a tool can follow. The other features call one another through the
  registry, core/features/ (seven parts, each filled by its feature's provide.ts); of the layout's part 17 of its 70
  members have no caller left (actorPanes, openActors, isAt, pick, framed, linkClicked, openAppTab, openAppLink,
  workPlacer, overlayShown, closeOverlay, warmOverlay, topShown, startPlace, ntGroup, realGroups, startHarness), nor
  have 4 of the shell's (refresh, allPanes, paneKey, paneInfo, paneWith but one), the home's seenAt, the apps' named.
  features/page is what the old page drew with: data.ts's render() comparing signatures to choose what to draw again
  (`listSignature`, `drawn.agents`, `redrawList`: the list's, which the Sidebar draws now) and holding a draw 300 ms
  after a key in the page's own message box (`#composer-text`, which no longer exists: the new tab's box is the
  Launcher's, in its frame); patch.ts's morphing patch, which draws one line now ("Loading…"); place.ts's keepingPlace
  and box.ts's fitBox (the old Chat's place kept and its box sized: no caller); pane-view.ts's drawingPane, drawingIn,
  paneBox and main-view.ts's renderMain, drawPanes; panel.ts, relays to the shell, whose `connect` the layout calls in
  five places -- each a no-op since the stream is the home alone. A pane's record still has the old Chat's fields
  (`agent`, `agentVersion`, `files`, `chatSend`, `details`; the state's `agent`, `agentVersion`; items.ts's select()
  setting `readId`, `followLatest`, `context`); core/page/state.ts's `PANE` is null; core/ui's frame.tsx (viewFrame) and
  node.tsx (nodeOf) have no caller, PageNode.tsx one (Pops); core/page/code.ts's shellSpan none, and its click handler
  for code blocks and its clock ticking every second (count-up times) work on nothing the page draws; core/model/items'
  `useShown` none; core/store's `usePlatform` is a second copy of the home (read by Markdown's reply blocks alone) and
  `useTheme` is set and read by none; TanStack Query's client and provider serve no query.
- *What core/api serves, and who.* client.ts (GET/POST) and stream.ts (the /api/ws multiplexer of EventSource-like
  streams, with an EventSource of each where WebSockets never worked) carry the page's private routes: GET /api/home
  and /api/stream?agent=0 (the page's home: features/page/data.ts, stream.ts), GET /api/apps and
  /api/apps?gatherer= (the apps found, a group's instances: features/apps/found.ts, host.ts's refresh, the layout's
  group-apps.ts through the host), POST /api/apps/open (found.ts), /api/apps/handle (host.ts: a handler's call handed
  to a panel), /api/apps/stream (host.ts: an instance's word), /api/apps/settings (notify/page.ts: the notifications'
  choices; page/look.ts: Chat's earlier turns). galaxia.ts is the page's own connection (/_galaxia/ws), the right way,
  which the system tier answers -- and which already has a call for every route above (home.watch, apps.list,
  apps.open, apps.handle, apps.watch, apps.choose). testing.ts is the unit tests' fake of it, and makers of the
  server's answers (26 of them, Chat's turns and History's items, no test's now); types.gen.ts the server's whole
  schema, of which the page reads the home's and the apps' types (43 of the 60 names types.ts gives it, Chat's,
  History's and the Transcript's, are no one's now); home-patch.ts a re-export of @galaxia/protocol's; query.ts the
  unused client.
- *The layout's stores: three, and module state.* (1) `shadow` (shadow.ts's LayoutStore over model.ts's Layout): the
  screen tabs, the tab shown, each task's record (what it was left with, its arrangement, its own tabs), the panes and
  apps' panels wanted, and the page's own fields (the focus, the own pane out of sight, apps only, the tasks laid out,
  the items each task held) -- changed by the model's rules, kept under one key. (2) `panes` (core/page/state.ts): the
  records of the panes and panels drawn -- here, others, apps, with their nodes and frames -- which render.ts makes
  match the first. (3) `usePage` (core/store/page.ts): the home, the page's own pane's actor (`selected`), paused, the
  stream. Beside them, the layout's modules keep their own: app-panels.ts's tabs left and instance cache,
  group-apps.ts's groups' apps, chat-frames.ts's frames and the turns seen open, slots.ts's placed apps, side.ts's
  list shape, work.ts's top row's height, the chat view picked -- each its own key in this browser where kept.
- *Frames moved.* None, in the flows a new browser test follows in three engines (e2e/frames-kept.spec.ts: screen
  tabs and tasks switched, a task's own tabs, a bar dragged, a panel moved by its menu, two panes minimized and shown
  whole, a new tab, Settings, the Monitor): no frame loads twice, none is taken out of the page and put back -- what
  step 9 and Settings' page fixed (the new tab's and Settings' frames kept in the work area's box). Frames are made
  anew where the page drops one: a pane beside the page's own, closed or its task left (Chat's frame made again when
  it is shown again), an app's panel whose instance moved to another group.
- *Chrome built by hand.* index.html's top bar and the logo's menu (its buttons wired by look.ts, notify/page.ts,
  manage.ts, settings-app.ts, data.ts's setLive, home-drawn.ts), the tab bar (tabs.ts, tab-map.ts, tab-look.ts), the
  task's strip (tasks.ts), the work area's well, cards and empty box (work.ts, cards.ts), the panes' heads (pane.ts,
  heads.ts, index.html's #pane-here: drawn under Chat's frame, which has its own), the list column's grips (side.ts),
  a move's cover and a drag's label (move.ts, moves.ts), the palette and the status items (contributions/), a panel's
  ×, minimize, "⋯" and one-line bar (apps/host.ts) and the popups' frames (popups.ts). React already: the counts
  (Totals.tsx), the list's buttons (SideButtons.tsx), the menus (Pops.tsx, Radix's), the computer's leave (Leave.tsx),
  each a mount of the one root drawn into a node the hand-built code made.
- *The home read but through home.watch.* GET /api/home (each refresh), /api/stream (the home whole, then patches),
  GET /api/apps?gatherer= for a group's instances -- three private routes -- and, in a snapshot, the home inside it.
  What the browser tests fake of the page's home they fake on those routes (homeAs, homeRouted, streamHome,
  streamsAsRequests, task-home.ts, app-home.ts; 22 spec files), as do the app repositories' own (the Browser's, the
  LaTeX editor's and Notes': `page.route("**/api/home")` and /api/stream aborted; a group's apps by /api/apps?gatherer=).

**The phases**, each landable on its own and checked on its own -- every check (the Python suite, the front end's,
`pnpm e2e` in three engines, the desktop app's e2e) and the measures below, before and after -- in the order that
lowers risk: what nothing reaches first, then what moves a route, then what moves the layout's state, the chrome last.

1. **What nothing reaches, gone.** Every item of the survey's first point that has no caller: features/page's old
   draws (the signatures but the counts', patch, keepingPlace, fitBox, drawingPane, renderMain, panel.ts and the
   layout's `L.panel.connect()`), the Pane record's and the state's old-Chat fields, `PANE`, core/ui's frame.tsx and
   node.tsx, code.ts's handler and clock, `useShown`, `usePlatform`'s copy, TanStack Query, types.ts's dead names, the
   registry's members no one calls. Nothing the reader sees changes; nothing a route answers. The frames' browser test
   lands with it, so every later phase keeps it.
2. **The apps' routes onto the page's connection.** The apps found and a group's instances (`apps.list`), an instance
   opened (`apps.open`), a handler's call (`apps.handle`), an instance's word (`apps.watch`), an app's setting
   (`apps.choose`). Then stream.ts carries the home alone. Galaxia's shipped test helpers fake the apps found, a
   group's apps and an open on the page's connection; the app repositories' tests that faked /api/apps?gatherer= or
   POST /api/apps/open move onto them (a commit each, for the coordinator to push).
3. **The home through home.watch.** The page follows its home as every first party panel does (@galaxia/kit/home's
   followHome on the page's own connection), asked from index.html's head as the Sidebar's is, so the first draw waits
   on no more than GET /api/home did; Pause the follow stopped. /api/ws's multiplexer and its EventSource fallback go
   (the route stays for the platform's other clients and tests). The shipped helpers fake the page's home on its
   connection; the Browser's, the LaTeX editor's and Notes' tests move onto them.
4. **core/api gone.** galaxia.ts and its fake to core/galaxia/; the types the page reads (the home's, the apps') from
   the schema to core/model, the rest of types.gen.ts gone; home-patch.ts's re-export gone (@galaxia/protocol's).
5. **One layout store.** shadow's Layout, the panes' state (what each pane shows, its view, its size: not its nodes)
   and the page's selection in one zustand store, core/store/layout.ts, its actions the model's rules (model.ts,
   plan.ts, tree.ts are pure); the nodes and frames kept by the frame host by their item's key, never by the store.
6. **React chrome, the frame host.** The top bar, the logo's menu, the tab bar, the task strips, the work area's well
   and its empty box: the App's JSX over the stores, the theme a provider over core/store/theme.ts; every panel's
   frame rendered by one host, keyed, in one stable parent per place, placed by position -- the frames' test as it is.
   index.html then holds `#app` and the snapshot's data alone.
7. **The glue gone.** app/links/ and LayoutPage, and the registry for the compositor's own calls (its modules import
   one another inside its folder, the boundary lint saying so), core/page's helpers barrel, features/page.

**Measured** for each, on two checkouts side by side (main's and the branch's, each its page built, the browser tests'
home), in Chrome: the first draw after a page load (tests/probe/panel_start_speed.py: the tab bar, the Sidebar's rows,
Chat's pane), a screen tab switched and a bar dragged (tests/probe/layout_speed.py: the press to the first frame showing
the other tab's actor in Chat's frame; each move of the bar between two panes to the first frame with the page's own
pane at its new width; the page's own JS heap once settled), and every shipped panel open (tests/probe/busy_app.py
--memory: the renderers' count and footprint).

As built (step 12, phase 1: what nothing reaches, gone): **the compositor's dead parts removed, 1,300 lines**, each
item of the survey's first point: features/page's patch.ts, place.ts, box.ts, panel.ts and the layout's five
`L.panel.connect()`, data.ts's redrawList and its hold after a key in a box the page no longer has, main-view.ts's
renderMain and drawPanes, pane-view.ts's drawingPane, drawingIn, paneBox, paneOf, paneKey (the focus given a pane's box
is its Chat frame's alone: there is no box of the page's); the pane record's and the state's old Chat fields and
select()'s; `PANE`; core/ui's frame.tsx and node.tsx; core/page/code.ts; core/model/items.ts; `usePlatform` (Markdown's
reply blocks read `usePage`'s home); TanStack Query's client and provider and the compositor's unused dependencies
(@tanstack/react-query, @radix-ui/react-dialog, -popover, -radio-group); new-tab.ts's start-place rules of the page's
own start boxes (startPlace, realGroups, ntGroup: where things start is the Launcher's and the Sidebar's to decide,
from the pick the page keeps); layout/gone.ts (the list's discard, the Sidebar's now); the registry's members no
feature called (17 of the layout's, 9 of the shell's 12, the home's seenAt, the apps' named, the contributions'
badges and palette) and what only they reached; core/api/types.ts's names but the 17 the page reads, testing.ts's 26
makers no test uses; dom.ts's, icons.ts's, harness.ts's and home.ts's helpers no module uses; the helpers' barrel
holding what the layout reads of it. Nothing the reader sees changed, nor any request the page makes. **The frames'
test** (e2e/frames-kept.spec.ts) landed with it. Measured (main 239e126a -> phase 1, each its page built, side by side
in Chrome on the browser tests' home, a round of each in turn, medians (p90), ms; the machine shared, its load 6-8):
the first draw after a page load (panel_start_speed.py, 9 rounds; its load without ?sidebar waited for the page's own
list, gone since step 11's switch, and timed out every round: it waits for the Sidebar's rows there now) -- the tab bar
68.6 (73.3) -> 66.7 (70.1), the Sidebar's rows 115.9 (121.6) -> 116.0 (119.9), Chat's pane 209.5 (216) -> 208.4 (212),
a new tab's box 30.6 -> 30.6, the Monitor 18.4 -> 18.4, Settings 65.2 -> 65.3; a screen tab switched to Chat showing
its actor (layout_speed.py, 9 rounds of 6) 14.2 (15.8) -> 13.7 (15.9); a move of the bar between two panes to the frame
with the pane at its new width (9 rounds of 12) 11.6 (17.3) -> 12.5 (15.7), means 11.9 -> 12.7 -- where in its frame a
move lands decides most of it (7-15 ms), the drag's code untouched; the page's JS heap 13.0 -> 12.8 MB; every shipped
panel open (busy_app.py --memory, 3 rounds): 10 renderers either way, 386.7 -> 385.5 MB.

As built (step 12, phase 2, begun: the three routes no test outside Galaxia fakes but through Galaxia's helpers):
**an app's setting, an instance's word and a handler's call on the page's own connection.** The settings panel's
picks that are apps' settings (Notifications' choices, Chat's earlier turns) are kept by `apps.choose` (in place of
POST /api/apps/settings); a panel's pane follows its instance's word -- its name, the agents attached, its close -- by
`apps.watch` (in place of /api/apps/stream on the /api/ws multiplexer), opened once its panel's connection is, again a
second after it ends but once the instance is closed; and what the page hands a panel -- an intent, a link, a notice
clicked, a drop -- goes by `apps.handle` (in place of POST /api/apps/handle), which answers {value} for a drop (whether
the panel took it, waited for as the route waited; the definition's answer "object" now, the kit's, the Node SDK's and
the Python SDK's types generated again), {} else. The routes stay: the harness's, `ag apps`', the tests' own
requests. The /api/ws multiplexer (core/api/stream.ts) carries the page's home alone now, and window.agPage's
`stream`. The browser tests that waited on those requests wait on the calls (notices.spec's `heed`: apps.choose
answered; layout-move.spec's reload: the Notepad's apps.watch open), and Galaxia's shipped fakePanelSocket takes a
made-up panel's handler calls on the page's own connection, passing every other through. Left of phase 2, each with
Galaxia's shipped helpers and the app repositories' tests moved with it: `apps.open` (links.spec fakes POST
/api/apps/open; so do galaxia-files' e2e/files-home.ts and galaxia-latex's e2e/latex-home.ts) and the apps found and a
group's instances (`apps.list`: four spec files and galaxia-browser's e2e/browser-home.ts fake /api/apps?gatherer=).
Both fake the page's own connection where they faked a route, and two routes of one WebSocket do not compose (each
helper's own routeWebSocket): first, one router of it in the shipped helpers, as panel-as.ts's panelRouted is a panel's
(calls taken, answered, items changed), which fakePanelSocket, a fake of the opens and of a group's apps, and the
compositor's own galaxiaRouted all add to. Measured (main 239e126a -> phase 2's head, as phase 1's; two runs of the first draw, 9 and 15 rounds, the
machine's load 3-8): the tab bar 71.7 -> 69.8 and 68.6 -> 68.2 ms, the Sidebar's rows 116.0 -> 112.8 and 116.3 ->
113.4, Chat's pane 205 -> 209 and 203 -> 209 (a load as the page is) and 189 -> 203 and 190 -> 204 (the second load,
?sidebar) -- each load's Chat drawn in one frame or the next (~187 or ~207 ms, so a median of 9 or 15 is either: of
the three runs since main, 19 of 33 base rounds and 14 of 33 branch rounds in the earlier frame; its frame made 81 ->
82 and connected 137.7 -> 137.0 and 138 -> 136, nothing of its way changed), a new tab's box 30.8 -> 31.3 and 31.0 ->
31.1, the Monitor 30.7 -> 29.5 and 19.2 -> 31.9 (one frame or the next again: 18 of 33 base rounds and 17 of 33 in the
earlier), Settings 57.0 -> 50.8 and 54.1 -> 50.5; a screen tab switched 14.0 (15.6) -> 14.7 (15.9); a bar's move 14.0
(16.2) -> 14.0 (16.4); the page's JS heap 13.0 -> 12.8 MB; every shipped panel open 385.3 -> 385.8 MB, 10 renderers.
The desktop app's e2e as main's on this machine: its two specs of a page's keys in front (browser.spec's 701 and 803)
fail on main's checkout too while the user's own Galaxia app runs beside it.

As built (step 12, phase 2, finished): **the apps found, a group's apps and an open on the page's own connection.**
The apps found and a group's open instances, the agents attached to each and its tasks are read by `apps.list`
(features/apps/found.ts, the host's refresh: in place of GET /api/apps and /api/apps?gatherer=), and an instance opened
by `apps.open` (in place of POST /api/apps/open; a folder, a channel, `reuse` sent only where given). The routes stay
(the harness's, the tests' own requests, other clients). **One route of the page's connection for a test**, shipped:
application_layer/testing/e2e/connection.ts's `pageRouted` -- calls taken (answered, refused, held, passed on later or
with arguments of their own), streams' items changed on their way, answers changed on their way back -- which Galaxia's
`test` sets before each test runs (a helper called once the page is open takes the connection it has), and which
`fakePanelSocket`, `opensAs` (the page's opens) and `appsListedAs` (its lists of the apps) add to; the compositor's
galaxiaRouted routes the agent panes' connections (Chat's) through the same takers. The browser tests that faked or
held those requests take the calls (links.spec, list-calls.ts, apps.spec, layout-tabs, layout-min, layout-move,
sidebar-start, groups-task-apps); the app repositories' (galaxia-files' and galaxia-latex's openFile, galaxia-browser's
browserActors) through the shipped helpers where the Galaxia installed has them, their old routes otherwise. Measured
(origin/main 29186e73, the Chat scroll fix in it, -> phase 2 merged with it, side by side, 9 rounds, medians (p90), ms):
the tab bar 69.5 (72.2) -> 69.4 (71.5), the Sidebar's rows 111.2 (124.1) -> 110.9 (119.6) and, ?sidebar, 121.9 ->
114.5, Chat's pane 208.4 -> 206.5 (?sidebar 186.2 -> 205.2: one frame or the next, as phase 2's first part measured --
base 6 of 9 rounds in the earlier frame, the branch 4 of 9), a new tab's box 31.1 -> 31.4, Settings 65.4 -> 65.0, the
Monitor 18.5 -> 31.7 (one frame or the next again: 16-19 or 31-33 ms, 6 of 9 base rounds in the earlier, 4 of 9 of
the branch's); every shipped panel open 387.4 -> 388.5 MB, 10 renderers.

As built (step 12, phase 3): **the home followed on the page's own connection.** The page follows its home as every
first party panel does -- @galaxia/kit/home's followHome of `home.watch` (features/page/stream.ts) -- in place of GET
/api/home and /api/stream?agent=0 on the /api/ws multiplexer, and reads it now, where it can't wait for the follow (a
task or an actor made a moment ago, a change of groups followed, a reader's pick while paused), by `home.read`. Each
home is handed to the page as a copy of its own (core/store/home.ts's HomeCopies: the page changes what it takes; what
no change reached, the same object as before), the follow's first drawn whole as the page's first read was (data.ts's
firstHome: what the page kept restored, the first actor shown, the tab as it was left); Pause stops the follow and
Resume follows anew; "Reconnecting…" is said once the page's connection goes. The multiplexer (core/api/stream.ts, its
EventSource fallback) and window.agPage.stream are gone; the routes stay (the platform's other clients, the Python
tests, the tests' own reads). The page now reads no route of its own for its home or its apps (page-reads.spec).
Settings opens at an agent's install request once the apps are known: the home can come before them now.
**Asked as the page's script starts, not from its head** -- the plan's premise, that asking it from index.html's head
(as the Sidebar asks its own) would make the first draw no slower, did not hold measured: asked from the head (its
connection opened, hello sent, home.watch as id -1, what came held for the script to adopt), the server reads the home
while it still serves the page's script, and the tab bar came later. Side by side (origin/main 29186e73; A asked from
the head; B the head's connection and hello alone; D none from the head; 9 rounds, medians, ms): the tab bar 70.0 /
72.7 / 69.0 / 68.5, a new tab's bar 72.7 / 75.8 / 73.4 / 72.8, the Sidebar's rows 114.4 / 113.1 / 117.3 / 111.9 and,
?sidebar, 117.3 / 119.9 / 119.0 / 113.9, Chat's pane 205.9 / 204.1 / 208.8 / 208.4 (one frame or the next) -- D built.
**The tests**: Galaxia's shipped helpers fake the page's home on its connection -- connection.ts's pageHome /
pageHomeAs: home.watch's homes and home.read's answers passed through a test's changes (a change of the platform's to
one made into the home held, by @galaxia/protocol's applyHomePatch where a test has it, else the platform's home now
sent whole in its place), held still from its first where a test says so (each watch's first home alone, as a load
reads it) -- in place of routing /api/home and aborting /api/stream; streamsAsRequests is gone, streamHome waits for
the page's first home.watch item. The compositor's homeAs, homeRouted and homeStill sit on it (22 spec files moved,
the idiom "streamsAsRequests + /api/stream aborted" now homeStill). The app repositories' tests (galaxia-browser's
browserActors, galaxia-latex's claudeRuns, galaxia-notes' three) fake it through pageHomeAs where the Galaxia
installed has it, on the old routes otherwise.
As built, measured again (base 29186e73 -> phase 3, the machine loaded by another worker's three engines, load
22-30, so each of 9 rounds' numbers spread wide): a screen tab switched 31.5 (32.1) -> 31.4 (32.3), a bar's move 12.9
-> 12.8, the page's JS heap 12.7 -> 13.0 MB (12.8 -> 12.7 in a quieter run of 4 rounds), every shipped panel open
396.7 -> 392.0 MB, 10 renderers; the first draw, loaded, the tab bar 80.7 -> 86.1 and a new tab's 81.1 -> 76.8, the
Sidebar's rows 145.4 -> 142.5, Chat's pane 273 -> 270 (base 71-109, phase 3 74-102: the quiet run above is the one
that tells them apart). The desktop app's e2e passed whole (browser.spec's 701 and 803 among them, the user's app not
in front this time).

As built (step 12, phase 4): **core/api gone.** The page's connection and its fake are core/galaxia/ (galaxia.ts,
testing.ts); the types the page reads of the server's schema core/model/types.ts, over core/model/schema.gen.ts -- the
schemas those name and what they refer to, alone (1,005 lines; types.gen.ts had the whole schema, 4,691), which
scripts/gen-types.mjs prunes for the page (PAGE_READS) and writes whole for Chat's panel and the Sidebar as before, CI
checking all three; home-patch.ts's re-export gone (the page and its tests import @galaxia/protocol's), its test on the
server's cases moved to the protocol package with the cases (frontend/packages/protocol/src/home-patch.test.ts and
fixtures/, which tests/test_sync_patch.py writes); client.ts, which nothing called after phase 3, gone. Nothing the
page does changed: its built script is the same size to the byte (851,519) as main's. Measured all the same (main
660c51fc -> phase 4, the machine loaded by others, load 13-32): the tab bar 79.1 -> 72.2, a new tab's 72.2 -> 72.7,
the Sidebar's rows 132.5 -> 125.4 (?sidebar 115.4 -> 115.9), Chat's pane 214 -> 212.6 (?sidebar 191.6 -> 209.4, one
frame or the next), a new tab's box 31.1 -> 30.0; every shipped panel open 386.7 -> 391.4 MB (the same script, the
load's); a screen tab switched 15.3 -> 15.8, a bar's move 13.8 -> 13.5, the heap 12.7 either way (the probe's first
round alone: its second timed out on main's side waiting for the pane beside to be shown -- twice so far, once on
phase 3's side, each in a run of two or three sides under load; none in 12 rounds of one side, 8 of them loaded).

As built (step 12, phase 5): **one layout store.** core/store/layout.ts is one zustand store of what the page lays out,
in place of shadow.ts's LayoutStore, the page store's selection and the layout modules' own state: the layout value
(the model's: changed by its rules alone, `update`; kept in this browser under one key, `persist`; read by its tasks'
keys as they are now, `now`), the page's selection, its own pane's view and width, the apps' panels open (shown or held,
the tab each is kept for), the tabs whose panels are kept, the instances known, the turns a pane's Chat saw opened, the
panes' heads' height, the panes kept opened again, the list's shape and whether it is hidden. The panes beside are the
layout's own entries -- each with an id of this page's (not kept in this browser), its view and width written there,
not copied back from a record -- and a plan wanting a pane gives it the id it had. The home, paused and the follow are
core/store/home.ts's `useHome`; the page's `state` reads both stores. **Nodes and frames are the frame host's,**
core/page/frames.ts: each panel's record -- the page's own pane's, each pane beside it by its id, each app's panel by
its key (its instance's id and a count: the same instance shown anew in another group is another record) -- its actor,
view, width, held and kept read and set through the store. The model -- model.ts, its panes' rules (layout-panes.ts),
tree.ts -- is core/model/'s now, pure as before, so the store in core applies its rules. Nothing the reader sees changed.
**Three things found along the way, fixed with it** (DESIGN's asks of 2026-11-28): (1) *a panel shown again was shown a
frame before it was placed* -- the page's own pane laid away while another tab showed, an app's panel held for a tab --
its spot cleared while it was out of sight, so the placing's own first read of the box laid its frame (a process of its
own) out at an <iframe>'s own size, 0x150 or 300x150, before its place's; now it stays out of sight (`.lay-away`) till
place.ts has put it at its place and shows it (e2e/panes-shown-placed.spec.ts, a Chat frame's and a Notepad's sizes
noted: both failed on main). (2) *A pane beside is held for its tab* as an app's panel is: no longer wanted in the tab
shown while a tab not shown holds its task, it is held out of sight (`.lay-held`), its Chat's frame as it is, and shown
again as it was when that tab is (the plan given its id); the KEPT_TABS tabs left latest keep theirs, a pane whose task
no tab holds any longer closed (sweepHeldPanes) -- so a pane beside's conversation is where the reader left it
(chat-place.spec's two "a pane beside" tests), and its frame never moves (frames-kept.spec as it was). (3) *The probe's
pane beside that did not show* (layout_speed.py's timeouts) was the probe's: its click on the second actor's row, made
as the Sidebar's rows first show (~180 ms into the load), came before the Sidebar's frame took input -- the page's own
<iframe> element got it (2 of ~130 rounds of a repro on main, its clicks recorded in every frame) -- so the page stayed
on the actor it opened on and the cmd-click on that one only focused it; each click is made again now if it was not
taken. No cmd-click failed. Measured (origin/main b9a0728a -> phase 5's head, side by side in Chrome, the machine's
load 4-30 falling, medians (p90), ms): the first draw in three runs (9, 9 and 15 rounds) -- the tab bar 71.1 -> 70.7,
68.5 -> 69.8, 69.9 -> 71.1; the Sidebar's rows 116.7 -> 118.1, 115.5 -> 118.0, 117.6 -> 117.0 (?sidebar 114.8 ->
116.4, 116.5 -> 116.0, 117.4 -> 117.1); Chat's pane 211.7 -> 209.2, 211.2 -> 208.8, 212.0 -> 209.8 (?sidebar 210.2 ->
191.1, one frame or the next; 209.2 -> 210.0, 209.5 -> 205.6); a new tab's box 30.9 -> 30.6, 31.4 -> 31.4, 31.4 ->
31.4; the Monitor 32.3 -> 32.8, 32.6 -> 32.7, 32.6 -> 32.8; Settings 53.8 -> 54.3, 51.0 -> 52.6, 52.4 -> 52.7 (the
other first party panels' frames made after the first draw, 153-162 ms, moved -3 to +7 ms run to run, either way);
a screen tab switched (9 and 12 rounds of 6) 15.5 (17.0) -> 15.5 (16.6) and 15.4 (16.4) -> 15.5 (16.9); a bar's move
(of 12) 14.0 (16.5) -> 14.5 (17.3) and 14.1 (16.1) -> 14.0 (16.3) -- one frame or the next again, 10-16 ms for most,
under 10 or over 16 for a sixth to a quarter either way; the page's JS heap 12.7 -> 12.7 and 13.1 -> 12.1 MB; every
shipped panel open (3 rounds) 386.8 -> 387.3 MB, 10 renderers.

As built (step 12, phase 7, landed before phase 6: the glue reached nothing of the chrome): **the glue gone.** The
layout's `L` (features/layout/link.ts's LayoutPage: whole module namespaces handed down by app/links/layout.ts, typed
apart from them) is gone with app/links/: the layout imports what it reads -- the apps' host, links and native pages,
an app's own agent, Settings' opener, core/page's dom, icons, harness and avatar modules -- where it is, so every
reference is one a tool follows; link.ts is common.ts, what the layout's modules share (the page's state, the frame
host's records, snap, maxPanes, an app's panel made). **The registry for the compositor's own calls gone**: what one
feature asks of another went through core/features/ (a part each, typed there, filled by its provide.ts as the page
started); each feature exports its part now (features/layout/provide.ts's `layout` and `home`, shell.ts's `shell`, the
apps', the notifications', the contributions'), each a late call of its own modules, imported where called -- the unit
tests that stood in for a part mock its module. core/features/ keeps the shapes the features share and the page's
`galaxia` (the page's connection, filled as it starts). **The boundary lint**: the compositor's own modules
(src/features/) are one element, which imports one another; core/ still imports none of them. core/page/helpers.ts
(the barrel the layout read the page's helpers through) gone; **features/page gone**: what was left of the old page's
own drawing -- the home read and the page drawn from it, its look, its start, its home followed, a pane's view and
record, the shell's part, its stylesheet -- is the layout's (features/layout/page-*.ts, main-view.ts, pane-view.ts,
shell.ts, page.css). **The styles' order** no longer rests on which module loads first (the modules import one
another now): src/styles.ts imports every stylesheet of the page in the order they cascade, first; the built
stylesheet is the same, byte for byte (index-CDhEBALu.css either way). Measured (origin/main e71790f6 -> phase 5 and 7's head, side by side, 9 rounds, the machine's load 3-7, medians
(p90), ms): the tab bar 70.0 (73.6) -> 68.7 (72.8), the Sidebar's rows 116.3 -> 112.8 (?sidebar 113.1 -> 113.5), Chat's
pane 211.2 -> 206.7 (?sidebar 209.7 -> 202.8), a new tab's box 30.9 -> 31.4, the Monitor 32.6 -> 32.5, Settings 56.4 ->
51.3; a screen tab switched 15.3 (16.4) -> 15.2 (16.8); a bar's move 13.8 (16.3) -> 13.8 (16.2); the page's JS heap
12.7 -> 12.7 MB; every shipped panel open 388.7 -> 388.6 MB, 10 renderers.

As built (step 12, phase 6, first part): **the page's own parts drawn by its build, from the App's components; the
logo's menu the App's.** The user's rule (2026-11-29): phase 6 lands only with no regression of the first draw. Drawn by
the App as the page starts (the part begun, not landed: src/app/Chrome.tsx rendering what index.html held), the page's
own parts came from its script, not the parser before it -- the tab bar a millisecond later, nothing shown before the
script had run (the first contentful paint ~80 ms, ~28 on main). Now the page's build draws them into index.html where
it says <!--CHROME--> (vite.config.ts's chromeInHtml: src/app/server.tsx renders src/app/Chrome.tsx in Node, at each
build and as `vite` serves the page), the parser draws them as it drew index.html's own markup, and the App draws what
changes into them, the nodes kept as the parser drew them -- **adopted, not hydrated**: src/app/Live.tsx sets the logo's
title (the page's state said) and whether its menu is open, "No model set" by it, and draws the logo's menu
(src/app/About.tsx) into the top bar's .about-wrap once first opened, then shown or hidden. The menu is drawn over its
store (core/store/chrome.ts) -- open, the page's state said, the picks pressed, Pause or Resume, which rows show (Settings'
not in a snapshot, Manage groups' on one database), the home and the hook servers -- and each button does what the
module whose it is sets in the store as the page starts (`acts`: page-look's earlier turns and ×, page-start's Pause,
manage.ts's Manage groups -- Groups kept warm while its row shows, from the store -- settings-app's Open Settings and
Manage apps, notify's choices); the computer's leave (notify/Leave.tsx) is drawn in it, no mount of its own. index.html
holds <!--CHROME-->, the React root's own box (#app, hidden) and the snapshot's data. **The build and the components
never part**: the markup is rendered from them at each build; each part the App draws into is found by what that markup
gives it (Chrome.tsx's chromePart), one missing an error of the page's, which every browser test fails on; and
src/app/server.test.tsx holds every part the page's modules find by id. Three browser tests that read the page's state in
the closed menu read it on the logo's title. **Measured the options first** (src/main.tsx's root drawn, and the page's
start, timed by marks in each build; origin/main 3d864ae7 = "main"; 21 and 31 rounds of a load, Chrome, medians, ms; the
machine's load 5-25): the App drawing it all (the part begun) -- its root's first draw 4.9 (main's root, drawing nothing
yet, 2.1), the start after it 12.8 (main 10.3: the page's first style and layout of the parts made by script), the tab
bar 70.6 (main 69.6); **hydrated** (renderToString in the build, hydrateRoot over it; at once, in flushSync) -- the root
3.7-4.2, the start 9.4-10.2, the tab bar 71.5 / 88.5 / 89.7 (main 69.6 / 91.2 / 87.8): hydration's own code, run for the
first time in each load, costs ~1.6 ms more than the root alone whatever the parts' count (the menu kept out of it saved
0.3 ms), more than it gives back; hydrated later (concurrently) -- 71.8: the start waits for it; **adopted** (this) --
the root 2.5-2.7, the start 8.5-8.6 (no menu drawn or wired at the start), the tab bar 69.2 / 87.0 / 67.9 (main 70.3 /
87.8 / 69.1), the first paint as main's (28-48 ms, by the load). Measured as landed (origin/main 3d864ae7 -> this, side
by side in Chrome, two runs of 15 rounds, the machine's load 6-11, medians (p90), ms; pooled over both): the tab bar
68.6 (73.8) -> 70.1 (74.0) and 70.9 (73.1) -> 70.0 (77.6), pooled 70.2 -> 70.1; a new tab's bar 72.1 -> 71.7 and 71.4 ->
70.0, pooled 72.0 -> 71.2; the Sidebar's rows 117.5 -> 117.7 and 118.4 -> 116.6 (?sidebar 117.5 -> 115.7 and 117.2 ->
118.6); Chat's pane 209.8 -> 212.3 and 196.4 -> 213.8 (?sidebar 210.1 -> 210.6 and 208.1 -> 211.2) -- one frame or the
next (~187 or ~210 ms): main 11 of 30 rounds in the earlier frame, this 5 of 30 (?sidebar 9 and 8 of 30); its frame made
81 -> 83 pooled -- one task or the next too (~78 or ~88 ms: main 23 of 30 in the earlier, this 15 of 30), its home taken
and its frame made a millisecond sooner by the marks (31 rounds, load 4: the first home 81.3 -> 80.7, Chat's frame 78.2
-> 77.0); a new tab's box 31.0 -> 30.9, 31.3 -> 31.3; the Monitor 32.9 -> 31.2, 32.7 -> 32.7; Settings 52.1 -> 64.3,
51.6 -> 52.5 (one frame or the next); a screen tab switched (9 rounds of 6) 15.4 (16.7) -> 15.1 (16.3); a bar's move (of
12) 13.9 (16.5) -> 13.8 (17.1); the page's JS heap 12.7 -> 12.7 MB; every shipped panel open (3 rounds) 395.2 -> 387.8 MB,
10 renderers.

As built (step 12, phase 6, second part): **the tab bar, a task's strip, the cards, a panel's own parts and the palette
in React; the work area's and the list's own parts drawn by the build.** Each is drawn by React into the place the
hand-built code keeps for it -- a mount of the page's one root (core/ui/mounts.tsx), drawn at once (flushSync: what reads
it next reads it drawn) -- over a store of its own, what a press, a drag or a key on it does left to the module whose
it is:
- features/layout/TabBar.tsx, the screen tabs' bar (in the top bar's #tab-slot; a test's bare page, the work area): each
  tab its map of its panels (TabMap), its name (typed in place once double-clicked), its ×; the "New tab" a task dragged
  over the bar may go to; "+". tabs.ts's Tabs keeps what the bar does (its `acts`) and sets the bar's store (BarState) as
  it draws; bar-drag.ts marks what a drag shows there and slides the tabs drawn as before (React draws no tab's
  transform). Each tab drawn by its id: the same element as the bar is drawn again (tab-naming.ts and tab-map.ts's DOM
  drawing gone).
- features/layout/TaskStrip.tsx, a task's strip, in the strip work.ts places (its grip, faces, name and what is in it,
  its tabs as a switch, "+", ×); cards.ts's Cards, each block's frame, by its block.
- features/apps/PanelParts.tsx, an app's panel's own parts after its frame -- its "⋯", minimize button, ×, and,
  minimized, its one-line bar -- over the pane's store (host.ts's AppPane); drawn after the frame, which never moves.
- heads.ts's drawWho: whose a pane's head says it is (its face and name), drawn by React in the head's who.
- features/contributions/PaletteBox.tsx, the command palette (palette.ts opens and closes it).
- app/Chrome.tsx (drawn into index.html by the build): the work area's own parts (its well, the strips' box, the cards'
  box, a tab's showing nothing: each hidden till the work area is placed, as before), the folded rail's grip and the
  hidden list's edge; work.ts (cards.ts's workPart) and side.ts find them there.
Drawn by React, the first draw came half a millisecond later at first (the start timed by marks 10.2 ms, 8.5 in the
first part; the tab bar 69.8, main 69.1, 31 rounds): the tab bar mounted empty, then drawn, and the Sidebar's panel's
parts drawn at once though its slot shows none of them; now the bar is mounted with its first draw, a side's or a
corner's panel's parts drawn with the page's next draw (the start 9.8, the tab bar 69.3, main 69.5). Measured (origin/main
21140369 -> this, side by side in Chrome, two runs of 15 rounds, the machine's load 3.7-5, medians (p90), ms; pooled
over both): the tab bar 69.1 (72.0) -> 68.4 (71.9) and 67.8 (72.2) -> 68.8 (70.9), pooled 69.0 -> 68.8 (means 69.6 ->
68.9); a new tab's bar 73.1 -> 72.6 and 73.0 -> 73.0, pooled 73.1 -> 73.0; the Sidebar's rows 117.5 -> 114.5 and 114.7
-> 114.1 (?sidebar 114.4 -> 114.7 and 114.9 -> 114.3); Chat's pane 210.5 -> 208.4 and 210.3 -> 209.1 (?sidebar 209.4 ->
204.7 and 211.5 -> 195.2) -- one frame or the next (~187 or ~210 ms): main 4 of 30 rounds in the earlier frame, this 10
of 30 (?sidebar 12 and 16 of 30); its frame made 81.5 -> 81.7 pooled; a new tab's box 30.9 -> 31.7 and 30.8 -> 30.8;
the Monitor 18.6 -> 19.6 and 19.5 -> 31.2 (one frame or the next: 20 of 30 rounds in the earlier, 17 of 30); Settings
66.3 -> 67.3 and 66.6 -> 65.0. A bar's move came a frame later more often while React drew the cards at each placing
(11.6 -> 13.1 and 11.2 -> 12.9 ms; under 10 ms 46 -> 27 and 44 -> 26 of 108 moves): React draws a block's card as the
blocks framed change, its place set on it at each placing as before; measured then (9 rounds, load 2.6-5.5): a screen tab
switched 13.9 (15.2) -> 14.2 (15.9) and 14.5 (16.1) -> 14.0 (15.9); a bar's move 10.9 (17.2) -> 11.3 (17.6) and 12.2
(17.5) -> 10.8 (16.2) (under 10 ms 45 -> 48 and 41 -> 48 of 108); the page's JS heap 12.8 -> 13.2 and 12.2 -> 13.0 MB
(performance.memory, as the probe reads it; after a garbage collection 5.44 -> 5.72 MB, 5.96 -> 6.25 after three new
tabs and back: the components' own, nothing kept as it goes); every shipped panel open (3 rounds) 388.3 -> 389.4 MB, 10
renderers.
**Left of phase 6**: the keyed frame host -- every panel's frame rendered by one host, keyed, in one stable parent per
place: core/page/frames.ts's records still stand for it, each pane's and panel's box and frame made by hand
(pane.ts's newPane, apps/host.ts's AppPane), put in its place by render.ts and slots.ts and placed by place.ts (the
frames' test, frames-kept.spec, as it is). A note for it: React moves a keyed child it reorders (insertBefore), and an
<iframe> moved loads again -- each place's frames kept in the order they were made, placed by position, never
reordered. Also by hand still: the panes' bars (place.ts's .lay-bar), a drag's label and a move's cover (move.ts,
moves.ts), the popups' frames (popups.ts).

As built (step 12, beside phase 6): **the Sidebar keeps what a press is on; Groups takes no keys out of sight.** Two
causes of WebKit's rail-move.spec:18 (no folders shown for a drag; it waited 500 ms after the drop before for them), each
its own fix, the wait gone:
(1) *A home taken between a press on the list and the drag it starts* drew the list anew under the press: a tile whose
folder the home changed is drawn under its new folder -- a new element -- and the press, on the one gone, started no
drag (carry.ts fired its dragstart on a detached tile) or lost its click. apps/sidebar/panel's list/pressed.ts: what
comes to the list from elsewhere while a primary press is down -- a home, what the page shows, the apps found, their
contributions -- waits for the press to be over: released (a moment after, once its click has gone where it was
pressed), or become a drag (carry.ts, once its dragstart has gone to what was pressed); the latest of each kind, in
turn; released unheard, over at the next move with no button down, or 3 s on at most. A test hands the Sidebar a home
moving the pressed actor to another folder between its press and its drag (sidebarAs' again()): it failed before in all
three engines, the drag never started.
(2) *Manage groups took the keys as the home changed*, the cause of most of the flake: Groups' panel draws it as it
starts, out of sight, a modal Radix dialog, open; Radix's focus trap focuses the dialog when what was focused in it is
gone, and with nothing focused in a frame out of sight every change of the home that took a row out (a folder gone, an
actor moved) focused it -- in WebKit a frame's focus() takes the keys from whichever frame has them, and the kit ends a
press it follows as its frame's window loses the keys: the Sidebar's drag given up (10 of 20 runs in WebKit, the
Sidebar's own hold or not, a log of each frame's focus showing Groups' dialog focused at the drop's home), a box typed in
elsewhere left without its keys. apps/groups' Manage.tsx: the dialog open to Radix -- its trap -- only while Groups'
frame has the keys (the page gives them as it shows the overlay), kept drawn meanwhile (forceMount). groups-app.spec:
the keys in the Sidebar's frame kept as a row of Manage groups is made and taken out -- failed before in WebKit
(Chromium and Firefox keep a frame out of sight from taking them). rail-move.spec:18 30 of 30 in WebKit since.

As built (step 12, phase 6, the end): **the keyed frame host built in React and measured -- not landed: the frames stay
made by hand, kept where they are made; no frame's element moved, a test of it; a drag's label in React.** (Landed
since, its cost taken by the user on 2026-12-02: "As built (step 12, phase 6, landed)", below.)
- *The frame host, built* (branch frame-host, 6fccc336, not merged): core/ui/FrameHost.tsx -- `hold(place, element)` and
  its `release` -- draws every panel's frame and the element it is drawn in (an app's panel, each pane's Chat, a pane
  beside, a slot's app, Settings, a popup's page, the snapshot's Sidebar) by a portal of the page's root into its
  place (the apps' row, the panes' box, a pane, a slot's box, the box for a tab showing nothing; at the page's own level
  the root's own box), keyed, in the order made, never reordered; what each element is said once, as it is made, and
  never drawn again (its owner's classes, hidden and place stay); a panel's own parts in its element; the bars, a
  move's cover and a drag's label in React too. Every frame test green with it (Chromium's e2e 334 of 334).
- *Why it is not landed*, measured (origin/main bb59ce69 -> the branch, side by side in Chrome): (1) **the first draw**
  -- the Sidebar's frame, made as the page starts, before the tab bar, costs a millisecond more made by React (the
  start's marks, 21 rounds: placeSideAtStart 1.8 -> 3.0 ms, the start 9.9 -> 11.0; the tab bar's medians 70.3 -> 71.3
  and 72.4 -> 74.9 ms in two runs of 15): React's portal into the list's column -- React listens on each portal's
  container, ~150 listeners added as it is made -- and React's first making of an iframe, where main makes it with two
  calls of the DOM; (2) **the page's JS heap after a forced garbage collection**, 0.04-0.05 MB more (5.71 -> 5.76 MB,
  three runs of 5-9 rounds; main against itself 0.00): React's own code run at load for the seven frames made then
  (~20 KB more compiled code in a heap snapshot), their fibers and props. Cutting the elements React listens on to
  main's eleven (a panel's parts drawn in its element, no longer a mount there of their own; what goes at the page's
  own level in the root's own box, not a portal to the body: 18 -> 11) took the heap from +0.08 to +0.04 MB; the rest
  is what React costs for any frame it makes. The tab switch (14.6 -> 14.8 ms), a bar's move (13.7 -> 13.8) and every
  panel open (393.0 -> 388.9 MB, 10 renderers) as main's. So each frame and its box is still made by hand (pane.ts's
  newPane, host.ts's AppPane, popups.ts, snapshot-side.ts) and put in its place by render.ts, app-panels.ts,
  chat-frames.ts, slots.ts and settings-page.ts, core/page/frames.ts's records standing for the host; the branch is
  there to land should the reader take those costs.
- *The bars, a move's cover*: drawn by React, each is in a portal's container -- the bars' box, the work area -- that
  React then listens on for every event in it, a drag's every pointer move among them; the bars measured so (three runs
  of 9 rounds, 324 moves a side: medians 13.5 -> 13.7 ms, means 13.8 either way, under 10 ms 52 -> 46) -- within the
  runs' spread (main's own 13 to 20 under 10 ms a run), but no faster -- so both stay made by hand (place.ts, move.ts).
  **A drag's label** (drag.ts) is React's: a mount drawn as a panel's drag starts, gone as it ends, moved by hand as
  before, in the root's own box (index.html's #app: display contents, no longer hidden), where React listens already.
- *Kept where they are made*: a pane beside held for its tab and shown again (render.ts's backPane) was put back among
  the panes by insertBefore when its place among them changed -- its element moved, its Chat's frame loaded again --
  and a pane opened beside, and an app's panel shown anew for another group (swapAppPane), were put in their place
  among the others. Each is made after the others now and kept there; CSS's `order`, set with each one's width, puts
  them in the page's order where its stylesheet lays them out (a phone's width); placed, each is at its spot as before.
- *The test*: e2e/frames-never-moved.spec.ts -- a MutationObserver of the page sees each frame and each panel's element
  taken out and put back, the parents it is put in, and a frame made again in a panel that lives on, through a pane
  opened beside, held for a new tab, shown again and closed by its ×, and through screen tabs, a task's tabs, a chat
  minimized, a bar dragged, a panel moved by its menu, a new tab, Settings and the Monitor; a third test moves a
  panel and makes its frame again to show it sees both. Broken on purpose (the held pane put back by hand) it fails --
  Chat's frame and panel "taken out and put back" -- where frames-kept.spec, which opens no pane beside, passes.
- *Measured as landed* (side by side in Chrome, medians (p90), ms): the first draw against origin/main faf1d97e, two
  runs of 15 pooled (the machine's load 4-8) -- the tab bar 69.5 (76.3) -> 69.7 (79.1), a new tab's bar 73.6 -> 73.4,
  the Sidebar's rows 115.6 -> 118.7 (?sidebar 117.8 -> 116.9; a third run with main twice: 122.7 and 119.9, the
  branch 121.3 -- main against itself as far apart), Chat's pane 211.7 -> 210.8 (?sidebar 196.9 -> 199.4, one frame or
  the next: 16 and 15 of 30 rounds in the earlier), a new tab's box 31.9 -> 31.2, the Monitor 31.2 -> 31.7 (13 and 11
  of 30 in the earlier frame), Settings 65.7 -> 67.7 (12 and 8 of 30); the page's JS heap after a forced GC 5.71 ->
  5.72 MB, after three new tabs and back 6.25 -> 6.25; against bb59ce69 (9 rounds, the machine loaded by others, load
  12-20): a screen tab switched 14.6 (16.4) -> 14.8 (16.9), a bar's move 13.5 (15.9) -> 13.0 (16.2), under 10 ms 35 ->
  36 of 108; every shipped panel open 394.7 -> 390.5 MB, 10 renderers.

As built (step 12, phase 6, landed: the frame host, its cost taken): **every panel's frame made by the keyed frame host;
what it replaced gone. Phase 6 is finished, and with it step 12.** The user's decision of 2026-12-02: the frame host's
measured cost -- the first draw about a millisecond later, about 0.04 MB more JS heap after a garbage collection -- is
taken, for this change alone, in place of phase 6's rule that nothing gets slower; a screen tab switched, a bar moved
and every panel open no slower than main. Landed on main after step 21's release, in two commits:
- *The host*: the branch's three commits (frame-host, above) brought onto main as one, main's newer behaviour kept where
  the two differ -- a pane beside and an app's panel kept where they are made, put in the page's order by CSS's `order`
  (landed already); the drag's label, a mount in the root's own box on main, the host's now at the page's own level.
  Every panel's element and frame is made by core/ui/FrameHost.tsx's `hold`, in its place, and let go of by its
  `release`: pane.ts's newPane, host.ts's AppPane (its own parts, PanelParts, drawn in its element), popups.ts's and
  snapshot-side.ts's popups and the snapshot's Sidebar; render.ts, app-panels.ts, chat-frames.ts, slots.ts and
  settings-page.ts no longer put one in place or take it out. The bars between the panels, a move's cover and a drag's
  label are React's. Two things differ from the branch: a side's or a corner's panel's parts (which their slot never
  shows) are drawn a task after the panel is made, from a timer, not by a state set in an effect, which main's lint
  now refuses (react-hooks/set-state-in-effect); and the host has unit tests of its own (FrameHost.test.tsx: an
  element made in its place at once, its nodes given to its owner as `hold` returns; each place's kept in the order
  made, one let go of taken out and none of the others moved; never drawn again, what its owner sets on it kept).
- *The removal*: the slots' boxes made by hand -- the overlay's and the corner's (Monitor, Groups, Notifications) made
  by the host at the page's own level, their ids, classes and attributes as before; the new tab's the work area's box
  for a tab showing nothing, which its panel was put in already, not a box of its own made for nothing -- so every
  place a frame is kept in is the page's build's or the host's. And the mounts' sweep of nodes dropped off the page
  without a word (mounts.tsx's OffPage: a kind's mounts off the page let go of a moment after each draw, but the
  newest), which only a pane's head's face and name used: a pane beside is let go of at one moment now, and what React
  drew in its head with it (heads.ts's whoGone). Still made by hand, none of them a frame or a panel's box: a task's
  strip's box (TaskStrip.tsx draws in it), the work area's notes ("Nothing open in this tab", a new tab's "Or click a
  task", a pane's note for a moment), the menus' box (Pops.tsx's .pops), a move menu's anchor, a contribution's word
  (said.ts).
- *Measured* (origin/main 849d6e54 -> this, side by side in Chrome, as the branch was; the machine loaded by other
  work, load 8-18; medians (p90), ms): the start's marks, three runs of 21 rounds pooled -- placeSideAtStart 1.9 -> 3.0
  (each run 1.9 -> 3.0 or 3.1), the start 10.9 -> 11.4, the tab bar's first draw 81.3 (110.4) -> 82.9 (113.7) (means
  90.4 -> 88.5; the runs +3.1, -0.5 and +3.7, most of it before the page's script runs: its first mark 66.6 -> 67.9;
  from it to the tab bar 14.5 -> 14.9); the page's JS heap after a forced garbage collection 5.72 -> 5.77 MB in two
  runs of 9, after three new tabs and back 6.25 -> 6.29; a screen tab switched (three runs of 9 rounds of 6) 15.1
  (16.2) -> 15.0 (16.1); a bar's move (324 a side) 13.7 (17.9) -> 13.6 (16.6), means 14.6 -> 14.2, under 10 ms 42 ->
  32 (main's own runs 10 to 18 each); every shipped panel open (three runs of 3) 394.5 -> 394.4 MB, 10 renderers. As
  the branch measured it: placeSideAtStart +1.2, the start +1.1, the tab bar +1.0 and +2.5, the heap +0.04-0.05.
- *Checked* as CI runs them, in Docker (Playwright's v1.64.1-noble image with fonts-dejavu-core, 4 CPUs): the front
  end's job (the types generated, check:kit, check:app, typecheck, lint, format, every package's unit tests -- the
  compositor's with the host's own -- the build, lint:panels), the page built by page_build.py, and the browser tests
  one engine after the other -- Chromium 356 passed, 1 skipped; Firefox 353 passed, 4 skipped; WebKit 353 passed, 4
  skipped; none failed or flaky, no screenshot written again (none changed). Every frame test as it was, and
  frames-never-moved.spec, in each engine.

#### Steps 16-21: one repo, the plan

Approved by the user on 2026-11-28 (revision 4 of the plan, written from a design discussion with the user and reviewed twice). The steps are 16-21 of the table above, which number this plan's own build order (section 4 below): its 1-6 are 16-21. Its choices (section 7) are the user's; 6 is decided (the supervisor).

##### 1. Why: what is wrong with the line between ag and Galaxia today

1. **Running an agent is split across two repos.**
   - Launching lives in three places: `ag/cli/launch.py`, `ag/integrations/harnesses/<h>/setup/launch.py` and
     `agent_layer/runtime/launch.py`.
   - The runtime runs ag as subprocesses.
   - `harness_kit` lives in ag's repo but is imported by 19 `agent_layer` files.
2. **Galaxia reads ag's private tables directly:** 14 `agent_layer` files run SQL on `events` / `event_types`, and there
   are 11 imports of `ag.ag_harness.store`.
3. **ag holds platform code:** `ag apps`, `ag tasks`, `agapps`, `platform.json`, `ag actors new --<app>`. It has had 5
   releases since the split.
4. **Nobody owns some processes.**
   - `galaxia start` is the parent of the daemon.
   - A hook server's parent is the first harness process that needed it (a Claude Code process, then its hook server,
     then that one's context server).
   - pi and opencode start a context server per agent.
   - Test daemons can be left running after their test home is gone.
5. **Many processes write the log:** each context server's `Manager`, the daemon's in-process `Manager`
   (`agent_layer/log/writer.py`), and the hook servers' `file_touched` inserts. That's behind the "database is locked"
   stalls (0.7-15 s).
6. **Apps' pollers duplicate apps.** The only poller in use, `file_changes`, is handed the whole raw part on every call.

##### 2. What the user decided

- **One repo:** ag and harness_kit back into Galaxia; szeighami/ag archived.
- **`galaxia` is the only command.**
- **One supervisor runs every process.**
- **Agents are a built-in service,** following app rules, but not an installable app.
- **`galaxia <harness>`** attaches your terminal to an agent that Galaxia runs.
- **Pollers become an app kind, `context_source`.**
- **A core layer that both layers reach,** with the agent layer handling only agent needs and AgentAPI changing to match.
- **Direct reads where sockets aren't enough,** not another transport: stdio costs the same as a socket.

##### 3. The design

###### 3.1 Layers

```
 galaxia (the command): the only code that knows every layer; at start it has the supervisor run them
 application layer  (platform + apps)       Python now, TypeScript after step 15
        │  AgentAPI: agent operations, and agents' conversations as the agent layer reads them
        ▼
 agent layer        (agents)                Python
        │                                    │
        ▼  (both layers, the same way)       ▼
 core layer         supervisor  ·  log service + query library  ·  home paths      Python
```

| Layer | The question it answers | Knows nothing of |
|---|---|---|
| **core** | What's running, which events were stored, and where is everything kept? | what any event means; agents, models, panels |
| **agents** | How do agents run, what does each model see, and what do their events mean? | the page, panels, layout, installing apps |
| **application** (the platform, today's `application_layer` kept where it is, plus apps) | What do you see, and which apps are there? | how a harness launches, how a context is built, a harness's format |

**Rules:**
- **core** imports nothing of the other two, and the **supervisor** (core's, `galaxia/core/supervisor/`, run as a script
  by its path and never imported, so nothing of core is loaded in it) imports nothing of Galaxia but its
  standard-library-only utilities (`galaxia/utils/`, step 20: "Utilities: `galaxia/utils/`, the plan"). A utility
  belongs to no layer and imports none.
- **Both layers reach core the same way:** the supervisor's socket, the log service's socket, and core's query library
  for direct reads.
- **The application layer** reaches the agent layer only through AgentAPI, and imports neither.
- **Apps and `context_source`s** never reach core or the agent layer directly. They go through the platform or the agent
  layer, which checks their capabilities first.
- **Each client of core** has its own token.
- **`tests/test_layers.py`** checks all of it.

###### 3.2 What core offers

**The supervisor** (`run/supervisor.sock`), its own process, tiny and rarely changed:
- runs processes from specs: command, environment, folder, restart rule, a terminal or pipes;
- **for each terminal it holds** (choice 6):
  - drains the terminal into a ring with sequence numbers, so a harness never blocks on a full terminal while the agent
    service is down;
  - serves output after a sequence number, input, resize, signals;
  - keeps the exit status until it's collected, so an exit during a restart is still recorded;
  - nothing beyond that: no screen, no harness knowledge;
- exits when its home folder disappears or its socket is unlinked.

**The log service** (`run/log.sock`), its own process, the only writer of `log.db`:
- `insert`: one batched call per request;
- `insert_at`: a bulk insert with given times, for a harness's earlier history (today's `insert_at` / `bulk_load`);
- declaring types and properties;
- `withdraw` and `revive` (`_withdrawn`), atomic with the insert that revives;
- `record_counts`: tokens and `counted` set after the provider counts;
- `body`: one value of an event, whole;
- `query`: raw paging by row, type or property;
- `follow`: new rows, plus changes of kind `counts` and `withdrawn`, which replaces the first doorbell.

Writes use one connection with group commit:
- commit at once when idle; otherwise commit what queued during the previous commit;
- each commit's duration is bounded;
- a batch adds no fixed delay to a call.

Schema upgrades of `events` and the migration reader move here.

**The query library:** direct read-only reads of `log.db`, for heavy readers on this machine: the context server's
policies, and the agent service's reading of conversations (AgentAPI's `events`). Reads are kept short, since a long-open
read stops checkpoints. It's Python today; TypeScript can read SQLite directly too, if ever needed.

**The read schema,** versioned like any interface:
- **Tables:**
  - `events (row_id, inserted_at, event_id, event_type_id, payload_json, tokens, text, counted, p_<property>…)`;
  - `event_types (event_type_id, name, created_at)`;
  - `event_type_properties (event_type_id, name, required, identifies)`;
  - `_withdrawn (row_id, withdrawn_at, read_id)`.
- **Rules:**
  - each declared property is a `p_<name>` column;
  - **identity:** `event_id` plus the properties that identify it make a re-sent event a duplicate;
  - **kept:** a withdrawn row is left out of reads (today's `KEPT`);
  - **can change:** `tokens` and `counted` (the rest of a row never does; rows are never deleted).

**The home's paths:** handed to each process at start.

**Who reads how:**
- **Light readers use the log service's `query` and `follow`:** apps' own events (`galaxia_app`'s `events.*`), the
  agent service's state reducer, and the platform's own records.
- **Heavy readers read directly.** A policy is a plugin that runs its own SQL on every call. An API over a socket would
  either take arbitrary SQL, which is SQLite over a pipe, or rewrite the policy interface.

**If the log service is down:** writes fail fast. The context server answers `{"error"}` and builds nothing, since the
request's newest messages couldn't be stored, and the harness's own messages go through. The agent service's writes
(runtime facts) retry.

###### 3.3 Processes

| Process | Layer | Runs | Started by | Lives until |
|---|---|---|---|---|
| supervisor | core | every process below; agents' terminals | `galaxia start`, or `galaxia <harness>` | `galaxia stop`, or its home disappears |
| log service (**New**) | core | `log.db`'s writer, raw queries, `follow` | `galaxia start`, through the supervisor | restarted if it dies |
| agent service (**New** as its own process) | agents | runtime, state, coordination; AgentAPI on `run/galaxia.sock`; `agents.db`'s writer; the feed of `agents/context.db`'s changes | `galaxia start`, through the supervisor | restarted if it dies; agents keep running |
| context server, one per home (**New**) | agents | the context manager on `run/context.sock`; `agents/context.db`'s writer | the agent service, through the supervisor | restarted if it dies |
| hook servers (claude, codex, agy) | agents | the proxy, the adaptor, file records, the OS watcher | the agent service, through the supervisor | restarted if it dies |
| agents | (harnesses) | Claude Code, Codex, agy, pi, opencode | the runtime, through the supervisor | exit or stop |
| `context_source`s | (apps) | e.g. `files_changed` | the agent service, through the supervisor | while any group has it on |
| web server | application | the platform | `galaxia start`, through the supervisor | can restart on its own |
| apps with panels | (apps) | Notes, Files, … | the web server | the web server |
| attach client | — | `galaxia <harness>` in your terminal | you | you detach |

**The context server:**
- **One per home,** not folded into the hook servers (pi and opencode have none), and not into the agent service.
- **Serialized per group and per conversation,** with no process-wide lock.
- **Answers `{"error"}` rather than blocking a call.** A restart mid-call is logged as a gap in `_reads`.

**Who reaches what:**

| Process | Writes | Reads |
|---|---|---|
| log service | `log.db` | `log.db` |
| context server | `agents/context.db`; events through the log service | `log.db` directly, attached read-only to its own database |
| agent service | `agents.db`; runtime facts through the log service | `log.db` and `agents/context.db` directly, for AgentAPI's `events` (harness parts, labels, file readings, model calls); the log service's `follow` for state |
| hook servers | nothing directly: `file_touched` through the context server | — |
| web server | `galaxia.db`; its records and apps' events (after its capability check) through the log service | **agents' conversations through AgentAPI** (Chat, History); apps' own events through the log service |
| supervisor | nothing | nothing |
| apps, `context_source`s, harnesses | nothing directly | nothing directly |

###### 3.4 Code layout

```
galaxia/
  core/
    supervisor/      processes, terminals' rings; run as a script by its path, imports nothing of galaxia but its two
                     standard-library utilities (step 21 moved it here from galaxia/supervisor/)
    log/             the store's events part: events, types, properties, _withdrawn, counts; the log service
                     (group commit, feeds, schema upgrades, the migration reader); the query library; the read schema
    home.py          the home's layout
    clients/         Python clients of the supervisor and the log service (TypeScript ones generated)
  agents/
    harnesses/<h>/   one folder per harness (claude, codex, agy, pi, opencode, a stub for tests), one class in
                     its __init__.py: facts.py (today's harness_kit/<h>.py, still dependency-free), adaptor.py
                     (to_events, to_messages), hook.py (today's ag_orchestrator: the hook's logic, counting),
                     launch.py (ONE launch path, merged from setup/launch.py, ag/cli/launch.py and the
                     runtime's harness code); pi and opencode keep their TypeScript plugin files here. The
                     class's own_folders() feed rules.json's "harnesses' own folders"
    context/         hook server, proxy hooks, context server, manager, policies/, llm/, tokenizers; its tables
                     (agents/context.db: _reads and its trigger, the _read_items view, _contexts, _preambles,
                     _made_items, _made_folded, _stays, _polls, _open, _migrated, the policy's); following new
                     properties; the overlay; context_sources.py and the context_source host
    files/           shell, watch, touches, readings, writers, git, rules.json
    history/         AgentAPI's events, event_body, watch_events, now (11b's agent_layer/log/events.py, data.py's parts)
    runtime/         drivers (the terminal driver against the supervisor's rings), queues, resume
    state/ coordination/ api/ service.py db.py (agents.db)
  cli/               the `galaxia` command
application_layer/   unchanged until step 15
apps/                first-party apps, plus files_changed
galaxia_app/         the SDK; adds ContextSource
frontend/
```

**What's new in the code, beyond moves:**
- `core/log`'s service, group commit and feeds;
- the context server following new properties: when `follow` reports one, it adds the `p_<name>` column to `_reads` and
  `_made_items` and rebuilds `_reads_context`, before it records a read with that property;
- the overlay reading `events` from the attached database instead of copying it (below);
- the terminal driver reading the supervisor's ring;
- `agents/context.db`'s change feed, replacing the policy's own doorbell (`notify_changed`: builds, tasks) and the read
  log's.

`store/merge.py` (the one-time merge of the old per-group databases) is deleted, not ported.

###### 3.5 Flows

**A model call:**
1. **The harness sends its request to its hook server** (pi and opencode: to their plugin).
2. **The adaptor sends the request's new messages to the context server in one batch.** The context server inserts them
   through the log service; the insert returns once committed. If the log service is down, it answers `{"error"}`.
3. **The context server asks the group's `context_source`s,** for reads with a conversation only.
4. **The policy builds the context** from `log.db`, read directly, plus its own tables. The read is logged in
   `agents/context.db`.
5. **The context goes to the provider.** The reply is recorded through the log service, and token counts through
   `record_counts`.
6. **`file_touched` records** go through the context server to the log service, off the call's path.
7. **Feeds carry the changes:** the log service's `follow` to the agent service's state reducer; `agents/context.db`'s
   feed to AgentAPI's watchers (Chat's model calls).

**A side call** (a recap, a title) reads through the overlay, which changes nothing.
- Today it copies the tables it touches into temp (`INSERT INTO temp.x SELECT * FROM main.x`) and reads
  `main.sqlite_master`.
- With `events` attached, it reads `events` in place and copies only the agent layer's tables. If a side call inserts
  events, they go to a temp table read together with `log.events` (a union), never into a copy of 1 GB.

**Start from the platform:**
1. `AgentAPI.start`.
2. The runtime makes a `sessions` row, and the harness class gives the command and environment.
3. The supervisor starts the agent in a terminal it holds.
4. The runtime writes `session_made` through the log service.

**Start from a terminal:** `galaxia <harness> …` connects to AgentAPI, starts the agent, and attaches with `type`,
`output_after` and `resize`. All input goes through the agent service, never straight to the supervisor, so held stop
keys and the paste-then-Enter order still apply. Ctrl-\ detaches, and so does closing the terminal (choice 4).

**A message from Chat:** `AgentAPI.send`, recorded as `chat_sent`, typed in when the agent is idle.

**Chat's view:** unchanged. Chat's backend reads `agents.events`, `agents.event_body`, `agents.watch_events` and
`agents.now` through the platform, and the agent service answers them.

**App events:** `events.insert`, then the platform's capability check, then the log service.

**Restarts:**
- **The web server** restarts on its own.
- **The agent service** restarts on its own. Agents keep running in the supervisor's terminals.
  - It rebuilds each one's screen from a forced full redraw (the driver's `redraw`). Until it has seen one
    (`REDRAW_WAIT`), the box is "unknown" and nothing is typed.
  - Input is refused while it's down.
  - It rebuilds state from the log, where sends are kept as `chat_sent` (and the harness's own queue as its `message_queued`), and collects exit statuses.
- **The log service** restarts: calls fail fast and go through unmanaged meanwhile.
- **`galaxia stop`** stops everything.

###### 3.6 `context_source`

As in revision 3. It's a new protocol:
- **manifest** `[context_source]`: `entry`, `outputs`, `before_call`, `texts` (opt-in, needs `transcript`), `watches`
  (needs `reads`), `default` (first party only);
- **asked only for reads with a conversation;**
- **`texts`** comes from the same function the policy reads (`own_raw_texts` with `after_row`);
- **`reset`** is decided by the row where the raw part starts, stored with each mark in `_polls`;
- **marks** advance only when an answer is stored;
- **an adaptive 200 ms deadline,** with errors skipped and three crashes in a minute turning it off;
- **events** belong to the group by default;
- **its host is in the agent layer:** `events.insert` (checked, then passed to the log service), `events.query`, its
  data folder, logging;
- **it ships in protocol 1.5.**

`files_changed` is the first one.

###### 3.7 `agents/files/`

As in revision 3:
- `shell.py`, `watch.py`, `touches.py`, `readings.py`, `writers.py`, `git.py`, and `rules.json`, the one list;
- left out always: hidden folders, `__pycache__`, `node_modules`, `~/Library`, symbolic links for `files_changed`;
- left out unless the call names the file: Galaxia's home, `~/.claude`, `~/.codex`;
- marked: `temporary`, `git`, `named` = 0.

Turns stay in Chat's backend.

###### 3.8 Data on disk (`~/.galaxia`)

| Today | After |
|---|---|
| `ag/context.db` (3.4 GB, measured with `dbstat`: 3,343 MB events side, 254 MB context side, 57 MB old tables) | **split:** `log.db` (the file itself, about 3.3 GB: `events`, `event_types`, `event_type_properties`, `_withdrawn`, their indexes) and `agents/context.db` (about 250 MB: `_reads` and its trigger, the `_read_items` view, `_contexts`, `_preambles`, `_made_items`, `_made_folded`, `_stays`, `_polls`, `_open`, `_migrated`, `_builds`, `_boundaries`, `cleaned_messages`, `tasks`). The old tables (`_pending`, `_recaps`, `_names`, `_touches`) are folded and dropped after the migration reader has run to completion. No foreign key points into `events`, and no view or trigger names it |
| `ag/config.toml`, `ag/gatherers/<g>/gatherer.toml` | `config.toml`, `groups/<g>.toml`, without pollers, class paths renamed |
| `ag/gatherers/<g>/context.db` (1.8 GB of leftovers) | delete, after confirming on the copy |
| `agent_layer/agent.db` | `agents/agents.db` |
| `agent_layer/chat_kept` (269 MB, an orphan since 11b) | delete |
| `agent_layer/logs`, `ag/logs` | `agents/logs/`; core's logs in `logs/` |
| `galaxia.db`, `apps/`, `desktop/`, `uploads/`, `logs/`, `app_*.json`, `first_run.json` | unchanged |
| sockets, pid and lock files, `address.json`, `desktop-token`, `ag/{hook_server,listeners,readers,runs,platform.json}` | `run/`: `supervisor.sock`, `log.sock`, `galaxia.sock`, `context.sock`; `platform.json` gone |

###### 3.9 Commands and environment

- **Commands:** `galaxia [start] [--no-open] [--port]`, `stop`, `status`, `galaxia <harness> …`, `galaxia attach <id>`,
  `galaxia actors|groups …`, `galaxia apps|tasks …`, `galaxia config …`.
- **Environment:** `AG_*` becomes `GALAXIA_*`.
- **Codex:** keep the instruction to run `galaxia actors` with `sandbox_permissions require_escalated`, and check
  whether its sandbox blocks Unix sockets too.

###### 3.10 Interfaces: what stays the same, what changes

**Stays:**
- AgentAPI's agent operations and its conversation reads (`events`, `event_body`, `watch_events`, `now`), so Chat and the
  `chat` capability are untouched;
- the app protocol and `galaxia_app`'s calls;
- the manifest, except for pollers;
- the proxy that harnesses call through;
- the context server's messages;
- the `Policy` interface, whose SQL is unchanged under the attach;
- the events table's columns;
- the page's interfaces with the server.

**Changes:**

| Interface | Change | Who's affected |
|---|---|---|
| AgentAPI | `insert` and the home's paths leave it: inserts go to the log service, paths are handed at start | the platform's insert path (apps' `events.insert`, its own records) |
| The log service's API, the read schema, the supervisor's API | **New**, versioned, with generated clients | the platform, the agent service, the context server, `galaxia` |
| The `ag` command, `AG_*` variables | become `galaxia`, `GALAXIA_*` | agents, scripts, the desktop app |
| Python module paths | become `galaxia.…` | two class paths in `config.toml`, anyone's own policy |
| Pollers | removed; `[context_source]` and `ContextSource` added in protocol 1.5 | nothing in use but `file_changes` |
| `config.defaults` | loses `pollers` | the Settings app |
| Context server transport | `run/context.sock`, same messages, inserts batched per request | the hook servers, `ag_client.py`, `ag_client.ts` |
| The home's files | split and moved (3.8) | the one-time move |

###### 3.11 Settings

**What exists today:**

| Where | What it sets |
|---|---|
| `ag/config.toml` | `[policies] default` (a new group's policy), `[policies.llm]` (the Gatherer's model), `[policies.available.*]` (the policy catalog, by class path), `[pollers]` (defaults and catalog), `[cli] gatherer`, `[cli.harnesses.<h>]` for each harness (`command`, `upstream`/`provider`, `port`, `log_dir`, `trace_root`, `system_messages`, `env`; a harness of the user's own its `class`; launcher and adaptor class paths refused since step 17), `[platform] trust_folders`, `chat` (the runtime's: an agent's terminal started with its folder trusted; what a message opens with no terminal open) |
| `ag/gatherers/<g>/gatherer.toml` | each group's policy (fixed once read), pollers, policy options, context sources |
| each harness class's `defaults` (its `launcher.py`; `ag/cli/harnesses.toml` before step 17) | each harness's shipped defaults, under its section |

**Who reads them** (step 20c, phase 6): `config.toml` and every `gatherer.toml` are opened, parsed and written by
`galaxia/agents/context/settings/` alone (`files.py` its one opener; tests/test_settings_files.py holds it so) -- ag's
home, `ag`'s own settings, the launch path and the registry, the runtime (trust, chat, the harnesses a start offers),
AgentAPI's `config` and its writes, the context sources, coordination, the view and the store each ask it. The context's
settings (a group's, the policies, the context model) are typed there (`context.py`), the agent layer's own (`[platform]`,
`[cli]`, each harness's section) in the model (`model/settings.py`). The platform reads `config.toml`'s text through
AgentAPI's `config` only (`from_config`), as before.
| environment | `AG_HOME`, `AG_LLM_MODEL` / `_URL` / `_KEY`, `AG_PI_*` / `AG_OPENCODE_*` (timeouts, compaction); internal: `AG_PYTHON`, `AG_COMMAND`, `AG_ACTOR`, `AG_PLATFORM`, `AG_JOB`, `AG_GATHERER`, `AG_ADAPTOR`, `AG_APPS_PATH`, `AG_CODEX_AG_ROLE` |
| the platform | the Apps page's choices and apps' own settings (`app_settings.py`; `from_config` defaults one from a `config.toml` key), `app_schedules.json`, `app_ports.json`, `first_run.json` |

**After:**

| Setting | Goes to | Owner |
|---|---|---|
| a new group's policy, the Gatherer's model | `config.toml` `[context]`, `[context.model]` | agent layer |
| the policy catalog | built-in policies by name, with no class path; only the user's own as `file` + `class` in `plugins/` | agent layer |
| pollers | removed; `[groups] context_sources = ["files_changed"]` for new groups, and `context_sources` in each group's file | agent layer |
| `[cli] gatherer` | `[start] group`: the group `galaxia <harness>` uses by default | agent layer |
| (new, choice 4) | `[start] detach_key`: the key that detaches a terminal attached to an agent (`galaxia <harness>`, `galaxia attach`), `"ctrl-\\"` (Ctrl-\, the default) or `"none"` | agent layer |
| `[platform] trust_folders`, `chat` (read by the runtime: start with the folder trusted; what a message opens with no terminal open) | `[agents] trust_folders`, `chat` | agent layer |
| each harness | `[harnesses.<h>]`, options only (`command`, `upstream`, `port`, `log_dir`, `trace_root`, `system_messages`, `env`, pi's and opencode's timeouts and compaction); no launcher or adaptor class paths; the user's own harness as `class = "plugins/x.py:X"` | agent layer |
| `harnesses.toml` | each harness class's defaults, in code | agent layer |
| `gatherer.toml` | `groups/<g>.toml`: `policy` (fixed once read), `options`, `context_sources` | agent layer |
| environment | `GALAXIA_HOME`, `GALAXIA_LLM_MODEL` / `_URL` / `_KEY`; internal ones removed or passed by the supervisor (`AG_ACTOR` becomes `GALAXIA_AGENT`) | agent layer, core |
| the platform's settings | unchanged; `from_config` reads `config.toml` through AgentAPI's `config` | platform |
| core | nothing to set: paths from `GALAXIA_HOME`, sockets in `run/` | core |

**How settings are set:**
- **The files are the source of truth,** hand-editable. Writes keep comments and other lines.
- **Ways to change them,** each checked by the agent layer:
  - by hand;
  - `galaxia config …` (`model`, `defaults`, `group <g> …`, `edit`);
  - the Settings app, through AgentAPI's config calls (`config.read`, `config.model`, `config.defaults`, minus `pollers`
    and plus `context_sources`, and `config.save`);
  - the Apps page, which turns a `context_source` on or off for a group by writing that group's file.
- **When a change applies:** the agent service watches the files. Policy and model changes apply to the next context
  build; harness changes to agents started after; a group's policy stays fixed once read.
- **The one-time move** rewrites `config.toml` (section names, class paths, pollers removed) and turns each
  `gatherer.toml` into `groups/<g>.toml`, keeping every custom value.
- **Secrets:** harness `env` can hold API keys in plain text. Choice 7: move them to the macOS
  Keychain or a file only the user can read, referred to by name.

##### 4. Build order

Each step lands with the full suite, e2e in three engines, and the app repos' CI green.

1. **ag and harness_kit back in,** with history. ag's tests become their own CI job.
2. **Harness classes,** with agy's quirks. The runtime calls the context code directly, and a stub harness class replaces
   the AG_COMMAND stand-in.
3. **Supervisor, agent service and context server:**
   - the supervisor's terminal rings, and the terminal driver against them;
   - reattaching with a forced redraw;
   - one context server per home, with the TypeScript plugins on its socket;
   - hook servers supervised;
   - exit when the home disappears;
   - the copied-home switch;
   - measure keystroke-to-echo in the Terminal view, before and after.
4. **The log service, on the existing single database:**
   - every event write goes through it (`insert`, `insert_at`, `withdraw` / `revive`, `record_counts`, declaring);
   - group commit;
   - `follow` replaces the first doorbell;
   - the platform's insert path moves to it;
   - the read schema is declared, and the 14 files' SQL moves into the log service's raw queries or the query library.

   Chat doesn't change. The context server keeps writing its own tables in the same file until the split, so there are
   two writers for this step only. Measure insert latency while a long session's Chat opens for the first time.

   Coordinate with whichever step 12 phase is then touching `application_layer/server`.
5. **`context_source` and `files_changed`** (protocol 1.5), then `agents/files/`.
6. **Commands, environment and the home move, as one release:**
   - the split into `log.db` and `agents/context.db`;
   - the attach;
   - following new properties;
   - the overlay's change;
   - `agents/context.db`'s change feed;
   - the file moves and renames;
   - the deletions.

**Step 12 continues in parallel. Step 15 comes after both.**

**Restarts,** batched: {1+2}, {3}, {4}, {5}, {6}. Platform-only changes still go through `update-platform.sh`.

##### 5. One-time home move (no migration code in Galaxia)

A script outside the repo, run while Galaxia is stopped. A dry run on a copy goes first, with the stub harness, watches
disarmed and the copied-home switch on.
1. Run ag's migration reader to completion.
2. **Split the database, moving the small part out:**
   - the file itself becomes `log.db`;
   - copy the context-building and policy tables (about 250 MB, with their trigger and view) into a new
     `agents/context.db`;
   - drop them from `log.db`;
   - ANALYZE both.

   No VACUUM is needed: SQLite reuses the freed pages. Only about 250 MB is copied.
3. Move the files in 3.8, with each database's WAL and SHM files.
4. Rewrite the two class paths, drop `[pollers]` and the groups' `pollers`, and list any policy in `ag/plugins/`.
5. Drop the caches keyed by old paths: `git_read` / `git_found` and the home index.
6. Fold and drop the four old tables.
7. Delete `agent_layer/chat_kept`, then `ag/gatherers/*/context.db` with the user's OK.
8. **On the dry run, test the start order:** the context server attaching `log.db` read-only before the log service has
   opened it, with no `-wal` / `-shm` left after a clean stop.

##### 6. Risks

- **The model-call path:**
  - batched inserts over a socket, then direct reads;
  - reading one's own writes relies on an insert returning only after it commits;
  - the log service being down means unmanaged calls;
  - the context server's socket and restarts;
  - `net.connect` under Bun for opencode.
- **The log service is on every write path.** Keep it small, with group commit and bounded commits.
- **The split:**
  - the overlay;
  - declaring a property across two files;
  - policies' own views or triggers (a view or trigger in one database can't name a table in an attached one, so none
    may name `events`);
  - anything that ALTERs or reindexes `events` from the context server, which fails against a read-only attach.
- **One context server for every group** shares one interpreter lock for CPU-bound policy work. Measure with several
  groups calling at once. Today's is 112 MB for Claude alone.
- **The agent service's restart:** the redraw before typing, and exits collected from the supervisor.
- **Direct readers keep reads short.**
- **The supervisor holds every terminal,** so it must stay tiny and rarely changed.
- **Rename churn:** imports, `AG_*`, class paths, the agents' instructions, Codex's sandbox line.
- **ag no longer runs on its own.** Accepted by the user.

##### 7. Choices for the user

1. Rename the home's files as in 3.8: **decided 2026-11-30, rename** (in step 21's home move).
2. Leave out `~/.claude` and `~/.codex` unless a call names the file: **decided 2026-11-30, yes**. A harness's own transcript and memory writes are no longer credited to whatever call was running; a call that names a file there (writing a memory) is still recorded.
3. The `context_source` deadline: **decided 2026-11-30, 200 ms, adaptive**. A model call waits at most 200 ms for its sources together; a source that missed the deadline on the previous call is asked without waiting, its answer stored for the next call, until it answers in time again. Each source's time from ask to answer is logged.
4. The detach key: **decided 2026-12-01: Ctrl-\ detaches** (as dtach and abduco); closing the terminal detaches too; `detach_key = "none"` turns it off.
5. Delete the leftover per-group databases (1.8 GB) and `chat_kept` (269 MB): **decided 2026-11-30, delete** (in step 21's home move).
6. Who holds agents' terminals: **decided 2026-11-28, the supervisor** (its rings, input, size, signals, exit status; the screen and every input stay in the agent service), so the agent service restarts without ending agents.
7. Harness secrets: keep them in `config.toml`'s `env` as now, or move them to the Keychain or a private file, referred
   to by name: **decided 2026-11-30, kept in `config.toml`'s `env` for now** (the home move carries them as they are).

##### 8. To check while building

- What a side call writes: whether the overlay needs a temp events table read together with `log.events`.
- Every policy's own views and triggers: none may name `events`.
- Declaring a property while reads are running: is the order (log.db first, then the context server's tables) safe?
- Insert latency during a long Chat open; keystroke-to-echo; build times with several groups.
- A read-only attach of a WAL database whose writer hasn't started.
- Codex's sandbox and Unix sockets; `net.connect` under Bun.

As built (step 16, one repo): **ag and harness_kit are back in, with their history.** szeighami/ag's main at v0.3.1
(11403e69) is merged (`git merge --allow-unrelated-histories`), after one commit on its line that moves its tests/ to
`ag_tests/` and takes out its packaging files (pyproject.toml, package.json, README.md, .gitignore, its workflow), so
the merge changes none of Galaxia's files and leaves `ag/` and `harness_kit/` v0.3.1's, file for file, under the same
import names; `git log --follow` on any of their files reaches back to actor-gatherer's first commit (each commit before
step 14 listed twice: Galaxia's own copy of it, and the one git-filter-repo made for szeighami/ag). Nothing of ag's
code changes; of its words, where its tests are (`ag_tests/...`: ag/cli/usage.py's, harness_kit/__init__.py's,
harness_kit/DESIGN.md's, ag_tests' docstrings and its guard's message).

- *ag's tests* are `ag_tests/`, beside `tests/` (so every path they compute from their own folder -- the root, ag/, the
  fixtures -- is as it was): their modules, helpers and `_suite_home` (ag's, AG_HOME alone), `ts/`, the harnesses'
  fixtures and the probe's `reading.py` and `rewrite.py`. A suite of their own, `cd ag_tests && PYTHONPATH=.. python -m
  unittest discover -s .` and `node --test --experimental-strip-types --no-warnings ag_tests/ts/*.test.ts`: CI's job
  `ag`, on Linux and macOS, Galaxia installed editable with no extra -- 1,348 Python tests (3 skipped on macOS) and 44
  TypeScript ones, as on szeighami/ag's CI. Galaxia's tests are unchanged but where they read ag "where it is
  installed": test_layers.py and test_platform_apps.py read this repository's ag again (ag, harness_kit and ag_tests
  top-level Python folders of Galaxia's), and the probe (tests/probe/probe.py) writes a harness's fixtures into
  `ag_tests/fixtures/harnesses/`, read by `ag_tests/probe/reading.py` (no AG_CHECKOUT clone).
- *Packaging*: pyproject.toml names no ag; `ag`, `ag.*`, `harness_kit` and `harness_kit.*` are packages of Galaxia's
  distribution (named, not `ag*`: ag_tests/ would be found as a namespace package), with ag's package data; ag's
  dependencies are Galaxia's (aiohttp, backports.zstd, watchdog on macOS, beside tiktoken and litellm), the `codex`
  extra `openai-codex`; the console scripts are `galaxia` and `ag` (until step 21). The entry point `ag.pollers` stays
  how ag finds the apps' pollers (until step 20). The root package.json is pi's manifest again, as before step 14 (pi's
  launcher installs the folder that holds ag/); the lockfile is unchanged.
- *Which ag runs* is as before, this Python's own (`own_ag`), now Galaxia's: `own_ag` says the distribution that
  installed it ("galaxia") and its version, not `version("ag")`; and an agent's PYTHONPATH keeps the folder that holds
  this very ag -- Galaxia's checkout, installed editable, which the daemon puts first -- which `_another_ag` took for
  another ag's checkout once the checkout held ag/ (tests/test_runtime_ag.py). Checked editable and as a wheel: the
  daemon's `ag_command`, an agent's `ag` (its PATH's first, `<home>/agent_layer/bin/ag`) and what its Python imports,
  and `galaxia actors` all run the repository's ag (the wheel's, installed).
- *CI* fetches nothing over SSH: no deploy key of ag's (the secret AG_DEPLOY_KEY is left, unused), here or in the eight
  app repositories' workflows, which check Galaxia out with GALAXIA_DEPLOY_KEY alone.
- *An environment that had ag installed apart* (Galaxia's venv: an editable szeighami/ag) uninstalls it before
  Galaxia is installed again: both would provide `ag`, and the separate one's editable finder comes first.

As built (step 17, harness classes): **one folder and one class per harness, and one launch path.**
`galaxia/agents/harnesses/` (a new top-level package, `galaxia`, which the code moves into from here on) holds a folder
per harness -- `claude/`, `codex/`, `agy/` (the harness keeps its name, "antigravity", in every record and setting),
`pi/`, `opencode/` -- and `stub/`; beside them what they share: the registry (`__init__.py`: HARNESSES, `get`,
`register`, `runnable`, harness_kit's), `base.py`, `screen.py`, `shell.py`, `processes.py`, `hook_servers.py` and
`launching.py`, the one launch path. harness_kit/ and ag/integrations/harnesses/ are gone, their files moved with
`git mv` in a commit of renames alone (history follows each: `git log --follow`), then changed.

- *A harness's folder:* `__init__.py`, its class (Claude, Codex, Agy, Pi, Opencode) over its facts' class -- its
  settings' defaults and their notes (ag/cli/harnesses.toml's before: the template config.toml is written from them),
  its adaptor and hook by name, its `launch` and `describe`; `facts.py`, harness_kit/<h>.py as it was (the standard
  library and the package's shared modules alone: ag_tests/test_harness_kit.py); `adaptor.py`, the adaptor's three
  modules folded into one (to_events, to_messages, the class); `hook.py`, ag_orchestrator's (the context manager as
  its hook, counting; agy's told); `launch.py`, setup/launch.py's launcher as functions of the class; `mark.svg`. pi's
  and opencode's TypeScript plugin keeps its files there (adaptor.ts, to_events.ts, to_messages.ts,
  context_manager.ts, setup.ts; the root package.json names pi's). The class's `own_folders` are what
  agent_layer/log/readings.py leaves out of a session's work (HARNESS_FOLDERS), as before.
- *One launch path* (`launching.launch`): the class -- a built-in harness's by its name, a harness of the user's own
  by its section's `class = "file.py:Class"` (relative to the home) or "module:Class"; in its place the stub where
  GALAXIA_STUB_HARNESS is set -- its settings ([cli.harnesses.<h>] over its defaults), the contract (what the policy
  takes against the adaptor's and pollers' outputs, in-process: ag's `contract`), the environment (the harness's
  `env`, AG_HOME, ag/cli/pylib on PYTHONPATH), the class's launch (its hook server found or started: one per harness
  kind and upstream, on its port, recorded by its `hook` now, not the `setup` module it ran), again in the channel a
  platform keeps a resumed session in, and the session claimed for the process the harness runs as (`Run.pid`).
  `ag <harness>` is that process: it takes the path with its own pid, then execs. **The runtime runs no `ag`:** a
  session's process is started first -- in its terminal, or with its pipes -- as drivers/later.py, a Python with no
  site that waits on a pipe for its launch; the terminal is there at once; the launch runs on a thread of its own
  (the probe, the catalog, a hook server's start off the click's path), knowing the pid, and the process then execs
  the harness (its pid the run's: /r/<pid>/), or says why it could not ("ag: ...", in its terminal and log) and ends.
  The runtime's harness code (agent_layer/runtime/launch.py) builds the class's arguments and environment only;
  `channel_args` became `channel_of` (Run.channel), and `agent_env` drops any harness's hooked base URL (each class's
  `hooked_env`: ANTHROPIC_BASE_URL, GOOGLE_GEMINI_BASE_URL, CODEX_OSS_BASE_URL) where it points at a hook server.
  A launch's notes and warnings are the session log's `--- ` lines; a terminal's box is not taken for free while its
  harness has drawn nothing yet (drivers/terminal.py's `undrawn`: a rename held, not typed into a process that is
  still being launched).
- *The context code called directly:* a new group (`sessions.new_gatherer`: ag's `Home.new_gatherer`, which
  `ag home new` uses too), a headless agent giving way or not (`sessions.hold`: ag's store's `hold`), the contract
  and the claim (launching.py), each in the daemon's process at the home (ag's store's `paths.at`, one thread's block
  at a time, which the log writer uses too). What runs a policy's build, the Gatherer's model and its LLM calls stays a
  process of its own until step 18 gives the context server its socket: the context code's command line on this
  Python, `python -P -m ag.ag_harness.home build|complete|model` (launch.py's `home_command`), not `ag home ...`.
  AG_COMMAND and `ag_command` are gone; an agent's own `ag` (its PATH's first) is as before.
- *The stub* (`stub/`): GALAXIA_STUB_HARNESS=1 (or a command line: a test's own stand-in) puts the stub in every
  harness's place, in the runtime and in `ag <harness>` alike -- the harness's class for everything but its launch,
  which runs the stand-in (`stub/stand_in.py`: says what it was given on $GALAXIA_STUB_LOG, draws its harness's box,
  echoes what is typed, answers a headless message) as `<stand-in> --gatherer G [--channel C] <harness> <args>`:
  no harness, no hook server, no probe, no contract, no claim. The tests' homes (application_layer/testing's
  Platform and serve, tests/web_home.py, the desktop app's tests) set it; a dry run on a copied home sets it in place
  of the stand-in AG_COMMAND it set before; as AG_COMMAND did, it leaves an agent's environment the platform's (no ag
  of this Python's own put first on its PATH: launch.py's `agent_env`). AG_COMMAND is read only to refuse: where it is set and the stub is not on,
  nothing is launched at all, so a dry run not yet told of the stub runs no real harness (ag_tests/test_cli.py's
  `test_a_stand_in_set_as_before_launches_nothing`).
- *Settings:* [cli.harnesses.<h>] holds a harness's settings alone; a `launcher` or `adaptor` key is refused --
  by every `ag` command as it reads config.toml, by every launch, and in the daemon's log as it starts -- naming the
  key and the file it names ("which does not exist" for the old modules). ag_tests/test_cli.py's RewrittenConfigTest
  takes a config.toml as the user's has it, rewritten as the restart does (those two keys out of each harness's
  section), and starts each of the five harnesses, dry and launched (their hook servers faked).
- *Quirks, each in its class:* Claude Code's refusal of `--session-id` once it has a record (facts' `record_path`,
  asked by sessions.py's `resumes`), its startup menus (`menu_shown`), the rename in its box's top rule (`box`), its
  limit asked of it (`/context`), tool search and hint headers on another host; codex's 272,000 for a model its
  catalog lacks and its 90% (launch.py's `harness_limit`), `--no-daemon`, its own compaction off, its sandbox's
  localhost (the escalation said by `ag actors`, agapps and the context manager's instructions); agy's own
  compaction at 256,000 tokens -- now its class's OWN_LIMIT, stated in its hook's URL (/l/256000) as Claude Code's and
  codex's limits are, so ag keeps a call under 90% of it (230,400, where the policy's default 200,000 stood) -- its
  untrusted folder's run directory kept for its hook, Esc's CANCELED step, its instructions added by its hook.
- *Measured* on a scratch home through the black-box platform, against origin/main b9a0728a, on an M-series Mac
  under other workers' test runs (tests/probe-style scripts kept with the report; medians of the warm starts; the
  platform up 2 s before the first): the pane usable -- POST /api/terminal answered -- 14-18 ms before and after
  (the first start 32-36 ms before, 34-50 ms after); with the real launch path and a stand-in `claude`, the harness
  running and its first model call reaching the hook server 310 ms before (ag's interpreter, its contract and claim
  subprocesses, then exec) and 124 ms after, its upstream 319 -> 134 ms; the first of a kind, its hook server started,
  562 -> 449 ms; the stub's stand-in drawn 33 -> 50 ms (two processes started where one was). Under heavier load
  (14-27), two passes: 480 -> 135 ms for the harness, 494 -> 146 ms upstream. `ag claude --version` from a terminal
  with a stand-in: 0.28-0.46 s -> 0.23-0.29 s; with the real Claude Code (its /context probe; a scratch config
  folder): 0.73-1.52 s -> 0.65-1.44 s. The first start after the platform starts paid `own_ag`'s 0.25 s on its click
  before (hidden in measurements by AG_COMMAND): the runtime asks it as it starts now (registry.py), once, its callers
  meanwhile waiting for that answer -- which also took webkit's long-lists.spec.ts:107 from 2 failures in 3 back to
  none (a 0.25 s stall in a request as the page laid out).
- *ag changed* where this needed it: ag/cli (the launch through launching.py; config.py's template from the classes,
  harnesses.toml gone, the stale keys refused), ag/ag_harness/home (`Home.new_gatherer`), ag/ag_harness/store/paths.py
  (`at`), and the imports of harness_kit across ag/.

As built (step 18, the supervisor): **every process of a home is the supervisor's, and the agent service restarts
without ending an agent.**

- *The supervisor* (`galaxia/supervisor/supervisor.py`; `galaxia/core/supervisor/` since step 21): run as a script
  (`python -I -S`), the standard library alone (tests/test_layers.py holds it to that), one per home
  (run/supervisor.lock), one thread -- a selector over its socket, each terminal's and ring pipe's output and a
  self-pipe for SIGCHLD and its signals. It runs processes from specs:
  argv, the environment given whole, the folder, a restart rule ("never", "always", "on-failure"; backing off from 0.5 s,
  doubling to 30 s, while a process dies within 10 s of its start), a terminal (pty.fork, sized before it runs) or pipes
  (stdin held, output into a ring or a log file), each in a session of its own; with labels kept for its client, file
  descriptors sent with the start (SCM_RIGHTS: drivers/later.py's launch pipe, at the number the child expects),
  `ends_all` (a test's web server: everything ends with it) and `stop_order` (the agent service's -1: it lets go of its
  agents before they are hung up). Each terminal and ring pipe is drained as it prints into a ring of its last 512 KB,
  numbered by all it printed: `output` answers what came after a number, waiting up to `wait` (a long poll); input,
  resize, size, signals (to the process group); an exit status kept until collected; a terminal whose process has
  ended read 2 s more (DRAIN_WAIT), then over, whatever it left holding it. It ends -- every process stopped by its
  stop order, its socket and token removed -- on `shutdown` (the owner's), SIGTERM, SIGINT or SIGHUP, its home folder
  gone or made again (its inode), its socket unlinked or replaced, or, with --watch-stdin (a test's), its standard input
  closed. Its protocol: JSON lines, raw bytes after a line that says `bytes` (its module doc). Tokens: run/
  supervisor.token is the owner's (the `galaxia` command's); a process started with `client` is given one of its own
  (GALAXIA_SUPERVISOR_TOKEN, beside GALAXIA_SUPERVISOR) and reaches only what it started; every process is told
  GALAXIA_SUPERVISOR_PID, its lifeline (galaxia/core/lifeline.py: one whose parent is no longer the supervisor ends --
  the agent service, the web server, the context server and the hook servers watch it). In a home marked as a copy it
  puts GALAXIA_STUB_HARNESS=1 in every process it starts, whatever the spec says but a stand-in command of its own.
- *Core* (`galaxia/core/`): home.py (run/ and its sockets -- a temporary file for a home whose path is too long for one,
  named by a hash of its real path -- the copy mark, the home a process's environment names), clients/supervisor.py
  (the client: one connection, requests side by side; `running`, `start`, `connect`, `supervised`; `use`/`current`, the
  client this process holds its agents through), lifeline.py. The application layer imports galaxia.core and nothing
  else of galaxia; core imports nothing of the layers; the supervisor nothing of Galaxia (tests/test_layers.py).
- *The agent service* (`galaxia/agents/service.py`, agent_layer/daemon.py moved with `git mv`: `python -m
  galaxia.agents.service`). Started by the supervisor with a token of its own, it starts every agent's process through
  it (agent_layer/runtime/drivers/held.py: `HeldTerminal`, the terminal driver's Terminal on a `Held` pty -- ptys.Pty's
  IO over the supervisor's socket -- and `HeldProc`, a headless agent's process: Popen's part the headless driver uses,
  its stdout's lines from its ring, where it has read to kept in its labels), each labelled {kind, session, gatherer,
  harness, fullscreen, since}; and the context server. On SIGTERM it lets go of them (the registry's `detach`: commands
  refused, none ended, no end recorded; its readers end with the supervisor's connection, `Detached`), and ends.
  Started again -- the supervisor's restart rule, or `galaxia restart --agents` -- it takes back, before it accepts a
  connection, what the supervisor held for its sessions (the registry's `reattach`): a terminal's ring read whole into
  its Terminal, its screen drawn from it, then drawn all again by its harness (`redraw_whole`: its height a row less,
  then put back, each a SIGWINCH, whatever its screen, classic or full; `redrawn` once it has drawn after that and gone
  quiet 0.15 s, or after REDRAW_WAIT twice). Until then its box is not known and no dialog is read from it, and what
  the platform types into it -- a message (`at_box`, `paste`), an answer, a rename -- waits for it (REDRAWN_WAIT, 3 s)
  or is refused (NotAtBox); keys the reader types go in as typed. A headless agent is read on from where the last
  reader left off, busy as its row says. An end that came while it was away (an exit status the supervisor kept) is
  recorded as its reader records one; a session the supervisor holds nothing for is stopped and kept, as before.
  Queued messages: the harness's are its own (Claude Code's, in its record: `message_queued`); the runtime's queue of
  a headless agent's messages waiting for its turn's end is not kept across a restart (there is none in terminal mode,
  the user's). Under the supervisor it ignores GALAXIA_DAEMON_STOPS_WITH_PLATFORM (the supervisor ends everything with a
  test's web server), and ends once the supervisor's connection is gone. Alone -- a test's daemon, or one a platform
  starts where it finds none -- it holds its agents itself, as before.
- *The platform's side* (agent_layer/api/client.py): the supervisor's web server (`--agents supervised`) waits for its
  agent service and never starts one; a read (READS, the calls that only read) whose connection ends before it is
  answered is asked again on the next, up to three times, so a stream -- a terminal's output, Chat's pages of events,
  an agent's now -- goes on through an agent service's restart; a call that changes something is not asked twice.
- *One context server per home* (galaxia/agents/context/server.py, `python -P -m galaxia.agents.context.server --home H`:
  started by the agent service through the supervisor, restarted if it dies) on run/context.sock: ag's messages, each
  line routed as it came -- the clients write id, op and group first, the router puts an id of its own in place and
  never parses a history -- to a worker of its group (ag's server over stdio, in a session of its own, started on the
  group's first request, let go of after 10 minutes unused, ending with its input; logs/context/<group>.log), its
  answer sent back with the client's id. So each group is serialized by its worker's lanes and each conversation by its
  lane, with no process-wide lock, and groups build in processes of their own: in one interpreter, four groups calling
  at once took 117-135 ms a call where one alone took 9-10 ms (Python's lock with SQLite's connections in one process:
  twice the CPU spent; ag's server shared by groups, as a hook server's per-gatherer clients avoided); through the
  router, 10-14 ms. The agent layer's `build` (agent_layer/log/history.py) asks it (galaxia/agents/context/client.py)
  where the agent service runs one, else `ag home build` as before; `ag home complete` and `model` stay processes of
  their own (a job is stopped alone). ag's server gained the ops `build` and `gap`.
- *Its clients* (ag/integrations/tools/ag_connection/ag_client.py and .ts): where GALAXIA_CONTEXT_SOCKET names it (the
  agent service's environment, so its launches' and their hook servers'), they connect there -- on first use, again
  once the connection has ended -- else start a server of their own over stdio, as before (ag's tests; ag outside
  Galaxia). A server not there answers {"error"} within CONNECT_WAIT (1 s); one gone answers each request waiting
  {"error"} (the harness's own messages sent); a read so cut off is told once connected again (`gap`: its gatherer,
  properties, process, run, when, what was lost), which the worker logs in the read log (the store's `record_gap`: a
  `_reads` row whose manager is "gap", with no context and no item, the stays as they were -- what the read before made
  goes on). Under Bun 1.2.23 (opencode's runtime; a scratch check, Bun is in no CI): node:net's `createConnection({path})`
  connects, is answered, a cut and its gap told, no server refused in 5 ms.
- *Hook servers supervised* (galaxia/agents/harnesses/hook_servers.py): where the launching process holds its processes
  through the supervisor (the agent service), a hook server is the supervisor's -- `hook-<port>`, restarted if it dies,
  one per harness kind and upstream as before -- its record naming it (`supervised`), its pid written by the hook
  server itself as it starts again (GALAXIA_HOOK_RECORD), found while its port answers, stopped through the supervisor
  alone (`ag stop` outside it says so).
- *The copied-home switch*: `copy.json` in Galaxia's home (galaxia/core/home.py's COPY_MARK; what it holds is the copy's
  own note, e.g. what it is a copy of): the supervisor puts GALAXIA_STUB_HARNESS=1 in what it starts, the agent service
  in its own environment, and the stub class stands in for every harness wherever the home is a copy (stub's `on`: the
  home GALAXIA_HOME names, or the one holding AG_HOME), whatever the variable says.
- *`galaxia`* (application_layer/cli/supervised.py): `galaxia start` starts the home's supervisor unless one runs
  (detached; logs/supervisor.log), then the agent service (`agents`: client, restart always, stop order -1, its log
  logs/agent-daemon.log as before) and the web server (`web`: `--agents supervised`, restart always -- with
  GALAXIA_DAEMON_STOPS_WITH_PLATFORM, never and `ends_all`; logs/platform.log) unless they run, and returns once the
  platform answers; a test's server (--port 0, --ready-file, --watch-stdin, --test-control, another --agents,
  GALAXIA_AGENT_API) and the one-offs (--out, --routes, --openapi) run in its own process, as before. It refuses where
  an agent daemon runs for the home outside a supervisor (stopping that one ends its agents). `galaxia stop` stops the
  web server, the agents left running; `--all` everything (the supervisor's shutdown). `galaxia restart` restarts the
  web server alone, on its host, port and options (`--host`, `--port` move it), as update-platform.sh relies on;
  `--agents`, `--context`, `--hooks` the others, alone. `galaxia status` lists the supervisor and what it runs. Where no
  supervisor runs, stop and restart do as before (restart.py). The desktop app is unchanged but for a start that
  returns once the platform answers (platform.ts's `waitFor`).
- *Files*: none moved -- the agent service's socket, pid and lock files, address.json and the rest stay where they are
  until step 21 moves the home. New, in run/ (0700): supervisor.sock, supervisor.pid, supervisor.lock,
  supervisor.token, context.sock; new logs: supervisor.log, platform.log (the web server's output, which `galaxia
  start` printed before), context-server.log, context/<group>.log.
- *Tests*: tests/test_supervisor.py, tests/test_galaxia_supervised.py (the platform under the supervisor end to end:
  the agent service restarted under a terminal and under a headless agent, an end while it was away, the web server
  restarted alone, stop and stop --all, a copied home), tests/test_context_server.py, ag_tests/test_ag_client_socket.py,
  ag_tests/ts/ag_client.test.ts. A test's supervisor ends with the test (its standard input the test's pipe, its group
  killed at the end); the harness's Platform stops whatever its home still runs as it closes (`ended_left`); the
  browser tests' serve.py runs the platform under a supervisor, as `galaxia start` does, ended with it.
- *Measured* on scratch homes as `galaxia start` runs them (scratchpad's one-repo-18/measure/: before, bb59ce69's platform
  starting its agent daemon; after, the supervisor), the stub but where said, on an M-series Mac shared with other test
  runs (load 6-15; medians of warm rounds, two or three runs each):
  - keystroke to echo in the Terminal view (the page's galaxia, agents.type to agents.terminal, in Chrome, 150 keys):
    1.6 / 1.5 ms before, 1.6 / 1.5 ms after (p90 4.2 / 2.3 -> 2.7 / 2.2); through the supervisor alone, 0.36 ms;
  - an actor's start to a usable pane (POST /api/sessions and /api/terminal answered): 14-20 ms before, 15-29 ms
    after; timed in its parts: the terminal spawned 1.8 -> 2.0 ms, launched 6.9 -> 4.3 ms, the stand-in running 64.0 ->
    63.3 ms, its first words in the page's stream 65.6 -> 65.1 ms -- unchanged, so the page's 0.15-0.25 s stays;
  - the first model call reaching the hook server and its upstream (a stand-in `claude` through the real launch path,
    a dummy upstream): 106-190 ms before, 119-175 ms after (the hook server and the context server's part of it 9-16
    ms both); the first of a kind, its hook server started: 1.31 s -> 0.38-0.43 s (its group's context server is no
    longer started on the call);
  - an event stored (as a hook stores it, through the context server) to the agent's stream woken (the hub Chat's
    backend is woken by): 37-42 ms before, 37-40 ms after;
  - the context server per request: ping 0.1-0.3 ms both; an insert 2.3-5.2 -> 2.1-3.4 ms; a read 3.4-6.6 -> 2.9-6.3
    ms; a rewrite of a few turns 5.2-8.0 -> 6.0-7.6 ms; of a 160 KB history 10-18 -> 15-27 ms, of 1.6 MB 96-99 ->
    103-106 ms (the router forwards a line once it has it whole: 3-6 ms a MB, there and back);
  - builds with several groups at once (rewrites of 20 turns on, 8 a group): one group 11-30 -> 10-13 ms a call; four
    at once 12-16 -> 13-18 ms; the same four in one interpreter, as one shared server would have them, 117-130 ms; eight
    groups of 60 turns at once, 21-49 ms a server per group, 37-58 ms through the router;
  - the agent service restarted under three terminals (`galaxia restart --agents`): the command answered in 0.25-0.39
    s, each terminal typed into and echoing 0.28-0.62 s after it was given, its process the same, the page's stream
    of it going on.
- *ag changed* where this needed it: ag_client.py and ag_client.ts (the context server's socket), ag's server (`build`,
  `gap`), the store's `record_gap` and the manager's, hook_server.py (its own record, its lifeline).

As built (step 19, the log service): **every event write of a Galaxia home goes through one process, the log
service**, on the existing database files (the home's one, ag/context.db; a group's own where a home has none yet:
core's home.py `log_db`) until step 21 makes them one log.db.

- *The log service* (`galaxia/core/log/service.py`, `python -P -m galaxia.core.log.service --home H`): core's, the
  standard library and galaxia.core alone, one per home (run/log.lock), on run/log.sock (0600; core's home.py
  `log_socket`). Its protocol (version 1, the module's doc): JSON lines, requests side by side, each `{"id", "op"}`
  answered by id -- `open` (a file's events side made or upgraded: the schema upgrades of events are here now),
  `declare` (types and their properties: each new property a column of events and, in the same transaction, of the
  file's other tables that carry them, `_made_items` and `_reads` -- core's schema.py SHARED_PROPERTY_TABLES, until
  the split -- and the identity's index made again), `insert` (one request a model call's new events, or a bulk load
  with given times, `bulk`; the identity rule decides a re-send; an event withdrawn and sent again revived in the same
  transaction, its rows answered as `kept`; `add_types`: what an app's events carry declared on the way, the agent
  layer's `events_of` rule), `withdraw`, `counts` (tokens and `counted`, the provider's), `body` and `query` (raw
  reads by row, type or property, the kept rule applied), `follow`, `stats`, `ping`. A request names its database
  (`db`, refused outside the home, or not there: "no database"), and may carry a `tag`, its writer's words
  ({"gatherer"}), told back in `follow` alone.
- *Group commit*: each database has one connection and one writer thread. A write is queued and answered once
  committed -- so a writer reads its own writes the moment it is answered. Idle, it commits at once; otherwise it takes
  what queued during the commit before into the next, each request in a savepoint of its own (one that fails is undone
  alone, answered its error; a request is all or nothing). A commit takes at most 256 requests, 20,000 events and 50 ms
  of work (BOUND): the rest waits for the next, so the write lock is never held long; no request waits for others to
  come. The write lock is waited for 8 s at most (busy_timeout, as before), then the batch is refused. Another
  writer's DDL (an older process during an update) is seen by `PRAGMA schema_version` at each commit's start.
- *`follow`*: a feed of each commit's changes -- "rows" (the last row, the first, how many, their properties, the
  writer's tag), "revived", "withdrawn", "counts", "types" (and the properties new columns were made for: what the
  context server will follow at step 21) -- each follower on a queue of its own (10,000 behind: let go of, it follows
  again). It replaces ag's doorbell for events: under a log service ag's manager rings none for them. The agent
  service follows it (agent_layer/state/live.py's `LogFollower`: rung on its hub as "events" and "counts" of the
  gatherer the writer named, every gatherer rung once each time it follows again), and so does the platform
  (application_layer/server/hub.py's `LogChanges`, where its agents are the home's daemon's: each commit's events
  told to the hub's listeners -- the apps' host, its subscriptions read again -- the agent layer's rings then ringing
  the streams alone). **The second doorbell stays until step 21**: ag's datagrams in ag/listeners/ (store/notify.py,
  heard by the agent service's Listener as before) for what is not the events' -- a read logged ("read"), its counts
  (`record_real_tokens`, and `record_counts`' made items, preamble and left-out parts), a session claimed ("open"),
  the policy's `notify_changed` (builds, tasks, boundary checks) and the Gatherer's model calls ("llm") -- and for any
  writer with no log service (below); the 5 s file check stays beside both.
- *Who writes through it*: ag's store (`ag/ag_harness/store/log.py`): where GALAXIA_LOG_SOCKET names the log service
  of the home ag's is in, every event write of ag's -- `insert` (the manager's `insert_events`: ag's server's `insert`
  and `rewrite` send a request's events in ONE request, each checked here first and only those not stored serialized
  and counted, as before), `insert_at` / `bulk_load` (`bulk`), `withdraw`, `record_counts`' events part (its made
  items', preamble's and reads' parts stay ag's, in its own transaction), declaring (`register_types`: no request at
  all where every type is declared as it says already -- the manager's init on every request asked nothing), and the
  events side's creation and upgrades (`open`, asked only where the file lacks it). The events side's code is core's
  (`galaxia/core/log/store.py`, `schema.py`), and ag on its own -- no log service named, ag's tests -- runs the same
  code on its own connection, as before, the doorbell rung. The context server names the socket for its workers
  whatever spec it was started with; the agent service names it in its environment for what it starts (the context
  server, the hook servers, the harnesses, the context code's commands) and for its own writes. **Writes by group**
  (`galaxia/core/log/writes.py`, core's: the types declared once a process for each database, then the events with
  `add_types` -- a type not declared is, with what its events carry; a property an event carries of its own is
  declared on its type, one the request gives all its events is not, as ag's `events_of` had it -- NoLog for a group
  with no database, LOG_DOWN while the service is down; with no service for the home, the file written by the log's
  code, the doorbell rung) are what both the agent layer and the platform write with: agent_layer/log/writer.py (the
  runtime's facts, an agent's name, the platform's actions; each insert one request, tried again for 30 s while the
  service is down -- facts wait in their order, never lost to its restart; ag's code no longer in it) and **the
  platform's insert path**, apps' `events.insert` and the host's records after its capability check, straight to the
  log service (application_layer/server/events_log.py); AgentAPI's `insert` is gone, and the home's paths it asked (`has_log`, `merged`) are
  core's (`log_db`); EventTypeSpec and PropertySpec are the platform's (app_events.py); AgentAPI's protocol is 4.
  A write the platform cannot get to the service (it restarts) is held and tried again as a group's before its log is
  made (app_host.py). A platform with no log service for its home (a test's, its agent layer in its own process)
  writes the file itself by the log's code and rings the doorbell (core's doorbell.py). AgentAPI keeps `events`,
  `event_body`, `watch_events` and `now`, and the transitional `app_events`: Chat is unchanged.
- *Who starts it*: `galaxia start` through the supervisor, first (`log`: restart always, stop order 1 -- it ends after
  every writer); `galaxia restart`, whatever it restarts, first starts it where it does not run (an update from before
  it), and `galaxia restart --log` starts it again; the agent service starts it through the supervisor too where it
  finds none (core's `ensure`; one the owner started is another client's, refused as "runs already" and waited for).
  An agent service that runs alone (a test's daemon) starts one of its own as its child (--parent: it ends with it).
- *Down*: a writer's call fails at once (the client connects within 0.5 s: LogDown). The context server's worker
  answers a call whose events it could not store `{"error"}` with no context -- built from nothing, the harness's own
  messages sent, said in the group's log; a poll's events are skipped. The agent service's writes try again; the
  platform's are held and tried again.
- *The read schema* (`galaxia/core/log/schema.py`, version 1, `describe()` as data): `events (row_id, inserted_at,
  event_id, event_type_id, payload_json, tokens, text, counted, p_<property>...)`, `event_types (event_type_id, name,
  created_at)`, `event_type_properties (event_type_id, name, required, identifies)`, `_withdrawn (row_id, withdrawn_at,
  read_id)`; the rules: a declared property is the column p_<name>; identity, an event_id with the identifying
  properties (ifnull'd) is one event (the unique index events_id); kept, a withdrawn row is in no read (KEPT); what
  can change, `tokens` and `counted` (and a `_withdrawn` row, deleted as its event is sent again); `tokens` where the
  writer counted none (an app's record), its characters over 4. `check(conn)` says what a file lacks.
- *The query library* (`galaxia/core/log/query.py`): direct read-only reads against it -- a connection (mode=ro),
  columns, type ids and names, the newest row, a row's fields, rows by type, property and order (the service's
  `query`), the withdrawn, counts. Of the 14 agent_layer files' SQL on events, what is the schema's own mechanics
  moved onto it (each type-id and type-name lookup, the newest row, the columns: data.py, events.py, files.py,
  readings.py, home_index.py, placement.py, tail.py, app_events.py), and AgentAPI's `events` / `event_body` read a
  conversation through it (events.py's rows: `conversation_select`, `span` -- one conversation's rows from a row to a
  row, of some types or none of others, by whichever index reads least, as events.py chose -- `fewer_by_type`,
  `one_of`); the files' other queries -- the home index's, data.py's, file readings', each tuned to the indexes and
  naming the agent layer's types -- stay their SQL, read-only against the declared schema, for 19b to take into its
  view and store. **What 19b's view can rely on**: the read schema (its version, its rules: identity, kept, the p_
  columns, what can change); the query library's direct reads (read-only, short) -- `span` / `one_of` /
  `conversation_select` for an agent's events a page at a time and a body whole, `rows` / `count` / `row` / the type
  lookups for the rest, `withdrawn` (the rows taken back, `_withdrawn`, now the log's), `high_water`; and the log
  service's `follow` for each commit's new, revived, withdrawn and counted rows (its writer's tag, the rows' properties:
  the channel), its `query` and `body` where a socket is enough. The model calls are the read log's, the context
  side's: read directly until step 21 attaches it.
- *Live update* (no supervisor restart; agents go on): the new `galaxia` command starts the log service through the
  supervisor's owner token before it restarts anything, so `galaxia restart --agents --context --hooks --web` (in that
  order, one command) applies the step: the log service, then the agent service (it follows the service), the context
  server (its workers write through it), the hook servers, the web server (AgentAPI's protocol 4 on both sides: the
  window between the agent service's restart and the web server's, the two refuse each other, as any protocol change
  does). Writers of the old code meanwhile write the file themselves beside the service (busy_timeout, as before).
- *Measured* (scratchpad one-repo-19/measure/: measure19.py, step 18's harness for both trees, under the supervisor
  with the stub; before origin/main a7282801, after this; an M-series Mac under other test runs): the context server
  per request, insert 2.68 -> 1.82 ms, read 3.31 -> 2.45, rewrite 4.96 -> 4.52; the first model call to its upstream
  129 -> 122 ms (hook and context 10.1 -> 10.0); an event stored to the agent's stream woken 34.9 -> 37.3 ms; builds,
  one group 11.2 -> 8.0 ms a call, four at once 11.7 -> 10.6; under load for 20 s -- four groups rewriting, a long
  session (4,000 events) read whole again and again as Chat's first open reads it, an app inserting every 20 ms --
  rewrite 17.6 -> 15.4 ms (max 118 -> 61), an app's insert 9.6 -> 0.66 ms (max 94 -> 20), Chat's read 7.7 -> 6.6 ms a
  lap (max 143 -> 46), no error either way, the log service's write lock waited 10 ms at most, no commit over 17 ms.
  On a copy of the live database (3.6 GB, its longest session 111,715 events; measure_copy.py: a context worker for a
  scratch group, no platform, no agent, no model): a call's insert 3.47 -> 2.74 ms alone, 5.26 -> 4.89 ms while that
  session's Chat opened for the first time (all its events paged, 7.2-7.7 s), its rewrite (the policy's read of the
  big file) 223 -> 245 ms alone and 238 -> 190 during, the service's commits 4 ms at most. The log service restarted
  under that load (`galaxia restart --log`, 75 ms): no call failed. What the view will read, on the same copy (its
  longest session; measure_view.py, AgentAPI's `events` and `event_body` in-process, two to four runs each, the
  machine shared): a page from the session's start 21-24 -> 21-44 ms on a process's first call (noise: alone, warm,
  22-35 -> 19-30), Chat's first open (the newest 20 turns) 78-110 -> 86-174 ms, warm 64-77 -> 66-94 ms, each page after
  16-28 -> 16-19 ms, the biggest body (650 KB) whole 1.6-2.3 -> 1.6-2.3 ms; an update -- an event stored by the agent
  layer's writer, its follower told, the page after it read -- 5.1-6.6 -> 1.2-2.7 ms (told: 3.9-4.7 ms by the
  doorbell, 0.2-0.3 ms by `follow`).
- *ag changed* where this needed it: store/schema.py and operations.py (the events side core's, through the service
  where one is named), store/log.py (new), the manager (`insert_events`, no doorbell for events under the service),
  ag's server (a request's events in one insert; `{"error"}` while the log service is down).

#### Step 20b: `state/` the reducer alone, the plan

Decided by the user on 2026-11-30, after step 20 lands (it changes `view/`) and before step 21. `state/` and `view/`
have different jobs: `state/` works out what each agent is doing (the reducer, `step(state, event) -> state`, a pure
function replayed against recorded sessions, and its follower keeping every agent's state current); `view/` is how the
outside reads about agents, `status.py` handing out the states the follower keeps. The doing side needs the states too
(watches fire when an agent stops working), given them by `service.py`, as it may not import the view. But most of
`state/` today is not state, so it reads like the view. After this step `state/` is the reducer, its follower and
`tail.py` (the log's events after a row, the follower's input), nothing else:

| Today | Goes to | Why |
|---|---|---|
| `state/records.py` (what was typed, what Esc took back, an agent's newest model calls, its harness; the runtime reads it too) | `store/`, beside the log's record types (`store/log.py`) | reads of the log, not state |
| `state/live.py`'s hub (the home changed, told to the platform's streams) | `view/feed.py` | the view's feed of changes; its doorbell listener and fallback go in step 21 anyway |
| `view/replay.py` (the reducer run over a whole home, a developer's tool) | `state/` | it is the reducer's |

Moves only, nothing rewritten (about 1,000 lines), importers updated; `tests/test_layers.py` gains "`state/` imports
only `model` and `store`". Checked by the Python suite and the old-vs-new comparisons on a read-only copy of the home
(every agent's status, reach and the home read identical); applied with `galaxia restart --agents --context --hooks
--web`, agents kept running, forwarders left where a running process imports a moved module lazily.

As built (step 20b):

- *Moved with `git mv`, nothing rewritten*: `state/records.py` -> `store/agent_records.py` -- the name every importer
  already gave it (`as agent_records`), apart from the model's `records.py` (Agent, Attachment, Watch) and the store's
  `log.py` (the records' types) -- and `state/live.py` -> `view/feed.py` whole: the Hub, the streams' Watch, the
  LogFollower, ag's doorbell Listener and the Fallback (the last two go in step 21), `wake_at`, `watch_processes`.
  Every importer (galaxia/, tests/; none in ag/, application_layer/ or the scripts) and every path written as text
  updated; the packages' docstrings say where each is. The server's schema says "view/feed.py" where it said
  "live.py", so its generated types were written again (the page's, Chat's and the Sidebar's: comments only -- and
  those that had gone stale with phase 5's words since, so `check:types` passes again).
- *`view/replay.py` stays the view's.* It lists the home as the home lists it (the view's home.py `gatherer_actors`
  and `Given`, the runtime's `sessions.stored`) beside the reducer's states -- why phase 5 made it the view's. In
  `state/` it would import the view, which the doing side never does (tests/test_layers.py: no exception list), and
  the runtime. Moving it takes a real change, left to the user: split it (the snapshot against a replay from the start,
  `against_snapshot` and the read-only guard, to `state/`; the listing to the view), or keep it where it is.
- *`state/` is the reducer alone*: step.py, follow.py, tail.py. tests/test_layers.py's
  `test_state_imports_only_the_model_and_the_store`: a module of `state/` imports of Galaxia only the model, the store,
  `state/` itself and the utilities, and of the rest the standard library; listed (STATE_STILL_IMPORTS): step.py's
  harness classes (`harnesses.get`: whether a harness's queue ends with its process, whether its own record ends
  turns) and tail.py's core log queries (`query.high_water`). With records.py gone the runtime imports nothing of
  `state/` (it read records.py alone): the parts' graph is coordination -> runtime -> store, state -> store, the view
  over them. No exception list lost an entry (none named a moved module).
- *The same as before*, old (origin/main a663fc24) against new, on a read-only copy of the live home (VACUUM INTO;
  539 agents, 3.7 GB log; watches disarmed, the stand-in AG_COMMAND), the two platforms served at once on clones of
  the copy (19b-5's live_check.py, with each agent's status kept): every agent's status as the home lists it (539:
  closed 519, idle 20), its `ag actors list --all` and `coordinators` (539), and GET /api/home -- identical, but the
  home's own path (each run's clone). The replay tool on each (`python -m galaxia.agents.view.replay`): 539 agents
  listed and replayed the same, the snapshot's 1,012 states as a replay from the start says, in both.
- *Checked*: the Python suite (1,938 tests, the new rule with them) as on origin/main -- but test_platform_scopes,
  which fails now and then under load on origin/main too (2 of 20 runs there, 4 of 20 here, the same kind: an
  asker's reach read wrong; it passes alone), and test_utils_files' WatchTest (FSEvents in the tool's sandbox);
  ag_tests 1,283 OK; Chat's backend tests (35) and the Chat specs in Chromium (25); the panels' and the compositor's
  typecheck.
- *Live update*: `galaxia restart --agents --context --hooks --web`, the supervisor unchanged, AgentAPI's protocol
  stays 6, no page reload. No forwarder: no process the restart leaves running imports a moved module -- the
  supervisor, the log service and the apps import none, and the agents' hooks and `ag` commands start anew each time;
  the old agent service, in the window between the pull and the restart, has both modules loaded already. A pull
  leaves `state/__pycache__`'s live and records files behind: harmless, Python imports no `.pyc` from `__pycache__`
  without its source. Rehearsed (scratchpad step20b/rehearse/: step 20's rehearsal, and a page's stream checked to get
  a new agent's patch -- through the hub that moved -- before, in the window and after): from origin/main and from
  ac6c61b6 (what the live checkout ran then, so step 20's second part too), the one restart (1.3 s) -- the
  supervisor and the agent's process the same, its terminal echoing and resized, a new agent started in the window
  and after, the stream's patch in 0.05 s each time, the sessions, all ten agents' reach and the home as the Sidebar
  reads it the same, protocol 6 both sides, the edit guard by its old path refusing as the platform said.

#### Step 20c: the agent layer's data model, the plan

Decided by the user on 2026-11-30 and revised the same day after its first phase, the inventory (`concepts.md` in
`galaxia-plans/`, beside the repo: 31 concepts of the agent layer and ag, 28 with more than one definition, 17 with
more than one source of truth), with the user's three decisions below. After step 20b, before step 21 (whose move of ag
lands on what this unifies).

Common practice keeps four kinds of data type apart: the DOMAIN MODEL (the system's nouns, each defined once, no I/O;
code passes these, never rows), REPOSITORIES (the store: each table one owner, its SQL inside, returning domain
objects), WIRE TYPES (what crosses a boundary, versioned, generated from a schema and mapped from the domain
explicitly) and READ MODELS (shapes computed for reading). The log is the truth and state is derived from it by a
reducer: the reducer's state is a domain type. The worst of what the inventory found, ranked: the harness has no single
shape; an agent has no single record (10 definitions, 8 shapes from AgentAPI, its id under 9 names); the built-in
policy owns the event types the agent layer depends on; a group has no type, and "gatherer" is as common as "group";
dicts cross every boundary (33 of AgentAPI's 75 calls answer `object`; about 400 dict-field reads in the agent layer,
357 in the platform); settings are parsed in 7 places; 26 names have two or more meanings; three `Refused`-like error
sets and three doorbells.

**The user's decisions (2026-11-30):**
1. **The agent layer owns the event types.** A catalog, `model/event_types.py`, names every type the agent layer writes
   or reads (the conversation's, the hooks' records, harness facts, runtime facts, platform actions) and their
   properties (`channel`, `cwd`, `kind`, `words`, `action`, `call_id`, `read_id`, `answer_id`, a context source's).
   The adaptors (pi's and opencode's TypeScript from a generated copy), the view, the reducer and the built-in policy
   import it; the policy interface re-exports it; a policy declares which types it reads. Today the conversation's
   type names are defined in the built-in policy's toolkit (`ag_policies/tools/groups.py`, `channel.py`) and
   re-declared in 5 adaptors and the view, so a policy with other type names would break Chat.
2. **The policy interface keeps its shapes:** `Event` (the insert form, its type by id), `Row`, `EventType`,
   `Property` and `TypeIds` are unchanged, and the store translates between them and the domain's. A policy written
   today runs unchanged. Adopting the domain's types there would be a later, versioned change.
3. **"group" in code** wherever "gatherer" means a group (520 identifiers in the agent layer, 461 in ag); its other
   meanings (the context model, a coordinator) take the glossary's words. The policy interface's public names stay
   (decision 2). What lies outside code -- the 14 tables' `gatherer` columns, `gatherers/` and `gatherer.toml`, `AG_*`
   variables, command flags -- is renamed in step 21, with the home move and the `galaxia` command, not here. The words
   the user sees stay ("actor" in the Sidebar, Chat and `galaxia actors`).

**The harness, defined.** A harness is a kind of agent program Galaxia runs (Claude Code, Codex, Antigravity, pi,
opencode). Each is one package, `galaxia/agents/harnesses/<h>/`, exporting one `HarnessPlugin`: `info` and six parts,
each a `Protocol` in `harnesses/contract.py`, versioned like the policy interface.

| Part | What it answers | Used by |
|---|---|---|
| `info` (`model/`'s `HarnessInfo`, data only) | what it is and can do: name, label, mark, terminal or headless, whether Esc takes a message back, asks shown again, where it keeps memory, its saves, how it words a stop or a question | everyone; the view hands it out |
| `launcher` | how to start it: arguments, environment, models, its settings (one dataclass: options, defaults, notes) | runtime |
| `terminal` | its screen and keys: the input box, menus, permission prompts, the keys for an answer, its rename command, headless messages | runtime's drivers |
| `transcript` | its model-call format: which requests are the conversation (not suggestions, recaps, compaction, subagents), the conversation read into parts, titles, recaps, facts derived | hook server, view, state |
| `record` | its own files of a session: where it keeps one, following it (messages queued and sent, Esc), its hooks' reports, renaming, saving memory files | hook server, runtime, coordination |
| `calls` | its context-management side: the adaptor, the hook, its hook servers | context side |
| `files` | its tools that edit files, its own folders, the edit guard's paths | file activity, edit guard, view |

- **Parts may be absent:** a headless-only harness has no `terminal`; pi and opencode, whose context manager runs
  inside them, have no `calls`. Readers go by `info`'s flags, never by probing methods.
- **Each part has a base** with the common behaviour, so a harness writes only what differs.
- **A harness's folder is split by part:** `info.py`, `launcher.py` (today's `launch.py` and its settings),
  `terminal.py`, `transcript.py`, `record.py`, `calls.py` (adaptor and hook), `files.py`. Each constant of today's
  `facts.py` (Claude's is 1,745 lines, mixing screen rules, transcript wording, trust settings and the session
  follower) moves with the code that uses it. Moves, not rewrites. Everything per harness that Chat relies on (mid-turn
  messages, side calls kept out of the conversation, the harness's own texts, questions and plan approvals, permission
  prompts, startup menus, reading the box before typing, Esc, queued messages, background tasks) is in these parts;
  the code that applies them (the reducer, the drivers, the view, Chat's backend) names no harness, as today.
- **Its recordings move beside it,** `<h>/tests/` (today's `tests/chat_runs/<h>-*.json`, `tests/esc_runs/`,
  `tests/fixtures/menus/<h>-*.txt`), and **one conformance test** replays every harness's recordings through the
  reducer and Chat's view, so a new harness, or the user's own, gets the checks the existing ones have.
- **One plugin per harness per process:** `harnesses/registry.py` builds them from settings in every process that
  reads harnesses (agent service, hook server, context worker, edit guard): built-ins by name, the user's own by
  `class = "module:Class"` or `file` + `class`. `register()` goes (it never reached the hook server or the context
  worker). The hooks and adaptors take the plugin's `transcript` and `record` instead of making their own instances
  (today 3 instances of 2 classes per harness). The stub is a swapped `launcher`. `launching.harness_of` (a class by
  name) becomes `registry.get`.
- **An agent's harness is one field,** `Agent.harness`, set by the store when the agent starts or when a model call
  first names it, the default applied once there. Its 6 derivations, its copies (`Terminal.harness`, `ask["harness"]`,
  the reducer's memory) and the 17 `or DEFAULT` fallbacks read it.
- **Members deleted:** `checked_with` and `permission_hooks`; `environment` moves into the launcher's settings;
  `tool_output` and `menu_up/down/enter` become private.
- **The reducer** is given `HarnessInfo` by its follower, which `service.py` hands a lookup, so `state/` stops
  importing harnesses (20b's listed exception). The `state/` rule allows core (`tail.py`'s log queries).
- **The built-in policy** stops importing `galaxia.agents.harnesses`: its edit tools come from the `action` property
  the adaptors already write.
- **One description:** AgentAPI's `Harness`, the view's `harness_info` dict, the platform's `HarnessInfo` and Chat's
  TypeScript become `info` and the wire type generated from it.

**The rest:**
- **`model/` the domain only,** a module per concept, each defined once: `Agent` (with `Role` and `Attachment`),
  `Group`, `Scope`, `Watch`, `Event` (a log row as read: row, type name, at, agent, payload, text, properties) and
  `NewEvent`, the event type catalog, `AgentState` and its values (status, ask, background task, context size),
  `HarnessInfo`; the platform's interfaces in `model/ports.py`. The reducer's state is the domain's `AgentState`, no
  longer a subclass of the wire `ActorState` holding a 37-key dict.
- **One source of truth each:** an agent's role is the store's record, and the `role` log event the policy reads is
  written from it; attachments are the platform's alone (decided by the user 2026-12-01, below); group membership is the log's `group` events (19b), and which groups exist
  one answer, the store's.
- **The store returns domain types only.** `store/home.py` and `own.py` go to core's home paths, `placement.py` to the
  view (a cache of it).
- **No dicts past the store.** pyright runs on `galaxia/agents/` as a test, on each part once it is converted, strict at
  the end.
- **Wire types:** first typed (`session`, `sessions`, `home_records`, `detail`, `agent_now`, the history calls,
  `Event.parts`) and `ActorState` and `AgentNow` merged; then generated from `agent_api.json` into `api/`, the view
  mapping domain to wire. The platform's hand-written copies (about 40 classes of `application_layer/server/models.py`:
  `Session`, `Actor`, `Ask`, `Read`, `HarnessInfo`, `Event`, ...) and Chat's TypeScript are replaced by the generated
  ones. A new protocol version: the usual update, then a page reload.
- **Settings read in one place,** `settings/`: `config.toml` (7 readers today), `gatherer.toml` (6, one scanning
  lines) and `[cli.harnesses]` (4) parsed once into typed settings. The sections keep their names until step 21's home
  move renames them (3.11).
- **One vocabulary,** the inventory's glossary, written into DESIGN.md first: agent, agent id, harness session; group,
  group title; coordinator, role, scope, attachment, watch; event, record, event type, property, log; model call,
  context read, part; build, history task, background task, task; harness, hook, policy, context manager, context model,
  context source; settings, home; status, run phase, ask, agent state; terminal; runtime queue, harness queue, sent
  message; feed. One `ConfigError`, one `Refused`, one `NotWritten`. The doorbells go in step 21, as planned.

**Phases,** each landing on `main` once it passes:
1. The glossary; the renames in code; the event type catalog; the built-in policy's harness import gone.
2. `model/` the domain, the store returning it, one source each for role, attachment and an agent's harness.
3. The harness plugin: the contract, the parts, each harness's files and tests split by part, the registry, the
   conformance test.
4. No dicts past the store, part by part, with pyright.
5. Wire types typed, merged and generated; the platform's and Chat's copies replaced (the protocol change); with it,
   attachments out of the agent layer (below).
6. Settings in one place.

**Attachments: the platform's (decided by the user, 2026-12-01).** Phase 2 found two relations under one name. (1) *May
use*: the agents an app instance's tools are open to -- the app host's `app_attached` / `app_detached` records, several
agents an instance; and access itself is the platform's already, checked at every tool call (`access.py`'s `why`: the
same task, a group-wide app, or the group's coordinator; `tool_gateway.py`, `app_host.call`). (2) *Started for*: an app's
own agent (DocWriter's, Paper news's picker), at most one an instance -- today the agent layer's, the store's `role`
JSON `{"app", "key"}`, used only to label the agent in `galaxia actors` (`reach.py`'s `app_of`) and to re-point it when
groups merge and one group's instance is closed for the other's (`coordination/groups.py`'s `_give_roles`). (2) is
something the agent layer keeps for apps, against the rule that nothing in it is designed for apps, so it moves:
- the app host records an instance's own agent (beside its attachments), and the re-pointing on a merge is its own,
  where it already closes the folded instance (`app_regrouped`, `_folds`);
- `galaxia actors` gets an agent's app label from the platform, as it gets folders (19b);
- the agent layer keeps `role` as coordinator or none: `Agent.attached`, `model/roles.py`'s attachment, `StartSpec`'s
  role naming an app, `runtime/registry.py`'s attach and the store's role JSON go; old rows' role JSON is read once,
  by the home move (step 21), into the app host's records;
- access does not change: an app's own agent may use its instance because the platform puts them in one task
  (`app_agents.py`, `task_links.link`), or the app is its group's, never through the agent layer's role.

Checked as 19b was: the Python suite, AgentAPI conformance, Chat's replay tests, the harnesses' conformance test,
old-vs-new comparisons on a read-only copy of the home (every agent's status, reach, coordinators, the home read, Chat's
view of recorded sessions), and the live update rehearsed with agents kept running. Left to step 15's port of the
platform: the platform's own copy of the store framework (`application_layer/server/store.py`).

As built (step 20c, phase 1: the glossary, "group" in code, the event type catalog):

- *The glossary* is DESIGN.md's "Glossary", after the introduction: one name a concept, and what it is not called.
- *"group" in code*: about 1,000 identifiers of the agent layer and ag renamed by a tool that reads the code -- each name
  by its role (a local, a parameter, a keyword, a definition, an import), an attribute by its receiver, a collision in
  one scope refused (two were: renamed by hand first) -- `store.gatherer()` is `store.group_db()`, `Home.gatherer()`
  `Home.group()`, `sessions.new_gatherer` `new_group`, `store_groups.gatherer_names` `group_names`, `view.home`'s
  `gatherer_actors` `group_agents`; comments and docstrings the same, by their words. Kept, each said why: the policy
  interface's public names (`gatherer_id`, `GathererStore`, `Gatherers`, a policy's constructor's `gatherers`, a
  store's `gatherer`, the `gatherer_guide` option); AgentAPI's wire (`set_defaults(gatherer=)`, the `gatherer` keys of
  the answers -- phase 5); what lies outside code (the columns, `gatherers/`, `gatherer.toml`, `AG_GATHERER`,
  `--gatherer`, the `{gatherer}` of a coordinator's instructions, URLs' `/h/<gatherer>/`); argparse's `args.gatherer`
  (its flag's); the hook classes (`ClaudeContextManager`, ...: running hook servers are found by that name, their
  `--hook`, so a rename would start a second one per harness -- step 21's restart renames them); and the platform's
  (`application_layer/`, the testing harness's `GATHERER` its app repositories import). The coordination part,
  `crew`, is `coordination` (`parts.coordination`; `Scopes.coordinators`, `coordinator_name`); the coordinator's
  instructions `coordination/coordinator.md` -- `gatherer_agent.md` beside it a link to it, for an agent service started
  before the update (it reads that name for each coordinator's run until the restart; deleted at step 21), and the
  home's own copy keeps its name (`<home>/agent_layer/gatherer_agent.md`: step 21's move).
- *The event type catalog*, `galaxia/agents/model/event_types.py`: the conversation's types, what an agent is told,
  the hooks' records, the harness's facts, the runtime's facts and actions, coordination's records, the platform's and
  the app host's, every record (RECORDS, in the order the store's SQL had them) and every property, with ACTION_EDIT.
  Named from there by the adaptors (claude, codex, agy: OUTPUTS is CONVERSATION), the hooks' records (records.py's
  RECORDS: HOOK_RECORDS and the harness's facts), `harnesses/base.py`'s Facts, the store's log.py, the runtime's facts
  and actions, the reducer, coordination's and the store's group and role records, the view, the context sources' marks,
  ag's server and merge, and the built-in policy's toolkit (groups.py, channel.py, cwd.py, poller.py, events.py,
  parallel_sessions.py). The policy interface re-exports it, `ag.ag_interface.event_types`, and gains one optional
  declaration, `Policy.reads` (the records a policy reads besides its own types; the built-in's: group, role): its
  shapes -- Event, Row, EventType, Property, TypeIds -- unchanged. pi's and opencode's TypeScript import
  `harnesses/event_types.gen.ts`, generated (`python -m galaxia.agents.model.event_types --ts`), and so does ag's
  `adaptor.ts`. tests/test_event_types.py: the copy current, no module's top naming a catalog type again (but
  `galaxia/utils/files/mentions.py`: a utility imports nothing of Galaxia), the records every type but the
  conversation's and what is told, the built-in policy's types the catalog's and its imports none of a harness.
- *The built-in policy imports no harness*: a call of a harness's editing tool is one whose `action` property is
  `ACTION_EDIT`, as its adaptor read it by its harness's rules; its path argument by the editing tools' keys
  (`EDIT_PATH`: the five keys `get_edit_patterns` found). Found as it was built: pi's and opencode's TypeScript
  adaptors set no `action` -- they now set it on a call of their editing tools (pi's edit, write; opencode's edit,
  write, multiedit), the property ag's server declares on the type as it first sees it. The same answers on the live
  home: every tool call there since row 31,015 carries `action` (none of pi or opencode). Tests of a Claude Code
  `Edit` sent as a codex item now give it its `action`, as Claude Code's adaptor would.
- *Three fixes with it* (a diagnosis of test_platform_scopes' flake): `Reacher.asker` took a session whose id STARTS
  with the asker's (`--as <start>`) before the asker's whole id among the groups' agents -- a log-only agent c5 taken
  for a coordinator session c5000000-... -- now a whole id among the sessions, then among the groups' agents, then a
  start (a test makes that collision); the platform's `folders/coordinators.follow` one at a time (its own lock: an
  older tree's scopes could be set after a newer one's, and kept by `_known`; a test interleaves two, failing without
  it); the scopes test waits for a headless agent's pid to clear as its process exits.
- *The same as before*, old (origin/main ff74303d) against new, on a read-only copy of the live home (VACUUM INTO; 539
  agents, 3.7 GB log; APFS clones for each tree, watches disarmed, the stand-in AG_COMMAND): every agent's status
  (539: closed 519, idle 20), its `ag actors list --all` and `coordinators` (539), and GET /api/home -- identical but
  the home's own path; Chat's view of 40 sessions (the 8 longest, 32 at random) and AgentAPI's first page of each one's
  events, identical. The Python suite (1,948 tests: ten new) as on origin/main -- WatchTest alone fails, FSEvents in the
  tool's sandbox, on both; ag_tests 1,285 OK and the TypeScript plugins' 52; Chat's backend 35 OK.
- *Measured*, old then new, alternating, the machine shared: the home read with nothing kept, warm, median of five
  12.6 / 10.3 s -> 6.4 / 6.4 s (noise: the same reads); an agent's start to a usable pane 9.7 / 19.9 / 21.4 ->
  15.9 / 14.0 / 21.2 ms (median of ten each run), an event stored to its stream woken 41.8 -> 41.6 ms; Chat's view of
  the 40 sessions 24.7 -> 24.7 s.
- *Live update*: `galaxia restart --agents --context --hooks --web`, the supervisor unchanged, no page reload (AgentAPI
  6, its definition's words only; no TypeScript of a page or panel). Rehearsed (scratchpad step20c/rehearse/:
  20b's, and a coordinator agent started in the window): origin/main on a scratch merged home, an agent in a terminal;
  the tree replaced in place; in the window the old service started an agent and a coordinator agent (its instructions
  read by the old name) and their terminals echoed; the one restart (0.95 s): the supervisor and the agent's process
  the same, its terminal echoing and resized, a new agent started and resized, the sessions, all ten agents' reach and
  the home as the Sidebar reads it the same, a page's stream told of a new agent in 0.04-0.05 s before, in the window
  and after, the edit guard by its old path refusing as asked.

As built (step 20c, phase 2: model/ the domain, one source each):

- *The domain, a module per concept* (`galaxia/agents/model/`): agent.py (AgentId, Agent, Attachment, Driver, the
  coordinator's role, the variables that tell an agent's shell its agent and platform, DEFAULT_HARNESS and
  `harness_or_default`), group.py (Group, ALONE), scope.py, watch.py, event.py (Event, NewEvent), state.py (the
  reducer's AgentState and its Memory -- 36 named fields, a snapshot's JSON keys unchanged -- StatusCode, Ask, Failing,
  BackgroundTask, ContextSize), plain.py (the Base every domain and wire type has: `to_dict`, `from_dict`), ports.py
  (application.py and contributions.py merged: what the platform gives the agent layer). types.py is the wire's, its
  types the domain's where they are the same.
- *The reducer's state is the domain's*: AgentState, its memory a Memory read by attribute (`m.queue`, not
  `m["queue"]`); the snapshot kept in agent.db is the same JSON, read back by `from_dict`, and one an older reducer kept
  is read again from the start, as before (`of_this_reducer`). First built with `dataclasses.replace` and `fields()` it
  stepped 7.0 -> 10.5 us an event, and the home read with nothing kept took 5.6 -> 8.9 s; `Memory.copy` (a
  shallow copy, as the dict's was) and each dataclass's fields named once made it 6.6 -> 6.6 us.
- *One source each.* An agent by its id: the store's `agents.named` (a whole id or the id it was started under among
  the sessions, then a whole id among the groups' agents, only then a start: phase 1's rule), which `Reacher.asker` and
  the watches use, and `agents.aliases` (an id it was started under) for the scopes. The default harness: the model's
  `harness_or_default`, read by every place that had a fallback of its own. The home's paths: `galaxia/core/home.py`
  (the store's home.py and own.py merged; the agent layer's folder and database, the coordinator's instructions
  file). Placement -- which group an agent is shown in -- is the view's (view/placement.py), coordination reading the
  store's groups (`store/groups.py`'s `now`, `members_in`). AgentAPI's `Task` is `BackgroundTask` (the definition's
  name; the wire and protocol 6 the same).
- *Stopped on, for the user* (the plan and the code disagree):
  - *An attachment, one source*: the store keeps one `attached` an agent, but an app instance attaches several agents
    (the app host's instances, each with its agents): one field cannot say that. Left as it is. Decided: attachments
    are the platform's, moved in phase 5 ("Attachments: the platform's").
  - *An agent's harness, one field set by the store*: an agent started in a terminal (`ag claude`) has no store row,
    only its log -- a single stored field means making rows for those, which changes the sessions the registry lists.
    Done short of that: the default applied in one place, and an adopted agent's row given its log's harness.
  - *The role, one source*: already so -- coordination's role record is written from the store's role.
- *The same as before*, old (origin/main 2cdc2597) against new, on the live home's copy: every agent's status (539),
  its reach and coordinators, GET /api/home but its path, what changed in the home after a write (12 parts), Chat's
  view of the 40 sessions and their first pages: identical. The Python suite 1,955 OK (seven new:
  tests/test_model_domain.py), ag_tests 1,285 OK.
- *Measured*, old then new, alternating, the machine shared: the home read with nothing kept, warm, median of five,
  9.7 / 8.7 s -> 7.3 / 7.2 s; an agent's start to a usable pane, median of ten a run, 14.9 / 13.9 / 17.2 ->
  17.2 / 13.3 / 14.8 ms; Chat's view of the 40 sessions 21.2 -> 21.1 s.
- *Live update*: as phase 1's, `galaxia restart --agents --context --hooks --web`, no page reload (AgentAPI 6).
  Rehearsed as phase 1's: in the window the old service started an agent and a coordinator agent and their terminals
  echoed; the restart (1.15 s) kept the supervisor and the agent's process, its terminal echoing and resized; a new
  agent started and resized; the sessions, the ten agents' reach and the Sidebar's home the same; a page's stream told
  of a new agent in 0.04-0.07 s before, in the window and after; the edit guard by its old path refusing as asked.

As built (step 20c, phase 3: the harness one plugin):

- *The contract*, `harnesses/contract.py` (VERSION "1"): HarnessPlugin, its `info` (`model/harness.py`'s HarnessInfo,
  data alone) and six parts, each a Protocol of what its readers use of it. Each part has a base in base.py (InfoBase,
  LauncherBase, TerminalBase, TranscriptBase, RecordBase, CallsBase, FilesBase) and `Harness` is them together.
  Deleted: `checked_with` and `permission_hooks`; `tool_output` and `menu_up/down/enter` are private.
- *Each harness's folder split by part*, moved by a tool, not rewritten: each member of its facts.py's class to its
  part's module, each other definition with the code that uses it (the first part whose members reach it; imports run
  one way: info, files, transcript, record, terminal, launcher, calls). Claude's 1,745 lines are info.py 32, files.py
  55, transcript.py 1,043, record.py 431, terminal.py 219; codex's 1,116 and agy's 745 the same way; launch.py's body
  and the class's settings (defaults, their notes, its environment) launcher.py; its adaptor and hook by name calls.py.
  Each class is its parts' classes together (`class Claude(ClaudeLauncher, ClaudeTerminal, ClaudeRecord,
  ClaudeTranscript, ClaudeFiles, ClaudeCalls, ClaudeInfo, Harness)`; ClaudeCode, Antigravity, OpenCode its old names).
  pi and opencode have no `calls` (their context manager runs inside them: calls.py names their TypeScript adaptor,
  which a launch checks a policy against), and no terminal.py, transcript.py or record.py: the bases' are theirs.
- *launch.py stays as it was* until step 21. An agent service started before the update imports it at its first
  launch of a harness in the window before its restart, with the old base.py and facts.py it has loaded -- beside
  which launcher.py cannot load. Shown by an old process with the tree replaced under it, each harness launched: with
  launch.py a forwarder to launcher.py all five failed (ImportError: no LauncherBase); with it as it was, all launched
  (agy refusing, as it does, without a Gemini key). Nothing else imports it.
- *Recordings beside each harness*: `<h>/tests/chat_runs/`, `esc_runs/`, `menus/` (claude's, codex's; agy's menus).
  tests/test_harness_conformance.py: each harness a plugin of the contract, a part present as its info says; one
  plugin a harness a process (the adaptor's and the hook's the registry's instance); a harness of the user's own named
  by its settings; each part's base; every run replayed through the reducer and Chat's view, moment by moment,
  passing Chat's checks; every screen a terminal drew as it started read as a menu.
- *The registry*, `harnesses/registry.py`: one plugin a harness a process -- the built-ins by name, the user's own by
  its settings (`class = "module:Class"` or "file.py:Class", or `file` and `class`). `register()` is gone (the toy
  harness of tests/test_harness_untouched.py is now named in its home's settings, and still listed, started headless
  and drawn) and so is `launching.harness_of` (`registry.instance`). The hooks and adaptors take the registry's
  instance -- one a harness, where each made its own -- and the view's description of each harness is its plugin's
  info; the tables made as modules load (the harnesses' own folders, memory folders, session variables) read the
  registry, so a harness of the user's own is in them too. The stub is a swapped launcher (`StubLauncher`).
- *The reducer names no harness*: it is handed each harness's info by a lookup (step.py's `Lookup`) -- the follower's,
  which service.py gives it (`registry.info`), and the view's reads -- so tests/test_layers.py's list of what `state/`
  imports besides the model, the store and core is empty. The name clash: the store's `agent_harness` (an agent's, by
  its records) and the view's `harnesses_of`.
- *Not here*: AgentAPI's `Harness` and Chat's TypeScript description become the info's wire type in phase 5; an agent's
  harness as one stored field is phase 2's question for the user.
- *The same as before*, old (origin/main 9fe45b4a) against new, on a new read-only copy of the live home (539 agents):
  every agent's status, its reach and coordinators, GET /api/home but its path, what changed after a write, Chat's
  view of the 40 sessions and their first pages: identical. The Python suite 1,962 (seven new) as on origin/main, but
  for WatchTest (FSEvents in the tool's sandbox) and, once under the suite's load, a coordination test that passed
  alone five times on each tree; ag_tests 1,285 OK, the TypeScript plugins' 52 OK.
- *Measured*, old then new, alternating: Chat's view of the 40 sessions 20.7 -> 17.3 s; an agent's start to a usable
  pane, median of ten a run, 15.0 / 15.0 / 18.7 -> 15.4 / 17.5 / 16.9 ms; the home read, warm, 4.5 / 9.8 -> 9.2 /
  5.5 s -- its time sqlite's reads of each tree's own clone of the 3.7 GB log (13,041 statements a read in both, the
  Python of it under a second), so as quick.
- *Live update*: as phases 1 and 2, `galaxia restart --agents --context --hooks --web`, no page reload (AgentAPI 6).
  Rehearsed the same way: in the window the old service started an agent and a coordinator agent, their terminals
  echoing; the restart (1.02 s) kept the supervisor and the agent's process; the rest the same as before, a page's
  stream told of a new agent in 0.04-0.05 s. (The rehearsal's agents run on the stub, whose launch the old service
  has loaded; the window's real launches are the simulation's above.)

As built (step 20c, phase 4: no dicts past the store -- landing 1, pyright and model/ and store/):

- *pyright, a test*: `pyright==1.1.414` in a `dev` extra (CI's Python job installs `.[platform,dev]`);
  pyproject.toml's `[tool.pyright]` names the parts checked -- each once it passes domain types alone, `strict` where
  it allows -- and tests/test_types.py runs it (skipped where pyright is not installed), checks the pinned version
  runs, and that a file of a strict part checked less says why (`# pyright: standard`, then its reason). A dataclass
  field's empty list or dict is plain.py's `new_list` / `new_dict`: `list` and `dict` themselves, typed (`list[str]`
  as a factory cost a field 130 ns a record). Checked: model/ and store/, strict -- but model/roles.py, standard: an
  app's attachment as a role says it, held for the user's decision on where attachments live.
- *The store's functions annotated* (its connections, a fact (type, payload), a row as `rows_of` keeps it).
- *A fix with it*: the log's identity index (core/log/schema.py's `events_index`) is checked and made under the
  write lock -- in the caller's transaction, else one of its own (BEGIN IMMEDIATE). ag on its own (no log service
  named: a process without GALAXIA_LOG_SOCKET) made it outside any transaction, its check, DROP and CREATE each a
  statement of its own, so a writer that made it between them (writes.py's, or the log service's) had ag's CREATE
  fail "index events_id already exists" -- in the suite, test_platform_actions' new group's first action (its
  writer's thread) beside the test's own `manager.init`. In a home under the supervisor every agent-layer process
  names the log service, which writes each database from one thread under BEGIN IMMEDIATE: only an `ag` run by hand
  on the home without the socket, as a group's database is first made, could meet it. A test forces the
  interleaving (tests/test_log_core.py) and fails without the fix.
- *The same as before*, old (origin/main 209f05d5) against new on a read-only copy of the live home (539 agents): every
  agent's status, its reach and coordinators, GET /api/home but its path, what changed after a write, Chat's view of
  the 40 sessions and their first pages: identical. The Python suite 1,966 (four new) as on origin/main -- the load's
  flakes alike on both (TerminalTest, runtime_runners' CloseTest, passing alone on both), WatchTest (FSEvents in the
  tool's sandbox), and test_platform_groups' coordinator over everything, a race of the coordination's own (its role
  record marked by its start's thread and by `set_scope` at once: 1 in 6 alone on origin/main); ag_tests 1,285 OK.
- *Measured*, old then new: the home read, warm, median of five, 13.8 / 10.9 -> 7.4 / 8.5 s (the machine's load:
  the same reads); an agent's start to a usable pane, median of ten a run, 9.7 / 18.5 / 14.3 -> 9.0 / 10.1 / 20.5 ms;
  Chat's view of the 40 sessions 18 -> 19 s; the reducer 6.0 / 6.0 -> 6.1 / 5.9 us an event.
- *Live update*: `galaxia restart --agents --context --hooks --web`, no page reload (AgentAPI 6). Rehearsed as phase
  3's: in the window the old service started an agent and a coordinator agent, their terminals echoing; the restart
  (1.1 s) kept the supervisor and the agent's process; the sessions, the ten agents' reach and the Sidebar's home the
  same; a page's stream told of a new agent in 0.04-0.05 s. And an old process, the new tree swapped in under it,
  launches every harness as before the swap.

As built (step 20c, phase 4: no dicts past the store -- landing 2, the runtime's listing and coordination; the rest, the plan):

- *The runtime's listing*: the registry's `list`, its runners' commands and `sessions.stored` answer the model's
  `Listed` -- the store's Agent and, where the runtime is asked, `Running` (its queue, terminal, process, the last
  answer typed (`Answered`), the sends from Chat (`SentMessage`)). The wire is the view's: view/agents.py's
  `session_of` makes AgentAPI's `session` and `sessions` of one, field for field as before, and the home's records
  carry it. The store's one id lookup (`agents.named`, `aliases`) takes Agents. A coordinator is one by its role as
  AgentAPI says it (`Agent.said_role`: an app's attachment takes its place), as before; the runtime's facts are made of
  the Agent's fields.
- *Coordination*: the view's Records (a Protocol coordination names) hands it the home's agents as the model's
  `HomeAgent` (model/home_agent.py: its id, its row where started here, harness, folder, status, name, what it was
  asked, recap, latest activity; the group it was found in, a coordinator's label, whether it asks) and an agent's
  latest turn as `LatestTurn`; its reach, finds, sends, starts and watches read them and say `ag actors`' answers as
  before. pyright: coordination/ strict -- but groups.py, standard (its agents' roles give and read an app's
  attachment: held).
- *Dict-field reads* (concepts.md Appendix C's 13 keys, outside tests), origin/main 209f05d5 -> now: coordination
  138 -> 5, view 123 -> 86, store 31 -> 24, api/local 16 -> 3, runtime 12 -> 7, state 38 -> 38, model 13 -> 13,
  context 6 -> 6 (harnesses' 60, format parsing, left out as before). Left in coordination: the attachment's
  (groups.py's `_app_agents`) and the envelope's text read back (messages.py, reach.py's `unwrapped`); in model: the
  wire's (`AgentNow.from_record`, `Agent.from_session`, which the platform and the tests make values of) and
  roles.py (held). pyright now: model/, store/, coordination/ checked, strict (but the two held files, standard).
- *An app's own agent, left as it was* (the platform's from phase 5: "Attachments: the platform's"): model/agent.py's
  `attached` / Attachment, model/roles.py (`role_of`, `parse`), the store's role JSON split (store/agents.py's `_split`)
  and `attach`, coordination/groups.py's `_give_roles` / `_own_agents` / `_app_agents` (`_app_agents` given the store's
  agents as the wire says them, `Agent.session()`, its code as it was), reach.py's `app_of` (given its row as the wire
  says it), runtime/registry.py's `attach` and `set_role` -- not typed strictly: going.
- *Not done: the plan for the rest of phase 4*, each a landing as these:
  - state: the reducer's events typed (tail.py's dicts as the model's Event, `read_id`, `answer_id`, `hand_back` its
    properties -- measured against its 6 us an event); the runtime's row given to `as_read` as a Listed (the view
    keeping each record's Listed beside it; the recorded runs' and test_state_step's partial rows made Listed); the
    Memory's nested dicts (calls, asks, tasks, queue, session, turn) dataclasses, a snapshot's JSON unchanged.
  - view: the home read on read models (agents_of's and home_index.py's records made by the store, with_started and
    with_states filling them, the wire dict made once at the end); agent_records' answers typed (its replies, the
    answers given, what the user typed, the reads withdrawn, what Esc took back); the view's SQL (agents_of,
    has_conversation, process_of, names_of, app_records) the store's. The home read's time the measure.
  - runtime: the asks and choices typed at AgentAPI's edge; the supervisor's listings (held.py), jobs; pyright
    standard first (44 errors on origin/main: Optional narrowing; the held and pty drivers needing one Protocol).
  - context/, api/local/, service.py; each part into `[tool.pyright]` as it passes.
- *The same as before*, old (origin/main 237520ce) against new, on the live home's copy (539 agents): every agent's
  status, its reach and coordinators, GET /api/home but its path, what changed after a write, Chat's view of the 40
  sessions and their first pages: identical (but the database's newest row, rows the comparisons' own platforms put in
  their clones). The Python suite 1,966 OK; ag_tests 1,285 OK; Chat's backend 35 OK. The tests that read the runtime's
  rows read the wire through `session_of`, and their stand-ins of the registry list Listed (tests/session_rows.py).
- *Measured*, old then new, alternating: the listing and its wire for 539 agents (the Python of it, the home read's
  part) 0.47 -> 0.48 ms -- first built 0.93 ms, a Running each, now one shared for an agent the runtime runs nothing
  for; the home read, warm, median of five, 6.55 / 10.22 -> 6.58 / 10.66 s, its CPU 3.07 / 3.63 -> 3.11 / 3.63 s
  (the noisier runs before: 3.7-12.3 s on either, sqlite's reads of each tree's own clone); an agent's start to a usable pane, median of ten a
  run, 19.3 / 20.3 / 21.1 -> 19.5 / 20.9 / 20.4 ms; Chat's view of the 40 sessions 22 -> 20 s; the reducer, untouched,
  6.0 -> 6.0 us an event.
- *Live update*: `galaxia restart --agents --context --hooks --web`, no page reload (AgentAPI 6: its wire as before).
  Rehearsed as landing 1's: in the window the old service started an agent and a coordinator agent, their terminals
  echoing; the restart (1.22 s) kept the supervisor and the agent's process; the sessions, the ten agents' reach and the
  Sidebar's home the same; a page's stream told of a new agent in 0.04-0.05 s; the edit guard by its old path
  refusing as asked. An old process, the new tree swapped in under it, launches every harness as before the swap and
  imports every module of galaxia/agents it had not loaded.

As built (step 20c, phase 4: no dicts past the store -- landing 3, state, the runtime and the edges; the coordinator's role record):

- *The reducer's events typed*: tail.py reads the log's events as the model's Event -- its row, type, at, agent,
  payload, text, and of its properties `read_id`, `answer_id` and `hand_back` (one shared, read-only NO_PROPERTIES
  where it has none of them) -- and the reducer steps on them; the clock's tick (`tick`) and the facts a read gives it
  (`row_facts`) are Events of no row. Event is a slots dataclass, not frozen: frozen, its per-field
  `object.__setattr__` made the live copy's 800,000 events a quarter slower to make (0.79 -> 1.00 s), slots 0.78 s.
- *The runtime's row given to `as_read` as a Listed* (the store's Agent and what the runtime holds of it now): the
  view keeps each record's Listed beside it (status.py's `with_states` takes {agent: Listed}, `with_state` its
  `listed`); the recorded runs' and test_state_step's rows made Listed (tests/session_rows.py's `listed`).
- *The runtime*: what an agent asks and the answer typed at AgentAPI's edge (the model's ask.py: Asked -- its id,
  kind, harness, when, its call, whether its turn goes on, a dialog's title, question and options, and the view's
  description of it, which its harness reads its keys from -- and Choice, what the page gave and a menu's `pick`);
  answers.py, the runner and the registry take them (the wire still the ask's id and a choice as JSON). A model job
  is the model's Job (job.py; AgentAPI's `job` its `to_dict`, the same keys). The supervisor's listings are held.py's
  Listing (its name, pid, state, when it started, and its labels: kind, session, screen, since, where its stdout was
  read to, a headless agent's way). The headless driver's process is one Protocol (headless.py's Process: its pid,
  stdin, stdout, poll, wait, terminate, kill) for a Popen with pipes and the supervisor's HeldProc; the held
  terminal's `bind` returns itself (Self), so a runner's terminal is a Terminal either way.
- *pyright*: state/ strict (the Memory's nested records -- calls, asks, tasks, queue, session, turn -- still dicts, the
  snapshot's JSON, read through typed locals); runtime/, context/, api/local/ and service.py standard, each in
  `[tool.pyright]` and its reason in pyproject.toml's `[tool.galaxia.types.standard]` (tests/test_types.py: a part
  checked is strict or says why). Strict on them would be, at this landing: runtime 398 errors, context ~490, api/local
  81 (most of them the view's untyped reads it answers), service.py ~130 -- the runtime's from the harnesses' and the
  supervisor's JSON, read where they are used.
- *Dict-field reads* (concepts.md Appendix C's 13 keys, outside tests), origin/main 2d3cad86 -> now: state 38 -> 29
  (the records' payloads, as the hook and the harness's record wrote them, and the Memory's records), runtime 7 -> 1,
  api/local 3 -> 2, context 6 -> 6 (its sockets' JSON), model 13 -> 14 (Asked made of the view's description).
- *The coordinator's role record, a race* (test_platform_groups' coordinator over everything, failing 3 in 12 alone on
  origin/main, and once in its suite run): a coordinator's start puts its role record in from a thread of its own
  (`_mark_roles`, "before its first call"), and the platform, as it starts one over several groups, sets its scope at
  once (folders/coordinators.py's `start`, then `follow`, then AgentAPI's `set_scope`), which puts it in again. Each
  read the scopes, compared with what was last put in (`marked`) and wrote, with no lock between: the start's thread,
  having read the scopes before `set_scope` set them (`reads: []`), wrote after `set_scope`'s record (`reads: [a, b]`)
  -- the channel's latest role record read no group. A user hits it starting a coordinator over everything, or over a
  folder of several groups, from the Sidebar (the start's thread asks the platform for the groups' titles over the
  socket as it builds its record, which widens the window): the coordinator agent's role and its scope are right (the
  store's, which its reach, `ag actors` and the Sidebar read), but its policy shows it none of the groups it
  coordinates -- its first model call, if it comes in the window, built without their requests -- until the watches'
  next look (`_run`, every 3 s, writes the record again: with no watches, never), and its context keeps notes of its
  reads changing back and forth. Fixed at the cause: `_mark_roles` runs one at a time (`marking`), its read of the
  scopes, its comparison and its write of one moment. tests/test_platform_groups.py's
  `test_a_coordinator_s_role_record_says_its_scope_whichever_marks_it_last` holds the start's thread after its read
  of the scopes while `set_scope` runs, and fails without the fix; the flaky test passed 30 of 30 alone with it.
- *The same as before*, old (origin/main 2d3cad86) against new, on a new read-only copy of the live home (539 agents,
  800,000 events): every agent's status (closed 519, idle 20), its reach and coordinators, GET /api/home but its path,
  what changed in the home after a write (12 parts), Chat's view of the 40 sessions and their first pages: identical.
  The Python suite 1,969 (three new) as on origin/main -- WatchTest (FSEvents in the tool's sandbox), and the load's
  flakes, TerminalTest and runtime_runners' CloseTest, passing alone; origin/main's run had the race's failure
  besides --; ag_tests 1,285 OK, the TypeScript plugins' 52 OK, Chat's backend 35 OK.
- *Measured*, old then new, alternating: the reducer 5.8 / 6.3 / 6.0 / 6.1 -> 5.7 / 5.5 / 5.9 / 5.9 us an event, a
  replay of the copy's log 4.35 / 4.70 / 4.10 / 4.39 -> 3.88 / 5.28 / 4.26 / 4.18 us of CPU an event (its wall time
  sqlite's reads: 3-9 us); the listing and its wire for 539 agents 0.50 -> 0.49 / 0.50 ms; the home read, warm, median
  of five, 12.8 / 4.6 -> 8.3 / 3.7 s, its CPU 3.90 / 2.88 -> 3.49 / 2.67 s; an agent's start to a usable pane, median
  of ten a run, 14.4 / 18.9 / 19.9 -> 9.2 / 19.3 / 16.5 ms; Chat's view of the 40 sessions 19.9 -> 20.6 s.
- *Live update*: `galaxia restart --agents --context --hooks --web`, no page reload (AgentAPI 6: its wire as before).
  Rehearsed as landing 2's: in the window the old service started an agent and a coordinator agent, their terminals
  echoing; the restart (1.29 s) kept the supervisor and the agent's process, its terminal echoing and resized; the
  sessions, the agents' reach and the Sidebar's home the same; a page's stream told of a new agent in 0.04-0.09 s; the
  edit guard by its old path refusing as asked. An old process, the new tree swapped in under it, launches every
  harness as before the swap and imports every module of galaxia/agents it had not loaded (the new model/ask.py and
  model/job.py among them).
- *Not done: the rest of phase 4*, each a landing as these (the plan above, what is left of it):
  - agent_records' answers typed (its replies, the answers given, what the user typed, the reads withdrawn, what Esc
    took back), and view/ into `[tool.pyright]`, standard (38 errors at this landing: Optional narrowing, a JSON
    object read as one) -- done in landing 4, below;
  - the home read on read models: the records `agents_of` and home_index.py's `_agent` make (a dict a channel, some of
    its keys there only sometimes: `since`, `holder`, `watch`), filled by `with_started` and `with_states`, as the
    store's typed records, the wire dict made once at the end -- field for field, a key's absence kept; the view's SQL
    (`agents_of`, `has_conversation`, `process_of`, `names_of`, `app_records`) the store's with it. The home read's
    time the measure. Then view/ strict.
  - the Memory's nested records (calls, asks, tasks, queue, session, turn) dataclasses, a snapshot's JSON unchanged:
    `Memory.copy`'s shallow copies and `dict(c, done=True)` steps written for them (the reducer's 6 us an event: phase
    2 found `dataclasses.replace` 50% slower).
  - strict on runtime/, context/, api/local/ and service.py: the harnesses' answers (`headless_event`,
    `answer_keys`'s dicts) and the supervisor's and the context sources' JSON read into types where they come in.
  - api/ outside local/ (calls, client, wire, loopback, callbacks) and harnesses/ into `[tool.pyright]`.

As built (step 20c, phase 4: no dicts past the store -- landing 4, the store's agent records; the view checked):

- *The store's agent records typed* (store/agent_records.py answers the model's records.py): the replies no call has
  carried back (Reply), the calls hung up on and what became of the message each carried (HungUp), the message Esc
  took back (TakenBack), a channel's newest reads and how their calls failed (NewestRead), what the user wrote as it
  worked or sent between turns (Typed), and the answers the platform gave what an agent asked (the model's Answered,
  as the runtime keeps them). The view and the runtime read their fields; the home's and Chat's reads hand out the same
  JSON (TakenBack's `to_dict`, Typed's `said` -- `chat` only where it is Chat's -- Answered's `said`).
- *pyright*: view/ in `[tool.pyright]`, standard (Optional narrowing; a JSON object read as one: store/log.py's `obj`),
  its reason said; strict waits on its read models.
- *Dict-field reads*: store 24 -> 22, view 86 -> 85 (the home's records are still dicts: its read models are the plan
  of landing 3's note).
- *The same as before*, old (landing 3, origin/main 94fcdabb) against new, on the live home's copy (539 agents): every
  agent's status, its reach and coordinators, GET /api/home but its path, what changed in the home after a write (12
  parts), Chat's view of the 40 sessions and their first pages: identical. The Python suite 1,969 as on origin/main --
  the load's flakes, TerminalTest and runtime_runners' CloseTest, passing alone --; run again on a quiet machine, one
  after the other, 2d3cad86 446 s (the race failing once more, in FoldersInHomeTest) and this landing 459 s (WatchTest
  alone, FSEvents in the tool's sandbox); ag_tests 1,285 OK, the TypeScript plugins' 52 OK, Chat's backend 35 OK.
- *Measured*, old then new, alternating: the home read, warm, median of five, 7.8 / 6.5 -> 7.5 / 7.8 s, its CPU 3.39 /
  3.19 -> 3.28 / 3.46 s; an agent's start to a usable pane, median of ten a run, 13.8 / 13.2 / 13.7 / 15.9 / 18.0 /
  17.1 -> 19.9 / 15.6 / 19.1 / 13.0 / 13.8 / 13.5 ms (the second of each pair the slower, whichever tree: the
  medians 14.8 and 14.7); the listing 0.49 / 0.47 -> 0.47 / 0.47 ms; the reducer 5.9 / 5.4 -> 5.7 / 5.7 us an event;
  Chat's view of the 40 sessions 19.5 -> 18.6 s.
- *Live update*: as landing 3's, `galaxia restart --agents --context --hooks --web`, no page reload (AgentAPI 6).
  Rehearsed the same way: the restart (0.84 s) kept the supervisor and the agent's process, its terminal echoing and
  resized; the sessions, the agents' reach and the Sidebar's home the same; a page's stream told of a new agent in
  0.04-0.05 s; the edit guard by its old path refusing as asked; an old process, the new tree swapped in under it,
  launches every harness as before the swap and imports every module it had not loaded.

As built (step 20c, phase 5: part A, the wire typed, no shape changed):

- *Every answer a type of the data*: agent_api.json describes what each of AgentAPI's 75 calls answers -- none
  `object` any more. A new kind of record, a DICT RECORD (`"dict": true`): a JSON object read as the object it is, its
  fields in the order its answer gives them, a field that is sometimes left out marked `"optional": true` (never null
  unless its type says so: `since`, `holder`, `watch`'s neighbours, a session's runtime fields, an ask's kinds) and
  `"extra"` the type of any other key an older form names by an app (`ag actors`' `<app>: true`); and one new
  expression, `{"either": [...]}`, one of several told apart by their shape (a read's record, or its Failed
  `{error}`). 94 dict records: the home (HomeRead, GroupRecord, AgentRecord and its parts -- Name, Recap, Holder,
  AnswerNow, StateWords, Stopped, FailingNow, AskView, TaskRunning, TakenBack, SessionRow, Shown, SentShown --
  AppRecord, HarnessInfo and its says, HookServer), an agent over time (AgentDetail, ReadSizes, Item, TypedText,
  AgentTask, BuildRun, TaskCheck, Llm*, Usage), the history reads (Transcript, AgentHistory, EventInParts, Part,
  ToolCall, StoredEvent, GroupEvents, Found, GroupTasks, BuildState, Picked, ReadItems, ReadByKind), the organization
  calls and plans (GroupNamed, Moved, Regrouped, MovePlan, MergePlan), settings (Config, Models, StartOptions), JobNow,
  Saving, Writer, `ag actors`' answers (ActorsAnswer, ActorShown, WatchShown, ...) and Snapshot; AgentNow's, Event's,
  AgentTerminal's and PollerSpec's object fields typed with them; aliases Json (a JSON value of any kind: a payload, a
  body cut from an event), PolicyAnswer (what the group's policy says came of a build: the policy's own object) and
  CallFiles (a call's reading of files, Chat's backend's to read). `app_events` answers AppEvent, Event's fields with
  its time as the log stored it, ISO text -- as it always went (the data said a number).
- *What is left untyped*: two answers name a free value -- `build` a PolicyAnswer, `event_body` a Json -- and 46
  fields hold JSON as stored or given (payloads, a tool call's input and view, a policy's settings of a harness, mixed
  kinds: an HTTP status that is a number or a word).
- *Generated*: generate.py writes the dict records into api/types.py as TypedDicts (typing_extensions' where it is
  there, Pydantic's for Python 3.11), the aliases beside them; calls.py imports them. At run time they are dicts, so
  nothing a caller gets changes. definition.py's `check(value, expr)` holds a JSON value to a type: every field there
  but those left out, none it does not name.
- *Held to it*: tests/test_agent_api.py's AnswersTest calls every read on the browser tests' home (two recorded
  sessions) and checks each answer as the wire carries it; CheckTest the check itself; the dict records and aliases
  the generated module's (`--check`). On a read-only copy of the live home (539 agents), every read's answer --
  6,140 of them: each agent's session, covering, now, records, `ag actors list` and `coordinators`; 40 sessions'
  detail, events, transcript, history, bodies, parts, reads; each group's events, tasks, finds, app events; the home,
  with and without app records -- is what its call declares.
- *The home read on read models* (phase 4's item left over): the store's home_reads.py holds the view's SQL --
  `agents_of`, `process_of` (`_called_from`, `_holders`), `names_of`, `app_records`, `has_conversation`, `read_sent`,
  `running_builds` -- each answering a typed record (AgentRead, Process, HolderRead, NameRead, RecapRead,
  AppRecordRead); home_index.py's `_agent` makes the same AgentRead; with_started and status.py's with_state fill the
  view's records.py Entry (its session, role, answer, status fields, wake); the wire's record is made once, at the end
  (records.py's `wire`), its keys in the order they always came -- the process's `since` before its holder where its
  newest call named the process, after it where only the holder is known; one started here with no event yet in its
  own order. store/ stays strict.
- *Found as it was built*: the test of a process ending with no word (test_platform_live's KeptTest) patches the
  utility's `recorded.alive`; home_reads.py at first took the function once, as it loaded, and so asked the real one --
  the home's index and the SQL read then disagreed (the suite's CHECK mode, GALAXIA_HOME_INDEX_CHECK, caught it):
  asked as it is now, at each call. And `with_started` looked each session's record up by scanning its group's records
  (a session's -- 539 of them -- times its group's agents, now through a property): a lookup by id now, made once a
  group.
- *The same as before*, old (origin/main e85262dc) against new, on a read-only copy of the live home (VACUUM INTO, 539
  agents, 801,370 events; watches disarmed, the stand-in AG_COMMAND, an APFS clone each): THE WIRE'S BYTES of every
  read call -- 6,140 answers, 963 MB, each json.dumps of `plain` as wire.py writes it, the clock held at one moment --
  identical but for what is not the code's: the time of a session's `kept` the comparison's own platform set as it
  started (its own clock, each run), `writers`' order of ties (40 answers: the same as sets; a set's order, the
  process's hash seed), and agy's models (its CLI's list changed between the runs); the browser tests' home and its
  merged form, with `snapshot`, identical but for a record each run's platform wrote as it started. Every agent's
  status (closed 519, idle 20), its `ag actors list --all` and `coordinators`, GET /api/home but the home's path, what
  changed in the home (12 groups), Chat's view of the 40 sessions and AgentAPI's first page of each one's events:
  identical. The Python suite 1,974 (five new) as on origin/main's 1,969 -- WatchTest (FSEvents in the tool's sandbox)
  alone failing on origin/main --; ag_tests 1,285 OK, the TypeScript plugins' 52 OK, Chat's backend 35 OK.
- *Measured*, old then new, alternating, the machine shared: the home read with Kept (the agent service's: its index
  read on, the states given again), warm, median of seven, 38.1 / 34.9 -> 36.0 / 40.2 ms, and again under the suite's
  load 40.6 / 41.3 / 41.7 -> 43.6 / 38.3 / 40.7 ms (CPU 40.4 / 41.2 / 40.0 -> 39.4 / 38.3 / 40.4 ms), its first read
  9.1-12.6 s both; the home read with nothing kept, through the platform, warm, median of five, 8.3 / 2.9 -> 4.0 /
  6.1 s, CPU 3.6 / 2.4 -> 2.6 / 3.3 s (sqlite's reads of each clone); the listing 0.49 / 0.48 -> 0.47 / 0.48 ms; the reducer
  5.93 / 5.92 -> 5.90 / 5.72 us an event; an agent's start to a usable pane, median of ten a run, 18.1 / 20.7 / 20.7 ->
  19.9 / 19.2 / 21.2 ms; Chat's view of the 40 sessions 20.4 -> 18.9 s.
- *Live update*: `galaxia restart --agents --context --hooks --web` (update-platform.sh --agents --context --hooks), the
  supervisor unchanged, no page reload, no rebuild needed (AgentAPI 6: its wire as before; no TypeScript changed).
  Rehearsed as phase 4's: in the window the old service started an agent and a coordinator agent, their terminals
  echoing; the restart (0.89 s) kept the supervisor and the agent's process, its terminal echoing and resized; the
  sessions, the agents' reach and the Sidebar's home the same; a page's stream told of a new agent in 0.05 s; the edit
  guard by its old path refusing as asked. An old process, the new tree swapped in under it, launches every harness as
  before the swap and imports every module it had not loaded (api/types.py, store/home_reads.py, view/records.py among
  them).

As built (step 20c, phase 5: part B, attachments the platform's):

- *An app's own agent, the app host's record*: application_layer/server/own_agents.py, a table of the platform's own
  database (`own_agents`: agent, app, instance), beside the host's attachments -- whom an instance was STARTED FOR, at
  most one an instance, where the attachments say who may USE it. Written as an app starts one (app_agents.py's `start`,
  the Messenger's `start` for an app's own `start_agent`); StartSpec carries no role for it.
- *What reads it*: the page, which shows such an agent by its role {"app", "key"} as before -- the platform says it now,
  in the home's records and their sessions (views/home.py's `assembled`: `in_home`) and in the sessions its routes give
  (`said`); `galaxia actors`, which names it by its app (folders/actors.py's `labelled`, wherever an actor's view is in
  an answer: `app` {name, label} and the older `<app>: true`), as it names folders; a move between groups, which takes
  an app's own agent with its instance and the instance with it (the agent layer's Groups reads it of the application's
  side: AppInstance's `own_agents`, a field added with its default, so the wire takes it both ways); and a merge or a
  move that closes an instance for the other group's own one of its app, whose own agent becomes the kept one's
  (application_side.py's `_join`, where the host folds instances already -- the notices' `own_agents` no longer filled).
- *The agent layer's role, coordinator or none*: gone are model/agent.py's Attachment, Agent.attached and `said_role`,
  roles.py's attachment (`role`, `role_of`: the platform's now, own_agents.py), StartSpec's app roles (refused: a role
  is roles.py's `parse`'s, coordinator or none), the registry's `attached` and `set_role` for apps (the transitional
  call refuses an app's), the store's `_split` and `attach`, coordination's `_give_roles`, `_own_agents` and
  `_app_agents`, reach.py's `app_of` and `label`. coordination/groups.py strict, model/roles.py strict.
- *Rows from before, and why the platform takes them in* (the brief's choice): the agent layer's table keeps the
  attachments it split out at phase 2 (`app`, `app_instance`) and, in a home older still, a role kept as JSON. Taken in
  by the platform as its web server starts, before its first home read (app_agents.py's `taken_in`: folders/kept.py's
  `app_agents` reads them through the one adapter, and own_agents.py's `taken_in` puts in each agent it keeps none of)
  -- not a read-only translation kept in the agent layer: the agent layer then knows nothing of apps at all (19b's
  principle), there is no transitional AgentAPI call to add and take away again, and the one adapter already reads the
  agent layer's leftovers this way (`sessions.over`) until step 21's home move drops them. The columns stay, read by
  nobody else; the 68 app agents of the live home's copy (58 Browser, 4 DocWriter, 4 LaTeX, 1 Paper news, 1 Slack) are
  all taken in.
- *Access unchanged*: an app's own agent uses its instance through its task or its group (access.py's `why`), never a
  role; tests/test_app_host_served.py's OwnAgentsTest: an agent kept by its row's columns and one kept by an older role
  JSON, taken in at the platform's start, attached, in their app's task (Scribe) or using the group's (Shelf), shown by
  their roles in the home, and no record taken twice; `galaxia actors` naming one by its app. A merge with a folded
  instance re-points its own agent (tests/test_coordination_application.py's RealSideTest, test_platform_groups's
  GroupAppsTest).
- *Found as it was built*: the test harness's `adopt_actors` (application_layer/testing: POST /_test/adopt), which the
  app repositories' tests call with an older actor's row and its role JSON (DocWriter's, the Browser's): it takes each
  row's role in as the platform's start does, so their tests pass unchanged (run here against this tree: DocWriter's
  adopt test and the Browser's hosted tests, 17 OK).
- *The same as before*, old (part A, origin/main a3d0419d) against new, on the live home's copy: the wire's bytes of
  4,791 read answers (the run's first 4,791 of 6,140: every agent's and every group's, 30 of the 40 sessions' history
  reads -- code this part does not touch), 4,638 identical and the 153 others each the same once an app's own agent's
  role is taken out of the old one (680 roles: `session`, `sessions`, `home_records`, `home_agents` -- the agent
  layer no longer says them; the home's path besides); every agent's status, its `ag actors list --all` and
  `coordinators`, GET /api/home but its path -- the 68 app agents' roles there as before, the platform's now --, what
  changed in the home, Chat's view of the 40 sessions and their first pages: identical. The Python suite 1,978 (four
  new) as on origin/main -- WatchTest (FSEvents in the tool's sandbox) --; ag_tests 1,285 OK, the TypeScript plugins' 52
  OK, Chat's backend 35 OK; the Chromium specs of app agents, groups and their apps, Chat and the Sidebar (17 files, 62
  tests) passed.
- *Measured*, old then new, alternating: the home read with Kept, warm, median of seven, 39.8 / 40.6 / 39.0 -> 41.5 /
  41.1 / 38.8 ms (CPU 38.8 / 39.2 / 38.9 -> 39.8 / 40.2 / 38.7 ms); with nothing kept, through the platform, 14.4 / 7.9
  -> 8.2 / 17.9 s (CPU 4.6 / 4.0 -> 3.3 / 5.0 s: the clones' sqlite reads, under the other runs' load); the listing
  0.46 / 0.49 -> 0.47 / 0.46 ms; the reducer 5.90 / 6.06 -> 5.88 / 5.73 us an event; an agent's start to a usable pane,
  median of ten a run, 14.6 / 15.5 / 14.5 -> 14.2 / 11.5 / 13.5 ms; Chat's view of the 40 sessions 19.1 -> 19.3 s.
- *Live update*: `galaxia restart --agents --context --hooks --web` (update-platform.sh --agents --context --hooks), the
  supervisor unchanged, no page reload or rebuild (AgentAPI 6: AppInstance's `own_agents` a field with its default
  either way, the notices' kept and empty). In the second between the agent service's restart and the platform's, the
  old platform's home shows an app's own agent without its role (the page's app mark) and an app start there is
  refused (its StartSpec still names the app's role); the new platform takes the rows from before in as it starts.
  Rehearsed (scratchpad p5/rehearse/rehearse_b.py: phase 4's, an agent of the old platform's made an app's own agent the
  old way, its row's `app` and `app_instance`): the restart (0.99 s) kept the supervisor and the agent's process, its
  terminal echoing and resized; the sessions, every agent's reach and the Sidebar's home the same; the app's agent's
  role the same in the home, its session there and /api/sessions before and after (the agent layer's own sessions no
  longer saying it); a page's stream told of a new agent in 0.05 s. An old process, the new tree swapped in under it,
  launches every harness as before and imports every module it had not loaded.

As built (step 20c, phase 5: part C, first landing -- the copies replaced by what is generated, the wire unchanged):

- *TypeScript of AgentAPI's types, generated*: generate.py writes every type of agent_api.json as TypeScript (an
  interface a record, a field that may be left out `?`, one that may be null `| null`, an enum its values, a union its
  tagged members) into Chat's backend, src/view/agent_api.gen.ts (its own package's copy; `--check` and
  tests/test_agent_api.py hold it current, Prettier leaves it). Chat's backend's hand-written copies -- Part, Cut,
  Event, Withdrawn, Read, Page (EventPage), AgentNow -- are those types now (view/types.ts names them); where its code
  read a looser copy than the wire is (a part's `said`, an AgentNow's `stop` and `failing` as objects), a cast says so,
  its JavaScript unchanged.
- *The platform's copies replaced*: application_layer/server/models.py describes the agent layer's answers with
  AgentAPI's generated records (api/types.py's TypedDicts, each given Pydantic's config -- its fields' docstrings, a key
  it does not name kept -- and a JSON number as it came, `Number`): gone are its copies of Name, Recap, AskOption,
  AskQuestion, Ask (AskView), Answered (AnswerNow), Failing (FailingNow), Holder, Background (TaskRunning), Sent
  (SentShown), StoppedSays, PlanChoice, PlanChange, AskSays, ReplyBlock, HarnessInfo, HookServer, Item, HistoryItem,
  Read (ReadSizes), Typed (TypedText), AgentTask, Build (BuildRun), Check (TaskCheck), the Llm and Usage records,
  Agent (AgentDetail), Context (ReadItems), ToolCall, Part, TranscriptItem, Transcript, History (AgentHistory) and Event
  (EventInParts) -- 37 classes. What the platform adds is said as such: `Actor` the agent layer's AgentRecord with its
  avatar and a coordinator agent's node, `Session` its SessionRow with the node it is over. Chat's own views keep their
  Stopped and TakenBack (a turn's stop `reason`, a send's `cid`: Chat's backend's, beside the agent layer's
  StoppedNow and TakenBackNow, so named apart). app.py's schema describes the generated records as models.py's own (no
  property titles, nothing about other keys).
- *The page's, Chat's panel's and the Sidebar's types* (schema.gen.ts, types.gen.ts) generated again from that schema:
  each names the agent layer's records by AgentAPI's names (types.ts maps the page's names onto them: Session, Agent,
  Read, Build, Context, History, Event, Answered, Ask, Failing); the records are now as precise as the wire -- an
  actor's `stopped`, `failing`, `asking` and `taken_back` always there (perhaps null), its `state` typed, an answer's
  `expect`. The tests' fixtures give what the types now say; Chat's panel casts where it reads a time it knows is there.
- *The same as before*, old (part B, origin/main 457eb60d) against new: every built page and panel byte for byte -- the
  page and its panel kit, Chat's panel and backend, the Sidebar's, the Groups panel's -- so the pages and Chat are the
  same (the browser specs' run on part B's build stands for this one); the wire's bytes of every read on the browser
  tests' merged home, `snapshot` too, identical (but a record each run's platform wrote as it started). The Python suite
  1,978 as on origin/main -- WatchTest (FSEvents in the tool's sandbox) --; the typechecks of the page, Chat's panel and
  backend and the Sidebar clean, their unit tests 226, 214, 35 and 64 OK; tests/test_platform_app.py's models checked
  against real answers, each given back exactly.
- *Live update*: `galaxia restart --agents --context --hooks --web`, no page reload (AgentAPI 6; the built pages the
  same: update-platform.sh's build makes the same files). Rehearsed as part B's: the restart (1.04 s) kept the
  supervisor and the agent's process, its terminal echoing; the sessions, every agent's reach and the Sidebar's home the
  same; a page's stream told of a new agent in 0.04 s; the edit guard by its old path refusing as asked; an old process,
  the new tree swapped in under it, launches every harness as before and imports every module it had not loaded.
- *Not done: the rest of part C*, a landing of its own -- the protocol change (AgentAPI 6 -> 7), the update then the
  agent service and the platform restarted together (the two refuse each other about a second), the page reloaded:
  - *ActorState and AgentNow one type.* They disagree on `asking` (the reducer's Ask {id, kind, text, options} against
    the page's AskView), `failing` ({error, retry_at} against FailingNow), `stopped` (the state's cut-off word against
    StoppedNow) and `background` (BackgroundTask against TaskRunning), and the app protocol's `agents.state`
    (apps/calls.py's `_state`) hands apps ActorState's shapes. The plan: one wire record, AgentNow's fields with
    ActorState's `v`, `context` and `recap`; `state(agent)` answering it from the follower's state through status.py's
    `with_state` (an Entry of the agent alone: no home read, the asked fact read only while it asks), `changes`' `set`
    the same; apps/calls.py making the app protocol's answer of it as it is today (its Ask of the AskView's question,
    its Failing of FailingNow's error), held to today's answers by a test over the recorded runs.
  - *Every wire type generated*: the dataclass records too (model/types.py's ActorState, AgentSummary, AgentTerminal,
    AgentNow, Harness, ToolServer, Hook, PollerSpec, Contributions, StartSpec, Started, Sent, Renamed, ModelSet, Change,
    Cut, Event, AppEvent, Withdrawn, Read, EventPage, Ring; ports.py's App, AppInstance, AppAgent and the notices) into
    api/types.py, model/types.py left the domain's; what of them the doing side imports -- state's ActorState and
    Change,
    the runtime's Contributions and ToolServer (through ports) -- domain types the view and api/local map to and from
    the wire; tests/test_layers.py: the view and api/local alone import the wire.
  - *The wire's leftovers gone with the bump*: the transitional `set_role` (an app's role is the platform's) and the
    notices' `own_agents`; AgentAPI's Harness and the HarnessInfo record one description (phase 3's left item).
  - *The other front-end packages' copies*: @galaxia/ui's home/types.ts (the Monitor's, the Launcher's), the Groups
    panel's model/types.ts -- each a hand-written subset of the home -- replaced by types.gen.ts copies (gen-types.mjs's
    OUTS), their fixtures given the generated shapes.
  - *App repositories and the SDK*: nothing of theirs reads a shape this phase changed -- they read the platform's
    `ui.actors` (Notes: an actor's `status`, `role` "coordinator", `asking.questions` / `said`, `recap.at`), `agents.*`
    of the app protocol (`attached`, `send`, `start`), never AgentAPI; galaxia_app's `agents.state` answer is
    ActorState's shape, which the merge above keeps for apps.

As built (step 20c, phase 5: part C, second landing -- every wire type generated, the doing side naming none):

- *Every type of the wire generated*: generate.py writes api/types.py whole from agent_api.json -- the aliases (AgentId
  and Version among them), the enums (StatusCode, AskKind, Driver), each record a dataclass (Base: `to_dict`,
  `from_dict`) of the data's fields in order with its defaults, frozen where the data says (App, AppInstance, AppAgent,
  the notices: their lists then tuples), a union's member naming itself by its TAG; the dict records as before
  (TypedDicts), and the unions -- and calls.py names them all from there. model/types.py is gone: the model is the
  domain alone.
- *What the doing side took of the wire, the domain's now*: what the reducer's state says is model/state.py's SAYS
  (`says`: what ActorState was, field for field), a change of it StateChanged (the follower's `changes`, its `state`
  gone: the view's); the launch contributions model/ports.py's (Contributions, ToolServer, Hook, PollerSpec, beside the
  provider); a scope model/scope.py's. The view and api/local map them: view/status.py the wire's ActorState and Change
  of the follower's states; view/home.py's `now_of` an AgentNow of a home's record (AgentNow.from_record before);
  api/local/ports.py the application's side and its launch contributions (ApplicationPort, ContributionsPort: what the
  platform answers, the wire's, made the domain's -- a change of groups, the domain's, made the wire's), wrapped where
  the parts are made (service.py's `build`, AgentParts), in this process and over the socket alike; organization.py a
  scope each way. The daemon's answers while no application is connected are the wire's (service.py's `_away`), as a
  connected one's are.
- *The platform's agents.now*: its own mapping of the home's record (apps/pane.py's `record_now`), AgentNow's fields as
  before.
- *Held to it*: tests/test_layers.py's `test_the_view_and_api_local_alone_import_the_wire` (and the view's import of
  api/types.py the one exception to "no part of the agent layer imports its api"); test_agent_api.py's
  `test_the_types_are_the_data_s` holds the generated module to the data, and
  `test_the_model_s_records_cross_the_wire_whole` the model's records the view and api/local map to the wire's of the
  same names, field for field. Tests that wire the platform's side into the agent layer's parts by hand give it as
  the parts take it (ApplicationPort).
- *Found as it was built*: a process of the older tree that loads a module of the new at the update (an old process
  with the tree swapped in under it, importing every module of galaxia/agents it had not loaded) found two names the
  new modules import at their top that the old loaded ones lack -- the client's Ring, the replay tool's `says`: each
  named where it is used.
- *The same as before*, old (part C's first landing, origin/main 5b94cfc3) against new, on a new read-only copy of the
  live home (VACUUM INTO; 539 agents, 803,374 events; an APFS clone each, watches disarmed, the stand-in AG_COMMAND):
  the wire's bytes of every read call identical -- 5,317 answers of the run's 6,140 (its new side ended there, its
  process gone: the last sessions' history reads, which this landing's code does not touch, and which the next
  landing's whole run, with this one's in it, answers byte for byte as before); every agent's status (closed 519, idle
  20), its `ag actors list --all` and `coordinators`, GET /api/home but the home's path, what changed in the home (12
  groups), Chat's view of the 40 sessions and AgentAPI's first page of each one's events: identical. The platform's
  OpenAPI schema and every built page and panel byte for byte the same. The Python suite 1,980 (two new) as on
  origin/main's 1,978 -- the load's flakes alike on both (TerminalTest, runtime_runners' CloseTest twice, passing
  alone), WatchTest (FSEvents in the tool's sandbox) --; ag_tests 1,285 OK, the TypeScript plugins' 52 OK, Chat's
  backend 35 OK; the Chromium specs of Chat, the Sidebar, Groups, the Launcher, Notifications, app agents and groups'
  apps (21 files, 96 tests) passed -- one, groups-nested's head folder, under the machine's load: alone 11 of 11 on
  both trees.
- *Measured*, old then new, alternating, the machine shared (another worker's suites beside): the home read with Kept,
  warm, median of seven, 41.1 / 36.6 / 41.7 -> 38.6 / 40.1 / 36.4 ms; the home read through the platform, warm, median
  of five, 20.8 / 15.5 -> 23.2 / 12.0 s, its CPU 5.4 / 4.6 -> 6.0 / 4.4 s (the clones' sqlite reads); an agent's start
  to a usable pane, median of ten a run, 9.6 / 10.7 / 10.8 -> 8.9 / 10.9 / 9.8 ms; the listing 0.48 / 0.47 -> 0.46 /
  0.48 ms; the reducer 5.81 / 5.70 / 6.30 / 6.25 / 6.12 -> 5.92 / 6.12 / 6.12 / 6.03 / 6.07 us an event; Chat's view
  of the 40 sessions 22.4 -> 24.2 s.
- *Live update*: `galaxia restart --agents --context --hooks --web` (update-platform.sh --all-services), the supervisor
  unchanged, no page reload or rebuild (AgentAPI 6: the wire's bytes as before; no page's code changed). Rehearsed
  (scratchpad p5c/rehearse/rehearse_c.py: part B's, without its app agent, the home unanswered timed through the
  restart, and the page in Chromium before and after, reloaded: the Sidebar's actors and an actor's Chat): in the
  window the old service started an agent and a coordinator agent, their terminals echoing; the restart (1.5 s) kept
  the supervisor and the agent's process, its terminal echoing and resized; the home unanswered 0.4 s; the sessions,
  the ten agents' reach and the Sidebar's home the same; a page's stream told of a new agent in 0.05 s; the edit guard
  by its old path refusing as asked; the page's Sidebar and Chat as before. An old process, the new tree swapped in
  under it, launches every harness as before and imports every module of galaxia/agents it had not loaded.

As built (step 20c, phase 5: part C, third landing -- AgentAPI 7: an agent's state one type):

- *ActorState and AgentNow one type, AgentNow*: its fields as before, and the state's `v`, `context` and `recap` after
  them. `agent_now` answers it as the home lists the agent (view/records.py's `now_of_entry`: the read's Entry, with its
  state as `with_state` read it, `said`); `state(agent)` and each of `changes`' sets of the state alone
  (view/status.py's `now_of_state`: the follower's state read through `with_state` with nothing seen outside the log --
  no process, no runtime row, as ActorState said it -- what it asks read whole from its group's database only while it
  asks; its group its database's, or in the home's one database where the home places it, read again only once the
  follower has read a row since). The runtime's fields are empty there: `agent_now` has them. The wire's Ask, Failing,
  BackgroundTask, Option and AskKind are gone with ActorState; the reducer keeps its own (model/state.py).
- *Apps' agents.state the same*: the platform makes it of AgentNow at its edge (apps/calls.py's `state_of`: its code;
  `_asking`, the AskView's question as {id, kind, text, options} -- a question's first one and its options by their
  labels, a permission's words or its tool, a plan's words, a dialog's, cut as the reducer cuts them; `_failing`,
  FailingNow's error, or the record's where the turn stopped on one, as {error, retry_at}; `cut_off` as `stopped`). Held
  to what it made of the reducer's state before by tests/test_harness_conformance.py's
  `test_what_an_app_s_agents_state_says_is_what_the_reducer_s_state_says` (every moment of every recorded run, Esc's
  too) and test_state_follow.py's `test_an_app_s_agents_state_says_what_the_reducer_s_state_says` (every kind of ask,
  long words cut, failing, cut off). It can differ in one case: a group's database that cannot be read as the agent asks
  (the ask's words then empty: they were the reducer's memory's, 2,000 characters of them). agents.now as before (the
  platform's `record_now`); Chat's backend reads AgentNow's fields but the three added (view/types.ts).
- *Gone with the bump*: the transitional `set_role` (the registry's too: an app's own agent is the platform's), and the
  group-change notices' `own_agents` (the app host points an instance's own agents itself).
- *Not done*: AgentAPI's Harness and the home's HarnessInfo as one description (phase 3's left item) -- it adds fields
  to the home's `harness_info` or to `harnesses`' answer, the page's and apps' shapes: a later protocol's.
- *update-platform.sh* (galaxia-switch, beside the checkout): a change of AgentAPI's protocol between the checkout and
  where it goes (agent_api.json's `protocol`) is refused without --agents (or --all-services), as only the platform
  would restart and refuse the old agent service; with it, `galaxia restart --agents ... --web` in the CLI's order (the
  agent service first), then "Reload the page, and the desktop window". Its list of the agent side's files is
  galaxia/agents, galaxia/core, galaxia/utils, ag and agent_layer now (it named the layout before step 17's); and a
  rehearsal points it at a scratch checkout, home and port (GALAXIA_UPDATE_CHECKOUT, GALAXIA_UPDATE_HOME,
  GALAXIA_UPDATE_PORT).
- *Found as it was built*: api/types.py, generated, imported the model's `new_list` and `new_dict` -- names an agent
  service of 209f05d5 (the live platform's) has not loaded, so a module of the new tree importing it in the window
  before the restart failed: it imports Base alone now, its empty lists and dicts `list` and `dict`.
- *The same as before but what protocol 7 changes*, old (origin/main 5b94cfc3) against new, on the live home's copy (539
  agents, 803,374 events): of AgentAPI's 6,140 read answers, 5,071 byte for byte the same, and the 1,069 others the same
  as values but what the bump changes -- `agent_now` (539) the same with its state's version, context and recap after,
  `state` (529) answering what an app's agents.state says the same as of the old ActorState (the old platform's formula
  against the new `state_of`) and its version, context and recap the same, `changes` likewise; the ten `state`s of
  agents not known the same NotFound. Every agent's status (closed 519, idle 20), its `ag actors list --all` and
  `coordinators`, GET /api/home but the home's path, what changed in the home (12 groups), Chat's view of the 40
  sessions and their first pages: identical. Every built page and panel byte for byte the same. The Python suite 1,982
  (four new) as on origin/main -- the load's flakes (TerminalTest, runtime_runners' CloseTest, passing alone), WatchTest
  --; ag_tests 1,285 OK, the TypeScript plugins' 52 OK, Chat's backend 35 OK; the Chromium specs of Chat, the Sidebar,
  Groups, the Launcher, Notifications, app agents and groups' apps (21 files) 96 of 96.
- *Measured*, old then new, alternating, the machine shared: `state(agent)` of every agent (530) through LocalAgentAPI,
  the follower caught up, median of five rounds, 0.32 / 0.35 / 0.42 -> 0.38 / 0.37 / 0.38 ms a call -- its catch-up
  (about 0.3 ms) the most of it both sides; the state made into its answer 1.7 -> 12.8 us (`with_state`'s read of it,
  and AgentNow), the group in the home's one database kept by the follower's row (placement's read was 0.3 ms a call
  first); the home read with Kept, warm, median of seven, 39.6 / 40.5 / 46.2 -> 37.5 / 42.1 / 39.2 ms; through the
  platform, warm, median of five, 8.9 / 16.6 -> 11.9 / 9.8 s, CPU 4.3 / 4.5 -> 4.2 / 3.6 s; an agent's start to a usable
  pane, median of ten a run, 10.1 / 9.6 / 8.6 -> 10.9 / 8.5 / 12.4 ms; the listing 0.45 / 0.45 -> 0.49 / 0.47 ms; the
  reducer 5.83 / 6.14 -> 5.89 / 6.12 us an event; Chat's view of the 40 sessions 23.9 -> 22.1 s.
- *Live update* (AgentAPI 6 -> 7): pull, build the page, `galaxia restart --agents --context --hooks --web` -- the agent
  service first, the platform last, in one command (update-platform.sh --all-services) -- then reload the page and the
  desktop window (the built pages the same files; a protocol's change takes the reload all the same). Rehearsed from
  origin/main 5b94cfc3 and from 209f05d5 (scratchpad p5c/rehearse/rehearse_c.py): in the window the old services started
  an agent and a coordinator agent, their terminals echoing; the restart (3.2 / 3.0 s) kept the supervisor and the
  agent's process, its terminal echoing and resized; the home unanswered 2.7 / 2.6 s of it (the new agent service
  refusing the old platform until the platform's own restart); AgentAPI 7 each side, the new client's `state` of an
  agent an AgentNow; the sessions, the ten agents' reach and the Sidebar's home the same; a new agent started and
  resized; a page's stream told of a new agent in 0.04-0.05 s; the edit guard by its old path refusing as asked; the
  page in Chromium, reloaded, listing the agents and showing an agent's Chat as before. An old process, the new tree
  swapped in under it, launches every harness as before; it imports every module it had not loaded but, from 209f05d5,
  model/event.py (phase 4's, the same from origin/main: an older plain.py's names).
- *update-platform.sh, run as the user runs it* (scratchpad p5c/switch/rehearse_u.py: a clone of Galaxia at the old
  commit, its own .venv and node_modules and page, its origin a scratch repository whose main is the new commit; a
  scratch home under the supervisor, an agent in a terminal), from 5b94cfc3 and from 209f05d5: `--to NEW` alone refused
  in 0.2 s, the checkout left where it was ("AgentAPI's protocol changes (6 -> 7): pass --agents ..."); `--check
  --all-services` says the restarts and the protocol's change; `--all-services` updated (from 209f05d5 installing
  Galaxia again: pyproject.toml changed), built the page, restarted the agent service, the context server and the
  platform in that order (3.0 / 5.0 s), and said "Done. Reload the page, and the desktop window (AgentAPI's protocol 6
  -> 7)" -- the supervisor and the agent's process the same, its terminal echoing, the agent service answering AgentAPI
  7 (an app's agents.state of the agent as before), the page in Chromium listing the agents and showing Chat.

As built (step 20c, phase 5: part C, fourth landing -- the front end's copies of the home, the server's types):

- *@galaxia/ui's own copy of the server's schema*: home/types.gen.ts, gen-types.mjs's HOME_READS (the home and an app
  found, `Home` and `AppListed`, with what they refer to), checked by `pnpm check:types` and CI with the page's, Chat's
  panel's and the Sidebar's. Its home rules' types are of it (home/types.ts: `Schemas`, and Actor, Group, Home, Session,
  Folder, Tree, Task, Tasks, Place, AppManifest -- each as far as a caller has it, its channel or its groups always, a
  field's type always the server's); so are its start rules' (StartHome, StartGroup, StartActor, StartFolder, StartApp),
  the stage's StageActor and the session rules' SessionLike. Builders of whole records for tests:
  @galaxia/ui/home/testing (actorOf, gathererOf, sessionOf, harnessInfoOf, appListedOf, openInstanceOf).
- *The panels' copies replaced*: Groups (model/types.ts: the server's Actor, Gatherer, Session, OpenInstance; its home
  the fields it follows, frame.ts's TOPICS), the Monitor (types.ts: its actors with their keys, its home its TOPICS),
  the Launcher (store.ts: its home the start rules', an app found AppListed) and Notifications (types.ts: AskView,
  Notice, AppNotices, OpenInstance; its home its TOPICS) -- each a hand-written subset before; Chat's panel's
  SessionLike its own copy's Session. Their tests' fixtures give the generated shapes. Left as they are: the sync
  protocol's HomeChange (@galaxia/protocol's: a record's change of any kind, the patch format itself) and each view's
  own models (the Sidebar's rows, Chat's ActorChat), which are no copies of the server's.
- *Found as it was built*: the generated TypeScript of Chat's backend (agent_api.gen.ts, part C's first landing) is over
  ESLint's max-lines, so `pnpm lint` failed on origin/main: a generated file runs as long as its data (as frontend/'s
  do).
- *The same as before*: every built page and panel byte for byte the same as origin/main's (the page, its panel kit,
  Chat's panel and backend, the Sidebar's, Groups', the Monitor's, the Launcher's, Notifications', Settings'); the
  typechecks of every front-end package clean, their unit tests as before (the page 226, Chat's panel 214, the Sidebar
  64, @galaxia/ui 95, Groups 15, the Monitor 15, the Launcher 8, Notifications 13, Settings 14; Chat's backend 35),
  `pnpm lint` clean (it failed on origin/main: above), `pnpm check:types` current; the Chromium specs of Chat, the
  Sidebar, Groups, the Launcher, Notifications, app agents and groups' apps (21 files) 96 of 96. No Python changes: the
  agent layer and the platform as the landing before.
- *Live update*: none for the running platform -- the built files are the same; update-platform.sh's build makes them.

As built (step 20c, phase 6: settings read in one place):

- *Where*: `galaxia/agents/context/settings/`, where step 21 puts the context's settings (ag's home moves into it) --
  a group's settings and the policies are most of both files. Its `files.py` is the one module that opens
  `config.toml` and a group's `gatherer.toml` -- reads, parses, writes (`harnesses.toml` named there too, a file no
  longer: the harnesses' shipped defaults are each class's `defaults` since step 17); `context.py` types the
  context's settings (GroupSettings, PolicyEntry, PollerEntry, ModelSettings -- ag's GroupConfig, PolicySpec,
  PollerSpec are these now); `agents.py` reads the agent layer's sections, and the file whole for AgentAPI's `config`
  and its writes; `text.py` the two in-place editors, moved as they were (ag's `set_keys`, AgentAPI's `set_key`);
  `errors.py` the one ConfigError. The agent layer's own sections are typed in the model, `model/settings.py`
  (AgentSettings: `[platform]`; StartSettings: `[cli]`; HarnessSection: `[cli.harnesses.<h>]`, its `over` the
  harness's shipped defaults applied under it), chosen because every part reads them and the model is the part all may
  import: the package imports of Galaxia the model alone (tests/test_settings_files.py), so the runtime, the harnesses,
  coordination, the view and the store ask it with no cycle. The types use step 21's names (`context.policy`,
  `context.model`, `start.group`, `agents.trust_folders`, `harnesses`), each mapped from today's key in one place
  (context.py's and agents.py's KEYS); no section is renamed. pyright strict on the package.
- *The readers, before -> after*, each now a thin call:
  - `config.toml`, opened by 7 modules -> by `files.py` alone: ag's home (`config`, `set_llm`, `ensure`), ag's command
    (`load`, `ensure`'s `[cli]`), the launch path (`entries`: also the registry's, the service's config problems, the
    models' environment), AgentAPI's settings (runtime/config.py's `read`, `set_defaults`, `save_text`), the runtime's
    trust (launch.py's `trusts_folders`), chat mode and the harnesses a start offers (sessions.py's `chat_mode`,
    `available`), the test harness (application_layer/testing/home.py, through ag's home).
  - `gatherer.toml`, 6 readers or writers (one a scan of its lines) -> by `files.py` alone: ag's home (`group`,
    `write_group`, `new_group`) and its `gatherers` listing, the context sources (found.py's `group_config`; `on_in`
    takes GroupSettings, or the file's table), coordination's copy on a split (`make_group_from`), the view's policy
    (parsed now, no scan) and made time, the store's existence check (`group_names`), the test harness's write.
  - `[cli.harnesses]`, 4 parsers -> agents.py: `harness_sections` (the launch path), `cli` (`ag`), `listed` (a
    start's harnesses), `view` (AgentAPI's `config`) -- one module, each keeping its reader's leniency (none where
    there is no file or no `[cli]`, an error where it is not TOML, the reader's own words).
- *When each is read* -- as before, the package's doc says it: read anew at each call, a change applying with no
  restart: `[platform] trust_folders` (each terminal start), `[platform] chat` (each message that opens an agent with
  no terminal), each harness's section (each launch; a running agent keeps its own), which harnesses a start offers,
  `[cli] gatherer` (each `ag` run), AgentAPI's `config`; read again when `config.toml`'s mtime changes: `[policies]`,
  `[pollers]`, `[policies.llm]` (ag's home, a process's: the next context build, a new group); a group's
  `gatherer.toml` at each model call (its options), its context sources every 2 s (asking.py's CONFIG_CHECK), the
  view's group policy at each home read (its file read, parsed again only when its bytes changed: quicker than the
  scan was). Need a restart: a harness of the user's own (`class`; the registry loads them once a process:
  `galaxia restart --agents --context --hooks`), a policy's or the LLM's own module (`plugins/*.py`, `module:Class`,
  loaded once a process: `galaxia restart --context`). Never applied: a group's policy once its reads were made by
  one (refused, ConfigError, as before).
- *One ConfigError*: ag's home's (ValueError), ag's command's (Exception) and the runtime's (ValueError, with
  BadSetting) are the settings' `errors.py`'s, a ValueError, each old name that class (ag's command's one catcher
  names it). *One NotWritten*: core's writer's (Exception) and ag's store's are core/log/writes.py's (RuntimeError;
  their catchers name it, none catches RuntimeError around them). *Refused, not one*: the supervisor's, its
  client's and the log service's are core's and the supervisor's own, which may import nothing of the agent layer,
  and AgentAPI's is the wire's -- left as they are.
- *Moved with it*: context/builds.py is runtime/builds.py, beside jobs.py's `ag home complete`: the runtime reads its
  settings of the context's package, and the context imports none of the runtime (step 21's rule; NO_CYCLES).
- *Held by* tests/test_settings_files.py: no module but the package names the files' paths (Codex's own config.toml,
  in CODEX_HOME, named as not the home's; no writer left outside); `files.py` the package's one opener; the package
  importing the model alone; and EVERY SETTING READ OLD AGAINST NEW -- each reader as origin/main had it, copied into
  the test, against what it asks now -- on settings shaped as a home's and on the edges (no file, empty, not TOML, not
  UTF-8, a folder in its place, sections missing, keys no one reads, sections of the wrong type, a harness named after
  a command, a launcher named, a policy naming pollers or no class, an url and no key_env): 20 `config.toml` cases by
  15 readers, 14 `gatherer.toml` cases by 8, the same value or the same error (its class and words), but two, said
  there: the view's group policy of a file that is not TOML (the scan read "" of `policy = `; now none) or not UTF-8
  (the scan raised, and the home read with it; now none). A policy of the user's own in `plugins/`, named in the
  catalog and made a new group's default, still builds that group's manager. Changed with it: ag_tests'
  test_layout.py and test_harness_kit.py allow ag's command and the harnesses to import the settings package (the
  standard library and the model alone); test_local_api_history.py and test_platform_history.py import builds from
  the runtime.
- *The same as before*, old (origin/main 5b94cfc3) against new, on a new read-only copy of the live home (539 agents,
  its config.toml and 8 groups' gatherer.toml): every setting, by every reader above, on the copy's own files: 55 of
  55 the same (nothing printed of their values); every agent's status (closed 519, idle 20), its reach and
  coordinators, GET /api/home but the home's path, what changed in the home after a write (12 parts), Chat's view of
  the 40 sessions and their first pages: identical. The Python suite 2,003 (25 new) as on origin/main's 1,978 -- the
  load's flakes TerminalTest and runtime_runners' CloseTest, and WatchTest (FSEvents in the tool's sandbox), on both
  --, and merged with origin/main e420a5d6, 2,007 as its 1,982 (the same flakes on both); ag_tests 1,285 OK, the
  TypeScript plugins' 52 OK.
- *Measured*, old then new, alternating, on the copy's settings (median microseconds): `[platform] trust_folders`
  183 / 189 / 183 -> 184 / 185 / 184, `chat` 183 / 185 / 185 -> 180 / 182 / 177 (a terminal's start reads both: the
  parse of config.toml, as before), the harnesses a start offers 285 / 286 / 294 -> 300 / 285 / 283, a launch's
  harness sections 183 / 185 / 182 -> 185 / 187 / 180, AgentAPI's `config` 198 / 194 / 190 -> 198 / 194 / 190; a
  group's manager made, as the context server makes one per request, 374 / 356 / 344 -> 363 / 351 / 338 (its
  ModelSettings kept per parse of config.toml, not made at each of an LLM build's five asks: 3-6 us more before); ag's group read 24.4 -> 25.3 and
  the context sources' 22.3 -> 23.1 (a call or two more: a microsecond of a request's millisecond); the view's group
  policy 12.5 / 18.0 -> 11.6 / 16.1 (its file read each time, parsed again only when its bytes changed; first built
  parsed each time, 12.4 -> 23.9); the context server per request, median of 35 a run, insert 1.75 / 1.81 / 2.12 -> 2.03 / 1.94 /
  1.93 ms, read 1.18 / 1.33 / 1.46 -> 1.47 / 1.54 / 1.35, rewrite 3.29 / 3.50 / 3.52 -> 3.39 / 3.50 / 3.37 (and
  another three runs: insert 1.74 / 1.69 / 2.47 -> 1.73 / 1.91 / 1.83, read 1.23 / 1.25 / 1.48 -> 1.25 / 1.32 / 1.28);
  an agent's start to a usable pane, median of ten a run, 10.3 / 9.7 / 9.8 -> 9.5 / 10.7 / 10.5 ms and 12.0 / 10.1 /
  10.4 -> 11.1 / 12.5 / 10.7; the home read with Kept, warm, median of seven, 38.3 / 39.2 / 39.7 -> 39.1 / 38.0 / 40.3 ms
  and 40.3 / 44.2 / 40.8 -> 41.5 / 40.5 / 37.6 ms; Chat's view of the 40
  sessions 33.5 -> 31.9 s. The machine shared with another worker's runs throughout: the home read with nothing
  kept, through the platform, too noisy to say more than its CPU, 7.6 / 6.6 -> 7.1 / 7.1 s.
- *Live update*: `galaxia restart --agents --context --hooks --web`, the supervisor and the log service unchanged
  (neither imports what changed), no page reload or rebuild (AgentAPI's wire as it was -- 7 since part C's third
  landing --; no TypeScript changed).
  `ag` runs pick the new code up as they start. Rehearsed (scratchpad p6/rehearse/: phase 5's, and `[platform] chat`
  edited by hand while everything ran, before the update and after it): `[platform] chat` set to headless,
  terminal, headless in turn, a message each to a new agent with no terminal -- run headless, given a terminal,
  run headless, as the file said at each send, with the old service and with the new, no restart; in the window the
  old service started an agent and a coordinator agent, their terminals echoing; the restart (1.3 s) kept the
  supervisor and the agent's process, its terminal echoing and resized; the sessions, the 13 agents' reach and the
  Sidebar's home the same; a page's stream told of a new agent in 0.05-0.06 s; the edit guard by its old path
  refusing as asked. Again from origin/main e420a5d6 (AgentAPI 7) to this landing merged with it: the same, the
  restart 1.07 s, the stream 0.04-0.06 s. An old process, the new tree
  swapped in under it, launches every harness as before the swap (its context check through the new ag home and
  settings) and imports every module it had not loaded (the settings package, runtime/builds.py among them).

As built (step 20c, phase 4: no dicts past the store -- landing 5, after step 21: every part strict):

- *The five parts left at pyright's standard checks*, each brought to strict in a commit of its own -- the runtime
  (344 errors under strict before), the context side's router, client and sources (464), the view (2,321), the
  agent service's wiring, service.py (94), and the local AgentAPI, api/local (56) -- so `[tool.pyright]` checks every
  part strict and `[tool.galaxia.types.standard]` is empty. No file of a part says `# pyright: standard`; the
  narrow exceptions are said on their lines (`# pyright: ignore[<rule>]`, each with its reason): a module's switch
  set as the service starts (actions.py's ENABLED, home_index.py's KEEP, launch.py's PLATFORM, the view's harness
  info read once) and a look inside another class kept as it was (the agent side's `_version`, the context
  manager's `_conn`).
- *How*: the parts' functions annotated; what they read of others typed at its source where that is code of the
  agent layer (the harness contract's parts -- a dialog, a menu, an ask, a choice, a headless event, a save's plan
  JSON objects, a screen a Screen, a launch Run -> Launch --; the store's, core's query library's, the wire's, the
  log service's, the file library's readings) and at the call where it is a library the supervisor imports
  (galaxia/utils/terminal and galaxia/utils/processes: `ptys.spawn`, recorded's `alive` and `identity`,
  `processes.running`), so that a change of those files, which takes a full restart, is none of this. A JSON value
  read as an object or a list through model/plain.py's `as_object` / `as_list` and the checks `is_object` / `is_list`
  (an isinstance, read by the checks as Dict[str, Any] / List[Any]: TypeGuard), and NO_OBJECT, an empty object read only,
  for `x.get(k) or NO_OBJECT`. Names other modules read made public: sessions.py's `headless_of`, `session_cwd`,
  `session_harness`, `has_calls`, `why_ended`, the registry's `set_fields`, actions.py's `new_event`, group.py's
  `which_rows`, the shell library's `simple_commands` and `resolve_path`, the context store's EVENT_ROWS.
- *Read by the store now*: the process that has a session open (home_reads.py's `session_holder` -> HolderRead), which
  the runtime read with SQL of its own on the context side's `_open` and `_reads` (sessions.py's `holder`, its rule
  the same). The runtime's statements of its own 9 -> 6.
- *What stays untyped, and why* -- a JSON object, `Dict[str, Any]`, read where it is used:
  - the log's payloads as stored, and the wire's objects the view makes of them: the home's groups (dicts of the read
    model's Entries, made the wire's records once, at the end), an event page's events and parts, a read's items,
    AgentAPI's dict records (its generated TypedDicts are the wire's);
  - the context side's tables the view reads with its own SQL (83 statements): `_reads`, `_read_items`,
    `_made_items`, `_preambles`, `_open`, `_withdrawn` -- the context store's -- and `_builds`, `_boundaries`, `tasks`
    -- the built-in policy's: the policy interface's rows, untyped by design;
  - what crosses a process: the context router's and the context sources' JSON lines, the daemon's links, the
    supervisor's listings and answers, a launch handed over its pipe (drivers/later.py);
  - each harness's JSON: the dialogs and menus its screens show, its headless events, an ask's description (its
    format's, read by its own rules);
  - AgentParts' `sessions` and `hub` (`Any`): a log-only agent side has neither, and its calls that need them fail
    as they did; the parts that may be absent and are checked for it are typed (coordination, the home's agents kept,
    the followers, the fallback).
  Dict-field reads (Appendix C's 13 keys) the same before and after -- runtime 0, the context side 6, the view 66,
  api/local 2, service.py 0 --, and of any literal key about 950: the same reads, typed as the values they are, not
  records. Moving them into records is the read models' work (the home's groups, the events' pages) and the
  context side's reads into the store: not this landing's.
- *The same as before*: AgentAPI's answers, every read call's (wire_answers.py, the clock held), on a fresh copy of
  the live home in step 21's layout (VACUUM INTO and APFS clones, watches disarmed, a clone a run): origin/main
  849d6e54 against this landing -- every read call's answer as the wire carries it, 6,166 answers (968 MB): each agent's session, covering, now, state,
  records, has_calls, `galaxia actors list` and `coordinators` (541 agents), each group's events, tasks, finds and app
  events, the home with and without app records, 40 sessions' detail, events, transcript, history, bodies, parts and
  reads, the settings, the plans -- byte for byte the same (each run's clone's path aside), the 92 refusals among
  them the same. A capture of the runtime's and the context side's commits alone, cut short at 3,855 answers by a
  restart, the same for each of those. Chat's view of the 40 sessions (Chat's backend in Node, as its tests run
  it) 40 of 40 the same (tests/chat_backend.py's `differences`)..
- *Measured*, origin/main against this landing, each side its own process on its own clone, interleaved A/B/A/B:
  in-process (bench_inproc.py: AgentAPI's home_agents with the app records, nothing kept, median of 5; its
  sessions, the listing and its wire, median of 20; the reducer over the whole log, 821,125 events; Chat's view of the
  40 sessions, two passes), the machine loaded (9-18) by the suites and the capture running beside it:

  | round | side | home | listing | reducer (wall) | Chat's 40 views |
  |---|---|---|---|---|---|
  | 1 | old / new | 51.8 / 39.0 s | 4.90 / 4.80 ms | 15.5 / 18.3 us an event | 38.2 + 30.7 / 31.7 + 31.6 s |
  | 2 | old / new | 81.1 / 63.4 s | 5.10 / 4.80 ms | 11.7 / 11.3 us | 37.9 + 45.2 / 35.4 + 39.5 s |
  | 3 | old / new | 36.1 / 46.1 s | 5.00 / 4.95 ms | 13.5 / 14.6 us | 31.0 + 34.4 / 26.6 + 28.9 s |

  New against old, the median ratio: the home 0.78, the listing 0.98, each Chat view 0.91. The reducer (state/
  unchanged) measured again alone, four rounds alternating: its CPU 5.11 / 5.24 / 5.43 / 4.96 -> 5.03 / 5.25 / 5.35 /
  4.94 us an event. None slower.
- *Checked*: pyright, strict on every part, clean; the Python suite, 3,260 tests, as on main -- WatchTest (FSEvents in
  the tool's sandbox) and the known tearDown flake (PanelToolTest's "Directory not empty"), passing alone --; the
  context suite 1,249 OK; the TypeScript plugins' 52 OK. The answers and the timings were taken of the commits before
  their rebase onto main's newest (a9b5460f, the context home's locked policy) and before the model's checks took
  typing's TypeGuard in place of typing_extensions' TypeIs (the model imports the standard library alone:
  tests/test_layers.py) -- the same code at run time; the suites ran on the commits as they landed.
- *Live update*: `update-platform.sh --all-services` (the agent service, the context server, the hook servers), agents
  kept running: no change of AgentAPI's protocol, of the supervisor or the libraries it imports (galaxia/utils/
  terminal, galaxia/utils/processes untouched), of the page or the panels. The log service's module changed in
  annotations alone: it need not restart. The policy's guide changed by one word (ag -> Galaxia), so every agent's
  next model call after the context server's restart sends a guide that differs: once, as at step 21.

#### Step 21: ag's code into the agent layer, the plan

Decided by the user on 2026-11-30, part of step 21's release. The agreed layout (19b) has the context server, the
manager, the policies, the LLM calls and tokenizers and the hook server in `galaxia/agents/context/`; until now no step
moved them, as `ag` was kept largely as it is. They move here, as renames: the code unchanged, `ag/` gone.

**Where each part goes:**

| Today | Goes to |
|---|---|
| `ag/ag_interface/` (what a policy implements: policy, store, event, LLM, tokenizer) | `context/interface/` |
| `ag/ag_harness/manager.py` (insert, read, build for a group) | `context/manager.py` |
| `ag/ag_harness/server/` (the per-group process the router starts) | `context/worker/` (the router stays `context/server.py`) |
| `ag/ag_harness/store/` (the context side's tables, the overlay, merges, migrations) | `context/store/` (the side that becomes `agents/context.db`) |
| `ag/ag_harness/home/` (group settings; `claim`, `hold`, `insert`, `build`, `complete`) | `context/settings/`, as the one-repo plan's 3.11 shapes it |
| `ag/ag_policies/` | `context/policies/` |
| `ag/ag_tools/llm/`, `tokenizers/`, `worker.py` | `context/llm/`, `context/tokenizers/`, `context/worker/` |
| `ag/integrations/tools/hook_server/` | `context/hook_server/` |
| `ag/integrations/tools/ag_connection/` (a hook's client of the context server, Python and TypeScript) | `context/client/`, merged with today's `context/client.py` |
| `ag/integrations/tools/ag_orchestrator/` (a model call's routing: adaptor, `call_ag`, counting, the proxy hook) | `context/calls/` |

**Not context management, so elsewhere:**
- `ag_orchestrator/session_files.py` and `records.py` (each harness's own session file followed: a message typed
  mid-turn, Esc, a question answered) -> `harnesses/` (reading each harness's format) and `runtime/` (recording it):
  input to an agent's state.
- `ag/ag_harness/platform.py` (the file by which `ag actors` finds the platform) -> core's home paths, what is left
  of it with one command.
- Deleted: both doorbells (`ag/ag_tools/notify.py`, `ag/ag_harness/store/notify.py`; step 21 replaces them with the
  log service's feed), `ag_orchestrator/migrate.py` (a one-time copy of old tables; the home move makes it needless),
  `ag/ag_pollers/` (step 20).
- `ag/cli/` -> `galaxia/cli/`, the `galaxia` command: `galaxia actors`, `groups`, `apps` and the rest. `agapps`, agents'
  Python library for apps, keeps its import name and moves with it.

**How:**
1. One commit of renames only (`git mv`, so `git log --follow` keeps each file's history), the imports rewritten by
   a script from a mapping table (about 130 files: ag's own, the agent layer's few, the tests'). The platform imports
   nothing of ag; it only runs `python -m ag.cli`, which becomes the `galaxia` command's own.
2. In the same commit, module paths written as text: the launch commands of the context worker
   (`-m ag.ag_harness.server`), the hook servers (`-m ag.integrations.tools.hook_server.hook_server`) and `ag.cli`, and
   the TypeScript imports in pi's and opencode's plugins.
3. A second commit for the parts that go elsewhere and the deletions, apart from the renames.
4. `tests/test_layers.py`: `context/` under the agent layer's rules (it imports `model` and `store`; none of
   `runtime`, `coordination`, `view`), and its last exceptions for ag gone.
5. `ag_tests/` moves under `tests/`: one suite.

**Outside the code:**
- `config.toml` names the policy by module path (`class = "ag.ag_policies.proactive_context_manager:..."`): the home
  move's one-time script rewrites it, with the other settings it moves.
- The `ag` command goes (as step 21 had it). Agents' instructions come from the new code: from their first call after
  the update they say `galaxia actors`. The user's own terminals' `ag` (actor-gatherer's) is not touched.

**Policies stay pluggable, as in ag** (the user's requirement): a new context management policy is plugged in
without changing Galaxia's code.
- *The contract* is `context/interface/` (ag's `ag_interface`, its classes unchanged: `Policy`, `Read`, `Context`,
  the store, `Event`, `LLM`, `Tokenizer`, `Jobs`): the one public, documented interface a policy builds on, kept
  stable; a change to it is a versioned change, said in its module doc. The tables a policy reads stay as they are:
  the context server attaches `log.db`, so its SQL runs unchanged after the split.
- *Named in settings, never in code:* a group picks its policy by name (`policy = "..."`); a policy is a class
  named `module:Class` (any importable package) or a file in the home's `plugins/` folder (`file = "mine.py"`,
  `class = "MyPolicy"`), with its `options`, built with whichever of `format=`, `llm=`, `options=`, `tokenizer=`,
  `jobs=` it takes, the same keys as ag's `config.toml`. Variants are the same class with other options. The model a
  policy calls is chosen the same way (`[policies.llm]`: provider/model, endpoint).
- *The built-in policy is one plugin among others:* `context/policies/proactive_context_manager/` imports only
  `context/interface/`, its policies' shared tools (`context/policies/tools/`) and its declared packages; nothing in
  `context/` (the manager, the worker, the router) imports a policy by name, it loads the one settings name.
  `tests/test_layers.py` enforces both.
- *Proved by a test:* a policy that is not in the `galaxia` package, once as a file in a scratch home's `plugins/`
  and once as a separately installed package, chosen only through settings, builds a model call's context end to end.
- *Changed while agents run:* a policy or its options changed applies with `galaxia restart --context`, as now.
- A policy written against `ag.ag_interface` changes one import line; none exists outside the repo.
- Pollers are no longer classes named in settings: they are `context_source` apps (step 20, as planned), pluggable
  without a code change, in any language.

**Why in step 21's release:** it already takes a full restart (the home move, and the supervisor's new code), so no
process from before keeps running, and no forwarder is needed at the old paths. At any other restart one would be:
running agents start these modules by path.

**Checked by:** the Python suite (with ag's tests), the TypeScript tests, AgentAPI conformance, Chat's replay tests;
the home move rehearsed on a copy of the home before it is run on the user's.

As built (step 21, on the branch `step21`: not on main -- the release takes a full restart and the home move, done
by galaxia-switch/step21-switch.sh, beside the checkout):

- *The commits*, renames first, alone: (1) e11d0549, ag's code moved by `git mv` from one mapping table (178 files),
  its imports and module paths rewritten by a tool -- ag/ag_interface -> context/interface/, ag_harness/manager.py ->
  context/manager.py, ag_harness/server/ -> context/worker/ (ag_tools/worker.py its jobs.py), ag_harness/store/ ->
  context/store/ (ag_harness/__main__.py its __main__.py), ag_harness/home/ -> context/home/, ag_policies/ ->
  context/policies/, ag_tools/llm, tokenizers -> context/llm, tokenizers, ag_tools/imports.py, log.py ->
  context/imports.py, diagnostics.py, integrations/tools/hook_server -> context/hook_server/, ag_connection ->
  context/client/ (beside client.py, its __init__.py), ag_orchestrator -> context/calls/, ag/cli -> galaxia/cli/
  (application_layer/cli its platform.py and supervised.py), ag_tests/ -> tests/context/ (one suite: a package of it,
  its helpers by name, its folder on the path after tests/'); (2) 68f044d6, what is not context management out:
  calls/records.py and session_files.py to harnesses/ (they run in the hook servers, beside each harness's hook, and
  read each harness's format: the plan's "runtime/ (recording it)" is the hook's, not the runtime's), calls/migrate.py
  and runtime/migrating.py deleted, agent_layer/ and gatherer_agent.md deleted, the hook classes ClaudeHook, CodexHook,
  AntigravityHook; (3) 899aa002, the home laid out as step 21's (below); (4) a6f12266, the `galaxia` command alone, the
  settings' sections renamed, the flags, the policy plug-in test; (5) 9664a754, messages from before read as before
  (found by the rehearsal), the layers' rules and the tests.
- *The home* (3.8): config.toml, groups/<group>.toml, plugins/ at its top; log.db (the log: events, event_types,
  event_type_properties, _withdrawn) and agents/ (agents.db, context.db, coordinator.md, logs/ -- each group's in
  logs/groups/, the hook servers', llm/ --, bin/galaxia); run/ (supervisor.*, log.sock, galaxia.sock -- AgentAPI's, was
  agent.sock --, agents.lock and agents.pid, context.sock, address.json -- the platform's, by which `galaxia actors`,
  agapps and the platform's commands find it: platform.json gone --, desktop-token, hook_servers/, readers/,
  runs/<harness>/). GALAXIA_HOME is the one home variable: the context side's home (ag's <home>/ag) is Galaxia's.
- *The split and the attach*: the context side's connection opens agents/context.db and ATTACHes log.db as `log` --
  read only where the log service writes it (GALAXIA_LOG_SOCKET of the home: a transaction of the context side then
  takes no lock of the log: measured, a BEGIN IMMEDIATE over a read-write attach held the log's write lock), read and
  written where none runs (a test's home, the context code's own commands). Its SQL runs unchanged; what is MADE of the
  log's tables is made in its schema by name (core/log/schema.py's `where`: CREATE INDEX resolves to main otherwise).
  No view or trigger of the context side names `events` (checked: _read_items and _reads_context name the context
  side's tables alone). The agent layer's readers (core's query library `connect`, the store's `group_db`) attach
  agents/context.db to the log read only (`context`); `tables()` lists every schema's.
- *Following new properties*: before a read or a made item is recorded, the context side's `_reads` and `_made_items`
  get a column for each property the log has (store/schema.py's `follow`, from store/operations.py's `_given`), the
  read log's index and trigger made again -- whoever declared it (the log service, another process).
- *The overlay*: both files read only; a side call writes the context side's tables alone -- the policy interface has
  no event insert, so section 8's question is answered: no temp events table is needed; a write to the log is refused,
  never copied.
- *One log*: no per-group database any more: `merged` always, store/merge.py and its command deleted; a group's
  members are its `group` records -- a log with none yet, in a home of one group, has every channel in it (what its
  first record would say: a test's crafted home). One consequence the tests show: a group with no records reads the
  home's log (no "no database for gatherer" any more).
- *The context side's feed*: context/feed.py's `changed` (one short connection to run/context.sock, at most 0.25 s,
  never raising), the context server's `follow` and `changed` ops fan it out; the agent service follows it
  (view/feed.py's ContextFollower, again every second while none answers). Both doorbells deleted (context/notify.py,
  store/notify.py) and core's (core/log/doorbell.py); the fallback watches the call log's folder alone (the log
  service's `follow` tells of every event). The LLM clients take `home` for it (was `listeners`).
- *The command* (3.9): `galaxia` alone (galaxia/cli/main.py's `main`): start, stop, restart, status, home; actors, apps,
  tasks, groups in this process (GALAXIA_PLATFORM an agent's, else run/address.json's); `galaxia config` and its
  list | groups | show | new | model; `galaxia <harness> [--group G] [what to ask]` and `galaxia attach <agent>`
  (galaxia/cli/attach.py: AgentAPI's start, then type / output_after / resize; closing the terminal detaches, the agent
  goes on). Choice 4, Ctrl-\ to detach, made after: the fifth worker's, below. The `ag` console script is gone; an
  agent's PATH has agents/bin/galaxia first; what agents are told says `galaxia actors|apps|tasks` -- from their first
  call after the update: the policy's guide is the only item of a model call's context that differs old to new
  (below).
- *The settings* (3.11), read from their new names (the KEYS tables map nothing now): [context] policy, [context.model],
  [context.policies.<name>] (the user's own; the built-in policy by name, settings/context.py's BUILT_IN), [groups]
  context_sources (no pollers: a group's file lists its context sources), [start] group, [harnesses.<name>], [agents].
  AgentAPI's `config` answers in its shape as before (its `pollers` a new group's context sources): no wire changed,
  no protocol bump, the Settings app unchanged.
- *Environment and flags*: AG_* -> GALAXIA_* (AG_ACTOR GALAXIA_AGENT, AG_GATHERER GALAXIA_GROUP, AG_CODEX_AG_ROLE
  GALAXIA_CODEX_ROLE, the rest by name; AG_HOME gone: tests/test_suite_home.py holds that nothing reads it); --gatherer
  is --group (the command, the context code's contract, the background worker, the stub).
- *Policies pluggable* (the user's requirement): tests/test_policy_plugins.py -- a policy outside the package, once a
  file in a scratch home's plugins/ and once a package pip-installed apart (a wheel), named only in config.toml and a
  group's file, builds a model call's context end to end through the log service and the context server; nothing of
  the context side but its policies names a policy.
- *Left* (not done in this release's branch: each a change of its own, to land before the switch or with a later
  full restart):
  - szeighami/ag archived: the user's.
- *Finished* (the release's second worker, on the same branch): the tests follow the change, the faults they found
  fixed, the suites never run on the branch run, the apps' repositories ready for both commands, Chat's views as quick
  as on main, the tooling safe; what is still left below.
  - *The Python suite*: 3,240 tests, the same results as origin/main's (failures only the known load flakes, each
    passing alone). The tests now speak step 21's names (--group, [start]/[harnesses]/[context]/[groups], the agent's
    own `galaxia`, agents/logs/, run/) and its one log: a channel's `group` record is its first row; a group with no
    records reads the log (no "no database for gatherer"); a home with no log is where a write is refused; the tests'
    two databases read as tests/joined.py opens them; ag's in-terminal launch through the command's `run_here`.
    tests/test_settings_files.py: the old readers on the settings as they were (tests/settings_before.py: main's own
    templates, a group's gatherer.toml as ag wrote it) against the new readers on the same settings as the home move
    rewrites them (its output kept there as data; GALAXIA_HOME_MOVE naming move.py checks it against the script);
    the old values said in step 21's names first, what still differs listed with why (MOVED_EXPECTED).
  - *Faults the tests found, fixed*: (1) the context side never wrote through the log service -- its `service()`
    compared the service's socket with the one of the home's parent folder (ag's home was <home>/ag), took itself for
    another home's process, attached the log read-write and wrote events beside the service; (2) file activity took
    the user's whole home folder for Galaxia's (the view's `ags` passed the home's parent): every change under it was
    no call's unless a call said it wrote the file; (3) a declare through the log service made the read log's index
    before the context side's tables had the new property's column ("no such column: p_channel" on a new home): the
    properties followed first (schema.follow); (4) `galaxia --group G <harness>` took G for the command; (5) the
    context model's CLI client kept GALAXIA_* (it dropped AG_* alone); (6) the agent service's fallback no longer
    watched the home's databases, which the context side's feed counts on for a change no one told: log.db and
    agents/context.db, with their -wal, compared again; (7) the settings view offered no context source and
    set_defaults took any name: those there are offered, an unknown one refused, as an unknown poller was; (8) the
    page read envelopes and watch updates by `ag actors ...` alone; (9) `galaxia config insert` into no group made one
    (it asked for the group's database, which the one log always is): refused by the group's settings file. Smaller:
    the hook client's log in agents/logs/; the read log's move finds the one context database; the help, a refusal
    and `galaxia home`/`status` named --gatherer, [cli.harnesses], ag's home; coordinator_over declared by a module
    the platform's store loads (coordinator_over.py).
  - *Chat's views, 23.6 s -> 35.4 s, found*: not the attach (one connection, the same plans) -- the home move's
    ANALYZE. The home's databases never had statistics, and the queries are written for the planner without them; with
    them, a conversation's page (core's query library's `span`) took the rowid's range over the whole log in place of
    the channel's index (fetchall 0.34 s -> 6.05 s for the same 175 calls). The move runs no ANALYZE now. Chat's view
    of the 40 sessions on the live home's copy, old code on the old layout then new on the moved one, alternately, the
    machine shared (load 4.4): 15.99, 14.93, 14.88, 14.53 s -> 14.23, 14.06, 14.67, 14.57 s.
  - *The apps*: galaxia-latex (its instructions and its refusal name `galaxia apps call ...`, and `ag apps call` on an
    older platform; runs.py keeps GALAXIA_AGENT/PLATFORM and AG_ACTOR/PLATFORM from a build, which gets
    GALAXIA_PREVIEW_* beside AG_PREVIEW_*), galaxia-terminal (GALAXIA_AGENT/PLATFORM dropped beside AG_*; its test of
    the homes for either platform), galaxia-slack (GALAXIA_SLACK_* tokens first, AG_SLACK_* else; "Galaxia connects"),
    every README (`galaxia apps install`, GALAXIA_APPS_PATH): each works on the old platform and the new (their tests
    on both), on each repository's main; step21-switch.sh updates every app installed from git once the new platform
    answers (`galaxia apps update <app> --yes`).
  - *The tooling*: the scratch scripts of p4b/, p5/, p5c/, p6/, step20c/ (76) source scratchpad/guard.sh first: the
    shell's AG_*/GALAXIA_* dropped, the homes a scratch one's (`guard_home` refuses the live ones), every process the
    script started -- marked in its environment, or its folder in its command line -- stopped on any exit (a trap).
    step21-switch.sh and update-platform.sh name the home outright (GALAXIA_HOME=<the home>, never the shell's);
    the switch stops the platform it started if it fails after; update-platform.sh updates a home laid out as before
    step 21 as before (it refused it), to anything but step 21's commit. move.py: no ANALYZE; the settings checked as
    UTF-8 TOML before anything changes; a group file listing its context sources keeps them (its pollers dropped: a
    second key made it no TOML); a built-in policy's options kept, its class line dropped; a config with no [pollers]
    gives a new group none (`[groups] context_sources = []`), as before; [pollers] default read as TOML.
  - *The other suites*: AgentAPI's conformance (test_agent_api, test_loopback), the harnesses' conformance, Chat's
    replay tests: in the Python suite, passing; Chat's backend's tests (node), the TypeScript plugins' tests, every
    package's typecheck, lint, format and unit tests: passing (the desktop app's test of homeOf, which the rename had
    made name GALAXIA_HOME twice, mended); the Chromium specs of Chat, the Sidebar, Groups, the Monitor, the Launcher,
    the new tab and the app agents: 89 of 89 (groups-nested's long-idle group made from the demo group kept its
    `changed`, which the one log gives it: mended); the eight apps' repositories against the branch: Python, Notes'
    vitest and every browser test passing (LaTeX's editor.spec.ts:45 failed under load in two engines, and passes
    alone, as on main).
  - *Rehearsed again* (scratchpad s21b/rehearse.sh, guarded): a fresh copy of the live home, the live checkout's
    commit (209f05d5) on it with two stub agents in terminals, then step21-switch.sh itself on a local clone
    (GALAXIA_SWITCH_*: --to c784af24) and its --back. The switch: the platform down 19 s, all 44 s (the move 2 s; every
    app updated to its newest commit: latex c017622, terminal 7aac90d, slack 9d5a0af, ...); back: down 12 s. Old
    against new: every agent's status 541 of 541, reach 541 of 541, Chat's view of the 40 sessions 40 of 40, the
    context side's tables the same, events the same but the two agents' ends; a model call's context the same for 4
    of 10 groups, the others but the policy's guide (the log's file, `galaxia actors`); the home the same but the
    apps' version (updated), the two agents' end, and four groups' policy (None -> proactive_context_manager: the old
    code wrote their files while it ran -- old against the way back differs the same). Old against back: the same.
    Seconds, old / new / back: the home 0.08 / 0.06 / 0.07, status 0.07 / 0.05 / 0.05, reach of 541 agents 381 / 383
    / 403, contexts of 10 groups 14.4 / 9.0 / 9.4, Chat's 40 views 18.9 / 19.4 / 19.7 (the machine shared); the old
    platform up in 22 s; an agent of before messaged after the switch: its terminal again at once. Nothing left
    running, the copies deleted.
  - *The `gatherer` columns, and the list's folders out of agents.db* (the release's third worker, on the same branch;
    the "Left" item before): no migration code -- step 21's one-time home move does both (galaxia-switch/home-move/
    move.py, its steps 2b and 2c), so they go into this release.
    - *Renamed* `gatherer` -> `group_name`: agents.db's sessions, watches, merged_groups; galaxia.db's avatars, hiding,
      saved, seen, tasked, tasks, tasks_grouped, titles -- 67 SQL literals in 13 modules (a tool that reads the code's
      string tokens, each change looked at), the stores' GROUP_COLUMN rule and their move, merge and discard
      statements, the model's names for the columns (store/agents.py's COLUMNS and NAMES, watches.py's COLUMNS), and
      the tests' crafted tables (21 literals). No `group_name AS gatherer` was needed: the rows read by name become the
      model's Agent and Watch in the store (`_agent`, `_watch`), and the wire's `gatherer` is the model's
      (Agent.session()) -- AgentAPI's wire, its protocol and the system tier unchanged. sessions' `over`, `app` and
      `app_instance` (the platform's, which the home move took and dropped) are gone from its statement and its added
      columns too.
    - *Kept, and why*: the wire's word (`gatherer` in AgentAPI's dicts, the system tier's bodies, the page's home); the
      platform's Python names (`gatherer` parameters: outside 20c's rename, as before); the policy interface's public
      names (20c: `gatherer_id`, GathererStore, Gatherers) -- no policy's SQL reads a `gatherer` column: the log's tables
      and the context side's 13 have none (checked), so nothing a policy reads changed; the folder tables' names
      `gatherer_folders` and `gatherers_filed` (the plan carries them as they are; their columns renamed); tables of a
      feature removed since, which no store declares (agent branches' `projects`, `branches`: tests' BRANCH_TABLES)
      keep their column -- nothing reads them, and the move renames the declared tables alone.
    - *The folders, the platform's database* (folders/kept.py, declared through the platform's store, MODULES gains
      `folders.kept`): `folders` (id AUTOINCREMENT: its sqlite_sequence the highest id ever kept), `filed` (an actor in
      a folder of its group: one row an actor), `placed` (an app's instance, "app:<id>", or a group placed in another's
      folder, "group:<name>", keyed by the item, the folder NULL at a group's top), `folders_changed` (a group's, in
      seconds), `gatherer_folders` and `gatherers_filed` (the folders above groups, as they were). kept.py keeps its
      internal shapes (`records()`, `put()` of folder/group/filed changes, `change_in_group` on a copy in memory, its
      changes put in one transaction); its `merged()` branches, `copy_in`, `ensure`, the log writer, SERVICE and
      `app_agents` (app_agents.py's `taken_in` with it) are gone; tests/test_layers.py's STILL_OPENS is empty. What the
      agent layer tells of (store.py) reaches them as the records did: an actor moved leaves its folder (groups.py files
      it after), an app's row goes with its instance; a merge drops the group's actors' rows, its `changed` and its
      place among the folders of groups, and leaves its folders, apps and placed groups for groups.py's `merge`, which
      reads them after the agent layer's merge (moving them on the notice lost a placed group: found by the tests).
      Filing an actor changes its group's `changed` (the agent layer's record of it once did). Groups of one, where a
      group placed in another's folder is one, are the home's (AgentAPI's `home_agents`, read only then), no longer
      the records'. A coordinator's known scopes are kept per AgentAPI and home (coordinators.py's `_had`), no longer
      by agents.db's inode.
    - *The home move* (move.py, a .bak beside it): step 2b, the list's folders -- each item's latest of the log's
      records, as kept.py read them (its `_read`, ported; a home whose folders were never copied into its records first
      given them, as `copy_in` did), agents.db's folders above groups as they are -- written into galaxia.db, read back
      as step 21's kept.py reads them and compared with what the old one read (refused if they differ, or if the
      highest folder id is not kept), then agents.db's folder tables dropped; step 2c, the columns renamed (ALTER TABLE
      ... RENAME COLUMN), counted before and after on both files (refused unless none `gatherer` is left). The dry run
      says both: what kept.py read (`kept_read` in its report), the rows it would carry, the columns before and after.
      Also: the environment variables a setting names, under step 21's names (AG_LLM_MODEL -> GALAXIA_LLM_MODEL, ...:
      the live config's comments name three).
    - *The supervisor under core* (the user's decision, 2026-12-01): `git mv galaxia/supervisor galaxia/core/supervisor`
      in a commit of its own; core's client starts it by its new path (SUPERVISOR, from galaxia/core/), and run as a
      script it finds the checkout's root a folder further up. Still run as a script (`python -I -S`), never imported:
      galaxia/core/__init__.py imports nothing, so none of core is loaded in it. tests/test_layers.py: its rule walks
      the new folder; nothing imports it; core's package file imports nothing; run as core's client runs it, it loads of
      Galaxia only its two utilities' packages. update-platform.sh's full-restart paths name galaxia/core/supervisor
      (and the old place, and galaxia/utils/processes, which it imports too); step21-switch.sh checks the commit has it
      and, once the platform answers, that the supervisor runs from galaxia/core/supervisor/supervisor.py. The switch
      is a full restart: nothing more is asked of the user. (restart.sh, step 18's, pinned to a commit before step 21,
      is left as it is.)
    - *The apps drop the old platform's names* (the user's decision, 2026-12-01): each of the eight apps' repositories
      has a `step21` branch, one commit fast-forward of its main, that names `galaxia` and GALAXIA_* alone; main stays
      on the commit that takes both names until the switch, as the old platform installs main's newest at any time (the
      Apps page, `galaxia apps update`, update-platform.sh --apps). step21-switch.sh (6b): checked first, in its dry
      run too (`gh auth status`; each repository's step21 the commit it names, its main the one before or step21
      already, step21 ahead of it); once the new platform answers, each main fast-forwarded to its step21 (`gh api -X
      PATCH .../git/refs/heads/main -f sha=<step21> -F force=false`), then the installed apps updated; on --back, each
      main at step21 reset to its both-names commit (force=true). Only on the user's own home: a rehearsal (a
      GALAXIA_SWITCH_HOME, or a copy) leaves GitHub alone and installs the step21 branches from local clones its
      home's install records name. move.py renames nothing of the apps: Slack's tokens are in its data
      (credentials.json), carried as they are.
    - *Checked*: the Python suite (3,238 tests before the supervisor's move: WatchTest, the sandbox's, and two load
      flakes, each passing alone; 3,239 after it: WatchTest alone); test_layers, test_types and test_settings_files with
      GALAXIA_HOME_MOVE naming move.py; the Chromium specs of Chat, the Sidebar, Groups and folders (folders,
      folder-close, gatherer-folders, coordinator-folders, groups-*), the list, the tasks and the app agents: 129 of
      131 -- gatherer-folders.spec.ts:24 (a group's row draggable on a fresh home: `merged`, always so on step 21's one
      log, where the spec expects nothing to drag it into) and list.spec.ts:53 (the head's buttons' gap, 80 for 8)
      fail the same on this branch before this work (4b0a0901), so are left: neither is of this change.
    - *The tooling*: the test servers left running from the first worker's runs (five, 03:52-04:06) came from
      scratchpad s21/run-py.sh, which set no mark and no trap and left TMPDIR the system's (a run cut short left its
      tests' platforms and log services behind, their homes in /var/folders): it runs s21b/run-py.sh now, which marks
      every process of a run and stops them all at its end; that runner keeps GALAXIA_HOME_MOVE for the settings test.
    - *Rehearsed again* (scratchpad s21c/rehearse.sh, guarded: every process naming the rehearsal's folder stopped,
      the copies deleted): a fresh copy of the live home, the live checkout's commit -- 9eacadaf now, the user's
      checkout having moved on from 209f05d5 -- with two stub agents in terminals, then step21-switch.sh (--to
      4bee8f40) and its --back, the apps installed from bare clones of their step21 branches (GitHub left alone).
      The switch: the move 6.1 s (the split 5.6 s), the supervisor started from galaxia/core/supervisor/, every app
      updated to its step21 commit; the platform down 56 s, all 91 s; back: down 23 s. The machine was shared (load
      6-8: other test runs), so the seconds are slower than the last rehearsal's throughout, old and new alike.
      Old against new: the list's folders the same (9 folders in 3 groups, the highest id 10, 100 filed, 3 apps'
      instances at their groups' tops, 5 coordinator agents over none of their own, 1 scope); what kept.py reads the
      same, the old code's of the records and step 21's of galaxia.db, and the move's own reading (dry run and run)
      the same as the old kept.py's; the columns 2 -> 0 (agents.db: sessions, watches) and 8 -> 0 (galaxia.db);
      every agent's status 541 of 541, reach 541 of 541, Chat's view of the 40 sessions 40 of 40, the context side's
      tables the same, events the same but the two agents' ends; the settings the same but the pollers' names (3.11:
      file_changes -> file_activity); a model call's context the same for 4 of 10 groups, the others but the policy's
      guide; the home the same but the apps' version, the two agents' end and four groups' policy (None ->
      proactive_context_manager, as the last rehearsal found: the old code writes their files as it runs). Old against
      back: the same (contexts 10 of 10, Chat 40 of 40, settings, folders, context tables) but one agent of the copy,
      at work in the live home when it was copied, whose turn went stale with the half hour since (running -> idle:
      its status, and six agents' reach that lists it). Seconds, old / new / back: the home 0.35 / 0.08 / 0.10, status
      0.07 / 0.14 / 0.07, reach of 541 agents 646 / 643 / 608, contexts of 10 groups 109 / 83 / 113, Chat's 40 views
      43 / 37 / 42; the old platform up in 39 s; an agent of before messaged after the switch: its terminal again in
      1 s.
- *The release's fourth worker* (on the same branch; main merged in three times, to b6f8bea4, 3a125ca0 and 5ed28244,
  without conflicts: none of main's fixes touched a file step 21 moved):
  - *The two Chromium specs the third worker left*, at their causes. Both pass on main's browser home and fail on main
    the same way once that home is one database (tests/web_home.py --merged): step 21's one log makes every home what a
    merged home was on main (the user's own among them), which main's tests' home was not. (1)
    gatherer-folders.spec.ts:24: a group's row was draggable on any merged home (the Sidebar's list/model.ts), so in a
    home of one group it could be dragged with nowhere to drop it. Now draggable where it has somewhere to go
    (`hasWhereTo`): a folder of gatherers, or in the one log another group shown to merge it into or place it in, or out
    of the one it is placed in -- as on main for a home with a database per group and for a merged home of several;
    list/model.test.ts says each case and fails without it. (2) list.spec.ts:53: the head on the one log has an actor on
    its own and, where a harness runs here, the coordinator agent over everything beside the new folder, as merged homes
    have on main; the spec measures each of its buttons (4px between the two that make something new, list.css's
    margins, then 8px). At the list's narrowest (200px) that head overflowed and its fold went under the page's hide
    button -- on main's merged homes too: its title now gives way, cut short (list.css). A folder of gatherers' line has
    the coordinator agent's start, as on main's merged homes (Menus.tsx's GfActs): the spec says so. Neither expectation
    names the coordinator agent's buttons, which CI's runners (no harness on their PATH) do not draw. Settings' menu has
    "Manage groups" on a merged home (home-drawn.ts), so on every home now: its screenshots, Linux's and macOS's,
    written again and looked at.
  - *The harness type cleanup* (the user's decision of 2026-12-01: a default harness kept, Claude Code, for an agent
    whose harness nothing recorded):
    - *The types*, the model's (model/agent.py; the glossary says them): `HarnessName = NewType("HarnessName", str)`,
      `GroupId = str` beside `AgentId`, `Role` (COORDINATOR; None for none) and `RunPhase` (starting, running, idle,
      terminal, stopped, failed: every phase the runtime sets, the store's `status` column -- the glossary's run phase,
      not the reducer's status), both `enum.StrEnum`, so their words are what the store's columns, the log's records
      (the runtime's facts) and AgentAPI's wire say, as before (str(), f-strings and json.dumps give the word; a `(str,
      Enum)` gives "RunPhase.IDLE" to str() and f-strings from Python 3.11). DEFAULT_HARNESS stays the model's, a
      HarnessName. Agent's `group` and `started_in` are GroupIds, `harness` a HarnessName, `status` a RunPhase, `role`
      an Optional[Role]; `session()` says them as words. HarnessName also for HomeAgent's, AgentRead's, the reducer's
      Memory's and Asked's harness, the registry's `get` and `info`, `harnesses.get`, the Lookup the reducer is handed,
      the runtime's `create`, `start_alone`, coordination's `start`, `_alone` and `_new_with_app`, saves' `plan` and
      `save`, the store's `harness_in` and `agent_harness`, the terminal driver's copy; GroupId for every `group`
      parameter of the agent layer's hand-written parts (model, store, coordination, runtime, state, view, api/local,
      service.py: 47 files) -- the wire's generated modules and the context side's (the policy interface's names) keep
      `str`.
    - *The default given once for an agent of before, by the store*: store/agents.py's `harness_of` -- the harness its
      row or its log records, the default where neither names one -- makes the Agent of a row (`_agent`) and of the log
      (agent_records.py's `agent_harness`, which the runtime's adoption reads), so `Agent.harness` is never empty, and
      is the one place a reader of the log asks for the rules a channel's events are read by where nothing recorded a
      harness (the view's parts, events, watched and status, the reducer's `_info`, coordination's new actor like one of
      the log). What the log records is still handed out as it is: the wire's `harness` of a record is null where the
      log names none, as before. (The runtime's adoption keeps its rule for a recorded harness that runs in no terminal
      here: the default, as before.)
    - *A start that names none, by StartSpec*: its `harness` the wire's new alias HarnessName, its default the data's,
      "claude" (agent_api.json; api/types.py, calls.py and Chat's agent_api.gen.ts generated again; no protocol bump:
      the bytes are a string as before). The platform's makers (organize.py, app_agents.py twice,
      folders/coordinators.py, apps/calls.py) leave it out where nothing names one -- they passed "" -- and History's
      save leaves `save_for_harness`'s `harness` out the same way (its default the same). The runtime's `create` takes
      it by keyword, no default of its own.
    - *`harness_or_default` gone*, from its 11 callers: api/local/agents.py (the start: the spec's), coordination/
      actors.py (a new actor: the store's `harness_of` of what is named or known), runtime/answers.py and runner.py (an
      ask's harness is its agent's: `Asked.of(said, agent.harness)` at AgentAPI's edge), runtime/launch.py twice (the
      Agent's), runtime/saves.py (the wire's, defaulted there), state/step.py, view/parts.py, events.py, watched.py and
      status.py (the store's `harness_of`); tests/test_model_domain.py holds that the model has none.
    - *The wire, old against new* (the branch before this change, dae54685, and after it, 57e2214f), on a fresh
      read-only copy of the live home moved to step 21's layout by move.py (VACUUM INTO and APFS clones, watches
      disarmed, an APFS clone each, the clock held as each call runs): every read call's answer as the wire carries it
      (json.dumps of `plain`) -- 6,240 answers, 968 MB: each agent's session, covering, now, state, records, `galaxia
      actors list` and `coordinators`; each group's events, tasks, finds, app events; the home with and without app
      records; 40 sessions' detail, events, transcript, history, bodies, parts, reads -- byte for byte the same, but 27
      sessions' `kept`, the time each run's own platform marked an agent the live home ran kept as it started (the noise
      every comparison has had). The old side's process ended part way through once (at 4,477 answers, nothing said):
      its run was resumed from there, the answers before taken as given.
    - *Checked*: pyright clean (the same parts, strict where they were); the Python suite as before (WatchTest alone
      failing: FSEvents in the tool's sandbox; 3,243 tests); tests/test_model_domain.py's new HarnessTest and EnumsTest
      (the store's default for a row naming none, a start's for a spec naming none, the enums' words in a session, in
      JSON and in an f-string); the Chromium specs of the list, folders of gatherers and Settings on macOS.
  - *CI's jobs on step21, run here as .github/workflows/tests.yml runs them* (GitHub cannot run them now: a billing
    block): each job's steps as the workflow has them, on a copy of the worktree (its tracked and unignored files), the
    Linux ones in Docker -- Playwright's image of the lockfile's version (mcr.microsoft.com/playwright:v1.64.1-noble:
    Ubuntu 24.04, its browsers), Node 22 and a CPython 3.11 of python-build-standalone (setup-python's), 4 CPUs, DejaVu
    fonts as GitHub's runner has -- the macOS one here, on a fresh Python 3.11 venv with no harness on PATH (scratchpad
    s21d/ci: dkr.sh, in-container.sh, local-context.sh). *python*: 3,243 tests, one error -- test_platform_app_host's
    PanelToolTest in its tearDown, "Directory not empty" (a late write in the home as it is removed: the tearDown flake
    ci-flaky-tests knows), passing 8 of 8 run again in the image; the whole job again on the fixes (f87cb9e1): 3,243
    tests OK (3 skipped). *context*: Ubuntu 1,248 tests OK and the TypeScript plugins' 52; macOS the same (1 skipped).
    *frontend*: gen_types failed -- Chat's and the Sidebar's types.gen.ts stale on the branch since step 21's command
    rename (the routes' docs say `galaxia actors`, `galaxia apps`, `galaxia groups`): generated again, then every step
    OK (types, kit, app SDK, typecheck, lint, format, unit tests, build, panels' lint), and again after main's last
    merge. *desktop*: OK. *browser* (Chromium, Firefox, WebKit, one after the other): 353 / 351 / 351 passed, failing
    gatherer-folders.spec and list.spec in all three (the coordinator agent's buttons, which CI's runners, no harness on
    their PATH, do not draw: the specs fixed above) and settings.spec's menu screenshot in Chromium (Manage groups:
    written again); the whole job again on the fixes (f87cb9e1): Chromium 356 passed (1 skipped), Firefox 353, WebKit
    353 (4 skipped each), none failing, none flaky; and once main's last merge was in (the Sidebar's press,
    list-hide.spec), those two specs with the list's and the folders of gatherers' in all three engines: 18 passed in
    each.
  - *Rehearsed again* (scratchpad s21c/rehearse.sh, guarded, as before: a fresh copy of the live home, the live
    checkout's commit 9eacadaf with two stub agents in terminals, then step21-switch.sh --to 459733e3 -- this worker's
    code, before main's last merge and the screenshots -- and its --back, the apps from bare clones of their step21
    branches, GitHub left alone): the move's split 10.1 s (its dry run 28.3 s), every app updated to its step21 commit;
    the platform down 94 s, all 152 s; back: down 41 s, all 58 s; the old platform up in 67 s; an agent of before
    messaged after the switch: its terminal again in 1 s. Old against new: every agent's status 542 of 542, Chat's view
    of the 40 sessions 40 of 40, the context side's tables the same, the list's folders the same (9 folders in 3 groups,
    100 filed, 5 coordinator agents, 1 scope; what kept.py reads, old and new, and the move's own reading, dry run and
    run, the same), the columns 2 -> 0 and 8 -> 0; reach 541 of 542 -- the one the first agent asked, a stub of the
    rehearsal's in the largest group, its first `galaxia actors list` after the platform started timing out (the
    collector's 60 s) under the machine's load, and timing out the same way on the way back, on the old code: no change
    of the reach, which AgentAPI's answers above show byte for byte; events the same but the two agents' ends; the
    settings the same but the pollers' names (file_changes -> file_activity); a model call's context the same for 3 of
    10 groups, the others but the policy's guide (the log's file, `galaxia actors`); the home the same but the apps'
    version, the two agents' ends and four groups' policy (None -> proactive_context_manager), as both rehearsals before
    found. Old against back: the same (contexts 10 of 10, Chat 40 of 40, settings, folders, context tables) but the two
    agents' ends, the four groups' policy and that timeout. Seconds, old / new / back (the machine shared with CI's
    browser and Python jobs in Docker and the AgentAPI comparison): the home 0.09 / 0.11 / 0.56, status 0.05 / 0.07 /
    0.07, reach of 542 agents 962 / 1,624 / 927, contexts of 10 groups 305 / 352 / 109, Chat's 40 views 68 / 93 / 45 --
    `galaxia actors`' answers through AgentAPI, timed side by side above on the same copy, 0.835 / 0.825 s each
    (median), old / new. Nothing left running, the copies deleted.
- *The release's fifth worker* (on the same branch):
  - *The harnesses' old launch modules deleted*: galaxia/agents/harnesses/<h>/launch.py, all five, which step 20c kept
    as they were for an agent service of before to import in the window before its restart -- dead since (step 21 is a
    full restart), claude's and agy's importing a facts module that is gone, nothing importing any. What named them
    now names launcher.py (each harness's package doc, its hook's and launching.py's, harnesses/DESIGN.md) or nothing:
    tests/context/test_layout.py's PARTS (so a folder holding one again fails its check) and its test of each
    harness's launcher (`test_every_harness_has_its_launcher_alone`), test_settings_files.py's NOT_THE_HOMES (codex's
    old module named Codex's config.toml). pyproject.toml's package data, test_layers.py and the update scripts in
    galaxia-switch/ named none of them.
  - *What the user sees says Galaxia, not ag* (the user's decision: the app is "Galaxia"): the logo's menu -- its
    heading over the hook servers "Galaxia" (was "ag", drawn AG), "The look, the model Galaxia uses and its settings,
    the apps" (was "ag's model and settings") --; Settings' General -- its heading "Galaxia", "All of Galaxia's
    settings", "None yet. Galaxia adds them when it first runs a harness.", "... or when Galaxia first runs.", and
    "Gatherer for `galaxia <harness>` runs" (was `ag <harness>`; its tooltip names --group, the flag's name since the
    command's rename) --; Chat's Details ("Galaxia's count", "Galaxia's own count", "Galaxia's budgeted size",
    "segmented by Galaxia", "Galaxia counted", "Galaxia's model calls", "Galaxia's own model calls", "Galaxia's builds
    and model calls", "tokens Galaxia can't see", the context's "Not counted by Galaxia" group: frontend/packages/ui's
    NOT_COUNTED), its History ("Before Galaxia's first task", "Galaxia is splitting / builds / splits ... into tasks",
    "the tasks Galaxia found") and Transcript ("Show system and Galaxia notes", its title); the page's empty main view
    ("Run a harness through Galaxia"); what the Apps page says of Settings and Chat (their manifests' `description` and
    `about`) and of the `config` capability (capabilities.json's `says`); the page the server answers where none is
    built ("A Galaxia wheel comes with it built"). Left as they are: what is no text a user sees (`ag://` links, the
    --ag-* CSS names, data-ag-theme, agKit/agPage, the ag-theme events, the panel messages' `ag` field, a notice's
    `show: ["ag"]`, the context's group key "ag's sections" the page labels "Summarized history"), comments and the
    code's own docs; and the `galaxia` command's own words (its help, usage.py, the config template's comments, some
    messages: about 24 strings in galaxia/cli/ still said `ag`: renamed after the release, below), which are the command's, not the page's. The screenshots
    showing them written again, on macOS (Chrome; no harness on PATH, as CI's runners) and on Linux (Playwright's
    v1.64.1-noble image, as CI): settings.spec's menu and settings, views.spec's details -- each looked at.
  - *Is step 21 slower than the live version? Measured interleaved, and one cause fixed.* The fourth worker's rehearsal
    (old 9eacadaf / new / back: reach 962 / 1,624 / 927 s, contexts 305 / 352 / 109, Chat 68 / 93 / 45) measured each
    side once, one after the other, on a machine loaded by CI's Docker jobs, and timed its own SQL with the product's
    (its `contexts` 300 s were mostly its own queries for each group's newest conversation). Here: two copies of the
    live home from one read-only copy (VACUUM INTO, APFS clones; watches disarmed), one in the layout before step 21
    run by a 9eacadaf clone, one moved by step 21's move.py run by a step21 clone (02a240db), both platforms up the
    whole time on ports of their own, each idle while the other was measured, the sides' order alternating each round
    (scratchpad s21e/bench.sh, bench.py; what is timed chosen once, beforehand, from the log: prep.py); each call timed
    alone. Load 4-5.5 throughout (fseventsd 60-120% of a CPU; Docker's VM had stopped: no CI job ran). Seconds:

    | round | side | home (median of 3) | listing | reach of 541 agents (list + coordinators) | a list / a coordinators (median) | `actors list --all` command (median of 12) | contexts of 7 groups | Chat's 40 views | load |
    |---|---|---|---|---|---|---|---|---|---|
    | 1 | old | 0.055 | 0.012 | 469.9 | 0.510 / 0.502 | 0.717 | 7.05 | 23.8 | 4.0 |
    | 1 | new | 0.068 | 0.012 | 490.8 | 0.538 / 0.521 | 0.643 | 7.97 | 21.1 | 5.4 |
    | 2 | new | 0.050 | 0.011 | 448.7 | 0.501 / 0.490 | 0.674 | 8.81 | 25.2 | 5.2 |
    | 2 | old | 0.056 | 0.011 | 472.6 | 0.519 / 0.507 | 0.665 | 6.77 | 24.8 | 4.2 |
    | 3 | old | 0.065 | 0.015 | 493.2 | 0.533 / 0.523 | 0.634 | 7.19 | 22.7 | 4.8 |
    | 3 | new | 0.068 | 0.012 | 463.7 | 0.505 / 0.498 | 0.609 | 7.16 | 21.8 | 5.3 |

    New against old, item by item over the three rounds (the median ratio): each agent's reach 0.99 (1,620 pairs; the
    rounds 1.05, 0.97, 0.96), each Chat view 0.89, each command run 1.00 -- the same, or new a little quicker -- and each
    group's context 1.07 (the rounds 1.00, 1.22, 1.02). The harness cleanup's `harness_of` (57e2214f) costs nothing
    measurable: the views and the reducer are as quick. The contexts alone, again (bench2.sh: each group's context
    twice in a row, six rounds, interleaved): the first call (the group's worker started) the same, 4.99 / 4.91 s; the
    second, the build alone, new 5% slower in all (3.77 / 3.97 s) and more for the larger groups (duckloop's 350 items
    0.57 -> 0.74 s at the fastest, one of 231 items 0.34 -> 0.40). Profiled in-process (cProfile, 56 builds of the 7
    groups, each tree on its own copy): operations.py's `_given`, step 21's following of new properties, ran PRAGMA
    table_info for each table and each of the log's properties before every made item and read a build records --
    62,592 PRAGMAs, 0.65 s, statements 255,104 against 192,064 before step 21. Fixed: each table's columns read once a
    call and compared as a set (5,216 PRAGMAs, 0.06 s, statements 197,728); tests/context/test_read_log.py holds it (a
    read and a made item with five properties: 4 looks, 20 before; a property declared in the log alone since still
    followed before the next read). Measured again, interleaved through both platforms (six rounds): duckloop 0.65 /
    0.63 s at the fastest, the 231 items' 0.36 / 0.34 -- old / new, the same; in-process, all 7 groups new/old 1.04 and
    1.01 (1.03 and 1.06 before), the one group still a little slower in-process (90 items) 0.96, 1.07, 0.95 over three
    rounds of 20 -- the log's reads through the attach, `rows`, about 10 ms a build: noise beside the build's 0.7 s.
    So step 21 is as quick as the live version: the rehearsal's slower new side was the machine's load. The copies,
    clones and processes deleted at the end.
  - *The detach key* (choice 4, the user's decision of 2026-12-01: Ctrl-\, as dtach and abduco -- the tools closest
    to `galaxia attach`, which attach and detach alone; neither Claude Code nor Codex binds it, where tmux's Ctrl-b and
    docker's Ctrl-p are keys those agents use). galaxia/cli/attach.py's Keys reads what is typed for it as it comes: the
    byte 0x1c, the kitty keyboard protocol's CSI 92;5u (its event type pressed or repeated, its alternates and text
    allowed for, Caps and Num Lock aside) and xterm's modifyOtherKeys CSI 27;5;92~ -- an agent's own screen can switch
    the user's terminal into either through its output, so the byte alone is not enough; a sequence split across reads
    (its start held at most HOLD, 50 ms, then the agent's: Esc alone still reaches it at once); never inside a
    bracketed paste (ESC[200~ ... ESC[201~); the bytes before the key in its read go to the agent, nothing after it.
    Before, in raw mode (ISIG off), Ctrl-\ never quit, as the module doc said: it went on to the agent. A setting
    through the one settings package: `[start] detach_key`, "ctrl-\\" (the default; DETACH_KEYS in model/settings.py,
    StartSettings' `detach_key`) or "none" (every key the agent's; closing the terminal still detaches), any other
    value a ConfigError naming both; the template galaxia writes says it, commented. On attaching, one line on stderr:
    `galaxia: attached to <agent>; Ctrl-\ detaches (the agent goes on running)`. Found on the way, and fixed: attach
    typed, resized and read by the agent's id and never opened its terminal, so `galaxia <harness>` failed at once
    ("the session has no terminal open": the agent started has none until it is opened) and `galaxia attach` of an
    agent with none the same; it opens it now (`open_terminal`, started where it has none, as the page's terminal view
    does) and uses the terminal it names; the detach line on a terminal already gone is no traceback. Checked:
    tests/test_attach_keys.py (each form detaches, with what came before it; other bytes and other CSI-u keys --
    Ctrl-a, Shift-\, Ctrl-Alt-\, Ctrl-\ let go, Ctrl-], Alt-\ -- pass unchanged; each form split at every byte;
    Esc alone given up; a paste holding the key in each form, over several reads and with its end marker split; "none";
    the setting's default, "none", values refused; attach() on a pipe: typed till the key, its line, Esc, a split key,
    "none" till the terminal closes); and for real, on a scratch home with the stub harness, its platform from this
    branch: `galaxia claude` in a pty held by a script -- attached, typed into (the stand-in echoed it), Ctrl-\ as the
    byte: detached (exit 0, its line), the agent `terminal` still; `galaxia attach <agent>` again, Ctrl-\ as CSI 92;5u:
    detached, the agent running; attached once more and the pty closed: the client gone, the agent running still.
- *After the release, on main: the `galaxia` command's own words* (the fifth worker's leftover). What the command says
  -- `galaxia --help` (usage.py's commands, in the command's words: `galaxia config groups | show | new | model`,
  `galaxia status / stop`, `galaxia attach`; ag's `ag gatherers`, `ag show`, `ag home path`, `ag status / ag stop
  [--force]` gone from it), the per-command help (platform.py's: "Galaxia's home", the client commands on "this home"),
  `galaxia config` ("group:", no "gatherer:"), `galaxia config list | groups | show | new` (context/home/__main__.py:
  "context sources" for pollers, "group" for gatherer, its usage named `galaxia config`), the errors and notes
  (main.py's `galaxia:` prefix -- was `ag:` --, "group G exists with policy ...", "a group's name may hold ...",
  "--group ." for "--gatherer .", a launch's "no LLM model set: ... `galaxia config model ...`" -- was `ag model` --,
  "use --group", "is a galaxia command"; context/home's "group G: no ...", "A group keeps its policy", "the context
  model ... runs through OpenAI's Codex SDK"), `galaxia apps` ("this actor's group", "comes with Galaxia", "Galaxia's
  index", "Galaxia doesn't sandbox it"), the config template's comments a new home gets ("The harnesses Galaxia can
  run"; the contract check said as it is now: the adaptor's types against the group's policy), and config.py's
  ENVIRONMENT (its descriptions in Galaxia's words, and the ten GALAXIA_* variables read that it did not list: the
  context test's check of them had looked for AG_* since step 21, so held nothing). What agents are told: the policy's
  guide said "ag sends it to the coordinator agent" (now "Galaxia sends it": the guide's one `ag`; its "the gatherer"
  for the context manager is the policy's own word, kept -- a change there is the guide's whole text again for every
  agent, and its history messages', PARALLEL_MESSAGE's, which a change would make differ from what agents were shown);
  coordination's refusals that `galaxia actors move | alone | folder` hand agents ("Galaxia couldn't make the move",
  "Galaxia didn't move ...", "Galaxia did not take it"); agapps' doc (`help(agapps)`: run/address.json, "Galaxia puts
  this file's folder on PYTHONPATH"). No `ag actors` or `ag apps` was left in coordinator.md, the guide, the
  platform's MCP instructions or `galaxia actors`' answers. Left, each not text a reader sees or not the command's:
  the code's docs and comments; the policy interface's names; flags (`--poller`, `--no-pollers`) and the home
  CLI's subcommand `gatherers` (`galaxia config groups` names it); the runtime's `ag: <error>` a failed launch writes
  in an agent's terminal (sessions.py reads its log by that prefix: why it ended), pi's status words, the hook's and
  the worker's log lines, unreachable refusals (`run \`ag home merge\` first`: the home is always merged since step 21),
  AgentAPI's and the routes' docs (the wire's definition, generated into the front end's types). A test of the
  context suite that failed on main since the detach key (test_layout's: galaxia/cli/config.py imports the model's
  settings, DEFAULT_DETACH_KEY) allows the model's settings beside the context's.
- *The home move* (galaxia-switch/home-move/move.py, outside the repository; section 5): checks (stopped, the migration
  reader done: _migrated "records" and "stays"), the split (the context side's 16 tables, their view and triggers copied
  into agents/context.db with their sqlite_sequence, rows counted both sides, then dropped from the file, which becomes
  log.db; the four old tables dropped; ANALYZE both; no VACUUM), agents.db (caches keyed by old paths dropped; an app's
  own agent taken into galaxia.db's own_agents, `over` into coordinator_over; the columns over, app, app_instance
  dropped), the list's folders into galaxia.db and the `gatherer` columns renamed (steps 2b and 2c, above), the files
  (above; the settings files' times kept), config.toml rewritten line by line (the harnesses' env carried as written:
  choice 7; the built-in policy's class path dropped; [pollers] -> [groups] context_sources), the leftovers deleted
  (chat_kept, the per-group databases: choice 5). Its dry run on the live home, read only: 7.6 s; ag/context.db
  3,732.8 MB, its context side about 260 MB; 2,200.6 MB to delete; 9 settings files rewritten.
- *Rehearsed* on a scratch copy of the live home (VACUUM INTO and APFS clones; watches disarmed; copy.json: the stub
  for every harness), the old code (origin/main 9eacadaf) running with two agents in terminals: stopped whole 0.6 s,
  backed up (an APFS clone, 4.7 GB apparent) 3.8 s, moved 8.9 s (the copy 1.5 s, the drop 0.5 s; the context side
  259.8 MB), the new code up 12.2 s -- the platform down 25.7 s, the code's install apart; through step21-switch.sh,
  the checkout switched, installed and the page built: down 21 s, the whole switch 29 s; its way back (--back): 13 s,
  the old code answering on the home as it was. Old against new: every agent's status 541 of 541; every agent's reach
  and coordinators 541 of 541 (after the old wording's fix); Chat's view of the 40 sessions 40 of 40 (but the view's
  version: the log's high water, two events on); the context side's tables' rows the same; events the same but the two
  agents' ends (session_state); a model call's context, for each group with a conversation (7), the same but one item --
  the policy's guide, which names the log's file and `galaxia actors`; the settings the same but what 3.11 renames
  (a group's pollers ["file_changes"] are its context sources ["file_activity"], the source they already turned on);
  the home the same but the two agents' end. Way back: status, reach, settings, Chat's views, the context side's tables
  the same as before the switch.
- *Running agents across the switch*: not kept -- the supervisor's own code changes (its terminals end with it: the
  agents end), and with it every process. After the switch each is `stopped`; a message to it (Chat, `/api/send`)
  starts it again on its harness's own resume (rehearsed: a stub agent of before, sent a message after, its terminal
  up in 0.05 s). A model call of an agent of before, after the switch, through the new context server: answered from
  the moved log (its first call on a channel with no build waited for the policy's build: 53 s, the policy's way, not
  the split's).
- *Measured*, old then new, on the copy: a model call's context as a side call builds it, per group, 1.24 / 0.87 / 0.57
  / 0.57 / 1.15 / 0.49 -> 0.96 / 1.05 / 0.59 / 0.50 / 1.04 / 0.57 s; Chat's view of the 40 sessions 23.6 -> 35.4 s (the
  machine shared with the rehearsal's other runs); the platform's start 14.6 -> 12.2 s; reach of 541 agents 380 -> 384 s.
- *Found in the plan*: the records' recording is the hook servers' (not runtime/); store/migrate.py (the read log's
  move to stays) stays -- the move needs it run first, and nothing deletes it; the plan's 3.8 has address.json and
  desktop-token in run/: done, so the desktop app must be built again (step21-switch.sh does) to find its token.

#### Utilities: `galaxia/utils/`, the plan (step 20, its first part)

Decided by the user on 2026-11-29. **`galaxia/utils/` holds Galaxia's plain libraries:** code of no layer, that any
layer may use. It supersedes step 20's `galaxia/files/` (now `galaxia/utils/files/`) and the one-repo plan's 3.4
`agents/files/`.

**The rule** (`tests/test_layers.py`): a utility imports nothing of Galaxia but other utilities, and knows nothing of
agents, apps, the home or the log -- the standard library and the third-party packages it declares. Core, the agent
layer and the platform may import one; a utility imports none of them. A module comes here when it is general AND used
by more than one part; one with a single user stays with it until a second appears.

```
galaxia/utils/
  files/       a tool call's files: shell.py (shell commands: sed -i, heredocs, git mv, ...), patches and edits, git's
               own changes told apart, watch.py (the OS's change notices: FSEvents on macOS, inotify on Linux),
               rules.json (what is left out or marked). For apps/file_activity/ (step 20)
  terminal/    screen.py: an xterm's screen as a program left it (cursor moves, scroll regions, the alternate screen,
               wide characters); pty.py: a process started in a pseudo-terminal sized before it runs, resized, its
               output kept. Standard library only
  processes/   whether a pid runs; whether it is still the process recorded, not a later one given its pid (the boot's
               id and its start); a process group ended; which local process sent a TCP request; on Windows, who has
               a file open and when a process started. Standard library only
  logstamp.py  each line a process writes to its log stamped with the time
```

| Today | To |
|---|---|
| `galaxia/agents/harnesses/shell.py`, ag's `file_touches/watch.py`, the library half of step 20's file work | `utils/files/` |
| `galaxia/agents/harnesses/screen.py`, `galaxia/agents/runtime/ptys.py`, the supervisor's own `pty.fork` and resize | `utils/terminal/` |
| `galaxia/agents/harnesses/processes.py` (in the agent layer only so ag and the platform could share it: ag imports it from there), `agents/store/home.py`'s `alive` and `process_alive`, ag's `store/processes.py` and `store/merge.py`'s `_alive`, the hook server's `peer.py`, the platform's `galaxia_home.alive` | `utils/processes/`: the liveness check, written out three times, and the recorded-process check, three times, become one each |
| `ag/ag_tools/stamped.py` and `ag/integrations/tools/hook_server/stamped.py`, two identical copies (the hook server may not import the context manager) | `utils/logstamp.py` |

**Left where they are:** the tokenizers and ag's LLM clients (they implement context management's own interfaces:
`agents/context/`); the store's overlay and `ag_tools/imports.py` (general, but one user each); the avatars and the
logo (Galaxia's own look: the platform's); live documents and the MCP server (services of the platform);
galaxia-fileedit (a repo of its own: apps outside this one install it). TypeScript's shared libraries are
`frontend/packages/` already.

**The supervisor** (the user's choice): it imports the standard-library-only utilities, `utils.terminal` and
`utils.processes`, and nothing else of Galaxia; its own pty code goes. It still runs as a script with `python -I -S`,
putting its checkout's root on `sys.path` itself, and `tests/test_layers.py` holds those two utilities to the standard
library. The cost, accepted: a change to either is a change of the supervisor's, live only at a full restart, which
ends every agent; `update-platform.sh` warns on a pull that brings one, as it does for the supervisor's folder
(`galaxia/core/supervisor/` since step 21).

**Order:** step 20 starts with it, after 19b's phase 6, whose strict layering test names `galaxia/utils/` as the
package of no layer: the moves with `git mv`, then the copies merged into one each with their tests, then the file
activity app on `utils/files/`. Checked: the moved modules' tests, the layering test, the Python suite; measured no
slower: a terminal's output reaching the page, a tool call's files worked out.

As built (step 20, its first part: `galaxia/utils/`; the file activity app and `context_source`, its second part,
wait on the user's two choices):

- *Moved* (`git mv`, the code unchanged, every importer with it): `harnesses/shell.py` and ag's
  `file_touches/watch.py` to `utils/files/`; `harnesses/screen.py` and `runtime/ptys.py` to `utils/terminal/` --
  `ptys.py` keeps its name, as a `pty.py` beside a module that imports the standard library's `pty` is imported in its
  place wherever that folder is first on `sys.path`; `harnesses/processes.py` to `utils/processes/__init__.py`, ag's
  `store/processes.py` to `utils/processes/recorded.py`, the hook server's `peer.py` to `utils/processes/peer.py`;
  `ag_tools/stamped.py` to `utils/logstamp.py`, the hook server's identical copy deleted. The packages' `__init__.py`
  import nothing (the supervisor's import of `utils.terminal.ptys` loads it and the standard library alone).
  watchdog, `watch.py`'s on macOS, was declared already (pyproject.toml; its comment names the new place).
- *Whether a pid runs*, `processes.running(pid, another_user=True)`, for its five copies (`store/home.py`'s `alive`,
  `hook_servers.py`'s `_alive`, the agent service's `_another_runs`, `galaxia_home.alive`, ag's `merge.py`'s
  `_alive`). Where they differed: a pid of 0 or less is no process for every caller (`galaxia_home`'s rule; os.kill
  takes it for a process group, 0 the caller's own, which runs, so the others said True); another user's process
  runs (True), but for ag's home merge, which asks what of the home's own runs (`another_user=False`, merge's copy's
  False); on Windows the process is opened and its exit code read for every caller (`running`'s) -- `galaxia_home`
  took any pid to run there (its callers, the platform's restart, signal SIGKILL, which Windows has not), and merge's
  `os.kill(pid, 0)` was CTRL_C_EVENT there, a Ctrl-C to a console's process group, not a question.
- *Whether a process is still the one recorded*, `recorded.identity(pid)` and `recorded.alive(pid, started,
  start_unreadable=None)`, for its three copies (`store/home.py`'s `process_alive`, ag's `store/processes.py`, the
  hook server's `peer.py` `identity` and `alive`). They differed in one case: a process with the pid whose start can't
  be read (no boot id, a stat too short) -- None, "can't be told", by default, the agent layer's answer; False, "not
  that process", given `start_unreadable=False`, ag's and the hook server's, which ag's store passes (the hook
  server's `not alive(...)` treats both alike). `identity` takes a pid's digits, as ag's did, and gives None for any
  pid that is no number (ag's raised on None).
- *The supervisor* starts and sizes its terminals with `utils/terminal/ptys.py` -- `fork()` (pty.fork), `resize(fd,
  cols, rows)`, `size_of(fd)`, which `spawn` and `Pty` use too -- and imports nothing else of Galaxia: it has no copy of
  a process check (its signals to a process's group are its own), so `utils.processes`, which it may import, it does
  not. Run as a script with `python -I -S`, it appends its checkout's root to `sys.path` (after the standard library's)
  for that import: from a checkout, as the live platform's editable install runs it, and from an installed package's
  site-packages alike. Its protocol is unchanged (1): the new agent service, context server, hook servers and platform
  run under a supervisor started before this; its own change is live at the next full restart.
- *A forwarder* for the processes started before it: `ag/ag_harness/store/processes.py`, which the agent service's
  launches and the ag servers' claims import lazily (between a pull and the restart they would find nothing),
  forwarding to `recorded.py` with ag's own answer. No module an agent's launch settings name moved (the edit guard's
  path, `-m ag.cli`, `-m ag.ag_harness.server`, `-m ag.ag_harness.home`, the hook server's `-m
  ag.integrations.tools.hook_server.hook_server`, the hooks and MCP over HTTP). Deleted once the live platform has run
  this update's restart (step 20's second part at the latest).
- *tests/test_layers.py*: the platform may import `galaxia.utils`; a utility's third-party imports are pyproject.toml's
  dependencies; nothing imports a forwarder (FORWARDERS), relative imports too. ag_tests/test_layout.py: a harness's
  launch may import a utility. New tests: tests/test_utils_processes.py (both checks, each copy's answers, on this OS and
  against a /proc laid out by the test).
- *Left for the second part*: `store/home.py`'s `runs_under(pid, root)` (a /proc walk to a process's ancestors, the
  view's alone) stays until a second user; `watch.py`'s thread names ("ag-inotify") and its reader, ag's
  `file_touches/`, as they were.
- *Checked*: the Python suite (1,892 tests) the same as origin/main's in the same environment -- the five own-ag tests
  (test_runtime_ag, test_galaxia_command) that need Galaxia installed in the running Python fail on both there, and
  pass on both installed; ag_tests 1,360 OK and its TypeScript tests 50 OK (test_harness_kit's rule of what the
  harnesses import, found by the whole run, takes the utilities in); the supervisor's tests and a supervisor run as
  the platform runs it, from a checkout and from an installed-like site-packages, a process in its terminal sized,
  resized and echoing; the hook server run as its own process (`-m`), forwarding, its lines stamped.
- *The same as before, measured* (old origin/main 2b0794d7, new this; interleaved, two rounds): a terminal's output
  reaching a reader -- a mark typed through the platform, echoed into an agent's terminal by the stub, drained into
  the supervisor's ring, read by the agent service, streamed to /api/terminal's reader, each tree on its own scratch
  home and supervisor -- median 5.0 / 4.8 -> 4.9 / 5.0 ms (80 marks a round, none lost; p90 5.9 / 5.9 -> 6.2 / 5.5);
  a tool call's files worked out by shell.py on 1,500 commands agents ran, with their output (reads, changes,
  only-reads, runs-git) -- the same answers (one digest), cold 524 / 509 -> 501 / 504 ms, warm 320 / 312 -> 307 /
  306 ms; importing shell.py alone 24-59 -> 5-12 ms (no longer the harnesses' package first).
- *Live update*: `galaxia restart --agents --context --hooks --web`, the supervisor kept (no page reload: no
  TypeScript, AgentAPI 6, the app protocol unchanged); pyproject.toml's comment changed, so `update-platform.sh`
  installs Galaxia again (`pip install --no-deps -e`), and it says the supervisor's change waits for a full restart.
  Rehearsed (scratchpad step20-utils/rehearse/rehearse.py: 19b-5's, with the window and resizes): origin/main started
  on a scratch merged home with an agent in a terminal, the tree replaced in place, then -- before the restart, with
  the old processes -- the terminal echoing, a new agent launched by the old agent service and echoing, the home read;
  the one restart (1.0 s); after it, under the old supervisor (its pid the same, protocol 1), the agent's process the
  same and echoing, its terminal resized (111x37 read back), a new agent started at 97x29, echoing, resized to 81x23;
  the sessions, every agent's reach and the coordinators over and under it, and the home as the Sidebar reads it, the
  same (the two agents added left out); AgentAPI 6 both sides; the edit guard by its old path refusing as asked.

As built (step 20, its second part, phase 1: the `context_source` protocol, dormant -- no app has a source yet):

- *The app protocol 1.5* (application_layer/interface: definition.json's `protocol` and `added`, its record
  tests/galaxia_schema/1.5.json, the kit's and the Node SDK's generated constant): the manifest's `[context_source]`
  -- `entry` ("module:Class" in the app's folder), `outputs`, `before_call` (true), `texts`, `watches`, `default`
  ("off"; "on" counts for a first party app alone) -- checked against the app's capabilities (`context` for any
  output, `transcript` for `texts`, `reads` naming each watched type; vectors/manifest.json's cases); the interface
  README's "Context sources". A panel or backend of 1.4 runs on as it was: nothing of theirs changed.
- *The SDK* (application_layer/sdk/galaxia_app/context_source.py): `ContextSource` (`started`, `before_call(call)`,
  `watched(events)`, `stopping`; `self.galaxia.events.insert(events, group)`, `.query`, `.log`, `.data`), `Call`
  (group, agent, conversation, folder, since, texts, reset, asked, mark), `NeedReset`, `run`; `python -m
  galaxia_app.context_source --folder F --entry M:C --socket S --name N`, its token in GALAXIA_SOURCE_TOKEN. It serves
  a Unix socket (lines of JSON, requests side by side, `hello {token, role}` first): role "ask" (a worker's
  `before_call`), role "host" (the agent service's `watched`, `ping`, `stop`; up the same connection the source's
  `events.insert`, `events.query`, `log`, ids "s<n>"). What it has taken of its watches is kept in its data folder
  (`watched.json`: {database: row}), told in its `hello`'s answer.
- *The host* (galaxia/agents/context/sources/: the agent layer's, no import of the platform): `found.py` reads the
  apps' manifests itself (AG_APPS_PATH, <home>/apps, the repository's apps/) and runs a first party app's source only
  (another's waits for the platform's grant: step 21's Apps page); a group has the first party sources whose
  `default` is "on" unless its gatherer.toml lists `context_sources` (or `pollers = []`: a group made with none).
  `hosting.py`, in the agent service under the supervisor: each source a supervisor's process named source-<app>
  (restart "always"), started through the client the agent service already holds its agents through -- the
  supervisor's code unchanged, protocol 1 -- taken back by an agent service started again (its record in run/,
  run/source-<app>.json, 0600: socket, token, what it asks, off and why); its host connection; its watches read
  through the view (galaxia/agents/view/watched.py: the log's rows of the watched types after a cursor, each as
  AgentAPI's events read it -- parts through the harness's class, a reply's piece as the event it will be, the
  agent's folder and harness, a script call's own calls with their results) and handed in batches of 500 from where
  it says it has taken them (a restart catches up at most 200,000 rows back; a first run from now); its inserts
  checked (its types; a group it is on; an event naming an agent, one of that group) and written by core's writes
  through the log service; three restarts in a minute: stopped, its record "off", the workers skip it.
  `asking.py`, in each context server's worker (ag's server: the manager asks its Asker after its pollers, before the
  policy reads): for a read with a conversation, the group's sources asked at once, waited for together 200 ms (the
  user's choice 3); one late is stored when it answers, for the next call, and asked without waiting until it answers
  in time again; one asked while its last ask for the conversation is unanswered is not asked twice; an error is
  skipped, its mark kept; each answer logged with its time from ask to answer (logs/context/<group>.log). `marks.py`:
  one mark a source and conversation in `_polls` ("source:<app> <its properties>"; three columns added: start_row,
  last_row, kept); `since` its time, or -- its first ask -- the newest poller mark of the conversation (nothing lost
  across the switch from pollers); with `texts`, what is new after `last_row` from ag's own_raw_texts (`after_row`,
  `upto`: the function the policy reads), all of it (`reset`) when the raw part starts at another row or holds another
  number of rows up to `last_row`; the source's own types left out of its texts. A source that asks for all of it
  (`NeedReset`, started again) is told all of it on the next call, from the same `since`.
- *Tests*: tests/test_context_sources.py (a source process run as its host runs it: asked with what is new, a read
  of no conversation asks none, late answers stored and the source not waited for until in time, errors skipped and
  the mark kept, a source not running costs < 200 ms, a rebuilt raw part told whole, the poller's mark where the first
  ask starts; under a supervisor: started, its record 0600, handed its watches, its inserts checked, taken back by a
  host started again, three crashes turning it off).
- *Checked*: the Python suite OK (16 skipped); ag_tests 1,360 but one -- test_file_touches.WatchTest, FSEvents
  reporting nothing in this sandbox's folders, on origin/main's code too; the rehearsal (scratchpad
  step20/rehearse/out1.json, step20-utils' rehearse.py, origin/main 9869f518 -> this) all the same: the window's
  echo and new agent, the restart 1.1 s, the supervisor and the agent's process the same, echo and resize after, a new
  agent after, sessions, reach and the Sidebar's home the same, AgentAPI 6 both sides, the edit guard by its old path.
- *Live update*: `galaxia restart --agents --context --hooks --web` (no source to start yet); the supervisor kept; no
  page reload (the generated PROTOCOL constant alone changed in TypeScript; a 1.4 page runs on a 1.5 platform).

As built (step 20, its second part, phase 2: FILE ACTIVITY an app -- it records what agents' calls did to files, and is
`files_changed`; the hooks record none):

- *The library* (galaxia/utils/files/): `touches.py` -- ag's file_touches/check.py moved, its code unchanged but for its
  own ToolCall (built from the view's plain parts: `ToolCall.of`), Shape and Action, and `ags`, now rules.json's --
  and `record(touch)`, the `file_touched` event (its id "file_touched:<call>:<how>:<path>", as the hook's);
  `mentions.py`, the change notices' rules (ag's file poller's: the names a text holds, an existing file under the
  folder, not under a hidden folder, `__pycache__` or `node_modules`, no link, modified since, 500 at most, 5,000
  watched; `changes(root, names, since)` the poller's events, ids and properties -- `poller` "file_changes", `cwd`);
  `rules.json` + `rules.py`, the one list: left out always -- hidden folders, `__pycache__`, `node_modules`,
  ~/Library; left out unless a call says it writes the file -- Galaxia's home, ~/.claude, ~/.codex (and where
  CLAUDE_CONFIG_DIR and CODEX_HOME put them): the user's choice 2; marked -- the temporary folders. watch.py reads it.
- *apps/file_activity/* (first party, no panel; [context_source]: outputs environment_update and file_touched,
  `texts`, watches model_call, reply_part, reply_end, tool_call, tool_output, file_touched; default "on"; Python on the
  SDK and the library alone -- tests/test_layers.py: a shipped app reaches Galaxia only so). `activity.py` is the
  hook's Files, fed by the host instead of the hook server: an answer's end (`reply_end`; its calls from its
  `reply_part`s) looks at the files its calls name, the next call's results (`tool_output`) are checked SETTLE (0.3 s)
  after they were stored against the window from when the answer began (`began`, the hook's `answer_started`, now on
  `reply_end`), the folders watched from each agent's first event on; one check at a time, in the order the results
  were stored; each call's results arrived before that agent's next answer is taken (a batch may hold both); results
  whose answer's end it did not see looked back for in the log (`events.query` by agent before a row) -- its end, or,
  never stored (a hook restarted before it stored it), its pieces -- else waited for 10 s; a call that has records (the hook's, during the switch) not recorded
  again -- in its first 180 s what it found is held 2 s for them. `changed.py` is files_changed: each conversation's
  names kept, in the order first named, from what is new in it (`texts`), every one looked at again each call (a file
  named before it existed, watched once it does); told what is new of a conversation it knows nothing of (started
  again), it asks for all of it (`NeedReset`).
- *The hooks* (claude, codex, agy) and ProxyHook record no files: ag's file_touches/ gone (its `before_end` and the
  results' check with it); migrate.py's old `_touches` made by the library's `record`. `reply_end` carries `began`.
- *The host*: `events.query` with `agent` and `before` (one agent's newest rows before a row: the look-back); a
  source's catch-up bounded by time -- 600 s back from its mark after a restart, 120 s back on its first run (what came
  just before it: results of calls the processes it takes over from may not have finished with) -- the row found by
  a binary search on row ids (a few lookups, whatever the log's size); a group's sources on where its gatherer.toml
  lists pollers (it ran the file poller), or it has none yet; off where it lists none or says nothing -- all eight
  live groups list file_changes. The view's parts mark a provider's own tool (`server`), which no file check reads.
- *Tests*: tests/test_utils_files.py (ag_tests/test_file_touches.py's library tests, moved; rules.json), tests/
  test_file_activity.py (the app on events as the feed hands them: Claude Code and codex sessions on real files, code
  mode, a call run as it streamed, results before their end, a look-back, two calls in one batch, a call recorded
  already, the user's choice 2; files_changed against ag's file poller call by call: the same events).
- *Checked*: the Python suite (1,939: all but two tests listing the shipped apps and the supervisor's processes,
  which now name File activity -- updated); ag_tests 1,330 OK; FSEvents is silent inside the shell's sandbox, so the
  watcher's tests, the replays and the rehearsals ran outside it. *The app's inputs equal the hook's*: every call and
  result recorded in the live copy (134,575: Claude Code, codex, agy), read as the hook read the request (the harness's
  `read` of its items) and as the app reads the stored event (the view's parts), the same, field by field. *Credit,
  old vs new* (scratchpad step20/replay/: a stand-in Claude Code launched by the platform in a terminal, its calls
  through the real hook server to a scripted upstream, each tool run on real files as soon as it streamed in; the
  same sessions on origin/main and on this): 2 synthetic sessions (Read, Edit, sed -i, a Write, a python script's
  unnamed file, grep, git checkout, a temporary file) and 15 recorded Claude Code sessions of the live copy, replayed
  call by call (157 calls: their Read, Write, Edit, Grep and safe Bash, each file made with what the session first
  saw of it) -- every record the same (call, file, how, named, checked, detail), every notice on the same turn. A run
  on a loaded machine showed what a follower too far behind costs: a batch holding two answers' results checked the
  later answer's alone, the earlier calls' changes credited to the next call -- fixed (each call's results arrive
  before the next answer is taken; checks in order) -- and when the follower is a whole answer behind, the earlier
  check sees the later call's change too (the hook, checking 0.3 s after each call, never was).
- *Live update*: `galaxia restart --agents --context --hooks --web` (one command), the supervisor kept. The new agent
  service starts the app (source-file_activity, the supervisor's), then the context server's workers ask it, then the
  hook servers come back recording no files. Rehearsed (scratchpad step20/rehearse/rehearse2.py: step20-utils', and a
  stand-in Claude Code agent calling every 1.6 s through the pull, the window and the restart, 70 answers, 108 calls):
  every call recorded once -- by the old hook before, by the app after, those in between by whichever saw them (the
  app's first run catches up 120 s, its look-back finds the answers whose end it missed) -- none lost, none twice;
  every change of a named file told once on the next call (70 of 70 steps, ids distinct): the source's first ask of a
  conversation starts from the poller's last mark, the poller and the source make the same events. Earlier runs found
  the gaps the code now closes: a first run caught up from now lost a call in the window (its results stored before
  the app followed: it starts 120 s back), and a call whose answer's end the old hook never stored, restarted
  meanwhile, was checked for its reads alone (its pieces are the answer now). The final code: two runs, 108 of 108
  calls recorded once, every call's change credited, notices 70 of 70; the window's echo and new agent, the restart
  1.2 s, the supervisor and the agent's process the same, sessions, reach and the Sidebar's home the same, AgentAPI 6.

As built (step 20, its second part, phase 3: pollers removed, nothing about files in the agent layer, the forwarder gone):

- *Pollers removed*: ag's Poller interface (ag_interface/poller.py), its file poller (ag/ag_pollers/), the manager's
  polling (`poll`, `add_poller`, `set_pollers`, its marks' locks: a read asks its context sources alone), the server's
  `pollers` (`with_sources`), the home's building of pollers (`poller_class`, `build_poller`, `gatherer_pollers`,
  `app_pollers` and the entry point `ag.pollers`: pyproject.toml's, finding.py's `ag_pollers`). What stays until step
  21's settings move, as data: config.toml's [pollers] (a catalog of names, file_changes; `default`, what a new group
  lists) and a group's `pollers` in gatherer.toml -- which say whether the group has the first party sources on by
  default (found.py's `on_in`) -- so `ag --poller`, `ag home new`, the Settings app's checkboxes and config.defaults
  keep working, with no class loaded; the manifest's [[pollers]] read and run by nothing, so a 1.x manifest stays
  valid. tests/file_poller_before.py keeps ag's file poller as it was, the reference files_changed is checked against.
- *Nothing about files in the agent layer*: what a call's words say of files is the library's -- galaxia/utils/files/
  readings.py (`call_reading`, `result_reading`, `says_writes`, `temporary`, `ags`, `git_tree`, TOUCH_ID: view/
  calls.py's file half, moved, a script's split by its harness's rules handed in) and who.py (who changed which
  files lately: view/files.py's rules, moved) -- the view reads the app's records and the calls' parts, hands them to
  the library, and puts each call's line (`label`) back in. `ags` (Chat leaves a change there out unless the call
  says it writes it) is rules.json's: Galaxia's home -- the store's, all of it, not ag's alone -- ~/.claude, ~/.codex.
  tests/test_layers.py's AgentFilesTest: the agent layer (ag/, galaxia/agents/) imports of galaxia.utils.files only
  readings and who in its view and shell in its view and harnesses (a call's line and kind; codex's scripts); no
  class is a Poller, no function builds one; `file_touched` is named only where records are read (the view, the
  store's list, ag's records' list) -- ag's copy of an older gatherer's `_touches` (migrate.py) the one exception,
  which step 21's home move folds away. The git cache (store/git_found.py) stays the view's: a cache of what it read.
- *The forwarder* ag/ag_harness/store/processes.py deleted, and its FORWARDERS entry (the live platform ran the first
  part's restart).
- *A source updated*: taken back as it runs -- an update of the app's code applies when its process starts again
  (the supervisor's restart of `source-<app>`, or a crash). Restarting it on an update was tried (a fingerprint of
  its code in its record; the rows of the last 30 s handed again) and left out: rehearsed through phase 3's update,
  the calls in flight came out as "changed nothing" (the new process has no watcher history of them) and one notice
  was lost (69 of 70: its baseline is the files as they are on starting). Restarting a source well needs a hand-over:
  pending checks finished at `stopping`, Changed's baseline kept in its data folder -- step 21.
- *An agent's first call*: the watcher is made when the app starts; the host's feed no longer loses a wake that came
  while it read (it cleared the wake after its wait). A folder is watched once its events come from the log, not from
  the source's ask: watchdog starting a folder's FSEvents stream holds the GIL, 50 ms to 1.1 s (the first), which made
  the ask's answer late (ag's end-to-end notice tests failed with it). Still: FSEvents delivered a fresh
  watch's first change 1.5-3 s late on the loaded test machine (measure/wfirst.py), past SETTLE (0.3 s) -- in the old
  hook as here -- so a Bash call's change to a file it does not name, on an agent's first call, may go uncredited;
  later calls are not affected. Left as it was (same window as before).
- *ag's end-to-end notice tests* (test_server's, the codex hook's RealServerTest) run the app's source for their home
  (ag_tests/files_source.py): a file the conversation names changed between two calls, the next call told -- through
  the real server, its Asker and the source process.
- *Checked, old (origin/main) vs new, what readers see* -- on the live copy (3.7 GB, 182,981 file records): Chat's
  Files view as Chat's backend reads it (AgentAPI's `events` in each session's folder: every call's and result's
  `files`, every touch's `reading`), the 40 sessions with most records, 123,749 events: the same but 826 touches of
  files in ~/.claude (755 modified, 68 created, 3 deleted), whose `reading` now says `ags` -- the user's choice 2:
  Chat no longer shows them as the call's unless it says it writes the file (live, files in ~/.galaxia outside ag/
  too); `writers` -- the Files app's "changed lately", LaTeX's who-changed, `galaxia actors who`'s list -- for the 60
  folders with most changes and their parents, over the last 10 minutes, hour, day and week of the copy: 240 asks,
  69 with writers (29,256 entries), the same. *Notices on replayed sessions* (the replays above, on this tree: the
  source alone, no poller): every notice on the same turn as origin/main's poller gave it, every record the same.
- *Model-call latency* (the live copy's 20 busiest conversations, 5 calls each, the source process asked as a
  worker asks it): before, ag's poller in each read -- the whole raw part read and every name resolved -- median 13.2
  ms, p90 66, max 266 (a conversation's first, cold); after, a conversation's first call (told all of it) 43.5 / 107 /
  148, each next call (told what is new) 13.0 / 22.1 / 63.5; the source's own time from ask to answer 5.2 / 30.7 /
  104 ms; none late. On the replays, of 103 asks one took 246 ms (a conversation's first: nothing to tell, so nothing
  late).
- *Catch-up* (the live copy, the host's reads as `watched` hands them, a writer inserting every 20 ms meanwhile): where
  to start, 0.6 ms (a binary search on row ids); the last 10 minutes of the log, 196 rows, 0.16 s; the last hour,
  1,217 rows, 0.01 s; 200,000 rows (no longer read: the bound is 600 s), 6.5 s in 283 batches, the worst 274 ms; the
  writer's inserts median 1.53 ms alone, 1.63 ms during the reads (p90 2.8 -> 4.0, max 15 ms): no writer stalled
  (WAL readers, each batch a short read).
- *Checked*: the Python suite (but test_utils_files' WatchTest, FSEvents' timing on a loaded machine: it passes on a
  rerun, as on origin/main), ag_tests 1,283 OK; tests/test_layers.py's AgentFilesTest; Chat's browser specs and the
  LaTeX math spec in Chromium (6 passed); the Files app's and the LaTeX editor's own browser tests (their repositories
  at main, galaxia-fileedit v0.1.2) in Chromium against this tree: 6 and 17 passed -- the Files app's changes listed
  with their actors, the LaTeX editor's who-changed and Overleaf's -- no app repository changed (none calls an
  interface this changes: `docs.writers` answers as before).
- *Live update*: `galaxia restart --agents --context --hooks --web`, the supervisor kept, no page reload. Between the
  pull and the restart the old context workers keep the file pollers they built (a new one would not load: the
  source, running since phase 2, tells the same changes); pyproject.toml lost the `ag.pollers` entry point, so
  `update-platform.sh` installs Galaxia again. config.toml's [pollers.available.file_changes] class is no longer
  loaded (nothing to edit).

#### Step 19b: the agent layer restructured, the plan

Decided by the user on 2026-11-29. **The principle:** the agent layer has nothing designed for apps. It runs agents
and builds what each model sees; everything outside learns about agents from ONE place in it, its view; anything
that helps apps beyond that is an app's own, a library, or a service of the platform. This step supersedes the
one-repo plan's 3.4 and 3.7 where they differ: there is no `agents/files/` and no `agents/history/`.

##### Today (measured at 6127712c)

- `agent_layer/` is about 20,000 lines in five parts -- `log` 5,100, `api` 5,000, `runtime` 4,200, `coordination`
  3,900, `state` 1,700 -- and each imports most of the others, both ways (`runtime <-> api`, `coordination <-> api`,
  `coordination <-> log`, `log <-> runtime`, `state <-> api`): no part can be changed or tested alone, and the inner
  parts import the boundary.
- No domain model: agents, groups and coordinators are dict rows (271 reads of `row["session_id"]`, `["gatherer"]`,
  `["role"]`, `["over"]`, ...); SQL in 22 files; `log/data.py` is 2,316 lines, `coordination.py` 1,535.
- A group's members are kept twice -- `sessions.gatherer`, and the log's `group` events, which context is built from
  -- and `sessions.role` holds both "coordinator" and an app's attachment (`{"app": ..., "key": ...}`).
- The list's folders live in the agent layer (below, "Folders out").

##### The structure after

```
galaxia/agents/
  model/         Agent, Group, Scope, Watch, AgentState, errors: typed records, no I/O
  store/         the agent layer's own tables (agents, scopes, watches), one owner each, typed in and out
  harnesses/<h>/ one class per harness (step 17)
  runtime/       launching, drivers (terminals the supervisor holds, headless), message queues
  state/         the reducer: events -> working, asking, idle, stopped
  coordination/  agents reaching one another: actors.py, reach.py, scopes.py, watches.py, groups.py, naming.py,
                 coordinator.md (today still `gatherer_agent.md`; renamed in step 20c)
  context/       what each model sees: the context server, the manager, policies, llm, tokenizers, the hook server,
                 the context sources' host, its own tables
  view/          THE AGENTS' VIEW: the one place information about agents leaves the agent layer
  api/           AgentAPI: the view's reads, and the operations on agents (start, send, type, stop, groups, scopes)
  service.py     the agent service: builds the parts and wires them, no module-level globals
```

**Rules** (`tests/test_layers.py`): `model` is imported by every part and imports none; `store` is reached only
through its typed calls; no cycles between `runtime`, `state`, `coordination` and `context`; the doing side never
imports `view`; nothing imports `api`; only `service.py` wires.

##### The view

| Module | Answers | From |
|---|---|---|
| `agents.py` | who exists -- every agent, those seen only in the log (started from a terminal) too -- with its group, name, harness, folder on disk, role; groups; coordinators' scopes | `store`, the log |
| `status.py` | each agent's state now: working, asking (and what), idle, stopped; its queued messages, background tasks, context size | `state` |
| `events.py` | an agent's events: a page from a cursor, by type or range of rows, bodies cut to previews and fetched whole on demand, the feed; those taken back (marked); its model calls | core's log queries, the read log |
| `parts.py` | each event read into plain parts (text, a tool call and its kind, a result) through its harness class -- the only place a harness's format is read for anyone outside | `harnesses` |
| `calls.py` | each tool call's one-line label, its kind of work, the files it touched | `harnesses`; `file_activity`'s records by call id |
| `files.py` | across agents: who changed which files lately | `file_activity`'s records |
| `terminal.py` | an agent's terminal output after a sequence number | the supervisor's rings, through `runtime` |
| `home.py` | the home's agents at once, with status and groups: one snapshot, no page fields | the above |

- The view only reads; it changes nothing.
- AgentAPI's reads are exactly the view's functions. The platform -- and through it every app -- learns about agents
  only there; so do `galaxia actors list | show | who`.
- General facts only: turns and bubbles, the History view's layout, avatars and folders are apps' and the
  platform's. AgentAPI keeps `events`, `event_body`, `watch_events` (answered by the view), so Chat reads as it does.

##### Coordination: how agents reach one another

Agents learn of one another two ways. **Shared context** -- the context manager puts the group's other sessions into
each agent's context (their history, the requests made in parallel, file-change notices) -- is `context/`'s.
**Coordination** is the active way, `galaxia actors` in an agent's shell:

- `list`, `show`, `who`, the coordinators over you: reads, from the view.
- `send <id>` (and `send coordinator --with <ids>`, to the nearest scope over them all), `new` (an agent started with
  a first message: in your group, like another, or an app's agent), `when <id>` / `watches` / `unwatch`: actions,
  `coordination/`'s, which hands delivery to `runtime` -- typed in when the agent is idle, else kept in the
  runtime's queue (recorded as `chat_sent`) until its turn ends -- in an envelope saying who it is from and how to answer.
- Reach, as today: an agent reaches its group's actors and the coordinators over it; a coordinator the agents its
  scope covers and the coordinators under it.
- Apps message agents through the app protocol (`agents.send`, behind their capabilities), not coordination; the
  same runtime types them in.

##### Records

- One record of a group's members: the log's `group` events (what context is built from); `sessions.gatherer` read
  from them, not kept beside them.
- `sessions.role` split in two: a role (coordinator or none) and an app attachment (app, instance).
- Typed `Agent`, `Group`, `Scope`, `Watch` passed between the parts, not rows.

##### Folders out


Decided by the user on 2026-11-29. The agent layer keeps what agents need and nothing more: which agents share
context (groups), and whom a coordinator agent coordinates (scopes). The folders of the list are how the user sees and
organises agents: the platform's own, with no tie to the agent layer.

###### Folders today

- `agents.db` holds the list's tree: `folders` and `filed` (folders in a group, and the actors in them),
  `gatherer_folders` and `gatherers_filed` (folders above groups), `folders_in_home`, and `sessions.over` (the node a
  coordinator agent is over). (Found as phase 4 began: in a home merged into its one database -- the live home -- the
  folders in groups are the log's records instead: `folder` and `filed`, and the `folder` field of each actor's
  `group` record; `folders` and `filed` there a copy made once, no longer read. agents.db holds only the folders above
  groups and `sessions.over` then.)
- AgentAPI has ten calls about folders (`make_folder`, `move_folder`, `rename_folder`, `close_folder`,
  `reopen_folder`, `delete_folder`, `place_group`, `places`, `folders_in_groups`, `folders_of_groups`), and
  `merge_groups` / `split_group` take folder arguments.
- `ag actors folders | folder | move | save` are answered by agent_layer/coordination.
- A coordinator agent is over a NODE of the list -- a folder in a group, a group, a folder of groups, or everything --
  one a node, the first made. It reaches the actors under its node, across groups, and the coordinator agents under
  it. An actor reaches its group's actors and the coordinator agents over it, the nearest first; `ag actors send
  coordinator --with X` goes to the coordinator of the nearest node over them all; when two disagree, the one over
  the wider node is followed.

###### Groups and scopes

1. **Groups (context), as today.** Each agent is in one group; its context is its group's; an agent on its own is a
   group of one. `make_group`, `rename_group`, `split_group(group, agents)` (agents into a new group),
   `merge_groups(source, into)` (all of a group's agents, its log joined to the other's) -- with no folder arguments.
2. **Scopes (coordination).** A coordinator agent has one scope, a set:

   ```
   Scope = { all: bool,           # every agent of the home, now and later
             groups: [group ids], # every agent of these groups, now and later
             agents: [agent ids], # these agents
             label: "<the platform's name for it, shown to agents>" }
   ```

   - An agent is COVERED by a scope if `all`, or its group is in `groups`, or it is in `agents`. Both groups and
     single agents are kept so that what happens today stays the same (the user's decision): a node above groups is a
     set of groups, a folder in a group a set of agents, everything `all`.
   - Order is by inclusion, not by a tree: the scopes covering an agent, smallest first, are "the coordinator agents
     over you, the nearest first"; `send coordinator --with X` goes to the smallest scope covering the asker and X;
     "the wider one is followed" is the larger scope. The platform's scopes come from a tree, so they nest; two equal
     ones are ordered by their coordinators' age, the older nearer (as "one a node, the first made" today).
   - Reach, as today: a coordinator agent reaches the agents its scope covers and the coordinator agents whose
     scopes its own includes; an actor reaches its group's actors and the coordinator agents whose scopes cover it.
   - Calls: `set_scope(coordinator, scope)` (the whole scope, replaced: a repeat is harmless), `scopes()`,
     `covering(agent)` (nearest first, with each one's label: what `ag actors` shows).
3. **Watches** stay (coordination), reaching as `ag actors` reaches today.

###### Folders: the platform after

- **Folders are the platform's,** in its own database (`galaxia.db`): the tree above and in groups, which agent is
  filed where, and which coordinator agent is over which folder.
- **The Sidebar does not change:** the system tier's `organize` calls keep their shape, answered by the platform
  itself instead of passed to AgentAPI. `ag actors folders | folder | move | save` are answered by the platform too.
- **Scopes follow the folders:** after any change to what a folder holds (filing, a move, a folder deleted, a group
  put in one, a merge or split), the platform works out the scopes of the coordinator agents over that folder and
  those above it and sets them (`set_scope`); at its start, it sets them all, so they never drift.
- **Agent operations stay AgentAPI's:** a folder closed is its agents stopped through AgentAPI (and its coordinator
  agent's); a coordinator started on a folder is `start` with its role, then `set_scope`; an actor dragged onto a
  folder of another group is a move between groups (`split_group`).
- **One join:** the home view is given its folders by the platform, in the one path the page and the apps both read
  (as avatars are).
- What agents are told keeps its words, with "scope" where it says "folder", and the platform's label as each
  coordinator's name.

###### Data, tests

- No migration code: step 21's one-time home move carries the folder tables from `agents.db` to `galaxia.db`, and
  `sessions.over` into the platform's record of which coordinator agent is over which folder. The platform sets
  every scope at its first start.
- Tests, black-box through the Sidebar and `ag actors`: the nearest coordinator, `--with`, the wider one; scopes
  following moves, merges and splits; a folder closed ending its agents; reach unchanged on today's cases (a folder
  in a group, a group, a folder of groups, everything). `tests/test_layers.py`: the agent layer names no folder.

##### What moves out of the agent layer

| Today | To |
|---|---|
| `log/history.py`, the History view's data laid out to look through and pick from | Chat's backend |
| `coordination/folders.py`, `gatherer_folders.py`, `placement.py`, the list's drag rules, `galaxia actors folders \| folder \| move \| save` | the platform |
| today's home snapshot's page fields | the platform, on `view/home.py` |
| `log/files.py`, the file half of `log/readings.py`, `log/git_found.py`, ag's `file_touches/` and `file_changes` poller | `apps/file_activity/` on `galaxia/utils/files/` (step 20) |
| `log/writer.py`, `log/tail.py` | core's log service (step 19) |
| `log/data.py`, `log/home_index.py`, `log/events.py`, `log/work.py` | split: `store`, `state`, `view` |

##### Order of work

Each phase lands green, with no change anyone sees:
1. Types out of `api` into `model` (most cycles broken).
2. `store`: one owner per table, typed records; `role` split; one record of a group's members.
3. `view/`, and AgentAPI's reads through it; `history.py` to Chat's backend.
4. Folders out, scopes in (the platform's side and `set_scope`). Done (below, as built).
5. `log/data.py` split and gone; `coordination/` split by direction. Done (below, as built).
6. `service.py`'s wiring; the layering test strict. Done (below, as built).

Checked black-box: AgentAPI against its data description; Chat's replay tests (identical views); the browser tests;
the Sidebar's and `galaxia actors`' tests; measured, no slower: the home read, Chat's first open and its updates, an
agent's start.

##### TODO: what is not enforced (kept as it is for now, the user's decision)

- **Who asks is not proven.** `ag actors` takes the asker from the session variable in its environment (or `--as`),
  so a process can name another actor -- a coordinator agent included -- and act with its reach.
- **Reach is checked in `ag actors` alone.** The platform's routes behind it answer any process on this machine, and
  an agent runs as the user: it can run `galaxia` and `ag` itself, stop processes, and change any file the user can.
- **A scope bounds whom a coordinator lists and messages (`send`, `when`), not everything it does.** Checked in phase
  4: `ag actors new` starts an actor in the coordinator agent's own group -- one above groups, in a group its scope
  covers whole -- and `--folder` names a folder under its node; but `ag actors move <id>... --group <g>` and `ag
  actors folder move <path> ... --group <g>` move the actors it reaches, and a folder under its node, into any other
  group of the home (only when the user asks, its instructions say), and `ag groups` changes any group by name, as
  any process can. Anything else a coordinator does that its scope does not bound: still to check.
- **Who calls an app is not proven either.** The tool gateway takes the caller from the address it gave the agent at
  launch (`/mcp/<its id>`), and access (`access.py`: same task, a group-wide app, the group's coordinator) is checked
  for that id: a process that knows another agent's id -- a coordinator's included -- can call as it.
  *To do later (the user, 2026-12-01)*: prove who is calling, at the tool gateway and for `galaxia actors` alike --
  a secret per agent, made at its start, given to it at launch (the MCP server's header, an environment variable for
  the command) and checked at every call; or the kernel's word on which process opened the connection
  (`galaxia/utils/processes`), matched to the agent's process tree. To weigh: what each costs per call, what it proves
  against (another agent, mistaken or misled, naming an id; not a program running as the user, which can read what the
  user's processes hold), and headless agents and agents' child processes.

As built (step 19b, phases 1-2: the model and the store):

- *The model* (`galaxia/agents/model/`, the standard library alone; tests/test_layers.py: it imports nothing else):
  AgentAPI's types, errors, roles, contributions and the application's side moved out of `api` with `git mv`
  (types.py, errors.py, roles.py, contributions.py, application.py), and records.py, new: `Agent`, `Attachment`,
  `Watch`. The runtime, state and coordination import them there, so no part imports `api` any more (the cycles
  runtime <-> api, state <-> api, coordination <-> api gone); `agent_layer.api` names them for the application, which
  imports nothing else of galaxia's agents; calls.py is generated against the model; ACTOR_VAR and PLATFORM_VAR are
  the model's.
- *The store* (`galaxia/agents/store/`): home_kit moved there whole (db.py, home.py, own.py; its ptys.py the runtime's)
  and the agent layer's own tables each with one owner, typed in and out: agents.py (the `sessions` table: add, get,
  every, change, attach, set_over, left_running, discard -- the SQL of sessions.py, registry.py, runner.py, groups.py
  and coordination.py on it, gone from them), watches.py (coordination's watches), merged.py (runtime/merges.py). The
  runtime keeps `Agent` records (the registry, the runner, launch, the drivers, the facts); its answers to the rest of
  the agent layer -- the registry's `list`, `sessions.stored()` -- and AgentAPI's session rows and the contributions'
  `launch` are `Agent.session()`, the row as before, until phases 3 and 5 type their readers too.
- *A role and an attachment*: the agents table's `role` is the agent layer's own (coordinator, or none), and the app's
  instance an agent is attached to is `app` and `app_instance`, new columns, taken out of the roles that held them
  once as the columns are added (`_split`, the store's schema upgrade of its own table; the old form {"<name>": key}
  taken as {"app": name, "key": key}). AgentAPI says the two as one `role`, as before (roles.py's `parse`,
  `Agent.session()`), so the application and the page are unchanged; one kept in the old form is said in the new one.
- *A group's members, one record*: the log's `group` records (store/groups.py, read through one connection kept open,
  asked again only once `PRAGMA data_version` says another connection committed). An agent's group is its channel's
  latest record; the row's `gatherer` is the group it was started in (`Agent.started_in`), never moved by a move
  (the table's `on_move` leaves it), renamed by a merge. placement.py reads its groups there; a move reads an app's own
  agents before ag's records of it.
- *Live update*: `galaxia restart --agents --context --hooks --web`, the supervisor unchanged; AgentAPI's protocol
  stays 4. The new agent service adds the two columns and splits the roles as it first opens agents.db (one-way: the
  old code would read an app's agent's attachment as no role). home_kit/ is gone from the tree (a `__pycache__` left in
  it by a pull is harmless: no module imports it). agent_layer/runtime/edit_guard.py stays where it is: running Claude
  Code agents attached to an app run it by its path (their --settings), before every edit.
- *Measured* (scratchpad step19b/measure/: measure_store.py, step 19's measure18/19.py and measure_view.py; before
  origin/main aa5597ac, after phases 1-2; two rounds each, alternating, an M-series Mac shared with other test runs):
  on a copy of the live home (agents.db of 538 agents, the 3.6 GB log) an agent's row as the runtime reads it for each
  command 0.10-0.11 -> 0.11-0.13 ms (the store's, its group from the log's records; 0.55 ms before those were read
  through one kept connection), every agent read (what the registry's list and the home read start from) 1.5-1.6 ->
  2.4-2.6 ms, the home read whole (in-process, warm) 3.4-3.7 -> 3.4-4.3 s (noise: the same code but the start); under
  the supervisor with the stub, an agent's start to a usable pane 9.4-9.5 -> 9.2-10.3 ms, the first model call to its
  upstream 97-127 -> 93-97 ms (hook and context 9.2-9.3 -> 9.0-9.5), an event stored to its stream woken 36.6 ->
  36.5-36.8 ms; on the copy, Chat's first open of its longest session (111,800 events) 78-82 -> 90-114 ms (a
  process's first read; under load, 536-699 -> 579-932 ms both), warm 68-103 -> 72-134 ms, each page after 17-43 ->
  17-32 ms, the biggest body whole 1.6-2.1 -> 1.8-2.0 ms, an update told and read 1.2-3.8 -> 1.7-3.9 ms -- the events'
  code unchanged by these phases.

As built (step 19b, phase 3 begun: the view):

- *The agent layer is galaxia/agents/ whole*: its parts moved there with `git mv` in a commit of renames alone --
  api, runtime, state, coordination, log (what is left of it) -- every import and path made `galaxia.agents.*`'s. The
  application imports `galaxia.agents.api` (AgentAPI) and `galaxia.core` alone (tests/test_layers.py). agent_layer/
  holds one script, runtime/edit_guard.py: the Claude Code agents launched before this run it by that path before
  every edit (their --settings name it), and a path that ran nothing would refuse every edit (Python's exit 2 is a
  hook's refusal); it runs the guard where it is now, galaxia/agents/runtime/edit_guard.py. Delete it once no agent
  launched before 19b runs (step 21 at the latest).
- *The view* (`galaxia/agents/view/`): agents.py (the sessions, the groups, what an agent can run on), status.py (the
  reducer's state, the feed of changes, an agent's now), events.py (log/events.py's pages and bodies, and AgentAPI's
  reads of events: apps' records, the rows picked whole, the model calls of the read log), parts.py (one event in
  parts), calls.py (log/readings.py: a call's label, its kind, its files) with work.py, files.py (log/files.py: who
  changed which files lately), terminal.py (output after a byte), home.py (the home's agents at once) with
  home_index.py (log/home_index.py). It only reads and keeps none of the parts it reads: each function is given them
  (the registry, the follower). Every AgentAPI read is one call of a view function, but the History view's layout
  (`outline`, `search`, `history_text`), still its own until it moves to Chat's backend, and the folders' (phase 4).
  A name typed into a terminal once the home's read shows its turn over is the api's, apart from the read.
- *Live update*: the same one command, `galaxia restart --agents --context --hooks --web`, the supervisor unchanged
  (its specs name galaxia.agents.service and galaxia.agents.context.server, which did not move); AgentAPI's protocol
  stays 4. A pull leaves agent_layer/'s and home_kit/'s `__pycache__` folders behind: harmless, nothing imports them.
  Rehearsed (step19b/rehearse/out3a.json): the supervisor and the agent's process the same, its terminal echoing, the
  edit guard run by its old path refusing as the platform said.
- *Measured* against phases 1-2 (two quieter rounds, the same harness as above): an agent's row 0.13-0.15 -> 0.12-0.13
  ms, every agent 2.7-2.9 -> 2.5-2.6 ms, the home read warm 4.6-6.6 -> 4.9-5.8 s; an agent's start to a usable pane
  9.8-10.3 -> 9.2-10.1 ms, the first model call to its upstream 97-127 -> 99-100 ms, an event stored to its stream
  woken 35.4-35.6 -> 34.5-36.4 ms; Chat's first open of the longest session warm 71-78 -> 73-83 ms, each page after
  17-19 -> 19-22 ms, the biggest body whole 1.7-3.0 -> 1.9-2.3 ms, an update told and read 1.3-2.2 -> 1.7-2.9 ms (a
  process's first read, cold, 86-602 -> 354-414 ms: the disk's cache) -- the reads' code the same, called through
  the view.

As built (step 19b, phase 3b: the History view's layout to Chat's backend):

- *General reads in the view*: `view/group.py`, a group's events across its agents -- `events` (light, after a row:
  each one's row, agent, type, tokens, time and a preview of its words, a user message's as ag cleaned it, a tool
  call's line), `find` (the events whose words hold a query, each with its words around the first match: `around`
  characters either side, and whether they go on past it), `rows`, `stored` and `picked` (the rows a request picks: as
  stored; or whole, in parts, with each agent's working directory and the rows of all its user messages) -- and
  `view/tasks.py`, what ag's context made of the history: each agent's tasks, and its latest build with the user
  messages since. Their SQL is history.py's, moved. AgentAPI's `group_events`, `tasks`, `find`, `picked_events` (each
  one call of the view's), and the system tier's `agents.group_events`, `agents.tasks`, `agents.find`,
  `agents.picked_events`, `agents.stored_events` and `agents.event_parts` (history.event's, renamed: one event in
  parts is a general read).
- *Chat's backend* (`apps/chat/backend/src/history/`): `history.ts` makes the outline (`group_events` and `tasks`,
  asked at once), a search's snippets, the export (the Markdown transcript whole, or `stored_events` as JSON) and what
  the model is given (the transcript clipped, tightly past PROMPT_CHARS, refused past it again; `request` before it)
  -- the job as Chat's panel is given it, with what it is made of (rows, messages, turns, channels, dirs, tokens);
  `render.ts` the Markdown transcript (history.py's render, `_part`, `_cut`, `_fenced`, `_input`, CLIP, TIGHT);
  `py.ts` text as Python wrote it -- lengths and slices by code points, Python's whitespace, `{:,}`, f-strings,
  json.dumps(ensure_ascii=False, indent=1) -- so each is what it was, character for character. Its routes: GET
  `history/outline`, `history/search`, POST `history/export`, `history/complete`, which Chat's panel asks
  (`galaxia.request`) for what it asked the system tier's history.outline, search, export and complete; its tests
  (`src/history.test.ts`), and `driver.ts`, which tests/chat_history.py drives to hold it to a database through the
  agent layer's reads as the platform answers them (tests/test_platform_history.py).
- *AgentAPI* loses `outline`, `search` and `history_text`; `complete(group, prompt, instruction, purpose, agent)` takes
  the prompt Chat's backend made and the agent it is put to too (one agent's rows), and a job says {id, group, purpose,
  agent, prompt_tokens, running, model, output, error, finished}. `build`, `job` and `stop_job` stay:
  `context/builds.py` and `runtime/jobs.py`, history.py's, moved. `galaxia/agents/log/history.py` is gone. The
  platform's own routes `/api/outline`, `/api/search` and `/api/history/export` are gone with it (no page has read
  them since Chat became an app), and models.py's `Outline` and `Search` (Chat's panel types its backend's answers
  itself); `/api/event` and `/api/history/build` stay, answered by `event_parts` and `build`. The e2e helpers name the
  backend's routes as the calls they were (frontend/compositor/e2e/test.ts), so the specs answer them as before.
- *Protocols*: AgentAPI's 4 -> 5. The app protocol stays 1.4: only the system tier changed, which the interface
  versions with Galaxia itself, free to change in any commit and never in the public schema (README.md, "The
  definition"). Generated again from the definition: the kit's (definition.gen.ts, galaxia-system.d.ts), the Node
  SDK's (calls.gen.ts), galaxia_app's system.py, and of models.py, Chat's and the Sidebar's types.gen.ts.
- *The same as before*, old (origin/main's history.py, in-process) against new (Chat's backend in Node, of the view's
  reads through the system tier's answers), every outline page, search, export and prompt compared exactly
  (scratchpad 19b-3b/identity/): on tests/web_home.py's home (91 cases; 172 with it merged into one database with a
  second group), on the recorded runs (tests/chat_runs, tests/esc_runs: 343), and on a copy of the live home (VACUUM
  INTO; 785,161 events, 523 agents: 2,581 cases -- every page of the outline of the 30 longest sessions and 40 others
  and the first pages of every group's, 1,379 searches, 555 exports, 492 prompts for summary, memory and skill and 72
  picks refused as too long or not picked): none differs.
- *Measured* (scratchpad 19b-3b/measure/: measure_history.mjs; origin/main, then this; one round each on the copy of
  the live home, `galaxia start` under the supervisor, in Chrome from a page on Chat's origin as its panel asks):
  the History view's first open (the outline from row 0, a page after another as data.ts loads them), median of five
  warm ones, of the longest session (9,571 events listed, two pages) 476 -> 440 ms, of one of 2,124 events 93 -> 80
  ms, of one of 2,672 events 85 -> 89 ms; a search of "the" (2,000 hits) 173 -> 157, 38 -> 36, 34 -> 40 ms, of
  "parser" (25, 12, 5 hits) 102 -> 107, 12.3 -> 12.9, 8.4 -> 10.0 ms. What the hop through Chat's backend costs, on
  one platform: its history/search 1.3-1.8 ms more than the system tier's agents.find over the panel's connection
  (40.1 against 38.3, 9.4 against 7.9; 12.3 both), a request of its own (`records`) 0.7-0.8 ms; in-process the view's
  find is quicker than history.py's search (20.9 against 25.0 ms: no snippets made), its outline the same (60 against
  58 ms). The differences beyond that hop are a run's noise on a machine shared with other test runs.
- *Live update*: `galaxia restart --agents --context --hooks --web` -- the agent service and the platform together, as
  AgentAPI's protocol moves (its hello refuses one side's 4 to the other's 5) -- the supervisor unchanged; then the page
  reloaded (the browser's tab, the desktop app's window): a restart reloads no page, and a Chat panel loaded before it
  asks the system tier's history.outline, which the platform no longer serves, so its History says "Not loaded" until
  then. Rehearsed (scratchpad 19b-3b/rehearse/out3b.json): origin/main started on a scratch home, an agent in a
  terminal, the tree replaced in place and the one restart run (1.0 s): the supervisor and the agent's process the
  same, its terminal echoing, the sessions as before, AgentAPI 4 -> 5 on both sides, the History view's outline (103
  events) and a search (48 hits) the same through Chat's backend after as through the system tier before, and the
  system tier's history.outline and history.search refused (not_found) to a panel not reloaded.

As built (step 19b, phase 4: folders out, scopes in):

- *The agent layer keeps no folder*: groups (who shares context) and scopes (whom a coordinator agent coordinates).
  `model.Scope` {all, groups, agents, label} and `model.Covering` {coordinator, scope}; `store/scopes.py` (table
  `scopes`: agent, every, groups and agents as JSON, label, at); `coordination/scopes.py`, the order -- a scope COVERS
  an agent if `all` (an agent of a home group: not one on its own), its group is in `groups`, or it is in `agents`;
  one INCLUDES another if `all`, or each of the other's groups is in its groups and each of its agents is in its agents
  or in a group of its groups (an empty scope includes and is included by none); nearest first = strictly inside, or
  equal and the older coordinator. A coordinator agent in a group with no scope set covers its group (its label the
  group's), as a coordinator over its group did; one on its own (`self:<id>`) covers no one until one is set.
- *Reach as it was* (coordination.py's `_reach`): an actor -- its group's actors, and the coordinator agents whose
  scopes cover it, nearest first; a coordinator agent in a group -- the agents of its group its scope covers (not
  those of a group placed in one of its folders: today's asymmetry, kept), the coordinator agents whose scopes its own
  includes (under) and those whose scopes include it (over); one on its own -- the agents of the groups its scope
  covers whole, and its own agents. `send coordinator --with X` goes to the nearest scope covering the asker and all
  of X; when two coordinators disagree, the wider is followed. A coordinator agent's role record carries what it reads
  (`reads`: the groups its scope covers whole, for one on its own) instead of the node it was over; its instructions
  (`gatherer_agent.md`) say "scope" where they said "folder", and its scope's label is its name to agents.
- *AgentAPI* (protocol 5 -> 6): `set_scope(coordinator, scope)` (the whole scope, replaced; a repeat changes
  nothing), `scopes()`, `covering(agent)`; gone: `tree`, `tree_text`, `make_folder`, `rename_folder`, `move_folder`,
  `close_folder`, `reopen_folder`, `delete_folder`, `file`, `folders_in_groups`, `folders_of_groups`, `place_group`,
  `places`, `groups_op`; `merge_groups(source, into)` and `split_group(group, agents, into, settings)` take no folder;
  `StartSpec.over` gone (a coordinator starts with its group, or `alone`); `actors_op` no longer answers `save`,
  `unsave`, `folders`, `folder`, `move`, `alone`, and answers `reach` and `find` (whom an asker reaches, an actor
  found by its words: the platform's, for the ops it answers itself).
- *The platform's folders* (`application_layer/server/folders/`): `tree.py` (the nodes -- all, groups:<id>,
  group:<name>, folder:<id> -- and a node's scope: `Tree.scope`), `in_groups.py` and `of_groups.py` (the folders in
  and above groups), `groups.py` (moves, merges, splits, placing a group in a folder, with the folders' part of each:
  filing, carrying a folder with its actors, a merged group's new folder), `coordinators.py` (a coordinator agent
  started over a node: AgentAPI's `start`, then the node kept and its scope set; `follow`: every coordinator agent's
  scope worked out from the tree and set where it differs -- one over a node gone stopped, once -- after every change
  and, on a thread of its own, at each start), `calls.py` (the Sidebar's organize calls: `group_change`,
  `folder_change`, `groups_folder_change`, the shapes they always had), `actors.py` (`galaxia actors folders | folder
  | move | save | unsave | alone`, and `new --folder`; the rest passed to AgentAPI's `actors_op`, `list` and `show`
  given their folders), `manage.py` (`ag groups`), `home.py` (the one join: the home's `folders`,
  `gatherer_folders`, `places` and each coordinator's `over`, in views/home.py's `assembled`). Each change is made
  whole (`folders.changing`: the home read again if one ran across it), the scopes followed inside it, every page's
  list rung once it is over -- never after a refusal (a FolderError, the system tier's 403 as AgentAPI's refusal
  was). A folder closed stops its agents through AgentAPI (`stop`, a never-started one `discard`).
- *The one adapter* (`folders/kept.py`, tests/test_layers.py's one exception; deleted at step 21): the folders stay
  where they are -- in a merged home the log's `folder` and `filed` records and the `folder` field of `group`
  records (read through core's query library, written through core's log service); agent.db's `gatherer_folders`
  and `gatherers_filed` (and, in a home with a database per group, `folders` and `filed`), and `sessions.over`,
  through its own connection, a column of the agent layer's table that the agent layer neither reads nor writes.
  **Step 21 moves** into galaxia.db: `folders`, `filed`, `gatherer_folders`, `gatherers_filed` as they are; the
  `folder`/`filed` records and the `group` records' `folder` field as rows of `folders` and `filed` (each item's
  latest); `sessions.over` as the platform's record of which coordinator agent is over which folder; then kept.py
  goes, and agents.db's `over` column with it. No migration code now: the platform sets every scope at its start.
- *Noted*: a group change rings every page's list twice (the agent layer's change, then the platform's), where it
  rang once; the page reads the home once a frame, so it shows once. ag's own `actors` printer still says "folder" in
  the lines it makes itself (ag untouched).
- *The same as before*, old (origin/main, 03bc3035) against new: every organize call, every agent's reach and the
  home in tests/web_home.py's merged home with coordinator agents over each kind of node (scratchpad
  19b-4/tools/scenario.py) -- identical but the words "your folder" -> "your scope"; on the read-only copy of the
  live home (539 sessions, 5 coordinator agents, each over its group; tools/live_check.py), every agent's `ag actors
  list --all` and `coordinators`, and GET /api/home, the volatile fields left out: all 539 the same (527 with a
  coordinator agent over them), the home the same but for the home's own first-party app instances, which the old
  tree (a `git archive`, its panels not built) could not open. (A group's agents and their states read from its log
  once and given again to every ask, in both trees alike: with no follower on a copy each `list` replayed making_ag's
  660,000 events, 10 s an ask.)
- *Measured* (tools/measure.py, measure_join.py, on that copy, in-process, old then new): the Sidebar's folders.file
  of an actor into another folder of job_apps and back, 8.4 -> 4.3 ms (median of ten): no coordinator agent is over a
  folder of that group, so no scope can change and none is worked out (calls.py's `_scoped_inside`); with one over a
  folder there, the scopes are followed too (about 10 ms more: AgentAPI's `sessions`, the tree read again). The home
  read whole, 21.4 -> 10.8 s (median of five; 10.7 -> 9.0 s at the least): the agents' rows and states with no
  follower on a loaded machine, the same code in both, so noise; the folders' part of it -- old, the agent layer's
  three folder fields; new, folders/home.py's join with the coordinators' `over` and the groups' `changed` too, the
  list's records read once for it (kept.py's `one_read`) -- 0.61 -> 0.61-0.64 ms. The scopes AgentAPI has are asked
  once a platform's run and then kept as it sets them (coordinators.py's `_known`): the platform alone sets them.
- *Live update*: `galaxia restart --agents --context --hooks --web` -- the agent service and the platform together, as
  AgentAPI's protocol moves 5 -> 6 -- the supervisor unchanged; no page reload needed (the page and the Sidebar's
  calls are the same). The platform sets every scope on a thread as it starts (from the folders and `sessions.over`
  as they are); at the first start after the update, until it has (about a second), a coordinator agent in a group
  reaches its group's agents and one on its own none. Rehearsed (scratchpad
  19b-4/rehearse/rehearse.py, out4.json): origin/main started on a scratch merged home (two groups, folders in
  groups, a folder of both groups), coordinator agents started through the Sidebar's calls over a folder in each
  group, a group, the folder of groups and everything, an agent in a terminal; the tree replaced in place and the one
  restart run (1.1 s): the supervisor and the agent's process the same, its terminal echoing, the sessions as before,
  AgentAPI 5 -> 6 on both sides, all ten agents' reach and coordinators over and under the same 1.3 s after the
  restart began, and the home as the Sidebar reads it (folders, places, coordinators' nodes and names) the same.

As built (step 19b, phase 5: log/data.py split by concern, coordination split by direction):

- *No `log/` any more.* `log/data.py` (2,316 lines) split by concern, each top-level name moved with its comments and
  every reference rewritten by a tool that reads the code (scratchpad 19b-5/tools/split.py: the moved code's names
  made the new module's, or `<alias>.<name>`; every other module's `data.X`, `patch.object(data, "X")` and dotted
  strings; a conflict with a local of the same name an error): `store/log.py` (new: the log as the agent layer reads
  it -- the channel's column, the records' types, the SQL conditions on a row, a row's time and payload, an event's
  readable words), `model/status.py` (new: the home's status words, WORDS), `state/records.py` (new: what an agent's
  records say beside the reducer -- the harness's record of a session, what the user wrote as it worked, what Esc
  took back, the answers given, the replies no call has stored, its harness -- each read of its newest rows kept and
  read on), `store/placement.py` (coordination/placement.py moved, with `members`, `groups_now`, `alone_names`,
  `changed`), `store/groups.py` (with `gatherer_names`, and from coordination/groups.py `is_alone`, `runs_under`,
  `launch_group`, `settled` and the lock a change of groups holds), and the view: `agents.py` (each agent of a
  database as the home lists it, by its SQL: `agents_of`; its process, names, app records, `harness_info`),
  `status.py` (`with_states`, the asks, `chattable`, `answer_result`), `home.py` (`home`, `actors`,
  `gatherer_actors`, Kept, `snapshot`, and AgentAPI's `agent_now` and `home_records`), `reads.py` (new: an agent's
  model calls -- `agent`, `read`, `context`, `history`, the read log's sums, the Gatherer's calls), `events.py`
  (`transcript`), `parts.py` (`parts`). The rest of `log/`: `tail.py` to `state/`, `git_found.py` to the store
  (the cache table it keeps, its one owner: step 20 moves it with the files' readings), `writer.py` to core
  (`galaxia/core/log/writer.py`, given Galaxia's home per call: `insert(home, group, ...)`, `put(home, ...)`; the
  agent layer's callers give `store.home.galaxia()`). The replay tool `python -m galaxia.agents.state.replay` is the
  view's now (`python -m galaxia.agents.view.replay`): it reads the home as the view lists it.
- *Coordination split by direction.* `coordination/coordination.py` (1,173 lines) gone: `reach.py` (who an agent
  reaches -- the asker found, its group's agents, the coordinator agents over and under it, the agent a reference
  names: the Reacher every answer starts from; an agent as `ag actors` shows it), `actors.py` (the actions: `send`,
  `new`, coordinator agents started and their scopes set, delivery and the kept `actor_message`; Coordination, as
  before), `watches.py` (`when`, `watches`, `unwatch`, `check` and the telling), `messages.py` (the envelope and a
  watch's news, written and read back), `errors.py` (CoordinationError), `scopes.py` (with each coordinator agent's
  name and its `instructions`); what only reads -- `ag actors list | coordinators | show | who`, the application's
  `reach` and `find` -- is the view's (`view/actors.py`, functions of the Coordination, on its Reacher), and AgentAPI's
  `actors_op` answers them there. What coordination reads of agents -- the home's records of a group's agents, of some
  of them, an agent's latest turn -- it is given (`records`, the view's Records), so it imports nothing of the view;
  what a coordinator agent is told is given to the runtime the same way (the registry's `instructions`, scopes.py's),
  so the runtime imports nothing of coordination.
- *The home read, each database once.* With nothing kept between reads (no live updates: a test's platform, a page
  with no server, a copy measured), a read of the home read each group's agents by `_agents` -- whose whole-database
  queries (every channel's newest user message, recap and names) ran again for every group: in the home's one
  database, once a group, the groups of one of the agents on their own included. Now the database is read once a read
  (`_Reading.agents`) and each group given its members of it; with Kept (the agent service's) nothing changed.
- *The same as before*, old (origin/main, bdbca740) against new, on a read-only copy of the live home (VACUUM INTO;
  539 agents, 3.68 GB log): every agent's `ag actors list --all` and `coordinators`, and GET /api/home (the volatile
  fields left out; tools/live_check.py, phase 4's): all 539 the same (every one answered, none refused), the home the same (its 18 groups); Chat's view of 40 sessions (the 8 longest, 32 of the
  rest at random, seed 19; Chat's backend in Node over each tree's reads, at one fixed moment: tools/chat_views.py,
  8.2 MB of views) and AgentAPI's first page of each one's events: all identical. Python suite 1,870 tests OK but three timing tests that fail under load and pass alone, on origin/main too (test_platform_sessions' TerminalTest.test_nothing_reaches_its_number_once_it_is_gone, test_runtime_runners' CloseTest's two); the touched areas' browser specs in Chromium (the Sidebar's list, groups, folders and coordinator agents, Chat and its turns, the home's reads: 27 files, 132 tests) passed.
- *Measured* (scratchpad 19b-5/tools/: measure_kept.py, measure_home.py, measure_reach.py, measure_list.py; old
  then new, two rounds each, on that copy; the machine shared with other workers' runs, its load 6-7 throughout, so
  every number is noisy): the home read with Kept (the agent service's, what the platform reads at every change)
  warm 44 / 39 -> 42 / 42 ms (median of five), its first read (the index read on from its snapshot, every agent's
  state replayed with no follower) 10.2 / 9.0 -> 10.5 / 8.6 s; with nothing kept, in-process, the states replayed
  once and given again as phase 4 measured it, warm 30.7 / 6.8 -> 9.0 / 7.3 s, and through the platform (its
  read_home) 20.3 / 7.3 -> 8.7 / 8.4 s (min 18.1 / 6.7 -> 4.9 / 4.6); the part phase 5 changed alone (every group's
  agents read as the home read reads them, 12 groups, 527 agents, the results the same digest), 17.2 / 11.0 -> 8.8 /
  7.5 s (min 6.9 / 8.9 -> 6.2 / 2.3); an agent's `ag actors list --all` and `coordinators` through the platform, 1,039 /
  950 -> 952 / 966 ms (median of 120); the Sidebar's folders.file 6.3 / 5.4 -> 3.9 / 5.7 ms; Chat's view of the 40
  sessions 20.3 -> 20.4 s all told. What is left of the home read with nothing kept is `agents_of`'s read of the
  whole log once (each channel's events counted, its first and last, over every event: seconds on a 3.7 GB log);
  only the home's index (Kept) reads on from where it was, and it is kept only where ag tells it of what changes in
  place (a read's sizes counted after its call): with no live updates it would show those sizes stale. Making the
  index read again each newest read's sizes where nothing tells it would let every read use it -- a change of its
  own, not made here.
- *Live update*: `galaxia restart --agents --context --hooks --web`, the supervisor unchanged; AgentAPI's protocol stays
  6 (the definition's words only: "data.py's" made the modules'). A pull leaves `galaxia/agents/log/`'s
  `__pycache__` behind: harmless, nothing imports it. Rehearsed with phase 6 (below).

As built (step 19b, phase 6: the service's wiring, the layering test strict):

- *service.py builds the parts and wires them*: `build(live_updates, contributions, application)` (api/local/side.py's,
  moved: side.py is gone) makes the hub, the call log (the view's reads.py CallLog), Kept, the runtime's registry --
  given what a coordinator agent is told (coordination's scopes.py `instructions`) -- and Coordination, given its
  records of agents (the view's Records, each read given the state follower once it runs and the application's
  titles of groups); `start_watching(parts)` and `shutdown(parts)` (api/local/lifecycle.py's, moved) start and stop
  what follows ag -- the log service's feed, ag's doorbell, the fallback, the state follower, an older gatherer's
  tables -- and flip the process's two switches through their own modules' calls (runtime/actions.py's `keep`, the
  view's home_index.py `keep`; launch.py's `serve_at` for where the platform serves). The daemon calls them; so does a
  platform with the agent layer in its own process (api/local's `build`, `start_watching`, `shutdown`, which ask the
  service: the one import of it from AgentAPI, the in-process mode's).
- *No module-level wiring*: gone are `data.GROUP_TITLES` (the application's titles, set into the view's module at
  build: now each read of the home is given them, the view's home.py `Given`), follow.py's `_started` (the follower a
  read of the home found through the state module: now each read is given it -- AgentAPI's reads by the parts'
  `follower`, coordination's by its Records, the replay tool its own), and the attributes the api set in the runtime
  and the view (`actions.ENABLED`, `home_index.KEEP`, `launch.PLATFORM`: set by their own modules' calls, from the
  service). A closed follower is given to no read (`states` skips one stopping), as `_started` was cleared at close.
- *tests/test_layers.py strict* (AgentPartsTest): no cycle between runtime, state, coordination and context (the
  graph now: coordination -> runtime -> state -> store, context -> runtime; the view and AgentAPI over them); the
  doing side (model, store, harnesses, runtime, state, coordination, context) imports neither the view nor AgentAPI;
  every module of galaxia/agents/ in one of the parts or service.py; the parts (Sessions, Coordination, RingsHub,
  Kept, CallLog, Follower, Listener, Fallback, LogFollower, Records) made in service.py alone (listed: the replay
  tool's own follower, AgentAPI-over-nothing's own for `state`); no module but service.py sets another module's
  attribute (listed: the replay tool's read-only guard); the list's folders named nowhere (listed: the log's `folder`
  and `filed` record types, read as no conversation until step 21 moves them out of the log, and the `folder` field
  `ag actors` gives each actor, None here, the platform's to fill). Nothing imports AgentAPI but service.py (as
  before), the model imports the standard library alone (as before). And galaxia/utils/ (step 20's first part, not
  made yet: an absent package passes): a utility imports nothing of Galaxia but other utilities; the supervisor of
  Galaxia only galaxia.utils.terminal and galaxia.utils.processes, which import the standard library alone. Nothing
  moved there: step 20 moves harnesses/shell.py, screen.py, processes.py, runtime/ptys.py, file_touches/watch.py and
  the stamped.py copies, each still where it was.
- *The same as before*, old (origin/main bdbca740) against new (phases 5-6), on the read-only copy of the live home
  (each comparison's two runs back to back: the copy is written by the measurements' folders.file and the coordinator
  agents' role records): every agent's `ag actors list --all` and `coordinators` (539) and GET /api/home (18
  groups), the same; Chat's view of the 40 sessions and AgentAPI's first page of each one's events, the same. The
  Python suite (1,878 tests) OK but the three timing tests that fail under load and pass alone (phase 5's), and
  test_local_api_organization's folder close, whose expectation named the home read's arguments (now given what the
  read is given: fixed); the whole browser suite in Chromium, 349 of 350 -- groups-nested.spec.ts:86 (a folder's box
  after a click, waited 5 s) failed once under load and passed three times alone; the front end's typecheck and lint
  clean (no TypeScript changed in either phase); no app repository calls anything changed.
- *Measured* (the same tools, one round each, old then new, the machine's load down to 3.5-5): the home read with
  Kept warm 39 -> 36 ms (median of five), its first 9.4 -> 5.9 s; with nothing kept, the states replayed once, warm
  10.9 -> 6.4 s (min 7.2 -> 4.3); the part phase 5 changed alone 6.3 -> 4.5 s (min 5.6 -> 2.5; the same digest); an
  agent's `ag actors list --all` and `coordinators` through the platform 851 / 924 -> 920 / 879 ms (median of 120,
  two runs each, interleaved). The wiring itself costs nothing a read sees: a dataclass of two fields handed down.
- *Live update*: `galaxia restart --agents --context --hooks --web`, the supervisor unchanged, no page reload needed
  (no TypeScript, no system-tier call, no AgentAPI call changed: the definition's words only, protocol 6). Rehearsed
  (scratchpad 19b-5/rehearse/rehearse.py, out56.json: phase 4's, with the edit guard by its old path): origin/main as
  the live checkout has it (bdbca740) started on a scratch merged home -- two groups, folders in a group, a folder of
  both, coordinator agents over a folder in each group, a group, the folder of groups and everything, made with the
  Sidebar's own calls -- and an agent in a terminal; the tree replaced in place by phases 5-6 (rsync as a pull does:
  `galaxia/agents/log/`'s `__pycache__` left behind, harmless) and only the one restart run (1.3 s): the supervisor and
  the agent's process the same, its terminal echoing, the sessions the same, AgentAPI 6 on both sides, all ten agents'
  reach and the coordinator agents over and under them the same 2.2 s after the restart began, the home as the Sidebar
  reads it the same, the edit guard run by its old path (agent_layer/runtime/edit_guard.py) refusing as the platform
  said.

#### Step 22: the agent layer by its parts, the plan

Decided by the user on 2026-12-02, after an audit of `galaxia/agents/context/` (all 98 files, 16,384 lines, read one by
one; the report: https://claude.ai/artifact/DRGmYej2yxRiZdLHDPsTRP) and the design talk that followed. It supersedes
step 19b's structure where they differ: `state/`, `view/`, `coordination/`, `store/` and `api/` go. The agent layer
becomes four parts, each owning its data and touching no other's code, one API in front of them, and declared
contracts between them; core runs every process from a declaration, and one request library replaces the
hand-written protocols.

##### Why

- **About a fifth of `context/` is not context management** (3,199 lines in 14 files): the hook relay (an HTTP proxy
  between a harness and its model; in `context/` only because step 21 moved ag's code by renames), the settings the
  whole layer reads, session claims (written in four places, kept in `context.db`'s `_open`), the context sources'
  process host, the `galaxia config` commands. `context/calls/` and `harnesses/` import each other, and no test sees it.
  `ProxyHook` is a quarter context management, three quarters recording what the harness does.
- **Every long-running process writes its own server:** six hand-written JSON-lines protocols (supervisor, log
  service, agent service, context server and its worker, context sources, apps), five copies of "start it through the
  supervisor, wait till it answers" (log service, context server, hook relays, context sources, `cli/supervised.py`),
  and children started outside the supervisor (the context router's workers, build jobs, the context model's jobs).
  The context side is ~2,100 lines of process and socket code around a few hundred lines of operations.
- **No contracts inside the agent service:** `coordination/` and `view/` import the runtime's internal `sessions` in 10
  files; `state/` and `view/` are one thing split in two (only `view/` and `api/` use `state/`); `coordination/` mixes
  rules about groups with what agents ask of each other; `galaxia actors` goes out to the platform and back in
  (AgentAPI's opaque `actors_op`); a message's envelope is parsed back out of its text in three places (`galaxia
  actors show`, Chat's backend in TypeScript, the built-in policy's `unshared_openings`).
- **A policy of one's own loses three things the built-in has:** the actor and coordinator guide (in the built-in's
  prompts), tasks and builds in Chat's History view (the view reads the built-in's tables by SQL), and the standard
  event types (defined in the built-in, so a plugin imports it).
- **Bugs the audit found:** a gap in the read log locked every group's policy (fixed, a9b5460f); the context worker
  starts build jobs one folder short of the repo's root (`worker/jobs.py` `_REPO`, saved by PYTHONPATH); a fresh home's
  `context.db` keeps the old read-log layout (`store/migrate.py` is reached by no `galaxia` command).

##### The structure after

```
galaxia/
  utils/rpc/            ONE request protocol: framing, server (with lanes), client (Python + TypeScript), declared
                        interfaces and their generated clients. Standard library only
  core/services/        declared services, worker pools and jobs, run through the supervisor: the one `ensure`
  core/supervisor/      unchanged (its own protocol, for now)
  agents/
    model/              shared vocabulary: typed records; the event catalog, + the standard event types and the
                        channel and cwd properties (out of the built-in policy)
    settings/           the agent layer's settings: config.toml and groups/<g>.toml read and written (from
                        context/settings/ and runtime/config.py)
    protocols/          EVERY contract between parts, and nothing that answers one:
      agent_api.json      the agent layer's one API: each call, its parameters, its answer, who may make it
      context.json        to the context service: rewrite, context, compaction, measured, counted, withdraw,
                          insert, build, complete, tasks, reads
      execution.py  organization.py  knowledge.py      the parts' in-process interfaces (typed Protocols)
      + the clients generated from the two JSON definitions (Python, TypeScript)
    execution/          RUNS AGENTS -- the only part that touches agent processes
      runtime/            registry and runners, drivers (terminal held by the supervisor, headless), launching,
                          dialogs answered, deliver(agent, text, sender), session claims, the edit guard, saves,
                          what it did recorded as events
      harnesses/<h>/      claude codex agy pi opencode stub: facts, launch, adaptor, hook or plugin, session files
      model_calls/        the path every model call takes: the HTTP relay and what starts it (from
                          context/hook_server/ and harnesses/hook_servers.py), the hook base that records a call
                          (ProxyHook's recording three quarters), the adaptor contract, turn and call (.py, .ts) over
                          context.json, provider token counting (Claude's own copy folded in), measured.ts
    context/            WHAT EACH MODEL CALL SEES -- the only part that decides it; answers context.json, never
                        names a harness
      service.py          its declaration: the service, its pool, its jobs
      ops.py  jobs.py     one handler per context.json operation; build, the boundary check, the context model
      manager.py  building.py    a group's policy over its store; making a group's manager (from home/)
      interface/          the policy contract (public, versioned; + two read-log lookups)
      policies/           toolkit/ (9 files, from tools/' 17), proactive_context_manager/ (policy, config,
                          prompts, tables, limits, read/, build/)
      store/              context.db: schema, connection, events, reads, the policy's store, overlay
      sources/            finding a group's context sources, asking them, handing them events (from view/watched.py)
      models/             the context model's clients and the token counter (from llm/ and tokenizers/)
    organization/       WHO BELONGS WHERE -- the only part that changes groups, scopes and names: groups (move,
                        merge, split), scopes, roles (a coordinator's record), names, reach (whom an agent may name,
                        the nearest coordinator)
    knowledge/          WHAT IS KNOWN, ALL DERIVED FROM THE LOG -- delete its caches and nothing is lost
      agents/             who exists: started or seen in the log, group, harness, folder, role; the home at once
      state/              the reducer and its follower: each agent's status now, and the feed of changes
      history/            events a page at a time, parts (through each harness's reader), calls and their files,
                          model calls and tasks (asked of context over context.json, not read from its tables)
    service/            THE AGENT SERVICE: its process and the handlers for agent_api.json, by area; one
                        permission check per caller; messages.py (the envelope), watches.py, coordinator.md,
                        actor_guide.md
```

##### Each part, and what it writes

| Part | The only part that ... | Writes |
|---|---|---|
| `execution/` | touches agent processes | `agents.db`: the agents it started, session claims; what agents do, as events through the log service |
| `context/` | decides what a model call sees | `context.db`; events through the log service. Reads `log.db` (attached read-only), organization's group and role records as data |
| `organization/` | changes groups, scopes, names | group, role and name records, as events; `agents.db`'s scopes |
| `knowledge/` | -- (it derives only) | caches in `agents.db` alone (saved agent states, the home index) |
| `service/` | answers the API | `agents.db`'s watches |

##### The contracts

| Link | Kind | Contract |
|---|---|---|
| the platform, and agents' `galaxia actors` -> the agent service | between processes | `protocols/agent_api.json` |
| hooks and plugins, knowledge, the agent service's jobs -> the context service | between processes | `protocols/context.json` |
| every part -> the log service | between processes | core's log protocol |
| organization's records -> context, knowledge; execution's records -> knowledge | through the log | the event catalog, `model/` |
| `service/` -> execution, organization, knowledge | function calls, one process | `protocols/execution.py`, `organization.py`, `knowledge.py` |

**The rules** (tests/test_layers.py): a part imports only `model/`, `settings/` and `protocols/`, never another part
-- with one exception, `knowledge/` reading events through each harness's reader (pure functions that start nothing).
`service/` is handed the parts when the service starts; every handler, and every reaction between parts, goes through
the interfaces there: a watch (knowledge says B is idle, execution delivers the news), a rename (organization's record,
then execution tells the harness), a scope change (role records, then the coordinator's instructions). Facts that exist
only live (is the process alive, what its screen shows) are execution's (`running()`); `service/` puts them beside
knowledge's for the home read.

##### One API, two kinds of caller

Every call is declared once in `agent_api.json`, with who may make it: the platform, every call; an agent, the calls
`galaxia actors` offers (list, show, who, send, start with a first message, coordinators, when, watches, unwatch),
limited to whom `organization/` says it reaches, its messages wrapped in the envelope. `actors_op` goes. `galaxia
actors` is a thin command over the generated client, straight to the agent service: no platform in between (an app's
own agent is still started by the platform, through the callback the agent service already has). Delivery records who
a message is from as properties of the event (`from`, `kind`: an actor's message, a watch's news): Chat, `galaxia
actors show` and policies read those, and the envelope is only what the receiving model reads. Who is calling is
checked in one place, so the not-enforced TODO (step 19b) has one place to close.

##### How it runs: `utils/rpc` and `core/services`

- **`utils/rpc`**, built from `agents/api/wire.py` (versions on connect, requests by id, errors, feeds, calls both
  ways): a message is a header line, `{"id", "op", "key", "lane", "bytes"?}`, then `bytes` raw bytes (a call's whole
  history goes in the body; whatever routes reads the header alone, as the supervisor and the apps already frame).
  `serve(socket, interface, handlers, lanes=...)`: connections, limits, ids, errors, ping and version, a graceful stop,
  LANES (the same lane in order, others side by side), a request stopped when its client hangs up. `connect(socket)`:
  reconnects, timeouts, concurrent calls, feeds, in Python and TypeScript. Each interface is data, as `agent_api.json`
  is; clients are generated from it and the server checks requests against it.
- **`core/services`**: `Service(name, run, socket, needs, restart, stop_wait, log, pool=None)`, `Pool(workers, key,
  idle)`, `Job(name, run)`. `ensure` builds the supervisor's spec in one place (environment, this checkout first on
  PYTHONPATH, `-P`, the log) and waits until the service answers. Each layer lists its services (core: the log
  service; agents: the agent service, the context service, a relay per harness kind, a service per context-source
  app; application: the platform); `galaxia start` starts the list in the order of `needs`, `galaxia status` shows
  every process, pools' workers and running jobs included. A POOL is a front process on the service's socket and N
  workers, all the supervisor's: the front reads each header, sends a key (a group) to the least busy worker and keeps
  it there while it is active -- a group's requests are answered by one worker, so its ordering is today's (per
  conversation, the records lane beside it, the group-wide hold when its identifying properties change) -- and passes
  the body on unread; a worker that dies is started again and its requests in flight answered with an error (the
  harness's own messages go out; a gap is recorded). A JOB is one-off work through the supervisor, its output logged.
- **Context's pool**: 4 workers by default (`[context] workers`), not one per group (up to 8 on the user's home
  today). Not one process for everything: four groups' calls in one interpreter took 117-130 ms a call against 12-18 ms
  in their own (step 18, Python's lock); not a process per request: starting one with context management, the policy
  and the tokenizer loaded takes 150-270 ms, against 3-27 ms a call today. Builds were already jobs.

| Process | Holds |
|---|---|
| log service (core) | the only writer of `log.db` |
| agent service | `service/`, `execution/`, `organization/`, `knowledge/` |
| context service | a front and 4 workers; build and context-model jobs through the supervisor |
| a relay per harness kind | `execution/model_calls/` |
| a service per context-source app | the app |
| each agent's harness | started by execution, its terminal the supervisor's |

##### What leaves the agent layer

How an avatar acts a call out (`view/work.py`) to Chat; the page's stream hub (`view/feed.py`) and which group each
app sits in (`view/placement.py`'s app half) to the platform; which files git commands changed (`store/git_found.py`)
to the file activity app; the `galaxia config` commands to `galaxia/cli/config.py`, in-process; the replay tool to a
developer tool; the `module:attr` loader (five copies) to `galaxia/utils/imports.py`.

##### Not changed

The supervisor (standard library only, and a change to it ends every agent: it may take `utils/rpc` later); the apps'
protocol (a published contract; context sources' part of it moves to `utils/rpc` later, with the SDK and the app
repositories); the two HTTP servers (the platform on uvicorn, the relay on aiohttp); the policy interface, but for
additions (old names kept as aliases).

##### Phases

Each lands on main when it passes; each is checked as 19b's were -- the same answers on a copy of the user's home, and
no slower, measured old and new interleaved.

| # | What | Checked by | Live with |
|---|---|---|---|
| 22.0 | The audit's open bugs: jobs started from the repo's root, with `-P`; a fresh `context.db` made in the current read-log layout (a file still in the old one converted once under the write lock), `migrate.py` and the readers registry gone | the context suites; a fresh home's tables; the user's home's reads the same | `--context` |
| 22.1 | `utils/rpc` and `core/services`, no users yet | their own tests; a pool under load (ordering per key, a worker killed mid-request) | nothing |
| 22.2 | Context onto them: `protocols/context.json` and its clients; `context/service.py`, `ops.py`, `jobs.py`; the pool; jobs through the supervisor; `tasks` and `reads`. The front takes today's lines too, for one release (plugins inside running agents, relays started before) | the same context for every call on a copy of the home; per-call time with 1, 4 and 8 groups at once, and 160 KB and 1.6 MB histories, no slower | `--all-services` |
| 22.3 | The log service and the agent service onto them; `agent_api.json` to `protocols/`; the five `ensure`s gone; `galaxia start` and `status` from the declared list; the context model's jobs as context's `complete` | AgentAPI's answers byte-identical; Chat's views the same; no slower | `--all-services` |
| 22.4a | The parts, a restructure: the interfaces in `protocols/`; `organization/`, `knowledge/`, `service/`; `store/`, `state/`, `view/`, `coordination/`, `api/` gone (but AgentAPI's names for the application); the layer rules strict, each exception left named | the same, and every agent's reach the same | `--all-services`, with forwarders for any path a running agent uses |
| 22.4b | One API for agents: `actors_op` gone, `galaxia actors` straight to the agent service, per-caller permissions, delivery's sender as the event's properties, the envelope read nowhere | the same, and every agent's reach the same | `--all-services` |
| 22.4c | What leaves the layer, out: view/work.py to Chat, the stream hub and placement's app half to the platform, git_found.py to the file activity app, the replay tool, the `module:attr` loader to utils | the same | `--all-services` |
| 22.5 | `execution/`: `runtime/` and `harnesses/` under it, `model_calls/` (the relay, the hook's split, `calls/` moved, one provider counter); `context/` imports nothing of execution (done: 22.5a, 22.5b) | the same contexts and records; the relay's per-call time | a full restart (the relay's and runtime's module paths), with 22.6's if it needs one |
| 22.6 | Context's own: `settings/` out, claims to execution, the sources' host as declared services, `building.py`, store split (events, reads, connection), toolkit and the built-in's `read/`/`build/`, `models/`, the policy-contract gaps (standard event types in `model/`, the actor guide out of the built-in to `service/` for every policy, History's tasks through `tasks`), dead code, leftover names (the wire's `gatherer` key taken beside `group` for one release) (done: the policies' part, the context internals, the rest with 22.5b) | the same contexts; a policy outside the package, from settings alone, gets the guide and shows its tasks | `--all-services`, or the full restart |

The policies' part of 22.6 (toolkit, the built-in's layout, the standard event types, their dead code and names) touches
nothing the other phases do and runs beside 22.1-22.3. Later: context sources' protocol, and the supervisor, onto
`utils/rpc`.

##### Choices (the user's, 2026-12-02)

`protocols/` holds every contract between parts, the wire ones as JSON and the in-process ones as Python Protocols;
one API for the platform and agents; the context pool at 4 workers, a setting; `model_calls/` inside `execution/` (not
`calls/`: tool calls); the parts named execution, context, organization, knowledge; context sources' protocol and the
supervisor left on their own for now.

Decided by the user after 22.2-22.4a (2026-12-02): **the context pool stays at 4 workers** by default -- eight groups calling at the same moment wait about 40 ms more a call (67 against 25 ms), small beside a model call; a home that minds sets `[context] workers`. **The context model's calls (Chat's History view: summarize, a skill, a memory) become context's `complete` job in 22.6**, run through the supervisor like a build, each job's output in its own log under `logs/jobs/`; the agent service's `galaxia.agents.context.home complete` process goes with it.

##### As built (22.0)

Landed 2026-12-02, live with `--context`. A policy's job (`context/worker/jobs.py`) runs from the checkout's root --
`ag_client.REPO`; jobs.py's own copy was a folder short (galaxia/agents/) and the home's, which it put on the job's
sys.path too, two (galaxia/): both gone -- that root first on its PYTHONPATH, with `-P`: a job started with no
PYTHONPATH runs this checkout's galaxia, not whichever is installed, and no folder of galaxia/agents/ is a top-level
name. `schema.create` makes the read log as stays from the start (`_stays`, `_contexts`, the `_read_items` view and its
trigger; no `_read_items` table, no `_made_folded`, no insert trigger on the view); a file from before -- any home made
since step 21 but the user's, which the home move had moved -- is moved as it is opened (`schema.to_stays`, under the
write lock), to the stays `record_read` and `record_gap` would have logged. Gone: `store/migrate.py`, the `migrate`
command, `cli/main.py`'s `migrations()`, the readers registry (`where.reading()`, `core/home.py`'s `readers_dir`),
operations' old-layout branches, the view's `_read_items_old`, `test_stays_suite.py`. On a copy of the user's home the
new code wrote nothing as it opened it, and its read log answered the same for 57 channels; the 201 contexts last read
before the move of 2026-11-01 (every stay ended at their last read) keep their next read's items as new stays, once.

##### As built (22.1)

`galaxia/utils/rpc/` and `galaxia/core/services/`, nothing using them yet (22.2 and 22.3 move the services onto them).

- **`utils/rpc`** (the standard library alone; tests/test_layers.py: nothing of Galaxia but itself). `frames.py`: a
  header line of JSON, then its `bytes` raw bytes; a request `{"id", "op", "key"?, "lane"?, "tell"?, "bytes"?}` + its
  arguments (a JSON object); an answer `{"id", "bytes"?}` + its value -- *values always in the body*, so whatever
  routes never parses one; an error all in the header, `{"id", "error": kind, "message", "details"?}`; a feed `{"id",
  "feed": true}`, items `{"id", "item": true}` + each, then `{"id", "end": true}` or an error; `{"cancel": id}`. Every
  request but a tell is answered by exactly one last message (an answer, an error, a feed's end or error), whatever came
  of it -- a pool's front counts on it. Both sides ask (a handler calls its client back: `current().ask`), each
  numbering its own. *The hello is a connection's first request*, required: `{"protocol": 1, "interface"?, "version"?,
  "caller"?}`, answered with the server's or refused (Mismatch, both sides told the same words, the connection closed):
  another protocol, another interface, or a version not served -- versions are "major.minor", a server serving its
  major at its minor or older. `ping` (and at a pool's front `pool`) are answered by the server itself.
  `server.py`: `serve(socket, interface, handlers, lanes=...)` -> a started Server; `stop(wait)` gracefully (no new
  connection, what was read answered, later requests Unavailable). *Threads, not asyncio*, by measurement: a small
  request there and back 17 µs on threads against 43 µs through an asyncio loop handing work to a thread, large bodies
  the same either way; a thread per connection reads frames, requests run on a pool of threads (kept 60 s idle,
  `thread_end` told as one ends: a database's connections let go of). And *each socket's kernel buffers 1 MiB*: macOS
  gives a Unix socket 8 KiB, and a 1.6 MB body there and back took 2.7-3.3 ms where it takes 0.9-1.0. *Lanes*: a
  policy (`LanePolicy.lane(request, basis)`) places each request; the default (HeaderLanes) the header's (key, lane),
  none for a request with neither or of an op declared `"ordered": false` (run at once, beside every lane). The
  context worker's group-wide hold is the policy's `basis(key)` (its identifying properties): asked when a key is first
  seen and after each answer, and when it changes the key's later requests wait until those placed by the old basis
  are answered; a policy that reads arguments says `needs_args` (parsed before the lanes' lock). *Hanging up*:
  `current().stopped()` turns true when the connection closes or the request is cancelled (a client's timeout cancels
  it), and `Server.running(lane)` gives the request running in a lane, to stop from outside (what `hung_up` does today).
  *Callers*: the hello's `caller`, one of the interface's, checked per op; a hello that says none may make only the ops
  open to every caller -- taken as said, its check left to 22.4 (`caller=` is the hook). Clients: `client.py` (threads:
  calls from any thread side by side, feeds, tells, timeouts that cancel, connected again on the next call once lost,
  and handlers for calls back), `aio.py` (asyncio, for the hooks: the same, no calls back), `client.ts` (Node and Bun,
  no dependencies, imported by path as ag_client.ts is: calls, feeds and their cancel, timeouts, errors by kind).
  `interface.py`: an interface as JSON -- agent_api.json's format generalised, its type expressions as they are (the
  checker is rpc's own copy: a utility imports nothing of the agent layer; definition.py can use it in 22.3), and per
  op `key`/`lane` (the parameters the headers are made of), `feed`, `tell`, `ordered`, `errors`, `callers`; its own
  faults each said at load (a required parameter after one with a default, a key that is not text, ...). `generate.py`
  (`python -m galaxia.utils.rpc.generate <interface.json> [--check]`, its outputs where the interface's "generated"
  says): Python -- TypedDicts for records (JSON objects as they come: no conversion), Literals for enums, a Handlers
  Protocol, the error classes, a typed Client and AsyncClient -- and TypeScript (types, each op's arguments, a client
  class over client.ts); tests/test_rpc.py runs `--check` on every interface of the tree.
- **`core/services`** (of Galaxia only core and the utilities). `declared.py`: `Service(name, run, socket, needs,
  restart, stop_wait, log, labels, pool, args, env, start_wait, stop_order, client)` -- `socket` a file name in run/,
  placed by core's rule for paths too long (`socket_path`, the same as home.py's private `_socket`: one function in
  22.3) -- `Pool(workers, key, idle)` (`key`: the header's field routed by, "key"), `Job(name, run, log)`.
  `running.py`: `spec` made once (the environment less the supervisor's own variables, this checkout first on
  PYTHONPATH, GALAXIA_HOME, `python -P -m <run> --home H --socket S`, the home as its folder, its log in logs/, labels
  `process: service|worker|job` beside the service's own `kind`); `ensure` (started unless it runs, waited for until
  a ping answers; one that ends before it answers said so, with its log); `start_all` in the order of `needs` (one
  whose need does not answer not started; a need undeclared or a circle refused); `stop` (a pool's front, then its
  workers); `status` (services, a pool's workers with the keys each holds and its requests in flight, as its front
  says, jobs; a declared service not running "absent"); `run_job` / `job_done` (logs/jobs/<name>.log, its exit status
  collected). `process.py`: a service's own process, `main(interface, handlers, ...)` -- `--home --socket [--worker
  n]`, stopped gracefully on SIGTERM/SIGINT/SIGHUP, its socket gone, or its supervisor gone. `front.py`: *the pool's
  front*, started by `ensure` with a supervisor token of its own; it starts its workers through the supervisor as its
  own processes (`<name>.<n>`, on `<socket>-<n>.sock`, restart "never": the front restarts them), takes back those
  already running (a front started again keeps its workers), connects to each as a relay (`relays=True` on a worker:
  each request's caller is the one its front's client said), and only then listens. It reads headers alone and passes
  bodies on unread under ids of its own; a key goes to the worker holding it, else to the least busy -- fewest requests
  in flight, then fewest keys -- and is held there while it has a request in flight and `idle` seconds after; a cancel,
  and a client's hang-up, go on to the worker. A worker whose connection ends has its requests in flight answered
  "lost" at once, its keys let go of, and is collected and started again (restarted where it runs but does not answer;
  after three starts in a minute, a pause doubling to 30 s). A front stopped leaves its workers for the next.
- **Measured** (tests/rpc_echo's echo service, ensured by `ensure` under a supervisor on a scratch home: a direct
  service against a pool of 4 behind its front, interleaved rounds, medians of three runs, the machine at load 12-13
  from other runs): the pool's cost per request is 0.07-0.12 ms for a small one (0.16-0.20 ms direct, 0.24-0.32
  through the pool), 0.17-0.33 ms for a 160 KB body there and back (1.2-1.6 ms direct), 2.2-4.0 ms for 1.6 MB (12-13
  ms direct, nearly all of it JSON) -- 0.7-1.3 ms a MB through the front; a ping 0.06-0.13 ms direct and through the
  front alike. Today's context router measured the same way beside it (galaxia/agents/context/server.py, a stand-in
  worker over stdio echoing the line): 0.21-0.27 ms small, 1.25-1.96 ms at 160 KB, 12.6-18.4 ms at 1.6 MB (4-6 ms a MB,
  as step 18 found), its ping 0.06-0.13 ms -- so the pool is two to six times cheaper than the router it replaces, and
  end to end a 1.6 MB call through the pool took 14-17 ms against the router's 27-36.
- **Tests**: tests/test_rpc.py (frames with bodies to 20 MB and a body too long dropped, the hello's refusals, checked
  calls and their errors' kinds, callers, 16 MB bodies, threads at once, lanes in order and side by side, the hold,
  a lane's request stopped from outside, hang-up and cancel, feeds, a graceful stop, the asyncio client, the
  interface's faults, the generated clients up to date), tests/test_rpc_ts.py (tests/rpc_echo/client.test.ts in Node
  against a Python server), tests/test_services.py (a service ensured, needs in order, jobs; a pool: keys sticky and
  spread, 450 requests over 10 keys, 3 lanes and 3 connections each lane in order and each key on one worker, the least
  busy, callers and versions through the front, a hang-up cancelled at the worker, a worker killed mid-request answered
  "lost" at once and started again, a front killed taking its workers back, idle keys let go of, a pool
  stopped), tests/test_layers.py (the two packages' rules); pyright strict on both packages.
- **Left** for the phases after: the context's lane policy (its identifying properties as `basis`) and the front
  taking today's lines (22.2); definition.py on rpc's interface module, `socket_path` and home.py's one, the five
  `ensure`s, `galaxia start`/`status` from the declared list (22.3); a caller's identity checked (22.4); calls back
  through a pool's front (none needs them: the agent service is not pooled).

##### As built (22.2)

Landed 2026-12-02, live with `--all-services` (below). The context service runs on `utils/rpc` and `core/services`.

- **The interface**, protocols/'s first file: `galaxia/agents/protocols/context.json`, context 1.0, its clients
  generated beside it (`context_client.py`: types, the Handlers Protocol, Client, AsyncClient; `context_client.ts`),
  tests/test_rpc.py's `--check` holding them to it. Its ops are every live one, keyed by the group (`group`, the wire's
  `gatherer` of before taken by legacy.py alone): rewrite, context, compaction, read, latest, locate, insert, withdraw,
  measured, counted, gap, build, open, event_types, add_event_type, init, claim (execution's from 22.6), `hung_up`
  (not ordered); the change feed, `follow` (a feed) and `changed` (a tell); and the read log read back, `tasks`,
  `reads` and -- beside the plan's two, as what one read held is read too -- `read_items`. Dropped, nothing sending
  them: `old_tables`, `migrated`, `insert`'s per-event `at` (and the manager's and the store's functions behind them).
  `hung_up` stays an op, not a cancel: a harness that hangs up still waits for its answer, whose `inserted` it
  withdraws. A call's events are declared a list of anything, each an Event checked as it is stored (the interface's
  check of 2,000 events as records took 5.7 ms a call); a model call's loose fields (limit, preamble, process, run,
  measured) are `any`, read as before, so a rewrite never fails; every answer record carries `error` and
  `error_kind`, which is how a client that never raises says an rpc error.
- **The service**: `context/service.py` declares it -- Service("context", socket run/context.sock, needs the log
  service, restarted always, its workers given supervisor tokens), a Pool of `[context] workers` (4 by default; the
  settings' `workers`), keyed by the group, idle 600 s, its front the context's own (legacy.py) -- and its jobs (build,
  check). A worker is `core/services/process.main` serving `ops.py`'s Ops (the worker's Server, one handler per op,
  by the interface's names) in ContextLanes: today's lanes exactly -- a group and its values of its identifying
  properties, the records lane beside a session's, the group-wide hold (the basis is the group's identifying names,
  UNKNOWN while it has no database, so asked again as before) -- and after each request a transaction left open
  committed and a slow request logged, as before. A read waits on rpc's `stopped()`: its client hanging up or
  cancelling, or `hung_up` (`Server.running(lane).stop()`). `ensure(home, client)` is the agent service's;
  `galaxia restart --context` stops the pool (front, then workers) and ensures it again; a hook with no service named
  (`galaxia <harness>` from a shell) ensures it through the home's supervisor where one runs, else answers
  `{"error"}`: the stdio fallback is gone, and with it AgClients (one connection serves every group).
- **Jobs** (`context/jobs.py`, from worker/jobs.py): a policy's job is the supervisor's (`run_job`, listed by
  `galaxia status` while it runs, its exit collected by a thread, its output in logs/jobs/context-<job>.log) where the
  process holds a supervisor token -- the workers do -- else a process of its own (a test, a command run outside the
  platform), its output in the same log.
- **The change feed**: `follow` and `changed` keyed by one hub ("home") and not ordered, so the pool's front sends
  every follower and every change to one worker, whose Hub (feed.py) tells them; `feed.changed` is a tell over one
  connection a process keeps (no connection a change). A worker that stops ends its feeds, and the agent service's
  ContextFollower follows again; the front's stop waits for no feed.
- **The read log read back**: `context/history.py` is the SQL the view read of the context side's own tables (tasks,
  builds, reads and their sums, boundary checks, usage, a read's items), moved from view/tasks.py and reads.py; the
  ops answer it, and the view reads through it in its own process until 22.4 asks the service (its answers the same:
  the view's tests unchanged). `tasks` is given the group's agents by its caller (organization's to know).
- **The callers**, on the generated clients: the hooks, their records' Outbox (an insert failing `lost`, `timeout`
  or `unavailable` sent again) and session files (`calls/reach.py`: the AsyncClient over a transport whose calls
  never raise, a read answered "lost" told as a gap at once, or after the next answer where the service is gone);
  pi's and opencode's plugins (`calls/reach.ts`, the same in Node); the agent service (core/services' `ensure`) and
  its ContextFollower; `runtime/builds.py` (the threads' client).
- **The clients of before**, for one release (`legacy.py`): the context's pool front (core's Front) tells a
  connection apart by its first line -- a hello is the protocol's; anything else is JSON lines, each request's head
  rewritten (`{"id", "op", "gatherer"` to `{"group"`: the history never parsed), routed by its group as frames are, to
  the same workers' lanes, and each answer made a line (its id put in); `ping`, `follow` and `changed` of before in
  their own shapes. Forwarders, nothing importing them: `server.py` (the router's spec, should a supervisor start it
  again before the agent service replaces it: the service in one process, frames and lines), `worker/` (the router's
  workers, `-m galaxia.agents.context.worker`: lines over stdio) and `worker/jobs.py` (an old worker's jobs).
  tests/context_before/ keeps the clients of before, verbatim, which tests/test_context_service.py drives against
  the service.
- **Core and rpc**, generic: `Pool.front` (a service's own front); a pooled service's workers get supervisor tokens
  where it says (`client`); `ensure` replaces a process of the service's name its declaration did not start (the
  router of before, under "context"); the front places a key by load -- the fewest requests in flight but feeds, then
  the fewest keys answered in the last minute, then the least time its answers took, then the fewest keys (the
  change feed's key, told things alone, no longer counted as a group); `process.main`'s `served`; rpc's
  `Link(buffered=)` and `Server.adopt`, `incoming`, `ended`.
- **Logs**, each line once: what a request came to in its group's server.log (agents/logs/groups/<g>/, no copy on
  stderr), the front's lines in logs/context.log, each worker's in logs/context-<n>.log, jobs' in logs/jobs/.
- **The same context** for every call: on a copy of the user's home (VACUUM INTO, two APFS clones, the context model
  replaced by a class that fails at once), 96 calls rebuilt from the read log -- the last three reads of the 16
  channels read most lately (6 groups), each as its hook sends it (the conversation's events up to the read's row,
  re-sent whole: 0.8 MB median, 1.7 MB the most; its cwd, limit, preamble, process and run) as a `rewrite`, and the
  same as a `context` read -- through today's router and worker (main at a559e228) and through the new pool: all 96
  answers identical (context items, read ids, notes, tokens, budget, sent_tokens, basis, uncounted, inserted), once
  each copy's own path, which the guide's text names, is taken as one. In time, the same calls one at a time: a
  rewrite 119.6 -> 93.4 ms, a context read 151.9 -> 106.8 ms (medians).
- **Per call**, old and new interleaved round by round on scratch homes of their own (a hook's client of each, a
  fresh pool for each workload, no build or check; medians of 6 rounds, each a session more in each group): one group
  12.8 -> 11.8 ms; four groups calling at once 17.2 -> 17.9 ms; a 160 KB history 9.6 -> 8.5 ms, 1.6 MB 75.5 -> 58.0
  ms (the front passes a body on unread, where the router forwarded each line once it had it whole); eight groups
  calling at once 25.0 -> 67.0 ms with the default 4 workers -- two groups' calls in each interpreter -- and 25.2 ->
  23.8 ms with `[context] workers = 8`. The pool of 4 is the plan's choice; a home with more groups calling at the
  same moment sets `[context] workers`.
- **A worker killed mid-call** (stopped, a call sent it, then killed): the call answered "lost" at once, its gap
  logged in the read log (its run with it), the next call answered by a worker, the one killed started again.
- **The update rehearsed** on a scratch home: main at a559e228 running -- the supervisor, its log service, agent
  service, web server and router -- with an agent (the stub) in a terminal, a plugin of before (ag_client.ts in Node)
  and a relay's client of before (ag_client.py) each calling every 0.4 s; the tree checked out at this change, and
  `galaxia restart --agents --context --hooks --web` run from it (1.0 s): the supervisor and the agent's process the
  same, the router and its worker gone, the front and 4 workers running (`galaxia status` lists them); the clients of
  before answered every call before and after, and each but one in the second the socket changed hands (refused, the
  harness's own messages sent, as at any restart of the context server), and a client of now's every call.
- **Tests**: tests/test_context_service.py (from test_context_server.py: a pool under a scratch supervisor, groups
  spread, the log service down, a build asked, a gap, the service gone and found again, a worker killed mid-call,
  `hung_up`, and the clients of before in Python and TypeScript, the change feed of before and of now); the context
  side's tests through tests/context_lines.py (the ops asked as the clients of before ask, in the test's process; a
  stand-in of before taking typed calls; a test's own service) and tests/context/ts/typed.ts; pyright strict on the
  new modules.
- **Left**: legacy.py and the forwarders, after a release; `galaxia start`/`status` from the declared list and the
  agent and log services on core/services (22.3); the view asking `tasks`, `reads` and `read_items` (22.4); claim to
  execution (22.6).

##### As built (22.6, the policies' part)

Landed 2026-12-02, live with `--context` (the built-in is named by its name, `proactive_context_manager`, so no home's
settings change). The toolkit is `context/policies/toolkit/`, 9 modules from `tools/`' 17: `history.py` (with
`tasks.py` and `turns.py`), `type_groups.py` (`TypeGroups`, the config's and the policy's `type_groups`; `groups`
kept as a property for a release), `properties.py` (`channel_of`, `channel_filter`, `cwd_of`, `same_place`),
`render.py` (with `ends_inward`), `answers.py`, `segmentation.py` (given the policy's `log`), `summarize.py` (its
`RETENTION`, the one table `render.task_header` and `ranking.carries` read), `boundary.py`, `ranking.py`; `options.py`'s
`config_from` is `ProactiveContextManagerConfig.from_options`. `policies/tools/` stays one release, for a plugin's
imports: each old module made of the toolkit's names (`Groups`, `channel.of`, `tasks.locate`, ...). The built-in by
role: `policy.py` lists every entry point (`init`, `read`, `request_build`, `bulk_loaded`, and the worker's `build` and
`check`, still called by those names) as a delegation, with a table of who calls each when and of the state its parts
share (the mixins kept: step 2 of the audit's finding, composition, not done); `config.py`, `prompts.py`, `tables.py`,
`limits.py` and `events.py` at its top; `read/` (assembly, adoption, left_out, sections, visibility, parallel,
external_events, messages: the made items' names and `make_message`) and `build/` (builds, jobs); `core/`, `utils/`
and `db/` gone, `db/report.py` the tests' `policy_report.py`. The standard event types -- the eight, in their order,
and `CHANNEL_PROPERTY`, `CWD_PROPERTY`, `SOURCE_PROPERTY` (stored `poller`) -- are the catalog's
(`model/standard_types.py`, with `Property` and `EventType` moved to `model/type_declaration.py` so the model stays
standard library only); the interface's `event_types` re-exports them, and a policy of one's own (the interface's
sketch, `tests/test_policy_plugins.py`'s) imports them from there. Gone, nothing calling them: `Policy.append` (and the
built-in's, `tables.append`), `TypeIds.text`, `groups.TYPES`, `history.merge`, `turns.turns_between`,
`render.render_full`, the built-in's `gatherers` and `log` arguments, `tools/log.py`. `GroupStore` and `GroupStores`
alias `GathererStore` and `Gatherers`. Stored names (`gatherer_guide`, `p_poller`, the tables) and every text a model
reads are as they were. Checked on a copy of the user's home: 1,900 model calls (each of 475 channels' last call, with
the limit it stated, none, 120k and 40k: cuts and left-out notes among them), read as `context_only` reads them, gave
the same contexts item for item (3.2 million items in 1,868 contexts), refs, basis, sizes and made items too, in the
same time run side by side; the 77 channels read most lately, read on the store itself nine times over, the
same, and as quick (best of nine summed 27.00 s before, 27.09 s after; median read 174 and 177 ms); and a build of
each kind -- an ordinary one, `limit`, `join`, and a `check` that built -- with a model answering from its prompt:
the 29 prompts, the 126 tasks, the cleaned messages, builds and verdicts stored, and the reads that took them up, the
same.

##### As built (22.3)

Landed 2026-12-02, live with `--all-services` (below). The log service and the agent service run on `utils/rpc` and
`core/services`; every process of a home is declared, and `galaxia start`, `status` and `restart` work from the list.

- **One `socket_path`**: core/home.py's, public (`socket_path(home, name)`: run/<name>, or galaxia-<hash>-<stem>.sock in
  the temporary folder where that is too long); core/services' is it, named.
- **The log service** (galaxia/core/log/service.py): its interface `galaxia/core/log/log.json` (log 2.0; its client
  generated beside it, log_client.py): open, declare, insert, withdraw, counts, body, query, follow (a feed), stats --
  its words, its refusals' words and its group commit as before. Its process is its own (not process.main): it listens,
  and tells each connection apart by its first line -- a hello is rpc's (the server adopts it), anything else is a
  client of before (JSON lines, log 1: `galaxia/core/log/legacy.py`, for one release, answered by the same service in
  its own lines, `ping`, `stats` and `follow` too). A write is an "inline" op (rpc's addition: run on its connection's
  reading thread as it is read) that hands its request to its database's writing thread and returns `later`: the
  thread that commits answers it (`Request.answer`, `fail`) -- no thread between, as before. Its arguments are its own
  to check (`check_args=False`), as they always were. Declared: Service "log", run/log.sock, no needs, restarted always,
  stop_order 1, its log logs/log-service.log. Its client (core/clients/log.py, the same names: Client.call, shared,
  follow, ping, wait_for, LogDown, LogRefused) is over rpc's client; a server of before that refuses its hello is
  LogDown, so a writer tries again; `follow` is told each change on its connection's reading thread (Link's `answers`),
  no thread between.
- **AgentAPI's definition** moved (git mv) to `galaxia/agents/protocols/agent_api.json` in utils/rpc's interface format,
  version 8.0 (protocol 7 before): its calls the interface's ops (`served`: false, `group`, `transitional` kept), the
  agent service's own ops beside them (group "service": `attach`, `leave`, `version`, and `listed`, a tell keyed by its
  url, the contributions' event of before), its services the interface's `callbacks` (contributions, application: each
  call back `<service>.<call>` on the wire, its `away` rule), its types as they were (a dataclass record `"class": true`;
  a dict record of before plain, rpc's default; enums `"class": true`; `frozen`, `tag`, `extra`, defaults kept).
  rpc's format and generator learned what it needed, each general: records and enums of a class of their own (the
  interface names its values module: model/plain.py's Base, plain, typed), parameters named alone (keyword-only),
  ops not served (declared, answered Invalid by the server itself), callbacks (a Protocol each), a TypeScript file of
  types alone (`{"file", "client": false}`: Chat's backend's agent_api.gen.ts), a TypedDict's number whole or not
  (`Number`), typing_extensions' TypedDict where it is installed. `api/definition.py`, `generate.py`, `calls.py`,
  `types.py` and the schema are gone: the generated `protocols/agent_api.py` is the wire's types (each the same as
  before: fields, types, defaults, frozen, tags, docs; the platform's OpenAPI schema and the page's types generated of
  it unchanged), the Handlers Protocol (AgentAPI), the services' Callbacks Protocols and the typed Client;
  `api/declared.py` reads each call's Python shape off them (what the loopback, the agent service and the call backs
  type values by); the Pydantic config of its records is the platform's (models.py). tests/test_agent_api.py holds the
  data to rpc's Interface and the generated files to the data (`--check`); tests/test_layers.py lets the application
  import the contract (galaxia.agents.protocols) beside AgentAPI.
- **The agent service** (galaxia/agents/service.py) serves agent_api.json with rpc's server once it is built, on the
  home's run/galaxia.sock: each AgentAPI call through `_call` -- its arguments named as declared (unknown: Invalid) and
  made their types again, unchecked otherwise as before (`check_args=False`), its answer plain (a feed's items each as
  it comes; cancelled, or its client gone, at its next item), an AgentAPIError its kind, message and details, any other
  error the kind "error" -- and its own ops. A connection's hello says its caller ("platform") and the services it
  answers; `attach` counts it and, an application's, tells it in order what was called back while none was connected,
  then answers {version (how far `rings` had gone, as the hello of before said it), supervised, started, home, pid}.
  A call back is `link.call` (rpc's addition: a request of the server's own, outside a request) over the newest
  application's connection. Declared: Service "agents", needs log, restarted always, a client of the supervisor's,
  stop_order -1, its log logs/agents.log; one process (it holds runners and terminals), its lock and pid file as
  before (api/daemon.py: paths, running, stop -- what wire.py had of the process). The platform's client (api/client.py)
  is the generated Client over its own link: connected again whenever the connection ends, reads asked again on the
  next (READS), `rings` across connections, `shutdown`, `serve_at` its own; its errors the agent layer's (a version that
  differs Mismatch, with how to go on). The loopback is the generated Client through JSON. `wire.py` is gone.
- **Declared at run time**: each hook relay a Service "hook-<port>" (the relay's command line, `answers` "port:<n>":
  ensured until its port takes a connection), what it is -- hook, upstream, port, log folder, options, trace root --
  its labels in the supervisor, by which a launch finds the live one; its record file only where no supervisor runs
  (a test's agent service alone, a harness run in a terminal of its own). `galaxia restart --hooks` declares again each
  relay the supervisor runs, one of before from its record (then removed). Each context source a Service
  "source-<app>" (`answers` "socket": it speaks the apps' protocol), ensured by the agent service's host, its token kept
  in its record while it runs as declared; one of before replaced. core/services' Service took `argv` (a command line
  of the process's own), `cwd`, `answers` ("rpc", "socket", "port:<n>", "none") and `more` (the supervisor's spec's
  other keys); `restart(service)` (the supervisor's restart with the declaration's spec, waited for until it answers;
  a pool stopped and ensured).
- **`galaxia start, status, restart`** (galaxia/cli/supervised.py): `declared(home)` -- log; agents and context, each
  needing log; web, needing agents (the platform's, `answers` "none": `_answers` looks that it is this home's) -- started
  in the order of `needs` (`start_all`: one of before replaced); `status` lists every declared service (one not
  running "absent"), the context pool's workers with the keys each holds and its requests in flight, the jobs running,
  the relays and sources, and anything held as before its declaration; `restart --log/--agents/--context/--hooks/--web`
  the same meaning, each from its declaration, the log service ensured first (one of before replaced: the first
  restart after this update replaces it, its writers of before going on through legacy.py). The five `ensure`s written
  by hand are gone (the log service's spec/ensure, supervised.py's agents_spec/web_spec/log_service -- the names kept
  for the tests' harness, made of the declarations -- hook_servers.py's own start, hosting.py's own start).
- **What survives the update**: the supervisor (untouched), the agents' processes (harnesses, their plugins: no client
  of the log or agent service), and, for the seconds of the update, the processes of before -- the agent service,
  the context workers, the platform, a job -- which write the log with the client of before: hence legacy.py. No module
  path a running process can start moved (the specs a supervisor holds name galaxia.core.log.service,
  galaxia.agents.service, galaxia.agents.context.legacy and .service, application_layer.server,
  galaxia.agents.context.hook_server.hook_server, galaxia_app.context_source, galaxia.agents.context.jobs): no
  forwarder. A platform of before cannot talk to the agent service of now (and the other way): `--agents --web`
  restart both.
- **rpc, made quicker on the way** (each measured against the protocols of before; every service gains): a body is
  ASCII JSON (`ensure_ascii`: the agent layer's answers 40% quicker to write and read than UTF-8 text); a header of
  plain values is written without the encoder, and read whole from one read where it came so; a request's stop is a
  flag; the text-key check skips what JSON holds as it is; the log service finds a database path it was given before
  without `realpath` (each request of before paid it).
- **The same answers**, on a copy of the user's home (VACUUM INTO and APFS clones, watches disarmed, the stub, one
  clone a side): AgentAPI's read calls as step 21's capture asked them -- each agent's session, covering, agent_now,
  has_calls, state and records, `galaxia actors list` and `coordinators` of each (546 agents), each group's events,
  tasks, finds, runs and app events, the home with and without the app records, 40 sessions' detail, events,
  transcript, history, bodies, parts, stored and picked events and reads, the settings, the plans -- asked of the
  platform's own client of the agent service over its socket, the service alone on the clone and its clock held while
  each call ran (the platform's services registered): origin/main fb83ff0a (wire.py's JSON lines) against this
  change (rpc's frames), 6,146 answers, 984 MB, byte for byte the same, the 92 refusals among them the same -- once on
  the first of these commits and again on the last. Chat's view of the 40 sessions (its backend in Node): 40 of 40
  the same.
- **No slower**, old and new interleaved A/B on clones of the copy and on scratch homes under their own supervisor
  (load 4.7-6.5, other sessions' work on the machine), medians:

  | what | old | new |
  |---|---|---|
  | the home read over the socket (home_agents with the app records, nothing kept, ~1 MB; 4 rounds of 7) | 6.83 / 6.73 / 6.78 / 6.77 s | 6.79 / 6.75 / 7.27 / 6.75 s |
  | the listing (sessions, 100 a round) | 8.84 / 9.23 / 9.29 ms | 8.82 / 8.79 / 9.29 ms |
  | agent_now (one agent, 300 a round; 40 agents twice: 11.6-11.9 s both) | 6.54 / 7.04 / 6.96 ms | 7.18 / 6.56 / 7.36 ms |
  | a page of 200 events (~445 KB, 100 a round) | 22.3 / 22.6 / 23.1 ms | 22.6 / 21.7 / 22.5 ms |
  | a small call (scopes, 300 a round) | 2.40 / 2.47 / 2.45 ms | 2.39 / 2.39 / 2.40 ms |
  | an event's insert through the log service, one writer (200 a round, 5 rounds) | 0.127-0.145 ms (0.141) | 0.136-0.144 ms (0.142) |
  | the same, 8 writers at once, each its connection (480 a round) | 1.09-1.15 ms (1.10) | 0.80-0.84 ms (0.81) |
  | an event stored as a hook stores it (the context service's insert) to the agent service's `rings` feed telling it, back to back (60 a round) | 1.57-1.67 ms (1.62; p90 1.80) | 1.57-1.66 ms (1.61; p90 1.80) |
  | the same, 50 ms between events (the CPU idling: 2.3 or 5 ms either side) | 4.75 ms (p90 6.97) | 4.45 ms (p90 6.80) |
  | a log service alone, 2,000 each: ping / insert / an insert to its follower told | 22 / 75-81 / 92-113 us | 20-24 / 70-75 / 85-107 us |

  The group commit is as it was (a batch of 4-7 requests under 8 writers, ~120 commits for 480 inserts). Before the
  quickenings above the log's insert was 10% slower (a second parse of each message, header and body) and a page of
  events 4% slower: hence them. A call answered on a pool thread (the log's `stats`) is 3-4 us slower than on its
  connection's reading thread, as the log service of before answered it.
- **The update rehearsed** on a scratch home (tools as 22.2's): main at fb83ff0a running -- the supervisor, its log
  service, agent service, context front and 4 workers, File activity's context source, a hook relay (codex's hook,
  started as today's agent service starts one through the supervisor, its record in run/hook_servers/), the platform,
  a stub agent in a terminal -- and a client of the log service of before (JSON lines) inserting every 0.2 s
  throughout; the checkout replaced by this change's commits, and `galaxia restart --agents --context --hooks --web`
  run from it (2.5-2.9 s): the supervisor and the agent's process the same, its terminal echoing before and after;
  the log service replaced first (one of before), then the agent service, the context pool, the relay (declared again
  from its record, the record removed; a launch of now finds it by its hook and upstream), the source (replaced by the
  host of the new agent service), the platform -- every one declared now, none left as before; the writer of before
  answered every insert (35-39 a run, none failed, one waiting 0.5 s while the log service changed hands); an event
  stored after through the context service; the page answering; `galaxia status` listing them.
- **Tests**: tests/test_log_core.py (the clients of before beside those of now: tests/log_before/, verbatim),
  test_rpc.py (inline ops answered later, ops not served, arguments unchecked, a client refusing a server of another
  major, calls back declared), test_daemon.py (the socket's errors by kind, feeds and their cancel, a lost connection,
  calls back with and without an application, versions that differ refused both ways), test_agent_api.py (the data
  held to rpc's Interface, the generated files to the data), test_galaxia_supervised.py, test_layers.py; pyright strict
  as before. The Python suite as CI runs it, 3,016 tests: all pass but WatchTest (FSEvents in the tool's sandbox:
  failing the same on origin/main here) and one of test_platform's CommandTest a run (its home removed while a process
  it started still writes: "Directory not empty", a test of its own each run, each passing alone); the context suite,
  948 OK; the TypeScript plugins' 46; Chat's backend's types, tests and build over its agent_api.gen.ts; the page's
  types generated of the server's schema unchanged (`pnpm gen:types`: no diff); pyright strict, 0 errors.
- **Live**: `update-platform.sh --all-services` -- AgentAPI's major changes (7, as the protocol of before was
  numbered, to 8), so the platform and the agent service restart together; the first restart replaces the log service
  (the clients of before answered meanwhile). update-platform.sh reads the protocol from the data's old path: it
  needs the new path and its `version` (the change is given with this landing's report), else it does not see the
  change and does not insist on --agents. Reload the page and the desktop window after.
- **Not done here**: the context model's jobs as context's `complete` (the phase table's last item): the agent
  service's `complete` still runs `galaxia.agents.context.home complete` as a process of its own, left to 22.4/22.6.
  `legacy.py` (the log's) goes with the context's after a release.

##### As built (22.4a)

The plan's 22.4 is three phases: **22.4a** the restructure (this: no change of behaviour), **22.4b** one API for agents
(`actors_op` gone, `galaxia actors` straight to the agent service, per-caller permissions, a message's sender as the
event's properties, the envelope read nowhere), **22.4c** what leaves the agent layer (view/work.py to Chat, the stream
hub and placement's app half to the platform, git_found.py to the file activity app, the replay tool, the `module:attr`
loader to utils). Landed 2026-12-02, live with `--all-services` (below).

- **The layout** (git mv, a renames-only commit first; then the content):

  | before | after |
  |---|---|
  | coordination/groups.py, store/groups.py, store/merged.py | organization/groups.py, members.py (a group's members: the log's `group` records read, the home's groups, the group a write runs under, `settled`, and the records' `insert`), merged.py |
  | coordination/scopes.py, store/scopes.py | organization/scopes.py, kept_scopes.py |
  | coordination/naming.py, reach.py, errors.py | organization/names.py, reach.py, errors.py; + roles.py (a coordinator agent's role record: `_role_payload`, `_role_in` of actors.py) |
  | view/agents.py, home.py, home_index.py, records.py, placement.py; store/agent_records.py, home_reads.py | knowledge/agents/ (the same names) |
  | state/step.py, follow.py, tail.py; view/status.py | knowledge/state/ (the same names) |
  | view/events.py, group.py, parts.py, calls.py, files.py, reads.py, tasks.py, work.py, watched.py; store/git_found.py | knowledge/history/ (the same names; work.py, git_found.py leave in 22.4c, watched.py for context/sources/ in 22.6) |
  | view/feed.py | knowledge/feed.py (the platform's in 22.4c) |
  | store/agents.py (table `sessions`) | runtime/agents.py: execution's (runtime/ and harnesses/ are execution until 22.5) |
  | store/db.py, store/log.py | db.py, log.py at galaxia/agents/: shared (below) |
  | service.py, api/daemon.py, api/environment.py, api/where.py | service/process.py (+ `__main__.py`: `python -m galaxia.agents.service` as every supervisor's spec names it), files.py, environment.py, where.py |
  | api/local/* | service/handlers/* (the same names) |
  | coordination/actors.py, messages.py, watches.py + store/watches.py, coordinator.md; view/actors.py, terminal.py, replay.py | service/actors.py, messages.py, watches.py (with its table: `add_watch`, `waiting_watches`, `drop_watch`, `mark_watch`), coordinator.md; listing.py, terminal.py, replay.py; + guide.py (the text a coordinator agent is told: coordinator.md filled with organization's `told`) |
  | api/client.py, declared.py, callbacks.py, loopback.py | protocols/agent_client.py, declared.py, callbacks.py, loopback.py |
  | api/__init__.py, api/protocol.py | api/__init__.py: AgentAPI's names for the application, and api/client.py, daemon.py, environment.py, local.py, loopback.py, where.py -- each the agent layer's names alone, no code (tests/test_layers.py) |

- **The interfaces** (protocols/): `execution.py` -- `Started` (the agents started here: `list`, `create`, `discard`;
  what organization and knowledge are handed), `Execution` (the runtime's registry as it is: send, stop, answer, type,
  resize, terminal, output, rename, put away, discard, reattach, detach, ...), `Runtime` (what execution knows of no
  one agent and does for the others: the harnesses, models, `has_calls`, `new_group`, `agent_env`, `tell_name` -- the
  harness's own store told a name, names.py's `in_store` before --, `record`, builds, jobs, saves, the settings, the
  platform's address); `organization.py` -- `Organization` (`group_changes`, `reacher`, `start_alone`, `put_scope`, the
  home's groups and each channel's, `runs_under`, `insert`, `settled`, names, scope names, `told`, `role`,
  `role_recorded`), `GroupChanges` (groups.py's Groups), `Reaching` (reach.py's Reacher), `Records` (what the reacher
  is handed of knowledge); `knowledge.py` -- `Knowledge` (32 reads: sessions, the home, an agent now, events, a group's,
  parts, files, the read log, tasks, state and changes, what an agent asks). The registry and organization's classes
  satisfy theirs as they stand; `runtime/part.py` (RUNTIME), `organization/part.py` (ORGANIZED) and `knowledge/part.py`
  (KNOWN) satisfy the rest with a table of each call's module function, looked up as the call is made -- called just as
  that function is (its arguments as given, a test's patch of it seen), which a class of delegating methods was not
  (its defaults passed on changed the call a fake took). pyright cannot hold a looked-up table to its Protocol:
  tests/test_agent_parts.py does (every call there, nothing more, each taking the parameters declared). The handlers
  reach the parts through service/handlers/parts.py's AgentParts (`execution`, `runtime`, `organization`, `knowledge`,
  `given()`); so do `galaxia actors`' actions (actors.py's Coordination: `runtime=`, `organization=`; listing.py and
  watches.py) -- service/ imports any part, but calls them through these.
- **What organization and knowledge no longer import of the runtime**: an agent's harness defaulted and an agent named
  by its id (`harness_of`, `aliases`, `named`) are model/agent.py's; SHOWN_SECONDS and what an answer became
  (`recorded`) model/ask.py's (the runtime's sessions.py imports the first; answers.py keeps its own copy of the second
  until 22.5); a coordinator agent's name with no scope model/scope.py's. Groups is handed execution's Runtime
  (`Groups(application, runtime)`: the agents started, a new group's context) and writes its `group` records itself
  (members.py's `insert`: the log's writer, as names.py writes `name`); the reacher is handed `Started`; reach.py names
  the coordinator agent's aliases (ALIASES), and how an agent is shown to another (`as_shown`) and an envelope read
  back (`unwrapped`) are the service's (listing.py, messages.py). The home read takes its sessions (`home(started,
  ...)`, `snapshot(started, ...)`: the table's `stored` where none runs, as the handler passes it), its coordinator
  names in its Given (`coordinator_names`: organization's, handed in with the follower and the titles), and the agent
  service waits out a change of groups around it (organization's `settled`). Organization's one import of the runtime
  left: SessionError, which CoordinationError is (22.5).
- **Decided here** (the plan did not say): `db.py` (agents.db's opener and its tables' declarations, each table its
  owner's -- `sessions` execution's, `scopes` and `merged_groups` organization's, `agent_states` and the home index
  knowledge's caches, `git_read` knowledge's until 22.4c, `watches` the service's) and `log.py` (the log's words: the
  record types, the channel's column, the SQL every reader of the log uses) are shared modules beside model/ -- every
  part reads the log, and knowledge/agents/log.py would have made organization, execution and context import knowledge;
  `galaxia.agents.api` stays the application's names (it imports only them and the contracts), each module of it
  naming the agent layer's own; the platform's client (protocols/agent_client.py) still finds and starts the agent
  service (service/files.py) and, in-process, builds the agent side (service/handlers): named, for 22.4b; History's
  tasks and the read log are read in-process as before (context/history.py's SQL), not asked of the context service:
  the same answers by construction, where the service would add a round trip and the answer's JSON (up to megabytes) to
  each -- 22.6, with History's tasks through `tasks`. Nothing needed a forwarder for a running process: no module path a
  supervisor's spec names moved (`galaxia.agents.service` is a package with `__main__` now), and the edit guard's path
  (runtime/edit_guard.py) is where it was.
- **The rules** (tests/test_layers.py): a part -- organization, knowledge, execution (runtime/, harnesses/), context --
  imports of the agent layer only model/, protocols/, the settings (context/settings/ until 22.6), db.py, log.py and
  itself (knowledge also the harnesses' classes); neither organization nor knowledge imports the runtime's sessions or
  registry; protocols/ the model alone (but the client's two, above); api/ names alone; service/ alone makes the parts.
  The imports across parts left, each named with its phase (PARTS_STILL_IMPORT, 51): context and the harnesses' hooks
  and adaptors each other's (24: 22.5, model_calls/), launching's and the runtime's use of the context code (12: 22.5 and
  22.6, claims), the runtime's of knowledge's records and organization's members and scopes (7: 22.5), organization's
  SessionError (1: 22.5), knowledge's of context/history.py (2: 22.6) and of organization's members (5: 22.6, the
  home's groups as settings/' and the group records read over the catalog).
- **The same answers**, on a copy of the user's home (22.3's tools: VACUUM INTO and APFS clones, watches disarmed, the
  stub, one clone a side; each side's agent service alone on its clone, its clock held while each call ran, the
  platform's own client of it over its socket): origin/main 9f3797bb against this change, every call 22.3 asked --
  each agent's session, covering, agent_now, has_calls, state and records, `galaxia actors list` and `coordinators` of
  each (546 agents), each group's events, tasks, finds, runs and app events, the home with and without the app
  records, 40 sessions' detail, events, transcript, history, bodies, parts, stored and picked events and reads, the
  settings, the plans -- and every agent's `list` (not all) and `show` of itself besides: 7,238 answers, 987 MB, byte
  for byte the same, the 92 refusals among them the same; and every agent's reach and `find` of itself (1,093 more),
  the same. Chat's view of the 40 sessions (its backend in Node, the platform in-process on each tree): 40 of 40 the
  same, the two files of them byte for byte.
- **No slower**, old and new on clones of the copy, each its own agent service and the platform's client of it over
  the socket (22.3's tools), the machine at load 5-7 (other sessions' work), medians:

  | what | old | new |
  |---|---|---|
  | the home read (home_agents with the app records, ~1 MB; 3 rounds of 7, interleaved) | 7.08 / 7.35 / 7.75 s | 6.97 / 7.17 / 7.87 s |
  | the listing (sessions, 546 agents; 200 a round, 4 rounds, the order alternated) | 9.12 / 9.12 / 9.08 / 9.18 ms | 8.82 / 8.86 / 9.05 / 8.83 ms |
  | agent_now (one agent; the same rounds) | 7.56 / 7.51 / 6.80 / 6.56 ms | 6.78 / 8.69 / 7.36 / 6.81 ms |
  | a page of 200 events (~445 KB; the same rounds) | 23.1 / 22.9 / 22.6 / 25.2 ms | 21.8 / 23.4 / 23.4 / 21.8 ms |
  | a small call (scopes; the same rounds) | 2.58 / 2.47 / 2.49 / 2.53 ms | 2.38 / 2.74 / 2.48 / 2.37 ms |
  | `galaxia actors list` (all) of an agent of the largest group, no follower (each read replays its group's states; 60 a round, 3 rounds) | 4.11 / 4.17 / 4.82 s | 4.18 / 4.39 / 4.18 s |
  | `galaxia actors coordinators`, the same | 4.19 / 5.07 / 5.15 s | 4.58 / 4.09 / 4.12 s |
  | the same calls in the answers' capture (both sides at once, states replayed once): list / coordinators / show | 0.564 / 0.557 / 0.579 s | 0.561 / 0.558 / 0.581 s |
  | the agent service's whole answer to `sessions` in-process (the call, made plain, its keys checked, framed) | 5.18 / 5.34 ms | 5.24 / 5.31 ms |

  The interfaces' tables cost a lookup a call (a dict and getattr, under a microsecond): the listing looks up
  knowledge's `session_of` once, not for each agent. pyright's strict typing of the moved loopback.py had put a `cast`
  -- a call -- in the check of every answer's keys, for each dict and list of it; its types are said in comments
  instead, and the check costs what it did. Run old-then-new, the listing had looked 0.3-0.4 ms slower; the order
  alternated, and each tree's client crossed with the other's service (200 a round, twice: old service 8.94 / 8.89 /
  9.04 / 8.80 ms, new 8.88 / 8.87 / 8.84 / 9.03 ms), it is not.
- **The update rehearsed** on a scratch home (22.3's tools): main at 9f3797bb running -- the supervisor, its log
  service, agent service, context front and 4 workers, File activity's context source, a hook relay, the platform, a
  stub agent in a terminal -- and a log writer of before (JSON lines) every 0.2 s throughout; the tree replaced by this
  change's commits and, before any restart, main's processes asked as the page and the agents ask them -- the home read,
  a key typed into the agent's terminal and echoed, `galaxia actors list` and `coordinators` from the agent's own
  environment, the sessions -- every one answered from what it had loaded (as while update-platform.sh builds the page);
  then `galaxia restart --agents --context --hooks --web` from it (2.7-3.1 s): the supervisor and the agent's process
  the same, its terminal echoing; every module path the supervisor's processes were started by (`-m`: the log service,
  `galaxia.agents.service`, context's service and legacy, the relay, the source, the platform) found in the new tree,
  before the restart and after; the edit guard's path the same; `galaxia actors list` and `coordinators` answering the
  same; an event stored after through the context service; the writer of before's 45-47 inserts, none failed; `galaxia
  status` listing every service as declared.
- **Tests**: tests/test_layers.py (the rules above, 34), tests/test_agent_parts.py (each interface held to what satisfies
  it; a patched call is the one made); the tests that reached the old paths reach the new (a group change's records
  faked at members.py's `insert`, a role record's read at roles.py's `recorded`, the instructions at guide.py, the home
  read given its sessions and its coordinator names). The Python suite as CI runs it, 3,023 tests (the context suite's
  948 among them): all pass but WatchTest (FSEvents in the tool's sandbox: failing the same on main here); the
  TypeScript plugins' 46; the page's types generated of the server's schema unchanged (`pnpm gen:types`: no diff);
  pyright strict, 0 errors over 160 files (136 before: protocols/' client, loopback, callbacks and declared are checked
  now, and typed for it).
- **Live**: `update-platform.sh --all-services`: the agent service must start again on the new layout (AgentAPI's
  version is the same, 8.0, so the script does not insist; the old agent service, the old platform and the context
  workers keep answering from what they loaded while the page builds, as rehearsed), and pyproject.toml changes (the
  pyright parts, coordinator.md's package) so Galaxia is installed again (the script does it). The supervisor and every
  agent's process go on. Reload the page after.

##### As built (22.4b)

Landed 2026-12-02, live with `--all-services` (below). One API for the platform and for agents: `galaxia actors` asks
the agent service itself, each op its own call, answered as the agent that asks; who a message is from is recorded as
it is delivered, and read as data.

- **The calls** (protocols/agent_api.json, AgentAPI 9.0: a call removed, so a major): `actors_op` is gone; the group
  "actors" ("What agents ask of one another") has `actors_list`, `actors_coordinators`, `actors_show`, `actors_who`,
  `actors_send`, `actors_new`, `actors_apps`, `actors_when`, `actors_watches`, `actors_unwatch` -- and the platform's
  alone, `actors_reach` and `actors_find`, what its own answers to the list's folders read -- each with its own typed
  answer (`ActorsListed`, `CoordinatorsShown`, `WhoChanged`, `ActorMessaged`, `ActorStarted`, `AppsOffered`,
  `Watching`, `WatchesKept`, `Unwatched`, `Reach`: `ActorsAnswer` gone; the same JSON). The interface's `callers` are
  two: "platform" (every call) and "agent" (the calls of the group "actors"); every op says which may make it, and
  utils/rpc refuses the rest ("<op> is not for agent to make").
- **One permission check** (service/callers.py): the agent service's rpc `caller=` reads a connection's hello --
  "platform", or "agent:<its id>" (the id kept on the connection), or none, which may only ask whether it answers (a
  ping: core/services' `ensure`, `galaxia status`); `_call` answers each call as its caller (`answering`), and
  each "actors" handler takes its asker from `asker(actor)`: an agent caller's own id -- an `actor` naming another
  refused, "an agent asks as itself" -- the platform's, the `actor` it names. Whom an agent may list, show or message
  is organization's reach, as before: the refusals are today's words. Who the caller is stays as its hello says it
  (step 19b's TODO), and this is its one place.
- **`galaxia actors`** (galaxia/cli/actors.py) connects to the home's agent service (core's home.py `agents_socket` of
  GALAXIA_HOME, else ~/.galaxia: every agent since step 21 has GALAXIA_HOME, GALAXIA_AGENT and GALAXIA_PLATFORM)
  over the generated client, its hello `agent:<id>` (the id as before: the harness's session, else GALAXIA_AGENT,
  else `--as`), and calls the op. Its text is printed as before, by the same function, of the same answers. The
  list's folders are the platform's (DESIGN.md, "Folders out"): `save`, `unsave`, `folders`, `folder`, `move`,
  `alone` still ask the platform (POST /api/actors/<op>), which asks the agent layer `actors_reach`/`actors_find` for
  the asker. An agent service of before (AgentAPI 8: an update's minutes between the checkout and the restart)
  refuses the command's hello; the command then asks the platform of before, as it did. A sandbox that keeps the
  command from the socket (Codex's) is said at once, with the way around it; an agent service restarting is waited
  for 5 s.
- **What the platform keeps of the agents shown** -- each actor's folder in `list` and `show`, an app's own agent's
  app, where a new actor goes -- the platform once added on its way back; the agent service asks it now, as its
  application, through calls back beside `saved` (model/ports.py's Application, agent_api.json's callbacks):
  `marks(group)` (what it shows of each agent in the fields the agent layer leaves it: listing.py's
  LEFT_TO_APPLICATION, the folder), `app_agents()` ({agent: {name, label}}, of the apps the host runs), and for
  `actors_new`, `place(asker, place, group)` before it starts (its group, and what it does once started -- refused in
  the list's words for a folder or group the asker may not name, nothing started) and `placed(asker, agent, group,
  then)` after (filed, the coordinator agents' scopes following, the pages told -> `{saved, folder}`). The agent layer
  names no folder (tests/test_layers.py, as "Folders out" decided): `place` is the application's own name of where,
  `then` opaque. With no platform connected, `marks` and `app_agents` answer their last (none: nothing), `place`
  nothing (a `--folder` then refused), `placed` waits for the next platform.
- **The platform's /api/actors/<op>** answers its own ops, and passes the agent layer's on -- each its own call, made as
  the platform for `actor`, the older `{<app>: true}` and `--branch`/`--approve` refused as before -- for one release:
  a `galaxia` of before (and the tests' own clients) asked them there. Delete it with legacy.py's.
- **Who a message is from** (decided here: a record beside the message, not a property of the harness's own event).
  The user-message event is the harness's hook's, made of the model call's request; the hook knows nothing of who
  typed what (pi's and opencode's in the agent's own process), and the relay restarts on its own. So the runtime, as
  it delivers (execution's `send` given `sender`: model/sender.py's Sender -- `from` "actor" | "coordinator" |
  "update", the sender's `id`, `name`, a coordinator agent's `over`, news' `how` and `watch`, the message's own
  `text`), keeps the runtime's record `delivered` {text, sender, at, cid} in the receiver's channel beside
  `chat_sent` (a record type of its own: the catalog's RUNTIME_ACTIONS, read by type, a few hundred in a home where
  `chat_sent` is thousands), and keeps the sender with the pending send (AgentNow's `sent`). A message is known by its
  record by its words (spaces as one) in its channel: the same words, the same envelope, the same sender. Readers:
  - knowledge: `senders.py`, the agent layer's one reader of the envelope (`opened`, ENVELOPE, UPDATE: messages.py's
    `opened` and patterns moved here), used for a message with no record (delivered before step 22.4b);
    `deliveries`, `sender`, `senders_of`. An events page gives each user message's first part of the user's words
    its `sender` (AgentAPI's Part: a field added), and Knowledge's `senders(group, asked)` the home's `asked`'s.
  - `galaxia actors`: `list`'s and `show`'s "(from ...)" and a watch's "It was asked:" from the sender
    (messages.py's `unwrapped(text, sender)`), never the words.
  - Chat: its backend's store keeps each user message's `sender`, its turns, the messages written while one ran, the
    opening and what waits carry it (`delivered` records by cid and words for one not stored yet: view/senders.ts),
    the platform's schema says it (Turn, UserMessage, Opening, Waits: `sender`, the agent API's Sender), and the
    panel's Bubble draws a message between actors from its `sender` alone -- the panel reads no envelope (the host's
    `envelope` gone). Chat's kept views are read again once (FORMAT 3), so a message of before says its sender too.
  - the built-in policy (read/visibility.py): another channel's user message its `delivered` record names (its words,
    else its text) is no request of the user's; one with no record -- events before step 22.4b -- by
    `unshared_openings`, as before (`unshared_openings` empty still shows every one). It reads the records as it
    reads the group and role records (its `reads` declares DELIVERED), and imports nothing of knowledge; it keeps
    those it has read between reads, by the store's file, and reads those stored since alone (889 records, read whole,
    took 15 ms a read; kept, 0.06 ms).
  The envelope's words -- what the receiving model reads -- are messages.py's as before; `sender_of` and `news` say
  what each says, which tests hold to knowledge's reading of it. Left reading words: the Sidebar's list line of what
  an actor was last asked (@galaxia/ui's envelope.ts on the home's `last_user_message`), outside this step's readers.
- **The platform's client is the service's** (service/client.py, from protocols/agent_client.py: it finds the agent
  service, starts it and, in-process, builds its handlers): protocols/ imports the model alone, CLIENT_STILL_IMPORTS
  gone. `galaxia.agents.api.client` names it as before. An in-process platform (the tests') serves its agent layer on
  the home's socket for its agents' `galaxia actors` with process.py's `serve_here`.
- **Knowledge's reads of the records** are kept too, by the log's file (senders.py's KEPT): a page reads the records
  stored since the last (read whole each page: 5 ms a page with 889 of them in the user's 3.7 GB log; kept, within
  the noise).
- **The same output**, on a copy of the user's home (22.3's tools: VACUUM INTO and APFS clones, watches disarmed, the
  stub; one clone a side; each side's own agent service, its clock held, its platform in the driver's process with its
  routes served -- origin/main da2e0465 against this change):
  - `galaxia actors` run as each agent from its own environment (GALAXIA_AGENT, GALAXIA_PLATFORM, GALAXIA_HOME), by each
    tree's own command (main() in-process, its clock held): `list` of all 546 agents, and of 40 sampled agents
    `coordinators`, `show` (itself, another, `coordinator`), `--all`, `who` (two files), `apps`, `watches`, `folders`,
    the --json of `list`, `coordinators`, `show`, `apps`, `watches`, and the refusals (an actor named that is not
    there, a send to oneself, `unwatch` of none, `--with` none, a harness that is none): 1,506 cases, exit code, stdout
    and stderr byte for byte the same (281 refusals among them; 94 of the lists with a folder's mark, 93 with an app's
    agent, 529 with a message from another agent as what an actor was last asked). And what changes something, on
    clones of their own (no live updates): `send`, `when`, `watches`, `new --cwd`, `send coordinator`, from an agent of
    each of three small groups -- 15 cases the same but the id of each new actor, and the 7 messages typed into the
    stubs' terminals (bracketed pastes) the same text.
  - AgentAPI's answers for every other call 22.4a asked (the platform's own client of the agent service; its
    `actors_op` cases now the platform's `actors_reach` and `actors_find`): 6,066 answers, 986 MB, byte for byte the
    same once each events page's `sender` is taken out -- 8 of them, each what the envelope of its message says
    (knowledge's reader: a copy has no record yet) -- the 12 refusals the same.
  - Chat's view of the 40 sessions (its backend in Node, the platform in-process on each tree): 40 of 40 the same with
    each `sender` taken out; 78 of their 468 messages carry one, exactly those whose words the panel of before read as
    an envelope, the same sender.
  - The policy's contexts (Manager's read on a read-only overlay, 22.6's tool; both trees on one clone): 120 reads -- the
    last of 90 channels sent messages by other agents and of 30 others, 157,482 items -- the same item for item, refs,
    basis, tokens, budget and made items: on the copy (no record: the openings test), and on a clone given a
    `delivered` record for every one of its 889 messages from other agents (the old tree by their openings, the new by
    their records): every context the same. Again once rebased on 22.6's context internals (089d18ba against this
    change, a new copy, 30 reads: the last of 20 channels sent messages by other agents and of 10 others, 13,115
    items): every context the same.
- **No slower** (old and new interleaved or side by side, the machine at load 8-12 from other sessions' work, medians):

  | what | old | new |
  |---|---|---|
  | `galaxia actors` in-process, each case of the 1,506 above (both sides at once, states replayed once) | 621.5 ms | 608.5 ms |
  | ... `list` of the 546 agents | 635.5 ms | 619.5 ms |
  | `galaxia actors list`, as a shell runs it (a process each; old through the platform, new straight), an agent of a small group (6 rounds) | 1.75 s | 1.55 s |
  | ... `coordinators` / `show` itself | 0.89 / 0.79 s | 0.81 / 0.69 s |
  | ... an agent of the largest group (no follower: each read replays the group's states) | 20.9 / 22.8 / 31.3 s | 21.2 / 22.2 / 20.8 s |
  | the home read in-process (home_agents with the app records, 5 a side, side by side) | 56.1 s | 56.5 s |
  | agent_now over the socket (300 a round, 4 rounds) | 8.63 / 7.80 / 8.92 / 8.19 ms | 8.03 / 9.39 / 9.31 / 9.50 ms |
  | the listing (sessions, 100 a round) | 9.51 / 9.22 / 9.60 / 9.68 ms | 9.62 / 11.02 / 9.68 / 9.65 ms |
  | a page of 200 events over the socket (100 a round) | 26.4 / 24.6 / 24.5 / 26.1 ms | 26.4 / 27.7 / 29.1 / 25.2 ms |
  | a page of events in-process (200 of an agent's user messages; 200 of everything: 100 each, 3 rounds alternated) | 34.6 / 31.6 / 32.6; 12.8 / 12.9 / 12.7 ms | 33.2 / 33.3 / 33.2; 12.1 / 12.3 / 13.4 ms |
  | the same on the clone with a record for every message from another agent (new only: its read of them) | -- | 35.8 / 34.6; 15.3 / 14.3 ms |
  | the policy's read of the records, 889 of them (kept between reads; whole, once a worker) | -- | 0.06 ms (15 ms) |
  | the policy's context, 20 reads (Manager's, on the overlay of the clone with the records; alternated new, old, new, old) | 70.6 / 70.4 s | 71.9 / 70.4 s |
  | ... 30 reads on the new copy, rebased on 22.6 (each read's best of 3; alternated old, new, old, new) | 6.77 / 5.87 s | 6.01 / 6.09 s |

  The command is quicker where the platform no longer stands between (a process each, a small group: 0.1-0.2 s); in
  the largest group each read is the group's states replayed (as 22.4a measured), the same either way.
- **The update rehearsed** on a scratch home (22.4a's tools): main running (089d18ba: 22.4c's first part and 22.6's context internals in) --
  supervisor, log service, agent service, context front and 4 workers, the platform -- with two stub agents in
  terminals; the first one's shell (its environment as the runtime gives it) ran `galaxia actors list`,
  `coordinators`, `--json list` and `send` (to the second) before, with the tree replaced by this change's commits but
  main's processes running (the new command refused by the agent service of AgentAPI 8, through the platform of
  before), and after `galaxia restart --agents --context --hooks --web` from the new tree (2.5 s): every one exit 0,
  the same text but what changed between (the second agent's status, running once messaged), each message typed into
  the second agent's terminal in its envelope; the supervisor and both agents' processes the same; every module path
  the supervisor's processes run by found in the tree before and after; after, the `delivered` record of the message
  in the second agent's channel, its sender the first agent; `galaxia status` listing every service as declared.
- **Tests**: tests/test_daemon.py's CallersTest (an agent's calls alone, each as itself; the platform names its asker;
  a hello naming another caller refused, one naming none only pings), tests/test_local_api_agents.py's
  ActorsCallsTest (each call coordination's, as its asker; where a new actor goes the application's; an app's own agent
  named by its app), tests/test_senders.py (a message by its record, else its envelope; the home's `asked`; what the
  envelope says is the sender recorded), tests/test_platform_sessions.py (the runtime records `delivered` for a
  sender alone), tests/context/test_core.py (a message known by its record whatever its words; none shown with
  `unshared_openings` empty), tests/test_platform_coordination.py (every delivery's record what its envelope says; the
  command straight to the agent layer -- an in-process platform's served at the home's socket -- through the platform
  for an agent service of before; a sandbox said at once; none answering), Chat's panel (a message drawn from its
  sender, never its words), test_layers.py (protocols/ the model alone; `galaxia actors` may import the contract and
  utils). The Python suite as CI runs it: 3,037 tests, all pass but WatchTest (FSEvents in the tool's sandbox, as on
  main) and, at load 12, tests that wait on a timer (each passing alone); the context suite's 949; the TypeScript
  plugins' 46; every front-end package's typecheck, lint, formatting, tests and build (Chat's backend 35, its panel
  215), the panel kit's and the Node SDK's checks, `pnpm gen:types` (its types regenerated: the schema's Sender, and
  AgentAPI's docs naming knowledge's modules); pyright strict, 0 errors.
- **Live**: `update-platform.sh --all-services`, as the script stands: AgentAPI's major changes (8 to 9) and a module of
  the agent service moves (protocols/agent_client.py), so it insists on --agents; the agent service and the platform
  restart together. Until then -- the page built after the checkout moves -- agents' `galaxia actors` is the new command
  against the old agent service, which refuses it: it asks the platform of before, as rehearsed. Chat's kept views are
  read again once (its FORMAT), each agent's first open after the update a cold read. The supervisor and every
  agent's process go on. Reload the page and the desktop window after.

##### As built (22.4c, first part)

Three of the things that leave the agent layer, out; no change of behaviour. Landed 2026-12-02, live with
`--all-services` (below). The rest of 22.4c (view/work.py to Chat, the stream hub and placement's app half to the
platform) is its second part.

- **Which files git commands changed** -- the cache of it (agents.db's `git_read`, `git_found`), what a process holds
  of it, its rules -- is galaxia/utils/files/git_found.py (git mv from knowledge/history/), a plain library that knows
  neither the log nor agents: `git(db, top, find, mark, kept)` gives what is held of the database `db`, else what is
  kept of it (`load`), read on by the reader's `find` from the row it was read up to, what it found kept with the rest
  (`save`); `Kept` is the reader's database (`reading`, `writing(timeout)`), the two tables made in it at their first
  write (`CREATE TABLE IF NOT EXISTS` in the write's transaction); `forget(db)` for a reader that put rows in below
  its newest (a replay's) or a test's platform started again; RULES, KEEP_ROWS, WAIT and NO_GIT as before. Knowledge
  still reads the records -- calls.py's `git` finds the calls that ran git (each channel's harness's rules) and what
  the touches say git did (`_git_near`, `_git_far`, GIT_FAR, `mark`: the log's SQL) and hands that in, as it hands
  who.py the file records -- and gives agents.db as where it is kept (calls.py's KEPT, db.py's openers and timeouts).
  The tables keep their names, columns and keys, so the live home's rows are read as they are; db.py no longer
  declares them (OWNERS, TABLES) and says whose they are. tests/test_layers.py: knowledge's history/ may import
  galaxia.utils.files.git_found (FILES_READ_BY). *Not the file activity app*, as the plan had it: the one reader is
  AgentAPI's `events` with a session's directory (a file touch's `reading`: Chat's Files view, `galaxia actors show`'s
  files changed), answered in the agent service's process; the app is a context source, a process of its own whose
  protocol has no call the agent service could ask, and for the app to work it out would be to record it -- the
  records, and with them `events`' answers, would change: a change of behaviour, for a later step if wanted. *Nor the
  log's reading with it*: a utility knows nothing of the log (galaxia/utils/'s rule), so that SQL stayed knowledge's.
- **The replay tool** is a developer's tool, tests/probe/replay.py (git mv from service/): `python tests/probe/replay.py
  [--home H] [--group G] [--show N]`, this checkout's galaxia first on sys.path; tests/test_state_follow.py's ReplayTest
  imports it from there, and tests/test_layers.py's three exceptions for it (its own follower; its read-only guard's
  patches of the store and of sqlite3.connect) are gone.
- **The `module:attr` loader** is galaxia/utils/imports.py (git mv of context/imports.py; standard library only):
  `split(spec, last)` ("module", "attr", at the first colon or the last), `load(spec, paths, last)` (the module
  imported, each path first on sys.path, the attribute read off it), `module(target, folder, name, keep)` (a dotted
  name imported, or a .py file run as a module of its own, put in sys.modules first with `keep`), `file_path`,
  `on_path`, and `call` (a factory called with as many arguments as it takes). Its users: the context's factory
  (context/service.py's and jobs.py's `--factory`) and the harnesses' (launching.py: a harness of one's own, `class =
  "file.py:Class"` or "module:Class"; an adaptor's declarations; and the spec splits of `_named_file`, `is_typescript`,
  `resolve_adaptor`). It raises what importing raised, and each caller says it in its own words as before. Left, each a
  copy to fold in once the files are free (others were editing them): the policies' and the context model's
  (context/home's `_load`: a plugins/ file kept in sys.modules as ag_plugins.<stem>, or a module; its split in
  settings/context.py's `class_of`, whose package imports of Galaxia the model alone, test_settings_files), the hook
  relay's `load_hook` (context/hook_server/: its paths put first the other way round, the last of them first),
  context/calls/adaptor.py's `load_adaptor`, and the application's: a context source's class (the SDK's
  galaxia_app.context_source `load`, a package of its own) and an app's backend (application_layer/server/app_host.py's
  `_import`, a package made of the app's folder). service/__init__.py's list still names the replay tool there (22.4b's
  file at the time).
- **The same**, on clones of a copy of the user's home (22.3's tools: each side's agent service alone on its clone,
  its clock held while each call ran, the platform's own client of it over its socket; the live home's git rows keyed
  to each clone's log): origin/main 7595f81f against this change, every call whose answer holds files touched or reads
  the harnesses' classes -- the harnesses, the start options, the settings, the sessions, the models, the home, and of
  80 channels (the 20 with the most touches, 40 at random, 20 where git changed files) every touch, 2,000 a page with
  its session's directory (89,214 touches: 13,945 with git's changes beside them, 48,142 in work trees git made), the
  first 200 events with that directory, and `galaxia actors show` of itself; `writers` of every session's directory --
  272 answers, 111 MB, byte for byte the same (but `kept`, the moment each run's own agent service marked a session it
  found, as 22.3 compared it). The live home's kept rows read by each tree's code: the same 68,033 (2,615 calls, 65,168
  files changed, 250 work trees, read up to row 843,455). Its git tables emptied, the whole log read again by each
  tree and kept: the same found and the same 68,033 rows kept, then read back as kept in a process of its own, the
  same again; the read from nothing 38-64 s either way, both trees taking turns on one clone (old 64.0 / 38.7 / 38.1,
  new 60.6 / 43.7 / 29.8; load 10), the read back as kept 0.1-0.4 s. Every loader asked old and new the same 41 things
  -- a harness's class of one's own by 12 specs good and bad (no colon, no file, a file that raises, no such class,
  "a:b:C", ~), the harnesses named in config.toml, adaptors' declarations, the specs' splits, the context's factory
  (`--factory` in a worker and in a job's own process), a policy from settings (a plugins/ file, a module, a bad
  module, no such class), File activity's context source -- and each gave or said the same.
- **Tests**: tests/test_platform_files.py (what git did, kept for a platform started again: the library's `forget` for
  a restart, its RULES), test_platform_store.py (every table the agent layer makes declared: the git tables no longer
  among them), test_state_follow.py's ReplayTest (the tool from tests/probe/), test_layers.py, tests/context/
  test_layout.py; the replay tool itself, old and new on a clone of the copy (`--group`): the same lines, nothing
  written. The Python suite as CI runs it, 3,023 tests: all pass but WatchTest (FSEvents in the tool's sandbox) and the
  25 that need the page and panels built (`page_build`, which CI runs first; failing the same on origin/main's tree
  unbuilt); pyright strict, 0 errors over 160 files (galaxia/utils/imports.py and files/git_found.py checked now;
  service/replay.py and knowledge's git_found.py no longer in the agent layer).
- **Live**: `update-platform.sh --all-services` (the agent service at least: knowledge's reading and launching.py are
  what it loaded), or at the next update -- no answer changes meanwhile. No module path a supervisor's spec names
  moved, and nothing running imports the ones that did lazily but at its start (a context worker its factory, a job
  its own process: each of the new tree); the agent service of before imports the git cache's old module with the
  first events it reads, so a move or a merge, which imports every table's owner, finds it loaded. The live home's git
  rows are read as they are: nothing to move, no first read again.

##### As built (22.4c, the rest)

The rest of what leaves the agent layer, out: how an avatar acts a call out, to Chat; the page's stream hub and which
group each app instance sits in, to the platform. Chat's views and the page the same. Landed 2026-12-02, live with
`--all-services` (below).

- **The kind of work a call does is Chat's backend's** (knowledge/history/work.py gone): apps/chat/backend/src/view/
  work.ts's `doing(action, view, writes)` -- work.py's, ported -- and shell.ts, the shell reading it needs ported from
  galaxia/utils/files/shell.py: `simpleCommands` (`simple_commands`: heredocs taken out, a line at a time, the fd of
  `2>` dropped, kept by command) and `shlex` (Python's shlex, posix, punctuation `;&|<>`, split at whitespace, no
  comments: its state machine as CPython 3.13 has it -- a quote not closed, a backslash at the end, null), Python's
  classes of characters said as its `re` has them (`\w` a letter, a number or `_`; `\s` Python's 29; `str.isdigit`
  Nd and the 128 more). Chat's backend works it out as it takes each event in (agent.ts's `#lean`, `#reply`:
  work.ts's `doings`), from the call's own parts -- its `action`, its view's `shape` and `command` -- its command read
  whole where the page's preview cut it (`source.body`, as `#lean` already reads a cut list or a test run's output):
  each source of Chat's (keep.ts's, driver.ts's) reads them ahead, with the page that cut them, side by side
  (work.ts's `commandsFirst`: the platform answers each app's call on a thread of its own, the agent service each
  request), one round trip among them rather than one after another as the events are taken in. A part of an agent
  service before (an update's minutes) carries its own `doing`, which it keeps.
  *What only Python can say*: a shell command whose programs are all Python scripts is an edit when it says it changes
  files -- shell.py's `shell_changes`, which reads a script (`python - <<EOF`, `python -c`) with Python's own `ast` for
  the files it opens to write, `write_text`, `shutil.copy`, a helper of its own... (`python_changes`): 2,989 of the
  home's 51,182 shell commands turn on it. A parser of Python in TypeScript was not the way; **AgentAPI says it, as a
  general read**: a shell call's part carries `writes` -- the files its command says it changes (the library's
  `says_writes`, read from no directory: each as the command names it, a relative one from where it ran; none where it
  says none) -- calls.py's `writes`, kept by command (lru 4,096), put in by events.py's `_read` where `doing` was. Any
  reader may use it (what a command changes, at a glance); Chat reads only whether there are any.
- **AgentAPI 10.0** (protocols/agent_api.json; a field and a parameter removed: a major): a part's `doing` gone,
  `writes` added; `home_agents`' and `snapshot`'s `app_record_types` gone, and with them each group's `app_records`
  (GroupRecord) and the type AppRecord. The app interface's `events` says `writes` (its doc; Chat is the only app that
  read `doing`); the page's types regenerated.
- **Which group each app instance sits in is the platform's**: knowledge/agents/placement.py keeps its agents' groups
  (`groups`, `changed`, `members`, `alone`) and reads only `group` records; its `apps`, `instances`, the `app_opened`
  and `app_regrouped` reading go, with agents.py's `app_records`, home_reads.py's `app_records` and AppRecordRead, and
  home.py's grouping of app records by placement. The platform reads its apps' notifications and where each sits
  itself -- app_notices.py's Kept, from the host's records through AgentAPI's `app_events` -- as its server already
  did between reads; now for a home read whole too (views/home.py's `notices_of`: a home with no server's Kept, the
  tests', `galaxia --out`'s snapshot). A group's log was read -- where the page lists its apps -- by the home's log
  being there and the group not refused (app_notices.py's `logs_read`: the marker `app_records` was), its `apps`
  beside its agents where `app_records` was. *The data*: the placements are the app host's records (`app_opened`,
  `app_regrouped`) in the log, which the platform writes and its host has always read itself (app_host.py's `_load`):
  the platform reads them where they are -- nothing copied, no second place for a release.
- **The page's stream hub is the platform's alone**: knowledge/feed.py keeps the agent layer's own change feed -- the
  Hub every change is rung on (counted, told to the agents kept between reads and the call log's cache, and to the
  state follower), the log service's feed, the context service's, the fallback check -- and loses the streams'
  Watch, `watch`, `drop` and `shown`, which only the platform's hub (application_layer/server/hub.py, since stage 7a
  what `/api/stream` waits on) served; that hub is rung by these changes as AgentAPI's `rings` brings them (service/
  handlers/rings.py's RingsHub), unchanged. Its tests: the streams' on the platform's hub (test_platform_live.py's
  HubTest), the agent layer's feed held to what it rings (its followers, the fallback).
- tests/test_layers.py: what left stays out (no work.py nor a part's `doing` in the agent layer, no stream in its feed,
  no module reading `app_opened` or `app_regrouped` but the catalog). There were no named "leaves in 22.4c" exceptions
  left for these (22.4a's PARTS_STILL_IMPORT names placement.py's import of organization's members, the half that
  stays, 22.6's).

- **The same**, on clones of the shared copy of the user's home (APFS clones, marked a copy: the stub for every harness;
  watches disarmed; one clone a side), origin/main e18670d2 against this change:
  - *Chat's views of the 40 sessions* (the 8 longest, 32 at random; its backend in Node, each side's pages answered by
    its own agent layer, as tests/chat_backend.py does): 40 of 40 the same, in each of two rounds. Their 403 turns show
    every kind -- the newest call ended an edit 120 times, run 92, search 74, read 30, test 22 (8 failed), ship 16, wait
    11, team 5 --, the 40 sessions' 16,578 calls among them 13,337 shell commands -- 2,096 whose kind
    turns on what a Python script writes (`writes`), 332 a page's preview cut (read whole) -- and 9 asks, 8 of the web,
    535 subagents, 651 edits, 629 reads.
  - *Chat's views as the page gets them* (GET /api/chat's path: the app host asking Chat's backend, its own Node
    process of each tree's build, which reads through the system tier; the 40 sessions, each opened cold, then again):
    the same, old and new, in each of 4 runs -- but one view of the old's first, no answer within 300 s.
  - *Every call of the home*: the 128,723 calls of the copy's log, 51,194 of them different (action, view) -- the
    port's kind against work.py's, each with the agent layer's `writes`: every one the same (8,292 read, 15,884 search,
    13,631 run, 3,672 test, 7,788 edit, 298 wait, 2 team, 1,627 ship, by distinct call), and the simple commands of
    each of the 51,182 shell commands among them the same as shell.py's, word for word; and 99,627 random commands
    made of what trips a shell reading (quotes, escapes, heredocs and `<<-`, fds, `&>`, NUL-less Unicode, `\u2028`,
    `\x1c`, ...): their simple commands, and their kind, the same as shell.py's and work.py's.
  - *The page's home read* (the server's `read_home`, ~1 MB, as `/api/home` answers it): the same but `kept`, the
    moment each run's own platform marked the sessions it found as it started (22.3's rule) -- the apps' notifications
    of the 12 groups the same, by the platform's reading alone. *Where each app sits*: the agent layer's placement
    (old) and the platform's reading (new) of the copy's records the same, 185 instances in 8 groups.
  - *AgentAPI's other answers* (22.4b's capture, through the socket, each side's agent service on its clone: 5,964 calls
    of 35 kinds, 236 MB of answers): 5,962 the same byte for byte, once what this change took out (1,924 parts'
    `doing`, the 12 groups' `app_records` of `home_agents`) and put in (103 shell parts' `writes`: each the library's
    `says_writes` of the part as answered, from no directory -- or, for the 14 whose command the preview cut, of the
    command whole, as the log has it) is set aside; the 13 refusals the same; `writers` the same but the order of its
    files (a file under two of the folders asked is named from each, and which comes first follows Python's string
    hashing: the old tree's own answer is in another order under another PYTHONHASHSEED); `home_agents` with
    `app_record_types` refused by the new client, the parameter gone.
  - *The page's stream* (`/api/stream`, on a scratch home of each tree's, under the supervisor as `galaxia start` runs
    it: two streams, the home's and an agent's, for one script -- an agent started, at work through a recorded session's
    events, asking and answered, idle; an app opened with it, and the agent moved to another group, its app with it):
    the same messages in the same order, 42 and 48 (once each run's own ids, times, folder and the hello line an avatar
    picks by its id are set aside). The move is refused on both trees -- main's platform finds the task's rows in the
    group they go to (`UNIQUE constraint failed: tasked`) after the agent layer moved the agent and the app was
    regrouped -- and its messages, the same on both, are what the stream says of it.
- **No slower** (old and new on clones of their own, interleaved old, new, old, new; the machine at load 7-8 from other
  sessions' work; medians):

  | what | old | new |
  |---|---|---|
  | Chat's views of the 40 sessions (its backend in Node, in-process: each side's pages, its bodies read whole where asked; 2 runs of 2 rounds) | 22.6 s (125 ms a view) | 23.3 s (128 ms a view) |
  | the page's home read (the server's `read_home`, in-process, no follower: each read replays every agent's state; 5 a run, 2 runs) | 26.5 s | 25.1 s |
  | the agent layer's home read (`home_agents`, the same) | 25.2 s | 26.8 s |
  | a Chat view through GET /api/chat's whole path (above; the server not live, a view 15 to 90 s on this home either side: what Chat's backend waits on, not its own work; medians of 2 runs, cold / kept) | 64.2 s, 47.6 s / 45.6 s, 67.7 s | 42.6 s, 48.0 s / 44.1 s, 42.3 s |
  | the agent layer's pages of events: the 8 longest sessions read whole, 200 a page with the preview (1,296 pages, 22,960 calls: `doing` old, `writes` new; 2 runs of 2) | 26.2 s (29.3 / 25.4, 27.1 / 24.9) | 25.6 s (26.3 / 26.0, 23.9 / 25.2) |
  | the platform's part of a home read (the server's Kept brought up to date and the application's own folded in; 300 a run) | 2.16 / 1.91 ms | 2.32 / 1.94 ms |
  | an event stored to the page's stream's next message (30 a run) | 44.4 ms | 41.7 ms |

- **Tests**: Chat's backend's work.test.ts (a tool call's kind by its action and shape, a shell command's by what it
  runs -- a script that writes files by its `writes` --, a command cut by the preview read whole, simple commands as
  Python's shlex reads them; tests/test_platform_work.py's cases, which go with work.py); tests/test_platform_files.py
  (a shell call's `writes`, from no directory; CallKindTest: each harness's tools' action and shape, what Chat reads
  the kind from); test_platform_views_home.py (the agent layer's home has no app records; the platform reads where
  each app sits and its notices; a group's apps beside its agents, none for a group not read nor in a home with no log
  yet), test_app_notices.py (KeptTest: `logs_read`, a home with no log), test_platform_groups.py (an app's
  notifications listed where it moved, read on and read whole the same), test_platform_live.py (the streams' hub the
  platform's; the agent layer's feed held to what it rings: the context service's feed, the fallback, an ended
  process), test_layers.py (above), test_agent_api.py, test_loopback.py, test_home_db.py; and where a home is assembled
  with its notices given (test_app_host_served.py, test_platform_sessions.py) and the agent layer's home read with no
  app records (test_local_api_organization.py). Run on this change rebased: the 28 modules of tests/ these touch (788
  tests), Chat's backend's tests (39), typecheck, lint, format and build, its panel's (217), the page's types
  regenerated with no change, the kit's and the Node SDK's calls checked, `pnpm lint`.
- **Live**: `update-platform.sh --all-services`, as the script stands: AgentAPI's major changes (9 to 10) and a module
  of the agent service goes (knowledge/history/work.py), so it insists on --agents; the agent service and the platform
  restart together, Chat's backend with the platform, its new build the page build's. Until then (the page built after
  the checkout moves) the agent service, the platform and Chat's backend of before answer from what they loaded; an
  agent's `galaxia actors` -- the command of 10 -- is refused by the agent service of 9 and asks the platform of before,
  as 22.4b's did across 8. Chat's kept views stay (FORMAT unchanged): their calls' `doing`, the agent layer's of
  before, is the kind Chat's backend works out now. The placements are where they were: nothing to move. The
  supervisor and every agent's process go on. Reload the page and the desktop window after. (The update was not
  rehearsed on a scratch home for this step: its parts were compared above, each tree's processes on its own home.)

##### As built (22.6, context internals)

Landed 2026-12-02, live with `--all-services` (below). Context's own internals by their jobs, the context model's calls
a job of the context service's; every model call's context the same, and no slower. Not here: settings/ (it moves with
the full-restart batch), the sessions' claims to execution, calls/ and hook_server/ (22.5's model-call path),
sources/, policies/.

- **The store** (`context/store/`), by job -- git mv first (operations.py's history follows events.py), the content
  after: `schema.py` the context side's tables, made and kept as the log's properties grow (`create`, `follow`, the
  read log's index, trigger and view, a file of before moved to stays); `connection.py` context.db opened with the log
  attached, and each thread's connection (`connect`, `connection`, `opened`, `left_open`, `release`);
  `properties.py` event types (declared, listed) and properties (checked, and the SQL that matches them:
  `row_values`, `columns_sql`, `same_sql`, `matching_sql`); `events.py` the log's events as the context side reads
  and writes them (insert, withdraw, sent again, latest, locate, rows, counted); `reads.py` the read log, made items,
  preambles (one hash: three copies before), the provider's counts and a conversation's raw part; `claims.py` the
  sessions' claims (execution's, later in 22.6); `clock.py` the one clock a row is stamped by (what a test holds:
  the test harness's fixed clock patches it); `policy_store.py` (gatherer.py: the interface's GroupStore, its
  contract's `gatherer` kept); `log_writes.py` (log.py: where an event write goes -- the third module named log.py
  in the stack). No store file over 450 lines (operations.py was 941, schema.py 518). `operations.py` stays, every
  operation by one name, for the callers that take the store whole: the context sources, the claims' callers
  (launching, the runtime), a policy of one's own (a plugin may import it, as the home's tests' does) and the tests;
  `schema.connect` and `schema.connection` answer through connection.py for the claims' callers. Gone, nothing
  calling them: the store's command line (`python -m galaxia.agents.context.store`), `read`, `raw_texts`,
  `polled_at`/`mark_polled`, `last_inserted_at` (and the manager's, and `Manager.read_events`), `PREFIX`.
- **`models/`** (llm/ and tokenizers/): the context model's clients (LiteLLMClient, CLIClient, CallLog) and the token
  counter (Tiktoken, models/tokenizer.py); the LiteLLM tokenizer, which no setting or code selected, gone. The user's
  home names no module of either (its config.toml and groups/ name no class; no plugin): no forwarder.
- **`building.py`** (home/__init__.py): making a group's manager -- its policy, the context model, the token counter --
  from the home's settings (Home, `home`, `manager`; FACTORY `galaxia.agents.context.building:manager`, what a
  policy's job gets its policy from), the launch's contract (`contract`, from home's command line), the context model
  asked once (`Home.complete`) and its settings as shown (`Home.model_said`); `at(root)`, a Home with the context
  side's paths at it for a command of another process's home. Gone: LAYOUT, PollerSpec, `_value`, `_section`,
  `_available`.
- **`galaxia config`** path, list, groups (`gatherers` its other name), show, new, model: galaxia/cli/config.py, in the
  command's own process -- `python -m galaxia.agents.context.home` was started for each; `galaxia <harness> --group G
  --policy P` makes or checks its group in-process too (main.py's `prepare_group` read `show`'s output back before).
  tests/context/test_layout.py lets the command import building.py alone of the context side.
- **The context model's calls as context's `complete` job** (context.json 1.1, its clients generated): the op asks the
  model once -- prompt, system, purpose, effort, `seconds`, and `properties` and `job`, what the call is put to -- as
  a Job of the context service's own (service.py's JOBS: `context-complete`, `python -P -m galaxia.agents.context.jobs
  complete --request FILE --answer FILE`), through the supervisor (`run_job`: `galaxia status` lists it; its output in
  logs/jobs/context-complete.log, as a build's), else a process of its own; waited for, and stopped -- the
  supervisor's stop, to its process group, the model's CLI with it -- when its caller hangs up or cancels (rpc's
  `stopped()`) or its time and a minute more are over; its answer {text, model, error}. The request and the answer
  are files of a private folder, removed after (a prompt is a whole history: not for an argv). Not ordered: a call of
  minutes holds up no read. The job names itself on its call's record as `home complete` did (GALAXIA_JOB: the
  group, the purpose, the caller's job id, the agent's channel), so History's costs read it the same. Its caller, the
  agent service's history jobs (runtime/jobs.py), asks it over a connection of its own per job, and `stop_job` hangs
  that one up -- the service stops the job, the model's CLI with it; `home complete` is gone (a History summarize end
  to end with a model of the test's own, old against new: the same answer, call record and agent's cost; stopped
  mid-call, "stopped" and its model's process gone within 0.2 s).
- **Leftover names**: `gatherer_id` is `group` inside the context side (the store, the manager's own calls, jobs,
  paths) -- the contract's kept (ContextManager's and the interface's parameters, the store's `gatherer`, a job's
  `--group`); ag in docstrings, the CLI client's temporary folders and a plugin file's module name
  (`galaxia_plugins.<stem>` in sys.modules; building.py's `_load` is still one of 22.4c's copies to fold into
  utils/imports.py). Stored names, the wire's `gatherer`, the
  log's tags' and GALAXIA_JOB's `gatherer`, and the words an answer or a model reads ("no database for gatherer",
  the History view's labels, the guide) are as they were.
- **Forwarders**, for one release: `galaxia.agents.context.home` (a policy's job started by a context worker of before
  names `home:manager`; an agent service of before imports its names) and its command line, `python -m
  galaxia.agents.context.home`: build and model, which the runtime runs (launch.py's `home_command`), and
  the test harness's insert, claim and hold.
- **The same contexts**, on clones of a copy of the user's home (APFS clones, one a side, the home's own path in the
  context -- the guide names its log -- taken as one): each of the 476 channels' last call at the limit it stated, as
  `Manager.context_only` reads it on an overlay -- 476 calls, 468 contexts, 846,648 items, seven over their budget
  -- identical,
  item for item, sizes, basis and sent tokens; the 60 channels read most lately, read and logged as
  `Manager.read_logged` does (made items, adoptions, the read log's rows): the answers, the 60 reads logged, 30,171
  stays, 1,639 made items, the same; a build of each kind -- an ordinary one, `limit`, `join`, and a `check` -- with a
  model answering from its prompt alone: the 29 prompts, 126 tasks, 26 builds, 317 boundary checks, 2,870 cleaned
  messages and the reads that took them up, the same. `galaxia config`'s every command (path, list, groups, show of
  a group, of none, with none named; new, again, with a policy unknown, with context sources, with none, forced; model
  shown, emptied, set to a LiteLLM model on a server, a codex/ one, back, one naming no provider; the settings alone;
  a command of none, one missing its group; `--home`; and list, show, model and new on a config.toml that does not
  parse) and the runtime's `home` commands: 34 of 37 answers byte for byte the same, and the settings files left the
  same; the three that differ, as they should: `galaxia config bogus` lists only the config's commands now (no
  contract, claim, hold, insert, build, complete), `galaxia config` alone shows the checkout's own path (each tree's),
  `home nope` its own commands.
- **No slower**, old and new interleaved on fresh clones at one path, the order alternated each round, six rounds (the
  machine at load 7-13: other sessions' work): the 24 channels read most lately, read only as `context_only` reads
  them -- best of six summed 8.66 s old, 8.67 s new; each call's median summed 10.02 / 10.04 s; per call, new over old
  of the best, 0.995 at the median -- and the 60 read and logged as `read_logged` logs them -- best of six summed
  21.48 / 21.62 s, medians summed 24.95 / 25.43 s, per call 0.998 (each round's total: old 30.1 / 26.8 / 24.3 / 25.3
  / 27.0 / 31.4 s, new 29.0 / 27.2 / 23.4 / 24.8 / 29.6 / 38.1 s, the last under a burst of other work). The code a
  call runs is the same code, moved; a function looked up in another module costs what it did in its own. `galaxia
  config`'s 37 commands took 123 s against 159 (two thirds of it `groups`' look through the 3.5 GB log, the same in
  each), a Python started for each command no longer.
- **The `complete` job** end to end (tests/test_context_service.py's CompleteTest, under a scratch supervisor, a
  context model of the test's own as a plugin): answered by a job the supervisor ran, its output in
  logs/jobs/context-complete.log, its call's record put to the group, the purpose, the job and the agent; no answer
  said as its error; a caller that hangs up has the job stopped (seen running in the supervisor's list, then gone).
- **Tests**: tests/test_context_service.py's CompleteTest (above); the tests that reached the old paths reach the new
  (the store's modules, building.py, models/, `galaxia config` in-process); the tests of what is gone, gone (the
  store's command line, the LiteLLM tokenizer); tests/context/test_layout.py's names for the context side's parts
  follow models/ and building.py. The Python suite as CI runs it, 3,024 tests: all pass but WatchTest (FSEvents in
  the tool's sandbox: failing the same on main here) and test_platform's CommandTest page test once (passing alone, as
  22.3 found); the context suite, 946 OK; the TypeScript plugins' 46; pyright strict, 0 errors.
- **Live**: `update-platform.sh --all-services` -- the context service (context.json 1.1: a client of 1.0 is served,
  a 1.1 client refused by a service of before) and the agent service with it; the supervisor and every agent's
  process go on. Until the restart, the processes of before answer from what they loaded, a policy's job they start
  finds `galaxia.agents.context.home:manager`, and the agent service's `home build|model` run as before (its `home
  complete`, a History summary asked in those seconds, refused: ask it again after).

##### As built (22.5a, the model-call path)

22.5 is two batches: **22.5a** (this) the path every model call takes, out of context/ into
galaxia/agents/execution/model_calls/, live with `--all-services` (no full restart); **22.5b** runtime/ and harnesses/
under execution/, with what launching and the runtime still import of context and knowledge (the full restart the
table names, with 22.6's if it needs one). Landed 2026-12-02.

- **The layout** (git mv, a renames-only commit first):

  | before | after: galaxia/agents/execution/model_calls/ |
  |---|---|
  | context/hook_server/hook_server.py, trace.py | relay.py (`python -m galaxia.agents.execution.model_calls.relay`), trace.py |
  | harnesses/hook_servers.py | relays.py: what starts a relay (HookServers, `declared`, `declare_again`; REPO its own, as the harnesses' launchers import it) |
  | context/calls/proxy_hook.py | hook.py: ProxyHook, the hooks' base -- what is recorded of each call (the call, its answer's parts and end, a failure, asks and tasks, permission reports, the harness's record followed, `channel_of`, `process_ended`) |
  | proxy_hook.py's context part; call_ag.py's request-state helpers | turn.py: Turns, ProxyHook's mixin -- `turn` (the read; from COUNT_FROM of the budget counted exactly and read again if over), `count`, `kept`, `sending`, `counting`, `hung_up`, `measured`; `keep_read`, `read_of`, `report_measured`, `keep_stored`, `report_withdrawn`, READ, STORED, HUNG_UP (the relay's 499, a copy: the relay imports nothing of its hooks) |
  | context/calls/call_ag.py, call_ag.ts | call.py (`call_ag`, `preamble_of`); call.ts (`call_ag`, its types) and recording.ts (`record`, `called`, `answered_ag`: what a plugin records of its calls) |
  | context/calls/adaptor.py, adaptor.ts; context/client/protocol.ts | adaptor.py (Adaptor, HarnessAdaptor, `part_properties`, `load_adaptor`), adaptor.ts, protocol.ts |
  | context/calls/counting.py, and harnesses/claude/hook.py's own Channel and Counter | counting.py: one Counter |
  | context/calls/measured.ts, reach.py, reach.ts, __init__.py | the same names (__init__.py the how-to, its words brought up to date) |

  context/calls/ and context/client/ are gone (the last of ag_client's: protocol.ts); context/hook_server/ holds the
  relay's forwarder alone. The two `module:attr` loader copies 22.4c left in these files (relay.py's `load_hook`,
  adaptor.py's `load_adaptor`) moved as they were, free now to fold into galaxia/utils/imports.py.
- **One counter.** counting.py's machinery, once -- asking an endpoint (`target`, `ask`; one that cannot count, or a
  model it does not know, not asked again), counting a call's new steps, the context manager's own items and the
  preamble in the background after it is sent (`start`, `count_call`, `counts`, `counted` sent), exactly before it
  (`exact`), and by the call's own count (`sent`, `reported`, `hidden_counts`, `differenced`) -- is general over an
  item's *pieces*: a piece is an event, an item is the harness's unit of a request (an input item, a Gemini content,
  a Claude Code message), and a step's pieces are costed in place (`split`: cut to a word, taken out, or a share of
  what is left; `in_history`: by size). Codex's and agy's items are one piece each, as before. Claude Code's Counter is
  now its subclass (harnesses/claude/hook.py: 254 lines out, 117 in), Anthropic's half and its shape alone:
  count_tokens at the request's own upstream (`where`, `payload`, `tokens_of`, `base_of`, `bare_of`), a message's
  blocks as its pieces (`pieces_of`, `hidden`: thinking, `role`, `cut_piece`, `without`, `step_of`: a message left
  with no block counted whole, `event_ids`, `items_of`), its thinking counted with and without (`after_steps`), what
  its hook left out of a call counted 0 (`found`), the context manager's items as user text (`made_item`); a refusal
  (404, 405, 501) read from the status before the answer (`STATUS_FIRST`: a gateway's may be no JSON), and nothing
  learnt from a call's own count (`BY_OWN_COUNT`: no future kept for it, `reported` does nothing). What it counts and
  reports is what it did (below; tests/context/test_counting.py, unchanged, drives it as before).
- **Context is asked, never imported.** reach.py found the home's context service, where none was named, through the
  service's own declaration (`socket_for`, which ensured it). Now `running_at`: the socket core's home.py puts it at,
  where the home's supervisor runs and something answers there, looked for again every 30 s while none does. The agent
  service ensures the context service as it starts and the supervisor starts it again, so a relay started by `galaxia
  <harness>` from a shell finds it as before; it no longer starts one itself.
- **The rules** (tests/test_layers.py): execution is execution/, runtime/ and harnesses/ (PARTS); the 24 exceptions
  named for this phase are gone -- context and the harnesses' hooks and adaptors import each other in none -- and
  `test_context_and_execution_import_nothing_of_each_other` holds it with no list: context imports nothing of
  execution, the runtime or the harnesses; model_calls/ and the hooks and adaptors nothing of context; no TypeScript
  under execution/ or harnesses/ imports from context/. The relay's forwarder is FORWARDERS' (nothing imports it, it
  imports the relay) and the part rule passes it by. tests/context/test_layout.py's harness side is model_calls/ (no
  longer context's calls/, client/, hook_server/). 26 exceptions are left, each named with its phase (22.5b, 22.6).
- **Forwarders, and why** -- one: galaxia/agents/context/hook_server/hook_server.py runs the relay, for one release.
  Every relay a supervisor runs was started by `-m galaxia.agents.context.hook_server.hook_server`, and its supervisor
  starts it again by that spec should it end before `galaxia restart --hooks` declares it anew (which rebuilds the
  command line from the relay's labels and the new module); and an agent service of before, still running while
  update-platform.sh builds the page, starts a new relay by that module. None for the rest: nothing running names
  them. The relays load their hooks at start, and the hook modules (harnesses/<h>/hook.py) did not move; Claude Code's
  and codex's settings name no module of these (the permission hook is an HTTP POST to the relay; the edit guard is
  runtime/edit_guard.py, unmoved); pi and opencode load their plugin by harnesses/<h>/setup.ts, which did not move: a
  running one holds the module graph it resolved at load (its one dynamic import is its adaptor's, under harnesses/),
  and one started after the update loads the new paths. No home's settings name an adaptor of their own.
- **Found on the way, kept as it is**: claude/hook.py's `continuity` asks the channel's latest events with
  `counted=[...if t in COUNTED]`, and the module's own COUNTED (count_tokens' fields) shadows the adaptor's (the event
  types counted), so it asks with `counted=[]`. Kept, as every request must stay the same here; a fix of its own.
- **The same**, on a copy of the user's home (the shared read-only snapshot, an APFS clone a run at the same path -- the
  policy's guide names its home's path --, the context model a class that fails at once, the built-in policy with no
  background work so a read waits on no build): 8 channels' conversations up to their last read (4 Claude Code's from 4
  groups, 3 agy's, codex's one; their requests 0.11 to 11.8 MB), each as its harness sends it next, through each tree's
  relay app and hooks (`make_app`, in a driver's process) to the home's own log and context services, a stand-in for the
  providers answering streams in each one's format and the count endpoints; each channel three turns with the answers
  carried back (a tool call and its result, words), one answered 529, and for Claude Code one hung up on once it went on
  (Esc: what it stored withdrawn) and a side call. origin/main at 7595f81f (what this was built on: 22.4c and 22.6,
  landed since, change nothing a hook runs but the context client's new op, `complete`, and its version, 1.1) against
  this change, and against itself: all three the same -- the 40 model calls sent upstream byte for byte (41.5 MB, in
  order), the 6,792 count requests (215 count_tokens, 2,364 input_tokens, 4,213 countTokens), the 245 calls of the
  context service (48 rewrite, 101 insert, 36 measured, 36 counted -- Claude Code's 20 with 195 counts, codex's 4 with
  2,463, agy's 12 with 4,381 --, 20 latest, 4 withdraw) per channel and op in order with their answers (each run's
  random ids and clock times by name), the 151 records (40 model_call, 75 reply_part, 24 reply_end, 12 call_failed), and
  what each harness got back.
- **No slower.** The relay's per-call time end to end (both trees at once on clones, interleaved round by round, 6
  rounds of 8 calls; the machine at load 6-10): a Claude Code turn of 0.78 MB 130.7 against 136.3 ms (old's rounds
  116-147, new's 114-157), one of 0.2 MB 78.6 / 77.0 ms, a side call (the relay alone) 2.33 / 2.28 ms, agy's turn 683
  / 677 ms, codex's 4.05 / 5.71 s (its group's read 2.7-8.6 s either side: the context service's, not the relay's).
  The hooks' own time, apart from the context service (stood in by the replay's answers) and the load: interleaved, 16
  rounds of 10, each order of the two processes -- old first: the hook before the call goes on 21.47 / 21.55 ms
  (Claude Code, 0.78 MB), 3.18 / 3.22, 55.80 / 56.05 (codex), 15.01 / 15.12 (agy), the counting after 8.76 / 8.87,
  2.84 / 2.98, 16.98 / 17.24, 11.05 / 11.08; new first: 21.60 / 21.55 (new / old), 3.21 / 3.22, 56.19 / 56.40, 14.97
  / 15.31, counting 8.86 / 9.00, 2.94 / 2.88, 17.05 / 17.29, 11.01 / 11.30 -- the first process 0.5-2% the quicker
  either way, the trees the same; the same tree against itself differs as much (21.86 / 21.68). Profiled: the hooks
  make the same calls, Claude Code's 17 more of its ~12,000 a request (its counter asking `can_count`, the endpoint
  and its credentials, as every counter does), and the counting 1% more (an item's pieces asked for).
- **The update rehearsed** on a scratch home: main (at 089d18ba) running -- the supervisor, its log service, agent
  service, context pool, the platform, a stub agent in a terminal -- with a relay in use (codex's hook, started as
  main's agent service starts one, a codex stand-in calling through it every 0.3 s to a provider's stand-in) and pi's
  plugin of before (its context manager imported from main's tree in Node, calling every 0.4 s); the tree replaced by
  this change; then, before the restart, the relay killed -- its supervisor started it again by its spec of before, the
  forwarder, in 0.6 s (listening 0.8 s after the kill), the three calls of that moment refused and every one after
  answered -- and a relay started by main's code still loaded, the tree replaced (its SERVER the old module): it ran,
  through the forwarder, and answered; then `galaxia restart --agents --context --hooks --web` from it (3.4 s): the
  supervisor and the agent's process the same, its terminal echoing before and after; both relays declared again from
  their labels, each now `-m galaxia.agents.execution.model_calls.relay`; every module path the supervisor's processes
  run by found in the new tree, before the restart and after; codex's calls through the relay, 59 of them, each answered
  but those three -- 5 of 5 during the restart, 20 of 20 after; pi's plugin of before answered every call before and
  after (28 of 28, 23 of 23), but 3 in the second the context pool changed hands (none: the harness's own messages, as
  at any restart of the context service), one of now (the new paths) 12 of 12; the old module path run from the new tree
  (`--help`) the relay's; `galaxia status` listing both relays as declared.
- **Tests**: tests/test_layers.py (the part rule, FORWARDERS, the new test), tests/context/test_layout.py and
  test_harness_kit.py (the harness side's place), test_context_service.py (the plugin client of now by its path); the
  tests that reached the old modules reach the new; test_counting.py and the counting tests of codex and agy as they
  were. The Python suite as CI runs it (on main after 22.4b and 22.6 landed), 3,039 tests: all pass but two under the
  load that pass alone (test_platform's CommandTest, a known one; test_galaxia_supervised's File activity source not yet
  started) -- and WatchTest, FSEvents in the tool's sandbox, failing in one run of three; the context suite, 947 OK; the
  TypeScript plugins' 46; pyright strict, 0 errors over 164 files.
- **Live**: `update-platform.sh --all-services` (`galaxia restart --agents --context --hooks --web`): the agent service
  starts relays from relays.py, and `--hooks` declares each running relay again on the relay's new module (the forwarder
  covers the moment before). A module of the agent service moved (harnesses/hook_servers.py), so the script insists on
  --agents; pyproject.toml changes (pyright's paths, the package data's TypeScript), so Galaxia is installed again. The
  supervisor and every agent's process go on; running pi and opencode keep the plugin they loaded. A relay the new tree
  starts before `--context` has started the context service again (the forwarder's, should a relay end meanwhile, or one
  the agent service of before starts) asks for context 1.1 (22.6's), which a service of before refuses: its calls go out
  unmanaged for those seconds, as at any restart of the context service. Reload the page after.

##### As built (22.6, the guide for every policy)

Landed 2026-12-02, live with `--context` (below). What every agent is told of the other agents -- the built-in
policy's "Other actors, and coordinator agents" and "Coordinator agents" paragraphs, the end of its guide -- is the
agent layer's, and a policy of one's own puts it in its contexts as the built-in does; every context of the built-in's
the same, byte for byte. And the policies' copy of the `module:attr` loader is utils/imports.py's.

- **Where the guide lives, and how a policy gets it** (the plan had service/actor_guide.md): the text is
  model/actor_guide.py's ACTOR_GUIDE, a Python string, word for word as prompts.py had it; the policy interface
  re-exports it (interface/actor_guide.py: ACTOR_GUIDE, and GUIDE -- `gatherer_guide`, the made item's name a context's
  guide is kept under, what History shows as "Gatherer guide"), as it re-exports the standard event types, and the
  Policy contract says to put it in (its doc's "What every agent is told"; its sketch does). *Why the model, not
  service/*: the context side, where every policy runs, imports no part (tests/test_layers.py), and the model is what
  both import. *Why not an input on the read* (`Read.guide`, "the group's guide for this session"): the text is the
  same for every agent -- the built-in gives a coordinator agent the guide every actor gets, and what a coordinator
  agent is told as one (coordinator.md, its scope's words filled in) is execution's, on its harness's own instructions
  at every run (launch.py's `instructions`, given service/guide.py's), whatever its group's policy -- so every Read (the
  manager's, a job's, the tests') would carry one constant; *nor handed over context.json by the agent service*: the
  context service would have to keep it, and a read before it was handed would go without it. *Why a string, not a
  .md file beside coordinator.md*: the model does no I/O, and a home's own copy, read anew for each run (coordinator.md
  has one), the guide never had. Varying it by agent later (its role, its harness: the Codex sentence) is an addition
  to the interface, a field of Read defaulting to this text.
- **The built-in**: prompts.py's GROUP_GUIDE is its own words (CONTEXT_GUIDE: "About this context, from the gatherer"
  to "the requests you answer.") + a blank line + ACTOR_GUIDE (its braces doubled, the config's text being
  `format`ted: none today), the config's `gatherer_guide` default as before; the made item `gatherer_guide`
  (messages.py's GUIDE, the interface's now), at the same place: the same text in the same item, so no running agent's
  context or prompt cache sees a change. A group's options that set `gatherer_guide` still replace the whole guide.
- **The loader**: building.py's `_load` puts plugins/ first on sys.path with `imports.on_path`, and runs a policy's (or
  the context model's) file with `imports.module(path, name="galaxia_plugins.<stem>", keep=True, file=True)` --
  `file`, new: the path loaded as a file whatever its ending (a compiled .pyc in plugins/, as the copy loaded it), where
  `module` alone decides by ".py" for its other callers. A `module` setting is imported as before
  (`importlib.import_module`: imports.module would take a name ending ".py" for a file). settings/context.py's
  `class_of` keeps its own split: the settings import of Galaxia the model alone (test_settings_files). The plugins'
  module prefix, `galaxia_plugins.<stem>`, the same.
- **The same contexts**, on clones of a copy of the user's home (one APFS clone a run; the home's own path in the
  context -- the guide names its log -- taken as one), origin/main e18670d2 against this change: every channel's last
  call at the limit it stated, as `Manager.context_only` reads it -- 476 calls, the four coordinator agents' channels
  among them, 468 contexts, 846,648 items -- identical item for item, sizes, basis and sent tokens; the 60 channels
  read most lately, read and logged as `Manager.read_logged` does: the answers, the 60 reads logged, 30,171 stays,
  1,639 made items (the guide's among them, its text hashed), the same. Every text of the built-in's -- prompts.py's
  104 strings, the config's defaults, the made items' names -- the same, two names added (CONTEXT_GUIDE,
  ACTOR_GUIDE); the guide as `sections.guide` makes it, with no database, with one, with a group, with a coordinator
  agent's groups read: byte for byte the same.
- **No slower**, old and new interleaved on fresh clones at one path, the order alternated each round, four rounds (the
  machine at load 7-12: other sessions' work): the 24 channels read most lately, read only, best of three a round --
  best of four summed 5.26 s old, 5.35 s new, per call new over old of the best 0.992 at the median (each round's
  total: old 7.68 / 5.97 / 5.90 / 5.95 s, new 6.32 / 5.84 / 5.91 / 6.22 s) -- and the 60 read and logged: best of four
  summed 25.07 / 24.74 s, medians summed 31.50 / 29.76 s, per call 1.001 (old 37.9 / 35.0 / 32.2 / 30.7 s, new 39.7 /
  29.6 / 31.3 / 31.1 s). The guide is joined once, as prompts.py is imported; a read runs the code it ran.
- **The loader the same**: old and new asked the same 21 things -- a plugins/ file, one that raises, one with a syntax
  error, one that imports another plugin, a dataclass (in sys.modules first), an absolute path, "~/..." (not there),
  a compiled .pyc, no such class, a module and a class, a module and no such class, no such module, a module name
  ending ".py", neither `file` nor `module`, no `class`, the same file twice (one module), sys.path after -- and
  each gave or said the same but one: a `file` Python has no loader for (a .txt), which ended the load with
  importlib's AttributeError ("'NoneType' object has no attribute 'loader'"), is now "failed to load" as a file that
  raises is.
- **Tests**: tests/test_policy_plugins.py -- its policy of one's own, from plugins/ and from a package, opens each
  context with the interface's guide; the interface's own sketch, copied into plugins/ from Policy's doc, runs from
  settings alone and gives it too; a coordinator agent in a group under such a policy is launched with coordinator.md's
  text, its scope's words filled in (launch.py's `instructions` with service/guide.py's, on Claude Code's
  `--append-system-prompt`), and its context opens with the guide; and the built-in's guide is its own words, the
  interface's text, then the database hint. test_platform_coordination.py reads what every actor is told from the
  model's text (the built-in's guide ending with it); test_platform_apps.py's TOLD holds model/actor_guide.py (no app
  named in what agents are told). The context suite, 947 OK; test_policy_plugins, test_layers,
  test_platform_coordination, test_platform_apps, test_settings_files, test_context_service, test_galaxia_home,
  test_harness_launch, test_agent_parts, test_rpc: 201 OK; pyright strict, 0 errors over 165 files.
- **Found, not fixed**: since step 21 a home's groups share one context.db, and `Home.manager`'s check that a group
  keeps its policy (`locked_policy`) reads the latest read of the whole database, any group's. A manager is made for
  each request (ops.py's `manager`), so in a home where one group runs a policy of one's own and another a different
  one (the built-in), every call of a group whose policy did not make the database's latest read is refused ("group B
  was read with policy 'A' ... A group keeps its policy: start a new one"), its messages sent unchanged -- and, refused,
  it logs no read, so the other policy keeps it out: a home runs one policy at a time. The user's home runs the
  built-in alone, so it never fires there; tests/test_policy_plugins.py reads its third policy's group alone in its home
  for it. To fix: the latest read of the group's own channels (the log's `group` records), or the policy kept per
  group.
- **Fixed** (2026-12-02, live with `--context`): the policy kept per group, context.db's `_group_policies` (written
  with the group's first read; an older file's filled once from each group's own latest read), the one row
  `locked_policy` reads; test_policy_plugins reads its groups in turn in one home.
- **Live**: `update-platform.sh --context` (the context service's workers, which load the policies), or at the next
  update -- no context changes meanwhile: the old workers' guide is the same text, and a policy's job a worker of before
  starts runs this tree, its guide the same. Nothing in the agent service reads the guide; the plugins' loader is the
  context side's.

##### As built (22.5b and the cleanup)

The step's last batch, live with one full restart (every agent and the supervisor end, and start again on the new code:
full-restart-22.sh). Landed 2026-12-02, the last of step 22: built on e22fee97 and checked there (below), then made
again on main once 22.6's guide for every policy, each group's own policy lock and 22.4c's rest had landed (AgentAPI
10.x there) -- the moves by the same script over the newer files, main's side kept where both changed a place
(context.db's `_group_policies` in the store's schema, building.py's loader already folded, `galaxia actors`' version
test at AgentAPI 10).

- **The layout** (git mv, a renames-only commit first, then every reference -- both made by a script, run again on the
  final main as others landed: the moves, then Python's imports by the AST, relative ones made again from each module's
  new place, TypeScript's relative imports, dotted names, paths and os.path.join's pieces in code, tests, settings and
  docs, and the two paths a module computes from its own depth):

  | before | after |
  |---|---|
  | galaxia/agents/runtime/ | galaxia/agents/execution/runtime/ |
  | galaxia/agents/harnesses/ (with pi's and opencode's TypeScript, event_types.gen.ts) | galaxia/agents/execution/harnesses/ |
  | galaxia/agents/context/settings/ | galaxia/agents/settings/ (the layer's settings: every part reads them) |
  | galaxia/agents/context/store/claims.py, context.db's `_open` | galaxia/agents/execution/runtime/claims.py, agents.db's `claims` |
  | galaxia/agents/api/ (AgentAPI's names alone) | gone: the application imports the contract, the model and the service's client side |

  What a launch writes into a harness's settings follows (the edit guard's path in Claude Code's `--settings`, pi's
  and opencode's plugin, package.json's pi extension), each written anew at each launch; pyproject's pyright paths and
  package data, tests/context/test_layout.py, tests/test_layers.py.
- **The sessions' claims are execution's** (runtime/claims.py): claim, hold, holder over agents.db's `claims` (a table
  of db.py's rule; db.py's openers given an optional home, for a command run for another's), and `told`, the change
  told to the home's feed (the context service's `changed`, "open") as the context side did. Its callers: launching's
  launcher's claim, the runtime's hold and holder (its claim, else the process its newest call named), Claude Code's
  hook (on a thread of its own in the relay). Knowledge reads the holders from agents.db, as it read `_open`. The
  context side keeps none: `claim`, Claimed, the manager's and the store's claims, `_open` and the command line's claim
  and hold gone -- context.json 2.0. *Carried over the restart: none.* Every process that held a claim ends with it,
  and on macOS none is ever made (no /proc); the user's home's `_open` was empty. A context.db of before keeps its
  `_open`, read by nothing.
- **Removed, kept "for one release"** (nothing of before outlives the restart): context/legacy.py (the pool's front
  taking the JSON lines of before: the front is core's again), context/server.py and worker/, context/hook_server/
  (the relay's old place), context/home/'s forwarded names (its command line stays: the runtime's build and model,
  the test harness's insert), core/log/legacy.py (the log service's lines of before), the platform's passing on of the
  agent layer's `galaxia actors` ops (/api/actors/<op> answers the list's folders' alone) and the command's fallback to
  it for AgentAPI 8, `gatherer` beside `group` in the context interface's Opened, policies/tools/ (no home's plugin
  named it) and the built-in's `groups`, the relays of before step 22.3 (their records, GALAXIA_HOME_RECORD), and
  galaxia/agents/api/. Kept: what reads old data (senders.py's envelope reader for messages before step 22.4b, the
  policy's fallback to openings), the policy interface's aliases, stored names. tests/context_before/ and
  tests/log_before/ gone with what they tested; the tests' own way of asking the ops in lines is tests/context_lines.py.
- **One loader**: the relay's `load_hook` and the adaptor contract's `load_adaptor` are galaxia/utils/imports.py's
  `load` (building.py's `_load`, the policies' loader, was folded by 22.6's guide batch: `module`'s `file`). Not
  folded: the app host's `_import` (it makes an app's folder a package of a private name, so two apps' modules of one
  name never meet; `load` puts a folder on sys.path) and the SDK's context_source `load` (a package of its own).
- **SessionError is the model's** (model/errors.py): organization no longer imports execution.
- **`latest` refuses a `counted` that names no type** (rpc Invalid): n events of no type read a channel's whole history
  on every call -- how Claude Code's shadowed field list went unseen.
- **The rules** (tests/test_layers.py): execution is execution/; settings/ shared; AGENT_API what the application may
  import; FORWARDERS empty. PARTS_STILL_IMPORT: 18 left (51 at 22.4a, 26 at 22.5a), each with why -- launching's and
  the runtime's in-process use of the context code (a launch's contract, a new group's settings, the sources' names),
  the runtime's reads of knowledge's agent records and organization's group records in its runners' own calls,
  knowledge's in-process read of History's tasks (faster than over the socket), and knowledge's of organization's
  group records (members.py's kept reader).
- **Reopened, an agent takes its conversation up** as before the restart: what decides it (`resumes`: a turn counted,
  a call made, or the harness's own record of the session) is unchanged, and so is what it finds. On a copy of the
  user's home, each of its 547 agents' launch as each tree makes it -- whether it resumes, the harness's own id for it,
  its terminal's and its headless arguments, and the process holding it open -- byte for byte the same: 518 of the 537
  Claude Code agents `--resume <id>`, the other 19 (no turn, no call, no record: never used) `--session-id <id>`,
  codex's two `resume <thread>`; no holder, either tree (the home's `_open` was empty). End to end on a scratch home,
  the stub harness logging what each launch was given: three Claude Code agents opened in terminals on the old code,
  `galaxia stop --all`, then each reopened on the new code -- the one with only Claude Code's record of its session
  (CLAUDE_CONFIG_DIR's projects/<folder>/<id>.jsonl) and the one with only a turn counted `--resume <its id>`, the
  one never used `--session-id <its id>` -- and the old code, reopening the same stopped home, gave the same
  arguments. (The rehearsal's stub agent had none of the three, so `--session-id`, as before.)
- **The same**, e22fee97 against this change, on clones of the shared read-only snapshot of the user's home (each tree
  its own clone: its path, and the `kept` mark each comparison's platform put on the agents it found running, taken as
  one): every read call of AgentAPI over the agent service's socket, 6,003 answers, 977 MB, byte for byte; `galaxia
  actors` -- every agent's `list`, and for 40 of them every other op that only reads and the refusals -- 1,507 cases,
  exit code, output and errors the same; Chat's views of 40 sessions, the same; the model calls replayed through each
  tree's relay and hooks (old, new, old again: 8 channels of Claude Code, codex and agy, three turns each, a 529, an
  Esc, a side call) -- the 40 calls sent upstream byte for byte (40.9 MB, in order), the 6,792 count requests, the 245
  calls of the context service with their answers, the 151 records, what each harness got back: the same; the contexts
  -- each of the 476 channels' last call at the limit it stated, as `context_only` reads it (468 contexts, 846,438
  items), and the 60 read and logged as `read_logged` logs them (30,111 items, 30,171 stays, 1,639 made items) --
  identical.
- **No slower** (the machine at load 6-8: other sessions' work). Live, under each tree's own supervisor, 12 rounds
  interleaved, the order alternated: an event inserted through the log service 0.154 / 0.159 ms (median of the 2,400
  calls a side), eight writers at once 0.832 / 0.840 ms, an event stored as a hook stores it to the agent service's
  ring 2.64 / 2.68 ms. In-process on clones, four rounds interleaved: the platform's listing of the sessions 5.1 /
  5.0 ms (median), Chat's 40 views 154 / 149 ms a view, the home read 41 / 29 s (9 to 88 s either side: the load);
  the reducer over the whole log (840,160 events, 1,028 agents), best of three a process, six rounds: 7.31 / 7.38 s.
  `galaxia actors`' 1,507 cases 717 / 709 s. The model-call replay's per-call medians: Claude Code 390 and 435 ms old
  (its two runs), 397 new; agy 3.32 and 3.50 / 3.12 s; codex 3.07 and 4.09 / 3.29 s. The contexts: the 476 calls
  2,241 / 2,237 s, the 60 logged 28.9 / 28.7 s.
- **The full restart rehearsed** on a scratch home and a scratch checkout with a venv of its own: e22fee97 running
  under its supervisor (log service, agent service, context pool, the platform, a stub agent in a terminal, a relay in
  use: codex's hook, a codex stand-in calling through it every 0.5 s), the new commit on the checkout's origin, and
  full-restart-22.sh started `--detach` from a terminal the supervisor held, its environment an agent's: the restart
  ended that terminal with everything else and was done in 15 s, the platform down 14 s -- `galaxia stop --all` on
  the old code, the fast-forward, pip install -e, pnpm install (a fresh checkout has no node_modules), the page and
  the shipped apps built, `galaxia start` -- then the new supervisor, every service and worker run by a module path in
  the new tree, events stored (log.db's newest row 201 -> 218), the page answering, the agent it recorded reopened
  (its terminal echoing), and a relay started on `-m galaxia.agents.execution.model_calls.relay`, codex's calls
  through it answered 9 of 9. `--check` on the user's home changes nothing, and refuses until main is this batch's.
- **Tests**: the Python suite as CI runs it, 3,037 tests: all pass but test_platform's CommandTest page test under the
  load (passing alone, a known one) and WatchTest (FSEvents in the tool's sandbox: failing the same on e22fee97); the
  context suite, 948: all pass but two of test_antigravity's InstructionsTest, which take pid 12345 for no process --
  one ran then (passing again); the TypeScript plugins' 46; pyright strict, 0 errors over 156 files; the front end's
  checks as CI's frontend and desktop jobs run them, 12 of 12.
- **Again on the final main** (cc59ebb7, after 22.4c's rest): no name of a moved or removed module left but in
  history's words; tests/test_layers.py, the platform's, the local API's, the agent parts', the harnesses', the
  `galaxia` command's and app SDK's, the context service's and the policy plugins' tests, 1,201: all pass but one
  terminal test's wait under the load (passing alone); the context suite, 952 OK; the TypeScript plugins' 46; Chat's
  backend and panel typechecked, its backend's 39 tests; the page's types generated again, no change; pyright
  strict, 0 errors over 156 files. cc59ebb7 against this change on the snapshot's clones: 488 read calls of AgentAPI
  (every group's, 25 agents', 6 channels' heavier reads), 150 MB, byte for byte, and 10 of Chat's views, the same.
- **Live**: one full restart, full-restart-22.sh (update-platform.sh refuses to cross into this batch and names it):
  every agent and the supervisor end, and start again on the new code; each agent takes its conversation up again as
  it is opened or sent a message.

#### Step 15: the platform in TypeScript, the plan

**Approved by the user on 2026-12-03, with every choice as recommended in "Open choices" below** (node:http + ws and a small router; node:sqlite; MCP ported by hand on the SDK's types; the eleven parts; exported TypeScript types in place of OpenAPI; test-only routes dropped in 15.0; new platform behaviour FROZEN from 15.0 to 15.11 -- bugs fixed in both servers; the live-docs merge a library with SequenceMatcher ported exactly; Python app environments by an SDK command; in-process Python backends refused; Node 22 LTS; the whole platform switched at once, the Python one kept a release; contract data in galaxia/platform/protocols/, the SDK in galaxia/sdk/, the harness in galaxia/testing/ with a one-release forwarder). Checks per phase scale to its risk: black-box suites and the conformance suite are the proof; full home-copy comparisons at 15.10.

Drafted 2026-12-02 on main at e46446e8, step 22 done; nothing built yet. The plan table's row 15 says what (the
platform's one process in TypeScript, built beside the Python one until it passes every black-box suite, then in its
place). This is how -- and, as step 22 did for the agent layer, a restructure on the way: the platform by its parts,
each with one job and its own data, declared interfaces between them, import rules a test holds; what is not the
platform out of it; and `application_layer/` moved into `galaxia/` (decided 2026-12-01), once. For the user to approve
or change before any building; its choices are section 9.

##### Summary

- **What moves.** `application_layer/server/` (20,355 lines of Python; 18,535 run, the rest a developer's drawing
  tool; about 12,000 of code once docstrings and comments are set aside), `application_layer/installer/` (796), and
  the parts of the interface's Python the server alone needs (the manifest's reader, links, schedules, events: 1,466)
  become one TypeScript program, `galaxia/platform/` (`@galaxia/platform`), bundled into one file and run on Node, as
  Chat's backend already is. Estimated 19,000-22,000 lines of TypeScript with its comments.
- **Restructured, not only ported.** Today: 43 modules flat in `server/` beside `api/` (16), `apps/` (12), `folders/`
  (12), `sync/` (5), `views/` (2); 24 of them in one import cycle; parts wired by module globals set at start; one
  class of 1,463 lines with eight jobs; the page's routes and the system tier answering the same things twice. After:
  eleven parts -- **front** (HTTP and WebSockets), **gate** (every call checked once and handed to its part), **link**
  (the agent service and the log service), **apps** (running apps), **places** (where things are: folders, tasks,
  instances, who may use what), **reader** (what the reader keeps), **home** (the home now, derived), **agents** (what
  apps ask of agents), **docs** (live documents), **gateway** (agents' way to the apps' tools), **installer** --
  each the only one that does its job and writes its data; a part imports no other part.
- **What leaves the platform** (section 3): the Monitor's cards to the Monitor app; Chat's turn-making a library (the
  platform asks Chat's backend for its own answers today); the live documents' merge a library, the platform keeping
  only the service around it; the page's assets (scripts, avatars, icons) to `frontend/`; the build to a Node script;
  an unsupervised restart to the `galaxia` command; a Python app's environment to the Python SDK.
- **The repository after** (section 4): `galaxia/` holds everything of Galaxia's -- `core/`, `utils/`, `agents/`,
  `cli/` (Python), `platform/` (TypeScript), with the apps' contract as data in `galaxia/platform/protocols/` (as
  `galaxia/agents/protocols/` holds the agent layer's), the Python app SDK in `galaxia/sdk/` (still installable alone),
  the test harness in `galaxia/testing/`; `application_layer/` gone. The TypeScript platform is built in its place from
  the start; the rest moves in the last phase, by script, with the Python server's removal.
- **What stays Python**: the agent layer and its services, core, the `galaxia` command, the Python app SDK
  (`galaxia_app`, `galaxia_interface`) and the test harness. The platform reaches the agent service through the client
  generated from `agent_api.json` over `utils/rpc`'s `client.ts`, and the log service through the one from `log.json`,
  as step 22 prepared. No AgentAPI change is needed, so no phase restarts the agent service.
- **The stack** (choices 1-4): Node 22 LTS (22.13 or newer); `node:http` and `ws` with a small router of our own, no
  framework; `node:sqlite`; Yjs; MCP's wire by hand (113 lines of Python today); rolldown's one-file bundle. No native
  module: the wheel carries one `.mjs` file.
- **What proves it**: the black-box suites -- Playwright (80 specs, ~354 tests, three engines), the harness's tests
  that start a platform (15 modules, 193 tests), the test apps', the nine app repositories' -- and, added first, a
  **platform conformance suite** recorded from the Python server (every route kept, every call of the page's and
  panels' sockets, the app protocol, MCP, the desktop link), replayed against either server. The 58 test modules (962
  tests) that test the Python server in its own process are sorted first. Then, as step 22 did, both servers on
  clones of a copy of the user's home: every read answered the same, no slower.
- **Phases** (section 7), one part at a time, each checked black-box against the Python server: 15.0 the bar; 15.1
  what leaves, out; 15.2 the frame (front, gate, link, the shared pieces); 15.3 places and reader; 15.4 home; 15.5
  apps; 15.6 agents; 15.7 docs; 15.8 gateway; 15.9 installer; 15.10 side by side on the user's home; 15.11 the switch;
  15.12 `application_layer/` gone. After 15.2, places, apps and the installer can be built side by side.
- **Live**: nothing but 15.0's and 15.1's small Python changes until 15.10 -- the TypeScript platform lands inert.
  Then a platform restart alone (`galaxia restart --web`): the supervisor, the agent service, the context pool, the
  log service and every agent go on; the apps' backends start again with the platform, as at any platform restart;
  the page and the desktop window reloaded. One platform on a home at a time; the Python one kept a release after the
  switch. The last phase needs `pip install -e .` and `--web --agents` (the SDK's files move).
- **The main risks**: rules recorded in prose re-made by hand (the conformance suite and the clone comparisons are the
  answer); the Python server changing meanwhile (156 commits in the last 7 days: choice 7); threads and locks becoming
  one event loop; the live documents' merge.

##### 1. Today (measured at e46446e8)

**The modules, by what they do** (lines all / code, docstrings and comments set aside; the part each goes to, section 2):

| Modules | Lines | What they do | Talk to | Part after |
|---|---|---|---|---|
| `__main__.py`, `server.py`, `app.py`, `api/common.py` | 1,096 / 753 | The flags; the Server wiring every part (module globals and the host's attributes); uvicorn; `OwnPage` (the query's first values, a read only to this host as named, a write only from the platform's own page as JSON, body limits, 501); errors as the page reads them; SSE | the supervisor (lifeline), every part | front; `main.ts` |
| `api/page.py`, `page_build.py`, `static/`, `vendor/`, `icons/`, `avatars/`, `examples/`, `server.page` | 346 / 221 + assets | The page and its build, scripts the panels copy, avatars and app marks, the PWA manifest; `--out` (the page with a snapshot) | the build's output | front (files); the rest leaves (section 3) |
| `galaxia/agents/service/client.py` (the agent layer's, used by the platform), `application_side.py`, `hub.py`'s AgentChanges | 498 / 348, 244 / 157 | AgentAPI over run/galaxia.sock: hello as "platform" with its services, `attach`, reconnect, reads asked again, `rings` across connections; the platform's answers to the 18 calls back (`application.*`: titles, saved, tasks, apps, marks, place, placed, groups_changed, ...; `contributions.launch`, `listed`) | the agent service | link (the answers: places, reader, apps, gateway) |
| `events_log.py` (core's `writes.py`), `hub.py`'s LogChanges | 14 + 155 / 118 | An app's events and the host's records written by group; each commit's events followed | the log service | link |
| `store.py`, `galaxia_home.py` | 382 / 225 | galaxia.db: tables declared once with what a move, merge or discard does to their rows, `user_version` 1, BEGIN IMMEDIATE; the home's layout | galaxia.db | shared (`store`, `home`) |
| `saved.py`, `seen.py`, `hiding.py`, `avatars.py` | 501 / 324 | What the reader keeps; saved agents put away when unused (`Rest`) | galaxia.db; AgentAPI | reader |
| `titles.py`, `coordinator_over.py`, `home_instances.py`, `tasks.py`, `task_links.py`, `access.py`, `app_policy.py`, `folders/` | 3,775 / 2,438 | Groups' titles; the list's tree and coordinators' scopes; tasks; attachment following a task; who may use an instance; `galaxia groups`; `galaxia actors`' folder operations and `platform_ls` | galaxia.db; AgentAPI (`move`, `merge_groups`, `split_group`, `set_scope`, `actors_reach`, `actors_find`) | places |
| `views/home.py`, `hub.py`, `sync/`, `api/home.py`, `api/stream.py`, `api/ws.py`, `apps/home.py` | 1,305 / 789 | The home as the page gets it (AgentAPI's `home_agents`, the platform's records folded in); one read shared by the streams a change woke; patches by topic (`home.watch`); `/api/home`; the SSE stream; the page's streams over one WebSocket | AgentAPI, every part's records | home (`/api/ws` dropped) |
| `app_host.py`, `app_backend.py`, `app_events.py`, `app_notices.py`, `app_schedules.py`, `app_settings.py`, `app_agents.py`, `own_agents.py`, `contributions.py`, `desktop.py` | 2,850 / 1,893 | Apps found; backends run; instances and attachments kept (the host's records in the log); events checked, stamped, written, read, followed; notifications; schedules; settings; apps starting agents; contributions; native views | app processes, the log service, AgentAPI, the desktop app | apps (instances and attachments: places) |
| `apps/process.py`, `apps/calls.py`, `apps/capabilities.py`, `apps/compositor.py` | 1,311 / 893 | Each backend a process over stdin and stdout; every call of the definition served after the one capability check; the page as a caller | app processes | apps (processes); gate (the check and the dispatch) |
| `api/apps.py`, `api/panel_socket.py`, `api/page_socket.py`, `app_ports.py`, `apps/layout.py` | 1,426 / 952 | Each app's origin (its panel's files, its backend's routes and streams, the kit, the frame's headers) on a port of its own; one WebSocket per panel and the page's own; the frame host's calls | the page, panels | front (sockets' transport), gate |
| `apps/organize.py`, `apps/pane.py`, `agent_pane.py`, `apps/config.py`, `apps/manage_apps.py`, `apps/notifications.py`, `api/sessions.py`, `api/terminal.py`, `api/agent.py`, `api/history.py`, `api/files.py` | 1,364 / 788 | The system tier (about 85 calls the server answers, besides 46 of the public contract) and the page's routes for the same: agents' panes, starts, terminals, history, settings, the home arranged | AgentAPI, the host | agents; organize's calls to places and reader; manage_apps to installer |
| `chat_turns.py`, `monitor.py` | 117 / 67 | Chat's turns asked of Chat's backend through the host, for the Monitor's cards (`home.monitor`), `docs.changes` and two routes | Chat's backend | leave (section 3) |
| `livedocs.py`, `app_docs.py` | 1,411 / 990 | Each open file a Yjs document (pycrdt) every page's copy keeps step with; the file's changes merged three ways around the pages' unsaved lines, conflicts kept, an actor's changes live or proposed; the edit guard's answer | files, AgentAPI (`writers`), the host | docs (the merge: a library) |
| `tool_gateway.py`, `mcp.py`, `app_requests.py` | 651 / 423 | `/mcp/<actor>` (the apps' tools and the platform's five), `galaxia apps` for an agent, the launch contributions, an agent's asking to install | harnesses; AgentAPI's calls back | gateway |
| `installer/`, `app_catalog.py`, `api/app_catalog.py` | 1,135 / 734 | Apps found, staged, installed from a folder, git or the index, updated, uninstalled; a home's first run; the Apps page's catalog; each Python app's environment | git, pip, `<home>/apps/` | installer (the environment: the Python SDK) |
| the interface's `manifest.py`, `links.py`, `schedules.py`, `events.py` | 1,466 / 1,024 | The manifest read (TOML, its JSON Schema, the rules beyond it); `ag://` links; schedules' times; context events' shapes | -- | `@galaxia/protocol` (held to the 100 manifest vectors) |
| `models.py` | 924 / 573 | Pydantic models of every answer, FastAPI's OpenAPI schema, from which `pnpm gen:types` makes the page's, Chat's, the Sidebar's and `@galaxia/ui`'s types | -- | shared `protocols/` (TypeScript types; no generation) |
| `api/test_control.py` | 185 / 116 | The harness's control routes (`/_test/call`, `flush`, `backend`, `adopt`, `schedules`) | the host | its own module, loaded with `--test-control` alone |
| `art/`, `restart.py` | 1,820, 277 | Drawing the avatars' and logo's SVGs; stopping and starting an unsupervised platform | -- | leave (section 3) |

**What is wrong with the layout** (the restructure's why):

- *Flat.* 43 modules at `server/`'s top beside `api/`, `apps/`, `folders/`, `sync/` and `views/`: a module's place says
  nothing of its part -- `app_host.py` and `livedocs.py` beside `titles.py`, `restart.py` and `page_build.py`; the
  system tier's handlers in `apps/`, beside the process that runs an app's backend.
- *A tangle.* 24 modules in one import cycle -- the routes (`api/*`), `app.py`, `server.py`, `app_host.py` and the
  system tier (`apps/calls`, `home`, `layout`, `manage_apps`, `pane`, `process`): `api/common.py` imports `server.py`
  for its constants and type, `server.py` imports every part, `apps/home.py` and `apps/pane.py` import `server`; and
  three cycles of two (`app_backend`-`app_docs`, `access`-`tool_gateway`, `application_side`-`folders/actors`).
- *Wired by globals.* `server.py` sets module globals as it starts (`tool_gateway.HOST`, `ORIGIN`, `PLATFORM`;
  `access.HOST`, `LEAD`, `ROWS`; `task_links.RING`, `ROWS`; `app_requests.RING`; `mcp.ON_LISTED`) and twelve of the
  host's attributes (`may_use`, `changed`, `told`, `apps_changed`, `first_run`, `agents`, `hub`, `home_view`,
  `loaded_then`, `attachable`, `docs`, `log_service`): who needs whom shows only at run time.
- *One class, eight jobs.* `AppHost` (1,463 lines, 91 methods) finds apps, runs backends, keeps instances and
  attachments, writes and reads events, follows them, keeps notices, hosts shared files and native views.
- *Two ways to the same thing.* The page's routes (`api/`) and the system tier (`apps/`) answer the same reads and
  acts side by side (`api/home.py` hands its bodies to `apps/organize.py`; `api/sessions.py` beside `apps/pane.py`);
  the page reads none of the routes now -- only files, and everything else over its socket.
- *The platform asking an app.* For its own answers -- the Monitor's cards, `docs.changes`, `/api/chat`,
  `/api/files` -- the platform asks Chat's backend for turns (`chat_turns.py`).
- *Not the platform.* The page's assets and their drawing code, the page's build, an unsupervised restart, an example
  view of Chat's, and a schema the page no longer reads routes of.

**What it reaches.** The agent service (AgentAPI 10, 80 calls served; 18 calls back the platform answers): over
run/galaxia.sock, `utils/rpc`'s frames. The log service: run/log.sock, `log.json`. The supervisor: the lifeline alone
(`GALAXIA_SUPERVISOR_PID`). App processes: its children, over their stdin and stdout. The page and panels: nothing over
HTTP but files -- everything else over `/_galaxia/ws` on the page's origin and each app's (measured: the page's,
panels' and kit's sources name no other route). The desktop app: `ws://.../api/desktop` with `<home>/desktop-token`,
and GET `/api/home`'s `home`. Agents: `/mcp/<actor>`, the edit guard's `/api/apps/guard`, `galaxia actors`
(`/api/actors/<op>`), `galaxia apps` (`/api/apps/catalog`, `agent`, `agent/call`, `requests`), `galaxia groups`
(`/api/groups/manage`), agapps. The home's files: galaxia.db, `app_ports.json`, `app_settings.json`,
`app_schedules.json`, `address.json`, `desktop-token`, `first_run.json`, `apps/<name>/`.

##### 2. The platform by its parts

**The parts.** Each is the only part that does its job and the only one that writes its data:

| Part | The only part that ... | Owns | Offers (its interface, in `protocols/`) |
|---|---|---|---|
| `front/` | speaks HTTP and WebSockets: a listener on the page's port and on each app's, the own-page rules, files (the page, the kit, panels' files, marks, avatars), SSE, the sockets' transport, the desktop link | the listeners; `app_ports.json` | `Front`: routes a part registers; each socket handed to `gate` as a connection |
| `gate/` | decides whether a call of the apps' contract may be made, and which part answers it: the one capability check, the callers (the page, an app's backend, a panel), streams and cancels -- whatever the transport (a socket, an app's stdin) | nothing | `Gate.call(caller, call, args)`; each part registers its `Answers`, the calls it answers |
| `link/` | talks to the layers below: the generated AgentAPI client (reconnect, `attach`, `rings`) and the log service's (writes by group, the feed); routes the agent service's calls back to the parts that answer them | nothing | `Agents` (the AgentAPI calls each part may make, by part), `Log`, the calls back's registry |
| `apps/` | runs apps: their backends' processes and the protocol's end, an app's events (checked, stamped, written, read, followed), notices, schedules, settings, contributions, apps' own agents, native views | the host's records of events, calls and notices in the log; `app_settings.json`, `app_schedules.json`; galaxia.db's `own_agents`; `<home>/apps/<name>/data`, logs, agent folder | `Host`: an app's backend asked, told, its panels told; events; notices |
| `places/` | changes where things are: groups' titles, the list's folders and the coordinators over them, tasks, app instances (opened, named, moved, closed) and attachments, who may use what (access, task links) | galaxia.db's `titles`, folders' tables, `coordinator_over`, `tasks`, `tasked`, `tasks_grouped`, `home_instances`; the host's instance records in the log (`app_opened`, `app_named`, `app_regrouped`, `app_closed`, `app_attached`, `app_detached`) | `Places`: the tree, tasks, instances, `mayUse(agent, instance)`; the answers to `application.*`'s titles, tasks, instances, place, placed, groups_changed |
| `reader/` | keeps what the reader chose: saved, seen, hidden, each actor's avatar | galaxia.db's `saved`, `seen`, `hiding`, `avatars` | `Reader`; the answers to `saved`, `save`, `unsave`, `marks` |
| `home/` | knows what the home is now -- derived only, as the agent layer's knowledge: the agent layer's home with the parts' records folded in, one read shared by the streams a change woke, patches by topic | nothing but caches | `home.read`, `home.watch`, `apps.list`; `/api/home`, `/api/stream` |
| `agents/` | answers what apps ask of agents: an agent's pane (the `chat` capability: views, sends, Esc, answers, terminals, uploads, history), starts (an actor, a coordinator), settings (`config`), models | uploads in `<home>/uploads` | `agents.*`, `history.*`, `config.*` |
| `docs/` | keeps files shared live: one document per file whatever app opened it, the rooms, the edit guard's answer -- around the merge library | rooms, in memory | `docs.*`; `/api/apps/guard` |
| `gateway/` | serves agents the apps' tools: `/mcp/<actor>`, `galaxia apps` for an agent, agapps, what an agent is given at launch, an agent's asking to install | install requests, in memory; when each endpoint listed its tools | `contributions.launch`, `listed`; its routes |
| `installer/` | changes which apps are installed: found, staged, installed from a folder, git or the index, updated, uninstalled; the first run; the catalog | `<home>/apps/<name>/` (all but `data/`), `.incoming/`, `first_run.json`; the index | `Installed` (manifests found, broken ones with why); `manage_apps.*`; its routes |

Shared by all, no part: `protocols/` (the parts' interfaces, the generated clients' types, the answer types the page
and panels import), `store/` (galaxia.db's connection and the declaration of a table by its owner), `changes` (the
bus a part reports a change on, which `home/` and `apps/`' followers hear: the hub's ring, without a part importing
`home/`), `clock` (the one "now", which `--clock-behind` holds), `home` (the home's layout), and `main.ts`, which
alone builds the parts in order and hands each the interfaces it needs.

`docs/` and `gateway/` are services, for apps and for agents: no other part imports them (they register their
answers with `gate`, their routes with `front`, `contributions.launch` with `link`), so either could become a process
of its own, as context sources are, without touching the rest. Schedules, notices and native views stay inside
`apps/`: each is part of running an app.

**The contracts**:

| Link | Kind | Contract |
|---|---|---|
| the page, panels, apps' backends -> the platform | between processes | the apps' contract, `galaxia/platform/protocols/` (today's interface data: the definition, capabilities, contributions, the manifest's schema, the vectors) |
| the platform -> the agent service, and its calls back | between processes | `galaxia/agents/protocols/agent_api.json`, its generated TypeScript client |
| the platform -> the log service | between processes | `galaxia/core/log/log.json`, its generated TypeScript client |
| agents -> the platform | HTTP | `/mcp/<actor>`, the edit guard, the `galaxia` command's routes (the conformance suite holds them) |
| part -> part | function calls, one process | the interfaces in `galaxia/platform/src/protocols/` |

**The rules** (an ESLint boundaries configuration, as the workspace already has for the front end, and a test of the
platform's own, run by CI):

1. A part imports `protocols/`, the shared modules and libraries -- never another part; `main.ts` alone imports the
   parts. No module state set from outside: what a part needs is handed to it.
2. Only `link/` imports the generated clients of `agent_api.json` and `log.json`.
3. Only `front/` imports `node:http` and `ws`; only `apps/` and `installer/` start processes.
4. A galaxia.db table is declared by its owner, and only its owner writes it (the declaration names the owner).
5. Every call of the apps' contract is answered by exactly one part, or by the page (each part's `Answers`, held to
   the definition by a test).
6. No part imports `docs/` or `gateway/`.
7. The platform imports nothing of the page or panels; they import its types alone.

**The layout**:

```
galaxia/platform/                 @galaxia/platform: package.json, tsconfig, rolldown's build into dist/platform.mjs
  protocols/                      the apps' contract as data (section 4)
  src/main.ts                     the flags, the lifeline, the parts built and wired
  src/protocols/                  the parts' interfaces; the answer types; the generated clients' types
  src/shared/                     store, changes, clock, home
  src/front/ src/gate/ src/link/ src/apps/ src/places/ src/reader/ src/home/ src/agents/ src/docs/ src/gateway/
  src/installer/
  src/testing/                    the control routes, loaded with --test-control alone
  test/                           its unit tests, by part
```

**The stack** (choices 1-4, 11). Node 22 LTS, 22.13 or newer (the machine's is 22.22.3; the workspace's types
`@types/node` 22): `node:sqlite` with no flag, type stripping for the tests. HTTP on `node:http`, one handler for the
page's port and each app's (a port found later listened on, as the Python server's `add_socket`); WebSockets by `ws`
in noServer mode. SQLite by `node:sqlite`, synchronous -- the platform is galaxia.db's only writer (nothing else opens
it) -- behind one module, so better-sqlite3 could take its place. Yjs and `y-protocols`' awareness (the update format
pycrdt and the browser's Yjs share; positions in UTF-16 as the browser's, where pycrdt counts bytes). TOML by
`smol-toml` (the Node SDK's already). Bundled by rolldown into `dist/platform.mjs`, built with the page and carried by
the wheel as the page is. Tests: `node --test` with type stripping, as `@galaxia/protocol`'s; `tsc`; ESLint.

##### 3. What leaves the platform

The platform holds only the platform: what is one app's goes to that app, what helps apps is a library they use, and
what is the page's is the front end's.

- **The Monitor's cards** (`monitor.py`, the system call `home.monitor`): to the Monitor, an app of Galaxia's, given
  a backend of its own on `@galaxia/app` that reads agents' events as Chat's does.
- **Chat's turns** (`chat_turns.py`): the platform no longer asks an app for its own answers. How Chat's backend makes
  turns of an agent's events (`apps/chat/backend/src/view/`) becomes a library, `@galaxia/turns`, which Chat's
  backend, the Monitor's and the platform's `docs.changes` use; `/api/chat` and `/api/files` go (choice 6).
- **The live documents' merge**: the Yjs document, the three-way merge around unsaved lines, conflicts, the zone,
  proposals -- no I/O -- a library, `@galaxia/livedocs` (choice 8). The platform keeps the service (`docs/`): one
  document per file whatever app opened it, and the edit guard asking every editor's mode, need one place.
- **The page's assets**: `vendor/` (marked, DOMPurify, xterm.js, which the page and Chat's panel load) to a front
  end package; the avatars' pictures, what they say (`hello.toml`) and their drawing code (`art/`, a developer's tool,
  Python as it is) to `@galaxia/ui`; the icons and the PWA manifest to the compositor's `public/`; `examples/` (a Chat
  view) to Chat. The platform serves what the build puts beside it; it keeps only which picture each actor has.
- **The build**: `page_build.py` (it only runs pnpm) a Node script at the workspace's root, which `galaxia start`
  runs in a checkout and setup.py for a wheel.
- **`restart.py`** (an unsupervised platform stopped and started): to `galaxia/cli/`, the command's.
- **A Python app's environment** (`installer/venvs.py`, which builds the SDK's own wheels): a command of the Python
  SDK the TypeScript installer runs (choice 9).
- **The interface's readers** (manifest, links, schedules, events): TypeScript in `@galaxia/protocol`, beside
  `capabilities.ts` and `when.ts`; the Python copies stay with the Python SDK.

Candidates for later, not in this step: saved agents put away when left unused (`saved.Rest`, AgentAPI's
transitional `put_away`) to the agent layer's runtime, which already asks the platform what is saved; the Apps page's
catalog view (`app_catalog.py`) to Settings' panel, from raw calls; `/api/stream` under the harness's `/_test/` once
the app repositories' tests no longer ask it.

##### 4. The repository after: `application_layer/` into `galaxia/`

```
galaxia/                  Galaxia's one package, and the platform beside its parts
  core/                   supervisor, log service, declared services                         Python
  utils/                  rpc (and its client.ts), files, processes, terminal, imports        Python
  agents/                 the agent layer                                                     Python
  cli/                    the galaxia command (restart.py joins it)                           Python
  platform/               the platform (section 2), its build's outputs (dist/, static/, panel_kit/), Galaxia's
                          index of apps (index.toml), the wheel's copy of apps/                TypeScript
    protocols/            the apps' contract as data: apps.json (today's definition.json) and its schema,
                          capabilities.json, contributions.json, manifest.schema.json, vectors/, README.md (the
                          specification)
  sdk/                    what Python apps are written with, installable alone: galaxia_app and
                          galaxia_interface (the contract's Python), pyproject.toml, README.md (the author's guide),
                          the app environment's command                                       Python
  testing/                the harness apps test themselves with: Python, its Playwright helpers, the panel lint
frontend/                 compositor, desktop, packages/ (protocol, kit, app, ui, tokens; the vendored scripts)
apps/                     Galaxia's own apps
tests/
```

The TypeScript platform is built at `galaxia/platform/` from 15.2; the Python server is never moved (it is deleted
where it is). The rest moves once, in 15.12, by a script as step 22.5b's: the moves first (git mv, a renames-only
commit), then every reference. **What it touches** (measured: 254 files outside `application_layer/` name it, 76
inside, most in comments and docs):

- *Python imports*: `application_layer.testing` (124 test files, the conformance suite, the nine app repositories'
  tests), `application_layer.installer` and `.server` (gone with them).
- *Packaging*: pyproject.toml's `packages.find` (`where`, `include`, `exclude`), package-data (the platform's built
  files, its protocols, the index, the apps' copy), pyright's `extraPaths`, the `platform` extra (its Python
  dependencies all go: fastapi, uvicorn, sse-starlette, wsproto, pycrdt); setup.py's build (the Node build, the apps'
  copy to `galaxia/platform/apps/`); MANIFEST.in (the platform's `node_modules/` kept out); `.gitignore`.
- *The SDK*: `galaxia/sdk/pyproject.toml` (galaxia-app, with galaxia-interface), installable alone; the contract's
  data, canonical in `galaxia/platform/protocols/`, found by `galaxia_interface` there in a checkout and in its own
  copy in a wheel (the build copies it in, and the app environment's wheels carry it). An app's own environment holds
  copies of the SDK: unaffected.
- *The agent layer and core*: the context sources' finding of the shipped apps (`found.py`'s wheel path); the web
  service's declaration (`galaxia/cli/supervised.py`: the platform's command), `galaxia/cli/platform.py` (the
  foreground flags run Node).
- *The front end*: pnpm-workspace.yaml (`galaxia/platform`), eslint.config.mjs, the kit's and Node SDK's generators
  (the definition's path), the kit's build and the compositor's `outDir`, the Playwright suite's helpers and
  webServers, the desktop app's tests (they start `python -m application_layer.server` themselves: on a supervisor
  from 15.0).
- *CI*: tests.yml (the page's build, the panel lint's path, the TypeScript leg made the only one).
- *The app repositories* (9): their imports and their Playwright configs' `python -m application_layer.testing.serve`;
  `application_layer.testing` kept a release as a forwarder to `galaxia.testing`, so each moves in its own time
  (choice 13).
- *The update scripts* (outside the repository: update-platform.sh, full-restart-22.sh, restart.sh): the page's build
  command, the platform's process patterns (`application_layer\.server --home` becomes the Node command's), the
  SDK-changed paths, and which restart a change under `galaxia/platform/` needs (`--web`). Changed at 15.11 for the
  switch and at 15.12 for the paths.
- *Docs*: this document's 64 mentions, the READMEs, the apps' README.
- *Live*: `pip install -e .` (the editable install's map of `galaxia_app` and `galaxia_interface` moves), then
  `galaxia restart --web --agents` (the context sources' processes import `galaxia_app` as they start) -- or the next
  full restart.

##### 5. What the port drops, and what stays as it is

**Dropped or made simpler** (each with its tests):

- *The agent layer in the platform's process*: `--agents in-process`, `loopback` and `socket` (the platform starting
  an agent service itself). The platform runs only as `galaxia start` runs it, supervised beside the agent service.
  The harness's Platform runs a supervisor too, as serve.py already does: measured on the browser tests' home, a test
  platform answers its first `/api/home` 1.0-1.2 s after it is started that way, 0.7 s with the agents in its own
  process (+0.3-0.5 s a platform). `galaxia --out` asks the agent service, started as `galaxia start` starts it.
- *Backends in the server's process* (`[backend] python = "module:Class"`, `app_backend.App`): no app uses one -- the
  eight app repositories', the shipped apps' and the test apps' manifests all say `command` -- only five in-process
  test modules. Refused at load, with why (choice 10).
- *`/api/ws`* and `wsproto`: no caller but its own test (`page-reads.spec.ts` checks the page opens none).
- *The OpenAPI schema and Pydantic*: `--openapi`, `models.py`, `pnpm gen:types` and its four generated files
  (choice 5).
- *pycrdt's byte positions* (`_utf16` and its conversions).
- *The globals and attributes* `server.py` sets (section 1): handed in by `main.ts`.
- *Routes no one but Galaxia's own Python tests asks* -- measured: none of the page's, panels', desktop's, the
  `galaxia` command's, the agent layer's, the harness's, the Playwright suite's or the app repositories' sources names
  them: `/api/apps/discard` (nothing at all), `/api/gatherers`, `/api/hiding`, `/api/title`, `/api/name`,
  `/api/models`, `/api/read`, `/api/context`, `/api/agent`, `/api/history`, `/api/history/build`, `/api/transcript`,
  `/api/event`, `/api/image`, `/api/chat`, `/api/files`, `/api/sessions` (GET), `/api/send`, `/api/stop`,
  `/api/answer`, `/api/terminal` and its `input` and `resize`, `/api/apps/install`, `/api/apps/stage`,
  `/api/apps/uninstall`, `/api/apps/handle`, `/api/apps/stream`, `/api/apps/start` (choice 6). Kept, as callers
  outside Galaxia's tests use them: `/api/home`, `/api/stream`, `/api/apps` with `open`, `close`, `rename`, `attach`,
  `detach`, `call`, `events`, `notify`, `notices/settle`, `settings`, `guard`, `agent`, `agent/call`, `catalog`,
  `requests`; `/api/files/changes`; `/api/tasks`, `/api/folders`, `/api/gatherer-folders`, `/api/saved`, `/api/seen`,
  `/api/discard`, `/api/sessions` (POST); `/api/actors/<op>`, `/api/groups/manage`; `/mcp/<actor>`, `/api/desktop`;
  `/_test/*`.

**Kept as it is** -- what something outside the platform reads or writes, held by the black-box suites: the page's
and panels' protocol on `/_galaxia/ws` (protocol 1.5: messages, ids, streams, errors, the hello's list of calls); the
apps' protocol and the environment an app is started with (`GALAXIA_APP`, the held clock, Galaxia's Python and
`galaxia_app` on its path for an app with no environment of its own: the web service's declaration names both, and
makes its environment `without_agent` -- in Python, where that rule lives); the panel kit at `/_galaxia/`; each app's
origin and port (`app_ports.json`: a panel's storage is its origin's); galaxia.db, every table, column, index and
`user_version`, values of the types Python wrote (its statements one file both sides read); the home's files; the
desktop link; the routes agents and the command use; the harness's control routes. *The same* means: an answer's JSON
as data -- numbers by value (Python writes an integral float `1.0`, JSON.stringify `1`), keys in the same order where
order means something (JavaScript puts integer-like keys first) -- not its bytes; a Yjs update by the text it makes;
text compared by code points (a character diff splits no surrogate pair); one clock for every "now".

##### 6. What "passes" means

**The suites that exist**, each run against any server by `GALAXIA_TEST_SERVER` (the harness's Platform and serve.py
take it already):

| Suite | What it covers | Size | The TypeScript platform run by |
|---|---|---|---|
| Playwright (`frontend/compositor/e2e`) | the page, the shipped apps' panels, the test apps, slots, drags, contributions, a bare and a fresh home | 80 specs, ~354 tests, three engines (CI's browser job: 67 min) | its webServers: serve.py and web_home.py |
| The harness's black-box tests | the platform as an app's tests see it | 15 modules, 193 tests (8 modules also reach into the server: sorted in 15.0) | Platform, on a supervisor |
| The test apps' own | Notepad, Scribe, Shelf, Memo, Beacon; Dock, Launch, Nook, Veil | unit, conformance, Playwright | the same |
| The app repositories' | Files, Notes, Browser, LaTeX, DocWriter, Paper news, Slack, Terminal, fileedit | 9 repositories, 37 test files | their CI with `GALAXIA_TEST_SERVER`, and by hand here per phase |
| The interface's vectors | the capability check (114 cases), `when`, the manifest (100), the wire | data | the TypeScript ports' unit tests |

**Added first (15.0)**:

1. **The platform conformance suite** (`tests/platform_conformance/`): scenarios over HTTP and the sockets alone --
   every route kept, with good and bad arguments and the refusals (a Host not named, another origin, a body too large,
   a method not served); every call the server answers of the page's socket and of a panel's, per capability, streams
   to their end and cancelled; each test app's process through its whole protocol; an app's origin (files, routes,
   streams, ranges); MCP (`initialize`, `tools/list`, `tools/call`, refusals) as Claude Code and codex send it
   (captured once on a scratch home); the desktop link; the command's routes; and what the agent service calls back,
   by its effects (a stub agent's launch arguments, `galaxia actors list`'s marks, a new actor's place) -- on the
   suites' fixed homes and clocks. Recorded from the Python server, answers normalised (times, ids, ports, tokens,
   pids), replayed against either. Its scenarios are listed by part, so each phase runs its own. Precedents:
   tests/compare_servers.py (http.server to FastAPI) and step 22.3's capture.
2. **The in-process tests sorted**: 66 modules (1,111 tests) import the Python server; 58 of them (962 tests) never
   start a platform. Each is listed (data, beside the suite) as *the agent layer's* (it tests the agent layer through
   the server: moved to the agent service or its parts), *the platform's* (moved to the harness or the conformance
   suite, under its part) or *the Python server's own* (internals: removed with it; the phase that ports that part
   brings a unit test of its own).
3. **The harness on a supervisor**: Platform runs the home's supervisor, log service and agent service, as serve.py
   does; the desktop app's tests start the platform the same way; the home builders write galaxia.db by the shared
   statements (they import `server.avatars` and `folders.in_groups` today); `web_home.py --snapshot` asks `--out`.
4. **The comparison on the user's home**: step 22's tools for a copy (VACUUM INTO, APFS clones, watches disarmed, the
   stub for every harness), with the platform's reads added -- `/api/home`, every `home.watch` topic, every read call
   of the system tier per group and per agent (Chat's views among them), each app's instances and notices,
   `platform_ls` and `galaxia actors` of every agent -- each server on its own clone under its own supervisor.
5. **A CI leg** for the TypeScript platform (the python and browser jobs again with `GALAXIA_TEST_SERVER`), required
   part by part as each lands.

**Side by side**: on test homes, each test its own platform; on the user's home's copy, each server on its own clone;
on the user's home itself, one at a time -- two platforms on one home would run each app's backend twice (two Notes on
one data folder, Paper news's schedule run twice), both would write galaxia.db, and the agent service calls back only
the newest platform's connection. Which one `galaxia start` runs is the web service's declaration: core/services'
`Service` gains a command of its own (its `argv` follows `python -P -m <run>` today), and `galaxia start|restart
--platform ts|python` (and `[platform] server` in config.toml) picks it (choice 12).

##### 7. Phases

One part at a time, each checked black-box against the Python server: its conformance scenarios, the suites that
reach it, and the clone comparison of its reads where the user could notice. Sizes are rough: TypeScript lines with
their comments, as this repository writes them. Each phase lands on main by step 22's rules.

| # | What | Size | Checked by | Live with |
|---|---|---|---|---|
| 15.0 | The bar, in Python: the conformance suite recorded; the in-process tests sorted; the harness and the desktop app's tests on a supervisor; the clone comparison's tools; the CI leg; the routes of choice 6 dropped, their tests asking the system calls; the web service's declaration able to name another command | 2,500-3,500 lines of Python tests and tools | the Python, Playwright and app repositories' suites, on the Python server as before | `--web` (the dropped routes) |
| 15.1 | What leaves, out (section 3), on the Python server: the Monitor's backend and `@galaxia/turns` (`home.monitor`, `monitor.py` gone); the page's assets to `frontend/`; the Node build script; `restart.py` to `galaxia/cli/` | 1,500-2,500, mostly moved | the Monitor's specs and its cards on the clones, the same and no slower (monitor_speed); the page's and panels' builds and specs; Chat's 40 views the same | `--web` (the Monitor's backend starts with it); reload |
| 15.2 | The frame: `protocols/` and the shared modules, `main.ts`, `front/`, `gate/`, `link/` (`client.ts` with calls back, the hello's services, the generated clients), the installer's finding (read only), the interface's readers in `@galaxia/protocol` | 6,000-7,000 | unit tests; the manifest's and the capabilities' vectors through `gate`; the clients against the Python agent and log services (as test_rpc_ts.py); conformance: files, refusals, the sockets' hellos | nothing |
| 15.3 | `places/` and `reader/`, their tables and rules; organize's calls; the answers to `application.*`; `galaxia actors`' and `groups`' routes; coordinators' scopes | 4,500-5,000 | conformance: organize, folders, tasks, titles, access; the sorted folder, group, task and coordination tests; the clones: `platform_ls`, `galaxia groups`, every agent's `galaxia actors list` and marks, each group's titles and tasks | nothing |
| 15.4 | `home/`: the home assembled, its shared read, patches by topic, `home.watch`, `/api/home`, `/api/stream` | 1,200-1,500 | conformance: the home, its streams; the Playwright list, folders, groups, tasks, tabs and layout specs (the first party panels need no backend); the clones: the home and every topic the same, no slower (home_speed) | nothing |
| 15.5 | `apps/`: processes and the protocol's end, events, notices, schedules, settings, contributions, apps' own agents, native views, the control routes | 3,000-3,500 | the harness's tests; the test apps'; the app repositories' but the editors'; the Playwright app-, apps-, platform-, notices and slots specs; conformance: the app protocol and origins; a call and a panel's request no slower (busy_app, panel_start_speed) | nothing |
| 15.6 | `agents/`: a pane's calls (the `chat` capability), starts, `config`, models | 800-1,000 | the Playwright chat, terminal, turns, views, panes, mini-history and coordinator specs; test_galaxia_pane; Chat's 40 views through each server on the clones; typing, Esc and a first pane no slower (chat_speed, terminal_speed, views_speed) | nothing |
| 15.7 | `docs/` and `@galaxia/livedocs` | 1,700-2,000 | the sorted editor tests (test_platform_editor's 61); galaxia-fileedit's, Files' and LaTeX's suites; a parity corpus (changes from real files' histories merged by both: the same text and conflicts) | nothing |
| 15.8 | `gateway/` | 600-800 | conformance: MCP as Claude Code and codex ask it, `galaxia apps`, agapps; a stub agent's launch given the same tools and instructions | nothing |
| 15.9 | `installer/` (writing): staging, installing, updating, uninstalling, the first run, the catalog; the SDK's environment command | 900-1,100 | test_app_installing, test_app_venvs, test_app_first_run, test_platform_app_catalog as sorted; the apps-page and fresh-first-run specs | nothing |
| 15.10 | Side by side on the user's home: the whole comparison on the copy's clones; memory and the event loop under its load (40 app instances, a dozen groups); the switch rehearsed on a scratch home, Python to TypeScript and back, a stub agent at work, a relay in use, app backends running | 500 of tools | every read the same; no slower; agents and their terminals go on, every panel reconnects on its port, nothing lost but what any platform restart loses (a live document's unsaved typing) | a trial, if wanted: `galaxia restart --web --platform ts`, back with `--platform python` |
| 15.11 | The switch: `galaxia start` runs the TypeScript platform; its CI leg required, the Python one kept; the update scripts | 200 | every suite on both | `galaxia restart --web`; reload the page and the desktop window |
| 15.12 | `application_layer/` gone, a release later: the Python server deleted; the contract's data, the SDK and the harness moved (section 4); `application_layer.testing` a forwarder for a release; tests/test_layers.py's rules for the new layout; this document's paths | -20,000 lines of Python; ~330 files' paths | the Python and TypeScript suites; a fresh checkout's `pip install -e .` and `galaxia start`; the app repositories' suites | `pip install -e .`, then `galaxia restart --web --agents` (or the next full restart) |

**Order.** 15.0 and 15.1 first, side by side. 15.2 next. Then 15.3, 15.5 and 15.9 side by side (each its own part:
each registers its own answers and routes, and touches no other part's files); 15.4 after 15.3 (the home folds in
places' and reader's records); 15.6 after 15.4 and 15.5 (Chat is an app: its panel's socket and its backend are
`apps/`'); 15.7 and 15.8 after 15.5 (and 15.3's access). 15.10 once 15.2-15.9 pass every suite on the CI leg; 15.11
on the user's word; 15.12 a release later.

**No AgentAPI change** is needed: the platform's calls and its answers to the calls back stay as they are, and what
the TypeScript client lacks (calls back, the hello's services) is `utils/rpc`'s. Were one found in 15.2, it is an
addition, made live by the next `--agents` restart, before the switch.

**Each phase's risk**: 15.0, coverage (each part's scenario list reviewed against its Python modules' docstrings, rule
by rule); 15.1, the Monitor's cards the same from another process; 15.2, the client's calls back and reconnection
(the Python client's rules, reads asked again and `rings` continued, are its cases); 15.3, a change of groups across
the parts' records (a move with its tasks and instances); 15.4, the patches' order and the shared read; 15.5,
concurrency and the processes' life (a backend ending mid-call, a panel's hang-up); 15.6, latency; 15.7, the merge;
15.9, git and pip as subprocesses; 15.10-15.11, the switch (the ports and the desktop's token kept).

##### 8. Risks

- **The rules in prose.** The Python server's behaviour is in its code and its docstrings, many rules a line each.
  A port by hand misses some. The answer: the conformance suite and the clone comparisons; each TypeScript module
  carrying the Python module's docstring over, rule by rule, so a reviewer reads them side by side.
- **A moving target.** 156 commits changed `application_layer/server/` in the last 7 days (+9,131 -5,213 lines).
  Ported while it changes, each change is made twice (choice 7).
- **Threads to one event loop.** The Python server answers each request and each stream's wait on a thread (up to
  1,000), with locks held across AgentAPI calls; in TypeScript each such call is an `await`, where another request
  runs. Where the Python held a lock across a call (task links, a group's change, the host's writes in order, a
  document's room), an async lock of the same scope, and a test with two requests at once. Anything slow and
  synchronous now blocks every request: a home's patch on a large home, a large file's merge, a manifest's checks are
  measured, and moved to a worker thread if one takes over ~20 ms.
- **The live documents.** 1,131 lines of merge rules, to another CRDT library, tested mostly in-process today; the
  sorted tests, the editors' own suites and the parity corpus are the bar. difflib's `SequenceMatcher` (its junk
  heuristic and all) ported exactly, or conflicts would be drawn elsewhere.
- **Python's habits in the data.** Integral floats, integer-like keys reordered, string order, `datetime`'s formats,
  which clock a value was read from (Python's held clock patched `time.time` only): each found by the comparisons.
- **Node at run time.** The platform cannot start without Node 22.13 or newer. Chat's backend and the page's build
  need Node already, but an older Node would now lose the whole platform: `galaxia start` checks and says what to
  install. `node:sqlite` is experimental in Node 22 (its API may change): one module, a test of each statement.
- **The move.** About 330 files' paths, the app repositories and the editable install at once (section 4): by script,
  with a release of forwarder for the harness.
- **Slower tests**: +0.3-0.5 s a test platform (measured), more black-box tests where in-process ones were, and the CI
  leg doubling the python and browser jobs until 15.12.

##### 9. Open choices (the user's)

1. **HTTP**: `node:http` and `ws` with a router of our own (about 200 lines) -- *recommended*: the page and panels
   read nothing over HTTP but files, the platform's work is its sockets' protocol (ours whatever the framework), and
   the own-page rules, many ports and exact answers are simplest where nothing answers for us. Or Fastify (standard,
   schema-checked routes; its own errors, 404s and body parsing overridden route by route), or Hono (small,
   web-standard, through an adapter).
2. **SQLite**: `node:sqlite` -- *recommended*: built in, no native module, so the platform stays one bundled file in
   the wheel. Or better-sqlite3 (mature, a native addon per platform the bundle cannot carry).
3. **MCP**: the 113 lines of `mcp.py` ported by hand, the SDK's types only -- *recommended*: harnesses get exactly the
   answers they get today, and the bundle carries none of the SDK's server dependencies. Or the SDK's `Server` with
   its stateless streamable-HTTP transport, as row 15 said: it answers some requests otherwise (headers it requires,
   the protocol version it answers), differences to accept; worth it if pushed notifications (tools changed) are
   wanted later.
4. **The parts** (section 2): the eleven, `docs/` and `gateway/` as services no part imports -- *recommended*. Or
   fewer: `reader/` into `places/`, `agents/` into `link/`.
5. **The answers' types**: TypeScript the platform exports, imported by the page and panels -- *recommended*; `pnpm
   gen:types` and the OpenAPI schema go. Or a JSON Schema kept as the contract, types generated from it.
6. **Routes only Galaxia's own tests ask** (section 5): dropped in 15.0, on the Python server, their tests moved to
   the system calls -- *recommended*. Or ported, and dropped after.
7. **The Python server meanwhile**: no new platform behaviour from 15.0 to 15.11, bugs fixed on both, each fix a
   conformance scenario -- *recommended*. Or work goes on, each change to `application_layer/server/` with its
   TypeScript counterpart and scenario in the same commit (a CI check holds it).
8. **The live documents' merge**: a library, `@galaxia/livedocs`, with difflib's `SequenceMatcher` ported exactly,
   the platform's `docs/` the service around it -- *recommended*. Or the merge left inside `docs/`; or an npm diff
   (merges and conflicts falling elsewhere than today).
9. **A Python app's environment**: a command of the Python SDK (`python -m galaxia_app.environment make <folder>`,
   today's `venvs.py`) the TypeScript installer runs -- *recommended*: Python packaging stays with the Python SDK. Or
   all of it in TypeScript, running venv and pip.
10. **Backends in the server's process** (`[backend] python`): refused at load, with why -- *recommended* (no app uses
    one; the key stays in the 1.x schema, its README saying it is no longer served). Or such a class run in a process
    of its own.
11. **Node**: 22 LTS (22.13 or newer) now, 24 LTS when the workspace moves -- *recommended*. Or 24 now.
12. **How it goes live**: the whole platform switched at once, the Python one kept a release behind `--platform
    python` -- *recommended*: the parts share state (the changes, the host's instances, the documents' rooms, the
    contributions, one socket per page and panel for every part), so a front sending each part's calls to whichever
    server had ported it would need the two to share it. Or such a front, part by part.
13. **The repository** (section 4): the contract's data in `galaxia/platform/protocols/`, the Python SDK in
    `galaxia/sdk/`, the harness in `galaxia/testing/`, moved in 15.12 with a release of forwarder for
    `application_layer.testing` -- *recommended*. Or the SDK at the top (`sdk/`, beside `frontend/`), plainer as a
    package of its own; or no forwarder, the nine app repositories changed the same day.

##### As built (15.0)

Landed on main 2026-12-03 (e6c11203, 8f2acf98, 848d6dc3, 1b667ef4 and this paragraph). Live: `galaxia restart --web`
for the routes dropped -- or nothing, as no page, panel, app, agent or command used one; the sockets' umask fix below
with the services' next restart (`update-platform.sh --all-services`, or the next full restart), nothing urgent (it
bites only a folder made for the first time as a socket is bound).

- **The harness on a supervisor.** `application_layer/testing`'s Platform and `serve` start the test home's
  supervisor, which runs its log service, its agent service and the server under test as the home's web service --
  `galaxia start`'s declarations (`platform.py`'s `supervised`); the server stopped through the supervisor first, then
  everything with its standard input. `GALAXIA_TEST_SERVER` names another server: core/services' `Service` gains
  `command` (its program in place of `python -P -m <run>`), `supervised.web(..., command=)`. The desktop app's
  end-to-end tests serve the homes they make with `serve --home H --as-is` (not built, the computer's clock). A test
  platform starts in about a second; the harness's 16 modules (202 tests) take 165 s. `galaxia start --platform` and
  `[platform] server` wait for 15.10, when there is a command to name. Found on the way, and fixed: a socket bound
  under `umask(0o177)` in one thread made the folders other threads made meanwhile unsearchable (a fresh home's `apps/`
  came out 0600 as the agent service bound its socket): every socket is now bound with the process's umask and
  chmod'ed 0600 after (utils/rpc's server, core/services' front, the log service, the SDK's context source).
- **The routes of choice 6 dropped**, with `/api/ws` (section 5's: its own test its only caller, and two of its streams
  gone): an agent's pane's, the list's and the apps' routes the page no longer reads. Deviation: `/api/apps/stage`,
  `install`, `discard` and `uninstall` stay -- `galaxia apps install|uninstall|update` posts them (galaxia/cli/apps.py
  builds the path, which the plan's search missed). The schema still describes the answers the front end's types are
  made of (app.py's `ANSWERED_BY_CALLS`: its components as before; `pnpm gen:types` changed only the paths). Their
  tests ask the system tier on the page's own connection (`application_layer/testing/system.py`'s `System`;
  `tests/page_calls.py` for the in-process tests that drove an agent through the pane's routes; `python -m
  application_layer.testing.system` for the desktop app's tests' apps.start); `test_platform_ws.py` and
  `tests/compare_servers.py` went with what they tested; the probes read and type through the system tier.
- **The platform conformance suite**, `tests/platform_conformance/` (its `__init__` says how it runs): 52 scenarios
  by part -- front 8, gate 5, link 4, apps 5, places 7, reader 4, home 4, agents 5, docs 2, gateway 4, installer 4 --
  246 recorded exchanges, among them every call of the page's connection (105) and of a panel's (43) made with no
  arguments. Recorded from the Python server (`recorded/<part>.json`), normalised (`normalise.py`), replayed against
  `--platform python|ts` (`GALAXIA_TEST_PLATFORM`); `tests/test_platform_conformance.py` runs it in the Python job
  (25 s), the ts part skipped until the bundle exists. Each part's module says the rules it holds and the modules they
  are written in. Its coverage is a start, not every rule: not yet a scenario of layout.*, notify.*, history.complete
  and its jobs, agents.upload, the streams past their first item (agents.events' and watch_events', agents.now),
  schedules run (`/_test/schedules/tick`), native views, the desktop link's traffic, an app's backend's own calls (only
  their effects through the test apps), and MCP as each harness really sends it (built by hand from their shapes, not
  captured). Each phase adds its part's as it ports it, and each bug fixed in both servers its scenario (choice 7).
- **The tests sorted**, `tests/platform_conformance/sorted.py` (a test holds it whole): the 66 modules that import the
  Python server, 1,134 tests -- the agent layer's 18 (418), the platform's 27 (424, each with its part), the Python
  server's own 7 (80, marked "Dies with the Python server" at their tops), what stays Python 6 (63: the command, the
  SDK's environment, packaging, the import rules, the restart, the browser home), and the harness's black-box tests
  that still reach in 8 (149, the reach named). Deviation: two kinds beyond the plan's three (what stays, the
  harness's); and the platform's 27 are listed with their part, not yet moved: each moves onto the harness or the
  suite as its part's phase begins, running in-process against the Python server until then.
- **The clone comparison's tools**, `tests/platform_conformance/clones.py`: each server on an APFS clone of a home's
  copy, its watches disarmed, its apps' ports forgotten, under a supervisor of its own, no live updates, the stub in
  every harness's place; every home-wide read (/api/home, home.read, home.watch per topic, apps.list, the catalog, the
  requests, ag's settings), each group's (its apps, events, tasks) and a sample of agents' (state, detail, transcript,
  history, events, tasks; platform_ls and `galaxia actors folders` of those the platform runs), each normalised and
  timed, then compared. Run once (2026-12-03), the Python server against itself on two clones of the shared snapshot of
the user's home (24 agents sampled, 12 groups; each side 19-23 minutes): every answer the same (263 reads), so the
tool's normalising holds on a real home. Its times are a baseline, not yet a comparison: with live updates off the
agent service reads each agent's state afresh from a 3.5 GB log, so the home-wide reads (/api/home, home.read,
home.watch: 7-25 s median), agents.state (11-26 s), platform_ls and `galaxia actors folders` (5-8 s) are the agent
layer's cold costs and vary between runs; a page's own reads (an agent's detail, events, transcript, history; a group's
apps) are 2-70 ms. 15.10 compares the two servers on clones warmed alike, several rounds each.
- **The CI legs**: `python-platform-ts` (the conformance suite and the harness's black-box modules) and
  `browser-platform-ts` (Chromium's projects), each on the TypeScript bundle through `GALAXIA_TEST_SERVER`, each
  passing with nothing to run until the bundle exists, and allowed to fail (`continue-on-error`) until its parts are
  ported.

##### As built (15.1)

What leaves the platform, out, on the Python server -- landed 2026-12-03 in four pieces, beside 15.0. Live with
`galaxia restart --web` and a reload (below).

- **`restart.py`** (an unsupervised platform stopped and started) is the command's: `galaxia/cli/restart.py`, its
  worker `python -m galaxia.cli.restart --worker`; `galaxia restart` and `stop` call it as before.
- **The build is `build.mjs`** at the workspace's root, Node's own modules alone: pnpm found (corepack, a pnpm of one's
  own, npx), the workspace installed and the kit, the page and the shipped apps' panels and backends built, one build
  at a time, a failed step told with its output -- `node build.mjs [--if-needed]` by hand, `--check` (what is wrong, a
  line) and `--ensure` (as a platform starts), exit 2 where there are no tools; its own tests `build.test.mjs` (`pnpm
  test:build`, in CI). Its outputs are the same 90 files, the same bytes, as page_build.py's build of the same tree.
  `application_layer/server/page_build.py` stays as the Python server's way to it until 15.12: where the outputs are,
  the cheap check of what is wrong as a platform starts (build.mjs's rules kept in Python too, tests/test_page_build.py
  holding the two the same, so a start runs no process when nothing is to build: a `--check` through Node costs
  ~55 ms where Python's takes 3), the build run through Node, and `python -m application_layer.server.page_build`
  forwarding to `node build.mjs` for a release (the update scripts outside the repository run either).
- **The page's assets are the front end's**, and the page's build puts them beside the page, where the platform serves
  them (static/): the vendored scripts in `frontend/packages/vendor` (@galaxia/vendor; into static/vendor/ by the
  compositor's `besideThePage`, and Chat's panel's dist/vendor/ as before); the avatars' pictures and hello.toml, with
  the scripts that draw them and the mark (`art/`, Python, run by hand: tests/test_layers.py's top level allows
  frontend/ for them), in @galaxia/ui (`frontend/packages/ui/avatars`, `art`; into static/avatars/); the icons and the
  PWA manifest -- now a file, the bytes the route made -- in the compositor's `public/`; Chat's example view in
  `apps/chat/examples/`. avatars.py, server.py and api/page.py read static/; a file not built answers 404. All 282
  asset URLs (the page with its scripts inside it, /vendor, /icons, the manifest, each avatar and its bare form, and
  the refusals) answer the same status, type, cache, CSP and bytes. (An edited hello.toml now shows once the page is
  built again.)
- **`@galaxia/turns`** (`frontend/packages/turns`): Chat's backend's `view/` moved whole -- an agent's view, a turn's
  files and commands, what it did to a file, kept from a cursor and on disk (keep.ts's Chats) -- with AgentAPI's
  generated types (agent_api.json's `generated.typescript` now names it) and their tests (work, esc); it imports no
  SDK: Chats reads through an `Agents` of the system tier's shape, which `system.of(galaxia).agents` is. Chat's backend
  imports it; tests/chat_backend.py runs its driver.
- **The Monitor's backend** (`apps/monitor/backend`, on @galaxia/app and @galaxia/turns, built with the page into
  dist/backend.mjs): `POST cards {actors}` -> {actors}, each card monitor.py's `actor` ported key for key (cards.ts:
  texts counted and cut in code points, Python's whitespace and truth), 120 at most, 6 read at once, one actor's error
  its own card's; its Chats keeps what it read in the Monitor's data folder (`chats/`). Its manifest has the backend
  and the `chat` capability (agents.events, event_body, watch_events, now); its panel asks `galaxia.request("cards")`.
  It starts with the platform, as Chat's does (server.py's STARTED_WITH), so the first open after a restart waits for no
  process. **`home.monitor` and `monitor.py` are gone**: the definition, the kit's and both SDKs' generated calls, the
  shell's handler; chat_turns.py keeps `changes` for docs.changes (the TypeScript platform's `docs/` takes
  @galaxia/turns in 15.7). tests/test_platform_monitor.py is tests/test_app_monitor.py: recorded turns through
  @galaxia/turns' driver, then cards.ts's card in Node.
- **Checked**: on clones of a copy of the user's home, the cards of every one of its 547 agents (529 with a turn, 18
  none) made by each tree of the same turns -- the old monitor.py over the old view/, the new cards.ts over
  @galaxia/turns (each turn's files and commands read by @galaxia/turns' driver, its pages by the agent layer's
  events.py) -- the same, every one; a sample of 6 through the real backends (home.monitor asking Chat's backend; the
  Monitor's backend's `cards`, one actor a request), cold and warm, the same (in that in-process platform, whose every
  home read takes 15-60 s on this home, 292 s cold against 450, 0.29 s warm against 0.38); Chat's views of 10 sessions
  (the 4 longest, 6 at random) made by the old view/ and by @galaxia/turns, the same as Chat's tests compare views and
  as JSON. The conformance suite: the Monitor's listing (its backend's command, `chat`) and the page's hello without
  home.monitor recorded again in front, gate, apps, places and home (the rest as recorded; gate's
  `an_instance_of_another_app` differs on main as it does here, left as it was). The Playwright specs of the Monitor
  and Chat in Chromium (list, frames-kept, frames-never-moved, slots-later, chat*, turns, views, mini-history, panes,
  terminal, page-reads, snapshot: 80 passed). No slower: monitor_speed (its list now the Sidebar's frame), main against
  this, 15 rounds in Chrome, medians -- opened 31.1 / 31.2 ms, its cards read and drawn 214.4 / 212.8, a card picked
  10.9 / 11.8, opened again 31.8 / 30.9 (an update arriving, a frame either way between runs). The backends' and
  @galaxia/turns' own tests, the Monitor's panel's, typecheck, lint, format, the kit's and Node SDK's generated calls,
  test_layers, the touched Python modules (399 tests).
- **Live**: `galaxia restart --web` (the platform starts the Monitor's backend; the page's build runs first, after a
  pull) and a reload of the page and the desktop window. The update scripts' build step may stay as it is (the old
  command forwards) or run `node build.mjs` where the checkout has it (the diff in the step's hand-back).

##### As built (15.2)

The frame, landed 2026-12-03: `galaxia/platform/`, `@galaxia/platform` (TypeScript, strict), bundled by its build.mjs
(rolldown) into one file, `dist/platform.mjs` (about 380 KB), which the root's build.mjs builds with the page. Live with
nothing: no platform of anyone's runs it -- only a test names it (`GALAXIA_TEST_SERVER`, the conformance suite's
`--platform ts`).

- **The layout** (section 2's): `src/main.ts` alone imports the parts, builds them in order and hands each the
  interfaces it needs; `src/protocols/` the parts' interfaces (`http.ts`: a route's request and answer, the routes a part
  adds; `gate.ts`: Principal, CallContext, Answer, Streamed, AppError, Transport, Connection, Instances, Sockets;
  `link.ts`: AgentCalls, Callbacks, LogCalls; `installer.ts`: InstalledApps) and the generated types of AgentAPI and the
  log (`agent_api.gen.ts`, `log.gen.ts`, types alone); `src/shared/` the shared modules -- `home.ts` (the home's layout,
  its sockets placed as core/home.py places them, the address file), `clock.ts`, `changes.ts` (the bus), `store.ts`
  (galaxia.db on node:sqlite: a table declared by its owner, written by its owner alone, `user_version` 1, BEGIN
  IMMEDIATE; the move, merge and discard of rows come with places/ in 15.3) -- and, beyond the plan's four, `http.ts`
  (answers as the page reads them, JSON as Python's json.dumps writes it, a POST's body), `phases.ts` (what "not here
  yet" says) and `built.ts` (where the page's and the kit's builds are, beside the Python server until 15.12);
  `src/front/`, `src/gate/`, `src/link/`, `src/installer/` (its
  finding alone); `test/` its tests. No `src/testing/` yet: the control routes are apps/' (15.5). tsconfig resolves as
  the bundler does (`module: preserve`): utils/rpc's client.ts, imported by its path, is no ES module to NodeNext.
- **front/** (`server.ts`): one node:http handler for the page's port and each app's (`ports.ts`: app_ports.json, a
  port kept per home, another chosen where the kept one is taken), the own-page rules (`ownpage.ts`: app.py's OwnPage
  and `named_here`, rule by rule), the router (`router.ts`: about 100 lines; the query's first values as parse_qsl reads
  them, `{name:path}` pieces, 404 "not found"), the page's files (`files.ts`: the page with its vendored scripts in it,
  assets, vendor, icons, the manifest, avatars and `?bare`, apps' marks), each app's origin (`origins.ts`: its panel's
  files and the kit framed -- frame-ancestors, nosniff, no-store, Origin-Agent-Cluster -- 405, 404, a write from
  elsewhere 403, a body over 40 MB 413), the sockets by `ws` in noServer mode (`sockets.ts`: a message and its bytes'
  frame, @galaxia/protocol's pack and unpack), the desktop link (`desktop.ts`: no Origin, the home's token first, 1008
  else). The routes the Python server answers that a part not here yet owns (`routes.ts`: the table, each with its
  owner) answer 501 `{"error": "<METHOD> <path>: not here yet (the TypeScript platform's <part>/, step 15.N)"}` -- a
  POST's body read first, as every one of them takes a JSON object.
- **gate/**: `gate.ts`'s `serve` -- calls.py's `serve` and capabilities.py's `check` as one: the call known, its
  instance found (the compositor's: none unless it names one; through places/' `Instances`, none before 15.3), the one
  check (@galaxia/protocol's `check`, pinned by the interface's vectors), then the part that registered its answer, or
  "not here yet" (`owners.ts`: every call of the definition's but the page's own has its part; a test holds it);
  `connection.ts`: ProtocolSocket's protocol (hellos, a major version refused with 1002, calls side by side, replies,
  streams and cancels, a handler's call to the other side, even ids), the page's (the compositor: SERVED) and a panel's
  (its app's calls, the platform's origin; `ui.on_message` its own; `requests.stream` apps/'). A panel's socket is let
  in now for an agent pane alone (a first party app whose slot is "agent"): an instance's waits for places/.
- **link/**: `agents.ts`, the agent service's client with client.py's rules case by case -- the socket waited for
  (START_WAIT), its hello as "platform" naming the services a part registered, `attach` (READY_WAIT), `serve_at` told
  again on each connection, a connection that ends made again in the background (said as the Python says it), a call
  waiting while it is (CONNECT_WAIT), a read of READS asked again on the next connection (ASKED_AGAIN), a change never;
  `rings` across connections (one change of everything at the version attached, then the new service's). Calls back:
  each call of a service a part answers (agent_api.json's `callbacks`), one it does not answer yet "not here yet". In
  15.2 no part answers one, so the hello names none and the agent service treats the platform as away for them (each
  call back's `away`). `log.ts`, the log service's client (log.json names no callers). Only link/ imports the generated
  clients (`agent_api_client.gen.ts`, `log_client.gen.ts`).
- **The interface's readers in @galaxia/protocol** (their own commit): galaxia_interface's manifest.py
  (`parseManifest`, the Manifest's data, `toDict` as the host answers it, `tooNew`, `panelPath`, `offers`, `added`,
  `checkedOf` for the check, the schema's tables -- the schema and capabilities data generated into
  `interface.gen.ts`, `check:interface`), links.py, schedules.py (time zones through Intl, Python's fold-0 search),
  events.py, and what of contributions.py `when.ts` lacked (`POINTS`, `targetOf`); `loadManifest` and `firstParty`,
  Node's alone, at `@galaxia/protocol/node`. Held to the vectors: the manifest's 100, the schedules' 9, the wire's
  links, the contributions'. Beside them, 162 manifests and 22 folders of edge cases read by both: the same but for the
  words of a syntax error (TOML's, JSON's, a pattern's regex). Integral floats come out as integers (equal as data);
  `when.ts`'s refusals now name a value as Python's repr does. `"sideEffects": false` keeps the kit's bundle at its size.
- **utils/rpc** (its own commit): client.ts answers calls back (`handlers`: a value, a promise's, an AsyncIterable's
  feed, an error of its kind, "invalid" for an op with none, as the Answerer), cancelled with the request or the
  connection; `ended()`; `reconnect: false`. generate.py writes a record's other keys `unknown` in a client where a named
  field is of another type. agent_api.json and log.json name the platform's generated files (no op, no version).
- **How it starts**: `node galaxia/platform/dist/platform.mjs` with the Python server's flags (`--home --host --port
  --agents supervised|socket --ready-file --test-control --clock-behind --live-updates --watch-stdin --build --routes`;
  `--agents in-process|loopback` and `--out` refused, `--open` and `--first-run` said and let be). As the Python one, it
  waits for the agent service and attaches before it listens, then tells `serve_at` and writes run/address.json (live
  updates), watches its lifeline, stops on SIGTERM, SIGHUP or SIGINT. `galaxia/cli/supervised.py`'s `TS_PLATFORM` and
  `ts_command()` (node, `--disable-warning=ExperimentalWarning`: node:sqlite's, in Node 22) are the web service's
  `command` for it; the conformance suite's `--platform ts` runs that.
- **The build**: the root's build.mjs builds `@galaxia/platform` with the page (STEPS), `galaxia/platform` among its
  SOURCES, its bundle among what `wrong()` checks ("the TypeScript platform, galaxia/platform/, is not built");
  page_build.py the same, tests/test_page_build.py holding the two alike; build.test.mjs.
- **Checks**: the platform's tests (30: the router and the own-page rules; front over real HTTP and WebSockets on built
  files of its own; the gate's tables, its check and a connection's protocol; the import rules -- only main.ts imports
  parts, no part another, only link/ the generated clients and utils/rpc, only front/ node:http and ws, only apps/ and
  installer/ start processes -- each rule shown to catch what it forbids; the finding; link/ against a fake agent service, then the
  real agent and log services on a scratch home, the agent service killed and started again under `rings`, `actors_list`
  calling `application.marks` back on both connections), run by `pnpm --filter @galaxia/platform test` and, with the
  scratch home, tests/test_platform_ts.py in the Python job, which also holds the conformance suite's front, gate and
  link scenarios on the bundle. The conformance suite against the TypeScript platform: front 8 scenarios, 0 differences
  (9 exchanges not here yet: /api/home, /api/apps, the catalog, /api/seen, an instance opened); gate 5, 0 differences
  (every call of the page's connection made with no arguments refused in the Python server's words, but the 11 that need
  none, not here yet; the rest opens instances); link 4, 0 differences (each reaches the agent layer through a route or
  call of a part not here yet: its own rules are its tests'); every other part 0 differences, every exchange not here
  yet. Against the Python server, every part as recorded. The suite's `compare` tells "not here yet" apart -- an
  exchange that says it, the rest of a scenario once one raised so, a difference after one in its scenario, a map of
  answers call by call -- and two scenarios say a refused stream's why where they raised (gate's home.watch, home's).
  typecheck, lint (eslint covers galaxia/platform: its generated files' length and empty argument types let be),
  format (120 columns, its generated files ignored), test_layers, test_rpc_ts (8), test_page_build.

##### As built (15.3)

places/ and reader/, landed 2026-12-03 in two pieces (77a55b09, c01ef7b0, and this paragraph). Live with nothing: no
platform of anyone's runs the bundle.

- **reader/** (`saved.ts`, `seen.ts`, `hiding.ts`, `avatars.ts`, `rest.ts`, `reader.ts`): saved.py, seen.py, hiding.py,
  avatars.py and saved.py's Rest, rule by rule (each module's docstring carried over as its comments) -- its four
  tables as Python declares them; agents.save, home.seen, groups.hide; POST /api/saved and /api/seen;
  `application.saved`, `save`, `unsave`. What it offers (`protocols/reader.ts`): the marks, the hidden, and an avatar
  given to each actor of a home (`avatars(home)`, for home/ in 15.4). hello.toml is read with smol-toml.
- **places/**: titles.py and coordinator_over.py (`titles.ts`), tasks.py, folders/ (`folders/`: kept, in_groups,
  of_groups, tree, coordinators, groups, calls, actors and -- its listing and platform_ls -- `ls.ts`, manage, home's
  `join`), task_links.py, access.py, app_policy.py (read only: the choice is written by apps/), and
  application_side.py (`application.ts`: group_titles, give_title, tasks, marks, place, placed, groups_changed,
  agent_discarded, and -- so that `galaxia actors` and a move work before apps/ -- runs_apps, apps, app_instances,
  app_agents; start_app_agent is apps/'). Deviation: `marks` is places/' (the folders' paths), not reader/'s.
  groups.*, folders.*, tasks.*; POST /api/folders, /api/gatherer-folders, /api/tasks, /api/actors/<op>,
  /api/groups/manage. What it offers (`protocols/places.ts`): the folders' join for the home, the changes' counts, a
  coordinator agent started (agents.coordinator, 15.6), platform_ls (15.8); and the installer's catalog its
  `CatalogParts` onTask, onTaskAllowed and open (app_catalog.py's `_windows`: `Places.windows`), main.ts's stand-ins for
  them dropped (209e51d0).
- **The instances** (`instances.ts`, `open.ts`): app_host.py's instances, attachments and their records -- read back
  once a group from AgentAPI's `app_events`, the home's own in galaxia.db's `home_instances` -- the instance key per
  folder, checkout or repository (git's answer read from the checkout's own files, `.git` and `commondir`: a part
  starts no process), an instance taken over by an app that replaces another; the routes /api/apps/open, close, rename,
  attach, detach; apps.open, close, rename, sleep, agents.attached, attach, detach, instances.list, close; the gate's
  instance lookups (synchronous: an instance of a group not read yet is not found by an app's call). What runs for an
  instance and what is written of it are apps/' (`AppsHost`, the shape of 15.5's Host; main.ts hands it with
  `places.useApps`; `appPlaces()` is what apps/ asks back): until then `no_apps.ts` -- an app with a backend opened
  "not here yet", nothing written. apps.start stays "not here yet" (an app's own agent: apps/').
- **Shared**: shared/store.ts does what the agent layer tells of to every declared table (`moveActors`, `mergeGroup`,
  `discardActor`, in `told`'s transaction: each table as its owner's declaration says); shared/habits.ts keeps
  Python's habits (its whitespace, `repr`, `int()`, code point order, `splitlines`, datetime's isoformat with
  microseconds); places/lock.ts an async lock where the Python held one across an AgentAPI call (a change of the
  folders made whole, a coordinator agent's start, the scopes followed); a group's read's follow-up (task_links'
  `onLoad`) reads it again at once (an AsyncLocalStorage), as the Python's re-entrant read did.
- **Checked**: galaxia.db's 33 schema entries the same text both sides and `user_version` 1 (made by Python, made by
  TypeScript). The conformance suite, 4 scenarios added to places, recorded from the Python server (a folder closed and
  reopened; an actor's `galaxia actors` folder operations; a task's actors moved to another group together, the task
  with them; a folder made a group and merged back, given a group of its own and made a folder again, an actor on its
  own and back -- the risk of this phase, a change of groups across the parts' records, but for instances): places 11
  scenarios, reader 4, front, gate and link -- 0 differences on the TypeScript platform, none of its "not here yet"
  places/' or reader/'s; the same against the Python server. An instance's flows need apps/ to run the test apps'
  backends (every test app has one): their scenario (an_instance_s_place) answers "not here yet (apps/)" until 15.5,
  and the unit tests (test/places.test.ts, 9) hold them on a fake apps/: opened per folder, named, attached into a
  task, detached, moved, closed, read back from the records once, the home's own kept, refusals; the store's moves,
  merges and discards across the parts' rows; scopes; avatars; Python's habits. typecheck, lint, format, the import
  rules. Left: the in-process modules sorted places/reader (test_platform_folders, _gatherer_folders, _groups, _scopes,
  _tasks, _app_policy, _avatars, test_local_api_organization) still run in-process against the Python server: their
  rules the scenarios above and the unit tests carry in part, not moved whole.

##### As built (15.9)

The installer, writing -- landed 2026-12-03 in four pieces (0aaebf6a, e613df71, 98b1234a, 3ac67860, and this
paragraph). Live with nothing: the TypeScript platform runs only under a test until 15.10; the Python installer's
switch to the SDK's environment code is the same code it ran (no restart needed; `pip install -e .` not needed).

- **A Python app's environment is the Python SDK's** (choice 9): `galaxia_app.environment` holds what
  application_layer/installer/venvs.py held -- dependencies, package, interpreter, make, the library's wheels -- and is
  a command, `python -m galaxia_app.environment make FOLDER [--if-needed] [--base PYTHON]` (the interpreter said on
  stdout; VenvError's words on stderr, exit status 1) and `dependencies FOLDER`. venvs.py keeps its names as a forwarder
  for the Python installer and server, which call the same code in-process: both make the same environment
  (test_app_venvs: the command's environment, nothing made where nothing is needed, a failure said).
  A platform in another language is told Galaxia's Python by the web service's declaration, `GALAXIA_PLATFORM_PYTHON`
  (galaxia/cli/supervised.py's PYTHON_ENV, set only with a `command`); the TypeScript side's `shared/python.ts` reads it
  and puts this Galaxia's galaxia_app first on PYTHONPATH (`built.ts`'s `sdk`, in a checkout; `appsIndex`, Galaxia's
  index) -- what apps/ (15.5) needs too, to run an app's backend on Galaxia's Python.
- **`galaxia/platform/src/installer/`**, each module a Python one's rules: `installing.ts` (installing.py: staged from a
  folder -- copied as shutil.copytree copies it, NOT_COPIED at every depth, links as links -- a git URL by `git clone
  --depth 1` as a process of its own with no prompt, or an index name; installed, updated in place keeping data/,
  discarded, uninstalled; `git ls-remote` for the newest commit; the index, GALAXIA_APPS_INDEX; staged apps a day old
  swept), `environment.ts` (the SDK's command run for an app with dependencies; deviation: whether it has any is read
  here too, the SDK's `dependencies` rule, so that an app with none is installed at once, as the Python installer
  installs it, and no Python starts -- a Python's start left an app found half installed in a catalog read meanwhile),
  `first_run.ts` (first_run.py's thread an async queue, one app at a time; the mark written once every default was
  tried, json.dump's indent and sorted keys), `catalog.ts` (app_catalog.py: `described` key for key, `cost` -- the same
  number as Python's for every app of the repository's -- the schedules' words, an update's changes, `updates` side by
  side), `requests.ts` (app_requests.py), `finding.ts` (now found again: `refind` says what was added, gone, changed;
  the version one more and its followers told), `installer.ts` (the part: its routes -- GET /api/apps/catalog, POST
  stage, install, discard, uninstall, GET /api/apps/requests and /api/apps/requests/<id> -- and the system tier's
  manage_apps calls, apps.catalog with who asks, apps.updates, stage, install, retry, discard, uninstall, decide).
  `main.ts` wires it: its answers with the gate, its routes with the front, a port listened on for each app found
  again, the first run with `--first-run` (the harness's platforms pass `--no-first-run`; `Platform(first_run=True)`
  makes one).
- **What it offers the other parts** (`protocols/installer.ts`): `Installed` -- the apps found, first party, an app's
  origin, found again and followed (apps/: a backend stopped, contributions woken; home/: the list read again), the
  version (the home's `apps_version`), an app's data folder and own Python (apps/' data.folder and command), the
  requests waiting (the home's `app_requests`). And what it asks of them, `CatalogParts`: an app's backend failed, how
  it opens, its settings, an agent told (apps/'), what adding it to a task does and may do, its windows open (places/').
  What adding an app to a task does is places/' already (its AppPolicy, 15.3); the rest, until apps/ and places/'
  instances are here, `main.ts`'s `standingIn` reads as app_settings.py and app_policy.py read it -- read only (a
  setting's first value from config.toml shown, not kept), none failed, none open, an agent's answer not told in its
  conversation (its `galaxia apps` reads it) -- each to be replaced by its part's (15.5, 15.3's instances).
- **Deviations from section 2's table**: the agents' requests to install are the installer's, not gateway/'s -- only the
  installer's routes and calls ask or answer one (routes.ts names /api/apps/requests installer/'s); `apps.choose` is
  apps/' (it writes app_settings.json, as POST /api/apps/settings does: owners.ts).
- **Checks.** The conformance suite's installer part grew from 4 scenarios to 8 (77 exchanges), recorded from the
  Python server and the same on three runs: an app from a local git repository (no history; apps.updates; an update
  staged with its changes, refused as an install, installed as one, its data kept; uninstalled with its data; a clone
  that fails in git's words), Settings' calls as the routes answer them, what is found and lost by hand (a broken
  folder and its uninstall), Galaxia's index (session.py's `index`: an app retried in the background failing, then
  installed; one staged by its name), an agent's install and uninstall approved, declined and read back, and the rest
  of the refusals. On the TypeScript platform: 0 differences, nothing not here yet; every other part 0 differences; on
  the Python server as recorded. tests/test_platform_ts.py holds the installer's scenarios in the Python job.
  test_app_installer.py (black box, on the harness: either server) carries test_app_first_run.py's first runs (that
  module gone) and test_platform_app_catalog.py's installer cases, and runs `galaxia apps install|update|uninstall|list
  --all` against the platform -- from a folder, from a local git repository by URL and by index name, updated to a new
  commit, in an agent's shell waiting for the user: 10 tests pass on both servers; it joins the CI leg
  python-platform-ts. test_platform_app_catalog.py keeps what the other parts own through the app manager (sorted as
  apps/'). The platform's tests: 40 (installing.test.ts's 10: a folder, a git repository, the refusals, the index, a
  first run with its mark and retry, the requests, the catalog's words, the SDK's command on a real Python).
  test_app_venvs, test_app_installing, test_layers, test_platform_conformance, test_testing_harness; typecheck, lint,
  format. The Playwright apps-page and fresh-first-run specs pass on the Python server (Chromium, 11); on the
  TypeScript platform they wait for home/ (15.4: their webServers wait for /api/home).

##### As built (15.5)

apps/, landed 2026-12-03 in two pieces (d3640993, a384fa86, and this paragraph). Live with nothing: no platform of
anyone's runs the bundle.

- **apps/** (`galaxia/platform/src/apps/`), each module's docstring carried over as its comments, rule by rule:
  `process.ts` (apps/process.py: each backend a process over the protocol on its stdin and stdout -- `wire.ts` the
  lines and their bytes, @galaxia/protocol's Peer the requests both ways, Galaxia's ids even -- the app's hello read
  first and Galaxia's after, another major refused and never started again; restarted after its backoff; stopped by
  its stdin, SIGTERM, SIGKILL; its log at <home>/apps/<name>/log, rotated; a Python app on shared/python.ts's
  Galaxia's Python with built.ts's `sdk` first on its path, the platform's own GALAXIA_PLATFORM_PYTHON taken out),
  `backend.ts` (app_backend.py's App as ProcessApp holds it: every handler; a request's stream relayed as events,
  chunks or frames; a file checked, `served.ts`), `host.ts` (app_host.py's jobs that are apps/': the apps found, found
  again as the installer's `follow` tells, a changed one's backend stopped; backends started on first need -- `[backend]
  python` refused with why, choice 10; notices; an app's messages to its agents; the edit guard's question),
  `events.ts` and `writes.ts` (an app's events checked and stamped; the host's writes in order through the log
  service, a run of one group's in one insert, held for a group with no log yet and tried again), `live.ts` (a
  following of an instance, read again as the log's feed rings), `tools.ts` (tools called, a tool its panel answers
  asked of its panels), `notices.ts`, `schedules.ts`, `settings.ts` (with app_policy.py's `choose`), `contributions.ts`,
  `own_agents.ts` (galaxia.db's own_agents, apps/' table; app_agents.py's Messenger, `start`, `adopt_all`),
  `native.ts` (the desktop app's link handed to the apps that ask `native_view`), `panels.ts` (api/panel_socket.py's
  apps side: ui.on_message, requests.stream, panel_tool, the page's handlers, settings told), `calls.ts` (the gate's
  answers owners.ts names apps/': events.*, tools.call, notices.*, panels.*, data.*, settings.get, badges.set,
  status.set, contributions.watch, commands.run, notify.settle, apps.watch, apps.handle, apps.choose, apps.start),
  `routes.ts` (GET /api/apps, /api/apps/events, POST notify, notices/settle, call, settings; each app's backend's
  /api/ on its origin), `control.ts` (the harness's /_test/ routes, with --test-control alone).
- **Between the parts**: `protocols/apps.ts` -- what apps/ offers (Host: a backend asked as an instance opens, closes,
  sleeps, moves and is attached; its panels told; the host's records written in order; the reader's choices; own
  agents; `tellAgent`) and asks of places/ (AppPlaces: where instances are, who may use them, a task's link, an
  instance opened and closed for apps.start). main.ts builds apps/ before places/ and hands each the other's (Places
  takes apps/' Host up front: places/' no_apps.ts gone); the installer's catalog parts that are apps/' (failed,
  opensWithAgent, settingsOf, tellAgent) apps/' own (main's `standingIn` gone). main.ts follows the log service's feed
  (each commit's group rung on the bus: hub.py's LogChanges) and, with live updates, starts Chat's and the Monitor's
  backends, adopts the apps' actors from before, runs the apps' schedules. gate/: a panel's connection takes a
  PanelSide (protocols/gate.ts) and knows whether its page is on this machine; `backendCalls` (a backend's hello);
  a backend's seat per instance. front/: answers sent as they come (`Res.stream`) and files with their ranges
  (`ranges.ts`: Starlette's FileResponse); an app's backend's /api/ handed to apps/. owners.ts: apps.start apps/'.
  @galaxia/protocol's check names a wrong argument's type as Python does ("not int"). supervised.py: a platform not in
  Python started without what ties it to an agent's session (`without_agent`), as the Python one starts its apps.
- **Deviations**: a backend whose start failed is stopped (the Python server left its supervising thread restarting
  it); a stream's failure told an app's backend says the call first (@galaxia/protocol's Peer); nothing else known.
- **Checks**: the platform's tests (apps.test.ts: a backend's hello and calls both ways, one ending mid-call failing
  the call "gone" and started again after its backoff, another major refused, its environment; a panel's tool
  answered, the panel hanging up mid-call -- the call's error "the panel went"; apps_kept.test.ts: writes in order and
  held, events checked, notices, contributions, settings, schedules, a file served, and the Python server's unit cases
  the harness's tests reach in for). The conformance suite: apps 9 scenarios (4 added, recorded from the Python
  server: its backend's answers as they come -- events, frames, a file's ranges, a download, refusals -- and over a
  panel's connection; apps.watch and apps.handle; notifications read back; its backend killed and started again), 0
  differences on the TypeScript platform, nothing not here yet; every other part 0 differences (link's
  an_app_s_event_through_the_log now counts its rows from its first: the scenarios before it start actors through
  agents/' POST /api/sessions, not here yet); places/an_instance_s_place passes; on the Python server every part as
  recorded. test_platform_ts.py holds apps' scenarios in the Python job. The harness's black-box tests on the
  TypeScript platform (test_testing_harness, test_app_contributions, test_app_launcher, test_app_node,
  test_app_notifications, test_app_process, test_galaxia_dx_platform, test_galaxia_instances_close,
  test_galaxia_settings, test_home_instances, test_page_socket, test_app_chat): 93 tests, 76 pass, the rest stopped
  at home/ (home.read, /api/home) or agents/ (config.*, agents.*, POST /api/sessions) not here yet -- none at apps/.
  App repositories against the TypeScript platform: Notes' 92 tests pass; Paper news' 34 but its platform test, which
  reads its notices from /api/home (home/), and with them read from the host's records instead passes -- its backend
  fetching in its process, its notification of one key, its schedule run by /_test/schedules. Typecheck, lint, format,
  test_layers, the kit's and @galaxia/protocol's and @galaxia/app's tests.
- **Left**: the in-process tests sorted as apps/' (test_platform_app_host, test_app_host_served, test_app_kit,
  test_app_notices, test_app_schedules, test_app_replaces, test_app_agent_messages, test_platform_app_catalog) still
  run against the Python server in its own process: their rules are the conformance scenarios', the harness's and the
  unit tests' above where those reach them; moved whole by 15.12 at the latest. A live notice's list and an app's
  instances in the home are home/'s to fold in (15.4: notices.ts's Kept is ready for it).
- **Afterwards** (2026-12-03, a follow-up of 15.8's): `application.start_app_agent`, missed here, is answered by apps/
  (calls.ts's `callbacks`, registered with link/ by main.ts beside places/' `application` calls): `galaxia actors new
  --<app>` starts an app's own agent on the TypeScript platform as on the Python one -- own_agents.ts's
  `startWithAgent`, what apps.start makes -- the app's refusal the agent layer's Refused, in its words. Conformance:
  apps/an_app_s_own_agent, recorded from the Python server (the command as an actor's shell runs it, the instance, its
  task and the agent's role, a folder not there, Notepad, and the page's apps.start), and gateway's
  what_an_agent_is_given_at_launch starting Scribe's agents that way again (the same arguments as recorded through
  apps.start) -- 0 differences on the TypeScript platform; apps_kept.test.ts's two cases. Live with nothing.

##### As built (15.4)

home/, landed 2026-12-03 in two pieces (be65c0d0, 80795e85, and this paragraph). Live with nothing: no platform of
anyone's runs the bundle.

- **home/** (`galaxia/platform/src/home/`, since step 15b `overview/`), derived only -- it writes no table and keeps nothing but the read shared and
  each read's changes -- each module's docstring carried over as its comments, rule by rule: `view.ts` (views/home.py:
  the agent layer's `home_agents` with every part's records folded in -- places/' folders, titles and tasks; reader/'s
  hidden, saved, seen and avatars; apps/' open notifications, its notices.ts's Kept read on from what was written
  since, each group's after its agents where its log was read; an app's own agents' roles -- FIELDS' order), `home.ts`
  (server.py's `home_view` and `read_home`: the shared read -- one read for every stream a change woke, read again once
  another rang or it is older than SHARED_SECONDS, one at a time, an async turn where the Python held a lock -- the
  groups each instance is in taken before the home's own instances are read, as the Python did; READ_TRIES for a change
  of groups or folders across a read; GET /api/home, its failure 500 in the Python's words), `hub.ts` (hub.py: Watch,
  Hub, AgentChanges), `records.ts`, `patch.ts`, `topics.ts`, `versions.ts` (sync/: the kinds are @galaxia/protocol's
  `HOME`, the page's copy; `diff` with Python's == -- objects by their keys, a number and true or false by value --
  `quiet`, topics, each read's changes made once per base, KEPT bases; `apply` is the page's alone,
  @galaxia/protocol's applyHomePatch, the platform applying none), `calls.ts` (apps/home.py: home.read, home.watch --
  whole, then each read's changes from the one sent before, cut to `topics`, every group's apps read first where
  `instances` is followed -- apps.list), `stream.ts` (api/stream.py: GET /api/stream's events in the Python's order --
  the agent, the other actors, the home -- each sent as soon as it is read, keep-alives, `home-patch`; an `agent` that
  is no yes or no not found, as FastAPI's validation was answered).
- **Between the parts**: `protocols/home.ts` -- what home/ offers (`HomeView`: the shared read, a stream's watch, the
  actors the pages show -- what agents/' panes read and wait on in 15.6, as the Python's apps/pane.py read its host's
  `home_view` and waited on its `hub`) and what it asks (`HomeParts`, handed in by main.ts: AgentAPI and its `rings`;
  places/' join, changes counted, tasks, titles and instances; reader/'s marks and avatars; apps/' own agents, notices
  and GET /api/apps' list; the installer's apps_version and requests). The bus's changes ring the hub -- but the log's
  ("log": they told the Python hub's listeners alone, apps/', never its streams); the agent layer's `rings` ring the hub
  alone, never the bus (with the log followed they told the Python hub's listeners nothing). main.ts follows them as the
  platform starts, reads the home once after Chat's and the Monitor's backends start (server.py's `_chat_started`),
  and tells reader/'s Rest the actors the pages show.
- **Fixed on the way**: the installer's `version()` (the home's `apps_version`) was one behind the Python's: its first
  find counts as a change, as the Python host's did once it found any app (installer/finding.ts).
- **Deviations**: none known. A map keyed by a name JavaScript takes for an array index ("10") lists its keys first,
  where Python kept them as written (DESIGN.md, section 5): a group or instance so named would set a field's keys in
  another order; none of the home's are numbers.
- **Checks**: the platform's tests (home.test.ts, 19: diff on the page's 28 fixture cases and applyHomePatch back;
  Python's ==; quiet; topics; one diff per base; the hub's rings and counts; the shared read's one read for a burst, its
  order, READ_TRIES, the home's fields in their order; the patches' order on home.watch and /api/stream). The
  conformance suite: home 8 scenarios (4 added, recorded from the Python server and the same on three runs: home.watch
  past its first item -- a folder, a save, a task, a hide, actors looked at carried by the next change -- each item's
  base the v before it, the patches applied to the home sent whole making the home read now; topics and their
  refusals; /api/stream's other actors, its order and its home-patch; an app's instance and its notification in the
  home, /api/home's and as the patches bring and settle them, apps.list of a group), 0 differences on the TypeScript
  platform, nothing not here yet; every other part 0 differences, its "not here yet" agents/' and gateway/'s alone; on
  the Python server every part as recorded. test_platform_ts.py holds home's scenarios in the Python job. The
  Playwright list, folders, groups, tasks, tabs and layout specs on the TypeScript platform (Chromium, as the
  browser-platform-ts leg runs them; 24 files, 143 tests): 128 pass; the 15 that do not all wait on an agent's pane --
  Chat's view of its turns, its grip (`.fl-grip`), its minimized history -- or the Monitor's cards' turns, which are
  agents/' calls (15.6), and pass on the Python server. The harness's black-box tests of the python-platform-ts leg on
  the TypeScript platform: 213 tests, 182 pass, the 30 that do not stopped at agents/ (config.*, agents.*, POST
  /api/sessions) or docs/ (docs.open) not here yet -- none at home/ (apps/' 17 stopped at home.read and /api/home pass).
  Typecheck, lint, format, the import rules, test_layers, test_platform_conformance.
- **Left**: `--out` (a page with its data inside it: the home's snapshot, the avatars as kept, front/'s page with its
  scripts inside it) still refused by the TypeScript platform; the in-process modules sorted as home's
  (test_platform, test_platform_live, test_platform_views_home) still run against the Python server in its own
  process -- their rules the scenarios' and home.test.ts' above where those reach them.

##### As built (15.8)

gateway/, landed 2026-12-03 in two pieces (a17ec9a9, the conformance suite's part, recorded from the Python server;
55972705, the part) and this paragraph. Live with nothing: no platform of anyone's runs the bundle.

- **gateway/** (`galaxia/platform/src/gateway/`, since step 15b `tool_gateway/`), each module's docstring carried over as its comments, rule by rule:
  `mcp.ts` (mcp.py, by hand on the MCP SDK's types alone -- choice 3: `@modelcontextprotocol/sdk` a dev dependency,
  imported as types, so the bundle carries none of it -- initialize with the version asked or 2025-06-18, ping,
  tools/list with each endpoint's listing kept and told, tools/call, a notification or a batch of them 202 with no
  body, every refusal in the Python's words: -32700 400, -32600, -32601, -32602, a tool not listed now a result the
  model reads, a call's failure "<its type>: <its words>", params not an object where they are read Python's
  AttributeError, 500), `tools.ts` (tool_gateway.py: the apps on, offered and their tools as MCP lists them; the
  instructions, with `galaxia apps` for a harness given no MCP server and LEAD for a coordinator agent; what a session
  is given at launch -- the apps' server at /mcp/<the id it started as>, a "task" app's words, its edit guard's hook
  at /api/apps/guard, the query as urlencode writes it; a call resolved to the one instance it may use, a "group" app
  opened, refusals naming where one is; apps_list, apps_help, apps_mine, apps_call, platform_ls; what `galaxia apps`
  lists), `gateway.ts` (the part: POST /mcp/<actor> -- an actor it does not run -32001, 404 -- POST /api/apps/agent
  and /api/apps/agent/call, as api/apps.py's apps_mcp, apps_agent, apps_agent_call answered them, the agent layer's
  refusal 400 with its details; the calls back `contributions.launch` and `listed`; each listing of an agent's apps'
  server told the agent service as its op `listed`, by the url it was given, which types a session's first message once
  its tools are listed).
- **Between the parts**: `protocols/gateway.ts` -- what gateway/ asks (`GatewayParts`, handed in by main.ts): AgentAPI's
  sessions (link/), the apps found and which are first party (apps/, the installer), who may use what and the
  instances (places/' access, instances, tasks, app policy, platform_ls), a tool called (apps/'). Its origin is set once
  front/ listens (`http://127.0.0.1:<port>`, as the Python's ORIGIN); until then a launch is given nothing. link/'s
  AgentLink gains `tell` (client.py's `_tell`: an op answered by nothing, while connected, dropped while not), and its
  hello now names the service `contributions`: the agent service asks the TypeScript platform what an agent is given at
  launch, where before it treated the platform as away for it and launched every agent with no apps' tools.
- **MCP as harnesses really ask it** (15.0 built its requests from their shapes): `tests/platform_conformance/
  capture_mcp.py` runs the installed `claude` and `codex` against a scratch test home's platform, a recording proxy
  before an actor's apps' server, each harness's model a fake on this machine that calls apps_mine once (each harness
  with a configuration folder of its own and a made-up key: no credentials, nothing leaves the machine), and keeps
  every request as sent (mcp_requests.json). Found: Claude Code 2.1.335 first probes `server/discover` (MCP's
  2026-07-28 draft, its headers `mcp-method` and `mcp-protocol-version`), takes -32601 and initializes at 2025-11-25,
  then opens a GET stream (404 here, and it goes on without one), and sends tools/call with a `_meta` of its own; codex
  0.169.1 initializes at 2025-06-18, sends tools/list and tools/call with `_meta` (its progress token, its turn's
  metadata) and gives the model an MCP server's tools in a namespace of their own. Both harnesses, run through the proxy
  against the TypeScript platform as against the Python one, got the same answers, status, type and cache headers.
- **Deviations**: none known in what is answered. Where a body is not JSON, JSON.parse refuses what Python's json
  reads (NaN, Infinity, a body in UTF-16): "not JSON" here; a route's body not JSON is said in the JSON reader's own
  words (front's `jsonBody`, every part's routes alike -- the scenario holds its status alone); an integral float in a
  tool's schema is printed by apps_help as an integer (the manifest reader's, 15.2). `on()` and `instructions(cli,
  head)` take no group: the Python's took one it never read.
- **Found, left as the Python server does it** (the freeze; each a fix for both servers, choice 7, not made here):
  a "group" app with any number of instances (Shelf) is opened anew at each call of an agent in no task with one --
  `resolve` reuses only an instance it may use through a task, so a group's own instance never counts (the scenario
  pins it: three calls, three Shelves); and `application.start_app_agent` (`galaxia actors new --<app>`, apps/' since
  15.5) is not answered by the TypeScript platform: "not here yet" -- the scenarios start an app's own agent with
  apps.start and message it with `galaxia actors send`. (Both since done: the second, 15.5's "Afterwards"; the first,
  the next paragraph.)
- **Fixed in both servers afterwards** (2026-12-03, choice 7's bug fix): a "group" app with any number of instances is
  no longer opened anew at each call of an agent that may use none through its task. The rule, from `resolve`'s own
  (the one it may use, if one; else one opened for its group and folder) and the page's `reuse` (apps.open: one open
  at that folder and in no task): its task's one, if one; else, for an app with any number, the one open at the
  agent's folder and in no task, else the group's one if exactly one is open, else one opened at its folder; an app of
  another kind as its `instances` finds one, as before (tool_gateway.py's `_group_s`, tools.ts's `groupS`). The reuse
  is one function a side: access.py's `reusable` (organize.py's `_open_at`, moved) and places/open.ts's `reusable`
  (`GatewayParts.reusable`). Conformance: gateway's tools scenario recorded again from the fixed Python server (one
  Shelf for the three calls), and a_group_s_app_with_any_number (another folder: the group's one; two open: one opened
  at its folder, then kept, for it and another agent there) -- 0 differences on either server; a unit test each side
  (test_platform_app_host's GatewayTest, gateway.test.ts). Live: the Python server's behaviour changes --
  `update-platform.sh`, then `galaxia restart --web`.
- **Checks**: the platform's tests (gateway.test.ts, 15: MCP's answers to what no harness sends; on fake parts, a
  coordinator agent's every app, an edit guard given at launch, `instance` taken or refused, a group's app opened,
  `galaxia apps`' listing, the listings told, the calls back; 98 of the platform's 99 pass, one skipped). The
  conformance suite's gateway part grew from 4 scenarios to 10 (the Session now makes actors as an actor's `galaxia
  actors new` does, over the agent service as agent c1, so the part waits for no agents/ call, and reads what each
  harness's stand-in was started with, GALAXIA_STUB_LOG): recorded from the Python server, the same on five runs of
  each server; on the TypeScript platform 0 differences, nothing not here yet; every other part 0 differences; on the
  Python server every part as recorded. Among them `galaxia apps list|help|mine|call`, `galaxia tasks` and agapps run
  as an actor's shell runs them, and what a codex, a Claude Code and an Antigravity actor and Scribe's own agent on
  Claude Code and codex are given at launch -- the same arguments from both servers. test_platform_ts.py holds the
  gateway's scenarios in the Python job. The python-platform-ts leg's modules on the TypeScript platform: 226 tests,
  the 35 that do not pass all stopped at agents/ (30 saying so) or docs/ calls not here yet. Typecheck, lint, format,
  the import rules, test_layers, test_platform_conformance.
- **Left**: the in-process tests of the Python server's gateway -- test_platform_app_host's GatewayTest and
  GatewayServedTest (sorted as apps/'), test_platform_apps' listing record (the Python server's own) -- still run
  against it in its own process: their rules the scenarios' and gateway.test.ts' above.

##### As built (15.7)

docs/ and @galaxia/livedocs, landed 2026-12-03 in two pieces (59955d39, f76fa7fc, and this paragraph). Live with
nothing: no platform of anyone's runs the bundle.

- **@galaxia/livedocs** (`frontend/packages/livedocs`; choice 8): livedocs.py's merge, rule by rule, its docstrings
  carried over -- no I/O, held environment-neutral by the lint (no Node, no browser API outside its tests): `difflib.ts`
  (CPython 3.13's SequenceMatcher: `isjunk`, autojunk's popular elements, find_longest_match's order of looking, the
  matching blocks' queue and their joining, opcodes -- its `j2len` two typed arrays, the same lengths read in the same
  order), `text.ts` (str.splitlines(True)'s line ends, code points, repr), `merge.ts` (hunks, both, guarded,
  theirs_guarded, syncs, meets, merge), `change.ts` (a Yjs text made to hold another: lines, then code points within
  lines up to FINE code points), `conflict.ts`, `base.ts` and `room.ts` (Room: join, leave, edit, aware, hold, check,
  settle, take, view, put, propose, save). Yjs 13.6.33, the version galaxia-fileedit's panel bundles. Positions are
  Yjs's UTF-16 units throughout, where pycrdt's were UTF-8 bytes converted as the state was answered (`_utf16` gone:
  section 5); a merge's conflicts are placed in UTF-16 units where Python counted code points. The file is a `Disk` the
  caller gives (its signature, its text read between two looks that agree, a write in place if unchanged), as are the
  clock and the ids.
- **docs/** (`galaxia/platform/src/docs/`, since step 15b `live_docs/`): `docs.ts` (LiveDocs: one room per real path whatever app opened it, looked
  at every POLL, its zone let go ZONE_GRACE after its last page, closed LINGER after unless something waits in it; a
  folder's listing with AgentAPI's `writers`, `waiting`, `proposed`), `files.ts` (read, the Disk over node:fs, a write
  through a temporary file named as mkstemp names one, keeping the mode; resolve; create, os.makedirs' rules; Go to
  file's list, `git ls-files` run without blocking), `paths.ts` (os.path's normpath, split and Python 3.13's realpath
  walk; an OSError's words, "[Errno 13] Permission denied: '/x'"; st_mtime; getpass.getuser), `about.ts`, `calls.ts`
  (docs.* as apps/calls.py and app_docs.py answered them: each connection's seat an editor, the stream's items {name,
  value} with their updates as bytes, refusals 400 in the file's, the OS's and the agent service's words; docs.changes
  asking Chat's backend through apps/' Host.request, as chat_turns.py did), `routes.ts` (POST /api/apps/guard, asking
  apps/' guard; GET /api/files/changes; a query's name missing, or a number that is none, 404 "not found" as the
  Python's validation was answered), `service.ts`. What it needs of apps/ (`protocols/docs.ts`'s DocsNeeds: the guard, a
  backend asked) are apps/' Host's own, which main.ts hands it (`AppsAsked`, its shape); no part imports docs/.
- **Deviations**: docs/ starts a process, git, for Go to file's list (rule 3 extended in the import rules' test).
  docs.changes asks Chat's backend, as the Python server does, not @galaxia/turns in the platform's process (section 3,
  15.1's As built): its answer is @galaxia/turns' either way; in-process it would need agents/' reads of an agent's
  events (15.6) and a second keep of each agent's view beside Chat's -- left for after 15.6. A file found being written
  as it is opened is tried again after 50 ms up to five times with the event loop held (the Python slept its request's
  thread). The merge runs on the event loop, synchronously, where section 8 asked a worker thread past ~20 ms: measured,
  a page's edit and a change on disk merged (`check`) and an actor's change put in -- DESIGN.md's 8,738 lines (0.9 MB)
  105 and 116 ms (the Python server 117 and 238 ms, on its watcher's thread, holding the GIL); 40,000 lines (1.5 MB) 532
  and 642 ms (Python 9.1 and 10.5 s); a file of a few hundred lines, under a millisecond. A worker would make every
  room's operations async under a room lock (the Python's RLock): left, below (done since: "Afterwards").
- **Checks**: the parity corpus (`tests/test_livedocs_parity.py`, 6 s; sorted as the Python server's own: it goes with
  it): 3,500 SequenceMatcher cases -- lists of lines and texts by code point, autojunk on and off (359 with popular
  elements), junk -- the same blocks and opcodes as difflib's; 1,929 merges -- successive versions of seven files of
  this repository's history (nine each, in three orders: the pages a version behind the file, ahead of it, reverted),
  with conflict zones, conflicts still open and "never" at random lines, and histories made by random edits of the
  files, wide characters among them -- 638 with conflicts (901, 259 of the zone): the same text, conflicts and count
  kept as livedocs.py's, every one (a port made wrong on purpose, `>` as `>=`, differs in 149). The library's tests (16:
  ChangeTest's and MergeTest's, difflib's own examples, autojunk) and the platform's (docs_room, docs_put, docs_files:
  65 -- test_platform_editor's RoomTest, PutTest and WritersTest, the latter on a stand-in of AgentAPI's `writers`,
  test_platform_editor_open's and _view's, the calls as the gate hands them). The conformance suite: docs 7 scenarios (5
  added, recorded from the Python server and the same on three runs: a change on disk merged and a conflict settled, an
  actor's change live and proposed, a page that asks, the folders, an attached app's guard and the routes' refusals), 0
  differences on the TypeScript platform; its two "not here yet" agents/' (docs.changes and /api/files/changes reach
  Chat's backend, whose agents.events is 15.6's); every other part 0 differences; on the Python server as recorded.
  test_platform_ts.py holds docs' scenarios in the Python job; test_platform_editor's panels' cases pass on either
  server. App repositories on the TypeScript platform, each on scratch homes: galaxia-fileedit's Python tests (37),
  Files' (7) and LaTeX's (58, 2 skipped) pass, as on the Python server; their Chromium browser tests -- fileedit 2 of 2,
  Files 5 of 6, LaTeX 3 of 13 (4 skipped), all passing on the Python server: 8 of LaTeX's stop only at their last step,
  the home put back (POST /api/discard, agents/'), every step of the file's before it passing -- Review's proposals made
  through gateway/'s MCP and accepted, the mode's menu, the file kept open across tasks, the fold, Overleaf's menu; the
  other three at agents/ (Chat's pane's message box, agents.list's closed actor and its actors to send lines to); none
  at docs/. The python-platform-ts leg's modules on the TypeScript platform (226 tests): test_platform_editor's pass;
  what fails is at agents/ -- 30 "not here yet" and 3 that wait on its answers (Chat's view of turns, config.read, an
  agent's call's kind) -- or two whose test platform's supervisor ended before it listened, passing run again; none at
  docs/ (15.4's docs.open). Typecheck, lint, format, the import rules, test_layers, test_page_build,
  test_platform_conformance.
- **Left**: the merge in a worker thread for large files (above: done since, below); docs.changes on @galaxia/turns
  in-process once agents/ is here; the in-process modules sorted docs' (test_platform_editor's in-process classes,
  test_platform_editor_open, _view) still run against the Python server, their cases ported.
- **Afterwards** (2026-12-03): **a large file's merges off the event loop.** @galaxia/livedocs' operations that merge
  or diff (a change on disk taken in, a save, a conflict settled, an actor's change put in or proposed) are Steps
  (`asks.ts`: a generator yielding each Ask -- a three-way merge, a text's edits, two lists of lines' opcodes: strings
  in, data out -- and given its answer; change.ts split into `edits` and `apply`); the Room's methods run them with
  every ask answered at once, as before (the parity corpus the same, every case). docs/ runs each room's operations
  one at a time in the order asked (docs.ts's `queued`: at once where none of its room's waits, the Python's room
  lock), and answers their asks by `merges.ts`: at once up to INLINE_MAX (200,000 characters an ask: a change on
  disk merged into a 66 KB file, ~5 ms), past it -- or for a room one of whose asks took over SLOW_MS (20) -- by a
  worker_threads worker, the platform's bundle run again (`workerData` says so; main.ts runs only on the main thread),
  started on the first such ask; a failed worker's asks answered on the loop, said on stderr. Measured: a 0.9 MB file's
  change on disk merged held the event loop 273 ms with the merge on it, 15 ms with it in the worker (another room's
  call answered in 15 ms); on a TypeScript platform, GET /api/home read over and over while it merges -- 0.9 MB:
  slowest 400 ms before, 12 ms after; 1.8 MB: 1,288 ms before, 31 ms after (the merge itself 0.8 and 1.7 s from the
  file's change, as before). A page's edit typed during its own room's merge is applied after it. Checks: the docs
  conformance part with a_large_file (recorded from the Python server: 132 KB, merged in the worker on the TypeScript
  platform) -- 0 differences on either server; docs_merges.test.ts (the worker's answers the same as at once, the
  thresholds, a failed worker, the loop's stall both ways, a room's operations in order); test_platform_ts's
  LargeMergeTest (the home read); test_livedocs_parity; the docs tests made async (65). Live with nothing: no
  platform of anyone's runs the bundle.

##### As built (15.6)

agents/, landed 2026-12-03 in three pieces (5fde1046, the two fixes its checks found; d72fc438, the conformance
suite's part, recorded from the Python server; 33af0a98, the part) and this paragraph. Live with nothing: no platform
of anyone's runs the bundle.

- **agents/** (`galaxia/platform/src/agents/`), each module's docstring carried over as its comments, rule by rule:
  `pane.ts` (apps/pane.py: the system tier's `chat` calls -- an agent's group the call's, else its session's, else the
  instance's, else refused; Chat's send, refused `busy` where its box cannot take it; a pasted picture kept in
  `<home>/uploads` (`uploads.ts`: galaxia_home.py's save_upload, with mimetypes' guess of a picture's name); the
  terminal opened or resized, then what it prints from all that is kept (`agent_pane.ts`: agent_pane.py's
  terminal_output, detail_of, signature); type, resize, image, history, context, rename, close, reopen, discard; the
  History view's reads; history.build, complete, job, stop, save), `views.ts` (its three streams: agents.view -- the
  agent as the home lists it, then the harnesses' facts, then its detail, each sent only as it changes --,
  agents.watch_events, agents.now with `recordNow`; each woken by home/'s hub as the page's stream is, after a wake
  COALESCE for the rest of a burst, KEEPALIVE without one), `calls.ts` (apps/calls.py's agents.* of the public
  contract: list, harnesses, state and states with `asking` and `failing`, send -- to an attached agent apps/'
  sendAgent, to any other apps/' Messenger, "gatherer" the group's coordinator agent started by places/ --, answer,
  interrupt -- Esc only while it works or asks, or a message sent within OPENING_SECONDS opens its turn, on the
  platform's one clock --, transcript, start), `starts.ts` (organize.py's `start` and `coordinator`: agents.create and
  agents.coordinator; api/sessions.py's POST /api/sessions and /api/discard), `config.ts` (apps/config.py: config.read,
  model, defaults, save), `errors.ts` (calls.py's `serve`: the agent layer's refusal by its kind), `values.ts` (an
  argument read as Python's str(), int(), float(), bytes(), list() read it, refused in Python's words). The 43 calls
  owners.ts gives agents/ are answered: every agents.*, history.* and config.* call but config.look (the page's),
  agents.attached, attach and detach (places/') and agents.save (reader/'s). "Models" are config.model's.
- **Between the parts**: `protocols/agents.ts` -- what agents/ asks (`AgentsParts`, handed in by main.ts): AgentAPI
  (link/); home/'s shared read, a watch on its hub and its times (`HomeView` gains `timing`); places/' coordinator
  agent, the agents attached to an instance and the instance whole; apps/' Host as `AppsForAgents` (sendAgent,
  startAgent, its Messenger's send); the uploads' folder; the clock. main.ts's lifeline is `shared/lifeline.ts`
  (main.ts at its 500 lines).
- **Fixed on the way** (two differences of the TypeScript platform's from the Python's that this phase's checks found;
  their own commit): a call of an app's backend answered by a stream -- agents.now, agents.watch_events, but
  events.subscribe too -- went out as a value (apps/' Host handed @galaxia/protocol's Peer the gate's Streamed, a class
  the Peer does not know): Chat's backend waited on every view for good. `apps/streamed.ts`'s peerAnswer makes it the
  protocol's stream, an item's refusal a failure of its kind. And the capability check's refusal (@galaxia/protocol's
  `check`, and apps/' served.ts) said the capability's name alone, where galaxia_interface's `_asks` says what it is for
  first ("Scribe does not ask for seeing the gatherer's actors as its list shows them: ... (capabilities.actors)").
- **Deviations**: none known. (As 15.2's connection, a failure inside a stream that is not a refusal ends the stream
  with an error; the Python's thread ended it with nothing sent.)
- **Checks**:
  - *The conformance suite*: agents 14 scenarios (9 added, recorded from the Python server and the same on three runs:
    an agent's pane's view and its changes, its own now, its events -- a page, stored whole, a body, a type,
    watch_events past its first page, rows counted from the scenario's own --, its terminal -- opened, typed, resized,
    Esc refused while idle, followed again from all that is kept, its exit, none --, the group's history -- the History
    view's reads, a model's job, what it made saved, history.build --, a pasted file, reopened and closed, a
    coordinator agent, and the public agents.* calls of Scribe's and Beacon's panels): 0 differences on the TypeScript
    platform, nothing not here yet; every other part 0 differences and nothing not here yet anywhere (gate's, link's,
    places', reader's and gateway's waits on agents/ gone, docs.changes through Chat's backend answered); on the Python
    server every part as recorded. test_platform_ts.py holds agents' scenarios in the Python job.
  - *test_galaxia_pane* (29 tests) passes on both servers; it no longer reaches into the Python server -- the one
    check through galaxia_interface's `check`, what is served through the panels' hellos, agents.now's rule written in
    the test -- and leaves sorted.py's list. The python-platform-ts leg's modules on the TypeScript platform: 226
    tests, every one passing (1 skipped) -- the 33 that stopped at agents/ in 15.7's run among them.
  - *Playwright on the TypeScript platform (Chromium)*: the chat, chat-data, chat-esc, chat-frame-page, chat-place,
    chat-place-shown, terminal, turns, views, panes, panes-shown-placed, pane-close, pane-home, mini-history and
    coordinator-folders, -tabs, -totals specs, 69 tests; and 15.4's list, folders, groups, tasks, tabs and layout specs,
    143 tests -- the 15 that waited on agents/ among them: every one passing, each list run alone; run as one, on the
    final tree, beside the harness's tests, 211 of 212, groups-app's "the frame that has them keeps them" (a key's
    focus) passing again run alone.
  - *Chat's views through each server, on clones of the shared copy of the user's home*
    (`tests/platform_conformance/chat_views.py`: Chat's backend's driver, @galaxia/turns, its pages and bodies asked
    of the server under test through the system tier, each agent's own now its agents.now's; the 8 longest sessions
    and 32 at random): 80 of 80 views the same, each made cold and kept (352 turns in the 40 cold views, 1,111 pages
    and bodies asked each side). Cold views 29.8 s in all on the Python server, 23.0 s on the TypeScript (medians
    151 / 173 ms); kept 0.36 / 0.28 s; every session's agents.now at once, each its own read of this home -- the agent
    layer's cold cost, live updates off -- 573 / 552 s.
  - *No slower*, each server on a scratch test home of its own, interleaved, 3 runs a side, medians of the runs'
    medians (ms, Python / TypeScript): typing in an agent's terminal (tests/probe/terminal_speed.py, Chrome, 5 rounds of
    50 keys a run, each key to its echo drawn) 1.2 / 1.0 (p95 1.5 / 1.3), 8 MB printed 7.2 / 7.2 MB/s; a pane's calls
    on the page's connection, 40 each a run (a scratch script, `bench.py`): Chat's send to a stub agent's terminal
    233.6 / 235.7 (the agent layer's typing into the box is all but 2 ms of it), Esc after it 4.6 / 4.7, an events page
    of a turn 3.5 / 3.4, of 200 events 15.6 / 13.4, a body whole 0.95 / 0.93, the detail 1.45 / 1.32, agents.now's first
    item 4.3 / 4.2, agents.watch_events' first page 1.3 / 1.0, agents.state 0.79 / 0.62, agents.view's first item
    (the agent as the home lists it) 0.53 / 0.21.
  - The platform's tests (agents.test.ts, 16: what agents.state says an agent asks and why it fails; an agent's record
    as agents.now answers it; a terminal's output as it comes; a stream's signature; an agent's group; busy; the
    refusals by kind; a pasted picture; agents.view's order and a change; agents.now; Esc's rules; the public
    agents.send's ways; Python's float() and bytes(); and apps_kept's backend's stream relayed): 188 of 189 pass, one
    skipped. Typecheck, lint, format, the import rules, @galaxia/protocol's tests, test_layers,
    test_platform_conformance.
- **Left**: `tests/probe/chat_speed.mjs` and `views_speed.mjs` (a first pane, a switch, Esc in the page) are stale on
  main against either server -- they read the page's own list (`#agents`), the Sidebar's frame since it is an app,
  and views_speed the dropped GET /api/chat -- so not run (monitor_speed.mjs was brought up to date in 15.1; these two
  are to be, the same way); the in-process modules sorted the agent layer's (test_local_api_*, test_platform_sessions,
  ...) still run against the Python server in its own process; docs.changes still asks Chat's backend (15.7's Left).
  (The two probes: brought up to date in 15.10.)

##### As built (15.10)

Side by side on the user's home, and the switch rehearsed -- landed 2026-12-03 in eleven pieces (9884a9c5, 16186a5f,
f4319558, 3ac141bd, eca75445, 1d14b88e, 99e2a546, 3477b156, cccfbbe1, bd22ff41 and its follow-up) and this paragraph.
Live with nothing until a trial is wanted (nothing the Python server answers changed; the `galaxia` command's
`--platform` is new): after update-platform.sh, `galaxia restart --web --platform ts`, and back with `--platform
python`.

- **Loose ends.** (1) apps/a_tool_and_its_events: its events said by their place among the scenario's own, not by
  their rows -- Notepad's backend tells an agent attached what the notepad holds, a write of its own landing before
  or after the agent's next event as its process gets to it (the flake: 173 or 174); recorded again from the Python
  server, 10 runs a server, 0 differences. (2) Keys named as numbers: a plain object lists a key that reads as an array
  index ("10") first, so the home's titles, saved, seen, hiding, folders, places and tasks of groups "10", "9" and "g"
  came out "9", "10", "g" where Python answers "10", "9", "g" (rows ORDER BY group_name), and the home's patches in
  that order. `shared/keyed.ts`: `keyed()`, a plain object to every reader (a Proxy whose ownKeys is the order put in,
  as a dict's), used by every producer of an object keyed by groups', actors' or instances' names; `copied`, JSON's
  deep copy keeping it (the home's versions); `packed`, @galaxia/protocol's pack keeping it (the sockets' and the apps'
  pipes). Conformance home/groups_and_an_instance_named_as_numbers (groups "10" and "9" beside "g", each with actors, a
  folder, a task, a title, a save, a look, hidden, filed, placed; an instance named "2" with a notification keyed "2";
  every object with a key named as a number said with its keys' order, through /api/home, home.read, home.watch and
  its next patch, apps.list, GET /api/apps, `galaxia groups`, an actor's folders, apps and platform_ls): recorded from
  the Python server, 0 differences on either (3 on the TypeScript before). (3) `--out` on the TypeScript platform:
  home/'s `snapshot` (AgentAPI's `snapshot`, the parts' records and notifications folded in, each actor's avatar as
  kept and none given) and front/'s page with it (server.py's `page(snapshot)`, `side_snapshot`, `_inlined`); where the
  Python server reads the log itself, the TypeScript one asks the agent service as a client (link/'s `openClient`: its
  hello names no service, so a platform running on the home is called back as before). test_platform_ts's OutTest:
  both servers' pages of a test home, the page around its data the same bytes, its data the same but its read time,
  galaxia.db untouched. (4) The probes chat_speed and views_speed on the page as it is (the Sidebar's frame for the
  list, #pane-here's for Chat, log.db, the Launcher's new tab, an actor's latest message by agents.events; MODES=page
  for a checkout before step 4c), every measure taken on both servers -- run twice a server, interleaved, in Chrome
  (ms, medians, Python / TypeScript): views_speed's open 29.2, 28.3 / 28.1, 28.4, switch 12.6, 11.3 / 11.1, 12.6,
  Details 26.3, 27.5 / 27.7, 26.2, History 29.6, 29.2 / 28.6, 29.6, Transcript and Messages 30 / 30; chat_speed's
  first open 177, 92 / 117, 92, a switch to an actor not shown 31.5, 29.7 / 25.6, 30.1 and to one shown 11.7, 14.6 /
  16.4, 17.7, a message shown 3.0, 5.3 / 4.1, 7.1 and in the server's view 46 / 39, Esc 3.7, 5.4 / 6.1, 7.4, an answer
  2.8, 4.9 / 2.5, 4.0, typing 9.1, 10.6 / 9.9, 9.7 (a key to its frame), four panes' renderers 822, 770 / 756, 775 MB.
- **Which platform runs** (galaxia/cli/supervised.py, choice 12): `galaxia start|restart --platform python|ts`, else
  config.toml's `[platform] server` (settings/agents.py's `platform_server`), else the one the supervisor ran last where
  `--platform` named it -- a trial, kept through `galaxia restart --web` (an update's) and a stop and start until the
  supervisor ends -- else DEFAULT_PLATFORM ("python" until 15.11). The web service's labels keep which and why
  (`platform`, `platform_by`); `galaxia status` names it; a start beside the other platform says how to switch; a wrong
  name refused; the TypeScript one checks Node 22.13 or newer and its bundle (built first in a checkout). The foreground
  `galaxia start` (--out, --routes, a test's) runs either. test_galaxia_supervised's PlatformChoiceTest.
- **The whole comparison** (tests/platform_conformance/side_by_side.py; the harness's Platform gains `agents_live`):
  each server on an APFS clone of the shared copy of the user's home (547 actors in 12 groups, 6 app instances open, a
  3.5 GB log), under a supervisor of its own, its agent service with live updates (warm, following the log, as
  anyone's) and the server without them (nothing of its own started), the stub in every harness's place; the reads
  made three passes over in one order -- clones.py's (the home, home.read, home.watch per field, apps.list, the
  catalog, the requests, config.read; each group's apps, events and tasks; 40 sampled agents' state, detail,
  transcript, history, events, tasks, platform_ls and `galaxia actors folders`) and beside them the page's and panels'
  calls (ui.all_actors; each sampled agent's agents.view -- its first three items -- agents.now and
  agents.watch_events, its MCP tools/list, docs.listing of its folder; the Monitor's cards of the sample through its
  backend, six a request; each open instance's panel calls) -- 598 reads a pass. Three rounds, the sides' order
  swapped in one (the first two asked agents.view with neither part, a refusal both sides gave alike; the third as
  the page asks it): **every answer the same**, 1,794 a side a round, 0 differences in any. Times (ms, the median of a
  kind's warm reads, Python / TypeScript, the three rounds): what is the platform's own, faster -- home.watch's first
  item 0.48 / 0.19, 0.63 / 0.17, 0.43 / 0.17; docs.listing 0.42 / 0.26, 0.42 / 0.24, 0.43 / 0.25; apps.list 1.10 /
  0.83, 1.49 / 0.72, 1.00 / 0.73; a panel's calls 1.33 / 0.86, 1.46 / 0.83, 1.50 / 0.96; MCP tools/list 19.6 / 16.4,
  19.3 / 15.3, 19.2 / 16.5; what the agent layer's reads make most of, the same within their own spread --
  agents.view (round 3) 15.5 / 17.3, agents.state 1.6 / 1.4, 2.3 / 1.2, 1.6 / 1.4; agents.detail 17 / 16, 22 / 16,
  16 / 16; agents.events 27 / 20, 29 / 20, 24 / 20; platform_ls 530 / 533, 568 / 515, 519 / 523; `galaxia actors
  folders` 515 / 495, 549 / 494, 500 / 508; the Monitor's cards 225 / 198, 222 / 173, 291 / 221; /api/home 91 / 62,
  56 / 56, 85 / 86; home.read 100 / 79, 113 / 66, 99 / 77 (a group's events of the largest group 1.8 to 9.8 s on
  either side, round to round: the agent layer's). A pass whole, Python 103, 59, 58 s / 74, 65, 66 / 92, 59, 58;
  TypeScript 93, 64, 58 / 79, 52, 56 / 78, 59, 59; listening after its start 1.0 to 1.25 s, 0.66 s. **Busy**, eight
  pages at once for 60 s (home.read, apps.list and a sampled agent's state and events, over and over): calls answered
  3,407, 3,480, 3,445 (Python) and 3,788, 3,605, 3,776 (TypeScript), none failed; medians (round 3) home.read 267 /
  251, agents.state 213 / 195, agents.events 50 / 39, apps.list 1.7 / 0.8. **Chat's views** (chat_views.py, now with
  `--agents-live`): the 8 longest sessions and 32 at random, Chat's backend's driver asking each server -- 80 of 80
  views the same (cold and kept); cold 26.1 / 25.4 s in all (medians 118 / 117 ms), kept 0.25 / 0.25 s, every
  session's agents.now at once 0.05 / 0.09 s.
- **Memory and the event loop**, under that load (the home's 547 actors, 12 groups, its open instances; the passes,
  then busy): the server's resident memory (ps, each second), medians by phase -- Python 48 to 85 MB, at most 235,
  busy 145 to 164 (at most 233); TypeScript 80 to 123 MB, at most 220, busy 156 to 170 (at most 230), its heap used
  18 to 51 MB. The TypeScript platform's event loop (its timer's lateness: GET /_test/process, a control route,
  --test-control alone): p99 3 to 12 ms in every phase; its longest stalls 21 to 58 ms, and twice about 110 ms (a
  first pass, a start) -- an answer written or parsed whole on the loop, about 4 ms a MB each way (dumps of a 5 MB
  events page: 20 ms), the largest the agent layer's answers about the biggest group. A page's wait meanwhile (GET
  /manifest.webmanifest every 200 ms): median 0.7 to 0.9 ms (TypeScript) against 1.1 to 1.2 (Python) in the passes;
  busy 0.9 to 1.5 against 2.1 to 2.5, p95 20 to 24 against 28 to 30, at most 28 to 80 against 35 to 45.
- **The switch rehearsed** (tests/platform_conformance/switch.py), on a scratch home under its own supervisor as
  `galaxia start` runs one (live updates on): Python to TypeScript and back, each by `galaxia restart --web --platform`,
  while a stub agent was typed into in its terminal every 0.3 s on the page's own connection, a hook relay of the agent
  layer's took a codex stand-in's calls every 0.5 s to a provider's stand-in, Chat's, the Monitor's and Notepad's
  backends ran (Notepad installed by `galaxia apps install`, an instance in the agent's task, its tool called by the
  agent through /mcp/<agent>), a panel of the instance and the desktop link were connected. At each switch, every check
  held: the restart answered in 0.5-0.6 s, the page unanswered 0.3 and 0.4 s; the agent's process the same, and every
  key typed (69, through both switches) echoed in its terminal; the relay's calls all answered (42 of 42); every app's
  port the same (app_ports.json), the desktop app's token the same and taken; a panel connected again on Notepad's port
  (the one before closed with its platform, as at any restart); Chat's and the Monitor's backends started again with
  the platform, Notepad's at its next call with its notes kept and the panel counted; the agent's view read; events
  stored; `galaxia status` naming the platform. Nothing of a live document was tried: its unsaved typing is what any
  platform restart loses. **Found by it, and fixed** (1d14b88e): a panel of an instance whose group the TypeScript
  platform had not read yet was refused (403) -- its instance lookup is synchronous, and a page reloaded after a restart
  opens its panels before anything asks of their groups; the Python host's `instance` read the group first. The gate's
  Instances gain `found`, the named group read first, and a panel's socket waits on it (places.test.ts; the switch test
  in test_galaxia_supervised connects such a panel at once).
- **For 15.11** (the switch, on the user's word): DEFAULT_PLATFORM "ts" (galaxia/cli/supervised.py) -- a web service
  whose labels say no `--platform` (every one started before 15.10, or by default) takes it at its next `galaxia
  restart --web`, a trial's choice and config.toml's kept; the harness's server stays the Python one unless
  GALAXIA_TEST_SERVER says, the Python job as it is; the CI legs python-platform-ts and browser-platform-ts made
  required (their `continue-on-error` gone); update-platform.sh: the build by `node build.mjs` (the page, the shipped
  apps and the platform's bundle; page_build.py's forwarder until 15.12), Node 22.13 checked before anything changes
  where the TypeScript platform is to run, `--platform ts|python` passed to `galaxia restart --web`, which platform
  answers said at the end; full-restart-22.sh: `node build.mjs` in place of page_build, Node 22.13 among its checks,
  the TypeScript platform's process (`platform.mjs`) among the home's processes it looks for, the web server checked
  to be this checkout's bundle. Live: update-platform.sh, then `galaxia restart --web`; reload the page and the
  desktop window.
- **CI**: the Tests workflow, run by hand on main (its first run since step 15 began), failed where what one machine
  recorded is another's: the conformance recordings named the user's home folder (docs.listing's `home`, the home's
  `home_dir`) and a folder's size in a listing (64 a name on macOS's file system, 4096 on Linux's) -- both now
  placeholders (normalise.py, session.py), those four scenarios recorded again from the Python server, nothing else
  changed; the harnesses a session can run on are those whose command is on the PATH, which CI's runner has none of --
  a Session puts stand-ins for Claude Code's and codex's commands first on it (never run: the stub stands in at launch),
  and the harness's no-app test asks agents.harnesses for a list; two variables read but not listed in `galaxia
  config`'s reference (GALAXIA_PLATFORM_PYTHON, GALAXIA_TEST_PYTHON); a test file of @galaxia/protocol not formatted
  (cccfbbe1); the harness rule's scan finding a harness named in interface.gen.ts's description of a contribution's
  `when` field (generated from contributions.json: allowed, with why) and pyright strict a record's fields read
  untyped in utils/rpc/generate.py (bd22ff41); the machine's user in docs.listing's `user`, and a notice's id made
  at random of digits alone (no placeholder: the id's rule wanted a letter among them), both placeholders now. Left
  failing there, not here: test_platform's `--out` of the Python
  server (the page written, but not the test home's agent's key in its data on CI's runner).
- **Left**: the event loop's longest stalls are a large answer's JSON, written or parsed whole (about 110 ms at the
  largest seen; streaming such answers, or parsing them off the loop, would cut them -- not needed for the switch);
  the gate's other instance lookups stay synchronous (a call naming an instance of a group the platform has not read:
  the page names only what its home listed, which reads the groups first); the Tests workflow runs on pull requests
  and by hand, not on a push to main -- a run by hand after each phase lands would have caught the above; two failures
  seen once each and not again -- the switch test, once in about twenty runs, and the Python job's agents conformance
  part, once in a run of every module touched here (then 9 runs clean) -- their causes not found; the in-process
  modules sorted in 15.0 still run against the Python server.

**As built (15.11)** (the switch, on the user's word, 2026-12-03): `DEFAULT_PLATFORM = "ts"` (galaxia/cli/supervised.py):
`galaxia start`, and a web service whose labels name no `--platform` at its next `galaxia restart --web`, run the
TypeScript platform; `--platform python` or `[platform] server = "python"` the Python one, kept a release (15.12). The
CI legs python-platform-ts and browser-platform-ts required (no `continue-on-error`); the Python job and the harness's
server as they were (the Python one unless GALAXIA_TEST_SERVER names another). A server run in the foreground whose
agent layer is to be held inside it (GALAXIA_AGENT_API or `--agents` in-process or loopback: a test's) is the Python
one's alone: on the TypeScript platform it is refused at once, with why (galaxia/cli/platform.py `_agents_inside`; it
waited a minute for an agent service none would start); test_galaxia_command names `--platform python` for it, the
switch test starts on Python by name and test_out_on_either_platform finds the TypeScript one by default. A
conformance scenario of 15.10 (groups named as numbers) compared a group's actors as listed, which the agent layer
orders by last activity, two made a moment apart with none tying broken by timing: it compares them in the order made
(the recording unchanged). The update scripts outside the repository (update-platform.sh, full-restart-22.sh) build
with `node build.mjs`, check Node 22.13, pass `--platform` on and say which platform answers; update-platform.sh
installs the workspace's packages again where pnpm-lock.yaml changed (step 15 added ws, yjs and the platform's).

#### Step 15b: the platform's parts regrouped and renamed

Decided with the user on 2026-12-03, after 15.11: the eleven parts of step 15 were the right cut, but their names said
little (front, gate, link, places, reader, home, docs, gateway), two of them held unrelated jobs, and the plumbing sat
beside the parts that decide things. Three steps, each landed and shown before the next:

1. **Moves and renames** (as built below): the folders and names, behaviour unchanged.
2. **The tree**: the list's folders become one tree of nodes (plain, group, task), which the Sidebar draws as
   folders; `relationships/` is the one part that keeps who is related to whom.
3. **Python's habits dropped**: answers as plain JavaScript gives them, not as the Python server did; the conformance
   suite recorded again from the TypeScript platform.

**The layout after step 1** (`galaxia/platform/src/`):

```
main.ts                 builds the parts and connects them (the only module that imports parts)
connections/            how calls get in and out; decides nothing
  http/                 was front/: the only listener; the page's and each app's origin
  dispatch/             was gate/: the one capability check, each call to its part
  services/             was link/: the agent service and the log service
relationships/          was places/: titles, the list's folders, groups changed, coordinators, tasks
  tree/                 the folders (storage, group_folders, folders_of_groups, walk), folded into the home
  access/               who may use which window (access, task_links), "+" (placing), the window calls (windows),
                        which window serves an agent's call (serving)
  marks/                was reader/'s saved, seen, hiding: the user's marks on the list
  commands/             galaxia actors' folder ops, galaxia groups, platform_ls
overview/               was home/: the live snapshot every app draws from; owns nothing
apps/                   runs apps, and the app windows (instances.ts, from places/)
  backends/             a backend as a process: process, backend, pipe, served_files, native_pages
agents/                 what apps ask of agents; avatars and put_away from reader/
  pane/                 Chat and its views
live_docs/              was docs/
tool_gateway/           was gateway/: carries agents' tool calls (serving.ts says which window)
installer/              as it was
protocols/              one interface per part, renamed with it (reader.ts gone: Marks in relationships.ts,
                        AvatarsOffered in agents.ts; AppInstances in apps.ts)
shared/                 home.ts -> home_folder.ts, http.ts -> http_answers.ts, built.ts -> build_paths.ts,
                        python.ts -> app_python.ts
```

**Step 2, the tree (the plan).** One table of nodes in galaxia.db (`relationships/tree/nodes.ts`), each with a parent,
a kind and a label, in place of the three folder notions (folders in a group, folders of groups, a group placed in
another's folder) and `titles`: a group node is a context boundary (what is below shares context), a task node an
attachment boundary (a leaf: actors and windows, each attached to the others), a coordinator an agent over a node; the
marks (saved, seen, hidden) are attributes of nodes. Access is read off positions: the same task node, a "group" app's
window under the agent's group, or a coordinator over a node above. The attachments move from `apps/instances.ts`
back to `relationships/access/attachments.ts` (the windows' lifecycle stays in apps/), `windows.ts` splits the same way,
`tree/in_home.ts` goes to overview/; the system tier's `folders.*` and `groups.*` become one set of relationship calls,
which the Sidebar, Groups, the Launcher and the Monitor use; `galaxia tasks` asks relationships/ directly and
`galaxia actors` talks to one server. The agent layer keeps groups and scopes as now: AgentAPI unchanged.

**Step 2 as built, part by part.** 2a: the tree (`relationships/tree/walk.ts`'s `Tree`) holds tasks too, as leaf
nodes `task:<id>` (`taskOf(group, item)`, `itemsOf`, `actorsOf`, `windowsOf`; a task's path is where its first actor
sits, else its first window; its label its name), app windows placed in it as actors are (`place(group,
"app:<id>")`); `Relationships.tree()` reads it now, tasks and all -- what serving.ts's executor rule (step 23) reads.
The attachments' move back to relationships/ (2b) was dropped: `app_attached`/`app_detached` are records of the same
per-group stream as a window's `app_opened`/`app_named`/`app_regrouped`/`app_closed`, read and replayed together (a
close detaches every agent, a regroup drops attachments across groups), so they stay in `apps/instances.ts` with the
lifecycle, relationships/ keeping the rules (task_links, access, serving, placing). Still to come, after step 3: one
table of nodes in place of the folder tables, `titles`, `tasks` and `tasked`; the relationship calls in the contract;
the four panels on them.

**Step 3, Python's habits (the plan).** `shared/habits.ts`, `shared/keyed.ts`, `live_docs/paths.ts`,
`agents/values.ts`, `apps/words.ts`' format and the three media-type tables (`apps/types.ts`, `agents/uploads.ts`,
`live_docs/file_kinds.ts`) go, with the "not here yet" scaffolding (`shared/phases.ts`, `connections/http/routes.ts`);
key order kept explicit where a client reads it.

**Room for step 23** (tools run by apps; written there, built after step 1):
- a new part `machines/` beside apps/ and agents/ (the machines as the platform sees them, reachability,
  machines.add/remove/list/port, a machine's supervisor), its two clients (`supervisor.ts`, `machines.ts`) in
  `connections/services/` beside the agent and log services';
- an instance's machine in `apps/instances.ts`; `relationships/access/placing.ts` stays where a window goes in the tree
  and who is attached;
- `relationships/access/serving.ts` gains one rule: a machine tool (shell, files, search, ports) goes to the agent's
  executor -- its task's executor window if the task has one, else the agent's own Local executor for its folder --
  derived from the tree, no record of its own; so step 2's task nodes show their windows and each window's app role
  (the manifest's `[executor]`);
- the edit guard stays in `live_docs/`, the executor app asking it before it writes;
- `live_docs/files.ts` asks an executor's file tools for a file on another machine: live_docs reaching apps/ through
  `protocols/` as it does now (no import rule changes).

**As built (step 1)** (branch platform-layout, 2026-12-03): every file to its place by script (`git mv`, each relative
import rewritten), then the part names and classes (Places -> Relationships, Home -> Overview, Front -> Http, Gate ->
Dispatch, AgentLink -> AgentService, LogLink -> LogService, Docs -> LiveDocs, its LiveDocs -> Rooms, Gateway ->
ToolGateway, its ToolGateway -> AgentTools; part names in the answer table, the route table, `PHASES` and the store's
owners). Three moves across parts, behaviour unchanged: the `Instances` class to `apps/instances.ts` (relationships/
reaches it as `AppInstances`, made by main.ts with the hooks relationships/ answers); `offered` and `resolve` from the
tool gateway to `relationships/access/serving.ts` (the gateway asks it, given the apps on); reader/ dissolved -- its
saved, seen and hiding to `relationships/marks/` (the `Marks` part of relationships/, its calls, routes and calls back
registered with it; their tables' owner `relationships`), its avatars to `agents/avatars.ts` (owner `agents`) and its
Rest to `agents/put_away.ts` (the Agents part's `putAway`). The import rules (test/imports.test.ts) take
`connections/<x>` as a part each; the generated clients' paths in agent_api.json and log.json, the test selection's
parts (tests/selection/parts.toml: platform.http, .dispatch, .services, .relationships, .overview, .live_docs,
.tool_gateway; platform.reader gone) and the tests' names follow.

#### Step 23: agents' tools run by apps, on any machine, the plan

**Approved by the user on 2026-12-03.** Order (the coordinator agent's, the user's word): the platform's
`relationships/` restructure goes first; this step's platform changes are written against its layout (each naming
today's file too) and built once it lands. What touches no file of `galaxia/platform/src/` -- 23.0, the machines in
core, the executor app, the reattach hello -- is built meanwhile.

##### Summary

- **Today** a harness runs its own shell and file tools (Claude Code's Bash, Read, Edit, Write, Grep, Glob; Codex's
  `exec_command`, `apply_patch`) inside its process, on this computer. Nothing else can run them anywhere else.
- **After**, every tool call that touches a machine is a tool call of an app, the **executor**, routed by the platform
  to the executor's instance on the machine that instance runs on. The agent layer translates a harness's own tool
  calls into the executor's; the platform routes; the executor runs. Neither the platform nor the agent layer runs a
  command or writes a file. By default every agent's executor is **Local**: this computer, its folder, the same
  behaviour as today.
- **Machines.** Every machine runs the same supervisor (`galaxia/core/supervisor`, the standard library alone);
  machines differ only in what their supervisor is asked to run. The home's runs the home's services; another's runs
  what is placed there (an executor, a Browser's backend) and what those start. One **link** per machine carries every
  connection to it over any pipe (`ssh vm ...`, `docker exec -i ...`); `galaxia attach` is its far end. To anything
  above core, a machine is a supervisor socket: `run/supervisor.sock` here, `run/machines/<name>/supervisor.sock` for
  another.
- **Sandboxes** is an app that provisions machines (a VM, a container) and registers them. It is on no call's path.
- **Step 24** (later) places the agent layer's own parts -- harness processes, the context and log services -- on
  machines through the same supervisors, so apps, agents and the context side can each run anywhere, none knowing
  where the others are.

##### 1. The parts

| Part | Where | Its job |
|---|---|---|
| Executor app | `apps/executor/` (first party, shipped) | the machine tools as an app's tools: commands (as supervisor processes of its own), files, search, ports. An instance is a folder on a machine |
| Harness translations | `galaxia/agents/execution/harnesses/<h>/machine.py`, served by the hook relay | a harness's own machine tools onto the executor's: Claude Code's as MCP stand-ins in its own shapes, Codex's exec-server protocol |
| Routing | the platform: `relationships/access/serving.ts` (today `gateway/tools.ts`'s `offered`, `resolve`) | a machine tool goes to the agent's executor |
| Backends on a machine | the platform: `apps/backends/` (today `apps/process.ts`) | an app's backend started through its instance's machine's supervisor, its protocol over `stream` |
| Machines in the platform | a new top-level part `machines/`; its clients in `connections/services/` | the machines as the platform sees them, reachable or not; `machines.*` calls; a machine's supervisor |
| Machines in core | `galaxia/core/machines/`, `galaxia/core/link/` | the list of machines, a link kept up to each, the remote supervisor started through it |
| Sandboxes app | `apps/sandboxes/` (or its own repository) | provisioning only |

##### 2. A tool call's path

```
harness (Claude Code / Codex), on the home
  | its own tool call: Bash, Read, Edit... / the exec-server protocol
  v
translation      agent layer: the harness class's machine part, served by the hook relay (/x/<agent>/mcp, /x/<agent>/exec)
  | an ordinary tool call of the agent: executor_run, executor_read, ...  (to the address its launch was given)
  v
which instance   platform, relationships/access/serving.ts: the executor window of the agent's task, else the agent's
  |                own Local executor for its folder
  v
which machine    platform, apps/: the instance's machine -> its supervisor -> `stream` to the backend
  v
executor backend on that machine: a supervisor process for a command; the file itself for a read or write
```

Everything checked today is checked the same: the gateway's access (the agent may use the instance), the gate's
capabilities. The edit guard is asked by the executor before a write (section 4).

##### 3. The harnesses

- **Claude Code.** Started with `--tools` naming its built-in tools but the machine ones (subagents, skills, web search
  and fetch stay its own), and one more MCP server, the relay's `/x/<agent>/mcp`, serving stand-ins in Claude Code's own
  names, schemas and descriptions (read from its requests, which the relay sees; checked per version as other harness
  facts are). Its machine tools, 2.1.336: Bash, Read, Edit, Write, NotebookEdit, and its background tasks' Monitor and
  TaskStop (no Grep or Glob: it searches with `rg` through Bash). The stand-ins keep its quirks: line-numbered reads with
  offset and limit, the read-before-edit check and "changed since read", cut long output, background commands. A
  background command's end, which Claude Code tells its model of itself, is told by the platform (the executor's
  `executor.ran`, put in the agent's context). The model sees `mcp__<server>__Bash` (23.0: renaming them gains
  nothing), so Chat and file activity learn the stand-ins' names as Claude Code's own (`files.py`'s TOOLS).
- **Codex.** `CODEX_EXEC_SERVER_URL` pointed at the relay's `/x/<agent>/exec`, which speaks Codex's exec-server
  protocol (JSON-RPC: `process/start`, `process/read`, `process/write`, `process/terminate`; the file system calls)
  and makes each an executor call. Codex keeps its own tools; the model sees no change. The protocol is marked
  experimental by Codex: its version is checked as other harness facts are, and 23.0 shows whether `apply_patch` goes
  through it.
- **Pi**: its `ExecutionEnv` is the executor. **Antigravity, OpenCode**: no way in -- their agents keep their own tools,
  and cannot run in a sandbox.
- **What stays the harness's**: the loop, subagents, plans, questions, web search; its configuration and instruction
  files (CLAUDE.md, skills), read on the home (for a Claude Code agent whose executor is elsewhere, its repository's
  instruction files are mirrored to a local folder: 23.7; Codex reads AGENTS.md through its exec-server, 23.0); its
  own stdio MCP servers and hooks, run on the home unless a server is marked to run through the executor (a stand-in
  passing its stdio on).

##### 4. The executor app

`apps/executor/`, first party, shipped. Its backend is Python on the SDK (`galaxia_app`): Python is on every machine a
supervisor runs on, so a machine needs nothing more. Manifest: `[executor]` (its role: serving machine tools; its tools
are offered to no agent by name, only the translations call them), capabilities `processes` (supervisor processes of
its own: started `client: true`, its token in its environment) and `context` (its `file_touched` records).

| Tool | Does |
|---|---|
| `run {command, cwd?, env?, timeout?, background?}` | a command (`bash -lc`) as a supervisor process of its own (output a ring): waited for up to `timeout`, or left running -> `{id, output, code?, cut?}` |
| `output {id, after?, wait?}`, `input {id, text}`, `stop {id}` | a command's output after a point, written to, stopped (its process group) |
| `read {path, offset?, length?}` | bytes or text, with `{size, mtime, sha256}` |
| `write {path, content, if_sha256?}` | written atomically (a temporary file renamed), refused if the file changed since `if_sha256` |
| `replace {path, old, new, all?, if_sha256?}` | one edit, made where the file is: one round trip, atomic |
| `list`, `stat`, `remove`, `move`, `mkdir` | the file system |
| `grep {pattern, path, glob?, ...}`, `glob {pattern, path}` | ripgrep where installed, else Python's |
| `port {port}` | a port on its machine, reachable from the home (through `machines/`) |

- **Its folders**: an instance is a folder (and the folders its agents may also use, and the temporary folder); a path
  outside them is refused.
- **What it records**: `file_touched` (what each call read or changed, exactly: no reading of the disk after the fact)
  and `executor.ran` (a command, its code, how long).
- **The edit guard**: before a write, it asks the platform (`edits.check {path, caller}`, answered by `live_docs/`);
  a refusal comes back to the agent as today's does.
- **A dropped link, a restarted backend**: commands are supervisor processes, so they run on, their output kept in
  their ring until collected.

##### 5. Machines, in core

**The supervisor gains** (it stays the standard library alone; changing it ends every agent's terminal, so it goes
live with a full restart, on the user's word):

| Addition | What |
|---|---|
| spec `output: "stream"` | stdout goes to the stream attached, if any (none attached: dropped); stderr to its log |
| spec `framing: "messages"` (with `output: "stream"`) | its stdin and stdout are messages of the framing every Galaxia protocol shares (a JSON header line, then the `"bytes": n` raw bytes it says), and a stream changes only between two: its stdin is given a stream's messages whole -- one cut off by the stream's close is dropped --, and a stream attached in a message's midst is given stdout from the next message's start. So a backend reattached after a dropped link never reads half a message, nor does the platform |
| `stream {name}` | answered, then the connection is the process's stdin and stdout, raw. A new stream replaces the one before (closed). The process's end closes it, once drained |
| `connect {port}` / `connect {path}` | answered, then the connection is a raw stream to `127.0.0.1:<port>` or a Unix socket on its machine. The owner's, and a client's started with `connect: true` |
| `hello {token, as}` | the owner acting as a named client: what it starts is that client's, and it reaches only that client's |
| `whois {token}` | the owner's: whose token this is (or none) |
| `--owner-token-file` | started with a given owner token (a remote supervisor, the home's) |

**`galaxia/core/link/`** (the standard library alone; sent to a machine as is): channels over one pipe -- each message
a JSON header line (`{"open": n, "to": "supervisor" | {"port": p} | {"path": s}}`, `{"data": n, "bytes": k}` then `k`
bytes, `{"close": n}`), both ways. Its near end (`link.py`) listens on Unix sockets in the home's
`run/machines/<name>/` (0700) and opens a channel for each connection; its far end (`attach.py`, `galaxia attach`)
opens the connection each channel names on its machine.

**`galaxia/core/machines/`**:
- **The list**: `<home>/machines.json` (0600): each `{name, reach, home}` -- `reach`, the command that gives a pipe to
  it (`["ssh", "vm", "python3", "-"]`, `["ssh", "vm", "docker", "exec", "-i", "sbx-7", "python3", "-"]`); `home`, its
  Galaxia folder there (`~/.galaxia-node`). The home itself is `local`, never listed.
- **The service** (`Service("machines", ...)`, on rpc, its interface `machines.json` declared as data like `log.json`):
  `add`, `remove`, `list`, `state`, `watch`. For each machine it keeps a link up: runs `reach`; sends a small loader
  and then the bundle (the supervisor, `utils/terminal/ptys.py`, `link/attach.py`) over the pipe, so a machine needs
  only Python 3; the far end starts the machine's supervisor if none runs (with the home's owner token), and serves
  the link. A bundle of another version is replaced. A dropped link is tried again with backoff; the machine is
  `reachable` or `unreachable since <t>`, said on `watch`. The supervisor there and its processes run on meanwhile.
- **Who may do what there**: the near end reads a connection's hello, asks the home's supervisor whose token it is
  (`whois`), and says hello to the machine's supervisor as the owner acting as that client (`hello {as}`). So the
  platform reaches on another machine exactly what it started there, as on the home.

**As built (23.1)**, where it differs from the above:
- **The reach and the loader.** `python3 -` reads its whole program, to the pipe's end, before it runs any of it: a
  pipe that is to stay the link's cannot be its program. So `reach` is the command that runs a Python 3 there, its
  program to follow (`["ssh", "vm", "python3"]`; a trailing `-` is dropped), and the service adds `-I -S -q -i`: in
  interactive mode Python runs each line of its standard input as it comes (its prompts on stderr). The loader is that
  first line (`exec` of itself, compressed); the service waits for its answer before it sends more, so nothing is read
  ahead into Python's own buffer. The bundle -- with `link/channels.py`, the frames and the loop both ends run --
  is kept in `<home>/bundle/<version>/` there; another version is removed but the one the running supervisor was
  started from. A machine needs Python 3.9 or newer (checked on 3.9 and 3.13).
- **The owner's token there.** The far end starts the machine's supervisor with the home's owner token
  (`--owner-token-file`); but the home's changes with each start of its supervisor while the machine's runs on, so the
  far end reads the token the machine's supervisor has and says it in its hello, and the near end says hello there with
  that one (over the link alone; a client never sees it). A supervisor there that has ended is started again by the far
  end, with the same token.
- **`connect` for a client acted as**: `whois` says too whether the token's client may connect (its spec's `connect:
  true`), and the near end passes it on (`hello {as, connect}`). A client gives `connect: true` to what it starts only
  where it may connect itself.
- **The frames** add `{"ack": n, "count": k}` (a window of 1 MiB per channel: a connection that does not read stalls
  its channel alone), `{"close": n, "error"}` (a channel the far end could not connect: the client's hello answered with
  the error), `{"ping"}` / `{"pong"}` (nothing heard for 35 s: the link is down), and the far end's `{"hello"}` first.
- **`galaxia attach`** was already this terminal attached to an agent: the far end is `galaxia attach --link [--home
  DIR]` (or `python3 attach.py` as a script). `galaxia machines add NAME [--home DIR] REACH...`, `remove`, `list`,
  `watch`, through the service (started where the supervisor runs; machines.json itself where none does).
- **The service** is declared with the others and started by `galaxia start` on every home (with no machine listed it
  holds its socket alone); its interface `galaxia/core/machines/machines.json` generates its Python client alone until
  the platform's (23.4).
- **Not yet**: a container as the other machine (Docker did not answer here); the stand-in is a local Python with a
  Galaxia folder of its own (tests/test_machines.py), as `[python, "-"]`.

##### 6. The platform (TypeScript; against the `relationships/` layout, today's file in brackets)

| Change | Where |
|---|---|
| A machine tool goes to the agent's executor: the executor window of its task (the task node's window whose app has the `[executor]` role), else its own Local executor for its folder (opened when it starts). Executor tools offered to no agent by name | `relationships/access/serving.ts` (`gateway/tools.ts`) |
| A new agent's Local executor | `agents/starts.ts` (same) |
| An agent's contributions carry its executor's address | `tool_gateway/tool_gateway.ts` (`gateway/gateway.ts`) |
| An instance's machine (`app_opened`'s `machine`; `app_machine` when it moves) | `apps/instances.ts` (`places/instances.ts`) |
| Backends started through the instance's machine's supervisor (`output: "stream"`, `restart: "always"`, `client: true`), then `stream`; their own spawning, backoff and log rotation gone. The web service declared `client: true` | `apps/backends/process.ts` (`apps/process.ts`); `galaxia/cli/supervised.py`'s `web_spec` |
| A machine unreachable: its backends' calls fail saying so; reattached when it is back | `apps/apps.ts` (`apps/host.ts`) |
| The reattach hello | `apps/backends/backend.ts` (`apps/backend.ts`) |
| The machines part: the list and reachability (the machines service's `watch`), `machines.add/remove/list/port`, a machine's supervisor | `machines/` (new); `connections/services/supervisor.ts`, `machines.ts` (new) |
| `edits.check` | `live_docs/` (`docs/`) |
| Live documents of a file on another machine, through its executor | `live_docs/files.ts` (`docs/files.ts`) |
| The capabilities `processes`, `machines`, `agent_files`; the new calls' owners | `connections/dispatch/` (`gate/`) |
| Installing an app on a machine (its folder copied, its environment made there by a job) | `installer/` |
| Machines, and each instance's and agent's machine, in the snapshot | `overview/assemble.ts` (`home/view.ts`) |

**The apps' contract** (`definition.json`, `capabilities.json`, `manifest.schema.json`; in `galaxia/platform/protocols/`
after 15.12): protocol 1.6 -- the reattach hello, `machines.*`, `edits.check`, the `[executor]` role, `[placement]`
(where an app can run: `home` only for the desktop app's native view or anything driving the user's own apps; what
it needs on a machine), the capabilities.

**The reattach hello.** A backend's stdin and stdout are the supervisor's, so a dropped stream does not end it. The
platform attaching a stream again sends `{"hello": {..., "reattach": true}}`; the app's library fails what it was
waiting for ("gone"), ends its streams, keeps its registrations and state, and says hello again. A backend whose
library predates 1.6 is restarted instead. Both libraries: `galaxia_app` (Python) and `@galaxia/app`
(`frontend/packages/app`).

##### 7. Apps on another machine

- **A file is (machine, path)**, never a bare path: in `file_touched`, links (`ag://files/file/...?machine=`), the edit
  guard, live documents. An app acting on an agent's files does so through that agent's executor (`agent_files`).
- **Ports**: an app opening `http://localhost:<p>` for an agent whose executor is on another machine gets the port
  forwarded (`machines.port`) and opens the forwarded address (the Browser).
- **An app instance on a machine**: opening one, the user picks the machine, or the app's manifest says it follows its
  task's executor. Its backend is installed and started there; its panel is served on the home as always.
- **Commands inside a sandbox reaching the platform** (`galaxia actors`, `agapps`): the agent's own endpoint and token
  forwarded into it, so it reaches what the agent may and no more.

##### 8. Phases

| Phase | What | When |
|---|---|---|
| 23.0 | The test: the same tasks with Claude Code's own tools and with MCP stand-ins; Codex with `CODEX_EXEC_SERVER_URL` at an exec-server in a container | now |
| 23.1 | Machines in core: the supervisor's additions, `core/link`, `core/machines`, `galaxia machines`, `galaxia attach`; checked against a local container as the other machine | now (live with a full restart) |
| 23.2 | The executor app; the reattach hello in both libraries | now |
| 23.3 | The translations (Claude Code, Codex) and the relay's `/x/<agent>/` routes; the launch options (`--tools`, `CODEX_EXEC_SERVER_URL`) when an agent is given an executor | after 23.0 |
| 23.4 | The platform (section 6) | after `relationships/` lands |
| 23.5 | Local the default executor for every agent | when real use shows no loss; the user's word |
| 23.6 | The Sandboxes app | after 23.4 |
| 23.7 | Section 7: files and ports on other machines, instances on a machine, instruction files mirrored | after 23.6 |

##### As built (23.0, 2026-12-03)

Run outside Galaxia (scratch folders; harnesses started with a clean environment, their API reached directly, so
nothing was recorded on the user's home).

**Codex** (0.169.1) with `CODEX_EXEC_SERVER_URL` at a `codex exec-server` behind a logging proxy, the server started
with a marker variable Codex's own process lacked: every command ran in the server's process (the marker printed),
as `process/start` / `process/terminate`; `apply_patch` went as `fs/readFile` and `fs/writeFile` (the second carrying
Codex's sandbox permissions); so did its look for and read of AGENTS.md, `.git`, `.agents/skills` (`fs/getMetadata`,
`fs/readFile`), and its environment's MCP configuration (`environmentConfig/read`). So the whole machine side of a
Codex agent goes through the exec-server: its translation is that protocol's calls one to one, and no instruction file
needs mirroring for it. The variable works for `codex exec` as is; the interactive and app-server modes are 23.3's to
check.

**Claude Code** (2.1.336, its default model claude-opus-5-5): three small tasks (fix two bugs a failing test shows;
rename a function across files and a README; add a CLI option with a test and its documentation), each run twice in
three ways -- its own tools; `--tools` without the machine ones and MCP stand-ins in its own schemas and descriptions;
the same with a relay renaming the stand-ins so the model saw `Bash`, `Read`, `Edit`, `Write`:

| | Passed | Turns | Cost | Time | Tool errors |
|---|---|---|---|---|---|
| its own tools | 6 / 6 | 26 | $1.09 | 107 s | 1 |
| stand-ins | 6 / 6 | 51 | $1.37 | 130 s | 5 |
| stand-ins, renamed | 6 / 6 | 50 | $1.17 | 128 s | 7 |

- Its system prompt is the same either way (captured: 7,560 characters, no difference).
- With its own tools the model did nearly everything through Bash (`cat` of several files at once, edits by heredoc
  or a Python one-liner); with the stand-ins it used Read, Edit and Write, one file a call: twice the turns on the two
  editing tasks, the same on the rename. Most errors were the read-before-write check refusing a Write to a file the
  model had read with `cat`.
- Renaming changed nothing measurable, so the stand-ins keep MCP's names (choice 2).
- So: no task failed, at about a quarter more cost on editing-heavy work. Worth trying in 23.3, measured the same way:
  the read-before-write check counting a file the agent's commands read (the executor sees it), and the stand-ins'
  results in Claude Code's own words.

##### 9. Open choices

1. **An executor per task** (recommended): an agent's executor is its task's executor window, else its own Local one.
   Or one per agent.
2. **Claude Code's stand-ins' names**: MCP's (`mcp__...__Bash`) -- *decided by 23.0*: renaming them in the relay
   changed nothing measurable.
3. **The executor's backend in Python** (recommended: nothing but Python on a machine), or TypeScript (Node on every
   machine).
4. **The list of machines in `machines.json`** (recommended: the home's own small file), or a table of `agents.db`.

### Apps: the contract (protocol 1.3)

As built (step 5b, contributions, slots and drags; protocol 1.4): **contributions** are in the public contract --
the manifest's `[[commands]]` (name, title, icon, `palette`), `[[menus]]` (a command `on` one of Galaxia's points, with a
`when`), `[[badges]]` and `[[status]]`; the `command` handler (`commands.handle(name, fn(target))`, the app's own
process), `badges.set` (an instance's: on an agent attached, or, the app asking `actors`, any of its group's) and
`status.set` (the app's own) -- each shown at install (the Apps page's "Adds to the screen": the manifest's `added()`).
The points are data, fixed and documented (the interface's `data/contributions.json`: each point's target -- what a
command picked there is given, nothing else -- and the facts a `when` may test); a `when` is a small expression
(`contributions.py` and `@galaxia/protocol`'s `when.ts`, pinned by `vectors/contributions.json`). The server keeps what
apps set in memory (`server/contributions.py`: a badge until set again or its instance closes, an item until set
again), and the system tier draws them: `contributions.watch` (everything contributed, anew as it changes) and
`commands.run` (refused unless the app offers that command at that point and the target is of the point's shape),
capability `contributions` -- which the compositor has, as Galaxia's own. **The compositor draws** its own points
(`features/contributions/`): the top bar's status items (`#top-status`: none set, nothing drawn) and the **command
palette** (⌘⇧Space on a Mac, Ctrl+Shift+Space elsewhere -- not ⌘K, Firefox's search, nor ⌘⇧P, its private window, nor
⌘⇧A, Chrome's tab search -- or the top bar's button, shown once some app lists a command), a tab's menu (a right click on
it, where an app offers something), a panel frame's menu ("⋯" beside its ×, likewise); and, until the Sidebar is an app,
an actor row's "⋯" and its badges (`features/list/Offered.tsx`). A command's refusal is said in its app's words. **Left
for Chat** (once it is a frame): its pane's menu, the point `actor.pane` -- Chat's manifest asks `contributions`,
follows `galaxia.system.contributions.watch()`, offers each `menus` entry `on = "actor.pane"` whose `when` holds
(`@galaxia/protocol`'s `holds`) of the actor's facts (status, harness, coordinator, attached), and runs one picked with
`galaxia.system.commands.run(app, command, {point: "actor.pane", channel, group})`; until then the page's own
`contributions.at("actor.pane", facts, target)` (core/features/contributions.ts) does it in place. The Sidebar's task
menu (`task`) and Notifications' actions (`notice`) likewise, as each becomes an app. **Slots**: `[panel] slot`
(`side`, `overlay`, `corner`, `new_tab`; `panel` the default), a first party app's alone (installing refuses another's;
the host lists any other's as `panel`), one app a slot (`finding.find`: the second found broken) but the overlay, which
holds any number and shows one at a time (Monitor and Groups both). The compositor (`features/layout/slots.ts`) opens
each slot's app once, the home's own instance (in no group: step H's), and draws its panel in its place: a column at the screen's left, over the
screen while open (the palette's "Open <app>", or the page's `layout.openOverlay(name)` -- what the page's own buttons
for Monitor and Groups call once those are apps; Esc, `ui.close`), the bottom right corner as tall as
`ui.compact_height` asks (0: hidden; Notifications' pop-ups, 360 px wide), a new tab's page; the list gives a slot's
app no row. **Dragging**: `ui.drag(item,
x, y)` from a panel while a press is held -- the kit keeps the pointer (its press's capture) and hands the page each move
and the end (`_drag`, `_drag_end`), the page draws the label and gives the item where it is let go: a panel that
registered `ui.onDrop` (its `drop` handler, over its own connection through `/api/apps/handle`, answering whether it
took it), or the page itself (an actor shown, a link or file opened). The list's own drags (an actor's row, HTML5's)
carry the item too (`application/x-galaxia-item`) and reach a panel that takes drops, its frame let through meanwhile.
Proved by Beacon (`tests/platform_apps/beacon/`) and four first party test apps of the slots (`tests/first_party_apps/`),
in three engines on a platform of their own (playwright.config.ts's "platform" projects, `e2e/platform-*.spec.ts`):
Beacon is not among `tests/apps/`, whose apps every other browser test's home installs, as its palette's button would
show on every page they draw. Known limits: the new-tab slot's frame is put in the tab's box, so it reloads when the
Apps page has had that box (step 9: put there once, kept). (A slot's app opened in the first group, there being no
home-wide instance, till step H made one: the home's own.)

As built (step 9, the Launcher): **a new tab's page is the Launcher's panel** (`apps/launcher/`: its manifest, `[panel]
slot = "new_tab"`, capabilities home, organize, chat, layout, notifications; its panel a package of the workspace,
`apps/launcher/panel/`, React, built with the page by page_build's `panels()` as Chat's is, its `dist/` never
committed). *Ported first, in the page* (a commit before the frame): every start the page makes reaches the server
through the page's `galaxia` -- an actor (`agents.create`: the list's start boxes and form too), a coordinator agent
(`agents.coordinator`), an app with its agent (`apps.start`), a new tab's app (`apps.open`, `folders.file`) and its
first message (`agents.send`); the start rules shared as `@galaxia/ui/start-rules` (what starts where; the places
things start in, from the home alone). *In its frame*, the panel reaches Galaxia through its own connection alone: the
home followed (`home.watch`, its fields alone -- groups, folders, titles, harnesses, the apps' instances -- each change
made with `@galaxia/protocol`'s `applyHomePatch`, moved there from the page for any panel that follows the home), the
apps found (`apps.list`, again as each new tab comes in sight), and what the page answers it: **`layout.new_tab`** (a
stream: the tab it draws, its draft as the tab keeps it, a number that grows each time the page gives it the keyboard,
the actor the list has selected, whose keys, this browser's start pick), **`layout.set_draft`** (what is typed, kept
with the tab: a tab with a draft is kept when left, a task clicked going in a tab of its own) and **`layout.set_start`**
(the start pick set: a place picked or started in, a harness started on) -- system calls of the page's beside
`layout.show`, capability `layout` (not `ui.*`: those are an agent pane's). `layout.show` made by the new_tab slot's app
is the tab's page opening something (tabs.ts's `filling`: it goes in that tab), and an actor's box is given the
keyboard after it. Enter: the actor made (`agents.create`), filed in the folder chosen (`folders.file`), the tab's
draft emptied, shown there (`layout.show`, on its conversation; one the page's home has not had yet read with the home
first), then sent what was typed (`agents.send`); why not, said on the page, or, once the tab shows the actor, over it
(`notify.say`). What was typed as a tab came in sight, before the page's word of it, stays with that tab. *Where things
start*: this browser's start pick -- the place the reader picked on a new tab, or last started in from any of the
page's start boxes (the Launcher's, the list's "+", the rail's), whatever starts elsewhere since (an agent, another
browser) -- else, none kept or its place gone, the home's latest start (`latestStart`: the session made last, neither a
coordinator nor an app's own -- the list's, a tab's, anywhere), else the group of the actor selected, else the latest
active; the harness the same way. The pick is the page's, kept in its storage as before the port
(`ag-platform-start-place`, `-harness`, their format unchanged), one for every start box: an app's frame has its own
origin's storage, so the Launcher is given it (`layout.new_tab`'s `start`, as kept) and sets it (`layout.set_start`),
as the Sidebar will; what an earlier build of the Launcher kept in its own storage is moved to the page's once, where
the page keeps none. "Apps…" is a link, `ag://settings/apps` (Settings' Apps, in its tab). The keys
(⌃T, ⌃W; the desktop app's ⌘T, ⌘W) stay the page's: from the frame, as the kit hands a frame's keys on. *Its frame
never moves*: put in the work area's box for a tab showing nothing as it is placed -- loaded, connected and the home
read before the first new tab -- and kept there beside Settings' page's frame, each hidden while the other shows
(settings-page.ts's `keepIn`; 5b's reload gone); its instance the home's own (step H's: in no group). With no Launcher
placed (none found whole), the box says what to do. *Galaxia's own apps* are found
last (`finding.SHIPPED`), never uninstalled, kept out of the reader's menus, the app manager and what agents are told
(Chat's rule, 4c: a system slot's). *Removed at the switch*: the page's own new-tab page (NewTab.tsx, new-tab.css, its
directory box), the page's client of /api/apps/start, and POST /api/coordinator; POST /api/sessions, /api/send,
/api/apps/open and /api/apps/start stay (the page's other parts, the desktop app's tests, the test harness). Left in
the page, the Sidebar's to take: the list's and the rail's start boxes (StartBoxes.tsx), the list's form (new-form.ts),
the start menus (starts.ts) and the coordinator's start (crew.ts), each on the system tier now. Measured
(tests/probe/launcher_speed.py: each checkout's page and server on the browser tests' home, a stand-in `claude` on its
PATH, in Chrome, the documents' own clocks on one time line, from the press to the first frame showing it, the page left
a second to settle before each press; medians of 9 rounds (the slowest in brackets), ms, other workers' tests
running at a load of 15-45; main -> the port, then the port -> the frame, on main after 4c, a run each): a new tab, the
first since the page loaded, 30.2 (32.6) -> 30.3 (32.6), 30.8 (33.8) -> 29.6 (336: one round the machine stalled);
one later, 31.0 (33.7) -> 31.2 (33.0), 26.6 (32.2) -> 26.9 (31.3); a group's title changed by the server, to its "In"
chip saying it, 70.2 (88.3) -> 91.3 (261), 89.3 (359) -> 89.3 (207); Notepad opened from it, to its panel shown in the
tab, 31.8 (73.4) -> 31.5 (32.6), 32.9 (172) -> 28.8 (44.9); Enter, to the tab showing the new actor, 58.1 (280) ->
61.5 (106), 106.9 (194) -> 78.2 (251). The frame's first new tab was 83.5 (154) while its frame loaded as that tab was
first shown (its page, its connection, the home read): loaded as it is placed, the same as a later one.

### Apps: the contract (protocol 1.4)

The contract is **data**, in the interface (`application_layer/interface/`, `galaxia_interface`; its README is the
specification): `data/definition.json` -- every call and handler of both tiers, each with its sides, its parameters in
order and their types, what it answers, the capability it needs, whether a stream answers it, the version it came in,
its doc; the protocol's version and the error kinds -- `data/manifest.schema.json` (app.toml's format as JSON Schema)
and `data/capabilities.json` (what each capability is, its tier, the words the user is shown). Python loads them
(`definition.py`, `manifest.py`), the panel kit's generator reads definition.json as it is (`gen-kit.mjs`, no Python
run), and a TypeScript server will read them the same. What no data says -- the wire, the frames, the links, the
schedules, the manifest's rules beyond its schema, the capability check's rules -- the README says, a short spec each,
and **the test vectors** pin it (`vectors/`: capabilities, manifest, wire): the bar any implementation must pass, this
Python's (`tests/test_interface.py`) and the protocol's core's (`frontend/packages/protocol`, the wire's) now, a
server in another language before it takes the Python one's place (step 15). The SDK (`application_layer/sdk/`,
`galaxia_app`) is built on the interface, and so is the server; an app imports `galaxia_app` alone (the interface's
modules are importable there too, under their old names).

Two tiers, both in the definition:

- **The public contract** (`calls`, `handlers`): what any app may use, and all it may count on -- the rest of Galaxia
  is free to change. Within a major only additions; each minor recorded (`tests/galaxia_schema/<v>.json`, held to the
  definition by `test_galaxia_versions`; each call's `since` held to the records by `test_interface`) and said in its
  `added`; generated into `galaxia_app/calls.py` and the panel kit's `galaxia.d.ts`; the author's guide is
  `application_layer/sdk/README.md`. Below.
- **The system tier** (`system`, its capabilities `system_capabilities`): what only Galaxia's own apps may call --
  first party, shipped in `apps/` (the repository's; a wheel's copy of it: the installer's `finding.SHIPPED`), decided
  by one function (the interface's `capabilities.first_party`; a test's app: its folder in one
  `GALAXIA_FIRST_PARTY_APPS` names). Versioned with
  Galaxia itself, no compatibility promise: free to change in any commit, since its only callers are built and tested
  in this repository. Kept out of the public schema and the guide's calls (which says the tier exists, who may use it,
  and that it changes without notice); typed apart, in `galaxia_app/system.py` (`system.at(here)`) and
  `galaxia-system.d.ts` (the panel's `galaxia.system`), so no other app's types show it. Each system call is refused
  to any app not first party, whatever its manifest asks, and needs the system capability it names; installing
  refuses a manifest asking one. A system call named as a public one is that call as such an app makes it (Chat's
  `agents.send`: the user's own message, with its send's id, to any agent of the home). A hello lists the system
  calls to the apps that may make them, so `galaxia.has` says them there alone. Its first capability is `chat` (an
  agent's pane: "Apps: plan" G); later ones (home, organize, layout, config, manage_apps, notifications: step 5a)
  join it the same way. **A first party app's backend may make a system call bound to no instance** (step 11b:
  application_layer/server/apps/calls.py's `serve`; `system.of(galaxia)` in both SDKs): it names the call's group
  (`group`), and the call is checked as any is (capabilities.py: the app first party, its manifest asking the
  call's capability), with no instance. Chat's backend reads every agent it shows this way (agents.events,
  agents.watch_events, agents.event_body, agents.now): Chat's panels are bound to none, so its backend has no
  instance to bind them to. Any other app's call, and a public call but those the definition marks `unbound`, needs
  its instance as before (none: 400).

The public contract:

- **The manifest** (`app.toml`: its JSON Schema and the rules beyond it, the interface's manifest.py reads it): its
  tools, events, intents, links, schedules, its settings (`[[settings]]`: string, path, boolean or choice, a default,
  and `from_config`, a key of the home's config.toml taken the first time), and its capabilities -- each shown to the
  user before it is installed, each checked on every call, backend's and panel's alike, by one function (the
  interface's capabilities.py). `context` (1.2) is what putting text
  in agents' context needs (`agents.tell`; `events.insert` of `context_stream` / `environment_update`).
- **The backend: a plain program.** `galaxia_app.connect()` -> the `galaxia` object (the same one from every later
  call, any module or thread); its handlers registered by decorators (`@galaxia.tools.handle("add")`,
  `@galaxia.requests.get("count")`, ...); `galaxia.run()` serves them until the platform closes the connection, what
  follows it the program's cleanup. Its manifest's command runs it (`python -m notepad.backend`: the backend a Python
  package, pyproject.toml naming it and its dependencies). A process the platform starts is marked (GALAXIA_APP):
  importing galaxia_app there takes the protocol's stdin and stdout at once, so a print is the log's; its children
  inherit neither the pipes nor the mark; connect() anywhere else refuses, saying so.
- **The object** (the definition, once): each call typed (calls.py, generated from the definition by `python -m
  galaxia_app.generate`; a test fails when it drifts); everything an app uses importable from `galaxia_app`; the
  library's own calls over the protocol's: `here.agents.tell`, `events.on` (a handler for each event as it comes, its
  place kept, subscribed again when its stream ends), the panel's requests as routes (`requests.get/post/route`, fn(here,
  data, **values), refusals answered by kind: invalid 400, refused 403, not_found 404, busy 409), `Response.stream`
  (frames of {head, data}, framed once: the interface's frames.py, which the platform's relay uses). 1.2's calls:
  `data.home`, `settings.get`, `events.subscribe`'s `channel`; its handlers: `panel_opened` / `panel_closed` (each
  panel's connection: its id on its requests, `Request.panel`, and its tool calls, `caller.panel`), `settings_changed`
  (the backend's and each open panel's). Errors by kind: refused, `busy` (a refusal that may pass later: an agent's
  terminal busy), not_found, gone, invalid.
- **The panel** (its own origin): the panel kit, `/_galaxia/galaxia.js` -- the object's calls for both sides over its
  own WebSocket, `ui` by the page, `galaxia.request` / `galaxia.stream` to its backend over HTTP, `galaxia.url` (a
  route's URL for what the page loads by itself), `galaxia.has` -- and the panel library, `/_galaxia/kit.js` (`agKit`)
  and `kit.css` (the theme's colours), each with its declarations (`.d.ts`). Any other library is the app's own to
  bundle, or to serve from its backend (galaxia-fileedit's panel, `/api/fileedit/...`).
- **Contributions** (1.4): `[[commands]]` run by the `command` handler, `[[menus]]` at Galaxia's points, `[[badges]]`
  (`badges.set`), `[[status]]` (`status.set`); `ui.drag` and the `drop` handler; a first party app's `[panel] slot`. The
  interface's README, "Contributions" and "Slots and dragging".
- **Testing**: galaxia_app.testing's FakeGalaxia (an app's `setup(galaxia)` given an in-memory platform's object),
  the conformance check, and application_layer.testing (a platform on a test home -- the server a process of its own,
  reached over HTTP alone and, for what no route gives, its control routes `/_test/...`, answered only when the harness
  starts it with `--test-control`: a black box any server passes or fails alike -- `Panel`, `Platform.panel_tool`,
  and the Playwright helpers, `holdCalls` among them).

What 1.2 replaced was removed once the seven apps had moved onto it (2026-11-25): an `App` subclass run by `run(App)` or
`python -m galaxia_app.run module:Class`; `/_ag/galaxia.js`, `/_ag/app.js` and `/_ag/lib/` (kit.js, kit.css, the
platform's marked, purify and pdf.js, fileedit's panel); the old kit (`AgApp.connect()`), the page's answers to it and
the platform routes only it called; `edit/opened`'s `page` in its body (a panel's id is its request's).

Agent branches were removed from Galaxia after 1.2; their three calls stay until the next major, as a 1.x keeps every
call: `docs.branches` answers [], `docs.approve` and `docs.decide` refuse (not_found: no actor works on a branch), and a
listing's entries keep `pending`, always 0.

The shared files since (2026-11-29): an editor's mode covers every file of its folder, open there or not
(galaxia-fileedit from 0.1.2: in Review an agent's change to a file no page has open is a proposal too; Hands off
refuses it; the edit guard covers the folder in both). So `docs.view` and `docs.put` open a file no page has open --
kept open while what an actor put in waits for a page to settle it, closed as one its last page left -- and a listing's
entries count the actors' proposals waiting in each, open or not (`proposed`: a folder's, in the files in it). No call
was added: an answer gains a field, and a call that refused a file not open now opens it, as a 1.x may. The editor
finds the files with proposals through the listing, folder by folder (its `edit/proposals`).

### Apps: the platform

How the server runs apps, under the contract above. (What app_kit's design said and is still so, kept here when app_kit
was dissolved, 2026-11-25; how it was built, git keeps.)

**Words.** An *app* is a manifest, a backend and a panel. An *instance* is one opened copy of it (a Browser with its
tabs, Files on a folder; the manifest's `instances`: one, per-folder, per-checkout, many). An *attachment* is an agent
linked to an instance: it gets that instance's events, and its tool calls go to it. A *panel* is an instance's UI in the
page. The *host* runs apps: the server their backends (`server/app_host.py`, a process each: `server/apps/`), the page
their panels, the desktop app native views. An *intent* is a request one part of the page makes without naming who
handles it ("open this file at line 40"), given to the app that declares it handles that kind.

**Events.** An app's events are ag's own, and ag's context management is used as it is. Its own types, `<app>.<what>`,
are records: no policy groups them, so no model sees them. What agents should know goes in as `context_stream` (a
message at its place) or `environment_update` (something an agent opened changed): with an agent's channel, only that
agent sees it; with none, every agent of the group. The host checks every insert -- an app's own types and the context
types only -- and stamps `app`, `instance` and `channel` (`server/app_events.py` declares the manifest's as AgentAPI's
`EventTypeSpec`s, plain data, of which ag makes its own types).
State that is no one else's business (a Chrome profile, built PDFs) lives in the app's folder,
`<home>/apps/<name>/`; ag builds an app's `[[pollers]]` in its own process, as `<app>.<name>`.

**Tools.** Declared in the manifest, handled by the backend or the open panel. Every agent gets one MCP server at
launch, the tool gateway (`server/tool_gateway.py`, `/mcp/<channel>`), listing the tools of every app installed as
`<app>_<tool>` and sending each call to the instance the agent may use (an `instance` argument picks one), with the
apps' instructions in its `initialize`; and five of its own: `apps_list`, `apps_help`, `apps_mine`, `apps_call` (a tool
of an app gained after it started) and `platform_ls`. A harness given no MCP uses `ag apps call` in its shell, and any
agent's Python `import agapps`; both through the same gateway and checks. Each call is recorded (`app_call`).

**Access** (`server/access.py`, checked at every call, the host's `may_use` again before the backend): the manifest's
`access` -- "task" (the default: the agents in the instance's task) or "group" (every agent of its group: Notes'); a
coordinator agent may use every instance of its group. A group's app is in no task. `on_task` says what adding an app to
an actor or a task does -- "join", "folder" (opened at the actor's directory, beside the task) or "no" -- the user's to
change on the Apps page (`<home>/app_settings.json`). An agent gaining or losing an instance is told in its
conversation (a message from the stream "Apps", with an `app_access` record). `[agent] offered`: an app that can open
with an agent of its own (how it opens, the user's choice). `ag apps install|update|uninstall` from an agent asks the
user first (`server/app_requests.py`).

**Panels.** Each an iframe on the app's own origin, a port of its own kept per home (`server/app_ports.py`,
`<home>/app_ports.json`; never `<name>.localhost`, which Safari cannot reach), never moved in the page. The
panel kit (`frontend/packages/kit`, built on the protocol's core, `frontend/packages/protocol`, and served at
`/_galaxia/`) connects it over its own WebSocket (`server/api/panel_socket.py`), speaking the backend's protocol,
checked by the same function; `ui` goes to the page by postMessage. Minimized and popups: 1.3 above. A native view (the
desktop app) is a capability (`native_view`). What two apps share is a library, not a call into the other.

**Notifications** (`notify`): the host records `app_notified`, open until `app_notice_settled` (the app cleared it, the
user dismissed it, its instance closed); the home read works out each instance's open ones (`server/app_notices.py`,
`views/home.py`); one newer than the reader's last look is Notified, as an agent done since is Finished; said as it
happens -- the page's pop-up (`show` "ag"), the computer's ("system"), or only listed.

**Schedules** (`[[schedules]]`, `server/app_schedules.py`): the backend called at those times whether or not a panel is
open, by the clock on the wall (looked at every 30 s; a missed run run once on waking, `catch_up`), only while some
group has an instance of the app; retried when the backend says so; kept in `<home>/app_schedules.json`. Not a
way into an agent's context: an app that wants an agent's turn sends it a message (`message_agents`), and looks for its
answer on a schedule of its own.

**Links**: `ag://<app>/<path>[?instance=<id>][#<part>]` (the interface's links.py; the page's `features/apps/links.ts`),
of the forms an app's `[[links]]` lists, told to agents with its instructions and handed back ready by its tools. Chat
draws one with the app's mark; a click opens the app's panel there -- the instance the link names, else the writing
agent's task's, else one shown, else one of the group's -- and hands it the link; a file's path is a link to the app
whose form says `paths = true` (Files). A click is only the user looking: no tool called, no event.

**Installing** (`installer/`): an app found is installed and on in every group. Installed from a folder, a git URL or
the name of an app of Galaxia's index: staged into `<home>/apps/.incoming/<id>`, its manifest checked, then
moved to `<home>/apps/<name>/` beside the `data/` it may have there, with where it came from
(`.ag-installed.json`) and, with dependencies, its own Python environment (`venvs.py`). Updated in place, its data kept,
what changes said first; uninstalled, its data kept unless asked. A home's first run installs the index's defaults from
git in the background (`first_run.py`, the mark `<home>/first_run.json`; `GALAXIA_APPS_INDEX` names another
index, "" none). The Apps page (`server/app_catalog.py`) and `ag apps` show what each app gives agents and costs them,
and what it may do, before it is installed: a backend in its own process is not sandboxed, and installing trusts it.

**Rules**, checked by tests: the server and the page name no app (`test_platform_apps.py`); an app imports only
`galaxia_app` of Galaxia (the interface it is built on comes with it); ag's policies never learn an app's types; app
names `apps` and `platform` are taken. Every panel is an iframe, first party ones too; every app installed gives every
agent its tools at launch (few apps per home keep that cheap); an agent's files and commands stay in Chat, a view of the
agent, not an app.

## Browser tests in parallel

Until 2026-12-03 the page's browser tests (`frontend/compositor/e2e/`, ~360 per engine) ran one at a time: one
platform and one home for a whole run (the config's `workers: 1`), which the tests change -- panes, settings, tasks,
apps opened -- so Chromium alone took ~25 minutes on CI and the three engines ~75. Now each Playwright worker has a
platform of its own, and the tests run side by side:

- **A platform per worker** (`e2e/platforms.ts`; `e2e/test.ts`'s worker fixture `platform`, every test's `baseURL`
  its address): serve.py -- web_home.py's for the host's tests -- on a fresh home in a temporary folder, at `--port 0`
  (its apps' ports the system's, kept in that home's app_ports.json), its address read back from `--ready-file`, its
  clock held at home.NOW as before, stopped as the worker stops; and, however the worker ends, as its pipe closes
  (`--watch-stdin`). One starts in ~1.5 s, so a worker started anew (after a failed test, or for a file whose
  `oneProcess()` launches Chrome otherwise) costs little. Its output: `test-results/<project>/platform-w<n>.log`.
- **Four kinds of home**, one per kind of project (`homeKind`): `host` (the test apps), `bare` (no app),
  `platform` (Beacon, the first party test apps) and `fresh` (a first run's), as the four webServers were.
- **The platform under test**: the TypeScript one, the live one since 15.11; `GALAXIA_E2E_PLATFORM=python`
  (`e2e.mjs --platform python`) the Python one, until 15.12 deletes it. Not set, a `GALAXIA_TEST_SERVER` given is
  run as it says (CI's TypeScript leg).
- **How many**: `--workers N` (or `E2E_WORKERS`); else 2 on CI (a runner's 2 vCPUs), min(4, cores / 2) on a
  computer. `fullyParallel`: a file's tests spread over the workers too.
- **No shared state to undo**: on one shared home every test already had to leave it as it found it (test.ts's
  checks after each: the apps it opened closed, its tasks undone, its helpers' `atEnd`); none asked for another test's
  leftovers or a file's order (each repeated alone on fresh homes, and the whole suite spread over 1, 4 and 6 workers,
  found none); nothing names a port (apps' origins come from `/api/apps`). So none is run alone: there is no serial
  project. A worker's tests still share its home, one at a time, as all of them did.
- **What a busy machine showed**: in Chromium each panel's frame is in a process of its own, and as one the page makes
  out of sight once it has started (Manage groups', the Monitor's, the Notifications', the Launcher's:
  slots.ts's placeLater) loads its first page, Chromium gives the keyboard back to the page itself -- a row just
  pressed in the list loses focus, a box or a menu just opened there closes. With workers side by side those panels
  load while a test clicks: five tests failed now and then (a row pressed right after the page opened, under six
  workers: 12 of 100 lost the keyboard; with the frames in one process, as the other engines have them, 0 of 100). They wait for those panels first (e2e/home.ts's `settled`, `openSettled`). A person
  clicking in the list in the page's first second meets it too: the page itself could keep the keyboard where it was
  as those panels load -- not done here.
- **`pnpm e2e`** (scripts/e2e.mjs): one Playwright run for every engine chosen (`--engine E`, else all three) --
  the engines share its workers -- built first once (scripts/e2e-build.mjs; the config's globalSetup builds when
  `playwright test` runs alone), spec files passed through (`pnpm e2e e2e/list.spec.ts ...`), each engine's counts
  at the end from `playwright-report/e2e.json` (`chosen.json` where projects are named). `AG_E2E_PORT`, `E2E_SERIAL`
  and `E2E_AT_ONCE` are gone.
- **Screenshots** unchanged: every worker's browser has the project's viewport, scale, locale, zone and fonts.
- **Not changed**: the desktop app's tests (`frontend/desktop/e2e`, `workers: 1`: each launches the real app, its
  windows on the one screen, and which app has the keyboard is the computer's, not a test's); an app repository's
  (`tests/apps/notepad`'s config, which the app repositories copy: one platform from a webServer).

**Measured** (2026-12-03, a 14-core Mac with 24 GB, shared with a running platform, another suite and other work --
the load 5-12 before each run; Playwright's own Chromium, the TypeScript platform unless said; `pnpm e2e --engine E
--workers N`, wall time with the build, ~5 s):

| Run | Workers | Wall | Tests | Load (1 min: mean / max) |
|---|---|---|---|---|
| Chromium, its four projects | 1 | 9m 36s | 357 passed, 2 failed (a, b) | 10.6 / 27.1 |
| the same, three runs | 4 (the default here) | 3m 30s, 3m 33s, 3m 47s | 358 passed, 1 failed (a), each | 23.5 / 27.6, 21.5 / 23.8, 22.8 / 35.3 |
| the same | 6 | 3m 18s | 358 passed, 1 failed (a) | 24.8 / 30.3 |
| Firefox | 4 | 3m 37s | 356 passed, 3 skipped | 17.9 / 25.1 |
| WebKit | 4 | 3m 30s | 356 passed, 3 skipped | 17.2 / 21.2 |
| Chromium, the Python platform | 4 | 3m 16s | 356 passed, 3 failed (a, b) | 15.8 / 18.1 |
| `pnpm e2e`: all three engines, 1,077 tests, after the fixes | 4 | 10m 6s | Chromium 358 passed, 1 failed (a); Firefox, WebKit 356 passed, 3 skipped | 16.1 / 21.9 |

(a) settings.spec's menu screenshot: the macOS one was written in Google Chrome (`PW_CHANNEL=chrome`), whose page may
still ask to notify ("Allow notifications…"); Playwright's Chromium has the asking refused ("Blocked. …", 11 px
shorter) -- the same alone, at any number of workers, on either platform; it passes with `PW_CHANNEL=chrome`. Left
as it is: CI checks the Linux screenshots, written in Playwright's Chromium. (b) The focus taken by panels loading out
of sight (above), before its fix: groups-merge.spec at 1 worker, groups-nested.spec and apps.spec on the Python run; the
runs at 4 and 6 had the first two of the five fixed (before that, two of three runs at 4 had one each). 6 workers
gain little over 4 on a machine doing other work (its cores are taken). A worker's platform and its apps take
~200-250 MB, its browser ~400 MB. On CI's 2 vCPUs, 2 workers: not measured here (no CI run).

## Working on the move

- **One area per commit** in stage 2: its calls in its module of `agent_layer/api/local/`, its routes and other
  callers switched to them, and the logic those routes held (checks, adopting a session, which question an answer is
  for) moved into the call. The commit takes the area's entries off `tests/test_layers.py`'s lists.
- **The page does not change before stage 6.** A route keeps answering what the page reads. When that is an agent
  fact (whether a message was typed into a terminal), it becomes part of the API's types. When it is today's whole
  shape (a session's row, the home's agents), the route gets it from a *transitional* call of `LocalAgentAPI`, listed
  below with the stage that removes it.
- **ag and `harness_kit`** were a repository of their own from stage 8 (github.com/szeighami/ag, a change there
  tagged and Galaxia's pyproject.toml moved to the tag) until step 16, which brought them back: a step changes them
  here, and their own suite (`ag_tests/`) runs beside Galaxia's.
- **Each step is checked** by the Python suite, and, when the page could notice, the front end's checks and its browser
  tests. Then it is pushed to `main`.

Transitional calls (`LocalAgentAPI`, not part of AgentAPI):

| Call | What it answers | Removed by |
|---|---|---|
| `sessions()` | Today's rows of the sessions started from the platform (`sessions.py`'s `list`), for `/api/sessions` and `saved.py` | stage 5 |
| `session(agent)` | One of those rows: what `/api/sessions`, `/api/send`, `/api/stop`, `/api/answer`, `/api/coordinator` and `POST /api/terminal` answer | stage 5 |
| `home_records(group, agents)` | Today's records of some agents of a group, as the home lists them (`data.py`'s `actors`), for `saved.py` | stage 4 |
| `put_away(agent, unused_since)` | Whether the platform's process for an agent left unused was ended, kept to resume, for `saved.py` | stage 5 |
| `read_by_kind` | What one model call was given, by kind: each kind's and each name's tokens and items (`/api/read`) | stage 6 |
| `agent_history` | An agent's own events from a row, each clipped, and what its model answered that no call has stored yet (`/api/history`) | stage 6 |
| `event_parts` | One event as the transcript shows it, in parts (`/api/event`, the system tier's `agents.event_parts`) | stage 6 |
| `stored_events` | Picked events as stored, each payload parsed (the system tier's `agents.stored_events`: Chat's backend's export) | stage 6 |
| `job` | A `complete` job: its prompt's size, and once it is over, its answer (an extract's record) | stage 4 |
| `stop_job` | Nothing: a `complete` job's process stopped (an extract deleted) | stage 4 |
| `output_after(terminal, since, wait)` | What a terminal printed after a byte: those bytes, where they end, whether they start over from all that is kept (a full screen then drawn again), its exit code (`GET /api/terminal`) | stage 6 |
| `move_plan` | What `move` would do, nothing done: who moves, the groups' sizes before and after, the apps that go (the Sidebar's groups.move_plan, the platform adding the folder) | stage 6 |
| `merge_plan` | What `merge_groups` would do, nothing done: how many move, the apps that go (the Sidebar's groups.merge_plan, the platform adding the folder it would make) | stage 6 |
| `runs_under(group)` | The group ag runs a group's writes under: an agent on its own's, the group it left (the apps' host, for its own writer) | stage 3 |
| `has_calls(agent)` | Whether an agent has made a model call yet (an app's agent named once it has; an agent told of an app it may use) | stage 4 |
| `group_names()` | The home's groups by name, whose apps' records are read (the Apps page, the apps' schedules) | stage 3 |
| `writers(directories, since)` | The agents that changed files under some folders lately, each file's latest first (the Files app's list) | stage 6 |
| `rings(since)` | The changes rung on the agent layer's hub after a version, then each as it comes (`Ring`: the group, the agent, what, the version): what the application's own hub, which its streams and apps wait on, is rung with | stage 6 |
| `start_watching()` | Nothing: ag followed (its notifications, the fallback check, older tables made new, the first read). The daemon does it as it starts, and answers the call with nothing | stage 7 |
| `serve_at(url)` | Nothing: where agents' `ag actors` reach the platform (the daemon: the newest application's) | stage 7 |
| `listening()` | How the home's changes are known, as the platform says when it starts | stage 7 |
| `shutdown()` | Nothing: the agent side stopped (listener, fallback, coordination, sessions). Over the socket the client's own: its connection ended, the daemon left running | stage 7 |
| `home_agents(app_record_types)` | Every group and its agents, as the home lists them (`data.home`), read with no change of groups half made, and the app host's records of those types of each group's instances: what the application's views fold their own records into (hidden, titles, saved, seen, tasks, the apps' notifications, avatars). Names queued for agents' terminals are typed as it reads them, where a turn is over | stage 6 |
| `start_options()` | What a new agent can start with: permission modes, terminals, harnesses | stage 6 |
| `snapshot(app_record_types)` | The agents' part of the home as a page shows it with no server (`galaxia --out`): `home_agents`, every agent over time, the last read's contents of each; the views fold in the rest | stage 6 |

## The rename

On 2026-11-28 Galaxia stopped naming itself a dashboard: it is the platform -- its code, modules, files and folders,
its command's and its page's words, its docs, logs, errors and tests, its environment variables and the keys it keeps
in a browser -- and the product AGUI was is Galaxia: the page's title, its manifest and icons, the desktop app. ag
(0.3.0) and the apps' repositories said "dashboard" too, and are renamed with it. Where "dashboard" is left, it is
actor-gatherer's name for its own things, where this repository's history names them (its package `ag_dashboard`, its
`dashboard.db`, its home's `dashboard/` and `logs/dashboard/`, its command `ag dashboard`, its extra
`actor-gatherer[dashboard]`, and `application_layer.dashboard`, this server's package's name until 2026-11-25); what
past sessions said, as recorded; and the old names below, kept for what ran from before (all but one removed since).

- *Nothing of a home renamed.* No file, folder, table or column of Galaxia's home had the old name (its own are
  `galaxia.db`, `agent_layer/`, `apps/`, `desktop/`, `logs/`, `uploads/`; ag's names it `platform.json` already). The
  section of ag's config.toml the platform reads (`trust_folders`, `chat`), `[dashboard]` before, is `[platform]`: a
  home that set either sets it again there. What the platform wrote into the records before keeps its words (an
  `ask_settled` answered here, `by` "dashboard" then): nothing reads them back.
- *A browser's keys*, `ag-dashboard-<name>` in localStorage and sessionStorage -- the page's and the first-party
  panels', each its own origin's: the layout and tabs, the list's folds, the look, Chat's drafts -- are moved once to
  `ag-platform-<name>` before any is read (`frontend/packages/ui/src/old-keys.ts`, imported first by the page's entry
  and by Chat's, the Sidebar's, Groups' and Monitor's).
- *The desktop app* is `out/Galaxia.app`, its bundle id `io.github.szeighami.galaxia` (frontend/desktop/DESIGN.md,
  "Running it"): macOS sees a new app, out of the Dock till it is put there; its profile is `<home>/desktop/`, as
  before.

Kept for what ran from before until the next restart -- the platform and every agent started again, the agent daemon
too -- and removed after it (2026-11-28), with their tests, ag at 0.3.1:
- `tool_gateway.OLD_NAMES` (mcp.py's `aliases`): dashboard_ls, platform_ls's name before, called as platform_ls -- an
  agent's harness reads its tools only as its session starts, and an ag before 0.3.0 asked for it by that name. A call
  of it now is of a tool not listed: what `tool_gateway.gone` says.
- `environment.OLD_PLATFORM_VAR`: AG_DASHBOARD, AG_PLATFORM's name before, in the agents started before, left out of
  what `without_agent` gives (`galaxia restart` run in one).
- ag's `OLD_LS` (`ag/cli/apps.py`, agapps): dashboard_ls asked of a platform started before, which refused
  platform_ls.

Kept still, to remove later: `old-keys.ts`, once each browser the page is used in has loaded it after the rename. A
restart reloads no page: a tab open since before it runs the page as it was, its keys by the old names, till it is
loaded again -- and then moves them.

Not kept: ag reading AG_DASHBOARD -- an agent started before finds its platform by the home's `platform.json`, as
ag's commands do outside an agent -- and GALAXIA_DAEMON_STOPS_WITH_DASHBOARD, now GALAXIA_DAEMON_STOPS_WITH_PLATFORM,
which only the tests' daemons are started with.

## Decisions

Taken until decided otherwise:

- The sync protocol is our own small patch protocol, not a sync library.
- `state` keeps a snapshot and the last row read, rather than replaying ag's events at each start: in the agent
  layer's own database (`agent_states`, `agent_state_rows` in `<home>/agent_layer/agent.db`).
- Runners use threads with queues.
- Hook servers stay separate processes, supervised by the daemon.
- The daemon holds the ptys.
- Closed agents leave the list's index and load when the Closed section opens.

Open: whether agents run headless by default.
