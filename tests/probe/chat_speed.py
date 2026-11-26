"""What the user feels of Chat in the page (DESIGN.md, "The end", step 4: Chat ported to the page's `galaxia`), measured
in Chrome on one checkout's page and server: a pane's first open (the page loaded to its first actor's conversation
drawn), switching to an actor not shown on the page yet and to one shown before (a click on its row to its conversation
drawn), a sent message (Enter to the message drawn, and to the server's view of the conversation having it) and Esc
(the key to the dashboard's answer). On a black-box dashboard (application_layer.testing) on a scratch home -- the test
home's two actors and their conversations, and a session of its own whose terminal's harness is a stand-in
(terminal_speed_ag.py) -- the checkout's own page, built. Run by hand, not by the suite, once for each checkout to
compare (GALAXIA: its folder; this one's by default):

    GALAXIA=/path/to/other/checkout python tests/probe/chat_speed.py before.json
    python tests/probe/chat_speed.py after.json

Measured 2026-11-25 (step 4a): DESIGN.md's step 4 says the numbers."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.abspath(os.environ.get("GALAXIA") or os.path.dirname(os.path.dirname(HERE)))
OUT = os.path.abspath(sys.argv[1])
sys.path[:0] = [W, os.path.join(W, "application_layer/interface"), os.path.join(W, "application_layer/sdk")]
os.environ.pop("AG_DASHBOARD", None)
os.environ.pop("AG_ACTOR", None)
tmp = tempfile.mkdtemp(prefix="galaxia-chat-speed-")
os.environ["AG_HOME"] = os.path.join(tmp, "ag")
os.environ["AG_COMMAND"] = f"{sys.executable} {os.path.join(HERE, 'terminal_speed_ag.py')}"
os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(tmp, "claude")
from application_layer.testing.home import build  # noqa: E402
from application_layer.testing import Dashboard  # noqa: E402

with contextlib.redirect_stderr(io.StringIO()):
    build(os.environ["AG_HOME"], "g", cwd=tmp)
work = os.path.join(tmp, "work")
os.makedirs(work)
d = Dashboard(live_updates=True)
try:
    sid = d.post("/api/sessions", {"gatherer": "g", "cwd": work, "harness": "claude"})["session_id"]
    d.post("/api/terminal", {"session_id": sid, "cols": 120, "rows": 40})   # its terminal open: a message typed there
    sid2 = d.post("/api/sessions", {"gatherer": "g", "cwd": work, "harness": "claude"})["session_id"]   # a fourth pane's
    home = d.get("/api/home")
    actors = [a["channel"] for g in home["gatherers"] if g["name"] == "g" for a in g["agents"]
              if a["channel"] not in (sid, sid2)]
    env = {**os.environ, "DASH": d.url, "SID": sid, "SID2": sid2, "ACTORS": ",".join(actors), "OUT": OUT, "WHICH": W}
    r = subprocess.run(["node", os.path.join(HERE, "chat_speed.mjs")], cwd=os.path.join(W, "frontend/compositor"),
                       env=env)
    sys.exit(r.returncode)
finally:
    d.close()
