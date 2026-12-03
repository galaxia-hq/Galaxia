"""The tool gateway (DESIGN.md, "Apps: the platform"): the apps' tools for every agent, through one MCP server each --
/mcp/<actor>, given to every session at launch whose harness takes one (the agent layer's to say: Claude Code, codex)
-- and the same calls through `galaxia apps` in the agent's shell, for any harness (galaxia/cli/apps.py).

Who may use an app's instance is access.py's, asked at every call: the agents in the instance's task, or every agent
of its group (an app whose manifest says `access = "group"`), or the group's coordinator agent. What an agent is given
by name when it starts is only what it may use then.

    on(gatherer)                 the apps on for a gatherer: every app installed (found), in every group alike
    offered(gatherer, channels)  those whose tools an agent is given by name when it starts: each "group" app, and each
                                 "task" app it may use an instance of then (every one, for a coordinator agent)
    tools(gatherer, channels)    the tools for the apps themselves (AG_TOOLS: apps_list, apps_help, apps_mine,
                                 apps_call, platform_ls), and the offered apps' own, as MCP lists them: `<app>_<tool>`,
                                 each with the host's `instance` argument
    instructions(gatherer, ...)  what every agent is told of the apps: the MCP server's `instructions` (Claude Code adds
                                 them to its system prompt), and `galaxia apps`'s list -- every app installed, and who may
                                 use it; the "group" apps' own words. A "task" app's own words are the agent's own
                                 instructions (`contributions`), when it may use one as it starts
    call(actor, name, args)      a tool called by an actor: one of AG_TOOLS, else an app's, to the instance it may use
                                 (`resolve`) -- then as the host calls any (app_host.py's `call`, which asks access.py
                                 again)
    contributions(session)       what a session's agent is given for them at launch (the agent layer makes its
                                 harness's options of it): the MCP server -- and, for a harness that takes none
                                 (Antigravity), instructions naming `galaxia apps` instead; the "task" apps' instructions;
                                 and, for one asking `edit_guard`, the guard on its own edit tools (an EDIT hook
                                 asking /api/apps/guard, which the agent layer runs); nothing if no app is installed
    PROVIDER                     what the agent layer asks for them as it launches an agent
                                 (galaxia/agents/model/ports.py): `contributions`, and when the MCP server last
                                 listed its tools to the agent (mcp.py's `listed`), which its first message waits for

`HOST` (the AppHost), `ORIGIN` (where the platform serves) and `PLATFORM` (platform_ls's answer: coordination's
`tree`) are the server's, set as it starts."""

import json
import urllib.parse
from typing import Callable, Dict, List, Optional, Tuple

from galaxia.agents.model.agent import COORDINATOR
from galaxia.agents.model.ports import EDIT
from galaxia.agents.protocols.agent_api import Contributions, Hook, ToolServer
from galaxia_interface.manifest import INSTANCE_ARG, Manifest, split_tool_name, tool_name

from . import access, mcp
from .app_backend import AppError, Caller, Instance, ToolResult

NAME = "ag-apps"                # the MCP server's name: harnesses show its tools as mcp__ag-apps__<app>_<tool>
HOST = None                     # the server's AppHost (server.py)
ORIGIN = ""                     # where the platform serves (server.py)
PLATFORM: Optional[Callable[[str, str], str]] = None   # platform_ls's answer for an actor and a path (server.py)

ABOUT = ("The apps of this platform: each a panel the user may have open beside your conversation. What you do in one, "
         "the user sees there; what the user does there, you are told as a message from its stream. You may use an "
         "app's instance when it is in your task -- or, for an app every agent of your group shares, always -- and "
         "each call is checked when you make it. An app's tools are named <app>_<tool>; give `instance` when you may "
         "use more than one of its instances. For the apps themselves: apps_list (every app installed, and who may use "
         "it), apps_help (an app's instructions and tools), apps_mine (the instances you may use now, and why), "
         "apps_call (a tool of an app you may use but were not given by name: one put in your task after you started) "
         "and platform_ls (the platform's folders, tasks, actors and apps, walked like a directory). Your harness "
         "may show these tools, and the apps', with a prefix for this server (mcp__ag-apps__apps_list).")
