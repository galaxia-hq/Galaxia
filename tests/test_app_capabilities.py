"""What an app may call, checked by the platform on every call (application_layer/server/apps/capabilities.py over
galaxia_interface's capabilities.py): each call refused without the capability it needs and allowed with it -- both ways
in: its backend's, as its process's connection serves it (apps/calls.py's `serve`), and its panel's (`check` with
side="panel", as the panel's postMessage path asks it)."""

import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
from application_layer.server.app_backend import AppError, Instance  # noqa: E402
from application_layer.server.apps import calls, capabilities  # noqa: E402
from galaxia_interface import definition  # noqa: E402
from galaxia_interface import capabilities as rules  # noqa: E402
from galaxia_interface.errors import Invalid, NotFound, Refused  # noqa: E402
from galaxia_interface.manifest import CAPABILITIES, parse  # noqa: E402

ATTACHED, OTHER = "c-attached", "c-other"


def manifest(**caps):
    """An app asking `caps` (reads: a list), with its own event type, a panel and a backend."""
    return parse({"name": "probe", "label": "Probe", "version": "1", "backend": {"command": ["python", "x"]},
                  "panel": {"entry": "index.html"}, "events": [{"name": "probe.seen"}],
                  "capabilities": caps})


class StubHost:
    """What the check and calls.serve ask of the host before anything is done: the app's manifest, the instance, and
    its attached agents."""

    def __init__(self, m):
        self.m = m
        self.lock = threading.RLock()
        self.inst = Instance("0123456789abcdef", "probe", "g", folder="/work")
        self.instances = {self.inst.id: self.inst}
        self.served = []

    def hosted(self, name):
        if name != "probe":
            raise AppError(f"{name}: no such app", 404)
        return type("Hosted", (), {"manifest": self.m})()

    def instance(self, gatherer, iid, app=None):
        raise AppError("no such instance", 404)

    def agents_of(self, instance):
        return [ATTACHED]


#: Each call that needs a capability: (call, its arguments, the capability, side). An agent-addressed call is made to an
#: attached agent unless its arguments name OTHER.
NEEDS = [
    ("agents.send", {"channel": ATTACHED, "text": "hi"}, "message_agents", "backend"),
    ("agents.send", {"channel": OTHER, "text": "hi"}, "message_actors", "backend"),
    ("agents.answer", {"channel": ATTACHED, "call": "q1", "choice": {}}, "message_agents", "backend"),
    ("agents.answer", {"channel": OTHER, "call": "q1", "choice": {}}, "message_actors", "backend"),
    ("agents.interrupt", {"channel": ATTACHED}, "message_agents", "backend"),
    ("agents.interrupt", {"channel": OTHER}, "message_actors", "backend"),
    ("agents.start", {"text": "go"}, "message_agents", "backend"),
    ("agents.start", {"text": "go", "attach": False}, "message_actors", "backend"),
    ("agents.list", {"all": True}, "actors", "backend"),
    ("agents.states", {"all": True}, "actors", "backend"),
    ("agents.state", {"channel": OTHER}, "actors", "backend"),
    ("agents.transcript", {"channel": ATTACHED}, "transcript", "backend"),
    ("notices.send", {"title": "t"}, "notify", "backend"),
    ("notices.clear", {"which": "k"}, "notify", "backend"),
    ("ui.show", {"channel": OTHER}, "message_actors", "panel"),
    ("ui.actors", {}, "actors", "panel"),
    ("ui.native_place", {"place": {}}, "native_view", "panel"),
    ("ui.native_release", {}, "native_view", "panel"),
    ("ui.native_stills", {}, "native_view", "panel"),
    ("ui.native_drawn", {"target": "T1"}, "native_view", "panel"),
    ("machines.list", {}, "machines", "backend"),
    ("machines.add", {"name": "vm", "reach": ["ssh", "vm", "python3"]}, "machines", "backend"),
    ("machines.remove", {"name": "vm"}, "machines", "backend"),
    ("machines.port", {"port": 8000}, "machines", "backend"),
] + [(c.name, {p.rstrip("?"): _v for p, _v in ((p, {"string": "x", "boolean": True, "integer": 1, "number": 1.0,
                                                    "object": {}, "array": [], "bytes": b"x"}[t])
                                                 for p, t in c.params.items() if not p.endswith("?"))},
      "docs", "backend") for c in definition.CALLS.values() if c.name.startswith("docs.")]


#: The calls the Python server, frozen since step 15, serves none of (1.6: the TypeScript platform's): their check alone.
UNSERVED = ("machines.list", "machines.add", "machines.remove", "machines.port")


