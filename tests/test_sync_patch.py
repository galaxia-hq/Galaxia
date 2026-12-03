# Dies with the Python server: its own internals (tests/platform_conformance/sorted.py; DESIGN.md, "Step 15", 6.2).
"""The home sent as patches (application_layer/server/sync): `diff` between two homes, and `apply`, which makes the one from the
other exactly -- its lists and its fields in their order, what no change reached kept as it was -- on homes made by hand
for each kind of change, and on homes made at random from the browser tests' (tests/web_home.py). The followers' copy
of `apply` (@galaxia/protocol's frontend/packages/protocol/src/home-patch.ts) is tested against the same cases: written to FIXTURES by
`GALAXIA_WRITE_FIXTURES=1 python -m unittest test_sync_patch`, checked here to be what `diff` makes now."""
import copy
import io
import json
import os
import random
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.agents.context.store import paths  # noqa: E402
from application_layer.server import server, sync  # noqa: E402
from application_layer.server.sync import PatchError, Version, apply, diff, quiet  # noqa: E402
from application_layer.server.sync import patch as sync_patch  # noqa: E402
from application_layer.server.sync.records import table  # noqa: E402
from galaxia.core import home as platform_home  # noqa: E402
import web_home  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "frontend", "packages", "protocol", "src", "fixtures", "home-patches.json")


def json_copy(value):
    return json.loads(json.dumps(value))


def read_web_home() -> dict:
    """The browser tests' home as the page gets it (`read_home`), as JSON has it, at web_home's NOW -- what depends on
    the machine (its folders, the harnesses found on it) and the harnesses' marks (long SVGs) put plainly."""
    tmp = tempfile.TemporaryDirectory()
    saved = paths.HOME, paths.TRACE_DIR, platform_home.HOME
    try:
        with redirect_stdout(io.StringIO()):
            web_home.build(os.path.join(tmp.name, "ag"))
        with unittest.mock.patch("time.time", lambda: web_home.NOW):
            httpd = server.serve("127.0.0.1", 0, live_updates=False)
            try:
                got = json_copy(httpd.read_home())
            finally:
                httpd.server_close()
    finally:
        paths.HOME, paths.TRACE_DIR, platform_home.HOME = saved
        tmp.cleanup()
    got.update(home="/h/ag", cwd="/w/demo", home_dir="/h", harnesses=["claude", "codex"], hook_servers=[])
    for name, info in got["harness_info"].items():
        info.update(mark=f"<svg>{name}</svg>" if info.get("mark") else None, runs=name in got["harnesses"])
    return got


# ---------------------------------------------------------------------------------------------- homes made at random

def _agents(home):
    return [(g, a) for g in home["gatherers"] if isinstance(g.get("agents"), list) for a in g["agents"]
            if isinstance(a, dict)]


def _groups(home):
    return [g for g in home["gatherers"] if isinstance(g, dict)]


