"""The platform as the apps' host (app_host.py, api/apps.py; DESIGN.md, "Apps: the platform"): apps found by their manifests,
their instances and agents kept as ag events, what an app inserts and reads checked against its manifest, its events
reaching an agent's context through ag's own policy unchanged, and each app's own origin."""
import contextlib
import dataclasses
import gc
import http.client
import io
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
import unittest.mock
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import galaxia.agents.context.home.__main__ as home_module  # noqa: E402
from galaxia.agents.context.home.__main__ import main as home_main  # noqa: E402
from galaxia.agents.context.store import operations as store  # noqa: E402
from galaxia.agents.context.store import paths  # noqa: E402
from galaxia.cli import apps as apps_cli  # noqa: E402
from galaxia.agents.execution.harnesses.launching import PYLIB  # noqa: E402
from galaxia.cli.pylib import agapps  # noqa: E402
from application_layer.installer import finding, installing  # noqa: E402
from application_layer.server import access, app_host, app_settings, server, task_links, tasks, tool_gateway  # noqa: E402
from application_layer.server.apps import calls as app_calls, capabilities as app_capabilities, pane  # noqa: E402
from galaxia.agents.service.handlers.testing import parts as agent_parts  # noqa: E402
from galaxia.agents import log as agent_log
from galaxia.agents.execution.runtime import sessions  # noqa: E402
from galaxia.agents.model.agent import Agent  # noqa: E402
from galaxia_interface.events import context_stream  # noqa: E402
from application_layer.server.app_backend import AppError, Caller  # noqa: E402
from galaxia.core import home  # noqa: E402
from galaxia.agents.service import where  # noqa: E402
from channels import ch  # noqa: E402
from test_platform import HomeBase  # noqa: E402
import socket_mode  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NOTES = """
name = "notes"
label = "Notes"
version = "1"
instances = "per-folder"
access = "group"
instructions = "Keep notes with notes_add."

[backend]
python = "backend:NotesApp"

[panel]
entry = "panel/index.html"

[[tools]]
name = "add"
description = "Add a note."
input_schema = { type = "object", properties = { text = { type = "string" } }, required = ["text"] }

[[tools]]
name = "picked"
description = "What the user picked in the panel."
handled_by = "panel"

[[events]]
name = "notes.added"
properties = ["by"]

[capabilities]
reads = ["user_message"]
"""

BACKEND = '''
from application_layer.server.app_backend import App, AppError, Response, ToolResult


class NotesApp(App):
    def open(self, instance, args):
        return type(instance)(**{**instance.to_dict(), "title": args.get("title", "Notes"), "data": {"opened": 1}})

    def call(self, instance, tool, args, caller):
        if tool == "add":
            self.host.insert(instance, [{"type": "notes.added", "payload": {"text": args["text"]},
                                         "properties": {"by": caller.channel or "user"}}], channel=caller.channel)
            return ToolResult.text("kept")
        raise AppError("no such tool")

    def attached(self, instance, channel):
        self.host.tell_panel(instance, {"hello": channel})

    def sleep(self, instance):
        self.slept = getattr(self, "slept", []) + [instance.id]

    def request(self, instance, method, path, query, body):
        if path == "count":
            return Response.json({"n": len(self.host.read(instance, ["notes.added"])), "method": method})
        return Response(404, b"none")
'''


BOOK = BACKEND.replace('"properties": {"by": caller.channel or "user"}}], channel=caller.channel)',
                       '"properties": {"by": caller.channel or "user"}}])'   # nothing in the caller's channel
                       ).replace("notes.added", "book.added")
assert BOOK != BACKEND


# Book, told of its agents slowly ("slow_book": its module apart from Book's): each attachment waits until the test lets
# it go on (`release`), then reads what the instance holds, as Notepad's does (tests/apps/notepad: a read waits for the
# host's records written before it); each attachment and detachment it is told kept, in order (`told`)
SLOW_BOOK = BOOK.replace("book.added", "slow_book.added") + '''

import threading


class SlowBook(NotesApp):
    def __init__(self):
        self.release, self.told = threading.Event(), []

    def attached(self, instance, channel):
        self.release.wait(60)
        self.host.read(instance, ["slow_book.added"])
        self.told.append(("attached", channel))

    def detached(self, instance, channel):
        self.told.append(("detached", channel))
'''


def book_toml(instances: str, access: str = "group") -> str:
    """The test app as "book": its own events' names, `instances` and `access` its."""
    return (NOTES.replace('name = "notes"', 'name = "book"').replace('label = "Notes"', 'label = "Book"')
            .replace("notes.added", "book.added")
            .replace('instances = "per-folder"\naccess = "group"', f'instances = "{instances}"\naccess = "{access}"'))


def slow_book_toml() -> str:
    return (book_toml("per-folder", "task").replace("book", "slow_book").replace("Book", "Slow book")
            .replace("backend:NotesApp", "backend:SlowBook"))


def write_app(root: str, name: str, toml: str, backend: str = BACKEND) -> str:
    folder = os.path.join(root, name)
    os.makedirs(os.path.join(folder, "panel"), exist_ok=True)
    with open(os.path.join(folder, "app.toml"), "w") as fh:
        fh.write(toml)
    with open(os.path.join(folder, "backend.py"), "w") as fh:
        fh.write(backend)
    with open(os.path.join(folder, "panel", "index.html"), "w") as fh:
        fh.write("<!doctype html><title>Notes</title>")
    return folder


# What the host writes, run in this process: the harness's, which apps' own tests use (application_layer/testing/apps.py).
from application_layer.testing.apps import insert_here, until  # noqa: E402,F401
from session_rows import listed_all  # noqa: E402


def launched(s):
    """What the session `s` is started with for the apps: what the gateway contributes to it (`PROVIDER`), made its
    harness's options by the agent layer, as a session's launch makes them (sessions.py's `extra_args`)."""
    return sessions.contributed_args(tool_gateway.PROVIDER.launch(s), Agent.from_session(s))


def served(s):
    """Whether the session `s` is given the apps' MCP server at launch: one its harness takes (sessions.py's
    `taken_tools`, which a terminal's first message waits for)."""
    return bool(sessions.taken_tools(tool_gateway.PROVIDER.launch(s), Agent.from_session(s)))


class HostBase(HomeBase):
    def setUp(self):
        super().setUp()
        self.apps_dir = os.path.join(self.tmp.name, "apps-src")
        write_app(self.apps_dir, "notes", NOTES)
        env = unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: self.apps_dir})
        env.start()
        self.addCleanup(env.stop)
        self.host = self.new_host()
        self.folder = tempfile.mkdtemp(dir=self.tmp.name)

    def new_host(self) -> "app_host.AppHost":
        h = app_host.AppHost(0, write=insert_here)
        self.addCleanup(h.close)
        self.hosts.append(h)                        # closed before the home goes (HomeBase's tearDown)
        return h

    def rows(self, sql, *args):
        conn = self.m._conn("g")
        return conn.execute(sql, args).fetchall()


class FindTest(HostBase):
    def test_apps_are_found_by_their_manifests_and_a_broken_one_says_why(self):
        write_app(self.apps_dir, "bad", NOTES.replace('name = "notes"', 'name = "Bad"'))
        self.host.find()
        got = self.host.listed()
        self.assertEqual([a["name"] for a in got["apps"] if not a["first_party"]], ["notes"])   # (Galaxia's own apart)
        notes = next(a for a in got["apps"] if a["name"] == "notes")
        self.assertRegex(notes["origin"], r"^http://127\.0\.0\.1:\d+$")            # a port of its own (app_ports.py)
        self.assertEqual(notes["origin"], self.new_host().origin("notes"))            # kept in the home
        self.assertIn("name: 'Bad'", got["broken"][0]["error"])

    def test_galaxia_s_own_in_the_agent_slot_is_listed_with_its_slot_and_offered_to_no_one(self):
        """Chat (shipped: the agent slot's, every agent's pane) is found and served as any app is, listed with its slot
        -- what the page draws apart from the apps the reader opens -- and not among those the reader opens, nor those
        agents are given (`offered`)."""
        got = {a["name"]: a for a in self.host.listed()["apps"]}
        self.assertEqual((got["chat"]["slot"], got["chat"]["first_party"]), ("agent", True))
        self.assertRegex(got["chat"]["origin"], r"^http://127\.0\.0\.1:\d+$")    # its panel served
        self.assertIn("chat", self.host.apps)
        self.assertNotIn("chat", self.host.offered())

    def test_galaxia_s_own_in_the_overlay_is_listed_with_its_slot_and_offered_to_no_one(self):
        """Monitor (shipped: the overlay slot's, every actor full screen) is found and served as any app is, listed with
        its slot -- what the page draws apart from the apps the reader opens -- and not among those the reader opens,
        nor those agents are given (`offered`); nor can it be uninstalled."""
        got = {a["name"]: a for a in self.host.listed()["apps"]}
        self.assertEqual((got["monitor"]["slot"], got["monitor"]["first_party"]), ("overlay", True))
        self.assertRegex(got["monitor"]["origin"], r"^http://127\.0\.0\.1:\d+$")    # its panel served
        self.assertIn("monitor", self.host.apps)
        self.assertNotIn("monitor", self.host.offered())
        self.assertEqual(finding.origin(self.host.apps["monitor"].manifest.folder, where.home()), "galaxia")
        with self.assertRaisesRegex(installing.InstallError, "comes with Galaxia"):
            installing.uninstall(where.home(), "monitor", self.host.apps["monitor"].manifest.folder)

    def test_the_launcher_in_the_new_tab_slot_too(self):
        """The Launcher (shipped: the new_tab slot's, a new tab's page) likewise: listed with its slot, first party, not
        offered, never uninstalled."""
        got = {a["name"]: a for a in self.host.listed()["apps"]}
        self.assertEqual((got["launcher"]["slot"], got["launcher"]["first_party"]), ("new_tab", True))
        self.assertRegex(got["launcher"]["origin"], r"^http://127\.0\.0\.1:\d+$")    # its panel served
        self.assertNotIn("launcher", self.host.offered())
        self.assertIn("notes", self.host.offered())
        with self.assertRaisesRegex(installing.InstallError, "comes with Galaxia"):
            installing.uninstall(where.home(), "launcher", self.host.apps["launcher"].manifest.folder)


