// THE TOOL GATEWAY (application_layer/server/tool_gateway.py; DESIGN.md, "Apps: the platform"): the apps' tools for
// every agent, through one MCP server each -- /mcp/<actor>, given to every session at launch whose harness takes one
// (the agent layer's to say: Claude Code, codex) -- and the same calls through `galaxia apps` in the agent's shell, for
// any harness (galaxia/cli/apps.py), and agapps from its Python (galaxia/cli/pylib/agapps.py).
//
// Who may use an app's instance is places/' access, asked at every call: the agents in the instance's task, or every
// agent of its group (an app whose manifest says `access = "group"`), or the group's coordinator agent. What an agent
// is given by name when it starts is only what it may use then.
//
//     on(gatherer)                 the apps on for a gatherer: every app installed (found), in every group alike
//     offered(gatherer, channels)  those whose tools an agent is given by name when it starts: each "group" app, and
//                                  each "task" app it may use an instance of then (every one, for a coordinator agent)
//     tools(gatherer, channels)    the tools for the apps themselves (AG_TOOLS: apps_list, apps_help, apps_mine,
//                                  apps_call, platform_ls), and the offered apps' own, as MCP lists them:
//                                  `<app>_<tool>`, each with the host's `instance` argument
//     instructions(cli, head)     what every agent is told of the apps: the MCP server's `instructions` (Claude Code
//                                  adds them to its system prompt), and `galaxia apps`'s list -- every app installed,
//                                  and who may use it; the "group" apps' own words. A "task" app's own words are the
//                                  agent's own instructions (`contributions`), when it may use one as it starts
//     call(actor, name, args)      a tool called by an actor: one of AG_TOOLS, else an app's, to the instance it may use
//                                  (`resolve`) -- then as apps/ calls any (asking places/' access again)
//     contributions(session)       what a session's agent is given for them at launch (the agent layer makes its
//                                  harness's options of it): the MCP server -- and, for a harness that takes none
//                                  (Antigravity), instructions naming `galaxia apps` instead; the "task" apps'
//                                  instructions; and, for one asking `edit_guard`, the guard on its own edit tools (an
//                                  EDIT hook asking /api/apps/guard, which the agent layer runs); nothing if no app is
//                                  installed
//
// `origin` (where the platform serves) is set by main.ts once it listens.
import {
  INSTANCE_ARG,
  SYSTEM_SLOTS,
  splitToolName,
  toolMcp,
  toolName,
  toolOf,
  told,
  type Manifest,
} from "@galaxia/protocol";
import type { Instance, ToolResult } from "../protocols/apps.ts";
import { AppError } from "../protocols/gate.ts";
import type { GatewayParts, Row } from "../protocols/gateway.ts";
import { lower, pyStr, sortedStrings, str, strip, truthy } from "../shared/habits.ts";
import type { ListedTool } from "./mcp.ts";

/** the MCP server's name: harnesses show its tools as mcp__ag-apps__<app>_<tool> */
export const NAME = "ag-apps";
/** a Hook's `when`: before each of the harness's own file edits (galaxia/agents/model/ports.py's EDIT) */
export const EDIT = "edit";
/** a session's role as its group's coordinator agent (AgentAPI's COORDINATOR) */
export const COORDINATOR = "coordinator";
export const TASK = "task";
export const GROUP = "group";
export const GROUP_WHY = "your group";

export const ABOUT =
  "The apps of this platform: each a panel the user may have open beside your conversation. What you do in one, " +
  "the user sees there; what the user does there, you are told as a message from its stream. You may use an " +
  "app's instance when it is in your task -- or, for an app every agent of your group shares, always -- and " +
  "each call is checked when you make it. An app's tools are named <app>_<tool>; give `instance` when you may " +
  "use more than one of its instances. For the apps themselves: apps_list (every app installed, and who may use " +
  "it), apps_help (an app's instructions and tools), apps_mine (the instances you may use now, and why), " +
  "apps_call (a tool of an app you may use but were not given by name: one put in your task after you started) " +
  "and platform_ls (the platform's folders, tasks, actors and apps, walked like a directory). Your harness " +
  "may show these tools, and the apps', with a prefix for this server (mcp__ag-apps__apps_list).";
export const CLI =
  "Run them in your shell, where they reach the platform on this machine: `galaxia apps list`, `galaxia apps help <app>`, " +
  "`galaxia apps mine`, `galaxia apps call <app>_<tool> '<JSON arguments>' [--instance ID]` and `galaxia tasks [path]`.";
