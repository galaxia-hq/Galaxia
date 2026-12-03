"""NOTIFICATIONS an app sends the user (app_notices.py, Host.notify; the platform's app_host.py, api/apps.py,
views/home.py's `open_notices`): what one may say, which are open from an instance's records -- as an agent's `asked`
is until its `ask_settled` -- the host's checks (the `notify` capability), its records, the routes, an app in its own
process sending one, the page told as each is written, and no agent ever shown one."""
import json
import os
import sys
import tempfile
import threading
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.context.store import operations as store  # noqa: E402
from application_layer.server import app_host, server  # noqa: E402
from application_layer.server.views import home as views_home  # noqa: E402
from galaxia.agents import log as agent_log
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia_interface import manifest  # noqa: E402
from application_layer.server.app_backend import AppError  # noqa: E402
from application_layer.server import app_notices as notices  # noqa: E402
from channels import ch  # noqa: E402
from test_platform_app_host import BACKEND, NOTES, ROOT, HostBase, insert_here, write_app  # noqa: E402

BELL = NOTES.replace('name = "notes"', 'name = "bell"').replace('label = "Notes"', 'label = "Bell"').replace(
    "notes.added", "bell.added").replace('reads = ["user_message"]', 'reads = ["user_message"]\nnotify = true').replace(
    "[[events]]", """[[tools]]
name = "ring"
description = "Notify the user."
input_schema = { type = "object", properties = { title = { type = "string" } } }

[[tools]]
name = "hush"
description = "Clear a notification."
input_schema = { type = "object", properties = { which = { type = "string" } } }

[[events]]""")

#: A backend that notifies the user from a tool call ("ring") and clears one ("hush") -- run in its own process too.
BELL_BACKEND = BACKEND.replace("notes.added", "bell.added").replace('''        raise AppError("no such tool")''', '''        if tool == "ring":
            return ToolResult.text(self.host.notify(instance, args["title"], args.get("text", ""), args.get("key"),
                                                    args.get("show", ["ag"]), args.get("where")))
        if tool == "hush":
            self.host.clear_notice(instance, args["which"])
            return ToolResult.text("hushed")
        raise AppError("no such tool")''')
assert BELL_BACKEND != BACKEND

FAR_BELL = BELL.replace('name = "bell"', 'name = "far_bell"').replace(
    'python = "backend:NotesApp"', 'command = ["python", "-m", "backend"]'
).replace("bell.added", "far_bell.added")

#: The same tools in a process of its own, written with galaxia_app: its notices.* calls over its stdin and stdout.
FAR_BELL_BACKEND = '''
from galaxia_app import connect


def setup(galaxia):
    galaxia.tools.handle("ring", lambda here, args, caller: here.notices.send(
        args["title"], args.get("text", ""), args.get("key"), args.get("show", ["ag"]), args.get("where")))
    galaxia.tools.handle("hush", lambda here, args, caller: here.notices.clear(args["which"]) or "hushed")


if __name__ == "__main__":
    galaxia = connect()
    setup(galaxia)
    galaxia.run()
'''


def listed_groups():
    """The home's groups as the page lists them, each with its apps' open notifications (`apps`: views/home.py's, read
    whole)."""
    api = LocalAgentAPI(AgentParts(sessions=None, hub=None))
    got = api.home_agents()
    return views_home.assembled(got, views_home.notices_of(api, got))["gatherers"]


class MadeTest(unittest.TestCase):
    """What one may say, as the host checks it before recording it."""

    def test_a_title_one_line_each_and_show_where_it_pops_up(self):
        got = notices.made("  New message\nfrom Leo ", "a\n\nline", key="dm:leo", show=["system", "ag"], where={"c": "D1"})
        self.assertEqual((got["title"], got["text"], got["key"], got["show"], got["where"]),
                         ("New message from Leo", "a line", "dm:leo", ["ag", "system"], {"c": "D1"}))
        self.assertEqual(len(got["id"]), 12)
        self.assertEqual(notices.made("x")["show"], ["ag"])                 # popped up in the platform, by default
        self.assertEqual(notices.made("x", show=["system"])["show"], ["system"])
        self.assertEqual(notices.made("x", show=())["show"], [])             # quiet: only listed
        self.assertTrue(notices.made("t" * 500)["title"].endswith("…"))
        self.assertEqual(len(notices.made("t" * 500)["title"]), manifest.NOTICE_TITLE_CHARS)

    def test_what_is_refused(self):
        for args, says in [(("",), "a title"), ((None,), "a title"), ((5,), "title is text"),
                           (("t", "", None, ["loud"]), "show is some of"), (("t", "", "", ["ag"]), "a key is text"),
                           (("t", "", None, ["ag"], {"x": "y" * 5000}), "at most"),
                           (("t", "", None, ["ag"], {1, 2}), "where is JSON")]:
            with self.subTest(args=args), self.assertRaises(AppError) as ctx:
                notices.made(*args)
            self.assertIn(says, str(ctx.exception))

    def test_settled_by_its_id_or_by_a_key(self):
        self.assertEqual(notices.settled("0123456789ab", "cleared"), {"id": "0123456789ab", "how": "cleared"})
        self.assertEqual(notices.settled("dm:leo", "dismissed"), {"key": "dm:leo", "how": "dismissed"})
        with self.assertRaises(AppError):
            notices.settled("  ", "cleared")


