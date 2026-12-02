"""What an actor's `galaxia actors` asks of the list's folders (api/sessions.py's /api/actors/<op>; galaxia/cli/actors.py),
answered by the platform: the folders are its own (DESIGN.md, "Folders out"). Whom the asker can name, and the agent a
name names for it, are the agent layer's (AgentAPI's `actors_reach`, `actors_find`, asked as the platform for the
asker); the rest of `galaxia actors` is the agent layer's, each its own call, which `galaxia actors` makes of the agent
service itself (DESIGN.md, "As built (22.4b)") -- the agent layer asking the platform, as its application, what it keeps
of the agents it shows (application_side.py: `marks`, `app_agents`) and where a new one goes (`place`, `placed`: here
`place_new`, `file_new`).

    folders   the folders under the asker's node, each with the actors in it and the folders in it, and the actors at
              its top
    folder    a folder made (`new`), renamed (`rename`), put in another (`move`: of another group, `group`, its actors
              then sharing with it), made a group of its own (`split`) or deleted (`delete`: what was in it moved up into
              the folder it was in) -- each named by its path (`Harnesses/Codex`)
    move      actors put in a folder (made if new), or at the group's top -- or into another group's (`group`)
    save      an actor saved for later, as the bookmark in the list saves one (saved.py) -- and put in a folder, if one
              is named (made if new), or at the group's top (`unfiled`); `unsave`, no longer saved (it stays where it is)
    alone     an actor taken out of every group, its group of one at the list's top
    place_new, file_new   where a new actor an agent starts goes (`galaxia actors new`, the agent layer's): in the
              folder at the path `folder` if given (made if new; from the asker's node down, a coordinator agent's) -- a
              coordinator agent over a folder's, in its folder -- in the asker's group, a coordinator agent's above
              groups: `group`, or the one its path starts with; then, started, filed there

A coordinator agent is over a node of the list (tree.py): it names a folder by its path from its node down, and moves
and files actors under it alone. Each change is made whole (`changing`), the coordinator agents' scopes set after it
(coordinators.py's `follow`), and every open page's list rung (`ring`). A refusal is a FolderError, in the words the
command prints.

    answer(agents, actor, op, body, ring)    the answer to one `galaxia actors <op>`: the list's folders' ops; the agent
                                             layer's, passed on to it as the platform (one release: a `galaxia` of
                                             before asked them here)
    tree_text(agents, actor, where)          platform_ls (tool_gateway.py's AG_TOOLS), `galaxia tasks`: one place of the list
"""

import json
from typing import Any, Callable, Dict, List, Optional, Tuple

from .. import application_side, tasks
from . import changing, coordinators, groups, in_groups, kept
from .errors import FolderError
from .tree import Tree, above_groups, group_node, kind

Ring = Callable[[], None]
OWN = ("folders", "folder", "move", "save", "unsave", "alone")
CLOSED = "closed"
_side = application_side.ApplicationSide()       # the application's own records, as the agent layer reads them


def _kept_as(a: dict, keys: dict) -> Optional[str]:
    """The channel the actor `a` is kept as, of {channel: ...} (saved, or filed): its own, else the one it was started
    under (a codex session's from before `ag --channel`, renamed to its thread since), as the page's `savedAs` finds it;
    None: not kept there."""
    started = a.get("started_as")
    return a["channel"] if a["channel"] in keys else started if started and started in keys else None


