"""agents/: what apps ask of agents -- an agent's pane (the `chat` capability: its detail, transcript, history, events,
terminal, a message sent, a question answered, Esc, a name, close, discard), starts (an actor, a coordinator),
settings (`config`), the harnesses (application_layer/server/apps/pane.py, agent_pane.py, apps/organize.py's start and
coordinator, apps/config.py, api/sessions.py's /api/sessions and /api/discard).

Rules held: a new actor made (agents.create, POST /api/sessions) -- its session; refused for a group name not one; an
actor's state, detail, transcript, history, an event in parts, read for any agent of the home; a message to an agent
started here queued or typed; Esc refused with no terminal of the platform's; a name given, its harness's store
said; one never started discarded, one not started here refused; ag's settings read; the harnesses offered."""


def scenario_an_actor_made(s):
    """agents.create and POST /api/sessions: each a session; a group name not one refused."""
    s.page("agents.create", {"group": "g", "cwd": s.work, "harness": "codex"})
    s.http("POST", "/api/sessions", {"gatherer": "g", "cwd": s.work, "harness": "claude"})
    s.http("POST", "/api/sessions", {"gatherer": "a b", "cwd": s.work}, label="not a group name")
    s.page("agents.harnesses", {})


def scenario_an_agent_s_reads(s):
    """c1's state and detail; c2's transcript, history and an event in parts; a read's context; none of nobody."""
    s.page("agents.state", {"channel": "c1"})
    detail = s.page("agents.detail", {"channel": "c1", "group": "g"})
    s.page("agents.transcript", {"channel": "c2", "group": "g", "after": 2})
    s.page("agents.history", {"channel": "c2", "group": "g", "first": 1, "last": 4})
    s.page("agents.event_parts", {"row": 2, "group": "g"})
    reads = [r for r in ((detail.get("value") or {}).get("reads") or []) if isinstance(r, dict) and r.get("read_id")]
    if reads:
        s.page("agents.context", {"read": reads[0]["read_id"], "group": "g"})
    s.page("agents.image", {"row": 1, "call": "nope", "group": "g"}, label="no image")
    s.page("agents.state", {"channel": "nobody"}, label="nobody")


def scenario_a_message_esc_and_a_question(s):
    """A message to an agent started here (the stub); Esc and an answer to one not started here: refused."""
    made = s.page("agents.create", {"group": "g", "cwd": s.work, "harness": "claude"})
    sid = (made.get("value") or {}).get("session_id")
    s.page("agents.send", {"channel": sid, "text": "hello", "cid": "send-1"})
    s.page("agents.interrupt", {"channel": "c1"}, label="Esc, not started here")
    s.page("agents.answer", {"channel": "c1", "call": "toolu_x", "choice": {}}, label="an answer, nothing asked")
    s.page("agents.send", {"channel": "nobody", "text": "hi"}, label="to nobody")


def scenario_named_closed_discarded(s):
    """A name given (and taken back); one never started discarded; one not started here refused."""
    s.page("agents.rename", {"channel": "c2", "group": "g", "name": " Parser\n fixes "})
    s.page("agents.rename", {"channel": "c2", "group": "g", "name": ""})
    made = s.page("agents.create", {"group": "g", "cwd": s.work})
    sid = (made.get("value") or {}).get("session_id")
    s.page("agents.discard", {"channel": sid})
    s.page("agents.discard", {"channel": "c1"}, label="not started here")
    s.http("POST", "/api/discard", {"session_id": "nope"}, label="the route, none such")


def scenario_settings(s):
    """config.read, config.defaults; a save of a stale version refused."""
    got = s.page("config.read", {})
    s.page("config.defaults", {"version": (got.get("value") or {}).get("version")})
    s.page("config.save", {"text": "", "version": "stale"}, label="a stale version")
    s.saw("read again the same", s.norm.value(s.system().call("config.read", {})) == s.norm.value(got))
