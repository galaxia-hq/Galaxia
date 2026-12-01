"""galaxia.agents.api, described as data (galaxia/agents/api/data/agent_api.json, definition.py): the data well formed, every
type it names described; what is generated of it (calls.py, types.py: every type of the wire) current and what the data
says; what is written by hand -- LocalAgentAPI's calls, errors.py's errors, the services' interfaces -- what the data
says, and the model's records the view and api/local map to and from the wire's of the same names field for field;
the calls the ones DESIGN.md's tables name, no more, no fewer. And its types turn into JSON and back unchanged (as they
go over the agent layer's socket), its errors too; and every read's answer, on a home of recorded sessions, is what the
data says it answers (definition.check: AnswersTest)."""

import collections.abc
import dataclasses
import enum
import inspect
import json
import os
import re
import typing
import unittest

from galaxia.agents import api
from galaxia.agents.model import errors, ports
from galaxia.agents.api import calls, definition, generate
from galaxia.agents.api import types as t
from galaxia.agents.model.plain import plain, typed

try:
    import jsonschema
except ImportError:                                  # (CI's and the venv's have it; the check is skipped without)
    jsonschema = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = definition.load()
PRIMITIVES = set(definition.PRIMITIVES)


def _through_json(value):
    return type(value).from_dict(json.loads(json.dumps(value.to_dict())))


def _design() -> str:
    with open(os.path.join(ROOT, "DESIGN.md"), encoding="utf-8") as fh:
        return fh.read()


def _plain(expr):
    return _loose(definition.plain_expression(expr, DATA["types"]))


#: The data's dict records, and the aliases the api's types.py makes: generated (generate.py), each a JSON object (or
#: value) at run time -- held to the data by `--check`, and to what the calls answer by AnswersTest.
DICT_RECORDS = {n for n, k in DATA["types"].items() if k.get("dict")}


def _loose(expr):
    """An expression with each dict record as the JSON object it is ("object"), as Python code that says Dict[str, Any]
    of one says it -- and a map of any value, or one of several dict records, the same."""
    if isinstance(expr, str):
        return "object" if expr in DICT_RECORDS else expr
    if "either" in expr:
        made = [_loose(e) for e in expr["either"]]
        return "object" if all(m == "object" for m in made) else {"either": made}
    out = {k: ([_loose(e) for e in v] if isinstance(v, list) else _loose(v)) for k, v in expr.items()}
    return "object" if out == {"map": "any"} else out


def _said(kind):
    """A Python annotation's expression, as `_plain` makes the data's."""
    return _loose(definition.expression(kind))


def _expressions(expr):
    """Every expression in `expr`, itself first."""
    yield expr
    if isinstance(expr, dict):
        for value in expr.values():
            for e in (value if isinstance(value, list) else [value]):
                yield from _expressions(e)


def _all_calls():
    yield "calls", DATA["calls"]
    for name, service in DATA["services"].items():
        yield f"services.{name}", service["calls"]
        yield f"services.{name}.events", service.get("events", {})
    yield "daemon", DATA["daemon"]["calls"]


