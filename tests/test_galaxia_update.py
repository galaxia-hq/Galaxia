"""`galaxia update` (galaxia/cli/update.py): its plan on a repository of the test's own -- what changes, which of the
home's services restart by the map of parts, a full restart for the supervisor's code, each refusal -- the go-live
check's plan read, the progress kept, and an update whose build fails put back as it was."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.cli import update  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GALAXIA_", "AG_")) and k != "PYTHONPATH"}


def sh(cwd, *argv):
    return subprocess.run(argv, cwd=cwd, check=True, capture_output=True, text=True, env=ENV).stdout.strip()


class Repos:
    """An upstream repository and a checkout of it a commit behind, with Galaxia's own map of parts in both."""

    def __init__(self, base: str):
        self.upstream = os.path.join(base, "upstream")
        self.checkout = os.path.join(base, "checkout")
        os.makedirs(self.upstream)
        sh(self.upstream, "git", "init", "-q", "-b", "main")
        for k, v in (("user.name", "t"), ("user.email", "t@t")):
            sh(self.upstream, "git", "config", k, v)
        os.makedirs(os.path.join(self.upstream, "tests", "selection"))
        for f in ("model.py", "parts.toml"):
            shutil.copy(os.path.join(REPO, "tests", "selection", f), os.path.join(self.upstream, "tests", "selection"))
        self.write("galaxia/core/machines/service.py", "# 1\n")
        self.write("build.mjs", "process.exit(0)\n")
        self.first = self.commit("first")

    def write(self, path: str, text: str, where: str = "") -> None:
        full = os.path.join(where or self.upstream, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(text)

    def commit(self, message: str) -> str:
        sh(self.upstream, "git", "add", "-A")
        sh(self.upstream, "git", "commit", "-q", "-m", message)
        return sh(self.upstream, "git", "rev-parse", "HEAD")

    def clone(self) -> None:
        sh(os.path.dirname(self.checkout), "git", "clone", "-q", self.upstream, self.checkout)
        os.makedirs(os.path.join(self.checkout, "node_modules"))


@unittest.mock.patch.object(update, "node_version", lambda: ("v22.20.0", True))
class PlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = os.path.realpath(self.tmp.name)
        self.home = os.path.join(base, "home")
        os.makedirs(self.home)
        self.r = Repos(base)
        self.r.clone()

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self, **kw):
        return update.plan(self.home, self.r.checkout, **kw)

    def test_up_to_date(self):
        p = self.plan()
        self.assertTrue(p["up_to_date"])
        self.assertIsNone(p["why_not"])
        self.assertEqual(p["live"]["commit"], self.r.first)

    def test_a_machines_change_restarts_the_machines_service_and_the_platform(self):
        self.r.write("galaxia/core/machines/service.py", "# 2\n")
        second = self.r.commit("machines: a change")
        p = self.plan()
        self.assertTrue(p["can"], p["why_not"])
        self.assertEqual(p["target"]["commit"], second)
        self.assertEqual([c["subject"] for c in p["changes"]], ["machines: a change"])
        self.assertEqual([r["name"] for r in p["restarts"]], ["machines", "web"])
        self.assertIsNone(p["full"])
        self.assertEqual(p["files"], 1)
        self.assertEqual(p["install"], {"python": False, "packages": False})

    def test_the_supervisors_code_is_a_full_restart(self):
        self.r.write("galaxia/core/supervisor/supervisor.py", "# 2\n")
        self.r.commit("supervisor")
        p = self.plan()
        self.assertTrue(p["can"])
        self.assertEqual(p["full"]["why"], "galaxia/core/supervisor/supervisor.py")
        self.assertIn("Every agent ends", p["full"]["closes"])

    def test_a_policy_restarts_the_context_service_alone(self):
        self.r.write("galaxia/agents/context/policies/a.py", "# 2\n")
        self.r.commit("a policy")
        self.assertEqual([r["name"] for r in self.plan()["restarts"]], ["context", "web"])

    def test_dependencies_restart_every_python_service(self):
        self.r.write("requirements.txt", "x\n")
        self.r.commit("deps")
        p = self.plan()
        self.assertEqual([r["name"] for r in p["restarts"]], ["log", "machines", "agents", "context", "hooks", "web"])
        self.assertTrue(p["install"]["python"])

    def test_without_a_map_of_parts_by_folder(self):
        sh(self.r.upstream, "git", "rm", "-q", "-r", "tests")
        self.r.write("galaxia/agents/x.py", "# 2\n")
        self.r.commit("no map")
        self.assertEqual([r["name"] for r in self.plan()["restarts"]],
                         ["log", "machines", "agents", "context", "hooks", "web"])

    def test_a_backend_changed_is_said_left_running(self):
        self.r.write("apps/chat/app.toml", 'name = "chat"\nlabel = "Chat"\n[backend]\ncommand = ["node", "b.mjs"]\n')
        self.r.write("apps/chat/backend/b.ts", "1\n")
        self.r.write("apps/chat/panel/p.ts", "1\n")
        self.r.commit("chat")
        self.assertEqual(self.plan()["backends"], [{"name": "chat", "label": "Chat"}])

    def test_refused_with_changes_of_its_own(self):
        self.r.write("galaxia/core/machines/service.py", "# 2\n")
        self.r.commit("machines")
        self.r.write("build.mjs", "// mine\n", where=self.r.checkout)
        p = self.plan()
        self.assertFalse(p["can"])
        self.assertIn("changes of its own", p["why_not"])
        self.assertEqual([r["name"] for r in p["restarts"]], ["machines", "web"])     # (said all the same)

    def test_refused_on_no_branch_and_off_git(self):
        sh(self.r.checkout, "git", "checkout", "-q", "--detach")
        self.assertIn("on no branch", self.plan()["why_not"])
        p = update.plan(self.home, self.home)
        self.assertIn("isn't a git checkout", p["why_not"])

    def test_refused_when_it_cant_fast_forward(self):
        self.r.write("galaxia/core/machines/service.py", "# 2\n")
        self.r.commit("theirs")
        self.r.write("x.txt", "mine\n", where=self.r.checkout)
        sh(self.r.checkout, "git", "add", "x.txt")
        sh(self.r.checkout, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "mine")
        self.assertIn("can't fast-forward", self.plan()["why_not"])

    def test_an_old_node_refuses(self):
        self.r.write("galaxia/core/machines/service.py", "# 2\n")
        self.r.commit("machines")
        with unittest.mock.patch.object(update, "node_version", lambda: ("v20.1.0", False)):
            self.assertIn("Node 22.13", self.plan()["why_not"])


