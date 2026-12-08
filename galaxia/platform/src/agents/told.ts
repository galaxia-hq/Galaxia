// What an agent is told of the apps (moved from the tool gateway's tools.ts, DESIGN.md "Step 15b", step 4): the
// apps' MCP server's instructions (Claude Code adds them to its system prompt), `galaxia apps`'s words for a harness
// given no MCP server, the platform's own tools (AG_TOOLS: apps_list, apps_help, apps_mine, apps_call, platform_ls for
// the apps themselves, chat_say for a message to the user before a turn's last one, and galaxia_exec for a program that
// calls the agent's tools: exec.ts) and the answers of those that
// only read the apps found or the words given (`say`). Each a function of the apps an agent may be told of (apps/'
// forAgents); agents/tools.ts gives them to agents. And what an agent is told of a call of the agent layer's cut short
// (`waitedMost`: agents/actor_tools.ts's long calls) -- the rest of those tools' words are the agent layer's own
// (agent_api.json's `for_agents`).
import { told, toolName, type Manifest } from "@galaxia/protocol";
import { AppError } from "../interfaces/dispatch.ts";
import type { ListedTool } from "../interfaces/agents.ts";
import { EXEC } from "./exec.ts";

export const TASK = "task";
export const GROUP = "group";
/** The platform's tool for a message to the user before a turn's last one (galaxia/agents/model/message_types.py's
 * SAY), and the types it takes (its TYPES). */
export const SAY = "chat_say";
export const SAY_TYPES: readonly string[] = ["persistent_message", "progress_update"];
/** The executor's tools a galaxia_exec program uses most, with their arguments (its own tool list has none of them by
 * name): each tool's first arguments in the order its function takes them (required, then optional, each in
 * apps/executor/app.toml's order: exec.test.ts checks), an optional one after "=". */
export const MACHINE_CALLS =
  "run(command, cwd=, env=, timeout=, background=) -> {output, code}, read(path, offset=, length=) -> {content, " +
  "sha256, ...}, write(path, content, encoding=, if_sha256=), replace(path, old, new, all=, if_sha256=), " +
  "list(path=) -> {entries}, grep(pattern, path=, glob=, ignore_case=, files=) -> {matches: [{path, line, text}]}, " +
  "glob(pattern, path=) -> {files}";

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
/** What every agent is told of how its replies are shown: Chat draws their markdown, and a Mermaid diagram as one
 * (@galaxia/ui's diagrams.ts) -- which a diagram drawn in text, wrapped in a narrow pane, is not; a live page named by
 * its <title> among what it made for the user (knowledge/history/artifacts.py); and each message's type
 * (galaxia/agents/model/message_types.py): its turn's last message is its reply, always shown, and one before that goes
 * through chat_say, its type an argument -- words a model writes between tool calls may come back only as a summary of
 * them (Claude Opus 5.5's progress updates), a tool call's input always whole. A persistent message always shown, a
 * progress update folded. */
export const CHAT =
  "The user reads your replies in Chat, which draws their markdown -- and a ```mermaid block as the diagram it " +
  "says: for a flowchart, a sequence of calls or a state machine, write Mermaid rather than drawing it in text. A " +
  "```html block it draws as a live page of its own (its scripts run, it may load from the internet, and its <html> " +
  'says data-theme="light" or "dark"): use one for a plot, a visualization or anything shown more easily in HTML ' +
  "than in text, and give it a <title> naming it in a few words: Chat lists it by that name under the " +
  "conversation. To show HTML as code instead, write ```html source. Your turn's last message, after your last tool " +
  "call, is your reply: Chat always shows it. To tell the user anything before then, while you still have tool " +
  "calls to make, call chat_say with your words and their type, together with your next tool call, rather than " +
  "writing them as a message: words written between tool calls may reach the user only as a short summary. Its " +
  "type is persistent_message for what the user needs to know even if they didn't care how you did it or what you " +
  "were doing at any point in time -- Chat always shows it -- or progress_update for what they would only want to " +
  "know while waiting and watching you work -- Chat folds it once it is past.";
export const CLI =
  "Run them in your shell, where they reach the platform on this machine: `galaxia apps list`, `galaxia apps help <app>`, " +
  "`galaxia apps mine`, `galaxia apps call <app>_<tool> '<JSON arguments>' [--instance ID]` and `galaxia tasks [path]`.";