class CheckTest(unittest.TestCase):
    def test_every_call_that_names_a_capability_is_in_the_table(self):
        named = {c.name for c in definition.CALLS.values() if c.capability}
        self.assertLessEqual(named, {n for n, _, _, _ in NEEDS})

    def test_each_call_refused_without_its_capability_and_allowed_with_it_both_ways_in(self):
        for call, args, cap, side in NEEDS:
            with self.subTest(call=call, args=args):
                without = StubHost(manifest())
                withit = StubHost(manifest(**{cap: True}))
                for way in ("backend", "panel"):
                    if definition.CALLS[call].where == definition.PANEL and way == "backend":
                        continue                                  # (the panel's alone: below)
                    with self.assertRaises(AppError) as ctx:
                        capabilities.check(without, "probe", without.inst, call, args, way)
                    self.assertEqual(ctx.exception.status, 403)
                    self.assertIn(cap, str(ctx.exception))
                    capabilities.check(withit, "probe", withit.inst, call, args, way)   # allowed
                if definition.CALLS[call].where != definition.PANEL and call not in UNSERVED:   # the backend's way in
                    with self.assertRaises(AppError) as ctx:
                        calls.serve(without, "probe", call, {**args, "instance": {"id": without.inst.id,
                                                                                  "gatherer": "g"}})
                    self.assertEqual(ctx.exception.status, 403, call)

    def test_reading_another_app_s_or_the_agents_events_needs_reads(self):
        host = StubHost(manifest())
        for types in (["probe.seen"], ["context_stream"], ["app_attached"]):         # its own, the context, the host's
            capabilities.check(host, "probe", host.inst, "events.read", {"types": types})
        for types in (["tool_call"], ["notes.added"], ["probe.seen", "user_message"]):
            for call in ("events.read", "events.subscribe"):
                with self.assertRaises(AppError) as ctx:
                    capabilities.check(host, "probe", host.inst, call, {"types": types})
                self.assertIn("reads", str(ctx.exception))
        reader = StubHost(manifest(reads=["tool_call", "notes.added"]))
        capabilities.check(reader, "probe", reader.inst, "events.read", {"types": ["tool_call", "notes.added"]})

    def test_inserting_only_its_own_types_and_the_context_types(self):
        host = StubHost(manifest(context=True))
        capabilities.check(host, "probe", host.inst, "events.insert",
                           {"events": [{"type": "probe.seen", "payload": {}}, {"type": "context_stream", "payload": {}}]})
        with self.assertRaises(AppError):
            capabilities.check(host, "probe", host.inst, "events.insert", {"events": [{"type": "user_message",
                                                                                        "payload": {}}]})

    def test_the_context_types_need_context(self):
        """What it says put in its agents' context -- a context_stream, an environment_update -- needs `context`
        (1.2), from its backend and its panel alike; its own types do not."""
        host = StubHost(manifest())
        for way in (definition.BACKEND, definition.PANEL):
            capabilities.check(host, "probe", host.inst, "events.insert",
                               {"events": [{"type": "probe.seen", "payload": {}}]}, way)
            for t in ("context_stream", "environment_update"):
                with self.assertRaises(AppError) as ctx:
                    capabilities.check(host, "probe", host.inst, "events.insert",
                                       {"events": [{"type": t, "payload": {}}], "channel": ATTACHED}, way)
                self.assertEqual(ctx.exception.status, 403)
                self.assertIn("capabilities.context", str(ctx.exception))
        self.assertIn(CAPABILITIES["context"], manifest(context=True).capabilities.asked())

    def test_message_actors_reaches_an_attached_agent_too(self):
        host = StubHost(manifest(message_actors=True))
        for call, args in (("agents.send", {"channel": ATTACHED, "text": "hi"}),
                           ("agents.answer", {"channel": ATTACHED, "call": "q", "choice": {}}),
                           ("agents.interrupt", {"channel": ATTACHED})):
            capabilities.check(host, "probe", host.inst, call, args)
        with self.assertRaises(AppError):                         # but an agent of its own: message_agents
            capabilities.check(host, "probe", host.inst, "agents.start", {"text": "go"})

    def test_the_transcript_of_an_agent_not_its_own_is_refused_whatever_it_asks(self):
        host = StubHost(manifest(transcript=True, actors=True))
        with self.assertRaises(AppError):
            capabilities.check(host, "probe", host.inst, "agents.transcript", {"channel": OTHER})

    def test_each_side_its_own_calls(self):
        host = StubHost(manifest(**{k: True for k in CAPABILITIES if k != "reads"}))
        with self.assertRaises(AppError) as ctx:
            capabilities.check(host, "probe", host.inst, "ui.focus", {"channel": ATTACHED}, "backend")
        self.assertIn("the panel's alone", str(ctx.exception))
        with self.assertRaises(AppError) as ctx:
            capabilities.check(host, "probe", host.inst, "panels.tell", {"message": {}}, "panel")
        self.assertIn("the backend's alone", str(ctx.exception))
        capabilities.check(host, "probe", host.inst, "ui.focus", {"channel": ATTACHED}, "panel")
        capabilities.check(host, "probe", None, "instances.list", {}, "backend")

    def test_arguments_as_the_definition_declares_them(self):
        host = StubHost(manifest(message_agents=True))
        for args, why in (({"channel": ATTACHED}, "text is required"), ({"channel": ATTACHED, "text": 3}, "string"),
                          ({"channel": ATTACHED, "text": "x", "extra": 1}, "takes no extra")):
            with self.assertRaises(AppError) as ctx:
                capabilities.check(host, "probe", host.inst, "agents.send", args)
            self.assertEqual(ctx.exception.status, 400)
            self.assertIn(why, str(ctx.exception))
        with self.assertRaises(AppError) as ctx:
            capabilities.check(host, "probe", host.inst, "agents.fly", {})
        self.assertEqual(ctx.exception.status, 404)

    def test_an_instance_not_the_app_s(self):
        host = StubHost(manifest())
        other = Instance("fedcba9876543210", "notes", "g")
        with self.assertRaises(AppError) as ctx:
            capabilities.check(host, "probe", other, "panels.count", {})
        self.assertEqual(ctx.exception.status, 403)

    def test_the_rules_alone_raise_by_kind(self):
        m = manifest()
        with self.assertRaises(Refused):
            rules.check(m, "notices.send", {"title": "t"})
        with self.assertRaises(NotFound):
            rules.check(m, "nope.call", {})
        with self.assertRaises(Invalid):
            rules.check(m, "notices.send", {})
        self.assertIn("notify", rules.refusal(m, "notices.send", {"title": "t"}))
        self.assertIsNone(rules.refusal(manifest(notify=True), "notices.send", {"title": "t"}))


if __name__ == "__main__":
    unittest.main()
