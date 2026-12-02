"""`galaxia start`, `stop`, `restart` and `status` on a home the supervisor runs (DESIGN.md, "Steps 16-21", 3.3): the
supervisor (galaxia/core/supervisor/), started once for the home, runs its processes -- the log service (`log`: core's, the
home's one writer of events, galaxia/core/log/service.py), the agent service (`agents`), which holds the agents'
terminals there and starts the context server and the hook servers through it, and the web server (`web`), the
platform -- each started again if it dies.

    start(home, args)    the supervisor started if none runs, then the log service, the agent service and the web server
                         unless they run;
                         returns once the platform answers (its URL said; --open: the browser opened on it)
    stop(home, all)      the web server stopped -- its agents go on running in the supervisor -- or, with `all`,
                         everything: every agent ends
    restart(home, ...)   what is named started again on the code now on disk, the rest left running: the log service,
                         the agent service (its agents go on, taken back as it starts), the context service (its
                         pool's front and workers), the hook servers, the web server (the default; `galaxia restart`, as update-platform.sh does) -- the
                         log service started first wherever it does not run (an update from before it)
    status(home)         what runs

Where `galaxia start` is asked what a test's server is (--port 0, --ready-file, --watch-stdin, --test-control, another
--agents, GALAXIA_AGENT_API set) or a one-off (--out, --routes, --openapi), it runs the server in its own process as
before (the command's `start`), no supervisor."""

import os
import sys
import time
import webbrowser
from typing import Dict, List, Optional, Tuple

START_WAIT = 120.0          # how long the web server has to answer (a checkout's builds its page first)
AGENTS_WAIT = 60.0          # how long the agent service has to listen again after a restart
STOP_WAIT = 60.0            # how long a stop of everything is waited for
FOREGROUND = ("--out", "--routes", "--openapi", "--ready-file", "--watch-stdin", "--test-control")
STOPS_WITH_PLATFORM = "GALAXIA_DAEMON_STOPS_WITH_PLATFORM"     # a test's: everything ends with its platform


def say(text: str) -> None:
    print(f"galaxia: {text}", file=sys.stderr, flush=True)


def foreground(rest: List[str]) -> bool:
    """Whether `galaxia start <rest>` runs the server in its own process (module doc), not under the supervisor."""
    if os.environ.get("GALAXIA_AGENT_API", "").strip():
        return True
    for i, arg in enumerate(rest):
        name, _, value = arg.partition("=")
        if name in FOREGROUND or name in ("-h", "--help"):
            return True
        if name == "--agents" and (value or (rest[i + 1] if i + 1 < len(rest) else "")) != "socket":
            return True
        if name == "--port" and (value or (rest[i + 1] if i + 1 < len(rest) else "")) == "0":
            return True
    return False


def _options(rest: List[str]) -> Tuple[str, int, bool, List[str]]:
    """(host, port, --open, the rest passed on to the web server) of `galaxia start`'s options."""
    host, port, opened, passed, i = "127.0.0.1", 4200, False, [], 0
    while i < len(rest):
        name, eq, value = rest[i].partition("=")
        if name in ("--host", "--port", "--agents", "--home"):
            if not eq:
                i += 1
                value = rest[i] if i < len(rest) else ""
            if name == "--host":
                host = value
            elif name == "--port":
                port = int(value)
        elif name == "--open":
            opened = True
        elif name == "--no-open":
            opened = False
        else:
            passed.append(rest[i])
        i += 1
    return host, port, opened, passed


def _url(host: str, port: int) -> str:
    if host in ("", "0.0.0.0", "::"):
        host = "127.0.0.1"
    return f"http://[{host}]:{port}/" if ":" in host else f"http://{host}:{port}/"


def _env(home: str) -> Dict[str, str]:
    """What the agent service and the web server run in: this command's environment less what ties it to an agent
    (or to another supervisor), the homes named, this Galaxia first on PYTHONPATH (as client.py's start_daemon)."""
    from galaxia.agents.api import environment
    from galaxia.core.clients import supervisor as sv
    env = sv.without_own(environment.without_agent())
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env["PYTHONPATH"] = os.pathsep.join([root] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep)
                                                  if p and p != root])
    env["GALAXIA_HOME"] = home
    return env


def agents_spec(home: str, env: Dict[str, str], cwd: str, live_updates: bool = True) -> dict:
    from galaxia.agents.api import wire
    return {"name": "agents", "argv": [sys.executable, "-P", "-m", "galaxia.agents.service", "--home", home]
            + ([] if live_updates else ["--no-live-updates"]),
            "env": env, "cwd": cwd, "restart": "always", "client": True, "stop_order": -1, "stop_wait": 30,
            "log": wire.paths(home)["log"], "labels": {"kind": "agent_service"}}