CLI = ("Run them in your shell, where they reach the platform on this machine: `galaxia apps list`, `galaxia apps help <app>`, "
       "`galaxia apps mine`, `galaxia apps call <app>_<tool> '<JSON arguments>' [--instance ID]` and `galaxia tasks [path]`.")
PYTHON = ("From Python -- to loop over an app's tools, or keep what they return out of your context -- `import agapps` "
          "(on PYTHONPATH in your shell): `agapps.app(\"<app>\").<tool>(...)` calls <app>_<tool>, checked as any call "
          "is, and returns its text, or its JSON parsed; `help(agapps)` says the rest.")
LEAD = ("You coordinate this group: you may use every instance of its apps without being in their tasks. A call goes "
        "to the one you name with `instance`, when several are open (a refusal lists them), and, none open, to one "
        "opened for you. Install, uninstall or update an app only when the user asks you to.")
WHO = {access.TASK: "the agents in its task", access.GROUP: "every agent of the group"}


def endpoint(actor: str) -> str:
    """The id of an actor's MCP server for the apps, as mcp.py's `listed` keeps it."""
    return mcp.endpoint("apps", actor)


def actor_of(s: dict) -> str:
    """The id an actor is known by: the one it was started under (a codex session's, before its thread had one)."""
    return s.get("started_as") or s["session_id"]


def on(gatherer: str) -> List["Manifest"]:
    """The apps on for `gatherer`: every app installed (found), the same for every group -- there is no turning one off
    in a group (the installer's finding.py) -- but those the page shows itself (a system slot's: app_host's `offered`)
    and those that come with Galaxia and give agents nothing (no tool, no instructions: Settings), which agents are not
    told of."""
    if HOST is None:
        return []
    from application_layer.installer.finding import first_party
    return [h.manifest for _, h in sorted(HOST.offered().items())
            if not (first_party(h.manifest) and not h.manifest.tools and not h.manifest.instructions.strip())]


def gone(name: str) -> str:
    """What an agent is told of a call of a tool it isn't given now: one it was given when its session started, its
    app uninstalled (or updated without it) since -- the agent's list of tools is only read again then."""
    names = [m.name for m in on("")]                       # (the same in every group; not Galaxia's own: `on`)
    return (f"{name}: no such tool now. Its app was uninstalled, or changed, after your session started; the apps "
            f"installed now: {', '.join(names) or 'none'}.")


def channels_of(s: dict) -> Tuple[str, ...]:
    """The channels a session's agent is known by in its gatherer's tasks: its session's, and the one it was started
    under (a codex session's, before its thread had one)."""
    return access.channels_of(s)


def lead(s: dict) -> bool:
    """Whether the session `s` is its gatherer's own agent (AgentAPI's COORDINATOR role): given every app on, and may
    use every instance of its group (access.py)."""
    return s.get("role") == COORDINATOR


def _row(gatherer: str, channels: Tuple[str, ...]) -> dict:
    return {"gatherer": gatherer, "session_id": channels[0] if channels else "",
            "started_as": channels[1] if len(channels) > 1 else None}


def offered(gatherer: str, channels: Tuple[str, ...] = (), head: bool = False) -> List["Manifest"]:
    """The apps whose tools an agent of `gatherer` (any of `channels`) is given by name: each "group" app, and each
    "task" app it may use an instance of now (access.py). `head`, the gatherer's own agent (`lead`): every one on."""
    if head:
        return on(gatherer)
    mine = {i.app for i, _ in access.usable(_row(gatherer, channels))} if channels else set()
    return [m for m in on(gatherer) if m.access == access.GROUP or m.name in mine]


def task_apps(gatherer: str, channels: Tuple[str, ...] = ()) -> List["Manifest"]:
    """The "task" apps an agent may use an instance of now: their instructions its own, and their edit guard on it,
    when it starts (`contributions`)."""
    return [m for m in offered(gatherer, channels) if m.access == access.TASK]


# ---- the tools for the apps themselves

