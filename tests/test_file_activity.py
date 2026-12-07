"""File activity (apps/file_activity/): what agents' calls did to files, found on disk from the events their hooks
record -- an answer's pieces and end, the next call's results -- as the agent layer's feed hands them (each event's
parts read through the view, as knowledge/feed.py reads them), on real files in a folder of the test's own; and
`files_changed`, the notices before each call, the same events as ag's file poller made of the same conversation."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "galaxia", "sdk"))
sys.path.insert(0, os.path.join(ROOT, "apps", "file_activity"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
from galaxia.agents.execution import harnesses  # noqa: E402
from galaxia.agents.knowledge.history import parts as view_parts  # noqa: E402
from galaxia.agents.knowledge.history import watched  # noqa: E402
from galaxia_app.context_source import Call, NeedReset  # noqa: E402
from file_activity import activity as act  # noqa: E402
from file_activity.changed import Changed  # noqa: E402

SCRIPT = ("const r = await tools.exec_command({cmd:\"printf 'one\\\\n' > notes.txt && printf 'two\\\\n' > notes.txt "
          "&& cat notes.txt\",max_output_tokens:1000});\ntext(r.output);\n")
SCRIPT_OUT = [{"type": "input_text", "text": "Script completed\nWall time 0.1 seconds\nOutput:\n"},
              {"type": "input_text", "text": "two\n"}]

#: Codex 0.174.0 (gpt-6-luna) code-mode scripts as it sent them live, and what each printed (each `text` its own item;
#: the notes tool's description in `nested` cut short): a cat of notes.txt or data.json in each
LIVE_0174 = {
    "chat_say": (
        "await tools.mcp__ag_apps__chat_say({text:\"Reading the notes.\", type:\"progress_update"
        "\"});\nconst r = await tools.exec_command({cmd:\"cat notes.txt\"});\ntext(r.output);\n",
        ["the word is HERON\nsecond line\nthird line\n"]),
    "json": (
        "const r = await tools.exec_command({cmd:\"cat data.json\"});\ntext(JSON.stringify(r));\n",
        ["{\"chunk_id\":\"e67208\",\"wall_time_seconds\":0.000006,\"exit_code\":0,\"original_toke"
         "n_count\":9,\"output\":\"{\\\"name\\\": \\\"demo\\\", \\\"items\\\": [1, 2]}\\n\"}"]),
    "nested": (
        "const a = await tools.exec_command({cmd:\"cat notes.txt\"});\nconst n = ALL_TOOLS.find("
        "x => /notes_read/.test(x.name));\ntext(JSON.stringify({shell: a, notes: n}));\n",
        ["{\"shell\":{\"chunk_id\":\"643a4e\",\"wall_time_seconds\":0.000006083,\"exit_code\":0,\""
         "original_token_count\":11,\"output\":\"the word is HERON\\nsecond line\\nthird line\\n\""
         "},\"notes\":{\"name\":\"mcp__ag_apps__notes_read\",\"description\":\"Notes: The noteboo"
         "k's pages (no `page`), or one page: its bl\"}}"]),
    "two_prints": (
        "const r = await tools.exec_command({cmd:\"cat notes.txt\"});\ntext(r.output);\ntext(`ex"
        "it_code=${r.exit_code}`);\n",
        ["the word is HERON\nsecond line\nthird line\n", "exit_code=0"]),
}
NOTES = ["the word is HERON", "second line", "third line"]


def write(path, text):
    with open(path, "w") as fh:
        fh.write(text)


def sh(command, cwd):
    return subprocess.run(command, shell=True, cwd=cwd, capture_output=True, text=True).stdout


def until(test, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        got = test()
        if got:
            return got
        time.sleep(0.02)
    return test()


def parts(harness, items):
    """A harness's items as the view reads them into parts (knowledge/history/parts.py), as the feed hands them."""
    h = harnesses.get(harness)
    out = []
    for p in h.read(h.items([x for x in items if isinstance(x, dict)])):
        out += view_parts._view(p, "assistant")
    return out


