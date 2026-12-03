"""apps/: running apps -- each found, its backend a process over the apps' protocol, its events checked, stamped,
written, read, followed; notifications; schedules; settings; contributions; the control routes the harness uses
(application_layer/server/app_host.py, app_backend.py, app_events.py, app_notices.py, app_schedules.py,
app_settings.py, contributions.py, apps/process.py, apps/calls.py, api/apps.py, api/test_control.py; the test apps'
backends in tests/apps and tests/platform_apps).

Rules held: the apps found listed with their manifests, origins and instances; a tool called by the user and by an
agent (its result as MCP's); its backend's route answered; its events read as the app may read them, after a row, of
its types; a panel's subscription given a new event; its settings set, checked, kept; a notification sent and
settled; its schedules' state; its backend a process of its own; data.folder and instances.list as a panel asks them;
the contributions the apps found make."""


def scenario_the_apps_found(s):
    """GET /api/apps; ?gatherer=g with an instance open."""
    s.http("GET", "/api/apps")
    s.d.open("notepad", "g", s.work)
    s.http("GET", "/api/apps?gatherer=g")


def scenario_a_tool_and_its_events(s):
    """Notepad's tool `add` by the user, and by agent c1 once attached; its route; its events, after a row."""
    inst = s.d.open("notepad", "g", s.work)
    s.saw("by the user", s.d.tool("notepad", inst, "add", {"text": "milk"}, caller=None))
    s.saw("by c1, not attached", s.d.tool("notepad", inst, "add", {"text": "eggs"}, caller="c1"))
    s.saw("attached", s.d.in_task(inst, "c1"))
    s.saw("by c1", s.d.tool("notepad", inst, "add", {"text": "eggs"}, caller="c1"))
    s.saw("a tool not there", s.d.tool("notepad", inst, "nope", {}, caller=None))
    s.saw("its route", s.d.app_get("notepad", inst, "count"))
    events = s.d.events("notepad", inst, ["notepad.added"])
    s.saw("its events", events)
    s.saw("after the first", s.d.events("notepad", inst, ["notepad.added"], after=events[0]["row_id"] if events else 0))


def scenario_a_panel_follows_its_events(s):
    """events.subscribe on Notepad's panel: an event its tool writes comes as an item."""
    inst = s.d.open("notepad", "g", s.work)
    p = s.panel("notepad", inst)
    got = s.panel_call(p, "events.subscribe", {"types": ["notepad.added"]}, label="subscribed")
    s.d.tool("notepad", inst, "add", {"text": "tea"}, caller=None)
    if "stream" in got:
        s.saw("its item", p.item(got["stream"]))
    s.panel_call(p, "data.folder", {})
    s.panel_call(p, "instances.list", {})
    s.panel_call(p, "settings.get", {})


def scenario_settings_notices_schedules_backend(s):
    """Its settings set (and refused); a notification sent and settled; its schedules' state; its backend's process."""
    status, got, _ = s.d.ask("POST", "/api/apps/settings", {"app": "notepad", "settings": {"remind_after": "10"}})
    s.saw("settings set", [status, got])
    status, got, _ = s.d.ask("POST", "/api/apps/settings", {"app": "notepad", "settings": {"nope": 1}})
    s.saw("settings refused", [status, got])
    inst = s.d.open("notepad", "g", s.work)
    s.http("POST", "/api/apps/notify", {"app": "notepad", "gatherer": "g", "instance": inst.id, "title": "Reminder",
                                        "body": "milk", "key": "k1"})
    s.http("POST", "/api/apps/notices/settle", {"app": "notepad", "gatherer": "g", "instance": inst.id,
                                                "which": "k1", "by": "user"})
    sched = s.d.schedules(["g"])
    s.saw("its schedules", sched.state)
    s.saw("its backend a process", bool(s.d.backend_pid("notepad")))


def scenario_contributions(s):
    """What the apps found contribute (Beacon's commands, badge, status item), as the page follows it."""
    s.d.open("beacon", "g", s.work)
    s.stream("contributions.watch", {}, items=1)