class CheckSaidTest(unittest.TestCase):
    def test_a_plans_summary_read(self):
        text = ("Plan 165f1991..994193e8\n  every test: pyproject.toml (the shared base); x\n  175 files\n\n"
                "    checks          6 of 6\n    python        133 of 266\n    playwright     0 of 82\n")
        got = update.check_said(text)
        self.assertEqual(got["suites"], {"checks": [6, 6], "python": [133, 266], "playwright": [0, 82]})
        self.assertEqual((got["tests"], got["of"]), (139, 354))
        self.assertEqual(got["everything"], "pyproject.toml (the shared base)")
        self.assertEqual(got["minutes"], round(update.CHECK_MINUTES * 139 / 354))


class ProgressTest(unittest.TestCase):
    def test_steps_and_end(self):
        with tempfile.TemporaryDirectory() as home:
            p = {"target": {"short": "abcd1234"}, "full": None,
                 "restarts": [{"label": "the platform"}]}
            prog = update.Progress(home, {"state": "running", "steps": update.steps_of(p, False, ["notes"])})
            self.assertEqual([s["name"] for s in prog.data["steps"]], ["check", "code", "build", "restart", "apps"])
            prog.step("check", "running")
            self.assertEqual(update.progress(home)["step"], "check")
            prog.step("check", "done")
            prog.step("code", "running")
            prog.end("failed", "no")
            got = update.progress(home)
            self.assertEqual([s["state"] for s in got["steps"]], ["done", "failed", "skipped", "skipped", "skipped"])
            self.assertEqual((got["state"], got["said"], got["step"]), ("failed", "no", None))

    def test_a_full_restarts_steps(self):
        p = {"target": {"short": "x"}, "full": {"why": "s"}, "restarts": []}
        self.assertEqual([s["name"] for s in update.steps_of(p, True, [])], ["stop", "code", "build", "start"])

    def test_galaxia_up_to_date_its_apps_alone(self):
        p = {"target": {"short": "x"}, "up_to_date": True, "full": None, "restarts": []}
        self.assertEqual([s["name"] for s in update.steps_of(p, False, ["notes"])], ["apps"])


class WorkTest(unittest.TestCase):
    """An update run (`--work`, as `--start` runs it) whose build fails: the checkout put back where it was, built
    again, nothing restarted, and its progress says so."""

    def test_a_failed_build_puts_the_code_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = os.path.realpath(tmp)
            home = os.path.join(base, "home")
            os.makedirs(home)
            r = Repos(base)
            r.clone()
            first = r.first
            r.write("build.mjs", "process.exit(3)\n")
            r.write("galaxia/core/machines/service.py", "# 2\n")
            second = r.commit("a broken build")
            log = os.path.join(base, "update.log")
            with open(log, "w") as out:
                rc = subprocess.run([sys.executable, "-m", "galaxia.cli.update", "--work", "--home", home, "--repo",
                                     r.checkout, "--to", second, "--log", log, "--force"],
                                    env={**ENV, "PYTHONPATH": REPO}, stdout=out, stderr=subprocess.STDOUT).returncode
            with open(log) as fh:
                said = fh.read()
            self.assertEqual(rc, 1, said)
            got = update.progress(home)
            self.assertEqual(got["state"], "failed", said)
            self.assertIn("the build failed", got["said"])
            self.assertIn(f"back at {first[:8]}", got["said"])
            self.assertEqual([(s["name"], s["state"]) for s in got["steps"]],
                             [("code", "done"), ("build", "failed"), ("restart", "skipped")])
            self.assertEqual(sh(r.checkout, "git", "rev-parse", "HEAD"), first)
            self.assertIsNone(update.running(home))


class CommandTest(unittest.TestCase):
    def test_plan_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = os.path.realpath(tmp)
            r = Repos(base)
            r.clone()
            out = subprocess.run([sys.executable, "-m", "galaxia.cli", "--home", os.path.join(base, "home"), "update",
                                  "--plan", "--json", "--repo", r.checkout, "--no-fetch"],
                                 env={**ENV, "PYTHONPATH": REPO}, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(json.loads(out.stdout)["up_to_date"])


if __name__ == "__main__":
    unittest.main()