class InstancesTest(HostBase):
    def test_a_folder_given_under_home_with_a_tilde_is_the_folder_itself(self):
        home = os.path.realpath(os.path.expanduser("~"))
        inside = tempfile.mkdtemp(dir=home, prefix=".galaxia-test-")
        self.addCleanup(os.rmdir, inside)
        shown = "~" + inside[len(home):]                               # as the new-tab page shows it
        a = self.host.open("notes", "g", shown)
        self.assertEqual(a.folder, inside)
        self.assertEqual(self.host.open("notes", "g", inside).id, a.id)   # the same folder, the same instance

    def test_one_instance_per_checkout_git_asked_once_a_folder_and_never_under_the_host_s_lock(self):
        write_app(self.apps_dir, "book", book_toml("per-checkout", "task"), BOOK)
        self.host.find()
        repo = os.path.join(self.folder, "repo")
        for sub in ("a", "b"):
            os.makedirs(os.path.join(repo, sub))
        subprocess.run(["git", "init", "-q", repo], check=True, capture_output=True)
        run, asked, held = subprocess.run, [], []

        def git(cmd, **kw):                         # each question of git's: whether another thread could take the lock
            if cmd[:1] == ["git"]:
                asked.append(cmd[2])
                took = []

                def take():
                    took.append(self.host.lock.acquire(timeout=1))
                    if took[0]:
                        self.host.lock.release()
                t = threading.Thread(target=take)
                t.start()
                t.join()
                if not took[0]:
                    held.append(cmd)
            return run(cmd, **kw)
        with unittest.mock.patch.object(app_host.subprocess, "run", git):
            a = self.host.open("book", "g", os.path.join(repo, "a"))
            self.assertEqual(self.host.open("book", "g", os.path.join(repo, "b")).id, a.id)    # one checkout: one
            self.assertNotEqual(self.host.open("book", "g", self.folder).id, a.id)            # outside it: another
            self.assertEqual(self.host.open("book", "g", os.path.join(repo, "a")).id, a.id)
        self.assertEqual(held, [])
        self.assertEqual(sorted(asked), sorted({os.path.realpath(os.path.join(repo, "a")),
                                                os.path.realpath(os.path.join(repo, "b")),
                                                os.path.realpath(self.folder)}))         # once a folder

    def test_one_instance_per_folder_kept_as_events_and_read_back_by_a_new_host(self):
        a = self.host.open("notes", "g", self.folder, {"title": "Mine"})
        self.assertEqual((a.title, a.data, a.folder), ("Mine", {"opened": 1}, os.path.realpath(self.folder)))
        self.assertEqual(self.host.open("notes", "g", self.folder).id, a.id)        # the open one
        b = self.host.open("notes", "g", tempfile.mkdtemp(dir=self.tmp.name))
        self.assertNotEqual(a.id, b.id)
        self.host.attach("g", a.id, "c1")
        self.host.attach("g", a.id, "c2")
        self.host.detach("g", a.id, "c2")
        self.host.close_instance("g", b.id)
        self.host.flush()
        again = self.new_host()                                                    # memory gone: the records stay
        got = again.listed("g")
        self.assertEqual([i["id"] for i in got["instances"]], [a.id])
        self.assertEqual(got["attached"], {a.id: ["c1"]})
        self.assertEqual(again.instance("g", a.id).title, "Mine")
        kinds = [r[0] for r in self.rows("SELECT t.name FROM events e JOIN event_types t USING (event_type_id) "
                                         "WHERE t.name LIKE 'app_%' ORDER BY e.row_id")]
        self.assertEqual(kinds, ["app_opened", "app_opened", "app_attached", "app_attached", "app_detached",
                                 "app_closed"])

    def test_an_instance_named_by_the_user_is_kept_over_its_title_and_read_back(self):
        a = self.host.open("notes", "g", self.folder, {"title": "Mine"})
        sub, leave = self.host.subscribe("notes", a, [])
        self.addCleanup(leave)
        got = self.host.rename("g", a.id, "  Trip   plans ")
        self.assertEqual((got.name, got.title), ("Trip plans", "Mine"))           # the app's title kept under it
        self.assertEqual(sub.queue.get(timeout=5), ("message", {"ag": "instance", "attached": [], "name": "Trip plans"}))
        self.assertEqual(self.host.listed("g")["instances"][0]["name"], "Trip plans")
        self.assertEqual(self.host.rename("g", a.id, "Trip plans").name, "Trip plans")   # the same: nothing kept
        self.assertEqual(len(self.host.rename("g", a.id, "x" * 300).name), app_host.NAME_CHARS)
        self.host.flush()
        self.assertEqual(self.new_host().instance("g", a.id).name, "x" * app_host.NAME_CHARS)   # read back
        self.host.rename("g", a.id, "  ")                                         # none: its title again
        self.host.flush()
        self.assertEqual(self.new_host().instance("g", a.id).name, "")
        named = [json.loads(r[0]) for r in self.rows(
            "SELECT payload_json FROM events WHERE event_type_id = "
            "(SELECT event_type_id FROM event_types WHERE name = 'app_named') ORDER BY row_id")]
        self.assertEqual([(n["name"][:10], n["by"]) for n in named],
                         [("Trip plans", "user"), ("xxxxxxxxxx", "user"), ("", "user")])
        with self.assertRaises(AppError):
            self.host.rename("g", "nope", "x")

    def test_an_instance_put_to_sleep_stays_open_its_agents_attached(self):
        a = self.host.open("notes", "g", self.folder)
        self.host.attach("g", a.id, "c1")
        self.host.sleep_instance("g", a.id)                                        # its task closed
        self.assertEqual(self.host.backend("notes").slept, [a.id])                 # its backend let go of it
        got = self.host.listed("g")
        self.assertEqual(([i["id"] for i in got["instances"]], got["attached"]), ([a.id], {a.id: ["c1"]}))
        with self.assertRaises(AppError):
            self.host.sleep_instance("g", "nope")

    def test_an_attachment_is_in_the_agent_s_channel_and_no_conversation_view_shows_it(self):
        a = self.host.open("notes", "g", self.folder)
        self.host.attach("g", a.id, "c1")
        self.host.flush()
        self.assertEqual(self.rows("SELECT p_channel, p_app, p_instance FROM events WHERE event_type_id = "
                                   "(SELECT event_type_id FROM event_types WHERE name = 'app_attached')"),
                         [("c1", "notes", a.id)])
        shown = self.rows(f"SELECT count(*) FROM events e WHERE e.p_channel = 'c1' AND {agent_log.NOT_RECORD} AND "
                          f"e.row_id > (SELECT max(row_id) - 1 FROM events)")
        self.assertEqual(shown[0][0], 0)

    def test_the_app_s_types_are_declared_to_ag_as_its_manifest_says(self):
        a = self.host.open("notes", "g", self.folder)
        self.host.attach("g", a.id, "c1")
        self.host.call("notes", a, "add", {"text": "x"}, Caller(channel="c1", gatherer="g"))
        self.host.flush()
        props = {n: (r, i) for n, r, i in self.rows(
            "SELECT p.name, p.required, p.identifies FROM event_type_properties p JOIN event_types t "
            "USING (event_type_id) WHERE t.name = 'notes.added'")}
        self.assertEqual(set(props), {"app", "instance", "channel", "by"})
        self.assertEqual(props["app"], (1, 0))


class EventsTest(HostBase):
    def setUp(self):
        super().setUp()
        self.i = self.host.open("notes", "g", self.folder)
        self.host.attach("g", self.i.id, "c1")

    def refused(self, events, says, channel=None):
        with self.assertRaises(AppError) as ctx:
            self.host.insert("notes", self.i, events, channel)
        self.assertIn(says, str(ctx.exception))

    def test_what_an_app_may_not_insert(self):
        self.refused([{"type": "notes.removed", "payload": {}}], "not an event type notes may insert")
        self.refused([{"type": "user_message", "payload": {}}], "not an event type notes may insert")
        self.refused([{"type": "app_attached", "payload": {}}], "not an event type notes may insert")
        self.refused([{"type": "context_stream", "payload": {"stream": "Notes"}}], "author, text must be text")
        self.refused([{"type": "environment_update", "payload": {"what": "changed"}}], "subject must be text")
        self.refused([{"type": "notes.added", "payload": {}, "properties": {"channel": "c2"}}], "the host's")
        self.refused([{"type": "notes.added", "payload": {}, "properties": {"colour": "red"}}], "declares no property")
        self.refused([{"type": "notes.added", "payload": {}}], "not an agent that may use", channel="c2")
        self.refused([], "a list")

    def test_its_events_carry_the_host_s_properties_and_only_its_instance_reads_them(self):
        self.host.insert("notes", self.i, [{"type": "notes.added", "id": "n1", "payload": {"text": "a"},
                                            "properties": {"by": "user"}}], channel="c1")
        self.host.insert("notes", self.i, [{"type": "notes.added", "id": "n1", "payload": {"text": "again"}}],
                         channel="c1")
        self.host.flush()
        got = self.host.read("notes", self.i, ["notes.added"])
        self.assertEqual(len(got), 1)                                     # its id: the same event, stored once
        self.assertEqual(got[0]["properties"], {"app": "notes", "instance": self.i.id, "channel": "c1", "by": "user"})
        other = self.host.open("notes", "g", tempfile.mkdtemp(dir=self.tmp.name))
        self.assertEqual(self.host.read("notes", other, ["notes.added"]), [])
        self.assertEqual([e["type"] for e in self.host.read("notes", self.i, ["app_opened", "app_attached"])],
                         ["app_opened", "app_attached"])

    def test_what_it_reads_of_the_gatherer_is_what_its_manifest_names_of_its_agents_only(self):
        with self.assertRaises(AppError):
            self.host.read("notes", self.i, ["tool_call"])                # not named in its capabilities
        mine = self.host.read("notes", self.i, ["user_message"])
        self.assertTrue(mine)
        self.assertEqual({e["properties"]["channel"] for e in mine}, {"c1"})   # c1's: not c2's
        self.host.detach("g", self.i.id, "c1")
        self.assertEqual(self.host.read("notes", self.i, ["user_message"]), [])

    def test_a_context_stream_reaches_the_attached_agent_through_ag_s_own_policy(self):
        """ag's context management unchanged: the app's message is a context_stream, which the policy shows the
        agent whose channel it is in -- and not another agent."""
        self.host.insert("notes", self.i, [context_stream("Notes", "the user", "pinned: buy milk",
                                                                  timestamp=1700000000)], channel="c1")
        self.host.flush()
        ctx_c1, _ = self.m._context("g", store.high_water(self.m._conn("g")), ch("c1"), 244800)
        ctx_c2, _ = self.m._context("g", store.high_water(self.m._conn("g")), ch("c2"), 244800)
        shown = [i["text"] for i in ctx_c1.items if i.get("name") == "context_stream"]
        self.assertEqual(len(shown), 1)
        self.assertIn(f"Message in Notes ({self.i.id}) from the user at", shown[0])   # the policy's own wording,
                                                                                    # the instance named
        self.assertIn("pinned: buy milk", shown[0])
        self.assertNotIn("buy milk", json.dumps(ctx_c2.items))
        self.assertEqual([e["text"] for e in self.host.read("notes", self.i, ["context_stream"])],
                         ["the user in Notes: pinned: buy milk"])