AG_TOOLS = (
    {"name": "apps_list", "inputSchema": {"type": "object", "properties": {}},
     "description": "Every app installed in this platform: what each is, who may use its instances (the agents in its "
                    "task, or every agent of the group), whether it can start with an agent of its own, and its tools' "
                    "names."},
    {"name": "apps_help", "inputSchema": {"type": "object", "required": ["app"], "properties": {
        "app": {"type": "string", "description": "The app's name, as apps_list gives it."}}},
     "description": "An app's instructions, and each of its tools with what it takes."},
    {"name": "apps_mine", "inputSchema": {"type": "object", "properties": {}},
     "description": "The app instances you may use now: each one's app, id, name and folder, why you may use it (your "
                    "task, your group), and who else is in that task."},
    {"name": "apps_call", "inputSchema": {"type": "object", "required": ["app", "tool"], "properties": {
        "app": {"type": "string", "description": "The app's name, as apps_list gives it."},
        "tool": {"type": "string", "description": "Its tool's name, as apps_help lists it."},
        "arguments": {"type": "object", "description": "The tool's arguments."},
        "instance": {"type": "string", "description": "Which instance, if you may use more than one (its id)."}}},
     "description": "Call a tool of an app you may use but were not given by name: one put in your task after you "
                    "started. The same check as any app tool's: you must be able to use the instance."},
    {"name": "platform_ls", "inputSchema": {"type": "object", "properties": {
        "path": {"type": "string", "description": "A folder's path (`Figures/Plots`), `task:<id>`, or `/` for your "
                                                  "group's top; none: where you are."}}},
     "description": "The platform's folders, tasks, actors and app instances, walked like a directory: what is in a "
                    "folder or a task, with each actor's status and each app instance's id. Read only."},
)
AG_TOOL_NAMES = tuple(t["name"] for t in AG_TOOLS)


def tools(gatherer: str, channels: Tuple[str, ...] = (), head: bool = False) -> List[dict]:
    """The tools for the apps themselves, and those of the apps an agent of `gatherer` is given (`offered`), as MCP
    lists them."""
    return [*(dict(t) for t in AG_TOOLS), *(t.mcp(m.name, m.label) for m in offered(gatherer, channels, head)
                                            for t in m.tools)]


def instructions(gatherer: str, cli: bool = False, channels: Tuple[str, ...] = (), head: bool = False) -> str:
    """What every agent is told of the apps (module doc): how they are used, every app installed and who may use it,
    and the "group" apps' own words, each under its name -- for `head`, the gatherer's own agent, every app's.
    `cli`: with how to reach them through `galaxia apps`, for a harness given no MCP server. "" with no app installed."""
    apps = on(gatherer)
    if not apps:
        return ""
    parts = [ABOUT + (" " + CLI if cli else "") + " " + PYTHON + (" " + LEAD if head else ""),
             "Installed:\n" + "\n".join(f"- {m.label} ({m.name}): {m.description or m.label} -- used by {WHO[m.access]}"
                                        for m in apps)]
    for m in apps:
        if m.access == access.GROUP or head:
            about = (m.told() or m.description).strip()
            parts.append(f"## {m.label} ({m.name})\n{about}" if about else f"## {m.label} ({m.name})")
    return "\n\n".join(parts)


