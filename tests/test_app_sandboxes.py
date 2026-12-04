"""Sandboxes (apps/sandboxes/; DESIGN.md, "Step 23", 23.6): the machines Galaxia runs agents' commands on. Its reach for
each kind of machine and the transport made from it (quoted for a shell there, or not); a container's life with Docker
faked -- started with the app's label, Python tested in it, a folder copied in, the machine added, then removed: the
container deleted only if it carries that label -- what it keeps in its data, and that it never removes what it did not
make (a machine it did not add, a container not labelled its own, Galaxia's folder on a machine that had one already);
a task's commands run on a machine (the executor placed there, its window opened and put in the task, the one before
closed); a folder's files as copied (git's, else all) through a real tar; Python tested for real here; and its panel's
requests and the task menu's command on the fake Galaxia."""

import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "apps", "sandboxes"))

import galaxia  # noqa: E402,F401 - this checkout's galaxia_app first (galaxia/sdk)
from galaxia_app import Invalid, NotFound, Refused  # noqa: E402
from galaxia_app.testing import FakeGalaxia  # noqa: E402
from galaxia_interface.manifest import parse  # noqa: E402

from sandboxes import backend, copying, reach as R, runner as run  # noqa: E402
from sandboxes.kept import Kept  # noqa: E402
from sandboxes.sandboxes import LABEL, STOP_GALAXIA, Sandboxes, task_link  # noqa: E402

FOLDER = os.path.join(ROOT, "apps", "sandboxes")
GCLOUD = ["gcloud", "compute", "ssh", "--zone", "us-central1-f", "vm-1", "--project", "p-1", "--quiet", "--"]


def manifest():
    with open(os.path.join(FOLDER, "app.toml"), "rb") as fh:
        return parse(tomllib.load(fh), FOLDER, "app.toml")


class FakeRunner:
    """Commands as the app would run them, recorded; each answered by `answer(argv, input)` -> (code, out, err).
    `stream` hands the feed a buffer, kept in `fed`."""

    def __init__(self, answer=None):
        self.ran = []
        self.fed = {}
        self.answer = answer or (lambda argv, data: (0, b"", b""))

    def run(self, argv, input=b"", timeout=60):
        self.ran.append(list(argv))
        code, out, err = self.answer(list(argv), input)
        return run.Ran(code, out, err)

    def stream(self, argv, feed, timeout=600):
        buf = io.BytesIO()
        feed(buf)
        self.ran.append(list(argv))
        self.fed[tuple(argv)] = buf.getvalue()
        code, out, err = self.answer(list(argv), b"")
        return run.Ran(code, out, err)

    def named(self, word):
        return [a for a in self.ran if word in a]


def probe_said(hostname="box", existed=False, version=(3, 11, 2), home_dir="/root"):
    return (0, (json.dumps({"python": list(version), "hostname": hostname, "home_dir": home_dir,
                            "there": f"{home_dir}/.galaxia-node", "existed": existed}) + "\n").encode(), b"")


class FakeCalls:
    """What the app asks of Galaxia, played: machines listed and added, windows opened in groups, tasks."""

    def __init__(self):
        self.machines = [{"name": "local", "reach": [], "home": "/h", "state": "reachable", "since": None,
                          "why": None, "there": "/h"}]
        self.calls = []
        self.windows = {}             # id: {group, app, folder, machine}
        self.n = 0

    def machines_list(self):
        return [dict(m) for m in self.machines]

    def machines_add(self, name, reach, home):
        self.calls.append(("machines.add", name, list(reach), home))
        m = {"name": name, "reach": list(reach), "home": home, "state": "reachable", "since": None, "why": None,
             "there": f"/root/{home.lstrip('~/')}"}
        self.machines.append(m)
        return m

    def machines_remove(self, name):
        self.calls.append(("machines.remove", name))
        self.machines = [m for m in self.machines if m["name"] != name]

    def apps_place(self, app, machine):
        self.calls.append(("apps.place", app, machine))
        return {"app": app, "machine": machine, "folder": "/x"}

    def apps_instances(self, group):
        return [{"id": i, **w} for i, w in self.windows.items() if w["group"] == group]

    def apps_open(self, app, group, folder, machine):
        self.calls.append(("apps.open", app, group, folder, machine))
        for i, w in self.windows.items():
            if (w["app"], w["group"], w["folder"], w["machine"]) == (app, group, folder, machine):
                return {"id": i, "app": app}
        self.n += 1
        i = f"w{self.n}"
        self.windows[i] = {"group": group, "app": app, "folder": folder, "machine": machine}
        return {"id": i, "app": app}

    def apps_close(self, group, id):
        self.calls.append(("apps.close", group, id))
        if id not in self.windows:
            raise NotFound(f"{id}: no such window")
        del self.windows[id]

    def tree_move(self, to, items, group):
        self.calls.append(("tree.move", to, list(items), group))
        return {}

    def tree_task(self, group, items):
        self.calls.append(("tree.task", group, list(items)))
        return {"task": 7}