class StillOpenTest(unittest.TestCase):
    """Which are open, from an instance's records in order: as an agent's `asked` until its `ask_settled`."""

    def n(self, id_, key=None, at=1.0):
        return ("app_notified", "i1", {"id": id_, "key": key, "title": f"t{id_}", "text": "", "show": ["ag"],
                                       "where": None, "at": at})

    def test_settled_replaced_closed(self):
        open_ = notices.still_open([self.n("a"), self.n("b", "k", 2.0), self.n("c", "k", 3.0), self.n("d", at=4.0),
                                    ("app_notice_settled", "i1", {"id": "a", "how": "cleared"})])
        self.assertEqual([x["id"] for x in open_["i1"]], ["c", "d"])          # b's place taken by c, of its key
        self.assertEqual(notices.newest(open_["i1"]), 4.0)
        by_key = notices.still_open([self.n("b", "k"), self.n("e", "k2"), ("app_notice_settled", "i1", {"key": "k"})])
        self.assertEqual([x["id"] for x in by_key["i1"]], ["e"])
        self.assertEqual(notices.still_open([self.n("a"), ("app_closed", "i1", {})]), {})
        self.assertEqual(notices.still_open([self.n("a"), ("app_notice_settled", "i1", {"id": "a"})]), {})
        self.assertEqual(notices.newest([]), None)