def contributions(s: dict) -> Contributions:
    """What the session `s` (a row of sessions' table) is given for the apps at launch, which the agent layer makes its
    harness's options of (sessions.py's `contributed_args`): the apps' MCP server, at /mcp/<actor> -- what it is told
    instead, where its harness takes none: how to reach them through `galaxia apps`; as its instructions, the "task" apps'
    it may use one of now (a gatherer agent, which has instructions of its own, is not given them as its own); for one
    asking `edit_guard`, the guard on its harness's own edit tools: an EDIT hook whose url is /api/apps/guard
    (api/apps.py's `apps_guard`), which the agent layer runs as its harness takes one (galaxia/agents/execution/
    runtime/launch.py). Nothing when no app is installed. (What a harness takes of it -- none of it, for one the agent
    layer has no rules for -- is the agent layer's to say.)"""
    if HOST is None or not ORIGIN or not s.get("gatherer") or not on(s["gatherer"]):
        return Contributions()
    channels = channels_of(s)
    mine = [] if lead(s) else task_apps(s["gatherer"], channels)
    server = ToolServer(NAME, f"{ORIGIN}/mcp/{actor_of(s)}",
                        instead=instructions(s["gatherer"], cli=True, channels=channels, head=lead(s)))
    hooks = []
    if any(m.capabilities.edit_guard for m in mine):
        q = urllib.parse.urlencode({"gatherer": s["gatherer"], "channel": channels[0]})
        hooks.append(Hook(EDIT, f"{ORIGIN}/api/apps/guard?{q}"))
    return Contributions(tools=[server], hooks=hooks,
                         instructions="\n\n".join(m.told().strip() for m in mine if m.told().strip()))


class Provider:
    """The apps' contributions to every agent the platform starts, as the agent layer asks for them at its launch
    (galaxia/agents/model/ports.py's ContributionsProvider)."""

    def launch(self, s: dict) -> Contributions:
        return contributions(s)

    def listed(self, s: dict, server: ToolServer) -> Optional[float]:
        """When the apps' MCP server for the agent of `s` last listed its tools (mcp.py's `listed`)."""
        return mcp.listed(endpoint(actor_of(s))) if server.name == NAME else None

    def tell_through(self, tell) -> None:
        """Over the agent layer's socket, where the daemon answers `listed` itself
        (galaxia/agents/protocols/callbacks.py): each listing of an agent's apps' server told it as it happens, the
        server by the url `contributions` gave it."""
        prefix = endpoint("")

        def listed(at: str, when: float) -> None:
            if at.startswith(prefix) and ORIGIN:
                tell("listed", url=f"{ORIGIN}/mcp/{at[len(prefix):]}", at=when)
        mcp.ON_LISTED = listed


PROVIDER = Provider()


def row_of(rows: List[dict], actor: str) -> dict:
    """The session an actor's id names (its own, or the one it was started under), else AppError."""
    row = next((r for r in rows if actor and actor in (r["session_id"], r.get("started_as"))), None)
    if row is None:
        raise AppError(f"{actor or '(none)'}: not an actor this platform runs", 404)
    return row


def _instance_line(i: Instance, why: Optional[str] = None) -> str:
    where = f" in {i.folder}" if i.folder else ""
    return f"{access.shown(i)}{where}" + (f": {why}" if why else "")


def resolve(row: dict, name: str, args: dict) -> Tuple[str, str, Instance, dict]:
    """(app, tool, instance, the tool's own arguments) of a call by the actor of `row` (access.py's, asked now):

    - the app one installed, the tool one of its;
    - the instance the one it names (`instance`), if it may use it;
    - else the one it may use, if one; several: refused, each named;
    - none: a "group" app's (or, for the coordinator agent, any app's) opened for its group and folder, as the app's
      `instances` says; a "task" app's refused, saying which tasks hold one and how one comes to be in its task.

    A "group" app's instance is every agent's of the group, so for one (but the coordinator agent's) it is the one it
    may use through its task, if one; else the one for its group and folder (`_group_s`) -- never refused for
    several."""
    gatherer = row["gatherer"]
    head = lead(row)
    apps = {m.name: m for m in on(gatherer)}
    split = split_tool_name(name, apps)
    if split is None or apps[split[0]].tool(split[1]) is None:
        raise AppError(f"{name}: no such tool of the apps installed ({', '.join(sorted(apps)) or 'none'})", 404)
    app, tool = split
    m = apps[app]
    args = dict(args or {})
    named = args.pop(INSTANCE_ARG, None)
    mine = access.usable(row, app)
    if named:
        inst = next((i for i, _ in mine if i.id == named), None)
        if inst is None:
            raise AppError(_not_yours(row, m, str(named), mine), 403)
        return app, tool, inst, args
    through = [i for i, w in mine if w not in (access.GROUP_WHY,)]
    if m.access == access.GROUP and not head:
        return app, tool, through[0] if len(through) == 1 else _group_s(row, m, mine), args
    if len(mine) == 1:
        return app, tool, mine[0][0], args
    if mine:
        raise AppError(f"{len(mine)} of {m.label} you may use: say which with `instance` ("
                       + "; ".join(_instance_line(i) for i, _ in mine) + ")")
    if head:
        return app, tool, HOST.open(app, gatherer, row.get("cwd") or None, {}, by=row["session_id"]), args
    raise AppError(_none_yours(gatherer, m), 403)