def results(harness, items, calls):
    """The results among `items`, each a script's with its calls split by the harness's rules (as knowledge/feed.py
    does)."""
    h = harnesses.get(harness)
    out = [p for p in parts(harness, items) if p.get("kind") == "result"]
    by = {c["id"]: c for c in calls if c.get("kind") == "call"}
    for p in out:
        call = by.get(p["id"])
        if call and call.get("calls"):
            p["script"], p["printed"] = watched.script_of(h, call, p)
    return out


class Run:
    """An Activity fed events as the feed would, its records kept."""

    def __init__(self, d, watcher=None):
        self.d, self.records, self.lines, self.row = d, [], [], 0
        self.a = act.Activity(lambda events, group, channel: self.records.extend(
            dict(e, channel=channel, group=group) for e in events), log=self.lines.append, watcher=watcher,
            born=time.time() - 3600)

    def event(self, typ, parts_=(), payload=None, properties=None, at=None, channel="s"):
        self.row += 1
        return {"db": "x.db", "row": self.row, "type": typ, "at": at or time.time(), "agent": channel, "group": "g",
                "cwd": self.d, "harness": None, "properties": properties or {}, "parts": list(parts_),
                "payload": payload}

    def answer(self, calls, began, answer="a1", channel="s"):
        self.a.take([self.event("reply_part", [c], properties={"answer_id": answer}, channel=channel) for c in calls]
                    + [self.event("reply_end", payload={"stop": "tool_use", "began": began},
                                  properties={"answer_id": answer}, channel=channel)])

    def results(self, calls, res, channel="s"):
        self.a.take([self.event("tool_call", calls, channel=channel), self.event("tool_output", res, channel=channel)])

    def touches(self, n=1):
        until(lambda: len({e["payload"]["call"] for e in self.records}) >= n)
        return {(e["payload"]["call"], os.path.basename(e["payload"]["path"]) if e["payload"]["path"] else None,
                 e["payload"]["how"]): e["payload"] for e in self.records}


