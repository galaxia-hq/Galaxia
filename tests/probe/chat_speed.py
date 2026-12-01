"""What the user feels of Chat in the page (DESIGN.md, "The end", step 4: Chat ported to the page's `galaxia`), measured
in Chrome on one checkout's page and server: a pane's first open (the page loaded to its first actor's conversation
drawn), switching to an actor not shown on the page yet and to one shown before (a click on its row to its conversation
drawn), a sent message (Enter to the message drawn, to the server's view of the conversation having it, to the
agent's harness having it in its terminal, and to the group's log keeping it: its `chat_sent`), a question answered
(the page's agents.answer to the platform's answer, to the harness having its key, and to its `answer_given` kept) and
Esc (the key to the platform's answer); and the pane's own costs where it is Chat's panel (step 4c): a key typed in its
message box to the frame showing it, a global shortcut from there, a press in it to the page marking it focused
(focusPress) and to its frame drawing that mark (focusShown), and the memory of four panes side by side. Each measured
where the pane draws -- the page, or Chat's frame -- on a clock both share. On a black-box platform
(application_layer.testing) on a scratch home -- the test home's two actors and their conversations, and a session of
its own whose terminal's harness is a stand-in (terminal_speed_ag.py, which says when it read what) -- the checkout's
own page, built. Run by hand, not by the suite, once for each checkout to compare (GALAXIA: its folder; this one's by
default), from that checkout's folder -- `python -m application_layer.server` takes the working directory's first --
with this one's page, Chrome and Playwright:

    cd /path/to/other/checkout && GALAXIA=$PWD python /path/to/this/tests/probe/chat_speed.py before.json
    python tests/probe/chat_speed.py after.json

PROBE_AGENTS: how the platform reaches its agents -- "socket" (the default, as `galaxia` runs: the home's agent
daemon) or "in-process" (the test harness's own default, step 4a's numbers). `ag home insert`, where the checkout's
platform still runs it for its own writes, is ag's own (the stand-in's PROBE_REAL_INSERT): what it costs is in the
numbers. PROBE_SERVER: the server's command instead (a profiling wrapper, say), the harness's flags after it.

Measured 2026-11-25 (step 4a): DESIGN.md's step 4 says the numbers; 2026-11-26 (step 13b's follow-up: the agent
layer's own writes in its process), DESIGN.md's step 13b."""
import contextlib
import io
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.abspath(os.environ.get("GALAXIA") or os.path.dirname(os.path.dirname(HERE)))
OUT = os.path.abspath(sys.argv[1])
PATHS = [W, os.path.join(W, "application_layer/interface"), os.path.join(W, "application_layer/sdk")]
sys.path[:0] = PATHS
os.environ["PYTHONPATH"] = os.pathsep.join(PATHS)          # the server's, its daemon's, the stand-in's ag: this checkout's
os.environ.pop("GALAXIA_PLATFORM", None)
os.environ.pop("GALAXIA_AGENT", None)
tmp = tempfile.mkdtemp(prefix="gx-chat-")                  # (short: the daemon's socket is in the home)
os.environ["GALAXIA_HOME"] = os.path.join(tmp, "home")     # Galaxia's home, ag's in its ag/
os.environ["GALAXIA_HOME"] = os.path.join(tmp, "home")
os.environ["GALAXIA_STUB_HARNESS"] = f"{sys.executable} {os.path.join(HERE, 'terminal_speed_ag.py')}"
os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(tmp, "claude")
os.environ["PROBE_GOT"] = os.path.join(tmp, "got.jsonl")
os.environ["PROBE_REAL_INSERT"] = "1"
os.environ.setdefault("PROBE_BOX", "1")                  # "0": no message box (step 4a's stand-in)
os.environ["GALAXIA_DAEMON_STOPS_WITH_PLATFORM"] = "1"
agents = os.environ.get("PROBE_AGENTS", "socket")
server = shlex.split(os.environ.get("PROBE_SERVER", "")) or [sys.executable, "-m", "application_layer.server"]
os.environ["GALAXIA_TEST_SERVER"] = shlex.join([*server, "--agents", agents])
from application_layer.testing.home import build  # noqa: E402
from application_layer.testing import Platform  # noqa: E402

with contextlib.redirect_stderr(io.StringIO()):
    build(os.environ["GALAXIA_HOME"], "g", cwd=tmp)
work = os.path.join(tmp, "work")
os.makedirs(work)
d = Platform(live_updates=True)
try:
    sid = d.post("/api/sessions", {"gatherer": "g", "cwd": work, "harness": "claude"})["session_id"]
    d.post("/api/terminal", {"session_id": sid, "cols": 120, "rows": 40})   # its terminal open: a message typed there
    sid2 = d.post("/api/sessions", {"gatherer": "g", "cwd": work, "harness": "claude"})["session_id"]   # a fourth pane's
    home = d.get("/api/home")
    actors = [a["channel"] for g in home["gatherers"] if g["name"] == "g" for a in g["agents"]
              if a["channel"] not in (sid, sid2)]
    env = {**os.environ, "DASH": d.url, "SID": sid, "SID2": sid2, "ACTORS": ",".join(actors), "OUT": OUT, "WHICH": W,
           "AGENTS": agents, "PYTHON": sys.executable, "ASK": os.path.join(HERE, "chat_speed_ask.py")}
    r = subprocess.run(["node", os.path.join(HERE, "chat_speed.mjs")],
                       cwd=os.path.join(os.path.dirname(os.path.dirname(HERE)), "frontend/compositor"), env=env)
    sys.exit(r.returncode)
finally:
    d.close()
    shutil.rmtree(tmp, ignore_errors=True)
