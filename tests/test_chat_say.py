"""A message to the user before a turn's last one, through the platform's chat_say (galaxia/agents/model/message_types.py):
its call read as the agent's message, its type the call's -- in knowledge's parts.py for every harness, the events'
page without its result, the context policies' reading of a turn -- and what a turn keeps of its messages: its
persistent ones and its last where that gave no type (its reply). The platform's side (the tool, its answer, what agents
are told) is held by galaxia/platform/test/agent_tools.test.ts."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from galaxia.agents.context.policies.toolkit import segmentation, summarize
from galaxia.agents.context.policies.toolkit.history import Entry, Turn
from galaxia.agents.knowledge.history import events, group as group_history
from galaxia.agents.knowledge.history.parts import parts
from galaxia.agents.model.agent import GroupId
from galaxia.agents.model.message_types import PERSISTENT_MESSAGE, PROGRESS_UPDATE, kept, said, said_in
from galaxia.agents.service import listing
import test_platform_files as files_test  # noqa: E402 - its group of a test's own, its events

NAME = "mcp__ag-apps__chat_say"
FOUND = {"text": "Found it: the relay drops the marker.", "type": PERSISTENT_MESSAGE}


def say(cid, text, typed, name=NAME):
    return files_test.call(cid, name, {"text": text, "type": typed})


class SaidTest(unittest.TestCase):
    def test_a_call_of_chat_say_after_any_prefix_with_a_type_and_words(self):
        for name in ("chat_say", NAME, "ag-apps.chat_say", "ag-apps/chat_say"):
            self.assertEqual(said(name, FOUND), (PERSISTENT_MESSAGE, FOUND["text"]), name)
        self.assertEqual(said(NAME, json.dumps({"text": "Looking.", "type": PROGRESS_UPDATE})), (PROGRESS_UPDATE, "Looking."))
        for name, given in ((NAME, {"text": "x", "type": "final"}), (NAME, {"text": "  ", "type": PERSISTENT_MESSAGE}),
                            (NAME, {"type": PERSISTENT_MESSAGE}), (NAME, "not json"), (NAME, ["x"]),
                            ("mcp__ag-apps__actors_send", FOUND), ("say", FOUND), ("chat_says", FOUND)):
            self.assertIsNone(said(name, given), (name, given))

    def test_as_the_logs_readable_text_writes_a_call(self):
        self.assertEqual(said_in(f"{NAME}({json.dumps(FOUND)})"), (PERSISTENT_MESSAGE, FOUND["text"]))
        self.assertEqual(said_in(f"chat_say({json.dumps({'text': 'a (b)', 'type': PROGRESS_UPDATE})})"), (PROGRESS_UPDATE, "a (b)"))
        for text in ("Bash({\"command\": \"ls\"})", "chat_say", "I said chat_say({})", None, ""):
            self.assertIsNone(said_in(text), text)


class KeptTest(unittest.TestCase):
    def test_its_persistent_messages_and_its_last_where_that_gave_no_type(self):
        P, U = PERSISTENT_MESSAGE, PROGRESS_UPDATE
        self.assertEqual(kept([(U, "a"), (P, "X"), (None, "b"), (U, "c"), (None, "Done.")]), ["X", "Done."])
        self.assertEqual(kept([(None, "a"), (None, "b")]), ["b"])            # (a: plain text before the last folds)
        self.assertEqual(kept([(P, "X"), (U, "c")]), ["X"])                  # (b: a chat_say last keeps its type)
        self.assertEqual(kept([(U, "a"), (U, "b")]), [])
        self.assertEqual(kept([(P, "X"), (P, "Y")]), ["X", "Y"])
        self.assertEqual(kept([]), [])


class PartsTest(unittest.TestCase):
    def test_a_chat_say_call_is_the_agents_message_with_its_type_whatever_its_harness(self):
        want = [{"kind": "text", "role": "assistant", "text": FOUND["text"], "message_type": PERSISTENT_MESSAGE, "id": "s1"}]
        claude = json.dumps({"role": "assistant", "content": [{"type": "tool_use", "id": "s1", "name": NAME, "input": FOUND}]})
        self.assertEqual(parts("tool_call", claude, None, harness="claude"), want)
        codex = json.dumps({"type": "function_call", "call_id": "s1", "name": NAME, "arguments": json.dumps(FOUND)})
        self.assertEqual(parts("tool_call", codex, None, harness="codex"), want)
        pi = json.dumps({"role": "assistant", "content": [{"type": "tool_use", "id": "s1", "name": NAME, "input": FOUND}]})
        self.assertEqual(parts("tool_call", pi, None, harness="pi"), want)        # (a format no rules read: its blocks)

    def test_a_call_the_platform_refuses_stays_a_call(self):
        bad = json.dumps({"role": "assistant", "content": [{"type": "tool_use", "id": "s2", "name": NAME,
                                                             "input": {"text": "x", "type": "final"}}]})
        got = parts("tool_call", bad, None, harness="claude")
        self.assertEqual([(p["kind"], p["name"]) for p in got], [("call", NAME)])


class EventsTest(unittest.TestCase):
    """The events' page Chat's backend reads: a chat_say call a message of the agent's, its "Shown." left out."""

    setUp = files_test.FilesTest.setUp
    add = files_test.FilesTest.add

    def page(self, channel):
        return events.events(GroupId("g"), channel).to_dict()["events"]

    def test_its_call_reads_as_the_message_and_its_result_is_left_out(self):
        self.add(("model_call", {"kind": "turn", "harness": "claude"}), files_test.asked("fix it"),
                 say("s1", FOUND["text"], PERSISTENT_MESSAGE), files_test.call("b1", "Bash", {"command": "ls"}),
                 files_test.result("s1", "Shown."), files_test.result("b1", "a.py"),
                 say("s2", "Running the tests.", PROGRESS_UPDATE), files_test.result("s2", "Shown."),
                 files_test.said("Fixed."), channel="c2")
        got = [(p["kind"], p.get("text") if p["kind"] != "call" else p["name"], p.get("message_type"))
               for e in self.page("c2") for p in e["parts"] if e["type"] != "user_message"]
        self.assertEqual(got, [("text", FOUND["text"], PERSISTENT_MESSAGE), ("call", "Bash", None),
                               ("result", "a.py", None), ("text", "Running the tests.", PROGRESS_UPDATE),
                               ("text", "Fixed.", None)])

    def test_a_result_on_a_later_page_than_its_call_is_left_out_too(self):
        self.add(("model_call", {"kind": "turn", "harness": "claude"}), files_test.asked("fix it"),
                 say("s3", "Looking.", PROGRESS_UPDATE), channel="c3")
        first = self.page("c3")
        events._CALLS.clear()                        # (a page read later, its calls kept nowhere: found in the log)
        self.add(files_test.result("s3", "Shown."), channel="c3")
        after = events.events(GroupId("g"), "c3", after=first[-1]["row"]).to_dict()["events"]
        self.assertEqual([p for e in after for p in e["parts"]], [])

    def test_the_latest_turns_words_are_what_it_keeps(self):
        self.add(("model_call", {"kind": "turn", "harness": "claude"}), files_test.asked("fix it"),
                 say("s1", "Found it.", PERSISTENT_MESSAGE), files_test.result("s1", "Shown."),
                 say("s2", "Testing.", PROGRESS_UPDATE), files_test.result("s2", "Shown."),
                 files_test.said("Fixed and tested."), channel="c4")
        self.assertEqual(listing.latest(GroupId("g"), "c4", "").said, "Found it.\n\nFixed and tested.")
        self.add(("model_call", {"kind": "turn", "harness": "claude"}), files_test.asked("go on"),
                 files_test.said("Plain words before."), say("s3", "Still going.", PROGRESS_UPDATE),
                 files_test.result("s3", "Shown."), channel="c5")
        self.assertEqual(listing.latest(GroupId("g"), "c5", "").said, "Still going.")   # (nothing kept: its last)

    def test_the_groups_feed_shows_its_words_not_the_call(self):
        self.add(("model_call", {"kind": "turn", "harness": "claude"}), files_test.asked("fix it"),
                 say("s1", "Found  it.\nThe relay.", PERSISTENT_MESSAGE), channel="c6")
        got = [e["text"] for e in group_history.events(GroupId("g"), "c6")["events"] if e["type"] == "tool_call"]
        self.assertEqual(got, ["Found it. The relay."])


