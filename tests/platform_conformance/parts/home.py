"""home/: the home now, derived -- the agent layer's home with the parts' records folded in, one read shared by the
streams a change woke, patches by topic (application_layer/server/views/home.py, hub.py, sync/ (patch.py, topics.py,
records.py, versions.py), api/home.py's /api/home, api/stream.py's /api/stream, apps/home.py's home.read, home.watch,
apps.list, home.seen).

Rules held: /api/home and home.read the same home -- every group and its actors, each its state, session, avatar; what
the reader keeps; the harnesses; where a new actor starts; the apps' groups -- home.watch's first item the home whole,
then a change's item; /api/stream's events (`agent`, `home`) for an actor; apps.list the apps as listed; ui.all_actors
every group's actors, now first."""


def _home(s) -> dict:
    return s.d.get("/api/home")


def scenario_the_home_read(s):
    """GET /api/home, and the system tier's home.read: the same."""
    s.http("GET", "/api/home")
    got = s.page("home.read", {})
    s.saw("home.read is /api/home", s.norm.value(got.get("value")) == s.norm.value(_home(s)))


def scenario_home_watch_whole_then_a_change(s):
    """home.watch: its first item (the home whole), then a change's (a title given)."""
    page = s.system()
    got = page.call("home.watch", {})
    if "stream" not in got:                                  # (refused: why, in its place)
        s.saw("its first item's keys", got)
        return
    first = page.item(got["stream"])
    s.saw("its first item's keys", sorted(first))
    page2 = s.system()
    page2.value("groups.title", {"group": "g", "title": "Lab"})
    second = page.item(got["stream"])
    s.saw("then", {k: (sorted(v) if isinstance(v, dict) else v) for k, v in second.items()})
    page.panel.say({"cancel": got["stream"]})


def scenario_the_page_s_stream(s):
    """/api/stream?gatherer=g&channel=c1: its `agent` and `home` events; with agent=0, the home alone."""
    with s.d.stream("/api/stream?gatherer=g&channel=c1") as st:
        names = [st.next()[0], st.next()[0]]
    s.saw("its first events", names)
    with s.d.stream("/api/stream?gatherer=g&channel=c1&agent=0") as st:
        s.saw("asked for no agent", st.next()[0])


def scenario_apps_listed_and_every_actor(s):
    """apps.list; ui.all_actors' first item."""
    s.page("apps.list", {})
    s.stream("ui.all_actors", {}, items=1)
