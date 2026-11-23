"""The application's side, as coordination asks it (agent_layer/api/application.py): each side -- the agent layer
alone's, the dashboard's own (ag_dashboard/application_side.py), a fake one -- answers each call of the interface."""

import inspect
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ag_dashboard import application_side  # noqa: E402
from agent_layer.api import Refused, roles  # noqa: E402
from agent_layer.api.application import AppAgent, Application, AppInstance, GroupMade, NoApplication  # noqa: E402


class FakeApplication:
    """An application's side kept in memory: what coordination reads of it, set by the test; what it is asked and told,
    kept. `started`: the sessions an app's new agent is made in."""

    def __init__(self, started=None):
        self.started = started
        self.titles, self.saved_marks, self.task_records = {}, {}, {}
        self.app_list, self.instances, self.running_apps = {}, {}, False
        self.told, self.asked, self.refusal = [], [], None

    def group_titles(self):
        return dict(self.titles)

    def give_title(self, group, title):
        self.titles[group] = title

    def saved(self, group):
        return dict(self.saved_marks.get(group, {}))

    def save(self, group, agent):
        self.saved_marks.setdefault(group, {}).setdefault(agent, "now")

    def unsave(self, group, agent):
        self.saved_marks.get(group, {}).pop(agent, None)

    def tasks(self, group):
        return self.task_records.get(group) or {"tasks": [], "tasked": {}}

    def runs_apps(self):
        return self.running_apps

    def apps(self):
        return dict(self.app_list)

    def app_instances(self, group):
        return list(self.instances.get(group, []))

    def start_app_agent(self, app, group, cwd, harness, model, name):
        self.asked.append((app, group, cwd, harness, model, name))
        if self.refusal:
            raise Refused(self.refusal)
        row = self.started.create(group, cwd, "auto", harness, model, role=roles.role(app, "i1"))
        return AppAgent(agent=row["session_id"], instance="i1", directory=cwd)

    def groups_changed(self, change):
        self.told.append(change)
        if isinstance(change, GroupMade) and change.title != change.group:     # as an application keeps one
            self.titles[change.group] = change.title


def instance(iid, app, title="", one_per_group=False):
    return AppInstance(id=iid, app=app, title=title, directory=None, shown=f"{app.title()} '{title}' (id {iid})",
                       used_by="the agents in its task", one_per_group=one_per_group)


class InterfaceTest(unittest.TestCase):
    def test_every_side_answers_each_call_of_the_interface_as_it_takes_it(self):
        calls = {n: inspect.signature(f) for n, f in inspect.getmembers(Application, inspect.isfunction)
                 if not n.startswith("_")}
        self.assertEqual(set(calls), {"group_titles", "give_title", "saved", "save", "unsave", "tasks", "runs_apps",
                                      "apps", "app_instances", "start_app_agent", "groups_changed"})
        for side in (NoApplication, application_side.ApplicationSide, FakeApplication):
            for name, signature in calls.items():
                with self.subTest(side=side.__name__, call=name):
                    self.assertEqual(list(inspect.signature(getattr(side, name)).parameters),
                                     list(signature.parameters))

    def test_the_agent_layer_alone_has_nothing_of_an_application(self):
        alone = NoApplication()
        self.assertEqual((alone.group_titles(), alone.saved("g"), alone.tasks("g"), alone.apps(), alone.runs_apps()),
                         ({}, {}, {"tasks": [], "tasked": {}}, {}, False))
        with self.assertRaisesRegex(Refused, "no app runs here"):
            alone.start_app_agent("docwriter", "g", "/w", "claude", None, None)
        alone.groups_changed(GroupMade(group="x", title="X"))               # told: dropped


if __name__ == "__main__":
    unittest.main()