class ActivityTest(unittest.TestCase):
    """Two calls of a session: the answer's calls run between them, on real files -- as the hook did them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = os.path.realpath(self.tmp.name)
        write(os.path.join(self.d, "a.py"), "x = 1\nfoo()\n")
        write(os.path.join(self.d, "b.py"), "z = 3\n")
        script = "p = 'b.py'; s = open(p).read(); open(p, 'w').write(s.replace('z = 3', 'z = 4'))"
        self.commands = ["grep -n foo a.py; date", f"{sys.executable} -c \"{script}\""]

    def test_claude_code(self):
        run = Run(self.d, watcher=None)
        uses = [{"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": c}}
                for i, c in enumerate(self.commands)]
        calls = parts("claude", [{"role": "assistant", "content": uses}])
        self.assertEqual([c["kind"] for c in calls], ["call", "call"])
        time.sleep(0.1)                                                    # the model, before its answer comes back
        run.answer(calls, time.time())
        outs = [sh(c, self.d) for c in self.commands]
        res = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": u["id"],
                                                               "content": o} for u, o in zip(uses, outs)]}], calls)
        run.results(calls, res)
        got = run.touches(2)
        self.assertEqual(set(got), {("t0", "a.py", "hit"), ("t1", "b.py", "modified")})
        self.assertEqual(got["t0", "a.py", "hit"]["detail"], {"hits": [[2, "foo()"]]})
        self.assertEqual(got["t1", "b.py", "modified"]["detail"]["hunks"][0]["new"], ["z = 4"])
        self.assertEqual({e["properties"]["call_id"] for e in run.records}, {"t0", "t1"})
        self.assertTrue(all(e["id"].startswith(f"file_touched:{e['payload']['call']}:") for e in run.records))

    def test_codex(self):
        run = Run(self.d, watcher=None)
        fcs = [{"type": "function_call", "call_id": f"c{i}", "name": "exec_command", "arguments": json.dumps({"cmd": c})}
               for i, c in enumerate(self.commands)]
        calls = parts("codex", fcs)
        time.sleep(0.1)
        run.answer(calls, time.time())
        outs = [sh(c, self.d) for c in self.commands]
        res = results("codex", [{"type": "function_call_output", "call_id": f["call_id"],
                                 "output": f"Wall time: 0.1 seconds\nOutput:\n{o}"} for f, o in zip(fcs, outs)], calls)
        run.results(calls, res)
        self.assertEqual(set(run.touches(2)), {("c0", "a.py", "hit"), ("c1", "b.py", "modified")})

    def test_two_calls_results_in_one_batch_are_each_checked_against_their_own_answer(self):
        """A follower behind (one batch holding an answer's results and the next answer's): each call's results arrive
        before the next answer is taken -- as the hook had them, one call at a time."""
        run = Run(self.d, watcher=None)
        f = os.path.join(self.d, "a.py")
        write(f, "one\ntwo\n")
        run.a.seen[f] = ["one", "two"]
        e1 = {"type": "tool_use", "id": "e1", "name": "Edit", "input": {"file_path": f, "old_string": "one",
                                                                          "new_string": "ONE"}}
        e2 = {"type": "tool_use", "id": "e2", "name": "Edit", "input": {"file_path": f, "old_string": "two",
                                                                          "new_string": "TWO"}}
        c1, c2 = parts("claude", [{"role": "assistant", "content": [e1]}]), parts("claude", [{"role": "assistant", "content": [e2]}])
        r1 = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "e1", "content": "ok"}]}], c1)
        r2 = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "e2", "content": "ok"}]}], c2)
        time.sleep(0.1)
        b1 = time.time()
        write(f, "ONE\ntwo\n")                                           # e1, as answer 1 streamed in
        run.a.take([run.event("reply_part", c1, properties={"answer_id": "1"}),
                    run.event("reply_end", payload={"began": b1}, properties={"answer_id": "1"})])
        batch = [run.event("model_call", payload={"kind": "turn"}), run.event("tool_call", c1), run.event("tool_output", r1)]
        b2 = time.time()
        write(f, "ONE\nTWO\n")                                           # e2, as answer 2 streamed in
        batch += [run.event("reply_part", c2, properties={"answer_id": "2"}),
                  run.event("reply_end", payload={"began": b2}, properties={"answer_id": "2"}),
                  run.event("model_call", payload={"kind": "turn"}), run.event("tool_call", c2),
                  run.event("tool_output", r2)]
        run.a.take(batch)                                                  # one batch: both calls' results
        got = run.touches(2)
        self.assertIn(("e1", "a.py", "modified"), got)                     # checked against answer 1, not dropped
        self.assertIn(("e2", None, None), got)                             # (looked at late: e1's look holds e2's change
        #                                                                     too -- the cost of a follower that far behind)

    def test_a_call_recorded_already_is_not_recorded_again(self):
        run = Run(self.d, watcher=None)
        uses = [{"type": "tool_use", "id": "t0", "name": "Bash", "input": {"command": self.commands[0]}}]
        calls = parts("claude", [{"role": "assistant", "content": uses}])
        run.answer(calls, time.time())
        run.a.take([run.event("file_touched", payload={"call": "t0", "path": None, "how": None},
                              properties={"call_id": "t0"})])                       # the hook's, before the switch
        res = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t0",
                                                               "content": sh(self.commands[0], self.d)}]}], calls)
        run.results(calls, res)
        time.sleep(1.0)
        self.assertEqual(run.records, [])

    def test_an_edit_its_executor_recorded_is_left_to_the_executor_s_record(self):
        # (Codex's apply_patch, its file read and written by the executor, which records them with ids of its own)
        patch = "*** Begin Patch\n*** Update File: b.py\n@@\n-z = 3\n+z = 4\n*** End Patch\n"
        for executor in (True, False):
            run = Run(self.d, watcher=None)
            write(os.path.join(self.d, "b.py"), "z = 3\n")
            items = [{"type": "custom_tool_call", "name": "apply_patch", "input": patch, "call_id": "p1"}]
            calls = parts("codex", items)
            self.assertEqual(calls[0]["view"]["shape"], "patch")
            time.sleep(0.05)
            run.answer(calls, time.time())
            write(os.path.join(self.d, "b.py"), "z = 4\n")
            if executor:                                                   # the executor's record of its write
                run.a.take([run.event("file_touched", payload={"call": "executor-1", "path": os.path.join(
                    self.d, "b.py"), "how": "modified"}, properties={"call_id": "executor-1", "app": "executor",
                                                                    "instance": "e1"})])
            res = results("codex", [{"type": "custom_tool_call_output", "call_id": "p1",
                                     "output": "Success. Updated the following files:\nM b.py\n"}], calls)
            run.results(calls, res)
            if executor:
                time.sleep(1.0)
                self.assertEqual(run.records, [], "the executor's record stands for it")
            else:
                self.assertIn(("p1", "b.py", "modified"), run.touches(1))   # (its own tools: found here)

    def test_a_file_a_script_creates_and_changes_is_found_on_disk(self):
        run = Run(self.d, watcher=None)
        call = {"type": "custom_tool_call", "call_id": "c1", "name": "exec", "input": SCRIPT}
        calls = parts("codex", [call])
        self.assertTrue(calls[0].get("calls"))
        run.answer(calls, time.time())
        sh("printf 'one\\n' > notes.txt && printf 'two\\n' > notes.txt && cat notes.txt", self.d)
        res = results("codex", [{"type": "custom_tool_call_output", "call_id": "c1", "output": SCRIPT_OUT}], calls)
        self.assertTrue(res[0].get("script"))
        run.results(calls, res)
        got = run.touches(1)
        self.assertIn(("c1", "notes.txt", "created"), got)

    def script_read(self, which):
        """A script of codex's from LIVE_0174, on notes.txt and data.json as they were: File activity's records."""
        write(os.path.join(self.d, "notes.txt"), "the word is HERON\nsecond line\nthird line\n")
        write(os.path.join(self.d, "data.json"), '{"name": "demo", "items": [1, 2]}\n')
        script, printed = LIVE_0174[which]
        run = Run(self.d, watcher=None)
        calls = parts("codex", [{"type": "custom_tool_call", "call_id": "c1", "name": "exec", "input": script}])
        run.answer(calls, time.time())
        out = SCRIPT_OUT[:1] + [{"type": "input_text", "text": t} for t in printed]
        res = results("codex", [{"type": "custom_tool_call_output", "call_id": "c1", "output": out}], calls)
        run.results(calls, res)
        until(lambda: run.records)
        time.sleep(0.3)
        return {(e["payload"]["call"], os.path.basename(e["payload"]["path"] or "-"), e["payload"]["how"]):
                (e["payload"]["checked"], e["payload"]["detail"]) for e in run.records}

    def test_a_script_s_command_printed_as_json_is_read_at_its_lines(self):
        self.assertEqual(self.script_read("json"),                    # text(JSON.stringify(r)), a JSON file's cat
                         {("c1", "data.json", "read"): (True, {"lines": [[1, ['{"name": "demo", "items": [1, 2]}']]]})})
        self.assertEqual(self.script_read("nested"),                  # text(JSON.stringify({shell: a, notes: n}))
                         {("c1", "notes.txt", "read"): (True, {"lines": [[1, NOTES]]})})

    def test_a_command_after_chat_say_has_its_own_reads_the_message_none(self):
        self.assertEqual(self.script_read("chat_say"), {("c1#2", "notes.txt", "read"): (True, {"lines": [[1, NOTES]]})})

    def test_a_command_whose_output_is_somewhere_in_what_its_script_printed_read_unsplit(self):
        self.assertEqual(self.script_read("two_prints"),              # text(r.output); text(`exit_code=...`)
                         {("c1", "notes.txt", "read"): (None, {"unsplit": True})})

    def test_a_call_run_as_the_answer_streamed_in_and_another_in_the_same_file(self):
        """As Claude Code did live: its Edit ran before the answer ended (before the look at its file), then a sed in
        the same answer changed another line of the file."""
        run = Run(self.d, watcher=None)
        f = os.path.join(self.d, "shapes.py")
        write(f, "def area(w, h):\n    return w * h\n\n\ndef perimeter(w, h):\n    return 2 * (w + h)\n")
        run.a.seen[f] = ["def area(w, h):", "    return w * h", "", "", "def perimeter(w, h):", "    return 2 * (w + h)"]
        edit = {"type": "tool_use", "id": "e", "name": "Edit", "input": {"file_path": f, "old_string": "return w * h",
                                                                           "new_string": "return h * w"}}
        sed = {"type": "tool_use", "id": "s", "name": "Bash",
               "input": {"command": "sed -i.bak 's/2 \\* (w + h)/(w + h) * 2/' shapes.py"}}
        calls = parts("claude", [{"role": "assistant", "content": [edit, sed]}])
        began = time.time() - 0.5
        time.sleep(0.05)
        with open(f) as fh:
            text = fh.read()
        write(f, text.replace("return w * h", "return h * w"))            # the Edit, as the answer streams in
        run.answer(calls, began)
        sh("sed -i.bak 's/2 \\* (w + h)/(w + h) * 2/' shapes.py", self.d)  # Claude Code runs the sed
        res = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "e", "content": "ok"},
                                                              {"type": "tool_result", "tool_use_id": "s", "content": ""}]}],
                      calls)
        run.results(calls, res)
        run.touches(2)
        got = {(e["payload"]["call"], os.path.basename(e["payload"]["path"])): e["payload"]["detail"]
               for e in run.records if e["payload"]["path"]}
        self.assertEqual([(h["at"], h["new"]) for h in got["e", "shapes.py"]["hunks"]], [(2, ["    return h * w"])])
        self.assertEqual([(h["at"], h["new"]) for h in got["s", "shapes.py"]["hunks"]], [(6, ["    return (w + h) * 2"])])

    def test_results_that_come_before_their_answer_s_end_are_checked_against_it(self):
        """As codex did live: it runs a call as soon as the answer streams it, and its next call (the results) comes
        while the answer's end is still to be recorded. The results wait for that answer; a file the NEXT answer's
        call creates is that call's, not the one before's."""

        class Watched:
            def __init__(self):
                self.changes = []

            def watch(self, cwd):
                pass

            def between(self, t0, t1):
                return {p: how for when, p, how in self.changes if t0 <= when <= t1}

            def close(self):
                pass

        seen = Watched()
        run = Run(self.d, watcher=seen)
        shell = lambda cid, cmd: {"type": "function_call", "call_id": cid, "name": "exec_command",  # noqa: E731
                                  "arguments": json.dumps({"cmd": cmd})}
        out = lambda cid: {"type": "function_call_output", "call_id": cid, "output": "Process exited with code 0"}  # noqa
        b, c = parts("codex", [shell("b1", "printf 'x' > x.txt")]), parts("codex", [shell("c1", "printf 'y' > y.txt")])
        began = time.time()
        sh("printf 'x' > x.txt", self.d)                                   # b1, run as answer B streamed it in
        seen.changes.append((began + 0.01, os.path.join(self.d, "x.txt"), "created"))
        run.results(b, results("codex", [out("b1")], b))                   # its results, before B's end
        arrived = time.time()
        seen.changes.append((arrived + 0.5, os.path.join(self.d, "y.txt"), "created"))   # c1, answer C's, later
        run.answer(b, began, answer="B")                                   # B's end, at last
        time.sleep(0.6)
        sh("printf 'y' > y.txt", self.d)
        run.results(c, results("codex", [out("c1")], c))                   # C's results, again before its end
        run.answer(c, arrived + 0.4, answer="C")
        run.touches(2)
        got = {(e["payload"]["call"], os.path.basename(e["payload"]["path"] or ""), e["payload"]["how"])
               for e in run.records if e["payload"]["path"]}
        self.assertIn(("b1", "x.txt", "created"), got)
        self.assertIn(("c1", "y.txt", "created"), got)
        self.assertNotIn("y.txt", {p for cid, p, how in got if cid == "b1"})

    def test_an_answer_whose_end_it_did_not_see_is_looked_back_for_in_the_log(self):
        """Started since the answer ended (an update from the hook to this app, a restart): its results checked against
        the answer as the log has it -- a file its call changed after the answer began is that call's."""
        run = Run(self.d, watcher=None)
        f = os.path.join(self.d, "a.py")
        calls = parts("claude", [{"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Bash",
                                                                     "input": {"command": "echo y >> a.py"}}]}])
        time.sleep(0.1)                                                    # (the file made well before the answer)
        began = time.time()
        time.sleep(0.05)
        sh("echo y >> a.py", self.d)                                       # ran before this app followed the agent
        logged = [run.event("reply_end", payload={"stop": "tool_use", "began": began}, properties={"answer_id": "A"}),
                  run.event("reply_part", calls, properties={"answer_id": "A"})]       # (newest first)
        asked = []
        run.a.look_back = lambda db, channel, before: asked.append((db, channel, before)) or logged
        res = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": ""}]}],
                      calls)
        run.results(calls, res)
        got = run.touches(1)
        self.assertEqual(asked[0][:2], ("x.db", "s"))
        self.assertIn(("t", "a.py", "modified"), got)
        self.assertTrue(f)

    def test_an_answer_whose_end_was_never_stored_is_taken_from_its_pieces(self):
        """The hook that had the answer restarted before it stored its end (an update): its pieces, stored as it
        streamed, are the answer -- its call's change is that call's, not lost."""
        run = Run(self.d, watcher=None)
        calls = parts("claude", [{"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Bash",
                                                                     "input": {"command": "echo y >> a.py"}}]}])
        time.sleep(0.1)
        turn = time.time()
        time.sleep(0.05)
        sh("echo y >> a.py", self.d)
        logged = [run.event("reply_part", calls, properties={"answer_id": "A"}),
                  run.event("model_call", payload={"kind": "turn"}, at=turn)]                  # (newest first)
        run.a.look_back = lambda db, channel, before: logged
        res = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": ""}]}],
                      calls)
        run.results(calls, res)
        self.assertIn(("t", "a.py", "modified"), run.touches(1))

    def test_a_call_whose_answer_was_not_seen_end_is_checked_for_what_it_read(self):
        saved, act.END_WAIT = act.END_WAIT, 0.2                            # (its answer's end waited for, not seen)
        self.addCleanup(setattr, act, "END_WAIT", saved)
        run = Run(self.d, watcher=None)
        write(os.path.join(self.d, "a.py"), "x\n")
        calls = parts("claude", [{"role": "assistant", "content": [
            {"type": "tool_use", "id": "t", "name": "Read", "input": {"file_path": os.path.join(self.d, "a.py")}}]}])
        res = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t",
                                                               "content": "1\tx"}]}], calls)
        run.results(calls, res)
        got = run.touches(1)
        self.assertEqual([(t["how"], t["checked"]) for t in got.values()], [("read", True)])

    def test_galaxia_s_home_is_not_a_call_s_unless_it_says_it_writes_there(self):
        """The user's choice 2: a change in Galaxia's home, ~/.claude or ~/.codex is no call's unless the call says it
        writes the file."""
        home = os.path.join(self.d, "ghome")
        os.makedirs(home)
        saved = os.environ.get("GALAXIA_HOME")
        os.environ["GALAXIA_HOME"] = home
        self.addCleanup(lambda: os.environ.pop("GALAXIA_HOME") if saved is None else
                        os.environ.__setitem__("GALAXIA_HOME", saved))
        log, memo = os.path.join(home, "session.jsonl"), os.path.join(home, "memory.md")
        write(log, "a\n")
        run = Run(self.d, watcher=None)
        uses = [{"type": "tool_use", "id": "r", "name": "Bash", "input": {"command": f"tail -1 {log}"}},
                {"type": "tool_use", "id": "w", "name": "Write", "input": {"file_path": memo, "content": "kept\n"}}]
        calls = parts("claude", [{"role": "assistant", "content": uses}])
        run.answer(calls, time.time())
        write(log, "a\nb\n")                                               # the harness's own transcript, as it runs
        write(memo, "kept\n")                                              # a memory file written by name
        res = results("claude", [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "r", "content": "a"},
                                                              {"type": "tool_result", "tool_use_id": "w", "content": "ok"}]}],
                      calls)
        run.results(calls, res)
        got = run.touches(2)
        self.assertIn(("w", "memory.md", "created"), got)
        self.assertNotIn(("r", "session.jsonl", "modified"), got)


