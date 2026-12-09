"""`galaxia actors` (galaxia/cli/actors.py), where each op goes: (37.3b) when, watches and unwatch -- the watches the
galaxia app keeps -- asked of its tools actors_<op> through the platform (POST /api/apps/agent/call), as the list's
operations are; the rest of the agent service, as before. From an agent's shell its run token carried as the bearer
header; from a plain shell none -- and with no actor given, refused as before, before anything is asked. What each
prints is what it printed."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
from galaxia.cli import actors  # noqa: E402
from galaxia.utils import run_token as tokens  # noqa: E402

TARGET = {"id": "t1", "channel": "t1", "status": "running", "you": False, "gatherer_agent": False}


class Answer:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body


def run(argv, env, answers):
    """`galaxia actors argv` in `env`: (code, out, err, [(url, body, headers)] asked of the platform, ops asked of the
    agent service)."""
    asked, direct = [], []

    def urlopen(req, timeout=None):
        body = json.loads(req.data)
        asked.append((req.full_url, body, dict(req.header_items())))
        return Answer({"content": [{"type": "text", "text": json.dumps(answers[body["tool"]])}], "isError": False})

    def agent_layer(home, me, op, opts, flagged):
        direct.append((me, op))
        return {"sent": True, "to": TARGET, "queued": False} if op == "send" else {}
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(actors.urllib.request, "urlopen", urlopen), \
            mock.patch.object(actors, "agent_layer", agent_layer), redirect_stdout(out), redirect_stderr(err):
        code = actors.main(argv)
    return code, out.getvalue(), err.getvalue(), asked, direct


AGENT_SHELL = {"GALAXIA_AGENT": "c1", "GALAXIA_RUN_TOKEN": "rt1", "GALAXIA_PLATFORM": "http://127.0.0.1:9"}
PLAIN_SHELL = {"GALAXIA_PLATFORM": "http://127.0.0.1:9"}
ANSWERS = {"actors_when": {"watch": 12, "target": TARGET, "note": "then merge"},
           "actors_watches": {"watches": [{"watch": 12, "note": "then merge", "created": 1.0, "target": TARGET}]},
           "actors_unwatch": {"dropped": 12}}


class RoutingTest(unittest.TestCase):
    def test_the_watches_are_asked_of_the_app_with_the_run_s_token_and_print_as_before(self):
        code, out, err, asked, direct = run(["when", "t1", "--note", "then merge"], AGENT_SHELL, ANSWERS)
        self.assertEqual((code, err, direct), (0, "", []))
        url, body, headers = asked[0]
        self.assertEqual((url, body), ("http://127.0.0.1:9/api/apps/agent/call",
                                       {"actor": "c1", "tool": "actors_when", "args": {"ref": "t1", "note": "then merge"}}))
        self.assertEqual(headers.get(tokens.HEADER.capitalize()), tokens.bearer("rt1"))
        self.assertEqual(out, "Watch 12: an update comes in your conversation once actor t1 is done (it is running now).\n")
        code, out, _, asked, _ = run(["watches"], AGENT_SHELL, ANSWERS)
        self.assertEqual((asked[0][1]["tool"], asked[0][1]["args"]), ("actors_watches", {}))
        self.assertEqual(out, "- watch 12: actor t1's turn over -- then merge\n")
        code, out, _, asked, _ = run(["unwatch", "12"], AGENT_SHELL, ANSWERS)
        self.assertEqual((asked[0][1]["args"], out), ({"watch": 12}, "Watch 12 dropped.\n"))

    def test_from_a_plain_shell_no_token_is_carried_and_with_no_actor_nothing_is_asked(self):
        code, out, err, asked, direct = run(["--as", "c1", "when", "t1"], PLAIN_SHELL, ANSWERS)
        self.assertEqual(code, 0)
        self.assertEqual(asked[0][1]["actor"], "c1")
        self.assertNotIn(tokens.HEADER.capitalize(), asked[0][2])      # (the platform's run check: as the agent service's)
        code, out, err, asked, direct = run(["when", "t1"], PLAIN_SHELL, ANSWERS)
        self.assertEqual((code, asked, direct), (1, [], []))
        self.assertIn("which actor asks?", err)

    def test_the_rest_is_the_agent_service_s_as_before(self):
        code, _, _, asked, direct = run(["send", "t1", "hi"], AGENT_SHELL, ANSWERS)
        self.assertEqual((code, asked, direct), (0, [], [("c1", "send")]))
        self.assertEqual(set(actors.PLATFORM_OPS) & {"send", "new", "close", "wait", "list", "show", "who",
                                                     "coordinators", "apps"}, set())

if __name__ == "__main__":
    unittest.main()
