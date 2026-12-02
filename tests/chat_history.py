"""Chat's backend's History view (apps/chat/backend/src/history/) of a home's database, for the tests: its outline,
search, export and model run made in Node (its driver.ts), the system tier's calls they make answered here as the
platform answers them -- application_layer/server/apps/pane.py's, of AgentAPI's LocalAgentAPI on this process's home,
through JSON -- but history.complete, whose prompt is kept (`prompts`) and answered with a job as AgentAPI's `complete`
gives it, never run.

    with History() as h:
        h.outline("g", "c1", after=0)          # {events, tasks, builds, more}, or {error}
        h.search("g", None, "deploy")          # {hits: [{row_id, snippet}], more}
        h.export("g", [[1, 3]], "md", now)     # {name, text}; `now` the time its file is named by (seconds)
        h.complete("g", rows, instruction, request, purpose)   # the job, as Chat's panel is given it
        h.prompts[-1]                          # {prompt, instruction, purpose, channel?, group}: what the model got
        h.asked                                # the system calls the last request made, in order

A request the backend refuses raises Refused(kind, message)."""

import json
import os
import subprocess
from types import SimpleNamespace
from typing import Any, List, Optional

from galaxia.agents.model.errors import AgentAPIError
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI
from application_layer.server.app_backend import AppError
from application_layer.server.apps import pane

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "apps", "chat", "backend")
DRIVER = os.path.join(BACKEND, "src", "history", "driver.ts")


class Refused(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(f"{kind}: {message}")
        self.kind, self.message = kind, message


class History:
    def __init__(self, agents: Optional[Any] = None):
        self.agents = agents if agents is not None else LocalAgentAPI(AgentParts(sessions=None, hub=None))
        self.ctx = SimpleNamespace(agents=self.agents, inst=None)
        self.proc = subprocess.Popen(["node", "--experimental-strip-types", "--no-warnings", DRIVER], cwd=BACKEND,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.n = 0
        self.asked: List[dict] = []
        self.prompts: List[dict] = []

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def __enter__(self) -> "History":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def _send(self, msg: dict) -> None:
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def _answer(self, call: str, args: dict) -> Any:
        if call == "history.complete":                  # kept, never run: a job as AgentAPI's gives it
            self.prompts.append(args)
            prompt = str(args["prompt"])
            return {"id": f"{len(self.prompts):012x}", "group": args.get("group"), "purpose": args.get("purpose"),
                    "agent": args.get("channel"), "prompt_tokens": len(prompt) // 4, "running": True, "model": "",
                    "output": "", "error": "", "finished": None}
        return pane.CALLS[call](self.ctx, args)

    def request(self, msg: dict) -> Any:
        self.n += 1
        self._send(dict(msg, id=self.n))
        self.asked = []
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError(f"the history driver ended (exit {self.proc.poll()})")
            m = json.loads(line)
            if "ask" in m:
                self.asked.append({"call": m["call"], **(m.get("args") or {})})
                try:
                    value = json.loads(json.dumps(self._answer(m["call"], m.get("args") or {})))
                    self._send({"answer": m["ask"], "value": value})
                except AgentAPIError as exc:
                    self._send({"answer": m["ask"], "error": {"kind": exc.kind, "message": str(exc)}})
                except AppError as exc:
                    self._send({"answer": m["ask"], "error": {"kind": "invalid", "message": str(exc)}})
                continue
            if m.get("id") != self.n:
                continue
            if "error" in m:
                raise Refused(m["error"]["kind"], m["error"]["message"])
            return m["value"]

    def outline(self, group: str, channel: Optional[str] = None, after: int = 0) -> dict:
        return self.request({"op": "outline", "group": group, "channel": channel, "after": after})

    def search(self, group: str, channel: Optional[str], q: str) -> dict:
        return self.request({"op": "search", "group": group, "channel": channel, "q": q})

    def export(self, group: str, rows: Any, format: str = "md", now: Optional[float] = None) -> dict:
        return self.request({"op": "export", "group": group, "rows": rows, "format": format,
                             **({"now": now * 1000} if now is not None else {})})

    def complete(self, group: str, rows: Any, instruction: str, request: str = "", purpose: str = "complete") -> dict:
        return self.request({"op": "complete", "group": group, "rows": rows, "instruction": instruction,
                             "request": request, "purpose": purpose})