class Asker:
    """Who asks, and what it can name (the agent layer's `reach`), with the list's tree: its group `g`, itself `me`,
    the agents it can name `agents` (it first; each with its group, `started_as`, `coordinator`), and -- a coordinator
    agent's -- the node it is over (`node`; None for an actor)."""

    def __init__(self, agents, actor: str):
        got = agents.actors_reach(actor=actor)
        self.agents_api = agents
        self.g = got["gatherer"]
        self.agents: List[dict] = got["agents"]
        self.me = next(a for a in self.agents if a["channel"] == got["you"])
        self.node: Optional[str] = None
        if got.get("coordinator"):
            row = {"session_id": got["you"], "gatherer": self.g}
            self.node = coordinators.node_of(row, kept.overs())
        self.tree = coordinators.tree(agents)
        self._own_tree: Dict[str, dict] = {}

    def folders_of(self, g: str) -> dict:
        return self.tree.folders_of(g)

    # ---- what is kept of a group's actors

    def kept(self, g: str) -> Tuple[dict, dict]:
        """({channel: when saved}, {channel: its folder's path}) of `g`'s actors."""
        tree = in_groups.of(g)
        return _side.saved(g), {c: in_groups.path(tree, fid) for c, fid in tree["filed"].items()}

    def view(self, a: dict, kept_of: Optional[Tuple[dict, dict]] = None) -> dict:
        """The agent `a` as `galaxia actors` shows it (the agent layer's view), with -- `kept_of`, its group's (`kept`) --
        whether it is saved, and the path of its folder."""
        v = {k: x for k, x in a.items() if k not in ("started_as", "coordinator")}
        if kept_of is None:
            return v
        filed = _kept_as(a, kept_of[1])
        return {"saved": _kept_as(a, kept_of[0]) is not None, "folder": kept_of[1][filed] if filed else None, **v}

    # ---- folders, as a coordinator agent names them: from its node down

    def where(self, path: str, group: Optional[str] = None) -> Tuple[str, str]:
        """(the group, the folder's path in it from its top; "" its top) that `path` names: an actor's, and a group's
        coordinator agent's, from the group's top; a folder's coordinator agent's, from its folder down ("" or `top`:
        its folder); one above groups', starting with the group's name (or in `group`)."""
        path = str(path or "").strip().strip("/")
        top = path.lower() in in_groups.TOP
        k = kind(self.node)
        if self.node is None or k == "group":
            g = (self.tree.group_of(self.node) if self.node else None) or self.g
            if group and group != g:
                raise FolderError(f"{group} is not your group: name a folder of {g}")
            return g, "" if top else path
        if k == "folder":
            g = self.tree.group_of(self.node)
            if g is None:
                raise FolderError("your folder is no longer there")
            if group and group != g:
                raise FolderError(f"{group} is not the group of your folder: name a folder inside yours")
            base = in_groups.path(self.folders_of(g), self.tree.folder_id(self.node)) or ""
            return g, base if top else f"{base}/{path}"
        reads = self.tree.reads(self.node)
        if group:
            g, rest = group, path
        else:
            g, _, rest = path.partition("/")
        if g not in reads:
            raise FolderError("which group? Above groups a folder's path starts with its group's name: one of "
                              + (", ".join(reads) or "none"))
        return g, "" if rest.strip("/").lower() in in_groups.TOP else rest

    def shown_path(self, g: str, path: Optional[str]) -> Optional[str]:
        """A folder's path in `g` as the asker names it (`where`'s reverse); None for its top."""
        if not path:
            return g if above_groups(self.node) else None
        k = kind(self.node)
        if k == "folder":
            base = in_groups.path(self.folders_of(g), self.tree.folder_id(self.node)) or ""
            return path[len(base) + 1:] or None if path.lower().startswith(base.lower() + "/") else None if path == base else path
        if above_groups(self.node):
            return f"{g}/{path}"
        return path

    def folder_at_scope(self, where: str) -> Tuple[str, int]:
        """(its group, the folder's id) of the folder at the path `where`, as the asker names it -- never its own
        folder, nor a group's top, which no change names."""
        g, path = self.where(where)
        if kind(self.node) == "folder" and path == self.where("")[1]:
            raise FolderError("that is your own folder: only the user changes it")
        return g, _folder_at(g, path)

    def shown(self, a: dict, g: str) -> dict:
        v = self.view(a, self.kept(g))
        if self.node and v.get("folder"):
            v["folder"] = self.shown_path(g, v["folder"])
        return v


def _folder_at(group: str, where: str) -> int:
    """The folder at the path `where` -- not the top, which no change names."""
    fid = in_groups.find(group, where)
    if fid is None:
        raise FolderError("which folder? Give its path, as `galaxia actors folders` lists it")
    return fid