class Changer:
    """Changes made to a home at random, each a step a home takes as agents work and the reader acts: an agent's
    fields, agents and groups come, go and move, notifications, folders, tasks, looks, the home's own lists -- and,
    seldom, a record's fields reordered or a list made one that can't be keyed (two agents of one channel)."""

    def __init__(self, seed: int):
        self.rnd = random.Random(seed)
        self.n = 0

    def name(self, what: str) -> str:
        self.n += 1
        return f"{what}-{self.n}"

    def changed(self, home: dict) -> dict:
        new = copy.deepcopy(home)
        for _ in range(self.rnd.randint(1, 5)):
            step = self.rnd.choice(self.STEPS)
            step(self, new)
        return new

    def agent_field(self, home):
        got = _agents(home)
        if not got:
            return self.agent_new(home)
        _, a = self.rnd.choice(got)
        field, value = self.rnd.choice([
            ("status", self.rnd.choice(["running", "idle", "asking", "error", "closed"])),
            ("last", (a.get("last") or 0) + self.rnd.randint(1, 100)),
            ("running", self.rnd.random() < 0.5),
            ("name", {"text": self.name("name"), "by": "user"}),
            ("recap", None),
            ("background", [{"id": self.name("bg"), "kind": "task"}]),
            ("events", self.rnd.randint(0, 999)),
            ("est_tokens", self.rnd.randint(0, 99999)),
        ])
        a[field] = value

    def agent_optional(self, home):
        got = _agents(home)
        if not got:
            return
        _, a = self.rnd.choice(got)
        field = self.rnd.choice(["session", "holder", "role", "answer"])
        if field in a:
            del a[field]
        else:
            a[field] = {"session_id": a["channel"], "status": "idle", "queued": []} if field == "session" else \
                {"pid": self.rnd.randint(1, 9999)} if field == "holder" else self.name(field)

    def agent_new(self, home):
        groups = _groups(home)
        if not groups:
            return self.group_new(home)
        g = self.rnd.choice(groups)
        got = _agents(home)
        a = copy.deepcopy(self.rnd.choice(got)[1]) if got else {"channel": "", "status": "idle", "last": 1}
        a["channel"] = self.name("channel")
        g.setdefault("agents", []).insert(self.rnd.randint(0, len(g["agents"])), a)

    def agent_gone(self, home):
        got = [(g, a) for g, a in _agents(home)]
        if got:
            g, a = self.rnd.choice(got)
            g["agents"].remove(a)

    def agent_moved(self, home):
        got, groups = _agents(home), _groups(home)
        if got and len(groups) > 1:
            g, a = self.rnd.choice(got)
            to = self.rnd.choice([x for x in groups if x is not g])
            if isinstance(to.get("agents"), list) and all(x.get("channel") != a["channel"] for x in to["agents"]):
                g["agents"].remove(a)
                to["agents"].insert(self.rnd.randint(0, len(to["agents"])), a)

    def agents_shuffled(self, home):
        groups = [g for g in _groups(home) if isinstance(g.get("agents"), list)]
        if groups:
            self.rnd.shuffle(self.rnd.choice(groups)["agents"])

    def group_new(self, home):
        groups = _groups(home)
        g = copy.deepcopy(self.rnd.choice(groups)) if groups else {"name": "", "policy": None, "agents": []}
        g["name"] = self.name("group")
        for a in g.get("agents") or []:
            a["channel"] = self.name("channel")
        home["gatherers"].insert(self.rnd.randint(0, len(home["gatherers"])), g)

    def group_gone(self, home):
        if home["gatherers"]:
            home["gatherers"].pop(self.rnd.randrange(len(home["gatherers"])))

    def groups_shuffled(self, home):
        self.rnd.shuffle(home["gatherers"])

    def group_field(self, home):
        groups = _groups(home)
        if not groups:
            return
        g = self.rnd.choice(groups)
        field = self.rnd.choice(["last", "changed", "alone", "error", "policy"])
        if field in ("alone", "error") and field in g:
            del g[field]
        else:
            g[field] = self.rnd.randint(1, 10 ** 9) if field in ("last", "changed") else \
                True if field == "alone" else self.name(field)

    def notices(self, home):
        groups = _groups(home)
        if not groups:
            return
        g = self.rnd.choice(groups)
        apps = g.get("apps")
        if apps is None or self.rnd.random() < 0.1:
            if apps is not None and self.rnd.random() < 0.5:
                del g["apps"]
            else:
                g["apps"] = {}
            return
        if not apps or self.rnd.random() < 0.3:
            apps[self.name("instance")] = {"app": "notes", "notices": [], "last": None}
            return
        instance = self.rnd.choice(list(apps))
        got = apps[instance]
        what = self.rnd.random()
        if what < 0.4:
            n = {"id": self.name("notice"), "key": None, "title": self.name("title"), "text": None, "show": ["ag"],
                 "where": {"page": self.rnd.randint(1, 9)}, "at": self.rnd.randint(1, 10 ** 6)}
            got["notices"].insert(self.rnd.randint(0, len(got["notices"])), n)
            got["last"] = max(x["at"] for x in got["notices"])
        elif what < 0.6 and got["notices"]:
            got["notices"].pop(self.rnd.randrange(len(got["notices"])))
        elif what < 0.75:
            self.rnd.shuffle(got["notices"])
        elif what < 0.9 and got["notices"]:
            self.rnd.choice(got["notices"])["title"] = self.name("title")
        else:
            del apps[instance]

    def folders(self, home):
        groups = _groups(home)
        if not groups:
            return
        name = self.rnd.choice(groups)["name"]
        tree = home["folders"].setdefault(name, {"folders": [], "filed": {}})
        what = self.rnd.random()
        ids = [f["id"] for f in tree["folders"]]
        if what < 0.4 or not ids:
            fid = max(ids, default=0) + 1
            tree["folders"].append({"id": fid, "parent": self.rnd.choice([None] + ids), "name": self.name("folder")})
        elif what < 0.55:
            self.rnd.choice(tree["folders"])["name"] = self.name("folder")
        elif what < 0.65:
            self.rnd.choice(tree["folders"])["closed"] = "2026-10-01T17:00:00+00:00"
        elif what < 0.75:
            tree["filed"][self.name("channel")] = self.rnd.choice(ids)
        elif what < 0.85:
            gone = tree["folders"].pop(self.rnd.randrange(len(tree["folders"])))
            tree["filed"] = {k: v for k, v in tree["filed"].items() if v != gone["id"]}
        elif what < 0.95:
            self.rnd.shuffle(tree["folders"])
        else:
            del home["folders"][name]

    def tasks(self, home):
        groups = _groups(home)
        if not groups:
            return
        name = self.rnd.choice(groups)["name"]
        got = home["tasks"].setdefault(name, {"tasks": [], "tasked": {}})
        what = self.rnd.random()
        if what < 0.4 or not got["tasks"]:
            tid = max((t["id"] for t in got["tasks"]), default=0) + 1
            got["tasks"].append({"id": tid, "name": self.rnd.choice([None, self.name("task")])})
        elif what < 0.6:
            self.rnd.choice(got["tasks"])["name"] = self.name("task")
        elif what < 0.8:
            got["tasked"][self.name("channel")] = self.rnd.choice(got["tasks"])["id"]
        elif what < 0.9:
            got["tasks"].pop(self.rnd.randrange(len(got["tasks"])))
        else:
            del home["tasks"][name]

    def looks(self, home):
        what = self.rnd.random()
        if what < 0.1:
            home["seen"] = None
            return
        seen = home["seen"] if isinstance(home.get("seen"), dict) else {}
        home["seen"] = seen
        got = _agents(home)
        if got and what < 0.8:
            g, a = self.rnd.choice(got)
            seen.setdefault(g["name"], {})[a["channel"]] = self.rnd.randint(1, 10 ** 9)
        elif seen:
            del seen[self.rnd.choice(list(seen))]

    def saved(self, home):
        got = _agents(home)
        if got and self.rnd.random() < 0.7:
            g, a = self.rnd.choice(got)
            home["saved"].setdefault(g["name"], {})[a["channel"]] = "2026-10-01T17:00:00+00:00"
        elif home["saved"]:
            del home["saved"][self.rnd.choice(list(home["saved"]))]

    def own_field(self, home):
        field = self.rnd.choice(["now", "now", "hiding", "titles", "gatherer_folders", "places", "harness_default",
                                 "app_requests", "app_groups", "terminals", "merged"])
        if field == "now":
            home["now"] += self.rnd.randint(1, 30)
        elif field in ("hiding", "titles"):
            groups = _groups(home)
            if groups:
                home[field][self.rnd.choice(groups)["name"]] = self.rnd.choice(["hidden", "shown", self.name("t")])
        elif field == "gatherer_folders":
            home[field]["folders"].append({"id": len(home[field]["folders"]) + 1, "parent": None,
                                           "name": self.name("folder")})
        elif field == "places":
            home[field][self.name("group")] = {"in": self.name("group"), "folder": None}
        elif field == "harness_default":
            home[field] = self.rnd.choice(["claude", "codex"])
        elif field == "app_requests":
            if home[field] and self.rnd.random() < 0.5:
                home[field].pop()
            else:
                home[field].append({"id": self.name("request"), "actor": "c", "gatherer": None, "op": "install",
                                    "args": {}, "about": {"name": "notes"}, "state": "asked", "said": "", "at": 1})
        elif field == "app_groups":
            if home[field] and self.rnd.random() < 0.3:
                del home[field][self.rnd.choice(list(home[field]))]
            elif home[field] and self.rnd.random() < 0.5:
                home[field][self.rnd.choice(list(home[field]))] = self.name("group")
            else:
                home[field][self.name("instance")] = self.name("group")
        else:
            home[field] = not home[field]

    def requests(self, home):
        """An agent's asking to install an app: one more, one answered, one gone -- the records of a list, by id."""
        what, asked = self.rnd.random(), home["app_requests"]
        if what < 0.5 or not asked:
            asked.insert(0, {"id": self.name("request"), "actor": "c", "gatherer": None, "op": "install", "args": {},
                             "about": {"name": "notes"}, "state": "asked", "said": "", "at": 1})
        elif what < 0.7:
            records = [x for x in asked if isinstance(x, dict)]
            if records:
                self.rnd.choice(records)["state"] = self.rnd.choice(["approved", "declined"])
        else:
            asked.pop(self.rnd.randrange(len(asked)))

    def instances(self, home):
        """The open apps: one opened, one renamed, an agent attached or detached, one moved to another group, one
        closed -- the records of a map, by id."""
        held, groups, what = home.setdefault("instances", {}), _groups(home), self.rnd.random()
        if what < 0.35 or not held:
            iid = self.name("inst")
            group = self.rnd.choice(groups)["name"] if groups else "demo"
            held[iid] = {"id": iid, "app": self.rnd.choice(["notes", "files"]), "gatherer": group, "folder": None,
                         "title": "Notes", "data": {}, "name": "", "attached": []}
        elif what < 0.55:
            self.rnd.choice(list(held.values()))["name"] = self.name("named")
        elif what < 0.75:
            inst = self.rnd.choice(list(held.values()))
            inst["attached"] = [] if inst["attached"] else [self.name("channel")]
        elif what < 0.85 and groups:
            self.rnd.choice(list(held.values()))["gatherer"] = self.rnd.choice(groups)["name"]
        else:
            del held[self.rnd.choice(list(held))]

    def harnesses(self, home):
        info = home["harness_info"]
        if info and self.rnd.random() < 0.7:
            info[self.rnd.choice(list(info))]["label"] = self.name("label")
        elif info and self.rnd.random() < 0.5:
            del info[self.rnd.choice(list(info))]
        else:
            info[self.name("harness")] = {"label": "New", "mark": None, "runs": False}

    def reordered(self, home):
        """A record's own fields in another order: one moved to the end (seldom: a record changed whole)."""
        if self.rnd.random() < 0.6:
            return
        records = [home] + _groups(home) + [a for _, a in _agents(home)]
        r = self.rnd.choice(records)
        if r:
            field = self.rnd.choice(list(r))
            r[field] = r.pop(field)

    def unkeyable(self, home):
        """Seldom, a list that can't be keyed: two agents of one channel, an app request that is no record, two groups
        of one name; or one such made whole again."""
        what = self.rnd.random()
        groups = [g for g in _groups(home) if isinstance(g.get("agents"), list)]
        if what < 0.2 and groups and any(g["agents"] for g in groups):
            g = self.rnd.choice([g for g in groups if g["agents"]])
            g["agents"].append(copy.deepcopy(g["agents"][0]))
        elif what < 0.3:
            home["app_requests"].append("not a request")
        elif what < 0.35 and home["gatherers"]:
            home["gatherers"].append(copy.deepcopy(home["gatherers"][0]))
        else:
            self.repaired(home)

    def repaired(self, home):
        seen_names = set()
        home["gatherers"] = [g for g in home["gatherers"] if isinstance(g, dict) and g["name"] not in seen_names
                             and not seen_names.add(g["name"])]
        for g in home["gatherers"]:
            if isinstance(g.get("agents"), list):
                channels = set()
                g["agents"] = [a for a in g["agents"] if a["channel"] not in channels and not channels.add(a["channel"])]
        home["app_requests"] = [r for r in home["app_requests"] if isinstance(r, dict)]

    STEPS = [agent_field, agent_field, agent_field, agent_field, agent_optional, agent_new, agent_gone, agent_moved,
             agents_shuffled, group_new, group_gone, groups_shuffled, group_field, notices, notices, folders, tasks,
             looks, looks, saved, own_field, own_field, requests, instances, harnesses, reordered, unkeyable,
             repaired]


