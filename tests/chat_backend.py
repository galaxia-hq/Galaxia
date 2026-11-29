"""Chat's backend's view (apps/chat/backend/src/view: DESIGN.md "Step 11b: the plan", phase 2) beside chat_view.py's, of
the same database at the same moment: the backend run in Node (its driver.ts), its pages and bodies answered here from
the database by the agent layer's own reading (agent_layer/log/events.py, as AgentAPI's `events` and the system tier
answer them, through JSON), and the agent's own now made as the home makes it (`agent_now`: data.py's `_with_state` --
of the same reducer replay and look at the process chat_view's `_status` takes, so that the two views differ only where
the backend's making of them does).

    backend = Backend()
    got = backend.view(conn, channel, session, at, mode="follow")      # the backend's (driver.ts's modes)
    want = chat_view.view(conn, channel, session, at)
    differences(want, got)                                               # [] where they agree

`differences` compares them as JSON, every value's type its own (True is no 1), a number the same whether it was
written 1 or 1.0, and leaves out what each makes its own way: `version` (what tells a reader the view changed:
chat_view's the database's newest row, the backend's its cursor)."""

import json
import os
import subprocess
import sys
from typing import Any, List, Optional

from agent_layer.api.types import AgentNow, EventPage
from agent_layer.log import chat_view, data, events

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "apps", "chat", "backend")
DRIVER = os.path.join(BACKEND, "src", "view", "driver.ts")
PREVIEW = 4000                  # a page's preview, unless asked otherwise (the system tier's)
#: What each view makes its own way (module doc): left out of the comparison.
OWN = ("version", "_took")


def agent_now(conn, channel: str, session: Optional[dict], at: float, group: str = "g") -> dict:
    """The agent's own now, as AgentAPI's agent_now (data.py's `_with_state` of its record) makes it -- of the reducer
    replayed over `conn` and what is seen of its process (chat_view's `_status`'s), the session's row `session`."""
    state = chat_view.replayed(conn, channel) if data.CHANNEL in data._columns(conn, "events") else None
    process = data.process_of(conn, channel)
    a = {"channel": channel, "session": session, "harness": data._harness(conn, channel),
         "alive": process.get("alive"), "since": process.get("since")}
    data._with_state(a, state, at, lambda: conn)
    return AgentNow.from_record(group, a).to_dict()


def page(conn, channel: str, a: dict) -> dict:
    """agents.events' page (application_layer/server/apps/pane.py's `_events_page`, through AgentAPI's EventPage)."""
    preview = a.get("preview")
    got = events.page(conn, channel, after=int(a.get("after") or 0),
                      before=int(a["before"]) if a.get("before") is not None else None,
                      types=[str(t) for t in a["types"]] if a.get("types") is not None else None,
                      skip=[str(t) for t in a["skip"]] if a.get("skip") is not None else None,
                      turns=int(a["turns"]) if a.get("turns") is not None else None,
                      limit=int(a.get("limit") or events.LIMIT),
                      preview=PREVIEW if preview is None else (max(0, int(preview)) or None),
                      reads_after=int(a["reads_after"]) if a.get("reads_after") is not None else None,
                      cwd=str(a["cwd"]) if a.get("cwd") is not None else None,
                      calls=[str(x) for x in a["calls"]] if a.get("calls") is not None else None)
    return EventPage.from_dict(got).to_dict()


