"""The switch rehearsed (DESIGN.md, "Step 15", phase 15.10): on a scratch home under a supervisor of its own, as
`galaxia start` runs one, the Python platform put out and the TypeScript one in -- `galaxia restart --web --platform
ts` -- and back (`--platform python`), while

    a stub agent works in its terminal   a key typed into it every 0.3 s on the page's own connection (opened again as
                                         each platform comes up, a key that found none typed again), its echoes read
                                         off its terminal's stream
    a relay is in use                    a hook relay of the agent layer's, a codex stand-in calling through it every
                                         0.5 s to a provider's stand-in
    app backends run                     Chat's and the Monitor's, started with the platform; a test app's (Notepad,
                                         installed by `galaxia apps install`, an instance open in the agent's task, its
                                         tool called by the agent through /mcp/<agent>)
    a panel is connected                 Notepad's instance's, on its app's port; and the desktop link, on the page's

and at each switch checked: the agent's process the same and every key typed echoed (its terminal went on); the relay's
calls all answered; every app's port the same (app_ports.json) and a panel connected again on it; the desktop app's
token the same and taken; Chat's and the Monitor's backends started again with the platform, Notepad's at its next call,
its notes kept; events stored; the agent's view read; `galaxia status` naming the platform; how long the page went
unanswered. Nothing of a live document is tried: its unsaved typing is what any platform restart loses.

    cd tests && PYTHONPATH=.. python -m platform_conformance.switch OUT

-> OUT/summary.txt (what was seen, a line each) and exit 0 where every check held. Its own scratch home in OUT, its
supervisor shut down at the end; the user's home is never named."""

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
NOTEPAD = os.path.join(TESTS, "apps", "notepad")