/** How a harness given no MCP server reaches the apps from its own Python (galaxia/cli/pylib/agapps.py). */
export const PYTHON =
  "From Python -- to loop over an app's tools, or keep what they return out of your context -- `import agapps` " +
  '(on PYTHONPATH in your shell): `agapps.app("<app>").<tool>(...)` calls <app>_<tool>, checked as any call ' +
  "is, and returns its text, or its JSON parsed; `help(agapps)` says the rest.";
/** (step 33) What an agent given the apps' MCP server is told of galaxia_exec, in PYTHON's place. */
export const PROGRAMS =
  "To call several tools in one step -- a loop, a filter, results combined -- write a Python program for " +
  `${EXEC}. It runs in a sandbox that exists only for that run and reaches nothing but your tools: in it, ` +
  '`galaxia.app("<app>").<tool>(...)` calls an app\'s tool, `galaxia.machine.<tool>(...)` acts on your machine ' +
  "(run, read, write, ...) through your executor, and `galaxia.actors` reaches the other agents; " +
  "`galaxia.tools()` lists them, and `help()` of one says what it takes. Nothing is kept between runs: to keep " +
  "something, write it to your machine with `galaxia.machine.write`. Only what the program prints comes back to " +
  "you; the user sees its calls in Chat once it ends.";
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
            "A folder's path from the list's top (`making_ag/Work`; a coordinator agent's over a folder, from its " +
            "folder down), `task:<id>`, or `/` for the top; none: where you are.",
        },
      },
    },
    description:
      "The platform's folders, tasks, actors and app instances, walked like a directory: what is in a " +
      "folder or a task, with each actor's status and each app instance's id. Read only.",
  },
  {
    name: SAY,
    inputSchema: {
      type: "object",
      required: ["text", "type"],
      properties: {
        text: { type: "string", description: "Your message to the user, in markdown, as you would write it." },
        type: {
          type: "string",
          enum: [...SAY_TYPES],
          description:
            "persistent_message: what the user needs to know even if they didn't care how you did it or what you " +
            "were doing at any point in time (Chat always shows it). progress_update: what they would only want to " +
            "know while waiting and watching you work (Chat folds it once it is past).",
        },
      },
    },
    description:
      "Tell the user something in Chat before your turn's last message: use it for every message you have for the " +
      "user while you still have tool calls to make, rather than writing it as text between tool calls -- that text " +
      "may reach the user only as a short summary, while these words are shown whole, as your message. Call it " +
      "together with your next tool call, in the same response, so that it costs no step of its own, and give the " +
      "message's type. Not for your turn's last message, the one after your last tool call: write that as your " +
      "reply, which Chat always shows.",
  },
  {
    name: EXEC,
    inputSchema: {
      type: "object",
      required: ["code"],
      properties: {
        code: { type: "string", description: "The Python program: the standard library, and `galaxia`." },
        description: {
          type: "string",
          description:
            "What the program does, in a few words for the user, in the active voice ('Read the test files'): " +
            "Chat shows it as the program's line. Never given to the program.",
        },
        timeout: { type: "number", description: "Seconds it may run: 120 by default, 600 at most." },
      },
    },
    description:
      "Run a Python program that calls your tools: loops, conditions, filtering and combining results, with no " +
      "round trip to you between calls -- only what it prints comes back. Give it a description, a few words for " +
      "the user in the active voice ('Read the test files'): Chat shows it as the program's line. It runs in a " +
      "sandbox that exists only for that run: it can't reach files, the network or commands itself, and nothing is " +
      "kept between runs. " +
      '`galaxia` is already loaded (import galaxia works too). In it, galaxia.app("<app>").<tool>(...) calls an ' +
      "app's tool -- your tool <app>_<tool>, its arguments as a Python function's: by position (required ones " +
      "first, then the rest, as help() lists them) or by name -- " +
      'galaxia.actors.<call>(...) one of your actors_<call> tools, galaxia.call("<tool name>", {...}) any tool by ' +
      "its name, and " +
      `galaxia.machine.<tool>(...) acts on your machine through your executor: ${MACHINE_CALLS}. ` +
      "galaxia.tools() lists every tool's name, help(galaxia.app(\"<app>\")) an app's, and help() of one what it " +
      "takes. Each call is checked as your own; a refused or failed one raises galaxia.ToolError. A result is the " +
      "tool's text, parsed where it is JSON. To keep something for a later run, write it to your machine with " +
      "galaxia.machine.write. Give each galaxia.machine.run a description= for the user, a few words in the active " +
      "voice ('Run the tests'): Chat shows it as the command's line. A command run with background=True, or one " +
      "still running when its timeout passes, runs on and answers its id: give it waited_on=True if you need its " +
      "result (tests, a build), even if you end your turn meanwhile, False only if it is meant to keep running " +
      "after your work is done (a server, a watcher). You are told in your conversation when it ends, so don't poll " +
      "for it; galaxia.machine.output(id) reads what it printed. " +
      "galaxia.show(path) shows you an image (PNG, JPEG, GIF, WebP) on your machine: it " +
      "comes back with what the program printed. galaxia.say(text, type) is chat_say: the user sees its message in " +
      "Chat when the program ends, beside the program's calls -- don't repeat it yourself.",
  },
];
export const AG_TOOL_NAMES: readonly string[] = AG_TOOLS.map((t) => t.name);

