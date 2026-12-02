"""The home as the page gets it: every group and its agents as the agent layer lists them (AgentAPI's transitional
`home_agents`: home.py's `home`), with what is the application's own folded in --

    hiding      which groups the reader hid or kept in view (hiding.py)
    titles      the reader's names for groups (titles.py)
    folders     the list's folders, the platform's own: in groups, of groups, the groups placed in another's, the node
                each coordinator agent is over (folders/home.py)
    saved       the actors saved for later (saved.py)
    tasks       the tasks actors and apps are kept in (tasks.py)
    seen        when the reader last looked at each actor (seen.py; None, never kept): what the page shows an actor
                FINISHED by, and an app's instance NOTIFIED
    apps        each group's apps' open notifications, from the app host's records of its instances (NOTICE_RECORDS)
                and of where each sits -- the platform's own (app_notices.py's `Kept`): kept between reads from what was
                written since (the server's), else read whole (one of its own)

-- and each actor's avatar (avatars.py). All of it read with every home, never kept with the agents the agent layer
keeps between reads (home.py's `Kept`): a choice the reader makes shows in the next read. The page's fields keep the
order they have always had (FIELDS).

    home(agents, notices)   the home as the list shows it, each actor given its avatar (avatars.py's `assign`)
    assembled(agent_home, notices)   the agent layer's home with the application's own folded in
    notices_of(agents, agent_home, notices)   the apps' open notifications and where each sits, read on (`notices`) or
                            whole: app_notices.py's Kept
    open_notices(records)   a group's apps' open notifications, from the host's records of its instances read whole
    snapshot(agents)        the same for a page with no server (`galaxia --out`): every agent over time too, and
                            the avatars' pictures inside it

`agents` is AgentAPI (LocalAgentAPI, whose transitional `home_agents` and `snapshot` these read).
"""

import sys
from typing import Any, Dict, List, Optional, Set

from galaxia_interface.manifest import NOTICE_TYPES

from .. import app_notices, avatars, hiding, own_agents, saved, seen, tasks, titles
from ..folders import home as folders_home

#: The app host's records an instance's notifications are read from (app_notices.py): each sent, each settled,
#: and the instance closed, which settles all of its.
NOTICE_RECORDS = (*NOTICE_TYPES, "app_closed")
#: The home's fields in the order the page has them: the agent layer's, with the application's among them.
FIELDS = ("home", "merged", "now", "running_seconds", "gatherers", "hook_servers", "hiding", "titles", "saved",
          "folders", "gatherer_folders", "places", "tasks", "seen", "harness_info", "harness_default")


def home(agents, notices: Optional[app_notices.Kept] = None) -> dict:
    """The home as the list shows it: the agent layer's, with the application's own folded in (`assembled`), each
    actor given its avatar, a new one kept (avatars.py's `assign`). `notices`: the apps' open notifications kept
    between reads (the server's), brought up to date from what was written since; else read whole now."""
    got = agents.home_agents()
    return avatars.assign(assembled(got, notices_of(agents, got, notices)))


def notices_of(agents, agent_home: dict, notices: Optional[app_notices.Kept] = None) -> app_notices.Kept:
    """The apps' open notifications, and where each instance sits, brought up to date with the agent layer's home
    `agent_home` (`notices`, else a Kept of its own: read whole); as last read where they could not be read now."""
    kept = notices if notices is not None else app_notices.Kept()
    try:
        kept.read(agents, agent_home)
    except Exception as exc:  # noqa: BLE001 - the home listed all the same, its notifications as last read
        print(f"platform: the apps' notifications not read now: {exc!r}", file=sys.stderr, flush=True)
    return kept


def assembled(agent_home: dict, notices: app_notices.Kept) -> dict:
    """The agent layer's home (`home_agents`) with what is the application's folded in (module doc): the list's folders
    (folders/home.py's `join`); each group's apps' open notifications (`apps`, `notices`', beside its agents) where its
    log was read (app_notices.py's `logs_read`); each agent an app started given its role, as the page reads it
    (own_agents.py's `in_home`); the reader's own records beside the groups."""
    with_folders = folders_home.join(own_agents.in_home(agent_home))
    read = set(app_notices.logs_read(agent_home))
    listed = dict(with_folders, gatherers=[_with_notices(g, notices, read) for g in with_folders["gatherers"]],
                  hiding=hiding.stored(), titles=titles.stored(), saved=saved.stored(), tasks=tasks.stored(),
                  seen=seen.stored())
    in_order = {field: listed.pop(field) for field in FIELDS if field in listed}
    return {**in_order, **listed}


def _with_notices(group: dict, notices: app_notices.Kept, read: Set[str]) -> dict:
    """The group with its apps' open notifications (`apps`, after its agents: `notices`'s), its log read (`read`); a
    group whose log was not read (none yet, or it could not be read: its `error`) has none."""
    if group["name"] not in read:
        return group
    apps = notices.of(group["name"])
    out: Dict[str, Any] = {}
    for key, value in group.items():
        out[key] = value
        if key == "agents":
            out["apps"] = apps
    return out if "apps" in out else {**out, "apps": apps}


def open_notices(records: List[dict]) -> Dict[str, dict]:
    """A group's apps' ITEMS' status, as the agent layer reads an agent's from its facts: each instance with
    notifications open -- sent by its app (the host's `app_notified` records: app_notices.py), not settled since,
    its instance not closed -- {instance: {app, notices: [{id, key, title, text, show, where, at}, oldest first],
    last}}; `last` when the newest came, which the page compares with when the reader last looked at the instance
    (seen.py, its item "app:<id>"): newer, it shows NOTIFIED, as an agent done since is FINISHED. `records`: the host's
    records of NOTICE_RECORDS of the group's instances, oldest first, each {type, app, instance, payload}: what
    app_notices.py's Kept keeps up to date from the records written since, read whole."""
    app_of = {r["instance"]: r["app"] for r in records if r["instance"]}
    found = app_notices.still_open((r["type"], r["instance"], r["payload"] or {}) for r in records)
    return {instance: {"app": app_of.get(instance), "notices": open_ones, "last": app_notices.newest(open_ones)}
            for instance, open_ones in found.items()}


def snapshot(agents) -> Dict[str, Any]:
    """Everything, for a page that stands alone (`galaxia --out`): the home (`assembled`), every agent over time
    and the last read's contents of each (the agent layer's `snapshot`), and the avatars the actors were given
    (avatars.py), each picture inside it -- none given here: a snapshot writes nothing."""
    got = agents.snapshot()
    pool = avatars.pictures()
    has, said = avatars.kept()
    listed = avatars.attach(assembled(got["home"], notices_of(agents, got["home"])), has, pool, said)
    pictures = {}
    for name in {a["avatar"] for g in listed["gatherers"] for a in g["agents"] if a["avatar"]}:
        with open(avatars.path(name), encoding="utf-8") as fh:
            pictures[name] = fh.read()
    return {**got, "home": listed, "avatars": pictures}
