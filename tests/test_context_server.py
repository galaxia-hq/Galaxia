"""The context server, one per home (galaxia/agents/context/server.py): ag's messages on run/context.sock for every
harness, each group's requests answered by a worker of its own (ag's server over stdio) so groups build side by side;
the agent layer's own `build` asked of it (client.py); a read cut off logged as a gap in the read log; a server gone
answering {"error"} at once, and found again once it is back; the home's log service down, a call answered {"error"}
too. Each test's server, and its workers, killed with it, and the log service it writes through."""

import asyncio
import os
import shutil
import signal
import sqlite3
from joined import joined  # noqa: E402
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.testing.home import add_group, build  # noqa: E402
from galaxia.agents.context import client as context  # noqa: E402
from galaxia.agents.context import server as context_server  # noqa: E402
from galaxia.core import home as homes  # noqa: E402

PY = sys.executable


def events(n: int, prefix: str) -> list:
    from galaxia.agents.harnesses.codex import adaptor as codex
    items = []
    for k in range(1, n + 1):
        items += [{"type": "message", "role": "user", "id": f"{prefix}u{k}",
                   "content": [{"type": "input_text", "text": f"question {k}"}]},
                  {"type": "message", "role": "assistant", "id": f"{prefix}a{k}",
                   "content": [{"type": "output_text", "text": f"answer {k}"}]}]
    return codex.to_events(items)


class ContextServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gx-ctx-")
        self.home = os.path.join(self.tmp, "h")
        self.saved = {k: os.environ.get(k) for k in ("GALAXIA_HOME", context_server.ENV)}
        build(self.home, "g", cwd=self.tmp)
        add_group("g2", (), cwd=self.tmp)
        os.environ.update(GALAXIA_HOME=self.home)
        self.path = homes.context_socket(self.home)
        self.start_log()                                # the home's writer of events, as the agent service starts it
        self.start()

    def start_log(self):
        from galaxia.core.clients import log as log_client
        out = open(os.path.join(self.tmp, "log-service.log"), "ab")
        self.log_proc = subprocess.Popen([PY, "-P", "-m", "galaxia.core.log.service", "--home", self.home],
                                         env=dict(os.environ, PYTHONPATH=ROOT), stdout=out, stderr=out,
                                         start_new_session=True)
        out.close()
        self.assertTrue(log_client.wait_for(homes.log_socket(self.home), 20), "the log service did not answer")

    def stop_log(self):
        if self.log_proc.poll() is None:
            self.log_proc.terminate()
            self.log_proc.wait(15)

    def start(self):
        log = open(os.path.join(self.tmp, "context.log"), "ab")
        self.proc = subprocess.Popen([PY, "-P", "-m", "galaxia.agents.context.server", "--home", self.home],
                                     env=dict(os.environ, PYTHONPATH=ROOT), stdout=log, stderr=log,
                                     start_new_session=True)
        log.close()
        end = time.time() + 20
        while not context_server.ping(self.path):
            self.assertIsNone(self.proc.poll(), "the context server ended")
            self.assertLess(time.time(), end, "the context server did not answer")
            time.sleep(0.05)
        os.environ[context_server.ENV] = self.path

    def stop(self):
        if self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)          # (its workers end as their input does)
                self.proc.wait(15)
            except (OSError, subprocess.TimeoutExpired):
                pass
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except OSError:
            pass
        self.proc.wait()

    def tearDown(self):
        self.stop()
        self.stop_log()
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ask(self, *requests):
        from galaxia.agents.context.client.ag_client import AgClient

        async def run():
            c = AgClient("test")
            try:
                return await asyncio.gather(*(c.request(op, body) for op, body in requests))
            finally:
                await c.stop()
        return asyncio.run(run())

    def workers(self) -> int:
        got = subprocess.run(["pgrep", "-P", str(self.proc.pid)], capture_output=True, text=True).stdout.split()
        return len(got)

    def test_each_group_is_answered_by_a_worker_of_its_own(self):
        a, b = self.ask(("rewrite", {"gatherer": "g", "properties": {"channel": "c1"}, "events": events(2, "a")}),
                        ("rewrite", {"gatherer": "g2", "properties": {"channel": "c2"}, "events": events(3, "b")}))
        self.assertFalse(a.get("error") or b.get("error"), (a, b))
        self.assertTrue(a["context"] and b["context"])
        self.assertIn("4 events in", a["note"])
        self.assertEqual(self.workers(), 2)
        pong, = self.ask(("ping", {}))
        self.assertTrue(pong["pong"])

    def test_with_the_log_service_down_a_call_is_an_error_built_from_nothing_until_it_is_back(self):
        """Step 19: its workers write events through the log service alone; while it is down a model call's insert
        fails at once, and the call is answered {"error"} with no context -- the harness's own messages go out."""
        self.stop_log()
        began = time.monotonic()
        got, = self.ask(("rewrite", {"gatherer": "g", "properties": {"channel": "c1"}, "events": events(2, "d")}))
        self.assertLess(time.monotonic() - began, 3.0)
        self.assertIsNone(got["context"])
        self.assertIn("log service is down", got["error"])
        self.start_log()
        got, = self.ask(("rewrite", {"gatherer": "g", "properties": {"channel": "c1"}, "events": events(2, "d")}))
        self.assertFalse(got.get("error"), got)
        self.assertTrue(got["context"])

    def test_the_agent_layer_asks_it_for_a_build(self):
        self.ask(("rewrite", {"gatherer": "g", "properties": {"channel": "c1"}, "events": events(2, "a")}))
        got = context.ask({"op": "build", "gatherer": "g", "properties": {"channel": "c1"}, "min_messages": 1},
                          self.home)
        self.assertIsInstance(got, dict)
        self.assertNotIn("error", got)
        self.assertNotIn("error", context.ask({"op": "build", "gatherer": "none-such", "properties": {}}, self.home))   # one log
        self.assertIsNone(context.ask({"op": "build", "gatherer": "g", "properties": {}}, self.tmp))   # another's

    def test_a_gap_is_logged_in_the_read_log(self):
        self.ask(("rewrite", {"gatherer": "g", "properties": {"channel": "c1"}, "events": events(2, "a")}))
        got, = self.ask(("gap", {"gatherer": "g", "properties": {"channel": "c1"}, "at": "2026-11-29T10:00:00+00:00",
                                 "run": "r9", "lost": "rewrite"}))
        self.assertIsInstance(got.get("read_id"), int, got)
        from galaxia.agents.context.store import paths
        conn = joined(paths.db_path("g"))
        try:
            row = conn.execute("SELECT manager, run, read_at, p_channel FROM _reads WHERE read_id = ?",
                               (got["read_id"],)).fetchone()
            stays = conn.execute("SELECT count(*) FROM _stays WHERE from_read = ?", (got["read_id"],)).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(row, ("gap", "r9", "2026-11-29T10:00:00+00:00", "c1"))
        self.assertEqual(stays, 0)                                  # what the read before made goes on
        # and the calls after it are read as before, in its group and in another: a gap is made by no policy
        for group, channel in (("g", "c1"), ("h", "c2")):
            got, = self.ask(("rewrite", {"gatherer": group, "properties": {"channel": channel}, "events": events(2, "b")}))
            self.assertFalse(got.get("error"), got)
            self.assertTrue(got.get("context"), got)

    def test_a_server_gone_answers_an_error_at_once_and_is_found_again(self):
        self.ask(("ping", {}))
        self.stop()
        t0 = time.time()
        got, = self.ask(("rewrite", {"gatherer": "g", "properties": {"channel": "c"}, "events": events(1, "x")}))
        self.assertIn("not reachable", got["error"])
        self.assertLess(time.time() - t0, 3)
        self.start()
        got, = self.ask(("rewrite", {"gatherer": "g", "properties": {"channel": "c"}, "events": events(1, "x")}))
        self.assertTrue(got.get("context"), got)

    def test_a_worker_gone_mid_call_answers_an_error(self):
        self.ask(("ping", {}), ("open", {"gatherer": "g", "properties": {}}))
        worker, = subprocess.run(["pgrep", "-P", str(self.proc.pid)], capture_output=True, text=True).stdout.split()
        os.kill(int(worker), signal.SIGKILL)
        time.sleep(0.3)
        got, = self.ask(("latest", {"gatherer": "g", "properties": {"channel": "c"}, "n": 1}))
        self.assertNotIn("error", got)                              # started again on the next request
        self.assertEqual(self.workers(), 1)


if __name__ == "__main__":
    unittest.main()
