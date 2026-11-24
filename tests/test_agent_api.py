"""agent_layer.api: its types turn into JSON and back unchanged (as they go over the agent layer's socket), its errors
too, and its calls are the ones DESIGN.md's "AgentAPI" table names -- no more, no fewer."""

import inspect
import json
import os
import re
import typing
import unittest

from agent_layer import api
from agent_layer.api import types as t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _through_json(value):
    return type(value).from_dict(json.loads(json.dumps(value.to_dict())))


class TypesTest(unittest.TestCase):
    def test_every_value_comes_back_from_json_as_it_was(self):
        values = [
            t.ActorState(agent="a1", v=7, status=t.StatusCode.ASKING,
                         turn=t.Turn(n=3, began=10.0, message="fix the tests", rows=(120, 180), calls=4),
                         asking=t.Ask(id="q1", kind=t.AskKind.QUESTION, text="Which file?",
                                      options=[t.Option("1", "a.py"), t.Option("2", "b.py")]),
                         failing=t.Failing("overloaded", retry_at=12.5), queued=["and then the docs"],
                         background=[t.Task("b1", "npm test")], context=t.ContextSize(51000, 200000), recap="tests"),
            t.ActorState(agent="a2", v=1, status=t.StatusCode.IDLE),
            t.AgentSummary(agent="a1", group="g", name=None, harness="claude", model=None, cwd="/w", role=None,
                           created=1.0, status=t.StatusCode.RUNNING),
            t.StartSpec(group="g", cwd="/w", harness="codex", driver=t.Driver.HEADLESS, message="hi",
                        role="coordinator", over="folder:3", branch=t.Branch("/repo", approve=True),
                        contributions=t.Contributions(tools=[t.ToolServer("apps", "http://127.0.0.1:4200/mcp")],
                                                      hooks=[t.Hook("pre_tool_use", "http://127.0.0.1:4200/guard")],
                                                      instructions="You can use Notes.",
                                                      pollers=[t.PollerSpec("notes.pages", "ag_apps.notes:Pages",
                                                                            {"every": 5})])),
            t.Started(agent="a3", v=9),
            t.Sent(v=10, queued=True),
            t.ModelSet(v=10, said="model:     claude-code/haiku"),
            t.Change(v=11, kind="agent", id="a1", set={"status": "idle"}),
            t.Event(row=5, type="user_message", at=3.0, agent="a1", text="hi", payload={"x": [1, 2]}),
            t.Ring(v=12, group="g", agent="a1", what="events"),
            t.Ring(v=13),
            t.Node(id="all", kind=t.NodeKind.ALL, name="everything",
                   children=[t.Node(id="group:g", kind=t.NodeKind.GROUP, name="g", coordinator="c1",
                                    children=[t.Node(id="agent:a1", kind=t.NodeKind.AGENT, name="a1")])]),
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
                self.assertEqual(t.typed(kind, json.loads(json.dumps(t.plain(value)))), value)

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


class CallsTest(unittest.TestCase):
    def test_the_calls_are_designs(self):
        with open(os.path.join(ROOT, "DESIGN.md"), encoding="utf-8") as fh:
            design = fh.read()
        section = design.split("## AgentAPI", 1)[1].split("\n## ", 1)[0]
        named = set()
        for row in section.splitlines():
            if row.startswith("| ") and not row.startswith("| Group") and not row.startswith("|---"):
                calls = row.split("|")[2]
                named |= {re.match(r"\w+", c).group(0) for c in re.findall(r"`([^`]+)`", calls) if "=" not in c}
        methods = {name for name, _ in inspect.getmembers(api.AgentAPI, inspect.isfunction) if not name.startswith("_")}
        self.assertEqual(methods, named)

    def test_the_local_api_has_only_agentapis_calls_and_designs_transitional_ones(self):
        from agent_layer.api.local import LocalAgentAPI
        with open(os.path.join(ROOT, "DESIGN.md"), encoding="utf-8") as fh:
            design = fh.read()
        table = design.split("Transitional calls", 1)[1].split("\n## ", 1)[0]
        transitional = {re.match(r"`(\w+)", row.split("|")[1].strip()).group(1)
                        for row in table.splitlines()[3:] if row.startswith("| `")}
        calls = {name for name, _ in inspect.getmembers(api.AgentAPI, inspect.isfunction) if not name.startswith("_")}
        local = {name for name, _ in inspect.getmembers(LocalAgentAPI, inspect.isfunction) if not name.startswith("_")}
        self.assertEqual(local - calls, transitional, "LocalAgentAPI's calls outside AgentAPI: DESIGN.md's transitional")


if __name__ == "__main__":
    unittest.main()
