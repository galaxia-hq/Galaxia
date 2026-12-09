"""`galaxia actors`: the other actors of this session's group, and the coordinator agents over them -- asked of the
agent service that runs them (the home's: GALAXIA_HOME's, else ~/.galaxia), as this actor (DESIGN.md, "One API, two
kinds of caller"); what the platform's list keeps -- its folders, the actors saved -- asked of the galaxia app's tools
(actors_<op>: DESIGN.md, step 37.2) through the platform (GALAXIA_PLATFORM's), as `galaxia apps call` calls them.

    galaxia actors [--all]                   the actors of the group that are not closed (--all: every one): each one's
                                        id, name, status, harness, directory, what it was last asked and its recap; and
                                        the coordinator agents over this one, the nearest first (a coordinator agent's:
                                        the actors under its folder)
    galaxia actors coordinators              the coordinator agents over this actor, the nearest first (a coordinator
                                        agent's: and those over folders inside its own)
    galaxia actors show <actor>              one actor: that, what it said last, the files its latest turn changed
    galaxia actors who <file>                which actors changed the file in the last day, the latest first (one of another
                                        group by its id and group alone)
    galaxia actors send <actor> <message>    a message to the actor (- for the message: read from stdin), which it gets in
                                        its conversation now -- as a new turn, or in the one it is running -- saying who
                                        it is from. `coordinator`: the coordinator agent of the nearest folder that holds
                                        this actor and those given --with <actor> (any group's); none: nothing sent
    galaxia actors new [--like A] [--cwd D] [--harness H] [--model M] [--name N] [--folder F] [--group G] [--<app>]
                       [--subagent [--stay]] <message>
                                        a new actor in the group, started with the message: in D, on H and M, as given,
                                        else as actor A has them, else as this one; in the platform's list, in folder F
                                        (a path, made if new). --<app> (or --app <app>): the agent of a new instance of
                                        an app that starts one of its own, working with the user in that app, in the
                                        platform, on D. --subagent: a subagent of this actor's, for an independent part
                                        of its task -- where it goes, the platform's to say; made the lead of its
                                        folder, this actor is told so. It is closed once it has answered; --stay: open
                                        after its answer, for follow-ups, until this actor closes it once done with it
                                        (unless the user touched it: `show` says so; then the user's to close)
    galaxia actors apps                      the apps that start an agent of their own (`new --<app>`): each one's name and
                                        what it is
    galaxia actors when <actor> [--note T]   an update in this actor's conversation once the actor is done (with T, said back)
    galaxia actors watches | unwatch <n>     what this actor asked to be told and has not been; one of them dropped
    galaxia actors wait <actor>... [--timeout N]
                                        until each actor is done (as `when` tells it), or N seconds (600): each one's
                                        status and its whole final reply
    galaxia actors close [<actor>]           this actor closed once its turn is over (a subagent need not: it is closed once
                                        it has answered, unless started with --stay); or an actor it started -- one
                                        started with --stay once done with it, unless the user touched it -- or, a
                                        coordinator agent's, one in its scope -- now
    galaxia actors save <actor> [--folder F | --no-folder]
                                        the actor saved for later, as the bookmark in the platform's list saves one;
                                        put in folder F too (made if new), or at the top (--no-folder)
    galaxia actors unsave <actor>            no longer saved (it stays in its folder)
    galaxia actors folders                   the platform's list as one tree: the folders holding actors this one
                                        reaches (every folder, for a coordinator agent over everything or over a
                                        folder), those actors in each (each with its group), and those at the top
    galaxia actors folder new <F> | rename <F> <name> | move <F> <G|top> [--group <grp>] | split <F> | delete <F>
                                        a folder made (empty), renamed, put in folder G (or at the top), or deleted
                                        (what was in it moved up into the folder it was in); --group: everything in it
                                        then put in that group, the folder's group setting that group; split: a new
                                        group named after it, the same -- these two only when the user asks
    galaxia actors move <actor>... <F|top> [--group <group>]
                                        actors, of any groups, put in folder F (made if new), or at the top; --group:
                                        each then put in that group too, staying where it is filed (only when the user
                                        asks)
    galaxia actors alone <actor>             the actor taken out of every group, staying where it is filed (only when
                                        the user asks)

A folder is named by its path: its name after those of the folders it is in, joined by "/" (`Harnesses/Codex`), from
the list's top -- a coordinator agent's over a folder, from its folder down; `top` is the top (its folder). A group is
no folder: folders only organise the platform's list, and an actor shares its group's context whatever folder it is
in.
`galaxia groups set <F> <group> --move` puts everything in a folder in one group.

An actor is named by its id (or its first characters), its name, or `coordinator` for the nearest coordinator agent
over this one. Who asks is the
agent the command's session was started as (GALAXIA_AGENT, which the platform sets in every session it starts: the id
every part of Galaxia knows the agent by), else that session as its harness says (CLAUDE_CODE_SESSION_ID,
CODEX_THREAD_ID: a harness the platform did not start -- a codex thread's id is not the agent's), else `--as <id>`: the
agent service answers it as that agent (its hello's
`agent:<id>`), and only with the agents it reaches -- where the run it asks from carries that agent's run token
(GALAXIA_RUN_TOKEN, which the agent service gives each run it launches: its hello's `token`, and a bearer header on the
platform's ops; step 32.2b), else not as one whose run was given one. Its socket is the home's (run/galaxia.sock: core's home.py
`agents_socket`). The platform is GALAXIA_PLATFORM's (which it sets too), else the platform serving the home
names itself there (<home>/platform.json: galaxia/agents/context/platform.py). `--json` prints its answer as JSON."""

