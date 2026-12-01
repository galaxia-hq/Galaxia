"""The agent layer's domain (DESIGN.md, "Step 20c", phase 2): the model's types, a module per concept, and the rules
each is matched or defaulted by, in one place."""

import dataclasses
import importlib
import json
import os
import pkgutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.model import agent, group, state  # noqa: E402
from galaxia.agents.model.agent import Agent  # noqa: E402
from galaxia.agents.model.state import MEMORY_FIELDS, AgentState, Memory, StatusCode  # noqa: E402
from galaxia.agents.state import step as reducer  # noqa: E402
from galaxia.agents.store import agents as kept_agents  # noqa: E402

#: The reducer's memory as it was kept before it was typed (a snapshot's `memory`, by these names): the same names now.
KEPT_BEFORE = ("now", "row", "harness", "created", "events", "last_event", "event_row", "conversation", "answers", "turned",
               "reads", "last_read", "answered", "failed", "said_at", "said_row", "calls", "followed", "opened", "asks",
               "settled", "stop", "tasks", "outputs", "queue", "said_lately", "answer_end", "call_row", "said_row_any",
               "session", "discarded", "chat_at", "answer_at", "typed", "recap", "turn")


class DefaultsTest(unittest.TestCase):
    def test_every_field_s_default_can_be_hashed_as_python_3_11_asks(self):
        """Python 3.11's dataclasses refuse a default that can't be hashed, at import (Galaxia runs on 3.11, CI's
        Python): a mapping proxy -- Event's NO_PROPERTIES -- is hashable from 3.12 on only, so a model that imports on
        a newer Python failed there. Checked here on any: each default hashed."""
        import galaxia.agents.model as package
        for found in pkgutil.iter_modules(package.__path__):
            module = importlib.import_module(f"{package.__name__}.{found.name}")
            for kind in vars(module).values():
                if not (isinstance(kind, type) and dataclasses.is_dataclass(kind) and kind.__module__ == module.__name__):
                    continue
                for f in dataclasses.fields(kind):
                    if f.default is not dataclasses.MISSING:
                        with self.subTest(f"{module.__name__}.{kind.__name__}.{f.name}"):
                            hash(f.default)

    def test_an_event_with_no_properties_has_the_one_shared_none(self):
        from galaxia.agents.model.event import NO_PROPERTIES, Event
        self.assertIs(Event(row=None, type="tick", at=None, agent=None).properties, NO_PROPERTIES)


class AgentIdTest(unittest.TestCase):
    ROWS = [Agent(id=i, group="g", harness="claude", cwd="/", permission_mode="auto", created_at="", started_as=s)
            for i, s in (("c5000000-aaaa", None), ("1111-bbbb", "thread-9"), ("c5111111-cccc", None))]

    def test_a_whole_id_or_the_id_started_under_first(self):
        self.assertEqual(kept_agents.named(self.ROWS, "1111-bbbb")[0].id, "1111-bbbb")
        self.assertEqual(kept_agents.named(self.ROWS, "thread-9"), (self.ROWS[1], True))
        self.assertEqual(kept_agents.aliases(self.ROWS), {"thread-9": "1111-bbbb"})

    def test_then_a_whole_id_seen_in_the_log_then_a_start_naming_one_alone(self):
        self.assertEqual(kept_agents.named(self.ROWS, "c5", known={"c5"}), (None, True))     # the log's agent c5
        self.assertEqual(kept_agents.named(self.ROWS, "c5"), (None, False))                  # two start with it
        self.assertEqual(kept_agents.named(self.ROWS, "c50")[0].id, "c5000000-aaaa")
        self.assertEqual(kept_agents.named(self.ROWS, "c50", start=False), (None, False))
        self.assertEqual(kept_agents.named(self.ROWS, "thr")[0].id, "1111-bbbb")


class GroupTest(unittest.TestCase):
    def test_a_group_of_one(self):
        self.assertEqual(group.of_one("a1"), "self:a1")
        self.assertTrue(group.alone("self:a1") and group.Group("self:a1").alone)
        self.assertFalse(group.alone("paper") or group.alone(None) or group.Group("paper").alone)


class HarnessTest(unittest.TestCase):
    def test_the_default_applied_in_one_place(self):
        from galaxia.agents import harnesses
        self.assertEqual((agent.harness_or_default(None), agent.harness_or_default(""), agent.harness_or_default("codex")),
                         ("claude", "claude", "codex"))
        self.assertEqual(harnesses.DEFAULT, agent.DEFAULT_HARNESS)


class AgentStateTest(unittest.TestCase):
    def test_the_memory_keeps_its_names(self):
        self.assertEqual(MEMORY_FIELDS, KEPT_BEFORE)

    def test_a_snapshot_kept_before_reads_as_it_was_and_one_that_lacks_a_field_is_an_older_reducer_s(self):
        memory = dict(Memory().to_dict(), now=12.5, row=40, harness="codex", events=3,
                      turn={"n": 1, "began": 10.0, "ended": None, "message": "hi", "first": 1, "last": 3, "calls": 1},
                      queue={"k": {"words": "and then", "at": 11.0}}, said_lately=[["hi", 10.0]])
        kept = {"agent": "a1", "v": 7, "status": "running", "asking": None, "failing": None, "stopped": None,
                "queued": ["and then"], "background": [{"id": "t1", "text": "npm test"}],
                "context": {"tokens": 10, "limit": None}, "recap": None, "memory": memory, "due": 99.0}
        s = AgentState.from_dict(json.loads(json.dumps(kept)))
        self.assertEqual((s.status, s.memory.harness, s.memory.turn["n"], s.memory.queue["k"]["words"], s.due),
                         (StatusCode.RUNNING, "codex", 1, "and then", 99.0))
        self.assertEqual(s.to_dict(), kept)
        self.assertTrue(reducer.of_this_reducer(memory))
        self.assertFalse(reducer.of_this_reducer({k: v for k, v in memory.items() if k != "said_lately"}))

    def test_the_reducer_s_state_is_the_domain_s_and_the_view_answers_the_wire_s(self):
        from test_state_step import event
        from galaxia.agents.api import types as wire
        from galaxia.agents.model.state import SAYS, says
        from galaxia.agents.view import status
        s = reducer.step(None, event("user_message", 1, 5.0, "a1", text="hi"))
        self.assertIsInstance(s, AgentState)
        self.assertEqual(list(says(s)), list(SAYS))
        self.assertEqual(says(s)["agent"], "a1")
        made = status.now_of_state("a1", s, 5.0, "g", lambda: None)
        self.assertIsInstance(made, wire.AgentNow)
        self.assertEqual((made.agent, made.group, made.code, made.v, made.recap), ("a1", "g", s.status, s.v, s.recap))


if __name__ == "__main__":
    unittest.main()