class HeldWritesTest(HostBase):
    """A gatherer with no database yet (a new one, before its first agent's first call): its writes held, in order,
    and written once its database is there -- holding up neither a flush nor another gatherer's writes."""

    def test_a_new_gatherer_s_writes_wait_for_its_database_and_hold_up_nothing(self):
        written, made = [], set()

        def write(gatherer, properties, events, types):
            if gatherer not in made:
                raise RuntimeError(f"{{\"error\": \"no database for gatherer '{gatherer}'\"}}")
            written.append((gatherer, events[0]["payload"]["n"]))

        made.add("old")
        h = app_host.AppHost(0, write=write)
        self.addCleanup(h.close)
        ev = lambda n: [{"type": "x", "payload": {"n": n}}]   # noqa: E731
        h._write("new", {}, ev(1), [])
        h._write("new", {}, ev(2), [])
        h._write("old", {}, ev(3), [])
        begun = time.time()
        h.flush()
        self.assertLess(time.time() - begun, 1.0)              # not held up by the new gatherer's
        self.assertEqual(written, [("old", 3)])
        made.add("new")
        db = home.db_path("new")                               # (as the agent layer tells it: has_log)
        os.makedirs(os.path.dirname(db), exist_ok=True)
        open(db, "w").close()                                  # its database, there now
        end = time.time() + 10
        while len(written) < 3 and time.time() < end:
            time.sleep(0.05)
        self.assertEqual(written, [("old", 3), ("new", 1), ("new", 2)])   # in order, once it is there


class WritesTogetherTest(HostBase):
    """Writes queued together written together: a run of one gatherer's in one insert (AgentAPI's: a call over the
    agent layer's socket each), each event with its own write's properties -- stored as each would be alone."""

    def test_writes_queued_together_are_one_insert_each_event_kept_as_alone(self):
        gate, calls = threading.Event(), []

        def write(gatherer, properties, events, types):
            calls.append((gatherer, properties, [e["type"] for e in events]))
            if len(calls) == 1:
                gate.wait(10)                                  # the first held: the rest queue up behind it
            insert_here(gatherer, properties, events, types)
        self.host._write_fn = write
        a = self.host.open("notes", "g", self.folder)          # (its app_opened: the first write, held)
        self.assertTrue(until(lambda: calls))
        self.host.attach("g", a.id, "c1")
        self.host.attach("g", a.id, "c2")
        self.host.detach("g", a.id, "c2")
        self.host.insert("notes", a, [{"type": "notes.added", "payload": {"text": "x"}, "properties": {"by": "c1"}}],
                         channel="c1")
        gate.set()
        self.host.flush()
        self.assertEqual([types for _, _, types in calls],
                         [["app_opened"], ["app_attached", "app_attached", "app_detached", "notes.added"]])
        self.assertEqual(calls[1][1], {})                      # the properties each event's own
        kept = self.rows("SELECT t.name, e.p_channel, e.p_app, e.p_instance, e.p_by FROM events e JOIN event_types t "
                         "USING (event_type_id) WHERE t.name LIKE 'app_%' OR t.name = 'notes.added' ORDER BY e.row_id")
        self.assertEqual([tuple(r) for r in kept],
                         [("app_opened", None, "notes", a.id, None), ("app_attached", "c1", "notes", a.id, None),
                          ("app_attached", "c2", "notes", a.id, None), ("app_detached", "c2", "notes", a.id, None),
                          ("notes.added", "c1", "notes", a.id, "c1")])
        self.assertEqual(self.new_host().listed("g")["attached"], {a.id: ["c1"]})   # read back as written

    def test_a_run_that_fails_is_written_one_by_one_so_one_bad_write_loses_only_itself(self):
        gate, calls = threading.Event(), []

        def write(gatherer, properties, events, types):
            calls.append([e["payload"].get("n") for e in events])
            if len(calls) == 1:
                gate.wait(10)
            if 2 in [e["payload"].get("n") for e in events]:
                raise RuntimeError("refused")
        self.host._write_fn = write
        for n in range(4):
            self.host._write("g", {}, [{"type": "x", "payload": {"n": n}}], [])
            self.assertTrue(until(lambda: calls))
        gate.set()
        self.host.flush()
        self.assertEqual(calls, [[0], [1, 2, 3], [1], [2], [3]])

class CallsTest(HostBase):
    def setUp(self):
        super().setUp()
        self.i = self.host.open("notes", "g", self.folder)
        self.host.attach("g", self.i.id, "c1")

    def test_a_tool_call_goes_to_the_backend_and_is_kept(self):
        got = self.host.call("notes", self.i, "add", {"text": "milk"}, Caller(channel="c1", gatherer="g"))
        self.assertEqual(got.to_dict(), {"content": [{"type": "text", "text": "kept"}], "isError": False})
        self.host.flush()
        self.assertEqual([(e["properties"]["channel"], e["payload"]) for e in
                          self.host.read("notes", self.i, ["notes.added"])], [("c1", {"text": "milk"})])
        calls = self.host.read("notes", self.i, ["app_call"])
        self.assertEqual((calls[0]["payload"]["tool"], calls[0]["payload"]["ok"]), ("add", True))

    def test_what_a_call_is_refused(self):
        self.assertTrue(self.host.call("notes", self.i, "nope", {}, Caller(channel="c1")).is_error)
        self.host.page_wait = 0.2
        self.assertIn("none is open", self.host.call("notes", self.i, "picked", {},
                                                     Caller(channel="c1")).content[0]["text"])
        self.assertIn("you may not use", self.host.call("notes", self.i, "add", {"text": "x"},
                                                     Caller(channel="c2")).content[0]["text"])
        user = self.host.call("notes", self.i, "add", {"text": "mine"}, Caller(gatherer="g"))   # the user's: no channel
        self.assertFalse(user.is_error)


class GalaxiaCallsTest(HostBase):
    """The `galaxia` object's calls as the platform serves an app in its own process (apps/calls.py's `serve`, what
    its connection calls): each onto what the host already does, after the capability check."""

    def setUp(self):
        super().setUp()
        self.i = self.host.open("notes", "g", self.folder)
        self.host.attach("g", self.i.id, "c1")
        self.at = {"id": self.i.id, "gatherer": "g"}

    def serve(self, call, **args):
        return app_calls.serve(self.host, "notes", call, {**args, "instance": self.at})

    def test_events_panels_instances_and_its_folder(self):
        self.serve("events.insert", events=[{"type": "notes.added", "payload": {"text": "a"}, "properties": {"by": "x"}}])
        self.assertEqual([e["payload"] for e in self.serve("events.read", types=["notes.added"])], [{"text": "a"}])
        sub, leave = self.host.subscribe("notes", self.i, [])                       # a panel open
        self.addCleanup(leave)
        self.assertEqual(self.serve("panels.count"), 1)
        self.serve("panels.tell", message={"hi": 1})
        self.assertEqual(sub.queue.get(timeout=5), ("message", {"hi": 1}))
        self.assertEqual([i["id"] for i in app_calls.serve(self.host, "notes", "instances.list", {})], [self.i.id])
        self.assertTrue(os.path.isdir(app_calls.serve(self.host, "notes", "data.folder", {})))
        self.assertEqual(self.serve("agents.attached"), ["c1"])
        got = self.serve("tools.call", tool="add", args={"text": "by the app"})
        self.assertEqual(got, {"content": [{"type": "text", "text": "kept"}], "isError": False})

    def test_what_it_may_not_and_what_is_not_there(self):
        for call, args, status in (("notices.send", {"title": "t"}, 403),           # notify not asked
                                   ("agents.send", {"channel": "c1", "text": "x"}, 403),
                                   ("events.read", {"types": ["tool_call"]}, 403),     # not in its reads
                                   ("events.insert", {"events": [{"type": "user_message", "payload": {}}]}, 403),
                                   ("agents.send", {"channel": "c1"}, 400),
                                   ("ui.show", {"channel": "c1"}, 404),              # the panel's: not served here
                                   ("agents.fly", {}, 404)):
            with self.subTest(call=call), self.assertRaises(AppError) as ctx:
                self.serve(call, **args)
            self.assertEqual(ctx.exception.status, status, str(ctx.exception))
        with self.assertRaises(AppError) as ctx:                                     # an instance not its own
            app_calls.serve(self.host, "notes", "panels.count", {"instance": {"id": "0" * 16, "gatherer": "g"}})
        self.assertEqual(ctx.exception.status, 404)
        with self.assertRaises(AppError) as ctx:
            app_calls.serve(self.host, "notes", "panels.count", {})
        self.assertEqual(ctx.exception.status, 400)

    def test_the_agents_as_the_agent_layer_has_them(self):
        self.assertEqual([a["channel"] for a in self.serve("agents.list")], ["c1"])
        listed = self.serve("agents.list")[0]                                       # a host of its own: the home read
        self.assertTrue(listed["avatar"] and listed["hue"], listed)    # now, as the page's: its avatar and hue
        with self.assertRaises(AppError) as ctx:                                     # its transcript: not asked for
            self.serve("agents.transcript", channel="c1")
        self.assertEqual(ctx.exception.status, 403)
        state = self.serve("agents.state", channel="c1")                             # the agent layer's state of it
        self.assertEqual(set(state), {"status", "turn_over", "asking", "failing", "stopped", "name"})
        self.serve("agents.detach", channel="c1")
        self.assertEqual(self.host.agents_of(self.i), [])
        self.serve("agents.attach", channel="c2")
        self.assertEqual(self.host.agents_of(self.i), ["c2"])

    def test_a_message_to_the_gatherer_goes_to_its_coordinator_agent_started_if_it_has_none(self):
        from galaxia.agents.model.agent import COORDINATOR
        from galaxia.agents.protocols.agent_api import Started
        sent, started = [], []

        class Messenger:
            def send(self, gatherer, channel, text, sender=None):
                sent.append((gatherer, channel, text, sender))

        def start(spec):
            started.append(spec)
            return Started(agent="coord-1", v=1)
        self.host.agents = Messenger()
        m = self.host.hosted("notes").manifest
        actors = dataclasses.replace(m, capabilities=dataclasses.replace(m.capabilities, message_actors=True))
        with unittest.mock.patch.object(self.host.agent_api, "start", start), \
                unittest.mock.patch.object(self.host.agent_api, "session", lambda agent: {"session_id": agent}), \
                unittest.mock.patch.object(self.host.hosted("notes"), "manifest", actors):
            self.assertEqual(self.serve("agents.send", channel="gatherer", text="plan the week"), {"channel": "coord-1"})
        self.assertEqual([(s.role, s.group, s.alone) for s in started], [(COORDINATOR, "g", False)])   # over its group
        self.assertEqual(sent, [("g", "coord-1", "plan the week", "notes")])