export const PYTHON =
  "From Python -- to loop over an app's tools, or keep what they return out of your context -- `import agapps` " +
  '(on PYTHONPATH in your shell): `agapps.app("<app>").<tool>(...)` calls <app>_<tool>, checked as any call ' +
  "is, and returns its text, or its JSON parsed; `help(agapps)` says the rest.";
export const LEAD =
  "You coordinate this group: you may use every instance of its apps without being in their tasks. A call goes " +
  "to the one you name with `instance`, when several are open (a refusal lists them), and, none open, to one " +
  "opened for you. Install, uninstall or update an app only when the user asks you to.";
export const WHO: Readonly<Record<string, string>> = {
  [TASK]: "the agents in its task",
  [GROUP]: "every agent of the group",
};

/** The tools for the apps themselves. */
export const AG_TOOLS: readonly ListedTool[] = [
  {
    name: "apps_list",
    inputSchema: { type: "object", properties: {} },
    description:
      "Every app installed in this platform: what each is, who may use its instances (the agents in its " +
      "task, or every agent of the group), whether it can start with an agent of its own, and its tools' " +
      "names.",
  },
  {
    name: "apps_help",
    inputSchema: {
      type: "object",
      required: ["app"],
      properties: { app: { type: "string", description: "The app's name, as apps_list gives it." } },
    },
    description: "An app's instructions, and each of its tools with what it takes.",
  },
  {
    name: "apps_mine",
    inputSchema: { type: "object", properties: {} },
    description:
      "The app instances you may use now: each one's app, id, name and folder, why you may use it (your " +
      "task, your group), and who else is in that task.",
  },
  {
    name: "apps_call",
    inputSchema: {
      type: "object",
      required: ["app", "tool"],
      properties: {
        app: { type: "string", description: "The app's name, as apps_list gives it." },
        tool: { type: "string", description: "Its tool's name, as apps_help lists it." },
        arguments: { type: "object", description: "The tool's arguments." },
        instance: { type: "string", description: "Which instance, if you may use more than one (its id)." },
      },
    },
    description:
      "Call a tool of an app you may use but were not given by name: one put in your task after you " +
      "started. The same check as any app tool's: you must be able to use the instance.",
  },
  {
    name: "platform_ls",
    inputSchema: {
      type: "object",
      properties: {
        path: {
          type: "string",
          description:
            "A folder's path (`Figures/Plots`), `task:<id>`, or `/` for your " + "group's top; none: where you are.",
        },
      },
    },
    description:
      "The platform's folders, tasks, actors and app instances, walked like a directory: what is in a " +
      "folder or a task, with each actor's status and each app instance's id. Read only.",
  },
];
export const AG_TOOL_NAMES: readonly string[] = AG_TOOLS.map((t) => t.name);

/** What a session's agent is given for the apps at launch (AgentAPI's Contributions, as JSON has it). */
export interface Contributions {
  tools: { name: string; url: string; instead: string }[];
  hooks: { when: string; url: string; command: string }[];
  instructions: string;
  pollers: unknown[];
}

const NONE = (): Contributions => ({ tools: [], hooks: [], instructions: "", pollers: [] });

/** The id an actor is known by: the one it was started under (a codex session's, before its thread had one). */
export function actorOf(s: Row): string {
  return String(s.started_as || s.session_id);
}

/** The channels a session's agent is known by in its gatherer's tasks: its session's, and the one it was started
 * under (a codex session's, before its thread had one). */
export function channelsOf(s: Row): string[] {
  return [s.session_id, s.started_as].filter((c) => c).map(String);
}

/** Whether the session `s` is its gatherer's own agent (AgentAPI's COORDINATOR role): given every app on, and may use
 * every instance of its group. */
export function lead(s: Row): boolean {
  return s.role === COORDINATOR;
}

/** MCP's result of a text (ToolResult.text, .error). */
const text = (t: string): ToolResult => ({ content: [{ type: "text", text: t }], isError: false });
const failed = (t: string): ToolResult => ({ content: [{ type: "text", text: t }], isError: true });

/** urllib.parse.urlencode's form of a query: quote_plus of each key and value (letters, digits and `_.-~` kept, a
 * space a "+", every other byte of its UTF-8 %XX). */