class KeptTest(unittest.TestCase):
    """The open notifications the server keeps between reads of the home (app_notices.py's `Kept`): each group's the
    same as its records read whole (`open_notices` of the group's instances', placed as their records say), from what
    was written since -- one call a read of the home's one database, from the newest row read -- and read again from
    the start once the database was made again. Its homes: two folders of its own, each with a log."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h, self.another = (os.path.join(self.tmp.name, n) for n in ("h", "another"))
        for home in (self.h, self.another):
            os.makedirs(home)
            open(os.path.join(home, "log.db"), "w").close()

    class Agents:
        """AgentAPI's `app_events` over records in memory, each read asked counted."""

        def __init__(self):
            self.rows, self.asked, self.stored = [], [], 0

        def add(self, kind, inst, payload, app="bell"):
            from galaxia.agents.protocols.agent_api import Event
            self.stored += 1                                # (when it was stored: later than any before, as ag's)
            self.rows.append(Event(row=len(self.rows) + 1, type=kind, at=f"2026-11-27T00:{self.stored:05d}",
                                   agent=None, text=None, payload=payload, properties={"app": app, "instance": inst}))

        def app_events(self, group, types, after=0, **_):
            self.asked.append((group, after))
            return [e for e in self.rows if e.row > after and e.type in types]

    def notice(self, id_, key=None):
        return {"id": id_, "key": key, "title": f"t{id_}", "text": "", "show": ["ag"], "where": None, "at": float(len(id_))}

    def opened(self, inst, group):
        return {"instance": {"id": inst, "app": "bell", "gatherer": group}, "by": "user"}

    def expected(self, rows, group):
        """Each group's apps' open notifications, as its records read whole say (views/home.py's `open_notices` of the
        records of its instances, placed as placement.py places them)."""
        where = {}
        for e in rows:
            inst = e.properties["instance"]
            if e.type == "app_opened":
                where[inst] = e.payload["instance"]["gatherer"]
            elif e.type == "app_regrouped" and inst in where:
                where[inst] = e.payload["group"]
        mine = [{"type": e.type, "app": e.properties["app"], "instance": e.properties["instance"], "payload": e.payload}
                for e in rows if e.type in views_home.NOTICE_RECORDS and where.get(e.properties["instance"]) == group]
        return views_home.open_notices(mine)

    def home(self, merged=True):
        """The agent layer's home: groups g and h, and `new`, whose log it could not read (its `error`)."""
        return {"home": self.h, "merged": merged, "gatherers": [{"name": "g"}, {"name": "h"},
                                                                {"name": "new", "error": "database is locked"}]}

    def test_no_log_none_read(self):
        """A home with no log yet (before its first event): no group's log read, nothing asked."""
        agents, kept = self.Agents(), notices.Kept()
        kept.read(agents, dict(self.home(), home=os.path.join(self.tmp.name, "none")))
        self.assertEqual((agents.asked, notices.logs_read(dict(self.home(), home="/none"))), ([], []))
        self.assertEqual(notices.logs_read(self.home()), ["g", "h"])

    def test_the_same_as_every_record_read_whole_from_what_was_written_since(self):
        agents, kept = self.Agents(), notices.Kept()
        steps = [
            [("app_opened", "i1", self.opened("i1", "g")), ("app_opened", "i2", self.opened("i2", "h")),
             ("app_notified", "i1", self.notice("a")), ("app_notified", "i2", self.notice("b", "k"))],
            [("app_notified", "i1", self.notice("cc", "k")), ("app_notice_settled", "i1", {"id": "a"})],
            [],                                                # nothing written: nothing read but the newest row
            [("app_notified", "i2", self.notice("dd", "k")), ("app_regrouped", "i1", {"group": "h", "was": "g"})],
            [("app_notified", "i1", self.notice("eee")), ("app_closed", "i2", {}), ("app_named", "i1", {"name": "x"})],
            [("app_notified", "i3", self.notice("f"))],        # an instance never opened: in no group
        ]
        for n, step in enumerate(steps):
            read = max((e.row for e in agents.rows if e.type in notices.KEPT_TYPES), default=0)
            for kind, inst, payload in step:
                agents.add(kind, inst, payload)
            agents.asked.clear()
            kept.read(agents, self.home())
            for group in ("g", "h", "new"):
                with self.subTest(step=n, group=group):
                    self.assertEqual(kept.of(group), self.expected(agents.rows, group))
            self.assertEqual(agents.asked, [("g", read - 1 if read else 0)])   # one call: from the newest row read on
        self.assertEqual(list(kept.of("h")), ["i1"])
        self.assertEqual([x["id"] for x in kept.of("h")["i1"]["notices"]], ["cc", "eee"])

    def test_a_database_made_again_is_read_from_its_start(self):
        agents, kept = self.Agents(), notices.Kept()
        agents.add("app_opened", "i1", self.opened("i1", "g"))
        agents.add("app_notified", "i1", self.notice("a"))
        kept.read(agents, self.home())
        self.assertEqual(list(kept.of("g")), ["i1"])
        agents.rows = []                                       # made again: another first row
        agents.add("app_opened", "i9", self.opened("i9", "g"))
        agents.add("app_notified", "i9", self.notice("z"))
        agents.add("app_notified", "i9", self.notice("y"))
        kept.read(agents, self.home())
        self.assertEqual(kept.of("g"), self.expected(agents.rows, "g"))
        self.assertEqual(list(kept.of("g")), ["i9"])

    def test_another_home_is_read_from_its_start_and_a_failed_read_keeps_what_was_read(self):
        agents, kept = self.Agents(), notices.Kept()
        agents.add("app_opened", "i1", self.opened("i1", "g"))
        agents.add("app_notified", "i1", self.notice("a"))
        kept.read(agents, self.home())
        agents.asked.clear()
        kept.read(agents, dict(self.home(), home=self.another))
        self.assertEqual(agents.asked, [("g", 0)])
        self.assertEqual(list(kept.of("g")), ["i1"])

        home = dict(self.home(), home=self.another, now=0)

        class Away:
            def home_agents(self):
                return home

            def app_events(self, *a, **k):
                raise RuntimeError("the daemon went away")
        with unittest.mock.patch.object(views_home.avatars, "assign", side_effect=lambda h: h):
            listed = views_home.home(Away(), kept)                 # listed all the same, as last read
        self.assertEqual(list(next(g for g in listed["gatherers"] if g["name"] == "g")["apps"]), ["i1"])

    def test_a_home_of_a_database_for_each_group_reads_each_group_s(self):
        agents, kept = self.Agents(), notices.Kept()
        agents.add("app_notified", "i1", self.notice("a"))       # in g's own database: g's, opened there or not

        def app_events(group, types, after=0, **_):
            agents.asked.append((group, after))
            return [e for e in agents.rows if e.row > after] if group == "g" else []
        agents.app_events = app_events
        kept.read(agents, self.home(merged=False))
        self.assertEqual(sorted(agents.asked), [("g", 0), ("h", 0)])   # each group with a log read
        self.assertEqual([x["id"] for x in kept.of("g")["i1"]["notices"]], ["a"])
        self.assertEqual(kept.of("h"), {})
        kept.open["i2"], kept.where["i2"], kept.read_to["h"] = [{"id": "x", "at": 1.0}], "h", (5, "app_notified", "t")
        kept.read(agents, self.home(merged=False))               # h's database made again: h's forgotten, not g's
        self.assertEqual((kept.of("h"), [x["id"] for x in kept.of("g")["i1"]["notices"]]), ({}, ["a"]))


