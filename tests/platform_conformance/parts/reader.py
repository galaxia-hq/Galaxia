"""reader/: what the reader keeps -- actors saved, looked at (seen), groups hidden or shown, each actor's avatar
(application_layer/server/saved.py, seen.py, hiding.py, avatars.py; apps/organize.py's save/hide; api/home.py's
/api/saved and /api/seen).

Rules held: an actor saved, and no longer -- every saved one answered; a refusal (no channel, no group) 400; actors
looked at, each its newest `last` kept, a malformed list refused 400; a folder kept hidden, shown, as it is again; a bad choice refused; each actor given an avatar once, kept, the line it says with it; the home carrying each
choice."""


def scenario_saved(s):
    """POST /api/saved (and agents.save): saved, again, no longer; refusals."""
    s.http("POST", "/api/saved", {"gatherer": "g", "channel": "c1", "saved": True})
    s.http("POST", "/api/saved", {"gatherer": "g", "channel": "c2", "saved": True})
    s.page("agents.save", {"group": "g", "channel": "c1", "saved": False})
    s.http("POST", "/api/saved", {"gatherer": "g", "channel": "", "saved": True}, label="no channel")
    s.http("POST", "/api/saved", {"gatherer": "", "channel": "c", "saved": True}, label="no group")
    s.saw("the home's saved", s.d.get("/api/home").get("saved"))


def scenario_seen(s):
    """POST /api/seen: each actor's newest `last` kept; malformed lists refused."""
    s.http("POST", "/api/seen", {"seen": [["g", "c1", 100.5], ["g", "c2", 200]]})
    s.http("POST", "/api/seen", {"seen": [["g", "c1", 50], ["g", "c2", 250], ["h", "c1", 10]]})
    for bad in ([["g", "c1"]], [["g", 5, 1]], "x", [["g", "c1", "x"]]):
        s.http("POST", "/api/seen", {"seen": bad}, label=f"refused {bad!r}")
    s.saw("the home's seen", s.d.get("/api/home").get("seen"))


def scenario_hidden(s):
    """tree.hide: a folder hidden, shown, as it is; a bad choice, no node, a group (no place in the list): refused."""
    made = s.page("tree.make", {"name": "Quiet"})
    quiet = (made.get("value") or {}).get("made") or "folder:1"
    s.page("tree.hide", {"node": quiet, "choice": "hidden"})
    s.page("tree.hide", {"node": "all", "choice": "shown"})
    s.page("tree.hide", {"node": quiet, "choice": ""})
    s.page("tree.hide", {"node": quiet, "choice": "gone"}, label="a bad choice")
    s.page("tree.hide", {"node": "group:g", "choice": "hidden"}, label="a group")
    s.page("tree.hide", {"node": "", "choice": "hidden"}, label="no node")
    s.saw("the home's hidden marks", [n for n in s.d.get("/api/home").get("nodes") or [] if n.get("hidden")])


def scenario_avatars(s):
    """Each actor's avatar and what it says, kept: the same read twice; a new actor given one."""
    def avatars():
        home = s.d.get("/api/home")
        return {a["channel"]: [bool(a.get("avatar")), bool(a.get("hello"))] for g in home["gatherers"]
                for a in g["agents"]}
    first = avatars()
    s.saw("each has one", first)
    s.saw("kept", avatars() == first and {a: x for a, x in _names(s).items()} == _names(s))
    _, made = s.http("POST", "/api/sessions", {"gatherer": "g", "cwd": s.work, "harness": "claude"})
    s.saw("a new one's", bool(avatars().get((made or {}).get("session_id"), [False])[0]))


def _names(s) -> dict:
    home = s.d.get("/api/home")
    return {a["channel"]: a.get("avatar") for g in home["gatherers"] for a in g["agents"]}