class TypesTest(unittest.TestCase):
    def test_every_value_comes_back_from_json_as_it_was(self):
        values = [
            t.AgentNow(agent="a1", group="g", status="asking", code=t.StatusCode.ASKING, turn_over=False,
                       asking={"id": "q1", "kind": "question", "harness": "claude", "async": False, "at": 3.0,
                               "call": "q1", "questions": [{"id": None, "header": None, "question": "Which file?",
                                                            "multiSelect": False, "options": [{"label": "a.py",
                                                                                               "description": None}]}]},
                       failing={"at": 2.0, "first": 1.0, "attempts": 2, "status": 529, "error": "overloaded",
                                "retrying": True},
                       background=[{"id": "b1", "kind": "bash", "label": "npm test", "started": 1.0, "output": None,
                                    "event": None, "event_at": None, "written": None, "active": 1.0}],
                       queued=["and then the docs"], terminal=t.AgentTerminal(open=True, box="empty"), v=7,
                       context=t.ContextSize(51000, 200000), recap="tests"),
            t.AgentNow(agent="a2", group="g", status="idle", code=t.StatusCode.IDLE, v=1),
            t.AgentSummary(agent="a1", group="g", name=None, harness="claude", model=None, cwd="/w", role=None,
                           created=1.0, status=t.StatusCode.RUNNING),
            t.StartSpec(group="g", cwd="/w", harness="codex", driver=t.Driver.HEADLESS, message="hi",
                        role="coordinator",
                        contributions=t.Contributions(tools=[t.ToolServer("apps", "http://127.0.0.1:4200/mcp")],
                                                      hooks=[t.Hook("pre_tool_use", "http://127.0.0.1:4200/guard")],
                                                      instructions="You can use Notes.",
                                                      pollers=[t.PollerSpec("notes.pages", "galaxia_notes:Pages",
                                                                            {"every": 5})])),
            t.Started(agent="a3", v=9),
            t.Sent(v=10, queued=True),
            t.ModelSet(v=10, said="model:     claude-code/haiku"),
            t.Change(v=11, kind="agent", id="a1", set={"status": "idle"}),
            t.Event(row=5, type="user_message", at=3.0, agent="a1", text="hi", payload={"x": [1, 2]}),
            t.Ring(v=12, group="g", agent="a1", what="events"),
            t.Ring(v=13),
            t.Harness(name="codex", label="Codex", default=False, terminal=True, headless=True),
            t.Scope(groups=["g"], agents=["a1"], label="g/Work"),
            t.Scope(all=True, label="everything"),
            t.Covering(coordinator="c1", scope=t.Scope(groups=["g"], label="g")),
        ]
        for value in values:
            with self.subTest(type(value).__name__):
                self.assertEqual(_through_json(value), value)

    def test_a_value_goes_as_json_by_its_declared_type(self):
        """What a call takes or answers that is no dataclass -- bytes, a tuple -- as JSON has it, and back."""
        printed = typing.Optional[typing.Tuple[bytes, int, bool, typing.Optional[int]]]
        for kind, value in ((bytes, b"\x1b[1mhi\xff"), (typing.Tuple[str, bytes], ("image/png", b"\x89PNG")),
                            (printed, (b"", 3, True, None)), (typing.List[t.Ring], [t.Ring(v=1, group="g")])):
            with self.subTest(str(kind)):
                self.assertEqual(typed(kind, json.loads(json.dumps(plain(value)))), value)

    def test_status_codes_are_the_agent_layers_only(self):
        self.assertEqual([s.value for s in t.StatusCode],
                         ["starting", "running", "background", "asking", "idle", "stopped", "failed", "error",
                          "closed"])

    def test_errors_come_back_as_their_kind(self):
        for error in (api.NotFound("no agent a9"), api.Refused("no dialog on its screen", {"box": "draft"}),
                      api.Gone("exited"), api.Invalid("cols must be a number")):
            with self.subTest(type(error).__name__):
                back = api.AgentAPIError.from_dict(json.loads(json.dumps(error.to_dict())))
                self.assertIs(type(back), type(error))
                self.assertEqual((str(back), back.details), (str(error), error.details))


