"""The platform in TypeScript (galaxia/platform/, DESIGN.md "Step 15"): its own tests (galaxia/platform/test/*.test.ts:
the router and the own-page rules, the gate's check and a connection's protocol, the import rules, the link to the
agent service -- a fake's, then the real agent and log services on a scratch home this test builds, the agent service
killed and started again under a feed) in Node's own test runner, their types stripped, as `pnpm --filter
@galaxia/platform test` runs them but with the home. Skipped where no Node 22 is on PATH, or the front end's workspace is
not installed (`node build.mjs` installs it). And the conformance suite's scenarios of the parts built so far (step
15.2's frame: front, gate, link; 15.9's installer; 15.5's apps; 15.4's home; 15.6's agents; 15.7's docs; 15.8's
gateway) on its bundle, held as the Python job's own: every answer the Python server's, but those of a part not here
yet (the CI leg python-platform-ts runs every part's). And a large file's merge on it, a home read meanwhile
(LargeMergeTest); `--out`, the page written with its data inside it, the Python server's (OutTest)."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, ROOT)
sys.path.insert(0, TESTS)

from test_rpc_ts import node  # noqa: E402

PLATFORM = os.path.join(ROOT, "galaxia", "platform")


class PlatformTest(unittest.TestCase):
    def test_the_typescript_platform_s_own_tests(self):
        found = node()
        if not found:
            self.skipTest("no Node 22 on PATH")
        if not os.path.isdir(os.path.join(PLATFORM, "node_modules")):
            self.skipTest("the front end's workspace is not installed (node build.mjs)")
        tmp = tempfile.mkdtemp(prefix="gx-ts-")
        self.addCleanup(shutil.rmtree, tmp, True)
        home = os.path.join(tmp, "home")
        from application_layer.testing import home as homes
        from galaxia.agents.context.store import paths
        from galaxia.agents.service import where
        was = paths.TRACE_DIR, paths.HOME, where.home()
        try:
            homes.build(home, "g", homes.TEST_ACTORS, cwd=tmp)
        finally:
            paths.TRACE_DIR, paths.HOME, back = was
            where.point_at(back)
        env = {k: v for k, v in os.environ.items() if k not in (
            "GALAXIA_HOME", "GALAXIA_LOG_SOCKET", "GALAXIA_CONTEXT_SOCKET", "GALAXIA_AGENT", "GALAXIA_PLATFORM",
            "GALAXIA_SUPERVISOR", "GALAXIA_SUPERVISOR_TOKEN", "GALAXIA_SUPERVISOR_PID")}
        env.update(PLATFORM_TEST_HOME=home, GALAXIA_TEST_PYTHON=sys.executable, GALAXIA_STUB_HARNESS="1",
                   GALAXIA_APPS_INDEX="", PYTHONPATH=os.pathsep.join([ROOT, env.get("PYTHONPATH", "")]).rstrip(os.pathsep))
        tests = sorted(os.path.join("test", n) for n in os.listdir(os.path.join(PLATFORM, "test")) if n.endswith(".test.ts"))
        run = subprocess.run([found, "--test", "--experimental-strip-types", "--no-warnings", *tests], cwd=PLATFORM,
                             env=env, capture_output=True, text=True, timeout=600)
        self.assertEqual(run.returncode, 0, run.stdout[-6000:] + run.stderr[-3000:])
        self.assertIn("# fail 0", run.stdout)
        self.assertNotIn("# pass 0\n", run.stdout)


class FrameConformanceTest(unittest.TestCase):
    """The conformance suite's scenarios of the parts built so far on the TypeScript platform (its bundle: `node
    build.mjs` builds it with the page): the frame's (15.2: front, gate, link), the installer's (15.9), apps/' (15.5),
    home/'s (15.4), agents/' (15.6), docs/' (15.7) and gateway/'s (15.8)."""

    def check(self, part: str) -> None:
        from platform_conformance.session import compare, platform_named, run
        if not node():
            self.skipTest("no Node 22 on PATH")
        why = platform_named("ts")
        if why:
            self.skipTest(why)
        later: list = []
        diffs = compare(part, run(part, "ts"), not_here_yet=later)
        self.assertFalse(diffs, f"{part}: what the TypeScript platform answers is not what was recorded:\n  "
                         + "\n  ".join(diffs))

    def test_front(self):
        self.check("front")

    def test_gate(self):
        self.check("gate")

    def test_link(self):
        self.check("link")

    def test_installer(self):
        self.check("installer")

    def test_apps(self):
        self.check("apps")

    def test_home(self):
        self.check("home")

    def test_agents(self):
        self.check("agents")

    def test_docs(self):
        self.check("docs")

    def test_gateway(self):
        self.check("gateway")


def large_text(lines: int) -> str:
    """A text of `lines` lines, as prose's: most different, every fourth blank and some a fence (lines that repeat:
    what makes a diff slow)."""
    return "".join("\n" if i % 4 == 3 else "```\n" if i % 9 == 5 else f"line {i} {'word ' * (i % 23)}\n"
                   for i in range(lines))