class PanelToolTest(HostBase):
    def test_a_tool_its_panel_answers_goes_to_an_open_panel_and_waits_for_its_answer(self):
        i = self.host.open("notes", "g", self.folder)
        self.host.attach("g", i.id, "c1")
        sub, leave = self.host.subscribe("notes", i, ["notes.added"])                   # its panel, open
        self.addCleanup(leave)
        got = []
        t = threading.Thread(target=lambda: got.append(self.host.call("notes", i, "picked", {"why": "x"},
                                                                     Caller(channel="c1"))))
        t.start()
        while True:
            name, value = sub.queue.get(timeout=5)
            if name == "message" and value.get("ag") == "call":
                break
        self.assertEqual((value["tool"], value["args"], value["caller"]["channel"]), ("picked", {"why": "x"}, "c1"))
        with self.assertRaises(AppError):
            self.host.answer_panel(i, "not-a-call", {"content": []})
        self.host.answer_panel(i, value["id"], {"content": [{"type": "text", "text": "the second row"}]})
        t.join(5)
        self.assertEqual(got[0].content, [{"type": "text", "text": "the second row"}])
        self.host.tool_wait = 0.2
        self.assertIn("did not answer", self.host.call("notes", i, "picked", {}, Caller(channel="c1")).content[0]["text"])


class LiveTest(HostBase):
    def test_a_panel_follows_its_instance_s_events_and_its_backend_s_messages(self):
        i = self.host.open("notes", "g", self.folder)
        sub, leave = self.host.subscribe("notes", i, ["notes.added", "app_attached"])
        self.addCleanup(leave)
        self.host.attach("g", i.id, "c1")
        self.assertEqual(sub.queue.get(timeout=5), ("message", {"ag": "instance", "attached": ["c1"], "name": ""}))
        self.assertEqual(sub.queue.get(timeout=5), ("message", {"hello": "c1"}))     # its backend's word
        self.host.call("notes", i, "add", {"text": "a"}, Caller(channel="c1"))
        self.host.flush()                                                          # the hub's ring, as ag's notice
        seen = []
        end = time.time() + 10
        while time.time() < end and "notes.added" not in seen:
            try:
                name, value = sub.queue.get(timeout=1)
            except queue.Empty:
                continue
            if name == "event":
                seen.append(value["type"])
        self.assertEqual(seen, ["app_attached", "notes.added"])
        with self.assertRaises(AppError):
            self.host.subscribe("notes", i, ["tool_call"])

    def test_a_panel_s_backend_messages_reach_one_stream_of_it(self):
        """A panel follows its events in a stream per subscription, and its backend's messages (a tool call among them)
        in one stream only: a tool call reaches it once."""
        i = self.host.open("notes", "g", self.folder)
        events, leave = self.host.subscribe("notes", i, ["notes.added"], messages=False)
        self.addCleanup(leave)
        told, leave2 = self.host.subscribe("notes", i, [], messages=True)
        self.addCleanup(leave2)
        self.host.tell(i, {"said": "hi"})
        self.assertEqual(told.queue.get(timeout=5), ("message", {"said": "hi"}))
        self.assertTrue(events.queue.empty())


class GatewayBase(HostBase):
    def setUp(self):
        super().setUp()
        saved = tool_gateway.HOST, tool_gateway.ORIGIN
        tool_gateway.HOST, tool_gateway.ORIGIN = self.host, "http://127.0.0.1:4999"
        self.addCleanup(lambda: setattr(tool_gateway, "HOST", saved[0]) or setattr(tool_gateway, "ORIGIN", saved[1]))
        kept = access.HOST, access.LEAD, access.ROWS
        access.HOST, access.LEAD, access.ROWS = self.host, tool_gateway.lead, lambda: self.rows
        access.STARTED = lambda g, c: c != "fresh"                     # every agent but "fresh" has had a call
        self.host.may_use, self.host.changed = access.may_use, access.settle
        access.forget()
        self.addCleanup(lambda: (setattr(access, "HOST", kept[0]), setattr(access, "LEAD", kept[1]),
                                 setattr(access, "ROWS", kept[2]), setattr(access, "STARTED", None), access.forget()))
        self.rows = [{"session_id": "c1", "gatherer": "g", "cwd": self.folder, "harness": "claude"},
                     {"session_id": "c2", "started_as": "tmp-2", "gatherer": "g", "cwd": self.folder,
                      "harness": "codex"},
                     {"session_id": "c3", "gatherer": "g", "cwd": self.folder, "harness": "antigravity"}]

    def group_toml(self, text):
        with open(os.path.join(self.ag_home, "groups", "g" + ".toml"), "w") as fh:
            fh.write('policy = "proactive_context_manager"\n' + text)