class DataTest(unittest.TestCase):
    """The data itself: its format, every name it uses described, and the protocol's version the wire checks."""

    def test_the_data_is_what_its_schema_says(self):
        if jsonschema is None:
            self.skipTest("no jsonschema here")
        with open(definition.SCHEMA, encoding="utf-8") as fh:
            schema = json.load(fh)
        jsonschema.Draft202012Validator.check_schema(schema)
        errs = list(jsonschema.Draft202012Validator(schema).iter_errors(DATA))
        self.assertEqual([f"{'/'.join(map(str, e.path))}: {e.message}" for e in errs], [])

    def test_every_type_named_is_a_primitive_or_described(self):
        named = set()
        for where, group in _all_calls():
            for name, call in group.items():
                for expr in [*(p["type"] for p in call["params"]), call.get("returns", "null")]:
                    named |= {e for e in _expressions(expr) if isinstance(e, str)}
        for kind in DATA["types"].values():
            for f in kind.get("fields", []):
                named |= {e for e in _expressions(f["type"]) if isinstance(e, str)}
            named |= set(kind.get("union", []))
            if "alias" in kind:
                self.assertIn(kind["alias"], PRIMITIVES)
            for member in kind.get("union", []):                  # each a record that names itself
                self.assertIn("tag", DATA["types"][member], member)
        self.assertEqual(named - PRIMITIVES - set(DATA["types"]), set())
        self.assertEqual(set(DATA["types"]) - named, set(), "described, named by nothing")

    def test_each_call_s_group_is_one_the_data_names(self):
        for name, call in DATA["calls"].items():
            self.assertIn(call["group"], DATA["groups"], name)
        for name, service in DATA["services"].items():
            self.assertTrue(all("away" in c for c in service["calls"].values()), name)

    def test_the_wire_speaks_the_data_s_protocol(self):
        from galaxia.agents.api import wire
        self.assertEqual(api.PROTOCOL_VERSION, DATA["protocol"])
        self.assertEqual(wire.hello()["protocol"], DATA["protocol"])

    def test_calls_py_is_what_the_data_makes(self):
        with open(generate.OUT, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), generate.made(), "stale: python -m galaxia.agents.api.generate")
        with open(generate.TYPES_OUT, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), generate.types_made(), "stale: python -m galaxia.agents.api.generate")
        self.assertEqual(generate.main(["--check"]), 0)

    def test_the_dict_records_are_the_data_s(self):
        """Each dict record a TypedDict of the api's types.py: its keys the record's fields, in order, those that may be
        left out not required; each alias the api's types.py makes, what it names."""
        from galaxia.agents.api import types as made
        for name in sorted(DICT_RECORDS):
            with self.subTest(name):
                kind = getattr(made, name)
                described = DATA["types"][name]["fields"]
                self.assertTrue(definition._is_typeddict(kind))
                self.assertEqual(list(typing.get_type_hints(kind)), [f["name"] for f in described])
                self.assertEqual(set(kind.__optional_keys__), {f["name"] for f in described if f.get("optional")})
        for name, described in DATA["types"].items():
            if "alias" in described and name not in ("AgentId", "Version"):
                self.assertEqual(definition.expression(getattr(made, name)), described["alias"], name)

    def test_only_a_dict_record_has_fields_left_out_or_others(self):
        for name, described in DATA["types"].items():
            if not described.get("dict"):
                self.assertNotIn("extra", described, name)
                for f in described.get("fields", []):
                    self.assertNotIn("optional", f, f"{name}.{f['name']}")