def homes_from(start: dict, seed: int, count: int) -> list:
    """`count` homes after `start`, each the last changed at random (`Changer`)."""
    changer, homes = Changer(seed), [start]
    for _ in range(count):
        homes.append(json_copy(changer.changed(homes[-1])))
    return homes


# ---------------------------------------------------------------------------------------------- the tests

class HomesTest(unittest.TestCase):
    """Built once: the browser tests' home."""

    @classmethod
    def setUpClass(cls):
        cls.web = read_web_home()

    def home(self) -> dict:
        return copy.deepcopy(self.web)

    def round_trip(self, old, new):
        """`apply(old, diff(old, new))` is `new` -- its lists in their order, and the fields of a record whose fields
        came or went in theirs -- the changes as JSON sends them; `old` unchanged."""
        before = json.dumps(old)
        changes = json_copy(diff(old, new))
        got = apply(old, changes)
        self.assertEqual(got, new)
        self.assertEqual(json.dumps(old), before)
        return changes, got


class DiffApplyTest(HomesTest):
    def test_the_same_home_has_no_changes(self):
        self.assertEqual(diff(self.web, self.home()), [])
        self.assertIs(apply(self.web, []), self.web)

    def agent(self, home, n=0):
        return home["gatherers"][0]["agents"][n]

    def test_an_agent_changed_is_its_fields_alone(self):
        new = self.home()
        self.agent(new)["status"] = "running"
        self.agent(new)["last"] = 1790877700.5
        del self.agent(new)["asking"]
        changes, got = self.round_trip(self.web, new)
        rid = ["demo", self.agent(new)["channel"]]
        self.assertEqual(changes, [{"kind": "agent", "id": rid, "set": {"status": "running", "last": 1790877700.5},
                                    "unset": ["asking"]}])
        self.assertIs(self.agent(got, 1), self.agent(self.web, 1))                  # the other agent kept as it was
        self.assertIs(got["harness_info"], self.web["harness_info"])

    def test_an_agent_new_is_put_and_its_group_lists_it(self):
        new = self.home()
        a = dict(self.agent(new), channel="c-new", session={"session_id": "c-new"})
        new["gatherers"][0]["agents"].insert(1, a)
        changes, got = self.round_trip(self.web, new)
        channels = [x["channel"] for x in new["gatherers"][0]["agents"]]
        self.assertEqual(changes, [{"kind": "group", "id": ["demo"], "set": {"agents": channels}},
                                   {"kind": "agent", "id": ["demo", "c-new"], "put": a}])
        self.assertIs(self.agent(got, 0), self.agent(self.web, 0))
        self.assertIs(self.agent(got, 2), self.agent(self.web, 1))

    def test_an_agent_gone_is_deleted_and_its_group_lists_it_no_more(self):
        new = self.home()
        gone = new["gatherers"][0]["agents"].pop(0)
        changes, _ = self.round_trip(self.web, new)
        self.assertEqual(changes, [{"kind": "group", "id": ["demo"], "set": {"agents": [self.agent(new)["channel"]]}},
                                   {"kind": "agent", "id": ["demo", gone["channel"]], "delete": True}])

    def test_agents_reordered_are_their_keys_alone(self):
        new = self.home()
        new["gatherers"][0]["agents"].reverse()
        changes, got = self.round_trip(self.web, new)
        self.assertEqual([c["kind"] for c in changes], ["group"])
        self.assertIs(self.agent(got, 0), self.agent(self.web, 1))

    def test_a_field_new_in_its_place_or_one_reordered_puts_the_record_whole(self):
        new = self.home()
        a = self.agent(new)
        new["gatherers"][0]["agents"][0] = {"channel": a["channel"], "session": {"session_id": "s"},
                                            **{k: v for k, v in a.items() if k != "channel"}}
        changes, _ = self.round_trip(self.web, new)
        self.assertEqual(changes, [{"kind": "agent", "id": ["demo", a["channel"]],
                                    "put": new["gatherers"][0]["agents"][0]}])
        new = self.home()
        self.agent(new)["session"] = {"session_id": "s"}                            # new, last: its fields set
        changes, _ = self.round_trip(self.web, new)
        self.assertEqual(changes, [{"kind": "agent", "id": ["demo", a["channel"]],
                                    "set": {"session": {"session_id": "s"}}}])

    def test_the_home_s_own_fields_and_its_maps(self):
        new = self.home()
        new["now"] += 2
        new["titles"] = {"demo": "Demo"}
        new["seen"] = {"demo": {self.agent(new)["channel"]: 5}}                    # none kept, then one
        new["app_groups"] = {"i1": "demo"}
        changes, _ = self.round_trip(self.web, new)
        self.assertEqual(changes, [
            {"kind": "home", "id": [], "set": {"now": new["now"], "titles": {"demo": "Demo"}, "seen": ["demo"],
                                               "app_groups": ["i1"]}},
            {"kind": "seen", "id": ["demo"], "put": new["seen"]["demo"]},
            {"kind": "app_group", "id": ["i1"], "put": "demo"}])
        then = copy.deepcopy(new)
        then["seen"]["demo"]["other"] = 6
        changes, _ = self.round_trip(new, then)
        self.assertEqual(changes, [{"kind": "seen", "id": ["demo"], "set": {"other": 6}}])
        then["seen"] = None
        changes, _ = self.round_trip(new, then)
        self.assertEqual(changes, [{"kind": "home", "id": [], "set": {"seen": None}},
                                   {"kind": "seen", "id": ["demo"], "delete": True}])

    def test_notices_folders_and_tasks_are_records_of_their_own(self):
        old = self.home()
        old["gatherers"][0]["apps"] = {"i1": {"app": "notes", "notices": [{"id": "n1", "title": "a"},
                                                                          {"id": "n2", "title": "b"}], "last": 2}}
        old["folders"] = {"demo": {"folders": [{"id": 1, "parent": None, "name": "x"}], "filed": {}}}
        old["tasks"] = {"demo": {"tasks": [{"id": 1, "name": "t"}], "tasked": {}}}
        new = copy.deepcopy(old)
        new["gatherers"][0]["apps"]["i1"]["notices"][1]["title"] = "B"
        new["folders"]["demo"]["folders"][0]["name"] = "X"
        new["tasks"]["demo"]["tasks"].append({"id": 2, "name": None})
        changes, _ = self.round_trip(old, new)
        self.assertEqual(changes, [{"kind": "notice", "id": ["demo", "i1", "n2"], "set": {"title": "B"}},
                                   {"kind": "folder", "id": ["demo", 1], "set": {"name": "X"}},
                                   {"kind": "tasks", "id": ["demo"], "set": {"tasks": [1, 2]}},
                                   {"kind": "task", "id": ["demo", 2], "put": {"id": 2, "name": None}}])

    def test_what_can_t_be_keyed_changes_whole(self):
        new = self.home()
        new["gatherers"][0]["agents"].append(copy.deepcopy(self.agent(new)))       # two of one channel
        changes, _ = self.round_trip(self.web, new)
        self.assertEqual(changes, [{"kind": "group", "id": ["demo"], "put": new["gatherers"][0]}])
        then = copy.deepcopy(new)
        then["gatherers"][0]["last"] = 3
        changes, _ = self.round_trip(new, then)                                     # still: whole
        self.assertEqual([("put" in c, c["kind"]) for c in changes], [(True, "group")])
        new = self.home()
        new["gatherers"].append(copy.deepcopy(new["gatherers"][0]))                 # two groups of one name
        changes, _ = self.round_trip(self.web, new)
        self.assertEqual(changes, [{"kind": "home", "id": [], "put": new}])

    def test_homes_made_at_random_from_the_browser_tests_home(self):
        kinds = set()
        for seed in range(40):
            homes = homes_from(self.home(), seed, 25)
            rnd = random.Random(seed)
            pairs = list(zip(homes, homes[1:])) + [tuple(rnd.sample(homes, 2)) for _ in range(10)]
            for old, new in pairs:
                with self.subTest(seed=seed):
                    changes, got = self.round_trip(old, new)
                    kinds.update(c["kind"] for c in changes)
                    self.assertEqual(diff(got, new), [])
        self.assertEqual(kinds, {k["kind"] for k in table()})                       # every kind among them

    def test_a_stream_that_follows_some_fields_alone_is_sent_their_changes_alone(self):
        """sync's topics.py (home.watch's `topics`): the changes every stream shares, cut to some of the home's fields,
        make the home of those fields the next one's, exactly -- and touch nothing else."""
        followed = [["gatherers"], ["instances", "titles"], ["tasks", "seen", "saved"], ["app_requests"],
                    ["harness_info", "app_groups", "folders"], ["now"]]
        for seed in range(20):
            homes = homes_from(self.home(), seed, 20)
            for old, new in zip(homes, homes[1:]):
                changes = diff(old, new)
                for topics in followed:
                    with self.subTest(seed=seed, topics=topics):
                        cut = sync.changes_of(changes, topics)
                        self.assertEqual(json.dumps(apply(sync.home_of(old, topics), cut), sort_keys=True),
                                         json.dumps(sync.home_of(new, topics), sort_keys=True))
                        self.assertTrue(all(c["kind"] == "home" or sync.topics.topic(c["kind"]) in topics
                                            for c in cut))

    def test_what_no_change_reached_is_kept(self):
        """Each group and agent no change names, nor any record under it, the same object as before."""
        homes, kept = [homes_from(self.home(), seed, 30) for seed in range(5)], 0
        for old, new in (pair for h in homes for pair in zip(h, h[1:])):
            changes = diff(old, new)
            got = apply(old, changes)
            if any(c["kind"] == "home" and "put" in c for c in changes):
                continue                                                            # the home whole: nothing kept
            named = [c["id"] for c in changes if c["kind"] in ("group", "agent", "app", "notice")]
            groups = {g["name"]: g for g in old["gatherers"]}
            for g in got["gatherers"]:
                was = groups.get(g["name"])
                if was is None or any(rid[0] == g["name"] for rid in named if len(rid) == 1):
                    continue
                if not any(rid[0] == g["name"] for rid in named):
                    self.assertIs(g, was)
                agents = {a["channel"]: a for a in was.get("agents") or []}
                if len(agents) < len(was.get("agents") or []):
                    continue                                                        # two of one channel: whole
                for a in g.get("agents") or []:
                    if a["channel"] in agents and [g["name"], a["channel"]] not in named:
                        self.assertIs(a, agents[a["channel"]])
                        kept += 1
        self.assertGreater(kept, 100)

    def test_changes_that_don_t_fit_are_refused(self):
        rid = ["demo", self.agent(self.web)["channel"]]
        for changes in ([{"kind": "agent", "id": ["demo", "none"], "set": {"status": "idle"}}],     # no such agent
                        [{"kind": "nope", "id": [], "set": {}}],
                        [{"kind": "agent", "id": ["demo"], "set": {}}],                            # its id too short
                        [{"kind": "agent", "id": rid, "set": {}}, {"kind": "agent", "id": rid, "put": {}}],
                        [{"kind": "agent", "id": rid, "put": {}, "set": {}}],
                        [{"kind": "agent", "id": rid}],
                        [{"kind": "group", "id": ["demo"], "set": {"agents": [rid[1]]}},           # deleted, listed
                         {"kind": "agent", "id": rid, "delete": True}],
                        [{"kind": "group", "id": ["demo"], "set": {"agents": ["nope"]}}],          # listed, never put
                        [{"kind": "group", "id": ["demo"], "set": {"agents": [rid[1], rid[1]]}}],
                        [{"kind": "group", "id": ["demo"], "set": {"agents": [rid[1]]}},           # not listed, changed
                         {"kind": "agent", "id": ["demo", self.agent(self.web, 1)["channel"]], "set": {"x": 1}}],
                        [{"kind": "home", "id": [], "delete": True}],
                        [{"kind": "home", "id": [], "set": {"gatherers": "demo"}}],
                        "not a list"):
            with self.subTest(changes=changes), self.assertRaises(PatchError):
                apply(self.web, changes)

    def test_only_the_time_read_is_quiet(self):
        new = self.home()
        new["now"] += 15
        self.assertTrue(quiet(diff(self.web, new)))
        self.assertTrue(quiet([]))
        new["titles"] = {"demo": "x"}
        self.assertFalse(quiet(diff(self.web, new)))