class GatewayTest(GatewayBase):
    def test_an_agent_sees_its_gatherer_s_apps_tools_named_by_app(self):
        tools = {t["name"]: t for t in tool_gateway.tools("g")}
        self.assertEqual(set(tools), {*tool_gateway.AG_TOOL_NAMES, "notes_add", "notes_picked"})
        self.assertEqual(tools["notes_add"]["description"], "Notes: Add a note.")
        self.assertIn("instance", tools["notes_add"]["inputSchema"]["properties"])
        said = tool_gateway.instructions("g")
        self.assertIn("## Notes (notes)\nKeep notes with notes_add.", said)
        self.assertIn("- Notes (notes): Notes -- used by every agent of the group", said)   # every app installed
        self.assertNotIn("galaxia apps", said)
        self.assertIn("galaxia apps call", tool_gateway.instructions("g", cli=True))
        self.assertIn("`import agapps`", said)                                    # the same from the agent's Python

    def test_every_app_installed_is_on_in_every_group_whatever_its_gatherer_toml_says(self):
        self.group_toml("apps = []\n")                               # the old key: no longer read
        self.assertEqual([m.name for m in tool_gateway.on("g")], ["notes"])
        self.assertEqual([m.name for m in tool_gateway.on("another")], ["notes"])
        self.assertTrue(launched(self.rows[0]))

    def test_each_harness_is_given_the_apps_as_it_takes_them(self):
        claude = launched(self.rows[0])
        self.assertEqual(claude[0], "--mcp-config")
        self.assertEqual(json.loads(claude[1])["mcpServers"]["ag-apps"]["url"], "http://127.0.0.1:4999/mcp/c1")
        codex = launched(self.rows[1])
        self.assertEqual(codex, ["-c", 'mcp_servers.ag-apps.url="http://127.0.0.1:4999/mcp/tmp-2"'])  # as it started
        agy = " ".join(launched(self.rows[2]))
        self.assertIn("galaxia apps call", agy)                                             # no MCP: its shell
        self.assertIn("Keep notes with notes_add.", agy)
        self.assertTrue(served(self.rows[0]))
        self.assertFalse(served(self.rows[2]))

    def test_a_group_s_app_is_opened_for_the_agent_s_folder_and_used_by_every_agent_attached_to_none(self):
        got = tool_gateway.call(self.rows, "c1", "notes_add", {"text": "milk"})
        self.assertEqual(got, {"content": [{"type": "text", "text": "kept"}], "isError": False})
        (book,) = self.host.instances_of("g", "notes")
        self.assertEqual(book.folder, os.path.realpath(self.folder))
        tool_gateway.call(self.rows, "tmp-2", "notes_add", {"text": "eggs"})        # codex, by the id it started as
        self.assertEqual(self.host.instances_of("g", "notes"), [book])              # the folder's one, shared
        self.assertEqual((self.host.agents_of(book), tasks.of("g")["tasked"]), ([], {}))   # no one attached, no task
        self.host.flush()
        self.assertEqual([(e["properties"]["channel"], e["payload"]["text"]) for e in
                          self.host.read("notes", book, ["notes.added"])], [("c1", "milk"), ("c2", "eggs")])

    def test_a_group_s_app_with_any_number_is_opened_once_for_a_folder_not_at_every_call(self):
        """An app every agent of the group may use, any number of instances open (Shelf, Files): an agent's call with
        none named and none in its task goes to the one open at its folder and in no task (the page's `reuse`), else
        the group's one if exactly one is open -- a new one opened only for neither (tool_gateway.py's `_group_s`)."""
        write_app(self.apps_dir, "book", book_toml("many", "group"), BOOK)
        self.host.find()
        elsewhere = tempfile.mkdtemp(dir=self.tmp.name)
        self.rows.append({"session_id": "c4", "gatherer": "g", "cwd": elsewhere, "harness": "claude"})
        for actor in ("c1", "tmp-2", "c1"):                                       # c1, c2 (by the id it started as)
            self.assertFalse(tool_gateway.call(self.rows, actor, "book_add", {"text": actor})["isError"])
        (book,) = self.host.instances_of("g", "book")                             # its folder's, opened once
        self.assertEqual(book.folder, os.path.realpath(self.folder))
        tool_gateway.call(self.rows, "c4", "book_add", {"text": "c4"})            # another folder: the group's one
        self.assertEqual(self.host.instances_of("g", "book"), [book])
        other = self.host.open("book", "g", tempfile.mkdtemp(dir=self.tmp.name))  # two open: neither its folder's
        tool_gateway.call(self.rows, "c4", "book_add", {"text": "c4 again"})
        made = [i for i in self.host.instances_of("g", "book") if i.id not in (book.id, other.id)]
        self.assertEqual([i.folder for i in made], [os.path.realpath(elsewhere)])  # one for its folder, then kept
        tool_gateway.call(self.rows, "c4", "book_add", {"text": "c4 once more"})
        tool_gateway.call(self.rows, "c1", "book_add", {"text": "c1 again"})
        self.assertEqual(len(self.host.instances_of("g", "book")), 3)
        self.host.flush()
        self.assertEqual([e["payload"]["text"] for e in self.host.read("book", made[0], ["book.added"])],
                         ["c4 again", "c4 once more"])
        self.assertEqual([e["payload"]["text"] for e in self.host.read("book", book, ["book.added"])],
                         ["c1", "tmp-2", "c1", "c4", "c1 again"])

    def test_a_task_s_app_is_used_by_the_agents_in_its_task_alone_checked_at_each_call(self):
        write_app(self.apps_dir, "book", book_toml("many", "task"), BOOK)
        self.host.find()
        self.assertNotIn("book_add", {t["name"] for t in tool_gateway.tools("g", ("c1",))})   # none of its: not given
        got = tool_gateway.call(self.rows, "c1", "book_add", {"text": "x"})
        self.assertTrue(got["isError"])
        self.assertIn("Book: you may use none of its instances", got["content"][0]["text"])
        self.assertIn("None is open in your group", got["content"][0]["text"])
        book = self.host.open("book", "g", self.folder)
        task_links.change("g", lambda: tasks.add("g", "c1", ["app:" + book.id]))   # c1 and the Book: one task
        self.assertIn("book_add", {t["name"] for t in tool_gateway.tools("g", ("c1",))})
        self.assertFalse(tool_gateway.call(self.rows, "c1", "book_add", {"text": "x"})["isError"])
        got = tool_gateway.call(self.rows, "tmp-2", "book_add", {"text": "y", "instance": book.id})
        self.assertIn("you may not use Book", got["content"][0]["text"])                     # c2: not in its task
        got = tool_gateway.call(self.rows, "tmp-2", "book_add", {"text": "y"})
        self.assertIn(f"{access.shown(book)} in task:1", got["content"][0]["text"])        # which task holds one
        task_links.change("g", lambda: tasks.take_out("g", ["c1"]))                          # c1 leaves: refused at once
        self.assertTrue(tool_gateway.call(self.rows, "c1", "book_add", {"text": "z"})["isError"])
        refused = self.host.call("book", book, "add", {"text": "z"}, Caller(channel="c1", gatherer="g"))
        self.assertTrue(refused.is_error)                                                    # the host asks again

    def test_apps_call_reaches_an_app_not_given_by_name_with_the_same_check(self):
        write_app(self.apps_dir, "book", book_toml("many", "task"), BOOK)
        self.host.find()
        book = self.host.open("book", "g", self.folder)
        task_links.change("g", lambda: tasks.add("g", "c1", ["app:" + book.id]))
        got = tool_gateway.call(self.rows, "c1", "apps_call", {"app": "book", "tool": "add", "arguments": {"text": "a"}})
        self.assertEqual(got["content"][0]["text"], "kept")
        got = tool_gateway.call(self.rows, "c1", "apps_call", {"app": "book", "tool": "add", "text": "b"})
        self.assertEqual(got["content"][0]["text"], "kept")                     # its arguments beside `arguments`
        got = tool_gateway.call(self.rows, "c2", "apps_call", {"app": "book", "tool": "book_add",
                                                               "arguments": {"text": "a"}, "instance": book.id})
        self.assertTrue(got["isError"])

    def test_the_tools_for_the_apps_themselves_say_what_is_installed_and_what_an_agent_may_use(self):
        write_app(self.apps_dir, "book", book_toml("many", "task"), BOOK)
        self.host.find()
        book = self.host.open("book", "g", self.folder)
        self.host.rename("g", book.id, "Trip")
        task_links.change("g", lambda: tasks.add("g", "c1", ["c2", "app:" + book.id], "Plan"))
        listed = tool_gateway.call(self.rows, "c3", "apps_list", {})["content"][0]["text"]
        self.assertIn("- Book (book): Book. Used by the agents in its task. Tools: book_add, book_picked.", listed)
        self.assertIn("- Notes (notes): Notes. Used by every agent of the group.", listed)
        helped = tool_gateway.call(self.rows, "c3", "apps_help", {"app": "book"})["content"][0]["text"]
        self.assertIn("Keep notes with notes_add.", helped)
        self.assertIn('"name": "book_add"', helped)
        mine = tool_gateway.call(self.rows, "c1", "apps_mine", {})["content"][0]["text"]
        self.assertIn(f"- Book 'Trip' (id {book.id}) in {book.folder}: your task 'Plan' "
                      f"(with actors c2)", mine)
        self.assertIn("None is open for you now", tool_gateway.call(self.rows, "c3", "apps_mine", {})
                      ["content"][0]["text"])
        self.assertTrue(tool_gateway.call(self.rows, "c3", "apps_help", {"app": "nope"})["isError"])

    def test_an_agent_is_told_when_its_task_gains_or_loses_an_app_s_instance(self):
        write_app(self.apps_dir, "book", book_toml("many", "task"), BOOK)
        self.host.find()
        told = []
        self.host.tell_agent = lambda g, c, text, record: told.append((c, text, record["can"]))
        task_links.change("g", lambda: tasks.add("g", "c1", ["c2"], "Plan"))
        book = self.host.open("book", "g", self.folder)
        task_links.change("g", lambda: tasks.add("g", "c1", ["app:" + book.id, "fresh"]))
        self.assertEqual(sorted((c, can) for c, _, can in told), [("c1", True), ("c2", True)])   # not "fresh":
                                                                                                 # given it at start
        self.assertIn(f"You can now use {access.shown(book)}: it is in your task 'Plan'.", told[0][1])
        told.clear()
        self.host.rename("g", book.id, "Trip")
        self.assertIn("is now called: Book 'Trip'", told[0][1])
        told.clear()
        task_links.change("g", lambda: tasks.take_out("g", ["c2"]))
        self.assertEqual([(c, can) for c, _, can in told], [("c2", False)])
        told.clear()
        self.host.close_instance("g", book.id)
        task_links.closed("g", book.id)
        self.assertEqual([(c, can) for c, _, can in told], [("c1", False)])

    def test_an_app_every_agent_of_the_group_may_use_is_put_in_no_task(self):
        notes = self.host.open("notes", "g", self.folder)                          # access "group"
        item = "app:" + notes.id
        self.assertEqual((task_links.taskable("g", item), task_links.taskable("g", "c1")), (False, True))
        self.assertFalse(task_links.link("g", notes.id, "c1", move=True))          # not even by the reader's attaching
        self.assertEqual((tasks.of("g")["tasked"], self.host.agents_of(notes)), ({}, []))
        write_app(self.apps_dir, "book", book_toml("many", "task"), BOOK)
        self.host.find()
        book = self.host.open("book", "g", self.folder)
        self.assertTrue(task_links.taskable("g", "app:" + book.id))                 # a task's app: as before
        tasks.add("g", "c1", [item, "c2"])                                          # put in one before the rule
        task_links.on_load("g")                                                     # its group read: out of it
        self.assertNotIn(item, tasks.of("g")["tasked"])
        self.assertEqual(set(tasks.of("g")["tasked"]), {"c1", "c2"})
        self.assertFalse(tool_gateway.call(self.rows, "c3", "notes_add", {"text": "x"})["isError"])   # still everyone's

    def test_an_app_s_message_names_the_instance_it_is_from(self):
        i = self.host.open("notes", "g", self.folder)
        self.host.rename("g", i.id, "Trip")
        self.assertEqual(app_host.stream_of("Notes", i), f"Notes ({i.id})")
        self.assertEqual(app_host.stream_of("Notes", self.host.instance("g", i.id)), f"Notes · Trip ({i.id})")

    def test_agents_are_told_how_to_link_to_each_app_s_things(self):
        links = '\n[[links]]\nform = "entry/<id>"\nabout = "An entry: its id from book_add."\n'
        write_app(self.apps_dir, "notes", NOTES + links)
        write_app(self.apps_dir, "book", book_toml("one", "task") + links, BOOK)
        self.host.find()
        said = tool_gateway.instructions("g")                          # a "group" app's: its MCP instructions
        self.assertIn("## Notes (notes)\nKeep notes with notes_add.\n\nLinks: ", said)
        self.assertIn("- `ag://notes/entry/<id>`: An entry: its id from book_add.", said)
        self.assertIn("`?instance=<its id>`", said)                    # several Notes, one per folder
        self.assertNotIn("ag://book/", said)                            # a "task" app's: told only to its task's agents
        self.assertIn("- `ag://book/entry/<id>`: An entry", tool_gateway.apps_help("g", "book"))   # or asked for
        book = self.host.open("book", "g", self.folder)
        task_links.change("g", lambda: tasks.add("g", "c1", ["app:" + book.id]))   # c1 and the Book: one task
        told = " ".join(launched(self.rows[0]))
        self.assertIn("- `ag://book/entry/<id>`: An entry: its id from book_add.", told)
        self.assertNotIn("`?instance=<its id>`", told)                 # one Book

    def test_the_gatherer_agent_reaches_every_app_attached_to_none(self):
        write_app(self.apps_dir, "book", book_toml("per-folder", "task"), BOOK)
        self.host.find()
        lead = {"session_id": "lead", "gatherer": "g", "cwd": self.folder, "harness": "claude", "role": "coordinator"}
        rows = self.rows + [lead]
        self.rows.append(lead)
        known = unittest.mock.patch.object(task_links, "ROWS", lambda: rows)
        known.start()
        self.addCleanup(known.stop)
        self.host.attachable = task_links.attachable
        self.assertNotIn("book_add", {t["name"] for t in tool_gateway.tools("g")})  # a task's app: not given others
        self.assertIn("book_add", {t["name"] for t in tool_gateway.tools("g", head=True)})   # every app, for it
        self.assertIn(tool_gateway.LEAD, tool_gateway.instructions("g", head=True))
        self.assertIn("## Book (book)", tool_gateway.instructions("g", head=True))
        got = tool_gateway.call(rows, "lead", "book_add", {"text": "milk"})       # none open: one opened for it
        self.assertEqual(got, {"content": [{"type": "text", "text": "kept"}], "isError": False})
        (book,) = self.host.instances_of("g", "book")
        self.assertEqual((self.host.agents_of(book), self.host.attached_to("g", "lead")), ([], []))
        self.assertFalse(tool_gateway.call(rows, "lead", "book_add", {"text": "eggs"})["isError"])   # the one open
        self.assertEqual(len(self.host.instances_of("g", "book")), 1)
        other = self.host.open("book", "g", tempfile.mkdtemp(dir=self.tmp.name))
        got = tool_gateway.call(rows, "lead", "book_add", {"text": "x"})            # two open: say which
        self.assertIn("2 of Book you may use: say which with `instance`", got["content"][0]["text"])
        self.assertFalse(tool_gateway.call(rows, "lead", "book_add", {"text": "x", "instance": other.id})["isError"])
        self.assertEqual(self.host.attached_to("g", "lead"), [])
        self.assertEqual(tasks.of("g")["tasked"], {})                               # in no task, nor its apps
        with self.assertRaises(AppError):                                           # nor attached by anyone
            self.host.attach("g", book.id, "lead")
        self.assertEqual(sorted(i["id"] for i in next(a for a in tool_gateway.listed(rows, "lead")["apps"]
                                                       if a["name"] == "book")["usable"]), sorted([book.id, other.id]))

    def test_an_agent_that_may_use_several_says_which(self):
        write_app(self.apps_dir, "book", book_toml("many", "task"), BOOK)
        self.host.find()
        a, b = self.host.open("book", "g", self.folder), self.host.open("book", "g", self.folder)
        task_links.change("g", lambda: tasks.add("g", "c1", ["app:" + a.id, "app:" + b.id]))
        self.host.rename("g", b.id, "Trip")                          # named by the user: said by that name
        got = tool_gateway.call(self.rows, "c1", "book_add", {"text": "x"})
        self.assertTrue(got["isError"])
        self.assertIn("say which with `instance`", got["content"][0]["text"])
        self.assertIn(f"Book 'Trip' (id {b.id})", got["content"][0]["text"])
        self.assertFalse(tool_gateway.call(self.rows, "c1", "book_add", {"text": "x", "instance": b.id})["isError"])
        self.assertIn("you may not use Book 'Trip'",
                      tool_gateway.call(self.rows, "c2", "book_add", {"text": "x", "instance": b.id})
                      ["content"][0]["text"])

    def test_what_is_refused_is_said_to_the_agent(self):
        self.assertIn("no such tool", tool_gateway.call(self.rows, "c1", "notes_nope", {})["content"][0]["text"])
        self.assertIn("not an actor this platform runs",
                      tool_gateway.call(self.rows, "zzz", "notes_add", {})["content"][0]["text"])