class HeldToTheDataTest(unittest.TestCase):
    """What is written by hand says what the data says."""

    def assertSignature(self, fn, call, where):
        sig, hints = inspect.signature(fn), typing.get_type_hints(fn)
        params = list(sig.parameters.values())[1:]
        self.assertEqual([p.name for p in params], [p["name"] for p in call["params"]], where)
        for p, d in zip(params, call["params"]):
            at = f"{where}({p.name})"
            self.assertEqual(p.kind == inspect.Parameter.KEYWORD_ONLY, bool(d.get("keyword")), f"{at}: named alone")
            self.assertEqual(p.default is not inspect.Parameter.empty, "default" in d, f"{at}: a default")
            if "default" in d:
                given = list(p.default) if isinstance(p.default, tuple) else p.default
                self.assertEqual(plain(given), d["default"], at)
            self.assertEqual(_said(hints[p.name]), _plain(d["type"]), at)
        answer = hints.get("return", type(None))
        if call.get("feed"):
            self.assertIs(typing.get_origin(answer), collections.abc.Iterator, f"{where}: a feed")
            answer = typing.get_args(answer)[0]
        self.assertEqual(_said(answer), _plain(call.get("returns", "null")), f"{where}: its answer")

    def test_what_is_served_is_local_api_s_calls_as_the_data_declares_them(self):
        from galaxia.agents.api.local import LocalAgentAPI
        local = {n: f for n, f in inspect.getmembers(LocalAgentAPI, inspect.isfunction) if not n.startswith("_")}
        served = {n for n, c in DATA["calls"].items() if c.get("served", True)}
        self.assertEqual(set(local), served)
        for name in sorted(served):
            with self.subTest(name):
                self.assertSignature(local[name], DATA["calls"][name], name)

    def test_the_generated_calls_are_the_data_s(self):
        """The Protocol, the client's calls and the table each side types a call by."""
        protocol = {n for n, f in inspect.getmembers(calls.AgentAPI, inspect.isfunction) if not n.startswith("_")}
        self.assertEqual(protocol, {n for n, c in DATA["calls"].items() if not c.get("transitional")})
        served = {n for n, c in DATA["calls"].items() if c.get("served", True)}
        self.assertEqual(set(calls.CALLS), served)
        for name in sorted(served):
            with self.subTest(name):
                self.assertSignature(getattr(calls.Calls, name), DATA["calls"][name], name)
                self.assertEqual([p.name for p in calls.CALLS[name].params],
                                 [p["name"] for p in DATA["calls"][name]["params"]])

    def test_the_services_interfaces_are_the_data_s(self):
        for name, interface in (("application", ports.Application),
                                ("contributions", ports.ContributionsProvider)):
            declared = {n: f for n, f in vars(interface).items() if not n.startswith("_") and callable(f)}
            self.assertEqual(set(declared), set(DATA["services"][name]["calls"]), name)
            for call, fn in declared.items():
                with self.subTest(f"{name}.{call}"):
                    self.assertSignature(fn, DATA["services"][name]["calls"][call], f"{name}.{call}")

    def test_the_types_are_the_data_s(self):
        """Every dataclass and enum of the wire (the api's types.py, generated) described, each as the data says: a
        record's fields in order, their types and defaults, its tag, whether it is frozen; an enum's values; an alias,
        what it names; a union, its records."""
        written = {name: kind for name, kind in vars(t).items()
                   if isinstance(kind, type) and kind.__module__ == t.__name__
                   and (dataclasses.is_dataclass(kind) or issubclass(kind, enum.Enum))}
        unions = {"GroupChange": t.GroupChange}
        aliases = {n: getattr(t, n) for n, k in DATA["types"].items() if "alias" in k}
        self.assertEqual(set(DATA["types"]), set(written) | set(unions) | set(aliases) | DICT_RECORDS)
        for name, described in DATA["types"].items():
            if name in DICT_RECORDS:                      # (test_the_dict_records_are_the_data_s)
                continue
            with self.subTest(name):
                if "alias" in described:
                    self.assertEqual(definition.expression(aliases[name]), described["alias"])
                elif "union" in described:
                    self.assertEqual([a.__name__ for a in typing.get_args(unions[name])], described["union"])
                elif "enum" in described:
                    self.assertEqual([m.value for m in written[name]], [v["value"] for v in described["enum"]])
                else:
                    kind = written[name]
                    hints = typing.get_type_hints(kind)
                    fields = dataclasses.fields(kind)
                    self.assertEqual([f.name for f in fields], [f["name"] for f in described["fields"]])
                    for f, d in zip(fields, described["fields"]):
                        self.assertEqual(_said(hints[f.name]), _plain(d["type"]), f.name)
                        if f.default is not dataclasses.MISSING:
                            self.assertEqual(plain(f.default), d.get("default", "(none)"), f.name)
                        elif f.default_factory is not dataclasses.MISSING:
                            self.assertEqual(plain(f.default_factory()), d.get("default", "(none)"), f.name)
                        else:
                            self.assertNotIn("default", d, f.name)
                    self.assertEqual(getattr(kind, "TAG", None), described.get("tag"))
                    self.assertEqual(kind.__dataclass_params__.frozen, bool(described.get("frozen")))

    def test_the_model_s_records_cross_the_wire_whole(self):
        """The model's records the view and api/local map to and from the wire's of the same names (api/local/ports.py,
        organization.py's scopes): the same fields, in the same order, so the mapping (`plain`, then `typed`) loses
        nothing."""
        from galaxia.agents.model import scope
        for domain in (ports.App, ports.AppInstance, ports.AppAgent, ports.GroupMade, ports.AgentsMoved,
                       ports.GroupMerged, ports.Contributions, ports.ToolServer, ports.Hook, ports.PollerSpec,
                       scope.Scope, scope.Covering):
            with self.subTest(domain.__name__):
                wire = getattr(t, domain.__name__)
                self.assertEqual([f.name for f in dataclasses.fields(domain)], [f.name for f in dataclasses.fields(wire)])
                self.assertEqual(getattr(domain, "TAG", None), getattr(wire, "TAG", None))

    def test_the_errors_are_the_data_s(self):
        written = {c.kind: c for c in (errors.AgentAPIError, errors.NotFound, errors.Refused, errors.Gone,
                                       errors.Invalid)}
        self.assertEqual({k: c.__name__ for k, c in written.items()},
                         {k: e["class"] for k, e in DATA["errors"].items()})
        for kind, cls in written.items():
            self.assertIs(type(errors.AgentAPIError.from_dict({"error": kind, "message": "m"})), cls)