def web_spec(home: str, env: Dict[str, str], cwd: str, host: str, port: int, passed: List[str]) -> dict:
    from galaxia.core import home as homes
    ends = env.get(STOPS_WITH_PLATFORM, "") not in ("", "0")
    return {"name": "web", "argv": [sys.executable, "-P", "-m", "application_layer.server", "--home", home, "--host",
                                    host, "--port", str(port), "--no-open", "--agents", "supervised", *passed],
            "env": env, "cwd": cwd, "restart": "never" if ends else "always", "ends_all": ends, "stop_wait": 30,
            "log": os.path.join(homes.logs(home), "platform.log"),
            "labels": {"kind": "web", "url": _url(host, port), "host": host, "port": port, "passed": passed,
                       "cwd": cwd}}


def log_service(client, home: str, env: Dict[str, str], cwd: str) -> bool:
    """The home's log service started through the supervisor unless it runs, and waited for (core's `ensure`): whether
    it answers -- said otherwise."""
    from galaxia.core.log import service as log
    said = log.ensure(client, home, env, cwd)
    if said and "did not answer" in said:
        say(said)
        return False
    return True


def _client(home: str):
    from galaxia.core.clients import supervisor as sv
    return sv.connect(home)


def _listed(client, name: str) -> Optional[dict]:
    return next((p for p in client.list() if p["name"] == name), None)


def _runs(p: Optional[dict]) -> bool:
    return p is not None and p["state"] in ("running", "waiting")


def _log_tail(path: str, lines: int = 12) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-lines:]).rstrip()
    except OSError:
        return ""


def serves(url: str, home: str, timeout: float = 2.0) -> bool:
    """Whether the server at `url` (ending in "/") is the platform of `home`: its /api/home says so."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(url + "api/home", timeout=timeout) as answer:
            said = json.load(answer).get("home")
    except (OSError, ValueError, AttributeError):
        return False
    return isinstance(said, str) and os.path.realpath(said) == os.path.realpath(home)


def _answers(client, url: str, spec: dict, wait: float = START_WAIT) -> bool:
    """Whether the web server comes to answer at `url` within `wait` -- said otherwise, with its log's end."""
    home = spec["env"]["GALAXIA_HOME"]
    end = time.time() + wait
    while time.time() < end:
        if serves(url, home):
            return True
        p = _listed(client, "web")
        if p is not None and p["state"] == "exited":
            say(f"the platform ended (exit {p['code']}) before it answered; its log, {spec['log']}:\n"
                f"{_log_tail(spec['log'])}")
            return False
        time.sleep(0.1)
    say(f"the platform did not answer at {url} in {wait:g} s; its log: {spec['log']}")
    return False


def start(home: str, rest: List[str]) -> int:
    from galaxia.agents.api import wire
    from galaxia.core.clients import supervisor as sv
    host, port, opened, passed = _options(rest)
    url = _url(host, port)
    pid = sv.running(home)
    daemon = wire.running(home)
    if pid is None and daemon:
        say(f"an agent daemon runs for {home} outside a supervisor (pid {daemon}): stop it first (python -m "
            f"galaxia.agents.service --home {home} --stop -- its agents end), then start again")
        return 1
    os.makedirs(home, exist_ok=True)
    if pid is None:
        try:
            sv.start(home, env=_env(home))
        except RuntimeError as exc:
            say(str(exc))
            return 1
    client = _client(home)
    try:
        env, cwd = _env(home), os.getcwd()
        log_service(client, home, env, cwd)         # first: every writer of events writes through it
        agents = _listed(client, "agents")
        if not _runs(agents):
            client.start(agents_spec(home, env, cwd, live_updates="--no-live-updates" not in passed))
        web = _listed(client, "web")
        spec = web_spec(home, env, cwd, host, port, passed)
        if _runs(web):
            there = (web.get("labels") or {}).get("url")
            if there and there != url and any(a in rest for a in ("--port", "--host")):
                say(f"the platform of {home} runs at {there}: `galaxia restart --port {port}` moves it")
                return 1
            url = there or url
            say(f"the platform runs already: {url} (home {home})")
        else:
            if web is not None:
                client.collect("web")
            client.start(spec)
            if not _answers(client, url, spec):
                return 1
            print(f"platform: {url}  (home {home}; supervisor pid {sv.running(home)}; its log: {spec['log']})",
                  file=sys.stderr, flush=True)
        if opened:
            webbrowser.open(url)
        return 0
    finally:
        client.close()