/** chat_say's answer to a call given `args`: "Shown." -- the words are the agent's message as its call says them
 * (galaxia/agents/model/message_types.py's `said`), nothing the platform keeps; an AppError for an empty text or a
 * type not one of SAY_TYPES. */
export function say(args: Record<string, unknown>): string {
  const words = typeof args.text === "string" ? args.text : "";
  if (!words.trim()) throw new AppError(`${SAY}: \`text\`, your message to the user`);
  if (!SAY_TYPES.includes(String(args.type)))
    throw new AppError(`${SAY}: \`type\` is ${SAY_TYPES.join(" or ")}, not ${JSON.stringify(args.type ?? null)}`);
  return "Shown.";
}

/** What an agent is told after a long call's answer (`name`: actors_wait) where one tool call of it waited the most
 * one waits (`most` seconds) and an actor is not done yet. */
export function waitedMost(name: string, most: number): string {
  return `(One call of ${name} waits ${most} s at most. To wait longer for those not done, call ${name} again.)`;
}

/** What an agent is told of a call of a tool it isn't given now: one it was given when its session started, its app
 * uninstalled (or updated without it) since -- the agent's list of tools is only read again then. `apps`: those an
 * agent is told of (apps/' forAgents). */
export function gone(name: string, apps: readonly Manifest[]): string {
  const names = apps.map((m) => m.name);
  return (
    `${name}: no such tool now. Its app was uninstalled, or changed, after your session started; the apps ` +
    `installed now: ${names.join(", ") || "none"}.`
  );
}

/** What every agent is told of the apps (`apps`: apps/' forAgents): how they are used, every app installed and who may
 * use it, and the "group" apps' own words, each under its name -- for `head`, the gatherer's own agent, every app's.
 * `cli`: with how to reach them through `galaxia apps`, for a harness given no MCP server. With no app on yet, how they are
 * used and how Chat shows its replies alone. */
export function instructions(apps: readonly Manifest[], cli = false, head = false): string {
  const parts = [ABOUT + (cli ? " " + CLI + " " + PYTHON : " " + PROGRAMS) + (head ? " " + LEAD : ""), CHAT];
  // no app on yet (a new home's apps still connecting): what Chat shows all the same -- a harness reads it once
  if (!apps.length) return parts.join("\n\n");
  parts.push(
    "Installed:\n" +
      apps.map((m) => `- ${m.label} (${m.name}): ${m.description || m.label} -- used by ${WHO[m.access]}`).join("\n"),
  );
  for (const m of apps)
    if (m.access === GROUP || head) {
      const about = (told(m) || m.description).trim();
      parts.push(about ? `## ${m.label} (${m.name})\n${about}` : `## ${m.label} (${m.name})`);
    }
  return parts.join("\n\n");
}

/** apps_list's answer: every app an agent is told of (`apps`), who may use it, whether it has an agent of its own, its
 * tools. */
export function appsList(apps: readonly Manifest[]): string {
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

/** apps_help's answer: app `name`'s instructions and its tools, of those an agent is told of (`apps`); an AppError
 * naming them, none such. */
export function appsHelp(apps: readonly Manifest[], name: string): string {
  const m = apps.find((x) => x.name === name || x.label.toLowerCase() === name.toLowerCase());
  if (m === undefined)
    throw new AppError(`${name || "(none)"}: no such app installed (${apps.map((x) => x.name).join(", ") || "none"})`);
  const tools = m.tools.map((t) => ({
    name: toolName(m.name, t.name),
    description: t.description,
    arguments: t.input_schema,
  }));
  const about = (told(m) || m.description).trim();
  return (
    `# ${m.label} (${m.name})\nUsed by ${WHO[m.access]}.\n\n${about}\n\n## Tools\n` +
    JSON.stringify(tools, null, 1) +
    "\n\nEach also takes `instance`: which one, if you may use more than one. A tool you were not given by " +
    "name: apps_call with `app`, `tool` and `arguments`."
  );
}