export function urlencode(pairs: Record<string, string>): string {
  const q = (s: string) =>
    [...Buffer.from(s, "utf8")]
      .map((b) =>
        /[A-Za-z0-9_.\-~]/.test(String.fromCharCode(b))
          ? String.fromCharCode(b)
          : b === 0x20
            ? "+"
            : `%${b.toString(16).toUpperCase().padStart(2, "0")}`,
      )
      .join("");
  return Object.entries(pairs)
    .map(([k, v]) => `${q(k)}=${q(v)}`)
    .join("&");
}

export class ToolGateway {
  /** where the platform serves (http://127.0.0.1:<port>): "" until it listens */
  origin = "";
  private p: GatewayParts;

  constructor(parts: GatewayParts) {
    this.p = parts;
  }

  /** The apps on for `gatherer` (module doc): every app installed (found), the same for every group -- there is no
   * turning one off in a group -- but those the page shows itself (a system slot's) and those that come with Galaxia
   * and give agents nothing (no tool, no instructions: Settings), which agents are not told of. By name. (The same
   * for every group: Python's `on(gatherer)` took one it did not read.) */
  on(): Manifest[] {
    const apps = this.p.apps();
    const out: Manifest[] = [];
    for (const name of sortedStrings(apps.keys())) {
      const m = apps.get(name) as Manifest;
      const firstParty = this.p.firstParty(m);
      if ((SYSTEM_SLOTS as readonly string[]).includes(m.slot) && firstParty) continue; // (the page's own)
      if (firstParty && !m.tools.length && !strip(m.instructions)) continue;
      out.push(m);
    }
    return out;
  }

  /** What an agent is told of a call of a tool it isn't given now: one it was given when its session started, its app
   * uninstalled (or updated without it) since -- the agent's list of tools is only read again then. */
  gone(name: string): string {
    const names = this.on().map((m) => m.name); // (the same in every group; not Galaxia's own: `on`)
    return (
      `${name}: no such tool now. Its app was uninstalled, or changed, after your session started; the apps ` +
      `installed now: ${names.join(", ") || "none"}.`
    );
  }

  /** The apps whose tools an agent of `gatherer` (any of `channels`) is given by name: each "group" app, and each
   * "task" app it may use an instance of now. `head`, the gatherer's own agent (`lead`): every one on. */
  async offered(gatherer: string, channels: readonly string[] = [], head = false): Promise<Manifest[]> {
    if (head) return this.on();
    const mine = new Set<string>();
    if (channels.length) {
      const row: Row = { gatherer, session_id: channels[0] ?? "", started_as: channels[1] ?? null };
      for (const [i] of await this.p.usable(row)) mine.add(i.app);
    }
    return this.on().filter((m) => m.access === GROUP || mine.has(m.name));
  }

  /** The "task" apps an agent may use an instance of now: their instructions its own, and their edit guard on it,
   * when it starts (`contributions`). */
  async taskApps(gatherer: string, channels: readonly string[] = []): Promise<Manifest[]> {
    return (await this.offered(gatherer, channels)).filter((m) => m.access === TASK);
  }

  /** The tools for the apps themselves, and those of the apps an agent of `gatherer` is given (`offered`), as MCP
   * lists them. */
  async tools(gatherer: string, channels: readonly string[] = [], head = false): Promise<ListedTool[]> {
    const own = (await this.offered(gatherer, channels, head)).flatMap((m) =>
      m.tools.map((t) => toolMcp(t, m.name, m.label) as ListedTool),
    );
    return [...AG_TOOLS.map((t) => ({ ...t })), ...own];
  }

  /** What every agent is told of the apps (module doc): how they are used, every app installed and who may use it,
   * and the "group" apps' own words, each under its name -- for `head`, the gatherer's own agent, every app's. `cli`:
   * with how to reach them through `galaxia apps`, for a harness given no MCP server. "" with no app installed. */
  instructions(cli = false, head = false): string {
    const apps = this.on();
    if (!apps.length) return "";
    const parts = [
      ABOUT + (cli ? " " + CLI : "") + " " + PYTHON + (head ? " " + LEAD : ""),
      "Installed:\n" +
        apps.map((m) => `- ${m.label} (${m.name}): ${m.description || m.label} -- used by ${WHO[m.access]}`).join("\n"),
    ];
    for (const m of apps)
      if (m.access === GROUP || head) {
        const about = strip(told(m) || m.description);
        parts.push(about ? `## ${m.label} (${m.name})\n${about}` : `## ${m.label} (${m.name})`);
      }
    return parts.join("\n\n");
  }

