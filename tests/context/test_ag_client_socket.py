"""galaxia/agents/context/client/ag_client.py over the home's context server's socket (GALAXIA_CONTEXT_SOCKET): each
request a line, its id, op and group first, answered by id in any order; a server not there, or gone mid-call, answers
{"error"} at once and never blocks the call; a read cut off is told as a gap once connected again. The server is a
stand-in on a socket of the test's."""

import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from galaxia.agents.context.client import ag_client  # noqa: E402


class Stand:
    """A stand-in context server: what it was sent, raw and as requests; `answer(request)` -> an answer, None (none),
    or "cut" (the connection closed under the request)."""

    def __init__(self, answer):
        self.answer, self.raw, self.got = answer, [], []

    async def serve(self, path):
        self.server = await asyncio.start_unix_server(self.connection, path=path)

    async def connection(self, reader, writer):
        while True:
            line = await reader.readline()
            if not line:
                break
            self.raw.append(line.decode())
            request = json.loads(line)
            self.got.append(request)
            said = self.answer(request)
            if said == "cut":
                writer.close()
                return
            if said is not None:
                writer.write((json.dumps(dict(said, id=request["id"])) + "\n").encode())
                await writer.drain()


class SocketClientTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agcs-")            # a home of its own: its socket where it keeps it
        os.makedirs(os.path.join(self.tmp, "run"))
        self.path = os.path.join(self.tmp, "run", "context.sock")
        self.saved = {k: os.environ.get(k) for k in (ag_client.SOCKET_ENV, "AG_HOME")}
        os.environ.update({ag_client.SOCKET_ENV: self.path, "AG_HOME": os.path.join(self.tmp, "ag")})

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_only_its_own_home_s_socket_is_used(self):
        """Another home's socket named (an agent's, inherited by a test on a home of its own): not used -- a server of
        its own over stdio in its place."""
        os.environ[ag_client.SOCKET_ENV] = "/elsewhere/run/context.sock"
        self.assertIsNone(ag_client.socket_path())
        self.assertIsNone(ag_client.AgClient("t").socket_path)
        os.environ[ag_client.SOCKET_ENV] = self.path
        self.assertEqual(ag_client.socket_path(), self.path)

    def run_with(self, answer, test):
        async def main():
            stand = Stand(answer)
            await stand.serve(self.path)
            client = ag_client.AgClient("t", timeout=2)
            try:
                return stand, await test(client)
            finally:
                await client.stop()
                stand.server.close()
        return asyncio.run(main())

    def test_a_request_goes_over_the_socket_its_id_op_and_group_first(self):
        async def test(c):
            return await asyncio.gather(c.request("rewrite", {"gatherer": "g", "events": [1]}),
                                        c.request("insert", {"gatherer": "h", "events": [2]}))
        stand, (a, b) = self.run_with(lambda r: {"echo": r["events"]}, test)
        self.assertEqual((a["echo"], b["echo"]), ([1], [2]))
        self.assertRegex(stand.raw[0], r'^\{"id": \d+, "op": "rewrite", "gatherer": "g", ')
        self.assertIsNone(ag_client.AgClient("t").proc)              # (no server of its own started)

    def test_no_server_there_answers_an_error_at_once(self):
        async def main():
            t0 = time.time()
            got = await ag_client.AgClient("t").request("rewrite", {"gatherer": "g", "events": []})
            return got, time.time() - t0
        got, took = asyncio.run(main())
        self.assertIn("not reachable", got["error"])
        self.assertLess(took, 2)

    def test_a_read_cut_off_is_an_error_and_told_as_a_gap_once_connected_again(self):
        cut = [True]

        def answer(r):
            if r["op"] == "rewrite" and cut[0]:
                cut[0] = False
                return "cut"
            return None if r["op"] == "gap" else {"ok": True}

        async def test(c):
            first = await c.request("rewrite", {"gatherer": "g", "properties": {"channel": "c"}, "run": "r1",
                                                "process": {"pid": 5, "started": "x"}, "events": [1]})
            after = await c.request("ping", {})
            await asyncio.sleep(0.1)
            return first, after
        stand, (first, after) = self.run_with(answer, test)
        self.assertIn("connection ended", first["error"])
        self.assertTrue(after["ok"])
        gap, = [r for r in stand.got if r["op"] == "gap"]
        self.assertEqual({k: gap[k] for k in ("gatherer", "properties", "run", "process", "lost")},
                         {"gatherer": "g", "properties": {"channel": "c"}, "run": "r1",
                          "process": {"pid": 5, "started": "x"}, "lost": "rewrite"})

    def test_no_answer_in_time_is_an_error(self):
        async def test(c):
            return await c.request("rewrite", {"gatherer": "g", "events": []}, timeout=0.2)
        _, got = self.run_with(lambda r: None, test)
        self.assertIn("no answer in", got["error"])


if __name__ == "__main__":
    unittest.main()