class VersionTest(HomesTest):
    def test_a_read_s_changes_from_another_made_once_for_every_stream_at_that_base(self):
        first = Version(4, self.web)
        changed = self.home()
        changed["gatherers"][0]["agents"][0]["status"] = "running"
        then = Version(5, changed)
        with unittest.mock.patch.object(sync.versions, "diff", wraps=sync_patch.diff) as made:
            got = [then.since(first) for _ in range(3)]
        self.assertEqual(made.call_count, 1)
        self.assertIs(got[0], got[2])
        self.assertEqual(apply(first.home, got[0]), then.home)

    def test_a_read_is_its_home_as_json_has_it(self):
        got = Version(1, {"a": (1, 2), "b": {3: "x"}})
        self.assertEqual(got.home, {"a": [1, 2], "b": {"3": "x"}})


def shortened(home: dict) -> dict:
    """The home with its long words cut, and two harnesses' info of all: what the page's cases need of it, kept
    small."""
    def cut(value):
        if isinstance(value, str):
            return value[:40]
        if isinstance(value, list):
            return [cut(v) for v in value]
        if isinstance(value, dict):
            return {k: cut(v) for k, v in value.items()}
        return value
    home = cut(home)
    home["harness_info"] = {k: v for k, v in home["harness_info"].items() if k in ("claude", "codex")}
    return home