def finished(box, job):
    """Job `job` (as answered) run to its end -> it, as `state` says it then."""
    import time
    deadline = time.time() + 20
    while time.time() < deadline:
        got = [j for j in box.state()["jobs"] if j["id"] == job["id"]][0]
        if got["state"] != "running":
            return got
        time.sleep(0.02)
    raise AssertionError(f"job {job['title']} did not end")


class ReachTest(unittest.TestCase):
    def test_each_kind_its_reach(self):
        self.assertEqual(R.reach_of("ssh", {"host": "example.com", "user": "me"}),
                         ["ssh", "-o", "BatchMode=yes", "me@example.com", "python3"])
        self.assertEqual(R.reach_of("ssh", {"host": "box", "key": "/k/id", "port": "2222"}),
                         ["ssh", "-i", "/k/id", "-p", "2222", "-o", "BatchMode=yes", "box", "python3"])
        self.assertEqual(R.reach_of("gcloud", {"zone": "us-central1-f", "instance": "vm-1", "project": "p-1"}),
                         GCLOUD + ["python3"])
        self.assertEqual(R.reach_of("command", {"command": "ssh 'my box' python3 -"}), ["ssh", "my box", "python3"])
        for kind, form in (("ssh", {}), ("ssh", {"host": "a b"}), ("ssh", {"host": "h", "port": "99999"}),
                           ("ssh", {"host": "h", "user": "a;b"}), ("gcloud", {"zone": "z", "instance": "i"}),
                           ("command", {"command": "  "}), ("command", {"command": "'open"}), ("vm", {})):
            with self.assertRaises(Invalid, msg=(kind, form)):
                R.reach_of(kind, form)

    def test_a_transport_is_the_reach_but_its_python_quoted_for_a_shell_there(self):
        ssh = R.transport_of(["ssh", "-o", "BatchMode=yes", "box", "python3"], "ssh")
        self.assertEqual(ssh, R.Transport(["ssh", "-o", "BatchMode=yes", "box"], True))
        self.assertEqual(R.transport_of([]), R.Transport([], False))                     # this Mac
        self.assertEqual(R.transport_of(["python3", "-"]), R.Transport([], False))       # a Python here
        self.assertEqual(R.transport_of(["docker", "exec", "-i", "c", "python3"]),
                         R.Transport(["docker", "exec", "-i", "c"], False))             # no shell in between
        self.assertTrue(R.transport_of(GCLOUD + ["python3"]).shell)                      # (a reach not its own)
        self.assertEqual(R.there(ssh, ["sh", "-c", "mkdir -p '/a b'"]),
                         ["ssh", "-o", "BatchMode=yes", "box", "sh", "-c", "'mkdir -p '\"'\"'/a b'\"'\"''"])
        self.assertEqual(R.there(R.Transport([], False), ["sh", "-c", "x y"]), ["sh", "-c", "x y"])

    def test_a_containers_reach_is_its_hosts_and_docker_exec(self):
        here = R.Transport([], False)
        self.assertEqual(R.container_reach(here, "galaxia-c"), ["docker", "exec", "-i", "galaxia-c", "python3"])
        vm = R.transport_of(GCLOUD + ["python3"], "gcloud")
        self.assertEqual(R.container_reach(vm, "galaxia-c"),
                         GCLOUD + ["docker", "exec", "-i", "galaxia-c", "python3"])
        inside = R.container_transport(vm, "galaxia-c")
        self.assertTrue(inside.shell)
        self.assertEqual(R.there(inside, ["tar", "-x"]), GCLOUD + ["docker", "exec", "-i", "galaxia-c", "tar", "-x"])
        self.assertEqual(R.container_name("c"), "galaxia-c")

    def test_names(self):
        self.assertEqual(R.check_name(" box-1 "), "box-1")
        for bad in ("", "local", "-x", "a b", "a/b", 7):
            with self.assertRaises(Invalid):
                R.check_name(bad)
        with self.assertRaises(Invalid):
            R.check_name("vm", taken=["vm"])
        self.assertEqual(R.image_of({}), "python:3.11-slim")
        with self.assertRaises(Invalid):
            R.image_of({"image": "a b"})