def _filed(group: str) -> dict:
    return in_groups.of(group)["filed"]


def _find(agents, actor: str, ref: str) -> dict:
    """The agent `ref` names for the asker, never a coordinator agent (the agent layer's `actors_find`)."""
    return agents.actors_find(ref, ownable=True, actor=actor)


# ---- what an actor asks of the folders

def save(agents, sc: Asker, actor: str, ref: str, folder: Optional[str] = None, unfiled: bool = False) -> dict:
    """The actor `ref` saved for later -- put in `folder` too if one is named (made if new), at the top of the
    asker's node if `unfiled`, else left where it is."""
    a = _find(agents, actor, ref)
    g = a.get("group") or sc.g
    target = None
    if folder or unfiled:
        fg, where = sc.where(folder or "", g if above_groups(sc.node) and not folder else None)
        if fg != g:
            raise FolderError(f"{folder} is a folder of {fg}, not of {g}: move it there first")
        target = in_groups.find_or_make(g, where) if where else None
    _side.save(g, _kept_as(a, _side.saved(g)) or a["channel"])
    if folder or unfiled:
        in_groups.file(g, [_kept_as(a, _filed(g)) or a["channel"]], target)
    return {"actor": sc.shown(a, g)}


def unsave(agents, sc: Asker, actor: str, ref: str) -> dict:
    a = _find(agents, actor, ref)
    g = a.get("group") or sc.g
    _side.unsave(g, _kept_as(a, _side.saved(g)) or a["channel"])
    return {"actor": sc.shown(a, g)}


def move(agents, sc: Asker, actor: str, refs: List[str], folder: Optional[str], group: Optional[str] = None) -> dict:
    """The actors `refs` put in the folder at the path `folder` (made if new), or at the top (none, or TOP) -> {actors,
    folder (its path; None: the top)}. `group`, another group: into its folder, the actors then sharing with it
    (groups.py's `move`, each one's task with it) -> {..., group}. A coordinator agent names the folder from its node
    down, and moves actors under it alone, to a folder under it."""
    if not refs:
        raise FolderError("which actors? Name one or more")
    found = list({a["channel"]: a for a in (_find(agents, actor, ref) for ref in refs)}.values())
    froms = {a.get("group") or sc.g for a in found}
    if len(froms) > 1:
        raise FolderError("those actors are in different groups: move each group's apart")
    g = froms.pop()
    if group and group != g and not above_groups(sc.node):
        to, where = group, folder or ""                 # into another group: only when the user asks
    else:
        to, where = sc.where(folder or "", group if above_groups(sc.node) else None)
    if to != g:
        target = in_groups.find_or_make(to, where) if to in agents.group_names() and where else None
        moved = groups.move(agents, g, to, [a["channel"] for a in found], into=target)
        kept_of = sc.kept(to)
        views = [sc.view(a, kept_of) for a in found if a["channel"] in moved["actors"]]
        return {"actors": views, "folder": sc.shown_path(to, in_groups.path(in_groups.of(to), target)), "group": to}
    target = in_groups.find_or_make(g, where) if where else None
    filed = _filed(g)
    in_groups.file(g, [_kept_as(a, filed) or a["channel"] for a in found], target)
    kept_of = sc.kept(g)
    return {"actors": [sc.view(a, kept_of) for a in found],
            "folder": sc.shown_path(g, in_groups.path(in_groups.of(g), target))}


def alone(agents, sc: Asker, actor: str, ref: str) -> dict:
    """The actor `ref` taken out of every group (groups.py's `alone`): it works on its own, sharing context with no
    one, and no one with it -> {actor, group}."""
    a = _find(agents, actor, ref)
    g = a.get("group") or sc.g
    made = groups.alone(agents, g, a["channel"])
    return {"actor": sc.view(a, sc.kept(g)), "group": made["group"]}