  /** What the session `s` (a row of sessions' table) is given for the apps at launch, which the agent layer makes its
   * harness's options of: the apps' MCP server, at /mcp/<actor> -- what it is told instead, where its harness takes
   * none: how to reach them through `galaxia apps`; as its instructions, the "task" apps' it may use one of now (a
   * gatherer agent, which has instructions of its own, is not given them as its own); for one asking `edit_guard`, the
   * guard on its harness's own edit tools: an EDIT hook whose url is /api/apps/guard, which the agent layer runs as its
   * harness takes one. Nothing when no app is installed. (What a harness takes of it -- none of it, for one the agent
   * layer has no rules for -- is the agent layer's to say.) */
  async contributions(s: Row): Promise<Contributions> {
    const gatherer = str(s.gatherer);
    if (!this.origin || !gatherer || !this.on().length) return NONE();
    const channels = channelsOf(s);
    const head = lead(s);
    const mine = head ? [] : await this.taskApps(gatherer, channels);
    const server = {
      name: NAME,
      url: `${this.origin}/mcp/${actorOf(s)}`,
      instead: this.instructions(true, head),
    };
    const hooks: Contributions["hooks"] = [];
    if (mine.some((m) => m.capabilities.edit_guard)) {
      const q = urlencode({ gatherer, channel: channels[0] });
      hooks.push({ when: EDIT, url: `${this.origin}/api/apps/guard?${q}`, command: "" });
    }
    return {
      tools: [server],
      hooks,
      instructions: mine
        .map((m) => strip(told(m)))
        .filter((t) => t)
        .join("\n\n"),
      pollers: [],
    };
  }

  // ---- a call

  /** The session an actor's id names (its own, or the one it was started under), else AppError 404. */
  rowOf(rows: readonly Row[], actor: string): Row {
    const row = rows.find((r) => actor && (actor === r.session_id || actor === r.started_as));
    if (row === undefined) throw new AppError(`${actor || "(none)"}: not an actor this platform runs`, 404);
    return row;
  }

  private instanceLine(i: Instance, why: string | null = null): string {
    const where = i.folder ? ` in ${i.folder}` : "";
    return `${this.p.shown(i)}${where}` + (why ? `: ${why}` : "");
  }

  /** [app, tool, instance, the tool's own arguments] of a call by the actor of `row` (places/' access, asked now):
   *
   * - the app one installed, the tool one of its;
   * - the instance the one it names (`instance`), if it may use it;
   * - else the one it may use, if one; several: refused, each named;
   * - none: a "group" app's (or, for the coordinator agent, any app's) opened for its group and folder, as the app's
   *   `instances` says; a "task" app's refused, saying which tasks hold one and how one comes to be in its task.
   *
   * A "group" app's instance is every agent's of the group, so for one (but the coordinator agent's) it is the one it
   * may use through its task, if one; else the one for its group and folder (`groupS`) -- never refused for several. */
  async resolve(
    row: Row,
    name: string,
    given: Record<string, unknown>,
  ): Promise<[string, string, Instance, Record<string, unknown>]> {
    const gatherer = String(row.gatherer);
    const head = lead(row);
    const apps = new Map(this.on().map((m) => [m.name, m]));
    const split = splitToolName(name, apps.keys());
    if (split === null || toolOf(apps.get(split[0]) as Manifest, split[1]) === null)
      throw new AppError(
        `${name}: no such tool of the apps installed (${sortedStrings(apps.keys()).join(", ") || "none"})`,
        404,
      );
    const [app, tool] = split;
    const m = apps.get(app) as Manifest;
    const args = { ...given };
    const named = args[INSTANCE_ARG];
    delete args[INSTANCE_ARG];
    const mine = await this.p.usable(row, app);
    if (truthy(named)) {
      const inst = mine.find(([i]) => i.id === named)?.[0];
      if (inst === undefined) throw new AppError(await this.notYours(row, m, pyStr(named), mine), 403);
      return [app, tool, inst, args];
    }
    const through = mine.filter(([, w]) => w !== GROUP_WHY).map(([i]) => i);
    if (m.access === GROUP && !head)
      return [app, tool, through.length === 1 ? through[0] : await this.groupS(row, m, mine), args];
    if (mine.length === 1) return [app, tool, mine[0][0], args];
    if (mine.length)
      throw new AppError(
        `${mine.length} of ${m.label} you may use: say which with \`instance\` (` +
          mine.map(([i]) => this.instanceLine(i)).join("; ") +
          ")",
      );
    if (head)
      return [app, tool, await this.p.open(app, gatherer, str(row.cwd) || null, {}, String(row.session_id)), args];
    throw new AppError(await this.noneYours(gatherer, m), 403);
  }