class FixturesTest(HomesTest):
    """The cases `applyHomePatch` is tested on (frontend/packages/protocol/src/home-patch.test.ts): homes, the changes
    between pairs of them, changes each home refuses, and the kinds of records -- as `diff` makes them now."""

    def cases(self) -> dict:
        start = shortened(self.home())
        homes = homes_from(start, 2026, 12)
        cases = [{"name": f"made at random, step {i}", "old": i, "new": i + 1} for i in range(len(homes) - 1)]
        rnd = random.Random(11)
        cases += [{"name": f"made at random, {a} to {b}", "old": a, "new": b}
                  for a, b in (rnd.sample(range(len(homes)), 2) for _ in range(6))]
        made = []

        def by_hand(name, change):
            new = copy.deepcopy(start)
            change(new)
            homes.append(new)
            cases.append({"name": name, "old": 0, "new": len(homes) - 1})
            made.append(new)
        agents = lambda h: h["gatherers"][0]["agents"]                     # noqa: E731
        by_hand("the same", lambda h: None)
        by_hand("an agent's fields", lambda h: agents(h)[0].update(status="running", last=5))
        by_hand("an agent new", lambda h: agents(h).insert(1, dict(agents(h)[0], channel="c-new")))
        by_hand("an agent gone", lambda h: agents(h).pop(0))
        by_hand("agents reordered", lambda h: agents(h).reverse())
        by_hand("a field reordered", lambda h: agents(h)[0].update(channel=agents(h)[0].pop("channel")))
        by_hand("two of one channel", lambda h: agents(h).append(copy.deepcopy(agents(h)[0])))
        by_hand("two groups of one name", lambda h: h["gatherers"].append(copy.deepcopy(h["gatherers"][0])))
        by_hand("looks kept", lambda h: h.update(seen={"demo": {agents(h)[0]["channel"]: 5}}))
        by_hand("numbered folders", lambda h: h.update(folders={"demo": {"folders": [{"id": 2, "name": "b"},
                                                                                     {"id": 1, "name": "a"}],
                                                                         "filed": {"x": 1, "10": 2}}}))
        refused = [
            {"name": "no such agent", "home": 0,
             "changes": [{"kind": "agent", "id": ["demo", "none"], "set": {"status": "idle"}}]},
            {"name": "no such kind", "home": 0, "changes": [{"kind": "nope", "id": [], "set": {}}]},
            {"name": "an id too short", "home": 0, "changes": [{"kind": "agent", "id": ["demo"], "set": {}}]},
            {"name": "listed, never put", "home": 0,
             "changes": [{"kind": "group", "id": ["demo"], "set": {"agents": ["nope"]}}]},
            {"name": "deleted, and listed", "home": 0,
             "changes": [{"kind": "group", "id": ["demo"], "set": {"agents": [agents(start)[0]["channel"]]}},
                         {"kind": "agent", "id": ["demo", agents(start)[0]["channel"]], "delete": True}]},
            {"name": "changed twice", "home": 0,
             "changes": [{"kind": "agent", "id": ["demo", agents(start)[0]["channel"]], "set": {"x": 1}},
                         {"kind": "agent", "id": ["demo", agents(start)[0]["channel"]], "set": {"y": 1}}]},
            {"name": "put and set", "home": 0,
             "changes": [{"kind": "agent", "id": ["demo", agents(start)[0]["channel"]], "put": {}, "set": {}}]},
            {"name": "the home deleted", "home": 0, "changes": [{"kind": "home", "id": [], "delete": True}]},
            {"name": "the agents not keys", "home": 0,
             "changes": [{"kind": "group", "id": ["demo"], "set": {"agents": "demo"}}]},
        ]
        return {"kinds": table(), "homes": homes,
                "cases": [dict(c, changes=json_copy(diff(homes[c["old"]], homes[c["new"]]))) for c in cases],
                "refused": refused}

    def test_the_page_s_cases_are_what_diff_makes_now(self):
        if os.environ.get("GALAXIA_WRITE_FIXTURES"):
            os.makedirs(os.path.dirname(FIXTURES), exist_ok=True)
            with open(FIXTURES, "w", encoding="utf-8") as fh:
                json.dump(self.cases(), fh)
                fh.write("\n")
        with open(FIXTURES, encoding="utf-8") as fh:
            got = json.load(fh)
        self.assertEqual(got["kinds"], table(), "the kinds changed: GALAXIA_WRITE_FIXTURES=1 writes the cases again")
        for case in got["cases"]:
            old, new = got["homes"][case["old"]], got["homes"][case["new"]]
            with self.subTest(case=case["name"]):
                self.assertEqual(json_copy(diff(old, new)), case["changes"],
                                 "diff changed: GALAXIA_WRITE_FIXTURES=1 writes the cases again")
                self.assertEqual(apply(old, case["changes"]), new)
        for case in got["refused"]:
            with self.subTest(case=case["name"]), self.assertRaises(PatchError):
                apply(got["homes"][case["home"]], case["changes"])


if __name__ == "__main__":
    unittest.main()