@socket_mode.in_process("the sessions' rows, faked (Sessions.list)")
class GatewayServedTest(GatewayBase):
    """The apps' MCP server at /mcp/<actor>, and `galaxia apps` reaching the same through the platform."""

    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.httpd.app_host._write_fn = insert_here
        self.hosts.append(self.httpd.app_host)
        rows = self.rows
        agent_parts(self.httpd.agent_api).sessions.list = lambda: listed_all(rows)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)                          # stopped before the home goes
        self.port = self.httpd.server_port

    def rpc(self, actor, method, params=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        conn.request("POST", f"/mcp/{actor}", json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                                                          "params": params or {}}),
                     {"Content-Type": "application/json"})
        r = conn.getresponse()
        got = json.loads(r.read())
        conn.close()
        return got

    def test_a_closed_server_s_host_is_no_longer_the_gateway_s(self):
        self.assertIs(tool_gateway.HOST, self.httpd.app_host)
        self.assertTrue(served(self.rows[0]))
        self.httpd.shutdown()
        self.httpd.server_close()
        self.assertIsNone(tool_gateway.HOST)
        self.assertFalse(served(self.rows[0]))                  # a session started after it: given no tools of a closed host

    def test_the_mcp_server_lists_instructs_and_calls(self):
        init = self.rpc("c1", "initialize", {"protocolVersion": "2025-06-18"})["result"]
        self.assertEqual(init["serverInfo"]["name"], "ag-apps")
        self.assertIn("Keep notes with notes_add.", init["instructions"])
        names = [t["name"] for t in self.rpc("c1", "tools/list")["result"]["tools"]]
        self.assertEqual(names, [*tool_gateway.AG_TOOL_NAMES, "notes_add", "notes_picked"])
        got = self.rpc("c1", "tools/call", {"name": "notes_add", "arguments": {"text": "milk"}})["result"]
        self.assertEqual(got["content"][0]["text"], "kept")
        self.assertIsNotNone(__import__("application_layer.server.mcp", fromlist=["listed"]).listed(tool_gateway.endpoint("c1")))
        self.assertIn("not an actor", json.dumps(self.rpc("zzz", "tools/list")))

    def post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        r = conn.getresponse()
        got = (r.status, json.loads(r.read() or b"{}"))
        conn.close()
        return got

    def test_the_routes_refuse_a_group_s_app_in_a_task(self):
        notes = self.httpd.app_host.open("notes", "g", self.folder)
        status, got = self.post("/api/tasks", {"gatherer": "g", "do": "add", "to": "c1", "items": ["app:" + notes.id]})
        self.assertGreaterEqual(status, 400)
        self.assertIn("isn't put in a task", got.get("error", ""))
        status, got = self.post("/api/apps/attach", {"gatherer": "g", "instance": notes.id, "channel": "c1"})
        self.assertEqual(status, 409)
        self.assertIn("every agent of the group can use Notes", got.get("error", ""))
        status, _ = self.post("/api/apps/open", {"app": "notes", "gatherer": "g", "folder": self.folder, "channel": "c1"})
        self.assertEqual(status, 200)                                                # opened, in no task
        self.assertEqual(tasks.of("g")["tasked"], {})

    def test_ag_apps_lists_and_calls_as_the_actor_it_runs_in(self):
        env = {"GALAXIA_PLATFORM": f"http://127.0.0.1:{self.port}", "GALAXIA_AGENT": "c3"}
        for v in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
            env[v] = ""
        with unittest.mock.patch.dict(os.environ, env):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(apps_cli.main(["call", "notes_add", '{"text": "from the shell"}']), 0)
            self.assertEqual(out.getvalue().strip(), "kept")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(apps_cli.main([]), 0)
            listed = out.getvalue()
            self.assertIn("Notes (notes) -- you may use:", listed)
            self.assertIn("notes_add(text): Add a note.", listed)
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                self.assertEqual(apps_cli.main(["call", "notes_add", "not json"]), 1)
            self.assertIn("not JSON", err.getvalue())

    def as_actor(self, actor):
        """os.environ as a session `actor` of this platform has it: agapps asks as it."""
        return unittest.mock.patch.dict(os.environ, {"GALAXIA_PLATFORM": f"http://127.0.0.1:{self.port}", "GALAXIA_AGENT": actor,
                                                     "CLAUDE_CODE_SESSION_ID": "", "CODEX_THREAD_ID": ""})

    def test_agapps_calls_from_an_agent_s_own_python_checked_as_any_call(self):
        access.ROWS = lambda: self.rows                       # (the server's sessions, as the test has them)
        write_app(self.apps_dir, "book", book_toml("many", "task"), BOOK)
        self.httpd.app_host.find()
        with self.as_actor("c1"):
            self.assertEqual(agapps.app("notes").add(text="from python"), "kept")     # a method per tool
            self.assertEqual(agapps.call("notes_add", {"text": "again"}), "kept")      # or by its full name
            self.assertEqual(agapps.call("notes_add", text="raw", raw=True),
                             {"content": [{"type": "text", "text": "kept"}], "isError": False})
            with self.assertRaises(agapps.AppError) as refused:
                agapps.app("book").add(text="x")                                         # a task's app, in none of c1's
            self.assertIn("you may use none of its instances", str(refused.exception))
            book = self.httpd.app_host.open("book", "g", self.folder)
            task_links.change("g", lambda: tasks.add("g", "c1", ["app:" + book.id]))     # c1 and the Book: one task
            self.assertEqual(agapps.app("book").add(text="y"), "kept")
            self.assertIn(book.id, agapps.mine())
            self.assertIn("Book (book)", agapps.installed())
            self.assertIn("book_add", agapps.about("book"))
            with self.assertRaises(agapps.AppError) as unknown:
                agapps.app("notes").nope()
            self.assertIn("no such tool", str(unknown.exception))
        with self.as_actor("tmp-2"):                                                     # codex, not in the task
            with self.assertRaises(agapps.AppError) as refused:
                agapps.app("book", book.id).add(text="z")
            self.assertIn("you may not use Book", str(refused.exception))
        with self.as_actor(""), self.assertRaises(agapps.AppError) as nobody:
            agapps.mine()
        self.assertIn("not run by an actor", str(nobody.exception))
        self.httpd.app_host.flush()
        self.assertEqual([e["payload"]["text"] for e in self.httpd.app_host.read("book", book, ["book.added"])], ["y"])

    @unittest.skipUnless(shutil.which("python3", path="/usr/bin"), "no system python3")
    def test_agapps_is_imported_by_name_in_a_python_of_its_own(self):
        """As an agent's script imports it: by its name, in the system's Python -- not ag's -- with ag's PYLIB on
        PYTHONPATH (galaxia/cli/main.py), loading nothing of ag's."""
        script = ("import agapps, sys\n"
                  "print(agapps.app('notes').add(text='from a script'))\n"
                  "ours = ('ag', 'application_layer', 'agent_layer', 'galaxia', 'harness_kit')\n"
                  "print(' '.join(m for m in sys.modules if m.split('.')[0] in ours) or 'standalone')\n")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
        env.update({"PYTHONPATH": PYLIB, "GALAXIA_PLATFORM": f"http://127.0.0.1:{self.port}", "GALAXIA_AGENT": "c1",
                    "CLAUDE_CODE_SESSION_ID": "", "CODEX_THREAD_ID": ""})
        done = subprocess.run(["/usr/bin/python3", "-c", script], env=env, cwd=self.tmp.name, capture_output=True,
                              text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.split()), (0, ["kept", "standalone"]), done.stderr)

    def test_what_agapps_makes_of_a_result_s_parts(self):
        from galaxia.cli import actors
        self.assertEqual(agapps.ACTOR_VARS, actors.ACTOR_VARS)                    # who asks: as `galaxia actors` says
        self.assertEqual(agapps._part({"type": "text", "text": '{"a": [1]}'}), {"a": [1]})         # JSON, parsed
        self.assertEqual(agapps._part({"type": "text", "text": "[not json"}), "[not json")
        self.assertEqual(agapps._part({"type": "text", "text": "- [ ] a line"}), "- [ ] a line")
        pic = agapps._part({"type": "image", "mimeType": "image/png", "data": "iVBORw=="})
        self.assertEqual((pic.mime_type, pic.data), ("image/png", b"\x89PNG"))
        self.assertTrue(pic.save(self.tmp.name).endswith("picture.png"))