class Watched:
    """A stand-in for the watcher: the changes a test says it reported, at the times it says."""

    def __init__(self):
        self.changes = []

    def watch(self, cwd):
        pass

    def between(self, t0, t1):
        return {p: how for when, p, how in self.changes if t0 <= when <= t1}

    def close(self):
        pass


class ProgramTest(unittest.TestCase):
    """A galaxia_exec program's calls, as the platform records them (`exec_call`), each with the id its executor's records
    carry (`<run>:<n>`): its commands checked here, its file tools left to its executor -- on real files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = os.path.realpath(self.tmp.name)
        self.run_id = str(uuid.uuid4())
        self.seen = Watched()
        self.r = Run(self.d, watcher=self.seen)

    def ran(self, n, tool, given, output, took=0.05, kind="machine", short="run", ok=True):
        """The record of a program's call `n`, as exec.ts writes it once it came back, as the feed hands it."""
        at = time.time()
        payload = {"run": self.run_id, "n": n, "tool": tool, "kind": kind, "short": short, "input": given, "ok": ok,
                   "output": output, "took": took, "at": at}
        e = self.r.event("exec_call", payload=payload)
        e["program"] = watched.program_call(payload, at)
        self.r.a.take([e])
        return at

    def executor_wrote(self, n, path, how="created"):
        self.r.a.take([self.r.event("file_touched", payload={"call": f"{self.run_id}:{n}", "path": path, "how": how,
                                                             "checked": True, "named": True, "detail": {}},
                                    properties={"app": "executor", "call_id": f"{self.run_id}:{n}"})])

    def records(self, n):
        until(lambda: len({e["payload"]["call"] for e in self.r.records}) >= n)
        time.sleep(0.4)
        return {(e["payload"]["call"].rpartition(":")[2], os.path.basename(e["payload"]["path"] or "-"),
                 e["payload"]["how"]): (e["payload"]["checked"], e["payload"]["detail"]) for e in self.r.records}

    def test_its_commands_reads_and_changes_by_its_calls_ids_its_file_tools_left_to_its_executor(self):
        a, b, c = (os.path.join(self.d, f) for f in ("a.txt", "b.txt", "c.txt"))
        write(b, "one\ntwo\n")
        write(c, "see\n")
        self.r.a.seen[b] = ["one", "two"]                                    # b.txt as last seen
        write(a, "hello\nthere\n")                                          # 1: the executor's write
        self.executor_wrote(1, a)
        self.ran(1, "executor_write", {"path": "a.txt", "content": "hello\nthere\n"}, '{"ok": true}', short="write")
        self.ran(2, "executor_run", {"command": "cat c.txt"}, json.dumps({"output": "see\n", "code": 0}))
        self.ran(3, "chat_say", {"text": "Editing b.", "type": "progress_update"}, "Shown.", kind="platform", short=None)
        began = time.time()
        sh("sed -i.bak 's/two/TWO/' b.txt && rm b.txt.bak", self.d)          # 4: a command that changes b.txt
        self.seen.changes += [(began + 0.01, a, "created"),                  # (the write, reported late, in its time)
                              (began + 0.02, b, "modified")]
        time.sleep(0.05)
        self.ran(4, "executor_run", {"command": "sed -i.bak 's/two/TWO/' b.txt && rm b.txt.bak"},
                 json.dumps({"output": "", "code": 0}), took=time.time() - began)
        time.sleep(0.05)
        sh("printf 'new\\n' > d.txt", self.d)                               # 5: the next command, right after
        self.seen.changes.append((time.time(), os.path.join(self.d, "d.txt"), "created"))
        self.ran(5, "executor_run", {"command": "printf 'new\\n' > d.txt"}, json.dumps({"output": "", "code": 0}))
        got = self.records(3)
        self.assertEqual(got[("2", "c.txt", "read")], (True, {"lines": [[1, ["see"]]]}))
        self.assertEqual(got[("4", "b.txt", "modified")][1]["hunks"][0]["new"], ["TWO"])
        self.assertIn(("5", "d.txt", "created"), got)
        self.assertEqual({k for k in got if k[0] in ("1", "3")}, set())     # the executor's and chat_say's: none here
        self.assertEqual({k for k in got if k[0] == "4"}, {("4", "b.txt", "modified")})   # not the write before it,
                                                                                         # nor the next command's

    def test_a_sed_edit_of_a_file_not_seen_before_changed_at_unknown_lines(self):
        b = os.path.join(self.d, "b.txt")
        write(b, "one\ntwo\n")
        began = time.time()
        sh("sed -i.bak 's/two/TWO/' b.txt && rm b.txt.bak", self.d)          # a new file in its place: born now
        self.seen.changes.append((began + 0.01, b, "created"))
        time.sleep(0.03)
        self.ran(1, "executor_run", {"command": "sed -i.bak 's/two/TWO/' b.txt && rm b.txt.bak"},
                 json.dumps({"output": "", "code": 0}), took=time.time() - began)
        self.assertEqual(self.records(1), {("1", "b.txt", "modified"): (None, {})})   # no look before it: no lines

    def test_a_command_s_output_cut_is_not_its_whole_its_reads_unsplit(self):
        a = os.path.join(self.d, "a.txt")
        write(a, "x" * 30 + "\n")
        self.ran(1, "executor_run", {"command": "cat a.txt"}, '{"output": "xxxxxxxxxx\n... [40 characters cut] ...')
        self.assertEqual(self.records(1), {("1", "a.txt", "read"): (None, {"unsplit": True})})