def folders(agents, sc: Asker) -> dict:
    """The folders under the asker's node as a tree: {gatherer, folders: [{name, path, actors, closed, folders,
    shut}], actors, closed} -- at each level the folders in it (by name), the actors in it that are open or saved
    (the latest first), and how many closed ones; `shut`, whether the folder was closed (in_groups.py's `close`). An
    actor's, and a group's coordinator agent's: its group's; a folder's coordinator agent's: its folder's; one
    above groups': each group a node of it (`group`)."""
    if above_groups(sc.node):
        top = {"gatherer": sc.g, "node": sc.tree.label(sc.node), "folders": [], "actors": [], "closed": 0}
        for g in sc.tree.reads(sc.node):
            part = _folder_tree(sc, g, None)
            top["folders"].append({**part, "name": g, "path": g, "shut": False, "group": True})
        return top
    g, path = sc.where("")
    root = in_groups.find(g, path) if path else None
    return {**_folder_tree(sc, g, root), "gatherer": g, **({"node": sc.tree.label(sc.node)} if sc.node else {})}


def _folder_tree(sc: Asker, g: str, root: Optional[int]) -> dict:
    """The folders of `g` under the folder `root` (None: its top), and the actors in each, as `folders` gives them."""
    tree, kept_of = in_groups.of(g), sc.kept(g)
    inside = {root} if root is not None else set()
    while True:
        more = {f["id"] for f in tree["folders"] if f["parent"] in inside or (root is None and f["parent"] is None)} - inside
        if not more:
            break
        inside |= more
    nodes = {f["id"]: {"name": f["name"], "path": sc.shown_path(g, in_groups.path(tree, f["id"])), "actors": [],
                       "closed": 0, "folders": [], "shut": bool(f.get("closed"))}
             for f in tree["folders"] if f["id"] in inside and f["id"] != root}
    top = {"folders": [], "actors": [], "closed": 0}
    for f in tree["folders"]:                        # by name already
        if f["id"] in nodes:
            (nodes.get(f["parent"]) or top)["folders"].append(nodes[f["id"]])
    for a in sorted((a for a in sc.agents if (a.get("group") or sc.g) == g), key=lambda a: -(a.get("last") or 0)):
        if a.get("coordinator"):
            continue
        v = sc.view(a, kept_of)
        fid = tree["filed"].get(_kept_as(a, tree["filed"]) or "")
        node = nodes.get(fid) if fid in nodes else top if fid == root or root is None else None
        if node is None:
            continue
        v["folder"] = sc.shown_path(g, v.get("folder")) if sc.node else v.get("folder")
        if a.get("status") == CLOSED and not v["saved"]:
            node["closed"] += 1
        else:
            node["actors"].append(v)
    return top


def folder(agents, sc: Asker, actor: str, do: str, name: str, to: str = "", group: Optional[str] = None) -> dict:
    """A folder, by its path (from the asker's node down), made (`new`: the folders of its path not there made too),
    renamed (`rename`: `to` its new name), put in another (`move`: `to` the other's path; none, or TOP: the top -- of
    `group`, another group, the folder's actors then sharing with it), made a group of its own (`split`) or deleted
    (`delete`) -> what `folders` says, after, and what was done."""
    if do not in ("new", "rename", "move", "split", "delete"):
        raise FolderError("`galaxia actors folder` new, rename, move, split or delete?")
    shown_name = "/".join(in_groups.path_names(name))
    if do == "new":
        g, where = sc.where(name)
        in_groups.find_or_make(g, where)
        return {**folders(agents, Asker(agents, actor)), "done": do, "name": shown_name}
    g, fid = sc.folder_at_scope(name)
    across = do == "split" or (do == "move" and group and group != g)
    if across:
        if do == "split":
            made = groups.split(agents, g, fid)
            done = {"done": do, "name": shown_name, "group": made["group"]}
        else:
            target = in_groups.find_or_make(group, to or "") if group in agents.group_names() and \
                (to or "").strip().lower() not in in_groups.TOP else None
            groups.move(agents, g, group, folder=fid, into=target)
            done = {"done": do, "name": shown_name, "group": group, "to": in_groups.path(in_groups.of(group), target)}
        return {**folders(agents, Asker(agents, actor)), **done}
    done = {"done": do, "name": shown_name}
    if do == "rename":
        in_groups.rename(g, fid, to)
        done["to"] = in_groups.folder_name(to)
    elif do == "move":
        tg, where = sc.where(to or "")
        if tg != g:
            raise FolderError(f"{to} is in {tg}: --group {tg} moves a folder into another group")
        dest = in_groups.find(g, where) if where else None
        in_groups.move(g, fid, dest)
        done["to"] = sc.shown_path(g, in_groups.path(in_groups.of(g), dest))
    else:
        in_groups.delete(g, fid)
    return {**folders(agents, Asker(agents, actor)), **done}