class HostTest(HostBase):
    """The host's checks, its records, what the home reads of them, and the page told."""

    def setUp(self):
        super().setUp()
        write_app(self.apps_dir, "bell", BELL, BELL_BACKEND)
        self.host.find()
        self.told = []
        self.host.told = self.told.append
        self.i = self.host.open("bell", "g", self.folder)
        self.host.attach("g", self.i.id, "c1")

    def open_now(self):
        self.host.flush()
        got = LocalAgentAPI(AgentParts(sessions=None, hub=None)).app_events("g", views_home.NOTICE_RECORDS)
        return views_home.open_notices([{"type": e.type, "app": e.properties.get("app"),
                                         "instance": e.properties.get("instance"),
                                         "payload": e.payload if isinstance(e.payload, dict) else None} for e in got])

    def test_only_an_app_asking_notify_may(self):
        notes = self.host.open("notes", "g", self.folder)
        with self.assertRaises(AppError) as ctx:
            self.host.notify("notes", notes, "hello")
        self.assertIn("capabilities.notify", str(ctx.exception))
        with self.assertRaises(AppError):
            self.host.notify("notes", self.i, "not its instance")
        self.assertEqual(manifest.Manifest.__dataclass_fields__["capabilities"].default_factory().notify, False)
        self.assertIn(manifest.CAPABILITIES["notify"], self.host.hosted("bell").manifest.capabilities.asked())

    def test_sent_open_until_settled_and_the_page_told(self):
        bound = app_host.Bound(self.host, "bell")
        first = bound.notify(self.i, "Build failed", "3 tests", key="build", where={"run": 7})
        got = self.open_now()
        self.assertEqual(list(got), [self.i.id])
        self.assertEqual(got[self.i.id]["app"], "bell")
        n = got[self.i.id]["notices"][0]
        self.assertEqual((n["id"], n["title"], n["text"], n["where"], n["show"]), (first, "Build failed", "3 tests",
                                                                                   {"run": 7}, ["ag"]))
        self.assertEqual(got[self.i.id]["last"], n["at"])
        self.assertIn("g", self.told)                                      # written: the page told
        again = bound.notify(self.i, "Build failed again", key="build")    # its key: in the first one's place
        self.assertEqual([x["id"] for x in self.open_now()[self.i.id]["notices"]], [again])
        other = bound.notify(self.i, "Deploy done")
        bound.clear_notice(self.i, "build")                                # cleared by the app, by its key
        self.assertEqual([x["id"] for x in self.open_now()[self.i.id]["notices"]], [other])
        self.host.settle_notice("g", self.i.id, other, by="user")          # dismissed by the user
        self.assertEqual(self.open_now(), {})
        settled = self.host.read("bell", self.i, ["app_notice_settled"])
        self.assertEqual([(e["payload"].get("key") or e["payload"].get("id"), e["payload"]["how"], e["payload"]["by"])
                          for e in settled], [("build", "cleared", "app"), (other, "dismissed", "user")])

    def test_its_instance_closed_settles_all_and_the_home_has_them(self):
        app_host.Bound(self.host, "bell").notify(self.i, "Waiting on you")
        self.host.flush()
        g = next(x for x in listed_groups() if x["name"] == "g")
        self.assertEqual([n["title"] for n in g["apps"][self.i.id]["notices"]], ["Waiting on you"])
        self.host.close_instance("g", self.i.id)
        self.assertEqual(self.open_now(), {})

    def test_no_agent_is_shown_one(self):
        """A notification is the user's: a record, never in an agent's context -- the one attached to the app's either."""
        app_host.Bound(self.host, "bell").notify(self.i, "Secret pop-up", "for the user only")
        self.host.flush()
        ctx, _ = self.m._context("g", store.high_water(self.m._conn("g")), ch("c1"), 244800)
        self.assertNotIn("Secret pop-up", json.dumps(ctx.items))
        self.assertIn("app_notified", agent_log.RECORDS + agent_log.APP_RECORDS)