class Case(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="gx-sbx-")
        self.addCleanup(shutil.rmtree, self.data, True)
        self.kept = Kept(self.data)
        self.calls = FakeCalls()

    def box(self, answer):
        self.runner = FakeRunner(answer)
        return Sandboxes(self.calls, self.runner, self.kept, wait=lambda s: None)


def docker(labels=None, run_code=0, inspect_code=0, probe=None):
    """Docker and Python played: `docker run` starts (`run_code`), `docker inspect` says the label `labels[name]`, a
    Python run says `probe`."""
    labels = labels if labels is not None else {}

    def answer(argv, data):
        if "run" in argv and "docker" in argv:
            said = b"" if run_code == 0 else b"Conflict. The container name is in use"
            return (run_code, b"0123456789abcdef\n", said)
        if "inspect" in argv:
            name = argv[-1]
            if inspect_code:
                return (1, b"", b"Error: No such object: " + name.encode())
            return (0, (labels.get(name, "") + "\n").encode(), b"")
        if argv[-1] == "-" and b"supervisor.pid" in data:
            return (0, b'{"removed": true}\n', b"")
        if argv[-1] == "-":
            return probe or probe_said()
        return (0, b"", b"")
    return answer


class ContainerTest(Case):
    def test_a_container_started_tested_added_then_removed_with_it(self):
        box = self.box(docker(labels={"galaxia-c1": "c1"}))
        job = finished(box, box.add({"name": "c1", "kind": "container", "home": "~/.galaxia-sbx"}))
        self.assertEqual(job["state"], "done", job)
        started = self.runner.ran[0]
        self.assertEqual(started, ["docker", "run", "-d", "--name", "galaxia-c1", "--label", f"{LABEL}=c1",
                                   "python:3.11-slim", "sleep", "infinity"])
        self.assertEqual(self.runner.ran[1], ["docker", "exec", "-i", "galaxia-c1", "python3", "-"])
        self.assertEqual(self.calls.calls[0],
                         ("machines.add", "c1", ["docker", "exec", "-i", "galaxia-c1", "python3"], "~/.galaxia-sbx"))
        kept = self.kept.read()["machines"]["c1"]
        self.assertEqual(kept["container"]["name"], "galaxia-c1")
        self.assertEqual(kept["container"]["host"], "local")
        self.assertEqual((kept["hostname"], kept["python"], kept["made_home"]), ("box", "3.11.2", True))
        shown = [m for m in box.state()["machines"] if m["name"] == "c1"][0]
        self.assertTrue(shown["added_here"])
        self.assertEqual(shown["kind"], "container")
        self.assertEqual([s["text"] for s in job["steps"]],
                         ["Starting a container from python:3.11-slim", "Checking Python there",
                          "Adding it to Galaxia", "Connecting"])

        self.runner.ran.clear()
        job = finished(box, box.remove("c1"))
        self.assertEqual(job["state"], "done", job)
        self.assertIn(("machines.remove", "c1"), self.calls.calls)
        self.assertEqual(self.runner.ran, [
            ["docker", "inspect", "-f", '{{index .Config.Labels "galaxia.sandboxes"}}', "galaxia-c1"],
            ["docker", "rm", "-f", "galaxia-c1"]])
        self.assertNotIn("c1", self.kept.read()["machines"])

    def test_on_a_vm_through_its_transport_a_folder_copied_in(self):
        folder = tempfile.mkdtemp(prefix="gx-sbx-src-")
        self.addCleanup(shutil.rmtree, folder, True)
        with open(os.path.join(folder, "hello.txt"), "w") as fh:
            fh.write("hi\n")
        self.calls.machines.append({"name": "vm", "reach": GCLOUD + ["python3"], "home": "~/.galaxia-node",
                                    "state": "reachable", "since": None, "why": None, "there": "/home/u/.galaxia-node"})
        box = self.box(docker(labels={"galaxia-c2": "c2"}))
        job = finished(box, box.add({"name": "c2", "kind": "container", "host": "vm", "folder": folder}))
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(self.runner.ran[0][:len(GCLOUD) + 3], GCLOUD + ["docker", "run", "-d"])
        dest = "/root/" + os.path.basename(folder)
        copy = [a for a in self.runner.ran if "tar" in " ".join(a)][0]
        self.assertEqual(copy, GCLOUD + ["docker", "exec", "-i", "galaxia-c2", "sh", "-c",
                                         f"'mkdir -p '\"'\"'{dest}'\"'\"' && tar -x -C '\"'\"'{dest}'\"'\"''"])
        with tarfile.open(fileobj=io.BytesIO(self.runner.fed[tuple(copy)])) as tar:
            self.assertEqual(tar.getnames(), ["hello.txt"])
        self.assertEqual(self.calls.calls[0][2], GCLOUD + ["docker", "exec", "-i", "galaxia-c2", "python3"])
        kept = self.kept.read()["machines"]["c2"]
        self.assertEqual((kept["copied"]["to"], kept["copied"]["files"], kept["copied"]["how"]), (dest, 1, "folder"))
        self.assertEqual(kept["container"]["transport"], {"words": GCLOUD, "shell": True})
        self.assertIn(f"1 files (3 bytes) to {dest}", [s["said"] for s in job["steps"]])

        # the host taken off the list: its container still removed through the transport kept
        self.calls.machines = [m for m in self.calls.machines if m["name"] != "vm"]
        self.runner.ran.clear()
        job = finished(box, box.remove("c2"))
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(self.runner.ran[-1], GCLOUD + ["docker", "rm", "-f", "galaxia-c2"])

    def test_a_failed_add_deletes_the_container_it_started_and_keeps_nothing(self):
        box = self.box(docker(labels={"galaxia-c3": "c3"}, probe=probe_said(version=(3, 8, 10))))
        job = finished(box, box.add({"name": "c3", "kind": "container"}))
        self.assertEqual(job["state"], "failed")
        self.assertIn("Python there is 3.8.10", job["error"])
        self.assertEqual(self.runner.ran[-1], ["docker", "rm", "-f", "galaxia-c3"])
        self.assertEqual(self.kept.read()["machines"], {})
        self.assertEqual(self.calls.calls, [])                       # never added

    def test_a_container_it_could_not_start_is_not_its_to_delete(self):
        box = self.box(docker(run_code=125))                         # (the name taken by a container of another's)
        job = finished(box, box.add({"name": "c4", "kind": "container"}))
        self.assertEqual(job["state"], "failed")
        self.assertIn("Docker could not start it", job["error"])
        self.assertEqual(self.runner.named("rm"), [])
        self.assertEqual(self.runner.named("inspect"), [])
        self.assertEqual(self.kept.read()["machines"], {})