def _group_s(row: dict, m, mine: List[tuple]) -> Instance:
    """A "group" app's instance for the actor of `row`, which may use none through its task (`resolve`): the one the
    app's `instances` finds for its group and folder (the host's `open`: the group's one, or its folder's or its
    checkout's), opened if there is none -- and, for an app with any number, the one open at its folder and in no task
    (access.py's `reusable`, as the page's `reuse` finds one), else the group's one if exactly one is open (`mine`: the
    instances it may use, every one of the group's), before a new one is opened there."""
    gatherer, folder = row["gatherer"], row.get("cwd") or None
    if m.instances == "many":
        kept = access.reusable(HOST, gatherer, m.name, folder) or (mine[0][0] if len(mine) == 1 else None)
        if kept is not None:
            return kept
    return HOST.open(m.name, gatherer, folder, {}, by=row["session_id"])


def _none_yours(gatherer: str, m) -> str:
    from . import app_policy                                    # (it reads the home's config: here when needed)
    held = access.holders(gatherer, m.name)
    joins = app_policy.of(m) == "join"
    how = ("One is yours to use once it is in your task: the user puts one in it from the platform (\"+\" on your "
           "row, or dragging it onto your row). " if joins else
           "The user has set it not to be put in an actor's task, so none can be yours unless they change that on "
           "the platform's Apps page. ")
    return (f"{m.label}: you may use none of its instances. " + how
            + (f"Open in your group: {'; '.join(held)}." if held else "None is open in your group."))


def _not_yours(row: dict, m, named: str, mine: List[tuple]) -> str:
    there = next((i for i in HOST.instances_of(row["gatherer"], m.name) if i.id == named), None) if HOST else None
    if there is None:
        return (f"{named}: no {m.label} of your group has that id. Yours: "
                + ("; ".join(_instance_line(i, w) for i, w in mine) or "none") + ".")
    return (f"{named}: you may not use {access.shown(there)}: it is not in your task. Yours: "
            + ("; ".join(_instance_line(i, w) for i, w in mine) or "none")
            + ". The user can put it in your task from the platform.")


def call(rows: List[dict], actor: str, name: str, args: dict) -> dict:
    """A tool called by an actor (its id): MCP's result, {content, isError} -- a refusal one too, for the agent to
    read."""
    try:
        row = row_of(rows, actor)
        if name in AG_TOOL_NAMES:
            return _ag_tool(row, name, dict(args or {}))
        app, tool, inst, own = resolve(row, name, args)
    except AppError as exc:
        return ToolResult.error(str(exc)).to_dict()
    return _call(row, app, tool, inst, own)


def _call(row: dict, app: str, tool: str, inst: Instance, own: dict) -> dict:
    caller = Caller(channel=row["session_id"], gatherer=row["gatherer"], harness=row.get("harness"),
                    folder=row.get("cwd") or None)
    return HOST.call(app, inst, tool, own, caller, reaches_all=lead(row)).to_dict()


def _text(text: str) -> dict:
    return ToolResult.text(text).to_dict()