  /** A "group" app's instance for the actor of `row`, which may use none through its task (`resolve`): the one the
   * app's `instances` finds for its group and folder (places/' `open`: the group's one, or its folder's or its
   * checkout's), opened if there is none -- and, for an app with any number, the one open at its folder and in no task
   * (`reusable`, as the page's `reuse` finds one), else the group's one if exactly one is open (`mine`: the instances
   * it may use, every one of the group's), before a new one is opened there. */
  private async groupS(row: Row, m: Manifest, mine: [Instance, string][]): Promise<Instance> {
    const gatherer = String(row.gatherer);
    const folder = str(row.cwd) || null;
    if (m.instances === "many") {
      const kept = (await this.p.reusable(gatherer, m.name, folder)) ?? (mine.length === 1 ? mine[0][0] : null);
      if (kept !== null) return kept;
    }
    return this.p.open(m.name, gatherer, folder, {}, String(row.session_id));
  }

  private async noneYours(gatherer: string, m: Manifest): Promise<string> {
    const held = await this.p.holders(gatherer, m.name);
    const joins = this.p.onTask(m) === "join";
    const how = joins
      ? 'One is yours to use once it is in your task: the user puts one in it from the platform ("+" on your ' +
        "row, or dragging it onto your row). "
      : "The user has set it not to be put in an actor's task, so none can be yours unless they change that on " +
        "the platform's Apps page. ";
    return (
      `${m.label}: you may use none of its instances. ` +
      how +
      (held.length ? `Open in your group: ${held.join("; ")}.` : "None is open in your group.")
    );
  }

  private async notYours(row: Row, m: Manifest, named: string, mine: [Instance, string][]): Promise<string> {
    const there = (await this.p.instancesOf(String(row.gatherer), m.name)).find((i) => i.id === named);
    const yours = mine.map(([i, w]) => this.instanceLine(i, w)).join("; ") || "none";
    if (there === undefined) return `${named}: no ${m.label} of your group has that id. Yours: ${yours}.`;
    return (
      `${named}: you may not use ${this.p.shown(there)}: it is not in your task. Yours: ${yours}` +
      ". The user can put it in your task from the platform."
    );
  }

  /** A tool called by an actor (its id): MCP's result, {content, isError} -- a refusal one too, for the agent to
   * read. */
  async call(rows: readonly Row[], actor: string, name: string, args: Record<string, unknown>): Promise<ToolResult> {
    let row: Row;
    let resolved: [string, string, Instance, Record<string, unknown>];
    try {
      row = this.rowOf(rows, actor);
      if (AG_TOOL_NAMES.includes(name)) return await this.agTool(row, name, { ...args });
      resolved = await this.resolve(row, name, args);
    } catch (err) {
      if (err instanceof AppError) return failed(err.message);
      throw err;
    }
    return this.callApp(row, ...resolved);
  }

  private callApp(
    row: Row,
    app: string,
    tool: string,
    inst: Instance,
    own: Record<string, unknown>,
  ): Promise<ToolResult> {
    const caller = {
      channel: String(row.session_id),
      gatherer: String(row.gatherer),
      harness: (row.harness as string | undefined) ?? null,
      folder: str(row.cwd) || null,
    };
    return this.p.call(app, inst, tool, own, caller, lead(row));
  }