class NeverTheirsTest(Case):
    def test_a_machine_it_did_not_add_is_not_removed(self):
        self.calls.machines.append({"name": "theirs", "reach": ["ssh", "x", "python3"], "home": "~/.galaxia-node",
                                    "state": "reachable", "since": None, "why": None, "there": None})
        box = self.box(docker())
        with self.assertRaises(Refused):
            box.remove("theirs")
        self.assertEqual(self.calls.calls, [])
        self.assertFalse([m for m in box.state()["machines"] if m["name"] == "theirs"][0]["added_here"])

    def test_a_container_without_its_label_is_left(self):
        box = self.box(docker(labels={"galaxia-c5": "c5"}))
        finished(box, box.add({"name": "c5", "kind": "container"}))
        box.runner.answer = docker(labels={"galaxia-c5": "someone-else"})
        self.runner.ran.clear()
        job = finished(box, box.remove("c5"))
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(self.runner.named("rm"), [])
        self.assertIn("galaxia-c5 is not the one Sandboxes started, so it was left", [s["said"] for s in job["steps"]])

    def test_a_container_gone_already_is_fine(self):
        box = self.box(docker(labels={"galaxia-c6": "c6"}))
        finished(box, box.add({"name": "c6", "kind": "container"}))
        box.runner.answer = docker(inspect_code=1)
        job = finished(box, box.remove("c6"))
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(self.runner.named("rm"), [])

    def test_galaxias_folder_there_deleted_only_where_adding_made_it(self):
        for existed, deleted in ((False, True), (True, False)):
            with self.subTest(existed=existed):
                box = self.box(docker(probe=probe_said(existed=existed)))
                name = f"s{int(existed)}"
                job = finished(box, box.add({"name": name, "kind": "ssh", "host": "example.com", "user": "me"}))
                self.assertEqual(job["state"], "done", job)
                self.assertEqual(self.kept.read()["machines"][name]["made_home"], not existed)
                self.runner.ran.clear()
                job = finished(box, box.remove(name))
                self.assertEqual(job["state"], "done", job)
                stops = [a for a in self.runner.ran if a[-1] == "-"]
                self.assertEqual(len(stops), 1 if deleted else 0)
                if deleted:
                    self.assertEqual(stops[0], ["ssh", "-o", "BatchMode=yes", "me@example.com", "python3", "-"])
                self.assertEqual(self.runner.named("docker"), [])

    def test_the_stop_program_deletes_the_folder_named(self):
        folder = tempfile.mkdtemp(prefix="gx-sbx-home-")
        os.makedirs(os.path.join(folder, "run"))
        with open(os.path.join(folder, "run", "supervisor.pid"), "w") as fh:
            json.dump({"pid": 2 ** 22 + 7}, fh)                    # (no such process: passed over)
        got = subprocess.run([sys.executable, "-"], input=STOP_GALAXIA.format(home=folder).encode(),
                             capture_output=True, timeout=30)
        self.assertEqual(json.loads(got.stdout), {"removed": True})
        self.assertFalse(os.path.exists(folder))


