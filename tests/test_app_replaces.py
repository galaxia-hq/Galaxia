"""An app that takes the place of another (its manifest's `replaces`): the instances of the app gone, kept by the host's
records, taken over by the app whose backend wants each most (App.takes_over; the host's `_taken_over`) -- with their
names, their agents still attached and their actors' roles moved with them (app_agents.adopt_all), in a task or not as
the taking app's access says. On the test apps (tests/apps/): Scribe (access "task") and Shelf (access "group"), each
`replaces = ["editor"]`, as the Files app and the LaTeX Editor took over the Editor's instances when it was split."""
import os
import sys
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from galaxia_interface.manifest import ManifestError, parse  # noqa: E402
from application_layer.server import access, app_agents, app_host, own_agents, task_links, tasks, tool_gateway  # noqa: E402
from application_layer.server.app_backend import Instance  # noqa: E402
from test_platform import HomeBase  # noqa: E402
from test_platform_app_host import insert_here  # noqa: E402

APPS = os.path.join(ROOT, "tests", "apps")


class ManifestTest(unittest.TestCase):
    def test_replaces_names_another_app(self):
        base = {"name": "a", "label": "A", "version": "1", "backend": {"python": "backend:A"}}
        self.assertEqual(parse({**base, "replaces": ["b"]}).replaces, ("b",))
        for bad in (["a"], ["Not a name"], "b"):
            with self.assertRaises(ManifestError):
                parse({**base, "replaces": bad})
        with self.assertRaises(ManifestError):                  # its backend says which: it needs one
            parse({"name": "a", "label": "A", "version": "1", "replaces": ["b"]})



class Agents:
    """AgentAPI's transitional calls adopt_all makes: the sessions' rows, read, and an agent's role, set."""

    def __init__(self, rows):
        self.rows = rows

    def sessions(self):
        return [dict(r) for r in self.rows]

    def set_role(self, agent, role):
        next(r for r in self.rows if r["session_id"] == agent)["role"] = role


class TakenOverTest(HomeBase):
    """Instances of an app no longer found ("editor", as the Editor was before it was split in two): kept by the host's
    records, each taken over by the app whose manifest `replaces` it and whose backend wants it most -- Scribe one on a
    folder with a .tex at its top, Shelf any it can open -- with their names, agents and tasks as the taking app's
    access says."""

    def setUp(self):
        super().setUp()
        env = unittest.mock.patch.dict(os.environ, {app_host.PATH_ENV: APPS})     # the test apps alone
        env.start()
        self.addCleanup(env.stop)
        root = os.path.realpath(self.tmp.name)
        self.paper, self.code = os.path.join(root, "paper"), os.path.join(root, "code")
        os.makedirs(os.path.join(self.paper, "sections"))
        os.makedirs(self.code)
        for path in ("paper/main.tex", "paper/sections/one.tex", "code/notes.md", "code/app.py"):
            with open(os.path.join(root, path), "w") as fh:
                fh.write("x\n")
        old = self.new_host()
        self.editors = []
        for folder, channel in ((self.paper, "c1"), (self.code, "c2")):
            i = Instance(id=os.urandom(8).hex(), app="editor", gatherer="g", folder=folder, title="Editor")
            old._record(i, "app_opened", {"instance": i.to_dict(), "by": "user"})
            old._record(i, "app_attached", {}, channel)
            old._record(i, "app_named", {"name": f"mine {channel}"})
            self.editors.append(i)
        old.flush()

    def new_host(self):
        h = app_host.AppHost(0, write=insert_here)
        self.addCleanup(h.close)
        self.hosts.append(h)                                # closed before the home goes (HomeBase's tearDown)
        return h

    def test_one_on_a_paper_is_scribe_s_any_other_shelf_s_once(self):
        h = self.new_host()
        got = h.listed("g")
        apps = {i["id"]: (i["app"], i["name"]) for i in got["instances"]}
        paper, code = self.editors
        self.assertEqual(apps, {paper.id: ("scribe", "mine c1"), code.id: ("shelf", "mine c2")})   # its name kept
        self.assertEqual(got["attached"], {paper.id: ["c1"], code.id: ["c2"]})                 # its agent still on it
        self.assertEqual(h.instance("g", paper.id).title, "paper")                              # opened again by it
        h.flush()
        again = self.new_host()                                       # kept as theirs: not taken over a second time
        self.assertEqual({i["id"]: i["app"] for i in again.listed("g")["instances"]},
                         {paper.id: "scribe", code.id: "shelf"})
        again.flush()
        conn = self.m._conn("g")
        moved = conn.execute("SELECT count(*) FROM events e JOIN event_types t USING (event_type_id) "
                             "WHERE t.name = 'app_opened' AND e.payload_json LIKE '%\"by\": \"replaced\"%'").fetchone()[0]
        self.assertEqual(moved, 2)

    def test_its_actor_s_role_names_the_app_that_took_it(self):
        h = self.new_host()
        paper, code = self.editors
        own_agents.put("c1", "editor", paper.id)                         # the app host's records of whom each was
        own_agents.put("c2", "editor", code.id)                          # started for
        rows = [{"session_id": "c1", "gatherer": "g", "cwd": self.paper, "role": None},
                {"session_id": "c2", "gatherer": "g", "cwd": self.code, "role": None},
                {"session_id": "c3", "gatherer": "g", "cwd": self.code, "role": None}]
        app_agents.adopt_all(Agents(rows), h)
        self.assertEqual([own_agents.of(r["session_id"]) for r in rows], [("scribe", paper.id), ("shelf", code.id), None])
        self.assertEqual(h.listed("g")["attached"][paper.id], ["c1"])

    def test_taken_over_by_an_app_of_its_group_it_leaves_its_task_by_one_of_a_task_it_stays(self):
        """A group's app is in no task (task_links.py's `on_load`): one taken over by such an app (Shelf), too."""
        paper, code = self.editors
        for i, channel in zip(self.editors, ("c1", "c2")):                 # each in a task with its actor, as before
            tasks.add("g", channel, [tasks.app_item(i.id)])
        h = self.new_host()
        h.loaded_then = task_links.on_load                                # as the server has it
        with unittest.mock.patch.object(tool_gateway, "HOST", h), \
                unittest.mock.patch.object(access, "STARTED", lambda g, c: True):
            got = h.listed("g")
            taskable = [task_links.taskable("g", tasks.app_item(i.id)) for i in self.editors]
        self.assertEqual({i["id"]: i["app"] for i in got["instances"]}, {paper.id: "scribe", code.id: "shelf"})
        self.assertEqual(tasks.task_of("g", tasks.app_item(paper.id)), tasks.task_of("g", "c1"))   # Scribe: "task", kept
        self.assertIsNotNone(tasks.task_of("g", "c1"))
        self.assertIsNone(tasks.task_of("g", tasks.app_item(code.id)))     # Shelf: "group", in no task
        self.assertIsNone(tasks.task_of("g", "c2"))                        # (its actor alone: the task gone with it)
        self.assertEqual(got["attached"].get(paper.id), ["c1"])
        self.assertEqual(h.listed("g")["attached"].get(code.id, []), [])  # left its task: detached, as any would be
        self.assertEqual(taskable, [True, False])                         # nor put in one again

    def test_an_editor_on_a_folder_gone_waits_as_it_did(self):
        os.rename(self.code, self.code + ".gone")                    # Shelf can't open it: no app takes it
        h = self.new_host()
        self.assertEqual([i["app"] for i in h.listed("g")["instances"]], ["scribe"])


if __name__ == "__main__":
    unittest.main()