def stop(home: str, everything: bool = False) -> int:
    from galaxia.core.clients import supervisor as sv
    pid = sv.running(home)
    if pid is None:
        return -1                                   # (none: the command stops an unsupervised platform, as before)
    client = _client(home)
    try:
        if everything:
            client.shutdown()
        else:
            web = _listed(client, "web")
            if not _runs(web):
                say(f"no platform runs on {home}; its agents run in the supervisor (pid {pid})")
                return 0
            client.stop("web")
            client.wait("web", STOP_WAIT)
            say(f"stopped the platform at {(web.get('labels') or {}).get('url')}; its agents go on running in the "
                f"supervisor (pid {pid}: galaxia stop --all ends them)")
            return 0
    finally:
        client.close()
    end = time.time() + STOP_WAIT
    while sv.running(home) is not None and time.time() < end:
        time.sleep(0.1)
    if sv.running(home) is not None:
        say(f"the supervisor (pid {pid}) did not end in {STOP_WAIT:g} s")
        return 1
    say(f"stopped everything on {home}: the platform, the agent service and every agent")
    return 0


def restart(home: str, what: List[str], host: Optional[str], port: Optional[int], opened: bool) -> int:
    """What is named started again (module doc): "web", "agents", "context", "hooks". -1: no supervisor runs."""
    from galaxia.agents.api import wire
    from galaxia.core.clients import supervisor as sv
    pid = sv.running(home)
    if pid is None:
        return -1
    client = _client(home)
    code = 0
    try:
        if "log" not in what and not log_service(client, home, _env(home), os.getcwd()):
            code = 1                                # (where it did not run: an update from before it)
        for name in what:
            if name == "log":
                from galaxia.core.log import service as log
                from galaxia.core import home as homes
                from galaxia.core.clients import log as log_client
                listed = _listed(client, log.NAME)
                if listed is None:
                    log_service(client, home, _env(home), os.getcwd())
                else:
                    client.restart(log.NAME)        # (answered at once: the new one starts once the old has ended)
                end = time.time() + AGENTS_WAIT
                again = False
                while time.time() < end and not again:
                    now = _listed(client, log.NAME)
                    again = (listed is None or (now is not None and now["pid"] != listed["pid"]
                                                and now["state"] == "running")) and \
                        log_client.ping(homes.log_socket(home))
                    if not again:
                        time.sleep(0.05)
                if again:
                    say("the log service runs again: writes waited for it")
                else:
                    say(f"the log service did not answer again in {AGENTS_WAIT:g} s; its log: "
                        f"{os.path.join(homes.logs(home), log.LOG)}")
                    code = 1
                continue
            if name == "web":
                web = _listed(client, "web")
                labels = (web or {}).get("labels") or {}
                host_now, port_now = host or labels.get("host") or "127.0.0.1", port or labels.get("port") or 4200
                spec = web_spec(home, _env(home), labels.get("cwd") or os.getcwd(), host_now, port_now,
                                list(labels.get("passed") or []))
                url = _url(host_now, port_now)
                if web is None:
                    client.start(spec)
                else:
                    client.restart("web", spec)
                say(f"restarting the platform at {url}: its agents go on running")
                time.sleep(0.3)
                if not _answers(client, url, spec):
                    code = 1
                    continue
                say(f"the platform runs again at {url}; reload the open page for its new script")
                if opened:
                    webbrowser.open(url)
            elif name == "agents":
                before = wire.running(home)
                client.restart("agents")
                end = time.time() + AGENTS_WAIT
                while time.time() < end:
                    now = wire.running(home)
                    if now and now != before and os.path.exists(wire.paths(home)["socket"]):
                        break
                    time.sleep(0.05)
                else:
                    say(f"the agent service did not start again in {AGENTS_WAIT:g} s; its log: {wire.paths(home)['log']}")
                    code = 1
                    continue
                say(f"the agent service runs again (pid {wire.running(home)}): its agents went on, taken back")
            elif name == "context":
                if not context_service(client, home):
                    code = 1
            elif name == "hooks":
                names = [p["name"] for p in client.list() if _runs(p) and
                         (p.get("labels") or {}).get("kind") == "hook_server"]
                for n in names:
                    client.restart(n)
                say(f"restarted {', '.join(names) or 'nothing (none runs)'}")
    finally:
        client.close()
    return code


def context_service(client, home: str) -> bool:
    """The context service started again on the code now on disk (galaxia/agents/context/service.py): its pool's front
    and workers stopped -- what they have read answered first; a call cut off goes out unmanaged, logged as a gap --
    and the declared service started in their place (or in place of the context server of before step 22.2, whatever
    its spec); waited for until it answers. Whether it does."""
    from galaxia.agents.context import service as context
    from galaxia.core.services import ensure, stop
    declared = context.declared(home=home)
    stop(declared, client)
    got = ensure(declared, home, client)
    if got.answers:
        say(f"the context service runs again ({declared.pool.workers if declared.pool else 1} workers): "
            f"{got.said or 'it answers'}")
    else:
        say(got.said)
    return got.answers


def status(home: str) -> Optional[Dict[str, object]]:
    """What the supervisor runs for the home, or None where none runs."""
    from galaxia.core.clients import supervisor as sv
    pid = sv.running(home)
    if pid is None:
        return None
    client = _client(home)
    try:
        listed = client.list()
    finally:
        client.close()
    return {"pid": pid, "processes": listed}