REMOTE = NOTES.replace('name = "notes"', 'name = "far_notes"').replace(
    'python = "backend:NotesApp"', 'command = ["python", "-m", "backend"]'
).replace('name = "notes.added"', 'name = "far_notes.added"')

FAR_BACKEND = '''
"""The test app on galaxia_app, a process of its own: what NotesApp does, over its stdin and stdout."""
import os

from galaxia_app import Response, connect


def setup(galaxia):
    galaxia.instances.on_open(lambda here, args: {"title": args.get("title", "Notes"), "data": {"pid": os.getpid()}})
    galaxia.agents.on_attached(lambda here, channel: here.panels.tell({"hello": channel}))

    @galaxia.tools.handle("add")
    def add(here, args, caller):
        if args.get("text") == "crash":
            os._exit(9)                                   # dies mid-call: the platform starts it again
        here.events.insert([{"type": "far_notes.added", "payload": {"text": args["text"]},
                             "properties": {"by": caller.channel or "user"}}], channel=caller.channel)
        print("a stray print: the log's, never the protocol's")
        return "kept"

    @galaxia.requests.handle
    def request(here, req):
        if req.path == "count":
            return {"n": len(here.events.read(["far_notes.added"])), "method": req.method, "pid": os.getpid()}
        if req.path == "ticks":
            return Response.events(("tick", {"n": i}) for i in range(3))
        if req.path == "frames":
            return Response.chunks((bytes([i]) * 4 for i in range(3)), "application/octet-stream")
        if req.path == "secret":
            here.agents.send("c9", "hi")                  # an actor not attached: refused (no message_actors)
        return Response(404, b"none")


if __name__ == "__main__":
    galaxia = connect()
    setup(galaxia)
    galaxia.run()
'''