class Backend:
    """Chat's backend's views, made by its driver in a Node process of their own (module doc)."""

    def __init__(self):
        self.proc = subprocess.Popen(["node", "--experimental-strip-types", "--no-warnings", DRIVER], cwd=BACKEND,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.n = 0
        self.asked: List[dict] = []              # the pages and bodies the last request asked for

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _send(self, msg: dict) -> None:
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def request(self, conn, channel: str, msg: dict) -> Any:
        self.n += 1
        msg = dict(msg, id=self.n, agent=channel)
        self.asked = []
        self._send(msg)
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError(f"the backend's driver ended (exit {self.proc.poll()})")
            m = json.loads(line)
            if "ask" in m:
                self.asked.append({"call": m["call"], **(m.get("args") or {})})
                try:
                    if m["call"] == "events":
                        value = page(conn, channel, m["args"] or {})
                    else:
                        value = events.body(conn, channel, int(m["args"]["row"]), list(m["args"]["path"]))
                    self._send({"answer": m["ask"], "value": value})
                except Exception as exc:  # noqa: BLE001 - told the backend, as the platform tells an app
                    self._send({"answer": m["ask"], "error": repr(exc)})
            elif m.get("id") == msg["id"]:
                if "error" in m:
                    raise RuntimeError(f"the backend failed: {m['error']}")
                return m.get("value")

    def view(self, conn, channel: str, session: Optional[dict], at: float, mode: str = "follow",
             start: Optional[int] = None, stop: Optional[int] = None) -> dict:
        now = agent_now(conn, channel, session, at)
        return self.request(conn, channel, {"op": "view", "at": at, "now": now, "mode": mode, "from": start,
                                            "to": stop})

    def files(self, conn, channel: str, turn: Optional[int] = None, cwd: str = "") -> dict:
        """A turn's files and commands (keep.ts's `files`; None: the latest), the agent's view read on first:
        {turn, files, commands, home}."""
        return self.request(conn, channel, {"op": "files", "turn": turn, "cwd": cwd})

    def forget(self, channel: str) -> None:
        self.request(None, channel, {"op": "forget"})

    def kept(self, channel: str) -> Optional[dict]:
        return self.request(None, channel, {"op": "turns"})

    def save(self, channel: str, path: str) -> dict:
        """What the backend keeps of the agent written to `path` (as Chat's data folder holds it): {bytes, ms}."""
        return self.request(None, channel, {"op": "save", "path": path})

    def load(self, channel: str, path: str) -> dict:
        """What was kept of the agent read back from `path` (a backend started again): {loaded, ms}."""
        return self.request(None, channel, {"op": "load", "path": path})

    def memory(self) -> dict:
        return self.request(None, "", {"op": "memory"})

    def steps(self, tail: int, step: int) -> None:
        """What is kept moved on by `tail` and `step` turns (files.py's TAIL_TURNS, STEP_TURNS), as files.py's are."""
        self.request(None, "", {"op": "steps", "tail": tail, "step": step})


def _strict(a, b, path: str, out: List[str]) -> None:
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        if a is not b and not (isinstance(a, bool) and isinstance(b, bool) and a == b):
            out.append(f"{path}: {_short(a)} != {_short(b)}")
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if a != b:
            out.append(f"{path}: {a!r} != {b!r}")
    elif isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: {'missing' if k not in a else _short(a[k])} != "
                           f"{'missing' if k not in b else _short(b[k])}")
            else:
                _strict(a[k], b[k], f"{path}.{k}", out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: {len(a)} items != {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            _strict(x, y, f"{path}[{i}]", out)
    elif type(a) is not type(b) or a != b:
        out.append(f"{path}: {_short(a)} != {_short(b)}")


def _short(v) -> str:
    s = json.dumps(v, default=str)
    return s if len(s) <= 160 else s[:157] + "..."


def differences(want: dict, got: dict, own=OWN) -> List[str]:
    """Where the backend's view (`got`) differs from chat_view's (`want`): [path: want != got], [] for none -- through
    JSON, as each reaches the panel, what each makes its own way (`own`) left out."""
    a = json.loads(json.dumps({k: v for k, v in want.items() if k not in own}))
    b = json.loads(json.dumps({k: v for k, v in got.items() if k not in own}))
    out: List[str] = []
    _strict(a, b, "", out)
    return out


#: What a turn's files are compared by (files.py's `files` beside the backend's): its turn, files, commands, home.
FILES = ("turn", "files", "commands", "home")


def files_differences(want: dict, got: dict) -> List[str]:
    """Where the backend's files of a turn (`got`) differ from files.py's (`want`): `differences` of FILES alone."""
    return differences({k: want.get(k) for k in FILES}, {k: got.get(k) for k in FILES})


if __name__ == "__main__":
    print(__doc__, file=sys.stderr)