class RunHereTest(Case):
    def setUp(self):
        super().setUp()
        self.calls.machines.append({"name": "c1", "reach": ["docker", "exec", "-i", "galaxia-c1", "python3"],
                                    "home": "~/.galaxia-node", "state": "reachable", "since": None, "why": None,
                                    "there": "/root/.galaxia-node"})
        self.box_ = self.box(docker())

    def test_the_executor_placed_opened_and_put_in_the_task(self):
        job = finished(self.box_, self.box_.run_here({"group": "g", "task": 3, "machine": "c1", "folder": "/root/p/"}))
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(self.runner.ran, [["docker", "exec", "-i", "galaxia-c1", "mkdir", "-p", "/root/p"]])
        self.assertEqual(self.calls.calls, [("apps.place", "executor", "c1"),
                                            ("apps.open", "executor", "g", "/root/p", "c1"),
                                            ("tree.move", "task:3", ["app:w1"], "g")])
        self.assertEqual(self.kept.read()["windows"]["w1"]["machine"], "c1")
        self.assertEqual(job["result"]["instance"], "w1")

    def test_the_executor_it_had_closed_once_the_new_one_is_in(self):
        self.calls.windows["old"] = {"group": "g", "app": "executor", "folder": "/x", "machine": None}
        job = finished(self.box_, self.box_.run_here({"group": "g", "task": 3, "machine": "c1", "folder": "/root/p",
                                                      "replace": "old"}))
        self.assertEqual(job["state"], "done", job)
        moved = self.calls.calls.index(("tree.move", "task:3", ["app:w1"], "g"))
        self.assertEqual(self.calls.calls[moved + 1], ("apps.close", "g", "old"))
        self.assertNotIn("old", self.calls.windows)

    def test_an_actor_on_its_own_made_a_task_with_it(self):
        job = finished(self.box_, self.box_.run_here({"group": "g", "actor": "ch-1", "machine": "c1",
                                                      "folder": "/root"}))
        self.assertEqual(job["state"], "done", job)
        self.assertIn(("tree.task", "g", ["ch-1", "app:w1"]), self.calls.calls)
        self.assertEqual(job["result"]["task"], 7)

    def test_a_window_open_already_is_not_counted_its_own(self):
        self.calls.windows["w9"] = {"group": "g", "app": "executor", "folder": "/root", "machine": "c1"}
        finished(self.box_, self.box_.run_here({"group": "g", "task": 1, "machine": "c1", "folder": "/root"}))
        self.assertEqual(self.kept.read()["windows"], {})

    def test_removing_the_machine_closes_the_windows_it_opened_there(self):
        self.kept.change(lambda d: d["machines"].__setitem__("c1", {"kind": "container", "reach": [],
                                                                    "container": {"name": "galaxia-c1",
                                                                                  "transport": {}}}))
        finished(self.box_, self.box_.run_here({"group": "g", "task": 3, "machine": "c1", "folder": "/root"}))
        job = finished(self.box_, self.box_.remove("c1"))
        self.assertIn(("apps.close", "g", "w1"), self.calls.calls)
        self.assertEqual(self.kept.read()["windows"], {})
        self.assertEqual(job["steps"][0]["text"], "Closing its 1 executor window")

    def test_on_this_mac_no_placing_and_its_folder_must_be_there(self):
        here = tempfile.mkdtemp(prefix="gx-sbx-here-")
        self.addCleanup(shutil.rmtree, here, True)
        job = finished(self.box_, self.box_.run_here({"group": "g", "task": 2, "machine": "local", "folder": here}))
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(self.calls.calls[0], ("apps.open", "executor", "g", here, None))
        self.assertEqual(self.runner.ran, [])
        with self.assertRaises(Invalid):
            self.box_.run_here({"group": "g", "task": 2, "machine": "local", "folder": here + "/none"})

    def test_what_is_refused_before_any_job(self):
        for form in ({"task": 1, "machine": "c1", "folder": "/r"}, {"group": "g", "machine": "c1", "folder": "/r"},
                     {"group": "g", "task": 1, "machine": "c1", "folder": "r"},
                     {"group": "g", "task": 1, "machine": "nope", "folder": "/r"}):
            with self.assertRaises(Invalid, msg=form):
                self.box_.run_here(form)
        self.calls.machines[-1]["state"] = "unreachable"
        with self.assertRaises(Invalid):
            self.box_.run_here({"group": "g", "task": 1, "machine": "c1", "folder": "/r"})
        self.assertEqual(self.box_.state()["jobs"], [])

    def test_one_job_a_machine_at_a_time(self):
        import threading
        gate = threading.Event()
        self.runner.answer = lambda argv, data: (gate.wait(5), (0, b"", b""))[1]
        first = self.box_.run_here({"group": "g", "task": 1, "machine": "c1", "folder": "/r"})
        with self.assertRaises(Refused):
            self.box_.run_here({"group": "g", "task": 2, "machine": "c1", "folder": "/r"})
        gate.set()
        finished(self.box_, first)