class CallsTest(unittest.TestCase):
    """The calls are DESIGN.md's: AgentAPI's table, its transitional ones, the boundary's."""

    def test_the_calls_are_designs(self):
        """DESIGN.md's AgentAPI table names AgentAPI's calls -- the data's, but the transitional ones -- each in the row
        of its group (one named in another row too: `start`, a coordinator's; `output`, a feed)."""
        section = _design().split("## AgentAPI", 1)[1].split("\n## ", 1)[0]
        titles = {title: group for group, title in DATA["groups"].items()}
        named, rows = set(), {}
        for row in section.splitlines():
            if row.startswith("| ") and not row.startswith("| Group") and not row.startswith("|---"):
                cells = row.split("|")
                found = {re.match(r"\w+", c).group(0) for c in re.findall(r"`([^`]+)`", cells[2]) if "=" not in c}
                rows[titles[cells[1].strip()]] = found
                named |= found
        agent_api = {n: c for n, c in DATA["calls"].items() if not c.get("transitional")}
        self.assertEqual(set(agent_api), named)
        for name, call in agent_api.items():
            self.assertIn(name, rows[call["group"]], f"{name}: in DESIGN.md's row of {call['group']}")

    def test_the_transitional_calls_are_designs(self):
        """DESIGN.md's transitional table: each call, and the stage that removes it, as the data has them."""
        table = _design().split("Transitional calls", 1)[1].split("\n## ", 1)[0]
        design = {}
        for row in table.splitlines()[3:]:
            if row.startswith("| `"):
                cells = row.split("|")
                design[re.match(r"`(\w+)", cells[1].strip()).group(1)] = cells[3].strip()
        self.assertEqual(design, {n: c["transitional"] for n, c in DATA["calls"].items() if c.get("transitional")})

    def test_the_boundary_s_calls_are_the_loopback_s(self):
        """DESIGN.md's "The boundary": each call the application makes is one the loopback answers -- through JSON --
        but those it says are gone."""
        from galaxia.agents.api import loopback
        section = _design().split("## The boundary", 1)[1].split("\n## ", 1)[0]
        table = section.split("| Calls |", 1)[1].split("\n\n", 1)[0]
        named, gone = set(), set()
        for row in table.splitlines()[2:]:
            cells = row.split("|")
            ticked = [c for c in re.findall(r"`([^`]+)`", cells[1]) if re.match(r"\w", c)]
            if cells[5].strip().startswith("gone"):          # a call (`hub()`) gone, or what was reached besides one
                gone |= {re.match(r"\w+", c).group(0) for c in ticked if "(" in c or c.startswith("_")}
            else:
                named |= {re.match(r"\w+", c).group(0) for c in ticked}
        self.assertEqual(named - loopback.CALLS, set(), "named in DESIGN.md's boundary, answered by no call")
        self.assertEqual(gone & loopback.CALLS, set(), "gone, says DESIGN.md's boundary, but still a call")
        self.assertEqual(loopback.CALLS, {n for n, c in DATA["calls"].items() if c.get("served", True)})