def place_new(agents, actor: str, folder: Optional[str], group: Optional[str]) -> dict:
    """Where a new actor the agent `actor` starts goes (module doc; the agent layer's `actors_new` asks it, as the
    application's `place`): {group, folder: the id of the folder at the path `folder` (made if new), or the asker's
    own a folder's coordinator agent's; None: none}. FolderError for a folder or group the asker may not name."""
    sc = Asker(agents, actor)
    g, where = sc.where(str(folder or ""), str(group or "") or None)
    if not where:
        return {"group": g, "folder": None}
    with changing():
        return {"group": g, "folder": in_groups.find_or_make(g, where)}


def file_new(agents, actor: str, group: str, target: int, channel: str, ring: Ring) -> dict:
    """The new actor `channel` the agent `actor` started filed in the folder `target` (`place_new`'s), the coordinator
    agents' scopes following, every open page told -> {saved, folder: its path as the asker names it}."""
    with changing():
        in_groups.file(group, [channel], target)
        coordinators.follow(agents)
    ring()
    sc = Asker(agents, actor)
    kept_of = sc.kept(group)
    folder = kept_of[1].get(channel)
    if folder and sc.node:
        folder = sc.shown_path(group, folder)
    return {"saved": _kept_as({"channel": channel}, kept_of[0]) is not None, "folder": folder}


#: Each `galaxia actors` op of the agent layer's, as a `galaxia` of before asked it here: its call (AgentAPI's, made as
#: the platform for the asker) and its arguments from the body (one release; the command asks the agent service itself)
_AGENT_LAYER = ("list", "coordinators", "show", "who", "send", "new", "apps", "when", "watches", "unwatch")


def _passed_on(agents, actor: str, op: str, body: dict) -> Any:
    """The agent layer's answer to the `galaxia actors <op>` of before (`_AGENT_LAYER`), asked as the platform."""
    text = lambda k: str(body.get(k) or "")              # noqa: E731
    given = lambda k: text(k) or None                     # noqa: E731
    if op == "list":
        return agents.actors_list(all=bool(body.get("all")), actor=actor)
    if op == "coordinators":
        return agents.actors_coordinators(actor=actor)
    if op == "show":
        return agents.actors_show(text("ref"), actor=actor)
    if op == "who":
        return agents.actors_who(text("path"), actor=actor)
    if op == "send":
        conflict = body.get("with")
        return agents.actors_send(text("ref"), text("text"), with_actors=[str(w) for w in conflict]
                                  if isinstance(conflict, list) else [], actor=actor)
    if op == "new":
        if body.get("branch") or body.get("approve"):    # an older ag's --branch, --approve
            raise FolderError("an actor on a branch of its own: agent branches were removed. Start it without "
                              "--branch and --approve: it works in its folder")
        older = [n for n, v in body.items() if v is True and n not in ("all", "unfiled")]    # {<app>: true}, older
        starters = {a["name"] for a in agents.actors_apps(actor=actor)["apps"]} if older else set()
        asked = sorted({*(n for n in older if n in starters), *([text("app")] if given("app") else [])})
        if len(asked) > 1:                                # (as the agent layer refused them, in its words)
            raise FolderError("an actor is one app's at most: " + " or ".join(f"--{n} alone" for n in asked))
        app = asked[0] if asked else None
        return agents.actors_new(text("text"), cwd=given("cwd"), harness=given("harness"), model=given("model"),
                                 like=given("like"), name=given("name"), place=given("folder"),
                                 group=given("group"), app=app, actor=actor)
    if op == "apps":
        return agents.actors_apps(actor=actor)
    if op == "when":
        return agents.actors_when(text("ref"), note=text("note"), actor=actor)
    if op == "watches":
        return agents.actors_watches(actor=actor)
    return agents.actors_unwatch(body.get("watch"), actor=actor)