class FolderThereTest(Case):
    """A folder of this Mac copied onto a server or VM where something is there already at the copy's place: the user
    asked first -- into it, another folder (asked again where that is there too), or no copy."""

    def setUp(self):
        super().setUp()
        self.src = tempfile.mkdtemp(prefix="gx-sbx-src-")
        self.addCleanup(shutil.rmtree, self.src, True)
        with open(os.path.join(self.src, "hello.txt"), "w") as fh:
            fh.write("hi\n")
        self.dest = "/home/u/" + os.path.basename(self.src)
        self.there = {self.dest, "/home/u/also"}                 # what is there on the VM

        def answer(argv, data):
            if argv[-1] == "-":
                return probe_said(hostname="vm", home_dir="/home/u")
            if any("if [ -e" in a for a in argv):              # (whether a path is there: its last word, quoted)
                return (0, b"there\n" if shlex.split(argv[-1])[0] in self.there else b"", b"")
            return (0, b"", b"")
        self.box_ = self.box(answer)

    def add(self):
        return self.box_.add({"name": "vm", "kind": "gcloud", "zone": "us-central1-f", "instance": "vm-1",
                              "project": "p-1", "folder": self.src})

    def asked(self, job):
        """What job `job` asks, once it does."""
        import time
        deadline = time.time() + 20
        while time.time() < deadline:
            got = [j for j in self.box_.state()["jobs"] if j["id"] == job["id"]][0]
            if got["asking"]:
                return got["asking"]
            self.assertEqual(got["state"], "running", got)
            time.sleep(0.02)
        raise AssertionError("it asked nothing")

    def copies(self):
        return [shlex.split(a[-1])[0] for a in self.runner.ran if "tar -x" in a[-1]]

    def test_asked_first_another_folder_there_too_asked_again(self):
        job = self.add()
        asking = self.asked(job)
        self.assertEqual((asking["kind"], asking["folder"], asking["machine"], asking["from"]),
                         ("folder_there", self.dest, "vm", self.src))
        self.assertEqual(self.copies(), [])                           # nothing copied while it asks
        with self.assertRaises(Invalid):
            self.box_.answer({"job": job["id"], "choice": "other", "folder": "relative/x"})
        with self.assertRaises(Invalid):
            self.box_.answer({"job": job["id"], "choice": "merge"})
        self.box_.answer({"job": job["id"], "choice": "other", "folder": "/home/u/also"})
        while self.asked(job)["folder"] != "/home/u/also":            # (there too: asked again)
            pass
        self.box_.answer({"job": job["id"], "choice": "other", "folder": "/home/u/fresh/"})
        done = finished(self.box_, job)
        self.assertEqual(done["state"], "done", done)
        self.assertEqual([s["said"] for s in done["steps"] if s["text"].startswith("Asking")],
                         ["to /home/u/also", "to /home/u/fresh"])
        self.assertEqual(self.copies(), ["mkdir -p '/home/u/fresh' && tar -x -C '/home/u/fresh'"])
        self.assertEqual(self.kept.read()["machines"]["vm"]["copied"]["to"], "/home/u/fresh")
        self.assertIsNone(done["asking"])
        with self.assertRaises(NotFound):                             # (it asks nothing now)
            self.box_.answer({"job": job["id"], "choice": "into"})

    def test_into_it_or_no_copy_as_answered(self):
        job = self.add()
        self.asked(job)
        self.box_.answer({"job": job["id"], "choice": "into"})
        self.assertEqual(finished(self.box_, job)["state"], "done")
        self.assertEqual(self.copies(), [f"mkdir -p '{self.dest}' && tar -x -C '{self.dest}'"])
        self.assertEqual(finished(self.box_, self.box_.remove("vm"))["state"], "done")
        self.runner.ran.clear()
        job = self.add()
        self.asked(job)
        self.box_.answer({"job": job["id"], "choice": "skip"})
        done = finished(self.box_, job)
        self.assertEqual(done["state"], "done", done)
        self.assertEqual(self.copies(), [])
        self.assertNotIn("copied", self.kept.read()["machines"]["vm"])
        self.assertIn(("machines.add", "vm", GCLOUD + ["python3"], "~/.galaxia-node"), self.calls.calls)

    def test_a_folder_not_there_copied_unasked(self):
        self.there.clear()
        job = finished(self.box_, self.add())
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(self.copies(), [f"mkdir -p '{self.dest}' && tar -x -C '{self.dest}'"])
        self.assertFalse([s for s in job["steps"] if s["text"].startswith("Asking")])


class CopyingTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="gx-sbx-copy-")
        self.addCleanup(shutil.rmtree, self.folder, True)

    def write(self, rel, text="x"):
        path = os.path.join(self.folder, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)

    def test_a_git_repository_its_files_but_the_ignored_and_dot_git(self):
        self.write("a.py")
        self.write("sub/b.txt")
        self.write(".gitignore", "build/\n*.log\n")
        self.write("build/out.bin")
        self.write("debug.log")
        subprocess.run(["git", "init", "-q", self.folder], check=True)
        subprocess.run(["git", "-C", self.folder, "add", "a.py", ".gitignore"], check=True)
        self.write("new.md")                                       # not tracked, not ignored: copied too
        how, paths = copying.files_of(self.folder)
        self.assertEqual((how, paths), ("git", [".gitignore", "a.py", "new.md", "sub/b.txt"]))

    def test_another_folder_all_of_it(self):
        self.write("a.py")
        self.write("build/out.bin")
        os.symlink("a.py", os.path.join(self.folder, "link.py"))
        self.assertEqual(copying.files_of(self.folder), ("folder", ["a.py", "build/out.bin", "link.py"]))

    def test_copied_through_a_real_tar(self):
        self.write("a.py", "print(1)\n")
        self.write("sub/b.txt", "b\n")
        os.symlink("a.py", os.path.join(self.folder, "link.py"))
        dest = tempfile.mkdtemp(prefix="gx-sbx-dest-")
        self.addCleanup(shutil.rmtree, dest, True)
        got = copying.copy_in(run.Runner(), R.Transport([], False), self.folder, os.path.join(dest, "in"))
        self.assertEqual((got["how"], got["files"], got["bytes"]), ("folder", 3, 11))
        with open(os.path.join(dest, "in", "sub", "b.txt")) as fh:
            self.assertEqual(fh.read(), "b\n")
        self.assertEqual(os.readlink(os.path.join(dest, "in", "link.py")), "a.py")
        with self.assertRaises(Invalid):
            copying.copy_in(run.Runner(), R.Transport([], False), self.folder, "relative/dest")