class CheckTest(unittest.TestCase):
    """definition.check: what a JSON value has that a type expression does not say."""

    def test_a_record_s_fields_are_there_but_those_left_out_and_none_besides(self):
        good = {"channel": "a", "harness": None}
        self.assertEqual(definition.check({"text": "x", "by": None}, "Name"), [])
        self.assertEqual(definition.check({"text": "x"}, "Name"), ["$: no by (Name)"])
        self.assertEqual(definition.check({"text": "x", "by": "u", "and": 1}, "Name"), ["$: ['and'] not of Name"])
        self.assertEqual(definition.check({"pid": 3, "by": None}, "Holder"), [])          # (`platform` left out)
        self.assertEqual(definition.check({"pid": 3, "by": None, "platform": None}, "Holder"),
                         ["$.platform: NoneType, not boolean"])
        self.assertTrue(definition.check(good, "AgentRecord"))

    def test_kinds_lists_maps_and_eithers(self):
        self.assertEqual(definition.check(True, "integer"), ["$: bool, not integer"])
        self.assertEqual(definition.check(1, "number"), [])
        self.assertEqual(definition.check([1, "x"], {"list": "integer"}), ["$[1]: str, not integer"])
        self.assertEqual(definition.check({"a": [1]}, {"map": {"list": "integer"}}), [])
        self.assertEqual(definition.check({"error": "no database"}, {"either": ["Transcript", "Failed"]}), [])
        self.assertEqual(definition.check("x", {"optional": "StatusCode"}), ["$: 'x', not one of StatusCode"])


class AnswersTest(unittest.TestCase):
    """Every read of AgentAPI, on a home of two recorded sessions (application_layer/testing/home.py's, the browser
    tests'), answers what the data says it answers -- as the wire carries it (definition.check of `plain` of it)."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from galaxia.agents.context.store import paths as ag_paths
        from application_layer.testing import home as homes
        from galaxia.core import home as paths
        cls.tmp = tempfile.TemporaryDirectory()
        cls.saved = ag_paths.TRACE_DIR, ag_paths.AG_HOME, paths.GALAXIA
        homes.build(os.path.join(cls.tmp.name, "home"))
        from galaxia.agents.api import local
        cls.api = local.build(False)

    @classmethod
    def tearDownClass(cls):
        from galaxia.agents.context import home as ag_home
        from galaxia.agents.context.store import paths as ag_paths
        from galaxia.core import home as paths
        ag_paths.TRACE_DIR, ag_paths.AG_HOME = cls.saved[:2]
        paths.point_at(cls.saved[2])
        ag_home._HOMES.clear()
        cls.tmp.cleanup()

    def assertAnswers(self, call, *args, **kwargs):
        got = plain(getattr(self.api, call)(*args, **kwargs))
        said = DATA["calls"][call].get("returns", "null")
        self.assertEqual(definition.check(json.loads(json.dumps(got)), said), [], call)
        return got

    def test_every_read_answers_its_declared_type(self):
        for call in ("harnesses", "start_options", "config", "group_names", "scopes", "sessions"):
            self.assertAnswers(call)
        home = self.assertAnswers("home_agents", app_record_types=["app_opened", "app_attached"])
        agents = [(g["name"], a["channel"]) for g in home["gatherers"] for a in g["agents"]]
        self.assertTrue(agents)
        for group in {g for g, _ in agents}:
            self.assertAnswers("home_records", group, [a for g, a in agents if g == group])
            self.assertAnswers("group_events", group)
            self.assertAnswers("tasks", group)
            self.assertAnswers("find", group, "the")
            self.assertAnswers("app_events", group, ["app_opened"])
        for group, agent in agents:
            self.assertAnswers("agent_now", agent, group=group)
            detail = self.assertAnswers("detail", agent, group=group)
            page = self.assertAnswers("events", agent, group=group, after=0, limit=200, cwd="/tmp")
            self.assertAnswers("transcript", agent, group=group)
            self.assertAnswers("agent_history", agent, 0, group=group)
            rows = [e["row"] for e in page["events"]][:10]
            self.assertAnswers("stored_events", group, rows)
            self.assertAnswers("picked_events", group, rows)
            for row in rows[:5]:
                self.assertAnswers("event_parts", row, group=group)
            for e in page["events"]:
                for c in e["cut"][:1]:
                    self.assertAnswers("event_body", agent, e["row"], c["path"], group=group)
            for r in detail["reads"][-1:]:
                self.assertAnswers("read", r["read_id"], group=group)
                self.assertAnswers("read_by_kind", r["read_id"], group=group)
        self.assertAnswers("writers", ["/tmp"], 0.0)
        self.assertAnswers("snapshot", app_record_types=["app_opened"])
        self.assertAnswers("detail", "nobody", group="no-such-group")


if __name__ == "__main__":
    unittest.main()