class ServedTest(HostBase):
    """The routes, an app in its own process reaching the host, and each app's own origin."""

    def setUp(self):
        super().setUp()
        write_app(self.apps_dir, "far_notes", REMOTE, FAR_BACKEND)
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.httpd.app_host._write_fn = insert_here
        self.hosts.append(self.httpd.app_host)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)                          # stopped before the home goes
        self.port = self.httpd.server_port

    def ask(self, method, path, body=None, host=None, origin=None, port=None):
        port = port or self.port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        headers = {"Host": host or f"127.0.0.1:{port}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if origin:
            headers["Origin"] = origin
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        return r.status, dict(r.getheaders()), raw

    def api(self, method, path, body=None):
        status, _, raw = self.ask(method, path, body)
        return status, json.loads(raw)

    def test_the_page_opens_attaches_and_reads(self):
        status, got = self.api("GET", "/api/apps?gatherer=g")
        self.assertEqual(status, 200)
        self.assertEqual({a["name"] for a in got["apps"] if not a["first_party"]}, {"notes", "far_notes"})
        status, inst = self.api("POST", "/api/apps/open", {"app": "notes", "gatherer": "g", "folder": self.folder,
                                                           "channel": "c1"})
        self.assertEqual(status, 200)
        status, got = self.api("POST", "/api/apps/call", {"app": "notes", "gatherer": "g", "instance": inst["id"],
                                                          "tool": "add", "args": {"text": "x"}})
        self.assertEqual((status, got["isError"]), (200, False))
        self.httpd.app_host.flush()
        status, got = self.api("GET", f"/api/apps/events?app=notes&gatherer=g&instance={inst['id']}&types=notes.added")
        self.assertEqual([e["payload"] for e in got["events"]], [{"text": "x"}])
        for gone in ("/api/apps/insert", "/api/apps/answer"):          # the old kit's: a panel's are its connection's
            status = self.ask("POST", gone, {"app": "notes", "gatherer": "g", "instance": inst["id"]})[0]
            self.assertEqual(status, 404, gone)
        self.assertEqual(self.api("GET", "/api/apps/events?app=notes&gatherer=g&instance=nope&types=x")[0], 404)
        status, got = self.api("POST", "/api/apps/rename", {"gatherer": "g", "instance": inst["id"], "name": " Trip "})
        self.assertEqual((status, got["name"]), (200, "Trip"))
        self.assertEqual(self.api("GET", "/api/apps?gatherer=g")[1]["instances"][0]["name"], "Trip")
        self.assertEqual(self.api("POST", "/api/apps/rename", {"gatherer": "g", "instance": "nope", "name": "x"})[0], 404)
        self.assertEqual(self.api("POST", "/api/apps/rename", {"gatherer": "g", "instance": inst["id"], "name": 3})[0], 400)

    def test_an_app_lists_the_agents_with_the_avatars_and_hues_the_page_s_home_lists(self):
        """agents.list (the LaTeX editor's and the Files app's actors: their tree, conflict boxes and "Send to an actor"
        menu) as the page lists them: each agent with the avatar and hue the home gives it -- the application's, which
        the agent layer's home has none of -- those attached and (`all`) the group's every actor; and the pane's actor
        (agents.view's) from the same home."""
        _, inst = self.api("POST", "/api/apps/open", {"app": "notes", "gatherer": "g", "folder": self.folder})
        host, at = self.httpd.app_host, {"id": inst["id"], "gatherer": "g"}
        host.attach("g", inst["id"], "c1")
        _, home = self.api("GET", "/api/home")
        listed = {a["channel"]: a for g in home["gatherers"] if g["name"] == "g" for a in g["agents"]}
        self.assertEqual(set(listed), {"c1", "c2"})
        self.assertTrue(all(a["avatar"] and a["avatar_hue"] for a in listed.values()), listed)
        faces = lambda got: {a["channel"]: (a["avatar"], a["hue"]) for a in got}          # noqa: E731
        self.assertEqual(faces(app_calls.serve(host, "notes", "agents.list", {"instance": at})),
                         {"c1": (listed["c1"]["avatar"], listed["c1"]["avatar_hue"])})
        notes = host.hosted("notes")
        m = notes.manifest
        actors = dataclasses.replace(m, capabilities=dataclasses.replace(m.capabilities, actors=True))
        with unittest.mock.patch.object(notes, "manifest", actors):                # the group's every actor (`all`)
            got = app_calls.serve(host, "notes", "agents.list", {"all": True, "instance": at})
        self.assertEqual([a["channel"] for a in got], ["c1", "c2"])                  # the one attached first
        self.assertEqual(faces(got), {c: (a["avatar"], a["avatar_hue"]) for c, a in listed.items()})
        ctx = app_calls._Ctx(host, app_capabilities.principal(host, "notes"), host.instance("g", inst["id"]), None)
        (_, actor), _ = pane.listed(ctx, "g", "c1")
        self.assertEqual((actor["avatar"], actor["avatar_hue"]), (listed["c1"]["avatar"], listed["c1"]["avatar_hue"]))

    def test_an_app_and_the_agents_working_with_it_are_one_task(self):
        """task_links.py through the routes: an app opened by an agent put in a task with it; another the reader attaches
        put in it too, and detached taken out; the app closed, out of it. (An app of the agents in its task: a group's
        is in no task.)"""
        write_app(self.apps_dir, "book", book_toml("per-folder", "task"), BOOK)
        self.httpd.app_host.find()
        _, inst = self.api("POST", "/api/apps/open", {"app": "book", "gatherer": "g", "folder": self.folder,
                                                      "channel": "c1"})
        item, host = "app:" + inst["id"], self.httpd.app_host
        tasked = lambda: self.api("GET", "/api/apps?gatherer=g")[1]["tasks"]["tasked"]   # noqa: E731
        agents = lambda: host.agents_of(host.instance("g", inst["id"]))                    # noqa: E731
        self.assertEqual(set(tasked()), {"c1", item})
        self.assertEqual(self.api("POST", "/api/apps/attach", {"gatherer": "g", "instance": inst["id"],
                                                               "channel": "c2"})[0], 200)
        self.assertEqual((set(tasked()), agents()), ({"c1", "c2", item}, ["c1", "c2"]))
        self.assertEqual(self.api("POST", "/api/apps/detach", {"gatherer": "g", "instance": inst["id"],
                                                               "channel": "c2"})[0], 200)
        self.assertEqual((set(tasked()), agents()), ({"c1", item}, ["c1"]))
        self.assertEqual(self.api("POST", "/api/apps/close", {"gatherer": "g", "instance": inst["id"]})[0], 200)
        self.assertEqual(tasked(), {})
        self.assertEqual(self.api("POST", "/api/apps/attach", {"gatherer": "g", "instance": "nope", "channel": "c2"})[0],
                         404)

    def test_what_adding_an_app_to_an_actor_or_a_task_does_is_the_user_s_to_choose(self):
        """app_policy.py through the routes: the apps listed as the user chose (on the Apps page: /api/apps/settings); an
        app that doesn't join tasks, opened for an actor, only opened, and refused into a task; one with any number
        opened again at its folder (`reuse`)."""
        write_app(self.apps_dir, "book", book_toml("per-folder", "task"), BOOK)
        shelf = (book_toml("many", "group").replace("book", "shelf").replace("Book", "Shelf")
                 .replace('access = "group"', 'access = "group"\non_task = "folder"'))
        write_app(self.apps_dir, "shelf", shelf, BOOK.replace("book.added", "shelf.added"))
        self.httpd.app_host.find()
        on_task = lambda: {a["name"]: a["on_task"] for a in self.api("GET", "/api/apps?gatherer=g")[1]["apps"]  # noqa: E731
                           if not a["first_party"]}
        self.assertEqual(on_task(), {"book": "join", "far_notes": "no", "notes": "no", "shelf": "folder"})
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "book", "on_task": "folder"}),
                         (200, {"on_task": "folder"}))
        self.assertEqual(on_task()["book"], "folder")
        status, got = self.api("POST", "/api/apps/settings", {"app": "notes", "on_task": "join"})
        self.assertEqual(status, 400)                                     # a group app is in no task
        self.assertIn("one of folder, no", got["error"])
        _, book = self.api("POST", "/api/apps/open", {"app": "book", "gatherer": "g", "folder": self.folder,
                                                      "channel": "c1"})
        self.assertEqual(tasks.of("g")["tasked"], {})                     # only opened: in no task, none attached
        self.assertEqual(self.httpd.app_host.agents_of(self.httpd.app_host.instance("g", book["id"])), [])
        status, got = self.api("POST", "/api/tasks", {"gatherer": "g", "do": "add", "to": "c1",
                                                      "items": ["app:" + book["id"]]})
        self.assertEqual(status, 400)
        self.assertIn("Book isn't added to a task", got["error"])
        self.assertEqual(self.api("POST", "/api/apps/settings", {"app": "book", "on_task": "join"})[0], 200)
        with open(app_settings.path()) as fh:
            self.assertEqual(json.load(fh), {})                           # its own again: no choice kept
        self.api("POST", "/api/apps/open", {"app": "book", "gatherer": "g", "folder": self.folder, "channel": "c1"})
        self.assertEqual(set(tasks.of("g")["tasked"]), {"c1", "app:" + book["id"]})
        at = lambda reuse: self.api("POST", "/api/apps/open", {"app": "shelf", "gatherer": "g", "folder": self.folder,  # noqa: E731
                                                               "reuse": reuse})[1]["id"]
        first = at(True)
        self.assertEqual(at(True), first)                                 # the one open there
        self.assertNotEqual(at(False), first)                             # any number: a new one

    def test_a_task_made_answers_at_once_its_app_s_backend_told_of_its_agents_after(self):
        """POST /api/tasks attaches each agent of the task to its apps (task_links.py), and answers then -- not once the
        app's backend has heard of each: a backend slow to take it (here, held; Notepad's reads what it holds, which
        waits for the host's records written before it) holds up no request. The backend is told after, in order: an agent attached, then detached."""
        write_app(self.apps_dir, "slow_book", slow_book_toml(), SLOW_BOOK)
        host = self.httpd.app_host
        host.find()
        writes = host._write_fn
        host._write_fn = lambda *a: (time.sleep(0.5), writes(*a))      # each record's write slow, as on a busy machine
        _, inst = self.api("POST", "/api/apps/open", {"app": "slow_book", "gatherer": "g", "folder": self.folder})
        backend = host.backend("slow_book")
        began = time.monotonic()
        status, got = self.api("POST", "/api/tasks", {"gatherer": "g", "do": "add", "to": "c1",
                                                      "items": ["c2", "app:" + inst["id"]]})
        took = time.monotonic() - began
        self.assertEqual((status, got["attached"]), (200, {"c1": [inst["id"]], "c2": [inst["id"]]}))
        self.assertLess(took, 5.0)                                     # answered with the backend held (not told yet)
        self.assertEqual(backend.told, [])
        self.assertEqual(host.agents_of(host.instance("g", inst["id"])), ["c1", "c2"])   # attached: kept at once
        self.assertEqual(self.api("POST", "/api/tasks", {"gatherer": "g", "do": "out", "items": ["c2"]})[0], 200)
        self.assertEqual(host.agents_of(host.instance("g", inst["id"])), ["c1"])
        backend.release.set()
        host.told_backends()
        self.assertEqual(backend.told, [("attached", "c1"), ("attached", "c2"), ("detached", "c2")])

    def test_a_backend_is_told_nothing_more_of_an_instance_closed(self):
        write_app(self.apps_dir, "slow_book", slow_book_toml(), SLOW_BOOK)
        host = self.httpd.app_host
        host.find()
        a, b = host.open("slow_book", "g", self.folder), host.open("slow_book", "g", tempfile.mkdtemp(dir=self.tmp.name))
        backend = host.backend("slow_book")
        host.attach("g", a.id, "c1")                                   # (held: the backend not told yet)
        host.attach("g", b.id, "c2")
        host.close_instance("g", b.id)
        backend.release.set()
        host.told_backends()
        self.assertEqual(backend.told, [("attached", "c1")])

    def test_an_app_in_its_own_process_is_opened_called_and_asked_over_its_stdin_and_stdout(self):
        status, inst = self.api("POST", "/api/apps/open", {"app": "far_notes", "gatherer": "g",
                                                           "folder": self.folder, "channel": "c1"})
        self.assertEqual(status, 200, inst)
        self.assertEqual(inst["title"], "Notes")                           # its own process opened it
        pid = inst["data"]["pid"]
        self.assertNotEqual(pid, os.getpid())
        status, got = self.api("POST", "/api/apps/call", {"app": "far_notes", "gatherer": "g", "instance": inst["id"],
                                                          "tool": "add", "args": {"text": "far"}})
        self.assertEqual((status, got["isError"]), (200, False), got)
        self.httpd.app_host.flush()
        events = self.httpd.app_host.read("far_notes", self.httpd.app_host.instance("g", inst["id"]),
                                          ["far_notes.added"])
        self.assertEqual([e["payload"] for e in events], [{"text": "far"}])
        port = self.app_port("far_notes")                                   # its panel's own origin
        status, _, raw = self.ask("GET", f"/api/count?gatherer=g&instance={inst['id']}", port=port)
        self.assertEqual((status, json.loads(raw)), (200, {"n": 1, "method": "GET", "pid": pid}))
        status, headers, raw = self.ask("GET", f"/api/ticks?gatherer=g&instance={inst['id']}", port=port)
        self.assertEqual(status, 200)                                       # its stream, as server-sent events
        self.assertIn("text/event-stream", headers["content-type"])
        self.assertEqual([json.loads(line[5:]) for line in raw.decode().splitlines() if line.startswith("data:")],
                         [{"n": 0}, {"n": 1}, {"n": 2}])
        status, headers, raw = self.ask("GET", f"/api/frames?gatherer=g&instance={inst['id']}", port=port)
        self.assertEqual((status, raw), (200, b"\x00" * 4 + b"\x01" * 4 + b"\x02" * 4))   # a chunked body, raw bytes
        status, _, raw = self.ask("GET", f"/api/secret?gatherer=g&instance={inst['id']}", port=port)
        self.assertEqual(status, 403)                                       # refused it by its capabilities
        self.assertIn(b"message_actors", raw)
        log = os.path.join(home.GALAXIA, "apps", "far_notes", "log")
        with open(log) as fh:
            said = fh.read()
        self.assertIn("a stray print: the log's, never the protocol's", said)
        self.assertIn("connected: galaxia_app", said)

    def test_an_app_s_process_that_dies_is_started_again_and_stops_with_the_platform(self):
        _, inst = self.api("POST", "/api/apps/open", {"app": "far_notes", "gatherer": "g", "folder": self.folder})
        proc = self.httpd.app_host.backend("far_notes").process
        first = proc.pid
        status, got = self.api("POST", "/api/apps/call", {"app": "far_notes", "gatherer": "g", "instance": inst["id"],
                                                          "tool": "add", "args": {"text": "crash"}})
        self.assertEqual((status, got["isError"]), (200, True))            # the call failed: its process died
        status, got = self.api("POST", "/api/apps/call", {"app": "far_notes", "gatherer": "g", "instance": inst["id"],
                                                          "tool": "add", "args": {"text": "again"}})
        self.assertEqual((status, got["isError"]), (200, False), got)      # started again (after 1 s)
        self.assertNotEqual(proc.pid, first)
        second = proc.pid
        self.httpd.app_host.close()
        self.assertIsNone(proc.pid)
        with self.assertRaises(ProcessLookupError):
            os.kill(second, 0)
        with open(os.path.join(home.GALAXIA, "apps", "far_notes", "log")) as fh:
            said = fh.read()
        self.assertIn("ended: exit status 9", said)
        self.assertIn("restarting in 1 s", said)

    def app_port(self, name):
        return int(self.httpd.app_host.origin(name).rsplit(":", 1)[1])

    def test_an_app_s_origin_serves_its_panel_and_backend_and_nothing_of_the_platform(self):
        port, far = self.app_port("notes"), self.app_port("far_notes")
        self.assertEqual(self.httpd.app_host.origin("notes"), f"http://127.0.0.1:{port}")
        self.assertEqual(len({port, far, self.port}), 3)                              # each app a port of its own
        status, headers, raw = self.ask("GET", "/", port=port)
        self.assertEqual((status, raw), (200, b"<!doctype html><title>Notes</title>"))
        self.assertIn(f"frame-ancestors 'self' http://127.0.0.1:{self.port}", headers["content-security-policy"])
        self.assertEqual(headers["origin-agent-cluster"], "?1")                    # its own agent cluster: a process
        self.assertEqual(self.ask("GET", "/api/home", port=port)[0], 404)          # the platform's: not here
        self.assertEqual(self.ask("GET", "/api/apps", port=port)[0], 404)
        self.assertEqual(self.ask("GET", "/../app.toml", port=port)[0], 404)
        self.assertEqual(self.ask("GET", "/%2e%2e/backend.py", port=port)[0], 404)
        self.assertEqual(self.ask("GET", "/", port=port, host=f"evil.example:{port}")[0], 403)   # a name rebound to it
        self.assertEqual(self.ask("GET", "/", host=f"notes.localhost:{self.port}")[0], 403)   # its old origin: gone
        _, inst = self.api("POST", "/api/apps/open", {"app": "notes", "gatherer": "g", "folder": self.folder})
        status, headers, raw = self.ask("GET", f"/api/count?gatherer=g&instance={inst['id']}", port=port)
        self.assertEqual((status, json.loads(raw)), (200, {"n": 0, "method": "GET"}))
        self.assertEqual(headers["origin-agent-cluster"], "?1")                    # (its backend's answers too)
        status, _, raw = self.ask("GET", f"/api/count?gatherer=g&instance={inst['id']}", port=far)
        self.assertEqual(status, 404)                                    # another app's port: its instance, not here
        q = f"/api/count?gatherer=g&instance={inst['id']}"
        self.assertEqual(self.ask("POST", q, {}, port=port)[0], 403)                 # a write from no origin
        for other in (f"http://127.0.0.1:{far}", f"http://127.0.0.1:{self.port}", f"http://localhost:{port}"):
            self.assertEqual(self.ask("POST", q, {}, port=port, origin=other)[0], 403, other)
        self.assertEqual(self.ask("POST", q, {}, port=port, origin=f"http://127.0.0.1:{port}")[0], 200)
        status, headers, raw = self.ask("GET", "/_galaxia/galaxia.js", port=port)   # the panel kit, on its origin
        self.assertEqual(status, 200)
        self.assertIn("window.Galaxia", raw.decode())
        for gone in ("/_ag/galaxia.js", "/_ag/app.js"):                    # its old names: gone
            self.assertEqual(self.ask("GET", gone, port=port)[0], 404, gone)
            self.assertIn("javascript", headers["content-type"])
        status, _, raw = self.ask("POST", "/api/apps/open", {"app": "notes", "gatherer": "g"}, port=port)
        self.assertEqual((status, raw), (403, b"only the app's own panel may do that"))     # the app's /api, not ours


if __name__ == "__main__":
    unittest.main()