def entry(row, type_, text, is_user=False):
    return Entry(row_id=row, type=type_, text=text, payload=None, tokens=1, is_user=is_user)


class PoliciesTest(unittest.TestCase):
    def turn(self, *items):
        return Turn(index=1, entries=[entry(1, "user_message", "fix it", True),
                                      *(entry(2 + i, typ, t) for i, (typ, t) in enumerate(items))])

    def test_segmentation_reads_a_chat_say_call_as_a_message_and_not_as_a_call(self):
        found = ("tool_call", f"{NAME}({json.dumps(FOUND)})")
        got = segmentation.render_turn(self.turn(("agent_message", "Plain first."), found,
                                                 ("tool_call", 'Bash({"command": "ls"})'), ("tool_output", "a.py"),
                                                 ("agent_message", "Done.")))
        self.assertIn(f"AGENT: {FOUND['text']}\n\nDone.", got)
        self.assertNotIn("Plain first.", got)
        self.assertIn("(1 tool call)", got)

    def test_summarizing_sees_its_words_as_the_agents(self):
        got = summarize.render_turn_full(self.turn(("tool_call", f"{NAME}({json.dumps(FOUND)})"), ("tool_output", "Shown.")))
        self.assertIn(f"AGENT: {FOUND['text']}", got)
        self.assertNotIn("[tool call]", got)


if __name__ == "__main__":
    unittest.main()