def answer(agents, actor: str, op: str, body: dict, ring: Ring) -> dict:
    """The answer to one `galaxia actors <op>` (module doc): the list's folders' ops the platform's; the rest the agent
    layer's (each its own call of AgentAPI's, asked as the platform for `actor`), as a `galaxia` of before asked them
    here."""
    text = lambda k: str(body.get(k) or "")              # noqa: E731
    given = lambda k: text(k) or None                     # noqa: E731
    if op == "folders":
        return folders(agents, Asker(agents, actor))
    if op in OWN:
        with changing():
            sc = Asker(agents, actor)
            if op == "save":
                got = save(agents, sc, actor, text("ref"), given("folder"), bool(body.get("unfiled")))
            elif op == "unsave":
                got = unsave(agents, sc, actor, text("ref"))
            elif op == "folder":
                got = folder(agents, sc, actor, text("do"), text("name"), text("to"), given("group"))
            elif op == "move":
                refs = body.get("refs")
                got = move(agents, sc, actor, [str(r) for r in refs] if isinstance(refs, list) else [],
                           text("folder"), given("group"))
            else:
                got = alone(agents, sc, actor, text("ref"))
            coordinators.follow(agents)
        ring()                                       # (the change over: what a page reads then is whole)
        return got
    if op in _AGENT_LAYER:
        return _passed_on(agents, actor, op, body)
    raise FolderError(f"no `galaxia actors {op}`: one of list, coordinators, show, who, send, new, when, watches, "
                      "unwatch, save, unsave, folders, folder, move, alone")


# ---- platform_ls