class Rehearsal:
    def __init__(self, out: str):
        self.out = os.path.abspath(out)
        if os.path.exists(self.out):
            shutil.rmtree(self.out)
        os.makedirs(self.out)
        self.home, self.work = os.path.join(self.out, "h"), os.path.join(self.out, "work")
        os.makedirs(self.work)
        base = {k: v for k, v in os.environ.items() if not k.startswith(("GALAXIA_", "AG_")) and k not in (
            "PYTHONPATH", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")}
        base["PATH"] = "/opt/homebrew/bin:" + base.get("PATH", "/usr/bin:/bin")
        self.env = dict(base, GALAXIA_HOME=self.home, GALAXIA_STUB_HARNESS="1", GALAXIA_APPS_INDEX="",
                        PYTHONPATH=ROOT, CLAUDE_CONFIG_DIR=os.path.join(self.out, "claude"),
                        CODEX_HOME=os.path.join(self.out, "codex"))
        self.port = free()
        self.url = f"http://127.0.0.1:{self.port}"
        self.failed: List[str] = []
        self.stop = threading.Event()

    # -- saying, checking

    def say(self, text: str) -> None:
        line = f"{time.strftime('%H:%M:%S')} {text}"
        print(line, flush=True)
        with open(os.path.join(self.out, "summary.txt"), "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def check(self, what: str, ok: bool, more: str = "") -> bool:
        self.say(f"{'ok  ' if ok else 'FAIL'} {what}" + (f" ({more})" if more else ""))
        if not ok:
            self.failed.append(what)
        return ok

    # -- the command, the platform

    def galaxia(self, *args: str, timeout: float = 300) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-P", "-m", "galaxia.cli.platform", "--home", self.home, *args],
                              env=self.env, cwd=self.work, capture_output=True, text=True, timeout=timeout)

    def http(self, method: str, path: str, body: Any = None, port: Optional[int] = None,
             headers: Optional[dict] = None, timeout: float = 60) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{port or self.port}{path}", data=data, method=method,
                                     headers={"content-type": "application/json", **(headers or {})})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
        return json.loads(raw) if raw else {}

    def answers(self) -> bool:
        try:
            return urllib.request.urlopen(f"{self.url}/api/home", timeout=2).status == 200
        except Exception:  # noqa: BLE001
            return False

    def held(self) -> Dict[str, dict]:
        from galaxia.core.clients import supervisor as sv
        c = sv.connect(self.home)
        try:
            return {p["name"]: p for p in c.list()}
        finally:
            c.close()

    def web(self) -> dict:
        return self.held()["web"]

    def backends(self, pid: int) -> List[str]:
        """The apps whose backends `pid` runs: each child's folder's name (its cwd, lsof's) -- <home>/apps/<name>,
        or the shipped apps/<name>."""
        listed = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True).stdout.split("\n")
        out = []
        for line in listed:
            got = line.split()
            if len(got) == 2 and got[1] == str(pid):
                cwd = subprocess.run(["lsof", "-a", "-d", "cwd", "-p", got[0], "-Fn"], capture_output=True,
                                     text=True).stdout
                folder = next((x[1:] for x in cwd.splitlines() if x.startswith("n")), "")
                out.append(os.path.basename(folder.rstrip("/")))
        return out

    def rows(self) -> int:
        conn = sqlite3.connect(f"file:{os.path.join(self.home, 'log.db')}?mode=ro", uri=True)
        try:
            return conn.execute("SELECT ifnull(max(row_id), 0) FROM events").fetchone()[0]
        finally:
            conn.close()

    # -- what goes on through the switches

    def watch_answers(self) -> None:
        """The page's wait: each gap in /api/home's answering, timed."""
        self.gaps: List[float] = []
        down: Optional[float] = None
        while not self.stop.is_set():
            ok = self.answers()
            if not ok and down is None:
                down = time.time()
            elif ok and down is not None:
                self.gaps.append(time.time() - down)
                down = None
            time.sleep(0.1)

    def typist(self, sid: str) -> None:
        """A key typed into the agent's terminal every 0.3 s (`k<N>.`), on the page's own connection, opened again as
        the platform comes up; a key that found no platform typed again."""
        from application_layer.testing.system import System
        self.typed: List[str] = []
        page, n = None, 0
        while not self.stop.is_set():
            key = f"k{n}."
            try:
                if page is None:
                    page = System(self.port, self.url, timeout=10)
                code, _ = page.ask("agents.type", {"channel": sid, "data": key.encode()})
                if code == 200:
                    self.typed.append(key)
                    n += 1
            except Exception:  # noqa: BLE001 - the platform restarting: the key typed again on the next
                try:
                    if page is not None:
                        page.close()
                except Exception:  # noqa: BLE001
                    pass
                page = None
            time.sleep(0.3)
        if page is not None:
            page.close()

    def terminal_text(self, sid: str, wait: float = 5.0) -> bytes:
        """What the agent's terminal has printed, all that is kept (agents.terminal's stream, read for `wait`)."""
        from application_layer.testing.system import System
        got = b""
        with System(self.port, self.url, timeout=wait) as page:
            stream = page.call("agents.terminal", {"channel": sid, "cols": 0, "rows": 0})["stream"]
            end = time.time() + wait
            while time.time() < end:
                try:
                    item = page.item(stream)
                except Exception:  # noqa: BLE001 - nothing more in `wait`
                    break
                if "data" not in item:
                    break
                got += bytes(item["data"])
                if self.typed and self.typed[-1].encode() in got:
                    break
        return got

    def provider(self) -> int:
        """A provider's stand-in (codex's Responses API): each call a short stream ending response.completed."""
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def do_POST(self) -> None:  # noqa: N802
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                n = len(raw) // 4
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                for kind, data in (
                        ("response.created", {"type": "response.created", "response": {"id": "r1",
                                                                                     "status": "in_progress"}}),
                        ("response.completed", {"type": "response.completed", "response": {
                            "id": "r1", "status": "completed", "output": [], "usage": {
                                "input_tokens": n, "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 2,
                                "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": n + 2}}})):
                    self.wfile.write(f"event: {kind}\ndata: {json.dumps(data)}\n\n".encode())
                    self.wfile.flush()
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server.server_address[1]

    def relay(self) -> int:
        """A hook relay as the agent service starts one (codex's hook), through the home's supervisor -> its port."""
        port = free()
        got = subprocess.run([sys.executable, "-P", "-c", f"""
from galaxia.core.clients import supervisor as sv
from galaxia.agents.execution.model_calls.relays import HookServers
sv.use(sv.connect({self.home!r}))
print(HookServers({self.home!r}).start("galaxia.agents.execution.harnesses.codex.hook:CodexHook",
                                       "http://127.0.0.1:{self.provider_port}", {port}).port)
"""], env=self.env, capture_output=True, text=True, cwd=self.work, timeout=120)
        if got.returncode:
            raise RuntimeError(f"the relay did not start: {got.stderr[-500:]}")
        return int(got.stdout.strip())

    def codex(self, relay: int) -> None:
        """A codex stand-in's calls through the relay, every 0.5 s: each answered whole, or not."""
        self.calls: List[dict] = []
        n = 0
        while not self.stop.is_set():
            n += 1
            body = {"model": "gpt-5.1-codex", "instructions": "You are codex.", "stream": True,
                    "input": [{"type": "message", "role": "user", "content": [{"type": "input_text",
                                                                               "text": f"hi {i}"}]}
                              for i in range(1, min(n, 20) + 1)]}
            req = urllib.request.Request(f"http://127.0.0.1:{relay}/h/g/v1/responses", data=json.dumps(body).encode(),
                                         method="POST", headers={"content-type": "application/json",
                                                                 "thread-id": "rehearsal", "authorization": "Bearer x"})
            at = time.time()
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read()
                self.calls.append({"at": at, "ok": r.status == 200 and b"response.completed" in raw})
            except Exception as exc:  # noqa: BLE001
                self.calls.append({"at": at, "ok": False, "error": repr(exc)[:120]})
            time.sleep(0.5)

    def desktop(self, token: str) -> str:
        """The desktop link (/api/desktop) given `token`: kept open, or how it ended."""
        from wsproto import ConnectionType, WSConnection
        from wsproto.events import AcceptConnection, CloseConnection, RejectConnection, Request, TextMessage
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=3)
        ws = WSConnection(ConnectionType.CLIENT)
        sock.sendall(ws.send(Request(host=f"127.0.0.1:{self.port}", target="/api/desktop")))
        got = None
        try:
            while got in (None, "accepted"):
                try:
                    data = sock.recv(65536)
                except socket.timeout:
                    break                                  # (kept open: nothing more said)
                if not data:
                    got = got or "closed"
                    break
                ws.receive_data(data)
                for ev in ws.events():
                    if isinstance(ev, AcceptConnection):
                        got = "accepted"
                        sock.sendall(ws.send(TextMessage(data=token)))
                    elif isinstance(ev, RejectConnection):
                        got = f"refused {ev.status_code}"
                    elif isinstance(ev, CloseConnection):
                        got = f"closed {ev.code}"
        finally:
            sock.close()
        return "kept open" if got == "accepted" else str(got)

    def desktop_token(self) -> str:
        """The home's token the desktop app proves itself with (<home>/run/desktop-token), made as the desktop app
        makes it where there is none yet (the harness's `desktop_token`)."""
        import secrets
        path = os.path.join(self.home, "run", "desktop-token")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                token = fh.read().strip()
            if token:
                return token
        token = secrets.token_urlsafe(32)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(token)
        return token

    def notes(self, inst: dict) -> dict:
        """Notepad's own count of its instance (its backend's route, on its origin, as its panel asks it)."""
        port = self.ports()["notepad"]
        return self.http("GET", f"/api/w/g/{inst['id']}/count", port=port,
                         headers={"Origin": f"http://127.0.0.1:{port}"})

    def ports(self) -> Dict[str, int]:
        with open(os.path.join(self.home, "app_ports.json"), encoding="utf-8") as fh:
            got = json.load(fh)
        return {k: int(v) for k, v in (got.get("ports") or got).items()} if isinstance(got, dict) else {}

    def tool(self, sid: str, text: str) -> Any:
        """Notepad's `add` called by the agent, as its harness calls an app's tool (/mcp/<agent>)."""
        accept = {"Accept": "application/json, text/event-stream"}
        self.http("POST", f"/mcp/{sid}", {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "rehearsal", "version": "1"}}},
            headers=accept)
        return self.http("POST", f"/mcp/{sid}", {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "notepad_add", "arguments": {"text": text}}}, headers=accept)

    def panel(self, inst: dict) -> Any:
        """A panel of the instance's, on Notepad's port."""
        import types
        from application_layer.testing import Panel
        port = self.ports()["notepad"]
        return Panel(port=port, origin=f"http://127.0.0.1:{port}", timeout=20,
                     instance=types.SimpleNamespace(gatherer="g", id=inst["id"], app="notepad"))

    # -- the rehearsal

    def run(self) -> int:
        """The rehearsal (module doc) -> 0 where every check held; its supervisor shut down whatever happened."""
        from galaxia.core.clients import supervisor as sv
        try:
            return self.rehearse()
        except Exception as exc:  # noqa: BLE001 - said, as a check that failed
            self.check(f"the rehearsal went on ({type(exc).__name__}: {exc})", False)
            return 1
        finally:
            self.stop.set()
            if sv.running(self.home) is not None:
                try:
                    c = sv.connect(self.home)
                    c.shutdown()
                    c.close()
                except Exception:  # noqa: BLE001
                    pass
            self.say("the scratch supervisor shut down"
                     + (f"; FAILED: {self.failed}" if self.failed else "; every check held"))

    def rehearse(self) -> int:
        from application_layer.testing.home import build
        sys.path.insert(0, ROOT)
        build(self.home, "g", cwd=self.work)
        t = time.time()
        got = self.galaxia("start", "--port", str(self.port), "--no-open", "--no-build", "--no-first-run")
        self.check("galaxia start: the Python platform", got.returncode == 0 and self.web()["labels"].get(
            "platform") == "python", f"{time.time() - t:.1f} s; {got.stderr.strip()[-160:]}")
        got = self.galaxia("apps", "install", NOTEPAD, "--yes")
        self.check("galaxia apps install tests/apps/notepad", got.returncode == 0, got.stdout.strip()[-120:])
        sid = self.http("POST", "/api/sessions", {"gatherer": "g", "cwd": self.work, "harness": "claude"})["session_id"]
        import page_calls
        code, _ = page_calls.ask(self.port, "/api/terminal", {"session_id": sid, "cols": 100, "rows": 30})
        self.check(f"a stub agent {sid[:8]} in its terminal", code == 200)
        inst = self.http("POST", "/api/apps/open", {"app": "notepad", "gatherer": "g", "folder": self.work})
        inst = inst.get("instance") or inst
        self.http("POST", "/api/apps/attach", {"gatherer": "g", "instance": inst["id"], "channel": sid})
        self.tool(sid, "before the switch")
        before = self.notes(inst)
        self.check("Notepad's instance open in the agent's task, its tool called by the agent",
                   before.get("notes") == 1, json.dumps(before))
        held_panel = self.panel(inst)
        self.provider_port = self.provider()
        relay = self.relay()
        token = self.desktop_token()
        self.check("the desktop link taken with the home's token", self.desktop(token) == "kept open")
        for target in (self.typist, self.watch_answers):
            threading.Thread(target=target, args=(sid,) if target == self.typist else (), daemon=True).start()
        threading.Thread(target=self.codex, args=(relay,), daemon=True).start()
        time.sleep(3)
        agent_pid = next(p["pid"] for p in self.held().values() if (p.get("labels") or {}).get("session") == sid)
        ports, kept_token = self.ports(), token
        backends = self.backends(self.web()["pid"])
        answered = sum(c["ok"] for c in self.calls)
        self.say(f"before: the agent's process {agent_pid}; the web server {self.web()['pid']} (backends: {backends}); "
                 f"app ports {ports}; relay :{relay}, {answered}/{len(self.calls)} calls answered")
        for platform, word in (("ts", "TypeScript"), ("python", "Python")):
            self.switch(platform, word, sid, inst, agent_pid, ports, kept_token, held_panel)
            held_panel = None
        self.stop.set()
        time.sleep(1)
        bad = [c for c in self.calls if not c["ok"]]
        self.check("the relay's calls through both switches all answered", not bad and len(self.calls) > 10,
                   f"{len(self.calls) - len(bad)}/{len(self.calls)}" + (f"; {bad[:2]}" if bad else ""))
        text = self.terminal_text(sid, 8.0)
        missing = [k for k in self.typed if k.encode() not in text]
        self.check("every key typed into the agent's terminal echoed, through both switches",
                   not missing and len(self.typed) > 10,
                   f"{len(self.typed)} typed" + (f"; not echoed: {missing[:5]}" if missing else ""))
        self.say(f"the page unanswered: {', '.join(f'{g:.1f} s' for g in self.gaps) or 'never'}")
        return 1 if self.failed else 0

    def switch(self, platform: str, word: str, sid: str, inst: dict, agent_pid: int, ports: Dict[str, int],
               token: str, held_panel: Any) -> None:
        web_before, rows_before = self.web()["pid"], self.rows()
        notes_before = self.notes(inst).get("notes")
        t = time.time()
        got = self.galaxia("restart", "--web", "--platform", platform)
        took = time.time() - t
        web = self.web()
        self.check(f"galaxia restart --web --platform {platform}: the {word} platform in the other's place",
                   got.returncode == 0 and web["labels"].get("platform") == platform and web["pid"] != web_before,
                   f"{took:.1f} s; {got.stderr.strip().splitlines()[-1][-120:] if got.stderr.strip() else ''}")
        status = self.galaxia("status").stdout
        self.check("galaxia status names it", f"the {word} platform (--platform)" in status)
        now_pid = next((p["pid"] for p in self.held().values() if (p.get("labels") or {}).get("session") == sid), None)
        self.check("the agent's process went on, the same", now_pid == agent_pid, f"pid {now_pid}")
        if held_panel is not None:
            try:
                held_panel.call("instances.list", {})
                gone = False
            except Exception:  # noqa: BLE001
                gone = True
            self.say(f"the panel connected before: {'closed with its platform' if gone else 'still answered'}")
        self.check("every app's port the same", self.ports() == ports, json.dumps(self.ports()))
        with open(os.path.join(self.home, "run", "desktop-token"), encoding="utf-8") as fh:
            token_now = fh.read().strip()
        self.check("the desktop app's token the same, and taken", token_now == token and
                   self.desktop(token_now) == "kept open")
        p = self.panel(inst)
        self.check("a panel connected again on Notepad's port", bool(p.id), f"its connection {p.id}")
        time.sleep(1.5)
        started = {name: name in self.backends(web["pid"]) for name in ("chat", "monitor")}
        self.check("Chat's and the Monitor's backends started again with it", all(started.values()),
                   json.dumps(started))
        self.tool(sid, f"after the switch to {platform}")
        counted = self.notes(inst)
        self.check("Notepad's backend at its next call, its notes kept, the panel counted",
                   counted.get("notes") == (notes_before or 0) + 1 and counted.get("panels", 0) >= 1
                   and "notepad" in self.backends(web["pid"]), json.dumps(counted))
        from application_layer.testing.system import System
        with System(self.port, self.url, timeout=30) as page:
            got = page.call("agents.view", {"channel": sid, "group": "g", "actor": True})
            item = page.item(got["stream"]) if "stream" in got else got
        self.check("the agent's view read (agents.view)", isinstance(item, dict) and "error" not in item,
                   json.dumps(item)[:100])
        time.sleep(1)
        self.check("events stored", self.rows() > rows_before, f"{rows_before} -> {self.rows()}")
        p.close()
        time.sleep(3)                                      # (some work on it before the next switch)


def free() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__.split("\n\n")[-2], file=sys.stderr)
        return 2
    sys.path.insert(0, TESTS)
    return Rehearsal(args[0]).run()


if __name__ == "__main__":
    sys.exit(main())
