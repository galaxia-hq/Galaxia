// What the platform's routes answer, generated from the server's OpenAPI schema (application_layer/server/models.py) by
// scripts/gen-types.mjs: `pnpm gen:types` writes it again, and CI fails when it is stale. Not edited by hand: the page
// names these types through ./types.ts.
export type paths = Record<string, never>;
export type webhooks = Record<string, never>;
export interface components {
  schemas: {
    /**
     * Actor
     * @description An actor, as the list shows it (agents.py's `agents_of`; one started here with no message yet, `_with_started`'s),
     *     with its session, if the platform has one, and its avatar (avatars.py's `attach`).
     */
    Actor: {
      channel: string;
      harness: string | null;
      name: components["schemas"]["Name"] | null;
      /** @description running, idle, closed, background, asking, error */
      status: string;
      cwd: string | null;
      created: number | null;
      /** @description its latest activity */
      last: number | null;
      last_event: number | null;
      last_read: number | null;
      last_user_message: string | null;
      recap: components["schemas"]["Recap"] | null;
      events: number;
      reads: number;
      tasks: number;
      est_tokens: number | null;
      real_tokens: number | null;
      limit_tokens: number | null;
      sent_tokens: number | null;
      running: boolean;
      building: boolean;
      turn_over: boolean;
      /** @description the page may message it */
      chattable: boolean;
      background: components["schemas"]["Background"][];
      avatar: string | null;
      avatar_hue: string | null;
      /** @description how its picture moves (its SVG's own word for it) */
      avatar_motion: string | null;
      /** @description what it says before its first message */
      avatar_hello: string | null;
      pid?: number | null;
      alive?: boolean | null;
      since?: number | null;
      holder?: components["schemas"]["Holder"];
      said_at?: number | null;
      /** @description how its last turn stopped: the model call it stopped on */
      stopped?: components["schemas"]["Stopped"] | null;
      asking?: components["schemas"]["Ask"] | null;
      failing?: components["schemas"]["Failing"] | null;
      taken_back?: components["schemas"]["TakenBack"] | null;
      session?: components["schemas"]["Session"];
      /** @description its session's role: a coordinator agent's, or an app's actor's (its app and instance, as JSON) */
      role?: string;
      /** @description a coordinator agent's node of the list (folders/tree.py): "all", "groups:<id>", "folder:<id>"; none, its group's */
      over?: string;
      answer?: components["schemas"]["Answered"];
    };
    /**
     * Agent
     * @description One actor over time (/api/agent, and the stream's `agent`): its calls and reads, what is pending, its tasks,
     *     builds and checks, the Gatherer's model calls for it.
     */
    Agent: {
      gatherer: string;
      channel: string;
      harness: string | null;
      reads: components["schemas"]["Read"][];
      pending: components["schemas"]["Item"][];
      typed: components["schemas"]["Typed"][];
      /** @description what the channel has since the latest call: the next call will carry it */
      after_read: components["schemas"]["Item"][];
      tasks: components["schemas"]["AgentTask"][];
      builds: components["schemas"]["Build"][];
      checks: components["schemas"]["Check"][];
      rebuilds: number;
      llm: components["schemas"]["Llm"];
      usage: components["schemas"]["Usage"];
      llm_attributed_by_time: number;
    };
    /**
     * AgentOffer
     * @description An app's `[agent]`: whether it can be opened with an agent of its own, and the name that agent is given.
     */
    AgentOffer: {
      offered: boolean;
      name: string;
    };
    /**
     * AgentTask
     * @description A task ag made of the actor's history.
     */
    AgentTask: {
      index: number;
      name: string;
      description: string | null;
      first_row: number;
      last_row: number;
      tokens: number | null;
      started: number | null;
      ended: number | null;
    };
    /**
     * Answered
     * @description The last answer sent from the page to what it asked (the agent layer's `answer`): what it was, when, and -- once its
     *     harness recorded it -- what that made of it.
     */
    Answered: {
      call: string | null;
      at: number;
      summary: string;
      result: string | null;
      recorded: boolean | null;
    };
    /**
     * AppData
     * @description Where an app keeps its data, how much, and whether it is there.
     */
    AppData: {
      path: string;
      bytes: number;
      there: boolean;
    };
    /**
     * AppListed
     * @description An app found, as the host lists it (/api/apps): its manifest (galaxia_interface's `to_dict`), its panel's origin
     *     and folder, whether the reader opens it with an agent of its own, why its backend failed (None: it didn't), and what
     *     "+" on an actor or a task does with it as chosen.
     */
    AppListed: {
      name: string;
      label: string;
      version: string;
      description: string;
      instances: string;
      access: string;
      /** @enum {string} */
      on_task: "join" | "folder" | "no";
      instructions: string;
      agent: components["schemas"]["AgentOffer"];
      mark: boolean;
      panel: string | null;
      compact?: boolean;
      popups?: string[];
      /** @enum {string} */
      slot?: "panel" | "side" | "overlay" | "corner" | "new_tab" | "agent";
      commands?: components["schemas"]["CommandListed"][];
      menus?: components["schemas"]["MenuListed"][];
      badges?: components["schemas"]["BadgeListed"][];
      status?: components["schemas"]["StatusListed"][];
      tools: components["schemas"]["ToolListed"][];
      handles: components["schemas"]["Handles"][];
      links: components["schemas"]["LinkForm"][];
      capabilities: components["schemas"]["Capabilities"];
      folded?: string;
      origin: string;
      folder: string | null;
      opens_with_agent: boolean;
      /**
       * @description whether it comes with Galaxia: may make the system tier's calls its manifest asks for; the page keeps it out of
       *     its menus of apps and its list's rows (Settings: opened by the page's own controls)
       */
      first_party?: boolean;
      failed: string | null;
    };
    /**
     * AppNotices
     * @description An app instance's open notifications (the platform's `open_notices`): `last`, when the newest came.
     */
    AppNotices: {
      app: string | null;
      notices: components["schemas"]["Notice"][];
      last: number | null;
    };
    /**
     * AppRequest
     * @description An agent's asking to install, update or uninstall an app (app_requests.py), waiting for the user.
     */
    AppRequest: {
      id: string;
      actor: string;
      gatherer: string | null;
      /** @enum {string} */
      op: "install" | "update" | "uninstall";
      args: {
        [key: string]: unknown;
      };
      about: components["schemas"]["CatalogApp"];
      state: string;
      said: string;
      at: number;
    };
    /**
     * AppSetting
     * @description One of an app's own settings, as its manifest declares it ([[settings]], protocol 1.2), with its value now.
     */
    AppSetting: {
      name: string;
      label: string;
      /** @enum {string} */
      type: "string" | "path" | "boolean" | "choice";
      default: unknown;
      description: string;
      choices: string[];
      value: unknown;
    };
    /**
     * Apps
     * @description The apps found (those of a slot of the screen's own among them, each its `slot`: Chat's "agent"), those whose
     *     manifest can't be read, and -- for a gatherer -- its open instances, the agents attached to each, and its tasks, with
     *     when they were read (`now`).
     */
    Apps: {
      apps: components["schemas"]["AppListed"][];
      broken: components["schemas"]["BrokenFolder"][];
      instances: components["schemas"]["Instance"][];
      attached: {
        [key: string]: string[];
      };
      tasks?: components["schemas"]["Tasks"];
      now?: number;
    };
    /**
     * Ask
     * @description What the agent waits on the user for (status.py's `ask_view`, `shown_ask`): questions, a plan to approve, a
     *     permission before a tool runs (the call as its harness shows it), or a dialog only its terminal's screen shows (a
     *     menu as it starts, or a permission no hook reported), with its options as the screen lists them.
     */
    Ask: {
      /** @description what an answer names it by: a permission's own key, else the call's */
      id: string | null;
      kind: string;
      harness: string | null;
      /** @description asked as it goes on working: its turn does not wait on the answer */
      async: boolean;
      /** @description when it asked */
      at: number | null;
      call: string | null;
      questions?: components["schemas"]["AskQuestion"][];
      plan?: string | null;
      /** @description a permission's call: its tool, what it is for, its input and view (the call's shape, as its harness reads it) */
      tool?: string;
      said?: string;
      input?: {
        [key: string]: unknown;
      };
      view?: {
        [key: string]: unknown;
      };
      /** @description the subagent asking; None: the session */
      agent?: unknown;
      /**
       * @description a dialog's: its title, lines and options, the one its cursor is on; a menu shown as it starts; the options its
       *     harness ends after to update itself
       */
      title?: string;
      lines?: string[];
      options?: string[];
      cursor?: number | null;
      menu?: boolean;
      restarts?: number[];
    };
    /** AskOption */
    AskOption: {
      label: string | null;
      description: string | null;
    };
    /** AskQuestion */
    AskQuestion: {
      id: unknown;
      header: string | null;
      question: string | null;
      multiSelect: boolean;
      options: components["schemas"]["AskOption"][];
    };
    /**
     * AskSays
     * @description How a reader answers what a harness asks (harness_kit's `ask_says`): its words, the ways to take a plan.
     */
    AskSays: {
      plan_verb: string;
      plan_choices: components["schemas"]["PlanChoice"][];
      plan_change: components["schemas"]["PlanChange"];
      own_answer: string;
    };
    /**
     * Background
     * @description A task its harness runs in the background (the agent layer's `background`), with its last sign of life.
     */
    Background: {
      id?: string | null;
      kind?: string | null;
      label?: string | null;
      started: number | null;
      active: number | null;
    };
    /**
     * BadgeListed
     * @description (1.4) One of an app's [[badges]].
     */
    BadgeListed: {
      name: string;
      title: string;
      icon: string;
    };
    /** BrokenFolder */
    BrokenFolder: {
      folder: string;
      error: string;
    };
    /**
     * Build
     * @description A build of the actor's history (an analysis): why it started, how long it took, how it ended.
     */
    Build: {
      build_id: number;
      status: string;
      started: number | null;
      finished: number | null;
      through_row: number | null;
      error: string | null;
      reason: string | null;
    };
    /**
     * Capabilities
     * @description What an app may do beyond its own panel and tools (its manifest's `[capabilities]`).
     */
    Capabilities: {
      native_view: boolean;
      reads: string[];
      files: boolean;
      commands: boolean;
      message_agents: boolean;
      transcript: boolean;
      edit_guard: boolean;
      docs: boolean;
      actors: boolean;
      notify: boolean;
      message_actors: boolean;
      /** @description (1.2) what it says put in its agents' context (events.insert of context_stream, environment_update) */
      context?: boolean;
      /** @description the system tier's: an agent's pane -- any agent of the home, as the user: a first party app's alone */
      chat?: boolean;
      /** @description the system tier's too, as each below: the whole home read and followed */
      home?: boolean;
      /** @description the home arranged: groups, folders, tasks, actors started, apps opened and closed */
      organize?: boolean;
      /** @description what the page shows, seen and changed */
      layout?: boolean;
      /** @description ag's settings (config.toml) and the page's look */
      config?: boolean;
      /** @description the apps installed: the app manager */
      manage_apps?: boolean;
      /** @description the platform's notifications, said and settled */
      notifications?: boolean;
      /** @description the system tier's: other apps' contributions drawn at its places, a command picked there run (1.4) */
      contributions?: boolean;
    };
    /**
     * CatalogApp
     * @description An app as the Apps page lists it, or as an agent's request names it: installed (`InstalledApp`), one of Galaxia's
     *     index (`IndexApp`), staged (`Staged`).
     */
    CatalogApp: {
      name: string;
      label: string;
      description?: string;
      /** @description where it is: "home" (installed), "path" (AG_APPS_PATH), "index" (Galaxia's, to install), "staged" */
      origin?: string;
      kind?: string;
      source?: string;
      version?: string;
      mark?: boolean;
      commit?: string;
      installed_at?: unknown;
      /** @description who may use its instances: "task" (the agents in its task) or "group" (every agent of the group) */
      access?: string;
      /** @description it can be opened with an agent of its own (its manifest's [agent] offered) */
      with_agent?: boolean;
      /** @description opened, it starts with an agent of its own: the reader's choice (app_settings.py) */
      opens_with_agent?: boolean;
      instances?: string;
      /**
       * @description what "+" on an actor or a task does with it, as chosen; its manifest's own; and those it can take
       * @enum {string}
       */
      on_task?: "join" | "folder" | "no";
      /** @enum {string} */
      on_task_own?: "join" | "folder" | "no";
      on_task_can?: ("join" | "folder" | "no")[];
      tools?: string[];
      /** @description what its tools' descriptions cost an agent */
      tokens?: number;
      can?: string[];
      /** @description (1.4) what it adds to the shared screen, in the user's words: its commands and where, its badges, its status */
      adds?: string[];
      own_process?: boolean;
      panel?: boolean;
      schedules?: string[];
      /** @description its windows open: {gatherer: how many} */
      open?: {
        [key: string]: number;
      };
      data?: components["schemas"]["AppData"];
      failed?: string | null;
      needs?: string;
      /** @description its own settings (installed: each with its value), the Apps page's to set */
      settings?: components["schemas"]["AppSetting"][];
      /** @description one of the index's a home installs on its first run (the installer's first_run.py) */
      default?: boolean;
      /** @description of the index's: "" (to install), or -- the first run's, or its retry's -- "waiting", "installing", "failed" */
      state?: string;
      /** @description why it failed to install: no network, no access to its repository, ... */
      error?: string;
    };
    /**
     * Check
     * @description A check of whether a message began a new task.
     */
    Check: {
      row_id: number | null;
      asked: number | null;
      decided: number | null;
      new_task: boolean | null;
      why: string | null;
    };
    /**
     * CommandListed
     * @description (1.4) One of an app's [[commands]].
     */
    CommandListed: {
      name: string;
      title: string;
      icon: string;
      palette: boolean;
    };
    /**
     * Failed
     * @description A route's answer when it has none to give: its gatherer has no database yet, nothing is stored, or the read
     *     failed (the stream's `agent` and `chat`).
     */
    Failed: {
      error: string;
    };
    /**
     * Failing
     * @description Its model calls failing, retried (the agent layer's `failing`): since when, how often, the latest's error.
     */
    Failing: {
      at: number;
      first: number;
      attempts: number;
      status: number | null;
      error: string | null;
      retrying: boolean;
    };
    /**
     * Folder
     * @description A folder of a gatherer's (folders/in_groups.py), or of the gatherers' (folders/of_groups.py).
     */
    Folder: {
      id: number;
      parent: number | null;
      name: string;
      /** @description closed (folders/in_groups.py's `close`): when, as an ISO time */
      closed?: string | null;
    };
    /**
     * Folders
     * @description A tree of folders: the folders, and where each item is filed (an actor by its channel, an app by its item, a
     *     gatherer by its name).
     */
    Folders: {
      folders: components["schemas"]["Folder"][];
      filed: {
        [key: string]: number;
      };
    };
    /**
     * Gatherer
     * @description A gatherer, or group, and its actors, newest created first.
     */
    Gatherer: {
      name: string;
      policy: string | null;
      agents: components["schemas"]["Actor"][];
      last: number | null;
      /** @description when it was made: its first event, else its config's time */
      created: number | null;
      /** @description its apps' open notifications, by instance */
      apps?: {
        [key: string]: components["schemas"]["AppNotices"];
      };
      /** @description an actor on its own: a group of one (groups.py's `alone`) */
      alone?: boolean;
      /** @description when what it holds last changed */
      changed?: number;
      /** @description its database could not be read */
      error?: string;
    };
    /**
     * Handles
     * @description An intent an app handles, for these types.
     */
    Handles: {
      intent: string;
      types: string[];
    };
    /**
     * HarnessInfo
     * @description What the page shows of a harness (agents.py's `harness_info`, from galaxia.agents.harnesses).
     */
    HarnessInfo: {
      label: string;
      /** @description its mark, an SVG */
      mark: string | null;
      /** @description the platform runs it: it can start and resume its sessions */
      runs: boolean;
      fullscreen: boolean;
      stopped: components["schemas"]["StoppedSays"];
      ask_says: components["schemas"]["AskSays"];
      /** @description whether its terminal, opened again, asks again what it asked before */
      asks_shown_again: boolean;
      reply_block: components["schemas"]["ReplyBlock"] | null;
      mcp: boolean;
      /** @description where it keeps its memory of a directory (a pattern its folders end with) */
      memory_folder: string | null;
      saves: {
        [key: string]: {
          [key: string]: unknown;
        };
      };
    };
    /**
     * Holder
     * @description The process that has its session open (ag's launcher, its calls).
     */
    Holder: {
      pid: number;
      by: string | null;
      /** @description the platform's own terminal, or a process under it */
      platform?: boolean;
    };
    /**
     * Home
     * @description The home (/api/home, and the stream's `home`): every gatherer and its actors, what the reader keeps of them, what
     *     each harness is; and what a new session starts from here (`Server.read_home`). A snapshot's home (`galaxia
     *     --out`: data.snapshot) is data.home()'s alone: none of read_home's fields (`app_groups` on).
     */
    Home: {
      home: string;
      /** @description the home's one database (ag home merge) */
      merged: boolean;
      now: number;
      running_seconds: number;
      gatherers: components["schemas"]["Gatherer"][];
      hook_servers: components["schemas"]["HookServer"][];
      /** @description {gatherer: "hidden" | "shown"} */
      hiding: {
        [key: string]: string;
      };
      /** @description the reader's names for gatherers */
      titles: {
        [key: string]: string;
      };
      /** @description {gatherer: {channel: when saved}} */
      saved: {
        [key: string]: {
          [key: string]: string;
        };
      };
      folders: {
        [key: string]: components["schemas"]["Folders"];
      };
      gatherer_folders: components["schemas"]["Folders"];
      places: {
        [key: string]: components["schemas"]["Place"];
      };
      tasks: {
        [key: string]: components["schemas"]["Tasks"];
      };
      /** @description {gatherer: {channel: last}}; None, never kept */
      seen: {
        [key: string]: {
          [key: string]: number;
        };
      } | null;
      harness_info: {
        [key: string]: components["schemas"]["HarnessInfo"];
      };
      /** @description the harness taken for an actor recorded before ag recorded its harness */
      harness_default: string;
      /** @description the group each open app is in, by its instance's id */
      app_groups: {
        [key: string]: string;
      };
      /** @description every open app instance, by its id, with the agents attached to it (what home.watch follows) */
      instances?: {
        [key: string]: components["schemas"]["OpenInstance"];
      };
      cwd: string;
      permission_modes: string[];
      terminals: boolean;
      /** @description the harnesses a new session can run on here */
      harnesses: string[];
      home_dir: string;
      app_requests: components["schemas"]["AppRequest"][];
      /** @description one more each time the apps installed change (app_host.py's `version`): the page reads them again */
      apps_version?: number;
    };
    /**
     * HomeChange
     * @description A record of the home changed (application_layer/server/sync/patch.py), named by its kind and id -- the keys on the way to it
     *     from the home: an agent's, its group's name and its channel -- with `set` and `unset` (some of its own fields, new
     *     or changed, and gone), `put` (the record whole) or `delete`.
     */
    HomeChange: {
      kind: string;
      id: (string | number)[];
      /** @description its own fields, new or changed; a field that holds records, their keys in order */
      set?: {
        [key: string]: unknown;
      };
      unset?: string[];
      put?: unknown;
      delete?: boolean;
    };
    /**
     * HomePatch
     * @description The stream's `home-patch`: the changes that make the home of version `base` -- the stream's `home`, which has
     *     its `v`, or its last `home-patch` -- the home of version `v`.
     */
    HomePatch: {
      v: number;
      base: number;
      changes: components["schemas"]["HomeChange"][];
    };
    /**
     * HookServer
     * @description A hook server ag started that still runs (home.py's `hook_servers`).
     */
    HookServer: {
      port: number | null;
      pid: number | null;
      upstream: string | null;
    };
    /**
     * Instance
     * @description An app's open instance (app_backend.py's `Instance`): `name`, the user's ("": not named), shown over its `title`.
     */
    Instance: {
      id: string;
      app: string;
      gatherer: string;
      folder: string | null;
      title: string;
      data: {
        [key: string]: unknown;
      };
      name: string;
    };
    /**
     * Item
     * @description An item of a context (reads.py's `context` items), or one the next call will carry (`_pending`, `_after_read`):
     *     an event, ag's made item, a preamble's part -- its group, its size and text (`clipped`: how much more there is).
     */
    Item: {
      position: number | null;
      group: string;
      name: string;
      tokens: number;
      row_id: number | null;
      made_id: number | null;
      at: number | null;
      clipped: number;
      text: string;
    };
    /**
     * LinkForm
     * @description The paths of `ag://<app>/...` links an app's panel opens (galaxia_interface's links.py); `paths`, a file's path
     *     an agent writes with no app named opens in it.
     */
    LinkForm: {
      form: string;
      about: string;
      paths?: boolean;
    };
    /**
     * Llm
     * @description ag's own model calls for the actor, by what they were for.
     */
    Llm: {
      by_purpose: components["schemas"]["LlmRow"][];
      total: components["schemas"]["LlmTotal"];
      calls: components["schemas"]["LlmCall"][];
    };
    /** LlmCall */
    LlmCall: {
      purpose: string | null;
      started: number | null;
      seconds: number | null;
      tokens_in: number;
      tokens_out: number;
    };
    /**
     * LlmRow
     * @description ag's own model calls for the actor, for one purpose.
     */
    LlmRow: {
      purpose: string;
      calls: number;
      tokens_in: number;
      tokens_out: number;
      seconds: number;
      errors: number;
      cost: number;
      unpriced: number;
      models: string[];
    };
    /** LlmTotal */
    LlmTotal: {
      calls: number;
      tokens_in: number;
      tokens_out: number;
      errors: number;
      cost: number;
      unpriced: number;
    };
    /**
     * MenuListed
     * @description (1.4) One of an app's [[menus]]: its command offered at a contribution point, where `when` holds.
     */
    MenuListed: {
      command: string;
      on: string;
      when: string;
    };
    /**
     * Name
     * @description An actor's name (agents.py's `names_of`): the reader's (`by` "user"), else its harness's own, or the platform's.
     */
    Name: {
      text: string;
      by: string | null;
    };
    /**
     * Notice
     * @description A notification an app sent, not settled since (app_notices.py).
     */
    Notice: {
      id: string;
      key: string | null;
      title: string | null;
      text: string | null;
      /** @description where it pops up: some of "ag", "system"; none, only listed */
      show: string[] | null;
      /** @description where in the app it is about, handed to its panel when opened */
      where: unknown;
      at: number | null;
    };
    /**
     * OpenInstance
     * @description An open instance as the home lists it (`instances`): the instance, and the agents attached to it.
     */
    OpenInstance: {
      id: string;
      app: string;
      gatherer: string;
      folder: string | null;
      title: string;
      data: {
        [key: string]: unknown;
      };
      name: string;
      attached: string[];
    };
    /**
     * Place
     * @description Where a group is placed in another group (folders/in_groups.py's `places`): that group, and its folder there (None: its
     *     top).
     */
    Place: {
      in: string;
      folder: number | null;
    };
    /** PlanChange */
    PlanChange: {
      label: string;
      title: string | null;
    };
    /** PlanChoice */
    PlanChoice: {
      id: string;
      label: string;
      title: string | null;
      primary: boolean;
    };
    /**
     * Read
     * @description A model call ag answered (a read) and its sizes.
     */
    Read: {
      read_id: number;
      at: number | null;
      row_id: number | null;
      basis: number | string | null;
      recorded_tokens: number | null;
      est_tokens: number | null;
      real_tokens: number | null;
      limit_tokens: number | null;
      sent_tokens: number | null;
      preamble_tokens: number | null;
      /** @description the tasks begun by then */
      tasks: number;
      rebuild: boolean;
    };
    /**
     * Recap
     * @description What its harness said it did while the user was away (its recap), cut to a line.
     */
    Recap: {
      text: string;
      at: number | null;
    };
    /**
     * ReplyBlock
     * @description A block its model writes in a reply that its terminal draws apart (a proposed plan, say).
     */
    ReplyBlock: {
      open: string;
      close: string;
      title: string;
    };
    /**
     * Sent
     * @description A message sent from Chat (sessions.py's `send`): its id, words and time.
     */
    Sent: {
      cid: string | null;
      text: string;
      at: number;
    };
    /**
     * Session
     * @description A session the platform started or keeps (sessions.py's table, with `list`'s state of it now).
     */
    Session: {
      session_id: string;
      gatherer: string;
      harness: string;
      cwd: string;
      permission_mode: string;
      created_at: string;
      turns: number;
      status: string;
      last_error: string | null;
      kept: number;
      model: string | null;
      started_as: string | null;
      ended: number;
      /** @description a coordinator agent's role, or an app's actor's: its app and instance, as JSON (app_agents.py's `role_of`) */
      role: string | null;
      /**
       * @description the part of the list a coordinator agent is over, the platform's (folders/kept.py's `overs`): in the home's
       *     rows (folders/home.py), as on its agent; none, its group's
       */
      over?: string | null;
      harness_id: string | null;
      /** @description its messages waiting in the platform's queue */
      queued: string[];
      /** @description the platform runs it in a terminal */
      terminal: boolean;
      answer: {
        [key: string]: unknown;
      } | null;
      /** @description when anything was last typed into its terminal */
      typed: number | null;
      /** @description when the key that stopped its turn was typed there */
      stopped_at: number | null;
      shown: {
        [key: string]: unknown;
      } | null;
      fullscreen: boolean;
      pid: number | null;
      /** @description when the platform's process of it started */
      since: number | null;
      sent: components["schemas"]["Sent"][];
    };
    /**
     * StatusListed
     * @description (1.4) One of an app's [[status]] items.
     */
    StatusListed: {
      name: string;
      title: string;
      icon: string;
      command: string;
    };
    /**
     * Stopped
     * @description How a turn stopped short (the agent layer's `stopped`): interrupted (Esc), on an error it gave up on, its
     *     process closed under it, or another reason its harness gives.
     */
    Stopped: {
      kind: string;
      at?: number | null;
      text?: string | null;
      status?: number | string | null;
      reason?: string | null;
    };
    /**
     * StoppedSays
     * @description A harness's words for a turn stopped short (harness_kit's `stopped_says`): the mark before them, an
     *     interruption, an error (with its HTTP status, `{status}`, when known), and other reasons, by their names.
     */
    StoppedSays: {
      lead: string;
      interrupted: string;
      error: string;
      error_status?: string;
      reasons?: {
        [key: string]: string;
      };
    };
    /**
     * TakenBack
     * @description The message its harness put back in its box, stopped (Esc) before any of its answer came (the agent layer's
     *     `taken_back`): its words, when, and when ag read the call before.
     */
    TakenBack: {
      text: string;
      at: number;
      since: number | null;
      /** @description the send it was, from Chat (Chat's view's) */
      cid?: string | null;
    };
    /** Task */
    Task: {
      id: number;
      name: string | null;
    };
    /**
     * Tasks
     * @description A gatherer's tasks (tasks.py), oldest first, and the task each item is in.
     */
    Tasks: {
      tasks: components["schemas"]["Task"][];
      tasked: {
        [key: string]: number;
      };
    };
    /**
     * ToolListed
     * @description A tool an app gives agents, and what handles its calls (its backend, or its panel).
     */
    ToolListed: {
      name: string;
      description: string;
      input_schema: {
        [key: string]: unknown;
      };
      handled_by: string;
    };
    /**
     * Typed
     * @description What the user wrote to the session as it worked, or sent between turns (agent_records.py's `typed`).
     */
    Typed: {
      text: string;
      at: number | null;
      sent: number | null;
      joins: boolean;
      chat?: boolean;
    };
    /**
     * Usage
     * @description Every item every call of the actor sent, added up by kind (reads.py's `_usage`).
     */
    Usage: {
      tokens: number;
      entries: components["schemas"]["UsageEntry"][];
      not_counted: number;
      calls: number;
      real_tokens: number;
      real_calls: number;
    };
    /**
     * UsageEntry
     * @description One kind of what all calls sent, added up.
     */
    UsageEntry: {
      group: string;
      name: string;
      items: number;
      tokens: number;
    };
  };
  responses: never;
  parameters: never;
  requestBodies: never;
  headers: never;
  pathItems: never;
}
export type $defs = Record<string, never>;
export type operations = Record<string, never>;