def home_reads_while_merging(platform: str, lines: int = 40000) -> dict:
    """On a platform of its own (the conformance suite's Session): a large file open in a Shelf's panel, a line typed
    there, then changed on disk -- GET /api/home read over and over until the panel is sent the file's change merged
    (docs/' look, every POLL): how long the slowest read took, how many were made, how long the merge took to come."""
    import http.client
    import threading
    import time
    from platform_conformance.session import Session
    with Session(platform) as s:
        path = os.path.join(s.work, "big.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(large_text(lines))
        inst = s.d.open("shelf", "g", s.work)
        p = s.panel("shelf", inst)
        sid = p.call("docs.open", {"path": path, "root": s.work, "client": 1})["stream"]
        p.item(sid, "init")

        def home() -> float:
            conn = http.client.HTTPConnection("127.0.0.1", s.d.port, timeout=60)
            start = time.perf_counter()
            conn.request("GET", "/api/home", headers={"Host": f"127.0.0.1:{s.d.port}"})
            conn.getresponse().read()
            conn.close()
            return time.perf_counter() - start

        for _ in range(3):
            home()                                                  # (warm)
        took: list = []
        done = threading.Event()

        def reads() -> None:
            while not done.is_set():
                took.append(home())
                time.sleep(0.005)

        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text.replace(f"line {lines - 100} ", f"line {lines - 100} changed on disk ", 1))
        start = time.perf_counter()
        t = threading.Thread(target=reads)
        t.start()
        try:
            got = p.item(sid, "update")
        finally:
            done.set()
            t.join()
        return {"slowest": max(took), "reads": len(took), "merged_in": time.perf_counter() - start,
                "disk": got.get("disk")}


class LargeMergeTest(unittest.TestCase):
    """A large file's change on disk merged in docs/' worker thread, not on the event loop (merges.ts): the platform's
    home read meanwhile is not held for it (before, a 1.8 MB file's merge held every call for over a second)."""

    def test_a_large_merge_does_not_stall_a_home_read(self):
        from platform_conformance.session import platform_named
        if not node():
            self.skipTest("no Node 22 on PATH")
        why = platform_named("ts")
        if why:
            self.skipTest(why)
        got = home_reads_while_merging("ts")
        print(f"\n  a 1.8 MB file's change merged in {got['merged_in']:.2f} s; meanwhile {got['reads']} home reads, "
              f"the slowest {got['slowest'] * 1000:.0f} ms", file=sys.stderr)
        self.assertTrue(got["disk"])
        self.assertGreater(got["reads"], 3)
        self.assertLess(got["slowest"], 0.4)


def _snapshot(text: str):
    """(the script holding a page's data, its data) of a page written by `--out`."""
    import json
    import re
    found = re.search(r"window\.AG_SNAPSHOT = (.*?);</script>", text, re.S)
    assert found, "no data in the page"
    return found.group(0), json.loads(found.group(1).replace("\\u003c", "<"))


class OutTest(unittest.TestCase):
    """`--out FILE` (step 15.10): the page written with its data inside it -- the home's snapshot, every agent over
    time, the avatars as kept, the Sidebar's snapshot build and the page's scripts inside it -- by the TypeScript
    platform as by the Python server, on a test home whose services run (a platform on it: the TypeScript one asks the
    agent service, as a client, where the Python one reads the log itself): the page around its data the same bytes,
    its data the same but the time it was read; galaxia.db not written. (No group titled: since step 15b's 2c the
    TypeScript platform keeps the list's tree in galaxia.db's nodes, the Python server in the tables before them.)"""

    def test_the_page_with_its_data_is_the_python_server_s(self):
        from platform_conformance.session import PLATFORMS, Session, platform_named
        from galaxia.cli import supervised
        if not node():
            self.skipTest("no Node 22 on PATH")
        why = platform_named("ts")
        if why:
            self.skipTest(why)
        with Session("python") as s:
            s.d.open("notepad", "g", s.work)
            s.http("POST", "/api/saved", {"gatherer": "g", "channel": "c2", "saved": True})
            env = {**os.environ, "GALAXIA_HOME": s.home}
            db = os.path.join(s.home, "galaxia.db")
            before = os.stat(db).st_mtime_ns
            pages = {}
            python = [sys.executable, "-P", "-m", supervised.web(s.home, "127.0.0.1", 0, [], s.work).run]
            for name, cmd in (("python", PLATFORMS["python"] or python), ("ts", supervised.ts_command(node()))):
                out = os.path.join(s.tmp, f"{name}.html")
                done = subprocess.run([*cmd, "--home", s.home, "--out", out, "--no-build"], env=env, cwd=ROOT,
                                      capture_output=True, text=True, timeout=300)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(done.stdout.strip(), f"wrote {out}")
                with open(out, encoding="utf-8") as fh:
                    pages[name] = fh.read()
            self.assertEqual(os.stat(db).st_mtime_ns, before)
            (py_script, py), (ts_script, ts) = _snapshot(pages["python"]), _snapshot(pages["ts"])
            self.assertEqual(pages["ts"].replace(ts_script, ""), pages["python"].replace(py_script, ""))
            for got in (py, ts):
                for k in ("now", "running_seconds"):
                    got["home"].pop(k, None)
            self.assertEqual(ts, py)
            self.assertTrue(py["avatars"] and py["side"] and any(g["agents"] for g in py["home"]["gatherers"]))


if __name__ == "__main__":
    unittest.main()