import argparse
import errno
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from typing import List, Optional

from galaxia.agents.execution import harnesses
from . import config

ACTOR_VARS = ("GALAXIA_AGENT", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")   # the asker's id: the platform's, else its harness's
PLATFORM_VAR = "GALAXIA_PLATFORM"
RUN_TOKEN_VAR = "GALAXIA_RUN_TOKEN"       # its run's token (galaxia/utils/run_token.py's VAR): what shows who asks
NO_PLATFORM = "no platform serves this home ({home}: none named in its platform.json)"
TIMEOUT = 120               # a message may open the actor's terminal first
#: Asked of the galaxia app's tools actors_<op>: the list's own -- what it keeps (its folders, the actors saved) -- and
#: (37.3b) the watches, which the app keeps; every other op the agent layer's, asked of the agent service (as the app
#: makes them for an agent: the same rules, the same answer)
PLATFORM_OPS = ("save", "unsave", "folders", "folder", "move", "alone", "when", "watches", "unwatch")
CONNECT_WAIT = 5.0          # how long the agent service's socket is tried (one restarting: it answers again in seconds)
WAIT_SECONDS = 600          # how long `wait` waits at most, by default
WAIT_MORE = 60              # how much longer than that its call waits for the answer
#: A connection refused by the sandbox the command runs in, not by the platform -- macOS's seatbelt and Linux's seccomp,
#: as Codex runs its commands: no network, even to this machine.
SANDBOXED = (errno.EPERM, errno.EACCES)


class ActorsError(Exception):
    pass


def actor_id(env=None, given: Optional[str] = None) -> Optional[str]:
    env = os.environ if env is None else env
    return given or next((env[v] for v in ACTOR_VARS if env.get(v)), None)


def run_token(env=None) -> Optional[str]:
    """The run token of the agent run this command runs in (RUN_TOKEN_VAR), None where it has none."""
    env = os.environ if env is None else env
    return env.get(RUN_TOKEN_VAR) or None


def platform_url(env=None) -> Optional[str]:
    """GALAXIA_PLATFORM's address, else the one the platform serving the home names there (config.py's `platform_file`:
    ag_harness/platform.py's file, read here as the command imports nothing of the harness's side)."""
    env = os.environ if env is None else env
    if env.get(PLATFORM_VAR):
        return env[PLATFORM_VAR].rstrip("/")
    try:
        with open(config.platform_file(), encoding="utf-8") as fh:
            return str(json.load(fh)["url"]).rstrip("/")
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ask(url: str, op: str, body: dict, api: str = "actors") -> dict:
    """The platform's answer to `op` (of /api/<api>/: `galaxia actors`'s, or `galaxia apps`'s), its run's token (`run_token`)
    carried as a bearer header; ActorsError with its error's text."""
    from galaxia.utils import run_token as tokens
    token = run_token()
    req = urllib.request.Request(f"{url}/api/{api}/{op}", data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json",
                                          **({tokens.HEADER: tokens.bearer(token)} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            raise ActorsError(json.loads(exc.read()).get("error") or f"the platform answered {exc.code}") from None
        except ValueError:
            raise ActorsError(f"the platform answered {exc.code}") from None
    except (urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        if getattr(reason, "errno", None) in SANDBOXED:
            raise ActorsError(f"a sandbox keeps this command from reaching the platform at {url} ({reason}): run the "
                              "same command again outside the sandbox -- in Codex, with sandbox_permissions "
                              '"require_escalated" -- as it only talks to the platform on this machine') from None
        raise ActorsError(f"no platform answers at {url} ({reason}): actors reach one another "
                          f"through the platform that runs them") from None


def _sandboxed(path: str) -> bool:
    """Whether the socket `path` is kept from this process by the sandbox it runs in (SANDBOXED), not by no one
    listening."""
    import socket
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(path)
    except OSError as exc:
        return exc.errno in SANDBOXED
    finally:
        sock.close()
    return False


def agent_layer(home: str, me: str, op: str, opts: argparse.Namespace, flagged: Optional[str]) -> dict:
    """The agent service's answer to `op` (every op but PLATFORM_OPS), asked as the actor `me` -- AgentAPI's call of
    that op (galaxia/agents/protocols/agent_api.py's Client). ActorsError in the words of its refusal."""
    from galaxia.core import home as homes
    from galaxia.agents.protocols import agent_api
    from galaxia.utils import rpc
    path = homes.agents_reached(home)           # (32.3c2: on a client, its server's, carried over the link)

    token = run_token()                          # its run's: the agent service answers it as `me` by it (step 32.2b)

    def connected(wait: float) -> "rpc.Client":
        return rpc.Client(path, interface=agent_api.INTERFACE, version=agent_api.VERSION, caller=f"agent:{me}",
                          hello={"token": token} if token else None, timeout=TIMEOUT, connect_wait=wait,
                          reconnect=False, name="galaxia-actors")
    try:
        try:
            link = connected(0.0)
        except rpc.Lost:                         # none answers: a sandbox's (said at once), or one restarting (waited for)
            if _sandboxed(path):
                raise
            link = connected(CONNECT_WAIT)
    except rpc.Mismatch as exc:
        raise ActorsError(exc.message) from None
    except rpc.Refused as exc:                   # its hello refused: said as the agent service says why (not "none
        raise ActorsError(exc.message) from None  # answers") -- a run token that does not show it is who it says
    except rpc.Error as exc:
        if _sandboxed(path):
            raise ActorsError(f"a sandbox keeps this command from reaching the agent service at {path} ({exc.message}):"
                              " run the same command again outside the sandbox -- in Codex, with sandbox_permissions "
                              '"require_escalated" -- as it only talks to the agent service on this machine') from None
        raise ActorsError(f"no agent service answers for this home ({home}: {exc.message}): actors reach one another "
                          f"through the agent service that runs them") from None
    client = agent_api.Client(link)
    try:
        if op == "list":
            return dict(client.actors_list(all=bool(opts.all)))
        if op == "coordinators":
            return dict(client.actors_coordinators())
        if op == "show":
            return dict(client.actors_show(opts.actor))
        if op == "who":
            return dict(client.actors_who(os.path.abspath(os.path.expanduser(opts.file))))
        if op == "send":
            return dict(client.actors_send(opts.actor, _words(opts.message), with_actors=list(opts.with_)))
        if op == "new":
            if opts.app and flagged and opts.app != flagged:
                raise ActorsError(f"an actor is one app's at most: --{flagged} or --app {opts.app}, not both")
            given = {k: getattr(opts, k) for k in ("like", "cwd", "harness", "model", "name", "group")
                     if getattr(opts, k)}
            if given.get("cwd"):
                given["cwd"] = os.path.abspath(os.path.expanduser(given["cwd"]))
            return dict(client.actors_new(_words(opts.message), place=opts.folder or None,
                                          app=opts.app or flagged or None, subagent=bool(opts.subagent),
                                          stay=bool(opts.subagent and opts.stay), **given))
        if op == "wait":                          # (its call waits as long as the wait, and then some)
            return dict(client.actors_wait(list(opts.actors), seconds=opts.timeout,
                                           timeout=max(opts.timeout, 0) + WAIT_MORE))
        if op == "close":
            return dict(client.actors_close(opts.actor))
        if op == "apps":
            return dict(client.actors_apps())
        raise ActorsError(f"no `galaxia actors {op}`")
    except rpc.Error as exc:
        raise ActorsError(exc.message) from None
    finally:
        link.close()


def _body(op: str, me: str, opts: argparse.Namespace, flagged: Optional[str]) -> dict:
    """`op`'s arguments: {actor, ...} -- the list's folders' ops (PLATFORM_OPS), the galaxia app's tools actors_<op>."""
    body: dict = {"actor": me}
    if op in ("save", "unsave", "alone"):
        body["ref"] = opts.actor
    if op == "save":
        if opts.folder is not None:
            body["folder"] = opts.folder
        if opts.unfiled:
            body["unfiled"] = True
    if op == "folder":
        body.update({"do": opts.do, "name": opts.name, **({"to": opts.to} if opts.do in ("rename", "move") else {}),
                     **({"group": opts.group} if getattr(opts, "group", None) else {})})
    if op == "when":
        body.update({"ref": opts.actor, "note": opts.note or ""})
    if op == "unwatch":
        body["watch"] = opts.watch
    if op == "move":
        if len(opts.actors) < 2:
            raise ActorsError("move which actors where? `galaxia actors move <actor>... <folder|top>`")
        body.update({"refs": opts.actors[:-1], "folder": opts.actors[-1], **({"group": opts.group} if opts.group else {})})
    return body


def _platform(op: str, me: str, opts: argparse.Namespace, flagged: Optional[str]) -> dict:
    """`op`'s answer: the galaxia app's tool actors_<op> (DESIGN.md, step 37.2), called as the actor `me` through the
    platform (POST /api/apps/agent/call, as `galaxia apps call` calls one), its JSON read back."""
    url = platform_url()
    if not url:
        raise ActorsError(NO_PLATFORM.format(home=config.home()) + ": actors reach one another through the "
                          "platform that runs them")
    body = _body(op, me, opts, flagged)
    body.pop("actor", None)
    got = ask(url, "agent/call", {"actor": me, "tool": f"actors_{op}", "args": body}, api="apps")
    said = "".join(str(c.get("text") or "") for c in got.get("content") or [] if isinstance(c, dict))
    if got.get("isError"):
        raise ActorsError(said or f"actors_{op}: the platform answered nothing")
    try:
        answer = json.loads(said)
    except ValueError:
        raise ActorsError(f"actors_{op}: not the JSON it answers ({said[:200]!r})") from None
    return answer if isinstance(answer, dict) else {}


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="galaxia actors", description="The other actors of this session's group, and the "
                                 "coordinator agent that coordinates them.")
    ap.add_argument("--as", dest="who", help="ask as this actor (its id), not the session the command runs in")
    ap.add_argument("--json", action="store_true", help="print the answer as JSON")
    ap.add_argument("--all", action="store_true", help="with no command (a list): closed actors too")
    sub = ap.add_subparsers(dest="op")
    ls = sub.add_parser("list", help="the actors of the group that are not closed")
    ls.add_argument("--all", action="store_true", help="closed ones too")
    sub.add_parser("show", help="one actor: what it was asked, said last, and changed").add_argument("actor")
    sub.add_parser("who", help="which actors changed a file in the last day").add_argument("file")
    send = sub.add_parser("send", help="a message to an actor (`coordinator`: the coordinator agent over you, and the "
                                       "actors given --with)")
    send.add_argument("actor")
    send.add_argument("--with", dest="with_", action="append", default=[], metavar="ACTOR",
                      help="with `coordinator`: another actor in the conflict (its id, of any group); the message goes "
                           "to the coordinator agent of the nearest folder that holds you all")
    send.add_argument("message", nargs="+", help="its words (- reads them from stdin)")
    sub.add_parser("coordinators", help="the coordinator agents over you, the nearest first")
    sub.add_parser("apps", help="the apps that start an agent of their own: `new --<app>` starts one")
    new = sub.add_parser("new", help="a new actor in the group, started with a message")
    new.add_argument("--like", help="in the directory, harness and model of this actor")
    new.add_argument("--cwd", help="the directory it works in")
    new.add_argument("--harness", choices=harnesses.runnable(), help="the harness it runs on (default: the --like actor's, else yours)")
    new.add_argument("--model")
    new.add_argument("--name", help="its name in the platform")
    new.add_argument("--folder", help="in this folder of the platform's list (a path, made if new)")
    new.add_argument("--group", help="a coordinator agent's over several groups: the group it starts in")
    new.add_argument("--app", metavar="APP",
                     help="the agent of a new instance of this app, which starts one of its own: it works with the "
                          "user in the app, in the platform, on the directory (`galaxia actors apps` lists such apps; "
                          "--<app> is the same)")
    new.add_argument("--subagent", action="store_true",
                     help="a subagent of yours, for an independent part of your task (several at once: parallel "
                          "work); it is closed once it has answered, unless --stay")
    new.add_argument("--stay", action="store_true",
                     help="with --subagent: it stays open once it has answered, for your follow-ups, until you close "
                          "it (`galaxia actors close <id>`) once done with it -- unless the user touched it "
                          "(`galaxia actors show <id>` says so): then it is the user's to close")
    new.add_argument("message", nargs="+", help="its first message (- reads it from stdin)")
    when = sub.add_parser("when", help="an update in your conversation once an actor is done")
    when.add_argument("actor")
    when.add_argument("--note", default="", help="what to do then: said back in the message")
    sub.add_parser("watches", help="what you asked to be told, and have not been yet")
    sub.add_parser("unwatch", help="drop one of them").add_argument("watch", type=int)
    wait = sub.add_parser("wait", help="until each actor is done: each one's status and whole final reply")
    wait.add_argument("actors", nargs="+")
    wait.add_argument("--timeout", type=float, default=WAIT_SECONDS, metavar="N",
                      help=f"wait N seconds at most (default {WAIT_SECONDS}); those not done are said as they are")
    sub.add_parser("close", help="you closed once your turn is over; or an actor you started, now").add_argument(
        "actor", nargs="?", help="an actor you started (or, a coordinator agent, one in your scope); none: you")
    save = sub.add_parser("save", help="an actor saved for later, put in a folder too if given")
    save.add_argument("actor")
    where = save.add_mutually_exclusive_group()
    where.add_argument("--folder", help="put in this folder (a path, made if new)")
    where.add_argument("--no-folder", dest="unfiled", action="store_true",
                       help="put at the top (a coordinator agent's over a folder: its folder's), in no folder")
    sub.add_parser("unsave", help="an actor no longer saved for later").add_argument("actor")
    sub.add_parser("folders", help="the list's folders holding actors you reach, and what is in each")
    move = sub.add_parser("move", help="actors, of any groups, put in a folder (made if new), or at the top")
    move.add_argument("actors", nargs="+", help="the actors, then the folder's path (or `top`)")
    move.add_argument("--group", help="each then put in this group too, staying where it is filed: it shares with its "
                                      "actors then, with its task; only when the user asks")
    sub.add_parser("alone", help="an actor taken out of every group: it works on its own, sharing context with no one, "
                                 "staying where it is filed; only when the user asks").add_argument("actor")
    folder = sub.add_parser("folder", help="a folder made, renamed, moved, given a group of its own, or deleted")
    do = folder.add_subparsers(dest="do", required=True)
    do.add_parser("new", help="a new folder, empty").add_argument("name")
    rename = do.add_parser("rename", help="a folder renamed, what is in it still in it")
    rename.add_argument("name", help="its path")
    rename.add_argument("to", help="its new name")
    moved = do.add_parser("move", help="a folder, and all in it, put in another folder (or at the top)")
    moved.add_argument("name", help="its path")
    moved.add_argument("to", help="the other folder's path, or `top`")
    moved.add_argument("--group", help="then everything in it put in this group (its group setting too), each staying "
                                       "where it is filed; only when the user asks")
    do.add_parser("split", help="a folder given a group of its own, named after it: everything in it put there, its "
                                "group setting; it stays a folder; only when the user asks").add_argument("name")
    do.add_parser("delete", help="a folder deleted: what was in it moves up into the folder it was in").add_argument("name")
    return ap


def _words(parts: List[str]) -> str:
    return sys.stdin.read() if parts == ["-"] else " ".join(parts)


def app_flag(argv: List[str]) -> tuple:
    """`galaxia actors new`'s --<app> (an app that starts an agent of its own, by its name: which apps do, the platform
    knows, so any name is passed on and it says if none is one) taken out of `argv` -> (the rest, the app's name or
    None). An app's name: lower case letters, digits and _."""
    valued = {"--like", "--cwd", "--harness", "--model", "--name", "--folder", "--group", "--app", "--as"}
    known = valued | {"--json", "--all", "--help", "-h", "--subagent", "--stay"}
    at, i = None, 0
    while i < len(argv):                                   # the command: the first word not an option's
        if argv[i] in valued:
            i += 2
            continue
        if not argv[i].startswith("-"):
            at = i if argv[i] == "new" else None
            break
        i += 1
    if at is None:
        return argv, None
    rest, app, value = list(argv[:at + 1]), None, False
    for arg in argv[at + 1:]:
        if not value and app is None and arg.startswith("--") and arg not in known and \
                re.fullmatch(r"[a-z][a-z0-9_]*", arg[2:]):
            app = arg[2:]
            continue
        value = arg in valued and not value
        rest.append(arg)
    return rest, app


def main(argv: List[str]) -> int:
    argv, flagged = app_flag(list(argv))
    opts = parser().parse_args(argv)
    op = opts.op or "list"
    try:
        me = actor_id(given=opts.who)
        if not me:
            raise ActorsError("which actor asks? Run it in an actor's shell, where its harness says which session it is "
                              "(or give --as <id>)")
        if op in PLATFORM_OPS:
            got = _platform(op, me, opts, flagged)
        else:
            got = agent_layer(config.home(), me, op, opts, flagged)
    except ActorsError as exc:
        print(f"galaxia actors: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(got, indent=2) if opts.json else shown(op, got))
    return 0


# ---- what each answer prints

def _short(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path == home or path.startswith(home + "/") else path


def _place(cwd: Optional[str]) -> str:
    return " in " + _short(cwd) if cwd else ""


def _over(a: dict) -> str:
    """A coordinator agent as a line names it: "the coordinator agent over ..." its node."""
    over = a.get("over")
    return "the coordinator agent" + ("" if not over else " over everything" if over == "everything" else f' over "{over}"')


def _who(a: dict) -> str:
    """An actor in a line: its id, its name, whether it is a coordinator agent or the asker, its status, harness, place."""
    app = a.get("app") if isinstance(a.get("app"), dict) else None
    marks = [m for m in (_over(a) if a.get("gatherer_agent") else None,
                         f"{app.get('label') or app.get('name')}'s agent" if app else None,
                         "saved" if a.get("saved") else None, 'in "%s"' % a["folder"] if a.get("folder") else None,
                         "touched by the user" if a.get("touched") else None,
                         "of the group %s" % a["group"] if a.get("group") and a.get("show_group") else None,
                         "you" if a.get("you") else None) if m]
    name = ' "%s"' % a["name"] if a.get("name") else ""
    what = ", ".join(x for x in (a.get("status"), a.get("harness")) if x)
    return str(a.get("id")) + name + (" (%s)" % ", ".join(marks) if marks else "") + (" -- " + what if what else "") \
        + ("," if what and a.get("cwd") else "") + _place(a.get("cwd"))


def _ago(at) -> str:
    if not at:
        return ""
    s = max(0, int(time.time() - at))
    return f"{s}s ago" if s < 90 else f"{s // 60} min ago" if s < 5400 else f"{s // 3600} h ago"


def _quoted(label: Optional[str]) -> str:
    return "everything" if label == "everything" else f'"{label}"'


def _over_line(over: List[dict], node: Optional[str]) -> str:
    """The coordinator agents over the asker, as a list's first line."""
    if not over:
        return ("No coordinator agent is over your folder." if node else
                "No coordinator agent is over you: the user can start one over any folder of the list.")
    return "Coordinator agents over " + ("your folder" if node else "you") + ", the nearest first: " + ", ".join(
        f"{_quoted(a.get('over'))} ({a['id']})" for a in over) + "."


#: What a list of actors ends with: how an agent links one in a reply (the agent layer's actor_guide.py's `actor_link`;
#: each actor's `link` in the answer, as the actors_* tools give it).
LINK_ONE = "To name one to the user, link it: [its name](ag://actors/<its id>)."


def _link(a: dict) -> str:
    """How an agent links actor `a` in a reply: `[its name](ag://actors/<id>)` -- its `link` as the answer gives it."""
    name = (a.get("name") or "").replace("[", "(").replace("]", ")") or str(a.get("id"))
    return f"[{name}]({a.get('link') or 'ag://actors/' + str(a.get('id'))})"


def shown(op: str, got: dict) -> str:
    if op == "list":
        node = got.get("node")
        several = len({a.get("group") for a in got["actors"] if a.get("group")}) > 1
        head = (f"Actors under your folder {_quoted(node)}" if node else f"Actors of the group {got['gatherer']}")
        lines = [_over_line(got.get("over") or [], node), f"{head} (you are {got['you']}):"]
        for a in got["actors"]:
            lines.append(f"- {_who({**a, 'show_group': several})}")
            if a.get("asked"):
                lines.append(f"    last asked: {a['asked']}")
            if a.get("recap"):
                lines.append(f"    recap: {a['recap']}")
        if got.get("closed"):
            lines.append(f"({got['closed']} closed, not listed: --all lists them.)")
        lines.append(LINK_ONE)
        return "\n".join(lines)
    if op == "coordinators":
        lines = [_over_line(got.get("over") or [], got.get("node"))]
        lines += [f"- {_who(a)}" for a in got.get("over") or []]
        if got.get("node"):
            lines.append(f"Coordinator agents over folders inside yours: " + ("none" if not got.get("under") else ""))
            lines += [f"- {_who(a)}" for a in got.get("under") or []]
        return "\n".join(lines)
    if op == "show":
        lines = [f"Actor {_who(got)}", f"It was asked: {got.get('asked') or '(nothing yet)'}"]
        if got.get("said"):
            lines.append(f"It said last: {got['said']}")
        now = got.get("now") or {}
        if now.get("kind") == "call":
            lines.append(f"Doing now: {now.get('text')}")
        elif now.get("kind") == "thinking":
            lines.append("Doing now: thinking")
        lines.append("Files its latest turn changed: " + (", ".join(got["changed"]) if got.get("changed") else "none"))
        lines.append(f"To name it to the user: {_link(got)}")
        return "\n".join(lines)
    if op == "who":
        if not got["actors"]:
            return f"No actor changed {got['path']} in the last day."
        return "\n".join([f"Actors that changed {got['path']} in the last day, the latest first:"]
                         + [f"- {a['id']} (in the group {a.get('group')}, which doesn't share with yours): {a['how']} it {_ago(a['at'])}"
                            if a.get("other") else f"- {_who(a)}: {a['how']} it {_ago(a['at'])}" for a in got["actors"]])
    if op == "send":
        to = got["to"]
        who = f"{_over(to)} ({to['id']})" if to.get("gatherer_agent") else \
            "actor %s" % to["id"] + (' ("%s")' % to["name"] if to.get("name") else "")
        return f"Sent to {who}: it gets your message now, as a new turn or during the one it is running."
    if op == "apps":
        apps = got.get("apps") or []
        if not apps:
            return "No app here starts an agent of its own."
        return "\n".join(["Apps that start an agent of their own (`galaxia actors new --<app>`):"]
                         + [f"- --{x['name']}: {x.get('label') or x['name']}" + (f", {x['about']}" if x.get("about") else "")
                            for x in apps])
    if op == "new":
        a = got["actor"]
        app = got.get("app") if isinstance(got.get("app"), dict) else None
        if app:
            label = app.get("label") or app.get("name")
            return (f"Started actor {a['id']} ({a.get('harness')},{_place(a.get('cwd'))}), {label}'s agent, with your "
                    f"message. It works with the user in {label}, in the platform, whose panel shows beside its "
                    f"conversation.")
        started = f"Started actor {a['id']} ({a.get('harness')},{_place(a.get('cwd'))}) with your message" \
            + (f', in the folder "{a["folder"]}".' if a.get("folder") else ".") \
            + f" To name it to the user: {_link(a)}"
        return started + (f"\n\n{got['lead']}" if got.get("lead") else "")
    if op == "when":
        t = got["target"]
        return (f"Watch {got['watch']}: an update comes in your conversation once actor {t['id']} is done"
                + (f" (it is {t['status']} now)." if t.get("status") else "."))
    if op == "watches":
        if not got["watches"]:
            return "You are waiting to be told nothing."
        return "\n".join([f"- watch {w['watch']}: actor {w['target'].get('id')}'s turn over" + (f" -- {w['note']}" if w.get("note") else "")
                          for w in got["watches"]])
    if op == "unwatch":
        return f"Watch {got['dropped']} dropped."
    if op == "wait":
        said = []
        for a in got["actors"]:
            who = f"Actor {a['id']}" + (' ("%s")' % a["name"] if a.get("name") else "")
            if not a.get("done"):
                said.append(f"{who} is not done yet ({a.get('status')}): wait again, or be told with "
                            f"`galaxia actors when {a['id']}`.")
            elif a.get("reply"):
                said.append(f"{who} is done ({a.get('status')}). Its final reply:\n{a['reply']}")
            else:
                said.append(f"{who} is done ({a.get('status')}), saying nothing.")
        return "\n\n".join(said)
    if op == "close":
        a = got["actor"]
        if got.get("pending"):
            return "You will be closed once your turn is over: end it with your answer."
        if a.get("you"):
            return "You are closed."
        return f"Closed actor {a['id']}" + (' ("%s")' % a["name"] if a.get("name") else "") + "."
    if op in ("save", "unsave"):
        a = got["actor"]
        who = "Actor %s" % a["id"] + (' ("%s")' % a["name"] if a.get("name") else "")
        where = 'in the folder "%s"' % a["folder"] if a.get("folder") else "at the top"
        if not a.get("saved"):
            return f"{who} is no longer saved ({where})."
        return f"{who} is saved for later, {where}."
    if op == "move":
        where = 'in the folder "%s"' % got["folder"] if got.get("folder") else "at the top"
        if got.get("group"):
            where += f", in the group {got['group']}"
        several = len({a.get("group") for a in got["actors"] if a.get("group")}) > 1
        return "\n".join([f"Now {where}:"] + [f"- {_who({**a, 'folder': None, 'show_group': several})}"
                                                for a in got["actors"]])
    if op == "alone":
        return (f"{_who({**got['actor'], 'folder': None})} works on its own now, where it is filed: it shares context "
                "with no other actor, and no other actor with it. Put it in a group (`galaxia groups actor <id> "
                "<group>`) to bring it back.")
    if op in ("folders", "folder"):
        lines = []
        if op == "folder":
            moved = f", everything in it put in the group {got['group']}" if got.get("group") else ""
            lines.append({"new": 'Folder "{name}" made.', "rename": 'Folder "{name}" renamed "{to}".',
                          "move": ('Folder "{name}" put in "{to}"' if got.get("to") else 'Folder "{name}" put at the top')
                          + moved + ".",
                          "split": 'Folder "{name}" has a group of its own now, {group}: everything in it was put '
                                   'there, and what starts in it joins it. It stays a folder.',
                          "delete": 'Folder "{name}" deleted: what was in it moved up a level.'}[got["done"]].format(**got))
        where = f"your folder {_quoted(got['node'])}" if got.get("node") else "the list"
        every: List[dict] = []

        def gather(node: dict) -> None:
            every.extend(node["actors"])
            for f in node["folders"]:
                gather(f)
        gather(got)
        several = len({a.get("group") for a in every if a.get("group")}) > 1
        if not got["folders"] and not got["actors"] and not got["closed"]:
            lines.append(f"{where[0].upper() + where[1:]} has no folders, and no actors you reach at its top.")
            return "\n".join(lines)
        lines.append(f"Folders in {where}:" if got["folders"] else f"{where[0].upper() + where[1:]} has no folders.")

        def counts(node: dict) -> str:
            return f" ({node['closed']} closed)" if node.get("closed") else ""

        def tree(node: dict, depth: int) -> None:
            pad = "  " * depth
            for f in node["folders"]:
                lines.append(f'{pad}- folder "{f["path"]}"' + (" -- closed" if f.get("shut") else "")
                             + ("" if f["actors"] or f["folders"] or f["closed"] else " (empty)") + counts(f))
                lines.extend(f"{pad}    {_who({**a, 'folder': None, 'show_group': several})}" for a in f["actors"])
                tree(f, depth + 1)
        tree(got, 0)
        if got["actors"] or got["closed"]:
            lines.append(("- at your folder's top" if got.get("node") else "- at the top") + counts(got))
            lines.extend(f"    {_who({**a, 'folder': None, 'show_group': several})}" for a in got["actors"])
        return "\n".join(lines)
    return json.dumps(got, indent=2)