  /** One of AG_TOOLS, for the actor of `row`. */
  private async agTool(row: Row, name: string, args: Record<string, unknown>): Promise<ToolResult> {
    if (name === "apps_list") return text(this.appsList());
    if (name === "apps_help") return text(this.appsHelp(str(args.app)));
    if (name === "apps_mine") return text(await this.appsMine(row));
    if (name === "platform_ls") {
      try {
        return text(await this.p.treeText(actorOf(row), str(args.path)));
      } catch (err) {
        // (the list's refusal -- a ValueError's -- or the agent layer's: the tool's refusal)
        const e = err as { name?: string; kind?: unknown; message?: string };
        if (e?.name === "ValueError" || e?.name === "RpcError" || e?.name === "Refused" || e?.name === "AgentAPIError")
          throw new AppError(String(e.message ?? ""));
        throw err;
      }
    }
    const app = strip(str(args.app));
    let tool = strip(str(args.tool));
    if (!app || !tool) throw new AppError("apps_call: `app` and `tool` (apps_help lists an app's tools)");
    if (!tool.startsWith(app + "_")) tool = toolName(app, tool);
    const said = args.arguments;
    const inner = said && typeof said === "object" && !Array.isArray(said) ? (said as Record<string, unknown>) : {};
    let given: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(args)) if (!["app", "tool", "arguments", "instance"].includes(k)) given[k] = v;
    given = { ...given, ...inner };
    if (truthy(args.instance)) given = { ...given, [INSTANCE_ARG]: pyStr(args.instance) };
    const [a, t, inst, own] = await this.resolve(row, tool, given);
    return this.callApp(row, a, t, inst, own);
  }

  appsList(): string {
    const apps = this.on();
    if (!apps.length) return "No app is installed.";
    const lines = apps.map((m) => {
      const tools = m.tools.map((t) => toolName(m.name, t.name)).join(", ") || "none";
      return (
        `- ${m.label} (${m.name}): ${m.description || m.label}. Used by ${WHO[m.access]}. ` +
        (m.agent.offered ? "It can start with an agent of its own. " : "") +
        `Tools: ${tools}.`
      );
    });
    return "Apps installed:\n" + lines.join("\n") + "\n\napps_help <app> gives one's instructions and its tools.";
  }

  appsHelp(name: string): string {
    const m = this.on().find((x) => x.name === name || lower(x.label) === lower(name));
    if (m === undefined)
      throw new AppError(
        `${name || "(none)"}: no such app installed (${
          this.on()
            .map((x) => x.name)
            .join(", ") || "none"
        })`,
      );
    const tools = m.tools.map((t) => ({
      name: toolName(m.name, t.name),
      description: t.description,
      arguments: t.input_schema,
    }));
    const about = strip(told(m) || m.description);
    return (
      `# ${m.label} (${m.name})\nUsed by ${WHO[m.access]}.\n\n${about}\n\n## Tools\n` +
      JSON.stringify(tools, null, 1) +
      "\n\nEach also takes `instance`: which one, if you may use more than one. A tool you were not given by " +
      "name: apps_call with `app`, `tool` and `arguments`."
    );
  }

  async appsMine(row: Row): Promise<string> {
    const mine = await this.p.usable(row);
    const head = lead(row)
      ? "You coordinate this group: you may use every instance of its apps."
      : "The instances you may use now. Every agent of your group may also use the group's apps (" +
        (this.on()
          .filter((m) => m.access === GROUP)
          .map((m) => m.label)
          .join(", ") || "none") +
        "): one is opened for you on first use.";
    if (!mine.length) return head + "\nNone is open for you now.";
    const known = this.p.tasks(String(row.gatherer));
    const channels = channelsOf(row);
    const lines = mine.map(([i, w]) => {
      const tid = known.tasked[APP + i.id];
      const others =
        tid !== undefined
          ? Object.entries(known.tasked)
              .filter(([c, t]) => t === tid && !c.startsWith(APP) && !channels.includes(c))
              .map(([c]) => c)
          : [];
      return `- ${this.instanceLine(i, w)}` + (others.length ? ` (with actors ${others.join(", ")})` : "");
    });
    return head + "\n" + lines.join("\n");
  }

  /** What `galaxia apps` shows an actor: its gatherer's apps it is given, each with its tools and instructions, the
   * instances of each it may use now (`usable`) -- and every app installed, as apps_list says it (`installed`). */
  async listed(rows: readonly Row[], actor: string): Promise<Record<string, unknown>> {
    const row = this.rowOf(rows, actor);
    const head = lead(row);
    const mine = new Map<string, Record<string, unknown>[]>();
    for (const [i, w] of await this.p.usable(row)) {
      if (!mine.has(i.app)) mine.set(i.app, []);
      (mine.get(i.app) as Record<string, unknown>[]).push({
        id: i.id,
        name: i.name,
        title: i.title,
        folder: i.folder,
        why: w,
      });
    }
    const channels = channelsOf(row);
    const g = String(row.gatherer);
    return {
      gatherer: row.gatherer,
      instructions: this.instructions(true, head),
      installed: this.appsList(),
      apps: (await this.offered(g, channels, head)).map((m) => ({
        name: m.name,
        label: m.label,
        access: m.access,
        tools: m.tools.map((t) => toolMcp(t, m.name)),
        usable: mine.get(m.name) ?? [],
      })),
    };
  }
}

/** An app's instance as an item of a task (tasks.py's app_item): "app:<its id>". */
const APP = "app:";