class ChangedTest(unittest.TestCase):
    """files_changed: the same notices, on the same calls, as ag's file poller made reading the whole conversation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = os.path.realpath(self.tmp.name)
        os.makedirs(os.path.join(self.d, "src"))
        os.makedirs(os.path.join(self.d, ".hidden"))
        for n in ("a.py", "src/b.py", ".hidden/c.py", "notes.txt"):
            write(os.path.join(self.d, n), "x\n")

    def test_the_same_events_as_the_poller_s_call_by_call(self):
        from file_poller_before import EventType, FileChangePoller      # ag's poller as it was (step 19)
        poller = FileChangePoller(self.d)
        poller.id = "file_changes"
        types = [EventType("environment_update", 7)]
        changed = Changed()
        said = ["Look at a.py", "and src/b.py, .hidden/c.py and later.py", "nothing here", "notes.txt then later.py"]
        since, texts, out_poller, out_source = None, [], [], []
        for n, text in enumerate(said):
            texts.append(text)
            if n == 2:
                write(os.path.join(self.d, "later.py"), "y\n")             # named before it existed
            time.sleep(0.02)
            for f in ("a.py", "src/b.py", ".hidden/c.py", "notes.txt", "later.py"):
                if os.path.exists(os.path.join(self.d, f)) and n:
                    os.utime(os.path.join(self.d, f))
            poller.watch(texts)
            got_p = poller.poll(since, types)
            got_s = changed.before_call(Call({"mark": "m", "cwd": self.d, "since": since, "texts": [text],
                                              "reset": n == 0}))
            out_poller.append(sorted((e.id, json.dumps(e.payload, sort_keys=True), json.dumps(e.properties, sort_keys=True),
                                      e.text) for e in got_p))
            out_source.append(sorted((e["id"], json.dumps(e["payload"], sort_keys=True),
                                      json.dumps(e["properties"], sort_keys=True), e["text"]) for e in got_s))
            since = time.time()
        self.assertEqual(out_source, out_poller)
        self.assertTrue(any(out_source))

    def test_told_what_is_new_of_a_conversation_it_knows_nothing_of_it_asks_for_all(self):
        with self.assertRaises(NeedReset):
            Changed().before_call(Call({"mark": "m", "cwd": self.d, "since": 1.0, "texts": ["x"], "reset": False}))


if __name__ == "__main__":
    unittest.main()