class ProbeTest(unittest.TestCase):
    def test_python_here_tested_for_real(self):
        got = run.probe(run.Runner(), [sys.executable], "~/.galaxia-sbx-none")
        self.assertEqual(got["python"], ".".join(map(str, sys.version_info[:3])))
        self.assertEqual(got["home_dir"], os.path.expanduser("~"))
        self.assertFalse(got["existed"])

    def test_what_could_not_run_said(self):
        with self.assertRaises(Invalid) as e:
            run.probe(run.Runner(), [sys.executable, "-c", "import sys; sys.exit('no python here')"], "~/x")
        self.assertIn("no python here", str(e.exception))
        with self.assertRaises(Invalid) as e:
            run.Runner().run(["no-such-command-here"])
        self.assertIn("is not on this Mac", str(e.exception))


class BackendTest(unittest.TestCase):
    def setUp(self):
        self.calls = FakeCalls()
        self.runner = FakeRunner(docker(labels={"galaxia-c1": "c1"}))
        self.fake = FakeGalaxia(lambda g: backend.setup(g, calls=self.calls, runner=self.runner), manifest=manifest())
        self.addCleanup(self.fake.close)
        self.inst = self.fake.open(gatherer="")

    def json(self, method, path, body=None):
        got = self.fake.request(self.inst, method, path, body=body if body is not None else b"")
        return got.status, json.loads(got.body or b"null")

    def test_its_requests(self):
        status, state = self.json("GET", "state")
        self.assertEqual((status, [m["name"] for m in state["machines"]], state["jobs"]), (200, ["local"], []))
        status, job = self.json("POST", "add", {"name": "c1", "kind": "container"})
        self.assertEqual((status, job["what"], job["machine"]), (200, "add", "c1"))
        status, err = self.json("POST", "add", {"name": "local", "kind": "ssh", "host": "h"})
        self.assertEqual(status, 400)
        status, err = self.json("POST", "remove", {"name": "theirs"})
        self.assertEqual(status, 403)
        self.assertIn("Sandboxes did not add theirs", err["message"])

    def test_the_task_menus_command_answers_the_link_to_that_task(self):
        got = self.fake.command("run_on_machine", {"point": "task", "group": "my group", "task": "t3", "actors": []})
        self.assertEqual(got, {"link": "ag://sandboxes/task/my%20group/t3"})
        self.assertEqual(task_link("g", "t1"), "ag://sandboxes/task/g/t1")

    def test_its_manifest(self):
        m = manifest()
        self.assertEqual(m.slot, "overlay")
        d = m.to_dict()
        self.assertEqual(d["menus"], [{"command": "run_on_machine", "on": "task", "when": "actors > 0"}])
        self.assertEqual([link["form"] for link in d["links"]], ["machines", "task/<group>/<task>"])
        caps = d["capabilities"]
        self.assertEqual({k for k, v in caps.items() if v}, {"machines", "home", "organize", "manage_apps"})


if __name__ == "__main__":
    unittest.main()