def _ag_tool(row: dict, name: str, args: dict) -> dict:
    """One of AG_TOOLS, for the actor of `row`."""
    g = row["gatherer"]
    if name == "apps_list":
        return _text(apps_list(g))
    if name == "apps_help":
        return _text(apps_help(g, str(args.get("app") or "")))
    if name == "apps_mine":
        return _text(apps_mine(row))
    if name == "platform_ls":
        if PLATFORM is None:
            raise AppError("platform_ls: the platform has no view of its lists here")
        return _text(PLATFORM(actor_of(row), str(args.get("path") or "")))
    app, tool = str(args.get("app") or "").strip(), str(args.get("tool") or "").strip()
    if not app or not tool:
        raise AppError("apps_call: `app` and `tool` (apps_help lists an app's tools)")
    if not tool.startswith(app + "_"):
        tool = tool_name(app, tool)
    given = args.get("arguments") if isinstance(args.get("arguments"), dict) else {}
    given = {**{k: v for k, v in args.items() if k not in ("app", "tool", "arguments", "instance")}, **given}
    if args.get("instance"):
        given = {**given, INSTANCE_ARG: str(args["instance"])}
    a, t, inst, own = resolve(row, tool, given)
    return _call(row, a, t, inst, own)


def apps_list(gatherer: str) -> str:
    apps = on(gatherer)
    if not apps:
        return "No app is installed."
    lines = []
    for m in apps:
        tools = ", ".join(tool_name(m.name, t.name) for t in m.tools) or "none"
        lines.append(f"- {m.label} ({m.name}): {m.description or m.label}. Used by {WHO[m.access]}. "
                     + ("It can start with an agent of its own. " if m.agent.offered else "")
                     + f"Tools: {tools}.")
    return "Apps installed:\n" + "\n".join(lines) + "\n\napps_help <app> gives one's instructions and its tools."


def apps_help(gatherer: str, name: str) -> str:
    m = next((x for x in on(gatherer) if x.name == name or x.label.lower() == name.lower()), None)
    if m is None:
        raise AppError(f"{name or '(none)'}: no such app installed ({', '.join(x.name for x in on(gatherer)) or 'none'})")
    tools = [{"name": tool_name(m.name, t.name), "description": t.description, "arguments": t.input_schema}
             for t in m.tools]
    about = (m.told() or m.description).strip()
    return (f"# {m.label} ({m.name})\nUsed by {WHO[m.access]}.\n\n{about}\n\n## Tools\n"
            + json.dumps(tools, indent=1, ensure_ascii=False)
            + "\n\nEach also takes `instance`: which one, if you may use more than one. A tool you were not given by "
              "name: apps_call with `app`, `tool` and `arguments`.")


def apps_mine(row: dict) -> str:
    mine = access.usable(row)
    if lead(row):
        head = "You coordinate this group: you may use every instance of its apps."
    else:
        head = ("The instances you may use now. Every agent of your group may also use the group's apps ("
                + (", ".join(m.label for m in on(row["gatherer"]) if m.access == access.GROUP) or "none")
                + "): one is opened for you on first use.")
    if not mine:
        return head + "\nNone is open for you now."
    from . import tasks
    known = tasks.of(row["gatherer"])
    lines = []
    for i, w in mine:
        tid = known["tasked"].get(tasks.app_item(i.id))
        others = [c for c, t in known["tasked"].items() if t == tid and tasks.app_of(c) is None
                  and c not in channels_of(row)] if tid is not None else []
        lines.append(f"- {_instance_line(i, w)}" + (f" (with actors {', '.join(others)})" if others else ""))
    return head + "\n" + "\n".join(lines)


def listed(rows: List[dict], actor: str) -> dict:
    """What `galaxia apps` shows an actor: its gatherer's apps it is given, each with its tools and instructions, the
    instances of each it may use now (`usable`) -- and every app installed, as apps_list says it (`installed`)."""
    row = row_of(rows, actor)
    head = lead(row)
    mine: dict = {}
    for i, w in access.usable(row):
        mine.setdefault(i.app, []).append({"id": i.id, "name": i.name, "title": i.title, "folder": i.folder, "why": w})
    channels = channels_of(row)
    return {"gatherer": row["gatherer"],
            "instructions": instructions(row["gatherer"], cli=True, channels=channels, head=head),
            "installed": apps_list(row["gatherer"]),
            "apps": [{"name": m.name, "label": m.label, "access": m.access, "tools": [t.mcp(m.name) for t in m.tools],
                      "usable": mine.get(m.name, [])}
                     for m in offered(row["gatherer"], channels, head)]}