class ServedTest(HostBase):
    """The routes, and an app in its own process sending and clearing one through the host."""

    def setUp(self):
        super().setUp()
        write_app(self.apps_dir, "bell", BELL, BELL_BACKEND)
        write_app(self.apps_dir, "far_bell", FAR_BELL, FAR_BELL_BACKEND)
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.httpd.app_host._write_fn = insert_here
        self.hosts.append(self.httpd.app_host)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)
        self.port = self.httpd.server_port

    def api(self, method, path, body=None):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        conn.request(method, path, json.dumps(body) if body is not None else None,
                     {"Host": f"127.0.0.1:{self.port}", **({"Content-Type": "application/json"} if body is not None else {})})
        r = conn.getresponse()
        got = json.loads(r.read() or b"null")
        conn.close()
        return r.status, got

    def notices_of(self, inst):
        """The instance's open notifications as the page's home has them (the server's, kept between reads: app_notices.py's
        `Kept`) -- the same as its group's records read whole."""
        self.httpd.app_host.flush()
        _, home = self.api("GET", "/api/home")
        served = next(x for x in home["gatherers"] if x["name"] == "g")
        whole = next(x for x in listed_groups() if x["name"] == "g")
        self.assertEqual(served.get("apps"), whole.get("apps"))
        return [n["title"] for n in (served.get("apps") or {}).get(inst, {}).get("notices", [])]

    def test_a_panel_sends_clears_and_the_reader_dismisses(self):
        _, inst = self.api("POST", "/api/apps/open", {"app": "bell", "gatherer": "g", "folder": self.folder})
        where = {"app": "bell", "gatherer": "g", "instance": inst["id"]}
        status, got = self.api("POST", "/api/apps/notify", {**where, "title": "Quiet", "key": "q", "show": []})
        self.assertEqual(status, 200, got)
        self.httpd.app_host.flush()
        g = next(x for x in listed_groups() if x["name"] == "g")
        self.assertEqual([n["show"] for n in g["apps"][inst["id"]]["notices"]], [[]])   # only listed
        self.api("POST", "/api/apps/notices/settle", {**where, "which": "q", "by": "app"})
        status, got = self.api("POST", "/api/apps/notify", {**where, "title": "From the panel", "key": "p"})
        self.assertEqual(status, 200)
        self.assertEqual(self.notices_of(inst["id"]), ["From the panel"])
        self.assertEqual(self.api("POST", "/api/apps/notify", {**where, "title": ""})[0], 400)
        self.assertEqual(self.api("POST", "/api/apps/notices/settle", {**where, "which": "p", "by": "app"})[0], 200)
        self.assertEqual(self.notices_of(inst["id"]), [])
        _, second = self.api("POST", "/api/apps/notify", {**where, "title": "Again"})
        self.assertEqual(self.api("POST", "/api/apps/notices/settle",
                                  {"gatherer": "g", "instance": inst["id"], "which": second["id"]})[0], 200)
        self.assertEqual(self.notices_of(inst["id"]), [])
        _, notes = self.api("POST", "/api/apps/open", {"app": "notes", "gatherer": "g", "folder": self.folder})
        status, got = self.api("POST", "/api/apps/notify", {"app": "notes", "gatherer": "g", "instance": notes["id"],
                                                            "title": "no"})
        self.assertEqual(status, 403)

    def test_an_app_in_its_own_process_sends_and_clears(self):
        _, inst = self.api("POST", "/api/apps/open", {"app": "far_bell", "gatherer": "g", "folder": self.folder})
        call = {"app": "far_bell", "gatherer": "g", "instance": inst["id"]}
        status, got = self.api("POST", "/api/apps/call", {**call, "tool": "ring",
                                                          "args": {"title": "Far away", "show": ["system"], "key": "f"}})
        self.assertEqual((status, got["isError"]), (200, False), got)
        self.assertEqual(self.notices_of(inst["id"]), ["Far away"])
        self.api("POST", "/api/apps/call", {**call, "tool": "ring", "args": {"title": "Quiet", "show": [], "key": "q"}})
        self.httpd.app_host.flush()
        g = next(x for x in listed_groups() if x["name"] == "g")
        self.assertEqual([n["show"] for n in g["apps"][inst["id"]]["notices"]], [["system"], []])   # as sent, from afar
        self.api("POST", "/api/apps/call", {**call, "tool": "hush", "args": {"which": "q"}})
        status, got = self.api("POST", "/api/apps/call", {**call, "tool": "ring", "args": {"title": ""}})
        self.assertTrue(got["isError"])
        self.assertIn("a title", got["content"][0]["text"])
        status, got = self.api("POST", "/api/apps/call", {**call, "tool": "hush", "args": {"which": "f"}})
        self.assertEqual((status, got["isError"]), (200, False), got)
        self.assertEqual(self.notices_of(inst["id"]), [])


if __name__ == "__main__":
    unittest.main()