def tree_text(agents, actor: str, where: str = "") -> str:
    """platform_ls (tool_gateway.py's AG_TOOLS), `galaxia tasks`: what is in one place of the list, as text an agent reads --
    a folder's folders, its tasks, and the actors and app instances in it that are in no task; a task's actors and
    apps. `where`: a folder's path, `task:<id>`, `/` (the group's top; above groups, the groups), or "" (the asker's
    own folder). Only what `galaxia actors` reaches (the agent layer's `reach`). Its tasks and apps, the platform's (tasks.py,
    the app host's instances). Read only. FolderError for a place not there."""
    sc = Asker(agents, actor)
    groups_shown = sc.tree.reads(sc.node) if above_groups(sc.node) else [sc.g]
    where = (where or "").strip()
    if where in ("/", "") and len(groups_shown) > 1:
        return "\n".join(["/ (the groups you coordinate)"] + [f"  {g}/   group" for g in groups_shown])
    g, rest = sc.g, where.strip("/")
    if len(groups_shown) > 1:
        first, _, more = rest.partition("/")
        if first not in groups_shown:
            raise FolderError(f"{where}: no group of yours named {first!r} ({', '.join(groups_shown)})")
        g, rest = first, more
    tree, known, kept_of = in_groups.of(g), tasks.of(g), sc.kept(g)
    every = [a for a in sc.agents if (a.get("group") or sc.g) == g and not a.get("coordinator")]
    by_item: Dict[str, dict] = {}
    for a in every:
        for c in (a["channel"], a.get("started_as")):
            if c:
                by_item[c] = a
    insts = {groups.APP + i.id: i for i in _side.app_instances(g)}
    mine = {c for c in (sc.me["channel"], sc.me.get("started_as")) if c}
    my_task = next((known["tasked"][c] for c in mine if c in known["tasked"]), None)

    def folder_of(item: str) -> Optional[int]:
        a = by_item.get(item)
        return tree["filed"].get((_kept_as(a, tree["filed"]) if a else None) or item)

    def task_items(tid: int) -> List[str]:
        return [x for x, t in known["tasked"].items() if t == tid and (x in by_item or x in insts)]

    def task_name(tid: int) -> str:
        name = next((t["name"] for t in known["tasks"] if t["id"] == tid), "")
        if name:
            return name
        lead = next((by_item[x] for x in task_items(tid) if x in by_item), None)
        app = next((insts[x] for x in task_items(tid) if x in insts), None)
        return (_name(lead) or "") if lead else app.shown if app else ""

    def actor_line(a: dict) -> str:
        v = sc.view(a, kept_of)
        bits = [v.get("status") or "?", v.get("harness") or "?", v.get("cwd") or "?"]
        if v.get("asked"):
            bits.append(f"asked: {json.dumps(v['asked'], ensure_ascii=False)}")
        name = f" {json.dumps(v['name'], ensure_ascii=False)}" if v.get("name") else ""
        return f"actor {v['id']}{name}{' (you)' if v['you'] else ''} -- {' · '.join(bits)}"

    def app_line(i) -> str:
        return f"app {i.shown}{' in ' + i.directory if i.directory else ''} -- used by {i.used_by}"

    if rest.startswith("task:"):
        try:
            tid = int(rest[5:])
        except ValueError:
            raise FolderError(f"{where}: task:<its number>") from None
        items = task_items(tid)
        if not items:
            raise FolderError(f"{where}: no task {rest[5:]} in {g}")
        at = in_groups.path(tree, folder_of(items[0]))
        out = [f"task:{tid} {json.dumps(task_name(tid), ensure_ascii=False)} (group {g}, in /{at or ''})"
               + (" -- your task" if tid == my_task else "")]
        out += ["  " + actor_line(by_item[x]) for x in items if x in by_item]
        out += ["  " + app_line(insts[x]) for x in items if x in insts]
        return "\n".join(out)

    if where == "":
        here = next((tree["filed"][c] for c in mine if c in tree["filed"]), None)
    else:
        here = in_groups.find(g, rest) if rest else None
    out = [f"/{in_groups.path(tree, here) or ''} (group {g})"]
    for f in tree["folders"]:
        if f["parent"] == here:
            inside = sum(1 for x in [*by_item, *insts] if folder_of(x) == f["id"])
            out.append(f"  {f['name']}/ -- folder" + (" · closed" if f.get("closed") else "")
                       + (f" · {inside} item(s) directly in it" if inside else ""))
    shown_tasks, closed = set(), 0
    for x in [*known["tasked"]]:
        tid = known["tasked"][x]
        if tid in shown_tasks or (x not in by_item and x not in insts):
            continue
        items = task_items(tid)
        if folder_of(items[0]) != here:
            continue
        shown_tasks.add(tid)
        n_actors = sum(1 for y in items if y in by_item)
        out.append(f"  task:{tid} {json.dumps(task_name(tid), ensure_ascii=False)} -- task · {n_actors} actor(s), "
                   f"{len(items) - n_actors} app(s)" + (" · your task" if tid == my_task else ""))
    seen = set()
    for a in sorted(every, key=lambda a: -(a.get("last") or 0)):
        if a["channel"] in seen or any(c in known["tasked"] for c in (a["channel"], a.get("started_as"))):
            continue
        seen.add(a["channel"])
        if folder_of(a["channel"]) != here:
            continue
        if a.get("status") == CLOSED and _kept_as(a, kept_of[0]) is None and a["channel"] not in mine:
            closed += 1
            continue
        out.append("  " + actor_line(a))
    for item, i in insts.items():
        if item not in known["tasked"] and folder_of(item) == here:
            out.append("  " + app_line(i))
    if closed:
        out.append(f"  ({closed} closed actor(s) not listed)")
    if len(out) == 1:
        out.append("  (nothing here)")
    out.append("A folder: platform_ls <its path>. A task: platform_ls task:<id>. The top: platform_ls /.")
    return "\n".join(out)


def _name(a: Optional[dict]) -> Optional[str]:
    n = (a or {}).get("name")
    return (n.get("text") if isinstance(n, dict) else n) or None


__all__ = ["answer", "file_new", "place_new", "tree_text", "Asker", "group_node", "Tree"]
