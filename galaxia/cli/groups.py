"""`galaxia groups`: the home's groups, and who shares context with whom -- read, and changed by name with the rules of the
platform list's own drags and switches -- asked of the platform (GALAXIA_PLATFORM's, as for `galaxia actors`) over its local API
(POST /api/groups/manage), as `galaxia actors` asks it. For the user, from any shell; a coordinator agent uses it only when
the user asks it to.

    galaxia groups [list]                            every group: where it is, how many actors it has, and the groups and
                                                actors on their own inside its folders
    galaxia groups show <group>                      one group: its folders, its actors, what is inside it
    galaxia groups folder <path> own|parent          the folder given a group of its own where it is (own), or a group
                                                inside another group's folder made part of that group again (parent)
    galaxia groups actor <actor> alone|folder|<group>
                                                the actor on its own, staying in its folder (alone), back in its
                                                folder's group (folder), or in that group, staying where it is filed
    galaxia groups app <id> <group>                  an app window (its instance's id, four characters at least) in that
                                                group, staying where it is filed
    galaxia groups set <path> <group>|alone|unset [--move]
                                                the folder's group setting: the group what starts in it gets (unset: its
                                                parent's; a group's own folder, its own); --move: what is in it now in
                                                the group it gave moved to that one too, each where it is
    galaxia groups merge <group> <into> [--folder <path>] [--keep]
                                                the group made a folder of <into> (in its folder <path>), its actors
                                                joining; --keep: put there keeping its own group, a group inside it
    galaxia groups rename <group> <title>            its title: no one's context changes

A folder's group setting is what starts in it gets (unset: its parent's); an actor or an app window is in its own group,
wherever it is filed, and moves to another only when asked (`actor`, `app`, `set --move`). Each change says first who
starts and stops sharing context with whom, then is made; `--dry-run` only says it. A path is a group's name or title,
then its folders' names, joined by "/" (`making_ag/Work/Figures`); a group inside a folder is named in a path as a folder
is. An actor is named by its id (four characters at least) or its name. `--json` prints the answer as JSON. Standard
library only."""

import argparse
import json
import sys
from typing import List

from . import actors, config


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="galaxia groups", description="The home's groups: who shares context with whom.")
    ap.add_argument("--json", action="store_true", help="print the answer as JSON")
    ap.add_argument("--dry-run", action="store_true", help="say what a change would do, and change nothing")
    sub = ap.add_subparsers(dest="op")
    sub.add_parser("list", help="every group, and what is inside its folders")
    sub.add_parser("show", help="one group: its folders, actors and what is inside it").add_argument("group")
    folder = sub.add_parser("folder", help="a folder given a group of its own (own), or back in its parent's (parent)")
    folder.add_argument("path", help="the folder's path, from its group's name (`making_ag/Work/Figures`)")
    folder.add_argument("to", choices=("own", "parent"))
    actor = sub.add_parser("actor", help="an actor on its own (alone), back in its folder's group (folder), or in a "
                                          "group, staying where it is filed")
    actor.add_argument("actor", help="its id (or its first characters) or its name")
    actor.add_argument("to", help="alone, folder, or a group's name or title")
    app = sub.add_parser("app", help="an app window in a group, staying where it is filed")
    app.add_argument("app", help="its instance's id (four characters at least)")
    app.add_argument("to", help="a group's name or title")
    setting = sub.add_parser("set", help="a folder's group setting: the group what starts in it gets")
    setting.add_argument("path", help="the folder's path, from its group's name (`making_ag/Work/Figures`)")
    setting.add_argument("group", help="a group's name or title, alone (on its own), or unset (its parent's)")
    setting.add_argument("--move", action="store_true",
                         help="also move what is in it now in the group it gave, each staying where it is filed")
    merge = sub.add_parser("merge", help="a group made a folder of another (or, --keep, a group inside its folder)")
    merge.add_argument("group")
    merge.add_argument("into", help="the group it goes into")
    merge.add_argument("--folder", help="its folder there, a path in it (none: its top)")
    merge.add_argument("--keep", action="store_true", help="keep its own group: a group inside that folder")
    rename = sub.add_parser("rename", help="a group's title")
    rename.add_argument("group")
    rename.add_argument("title")
    for change in (folder, actor, app, setting, merge, rename):          # after the command too: `galaxia groups folder P own --dry-run`
        change.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                            help="say what it would do, and change nothing")
    return ap


def main(argv: List[str]) -> int:
    opts = parser().parse_args(argv)
    op = opts.op or "list"
    body = {"op": "group" if op == "set" else op, "dry_run": bool(opts.dry_run)}
    for k in ("group", "path", "to", "actor", "app", "into", "folder", "keep", "title", "move"):
        v = getattr(opts, k, None)
        if v not in (None, False):
            body[k] = v
    if op == "set" and body.get("group") == "unset":
        body["group"] = ""
    try:
        url = actors.platform_url()
        if not url:
            raise actors.ActorsError(actors.NO_PLATFORM.format(home=config.home()) + ": the groups are changed by the "
                                     "platform")
        got = actors.ask(url, "manage", body, api="groups")
    except actors.ActorsError as exc:
        print(f"galaxia groups: {exc}", file=sys.stderr)
        return 1
    if opts.json:
        print(json.dumps(got, indent=2))
    else:
        print("\n".join(got.get("said") or []))
        if opts.dry_run and op not in ("list", "show"):
            print("Nothing changed (--dry-run).")
    return 0
