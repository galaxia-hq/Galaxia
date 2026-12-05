"""A Galaxia home on a machine listed (DESIGN.md, "Step 27", 1): a main of its own there, which a window on this
machine connects to (27.2). Each start and stop a job, as adding a machine is (jobs.py's Job: steps, what it asks).
Standard library, galaxia.core and galaxia.utils alone.

    Servers(jobs, home)
      serve(name, home, port, to)   Galaxia started on machine `name` -> its job: Node and Python checked there, this
                         machine's Galaxia checkout copied in (git's files, to `to`, else <its home folder>/galaxia;
                         something there already: the job asks, as an add's copy does -- into it is an update),
                         installed there (a venv, `pip install -e .`), its page built (`node build.mjs`), and its home
                         `home` started (`galaxia --home <home> start --port <port>`); its address read, and kept
      unserve(name)      -> its job: Galaxia stopped there (`galaxia --home <home> stop --all`), its record dropped;
                         its folders stay
      servers()          each kept, with whether its home answers now (`state`: running | stopped | unreachable)
      record(name)       one kept, or None

AN UPDATE (serve again, its home running there -- its supervisor runs): what restarts there is what `galaxia update`
would restart for the same change (galaxia/core/restarts.py): the files of this checkout changed since the commit kept
for it, against this checkout's map of parts -- the services whose code they are in, then the platform, by `galaxia
restart --<service> ... --web`, the agents going on. The supervisor's own code changed: refused before anything is
copied (that is a full restart, which ends every agent there: Stop, then start it again). No commit kept for that home
(or one this checkout no longer has): every service restarted. A home not running there: started. Then its apps'
backends, as `galaxia update` does them (galaxia/core/app_backends.py): each app's backend code is read here off what is
copied and kept in the record (`backends`); there, the new copy's after_copy restarts each running backend whose code
it doesn't run (what one runs: as app_backends.json keeps it, else the code kept for the copy before if it started after
that copy, else unknown -- it restarts), and stops one whose app is gone.

KEPT in <home>/servers.json (0600): {"servers": {machine: {code, home, port, address, started, commit, backends}}} --
`address` the platform's there (http://127.0.0.1:<port>, as its run/address.json says it), `commit` the checkout's here
when it was copied, `backends` {app: its backend's code} as copied. Only what it started it stops."""
import json
import os
import posixpath
import shlex
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from galaxia.core import app_backends as A, restarts as R
from galaxia.utils import rpc

from . import copying, kinds as K, runner as run

FILE = "servers.json"
#: Galaxia's home there, where none is said: the standard one, as a main's
DEFAULT_HOME = "~/.galaxia"
#: the platform's port there, where none is said: the standard one
DEFAULT_PORT = 4200
#: the oldest Node the platform runs on, and the oldest Python Galaxia's own code does
NODE = (22, 13)
PYTHON = (3, 11)
#: seconds installing may take (a venv and its packages), and building the page (its workspace installed first)
INSTALL_WAIT = 1800
BUILD_WAIT = 1800
#: seconds starting Galaxia there may take (its supervisor, its services, the platform answering)
START_WAIT = 300
#: seconds the look whether a home answers may take, and how long its answer is kept
STATE_WAIT = 60
STATE_KEPT = 20

#: what the check runs there: Node's and Python's versions, and the user's home folder
CHECK = r"""v=$(node --version 2>/dev/null || true)
p=$(python3 -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null || true)
printf '%s\n%s\n%s\n' "${v#v}" "$p" "$HOME"
"""
#: what installing runs there, in the copy ($1): its venv made (once), Galaxia installed into it
INSTALL = r"""set -e
cd "$1"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q --disable-pip-version-check -e . 2>&1 | tail -n 20
"""
#: what building runs there: the workspace installed and the platform and its page built
BUILD = r"""set -e
cd "$1"
node build.mjs 2>&1 | tail -n 20
"""
#: what Galaxia is started through there: Python that execs its arguments in the user's login shell's environment, as
#: a terminal there has it -- the command's over the machine's link is a bare one (no ~/.local/bin, no
#: ~/.npm-global/bin), so its agent service found no harness to start an agent on, and none of the API keys the user's
#: shell sets (the desktop app's loginEnv, frontend/desktop/src/platform.ts, does the same on this machine). What this
#: start sets (GALAXIA_HOME) kept over the shell's; the shell failing, or saying nothing readable: the environment as is
LOGIN_ENV = r"""import os, subprocess, sys
mark = "__galaxia_env__"
env = dict(os.environ)
try:
    got = subprocess.run([os.environ.get("SHELL") or "/bin/sh", "-ilc", "printf %s; env -0; printf %s" % (mark, mark)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
    parts = got.stdout.decode("utf-8", "replace").split(mark)
    if got.returncode == 0 and len(parts) >= 3:
        env = dict(line.split("=", 1) for line in parts[1].split("\0") if line.find("=") > 0)
        env.update({k: os.environ[k] for k in ("GALAXIA_HOME",) if k in os.environ})
        env["PWD"] = os.getcwd()
except (OSError, subprocess.SubprocessError):
    pass
os.execve(sys.argv[1], sys.argv[1:], env)
"""
#: Python run there: whether a home's supervisor runs -- the process its run/supervisor.pid names ($1) -> "running", or
#: "stopped" (no such file, none such process)
SUPERVISED = r"""import json, os, sys
try:
    os.kill(int(json.load(open(sys.argv[1]))["pid"]), 0)
    print("running")
except PermissionError:
    print("running")
except Exception:
    print("stopped")
"""
#: whether the home there runs (its supervisor does): "running" or "stopped" -- an update's restart, or a start
RUNNING = r"""h=$(eval echo "$1")
python3 -c """ + shlex.quote(SUPERVISED) + r""" "$h/run/supervisor.pid"
"""
#: what starting runs there: the name the machine is listed by here ($4) kept as what the home calls its own machine
#: (<home>/machine.json: the platform's machines/ ownLabel, so a window onto it names it so, not "This Mac"), then the
#: home started -- or, its supervisor running already (an update), what the change restarts ($5: `galaxia restart`'s
#: --<service> ... --web, the module doc's AN UPDATE) started again on the new code --, in the login shell's environment
#: (LOGIN_ENV), its output to a log of its own (so nothing of it holds the connection this runs over), what it said
#: shown, then the address it serves at
START = r"""cd "$1" || exit 1
h=$(eval echo "$2")
mkdir -p "$h/logs"
python3 -c 'import json, sys; open(sys.argv[1], "w").write(json.dumps({"name": sys.argv[2]}) + "\n")' \
  "$h/machine.json" "$4" || exit 1
what=$5
[ "$(python3 -c """ + shlex.quote(SUPERVISED) + r""" "$h/run/supervisor.pid")" = running ] || what=
GALAXIA_HOME="$h" .venv/bin/python -c """ + shlex.quote(LOGIN_ENV) + r""" .venv/bin/galaxia --home "$h" restart \
  $what --port "$3" --no-open </dev/null >"$h/logs/server-start.log" 2>&1
code=$?
tail -n 20 "$h/logs/server-start.log"
[ $code -eq 0 ] || exit $code
python3 -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1]))))' "$h/run/address.json"
"""
#: what runs there after the start, in the new copy: its apps' backends restarted as its code needs (core's
#: app_backends.after_copy, by the copy's own Python; $3 its plan, JSON) -> its answer, a JSON line
BACKENDS = r"""cd "$1" || exit 1
h=$(eval echo "$2")
.venv/bin/python -c 'import json, sys
from galaxia.core import app_backends as B
print(json.dumps(B.after_copy(sys.argv[1], json.loads(sys.argv[2]))))' "$h" "$3"
"""
#: what stopping runs there: everything of that home stopped
STOP = r"""cd "$1" || exit 1
h=$(eval echo "$2")
GALAXIA_HOME="$h" .venv/bin/galaxia --home "$h" stop --all </dev/null 2>&1 | tail -n 20
"""
#: whether the home there answers: its address file, and its platform asked
STATE = r"""h=$(eval echo "$1")
[ -f "$h/run/address.json" ] || { echo stopped; exit 0; }
node -e '
const a = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8"));
const u = (a.url || a.address || "").replace(/\/$/, "");
fetch(u + "/api/home", {signal: AbortSignal.timeout(10000)}).then(
  (r) => console.log(r.ok ? "running " + u : "stopped"), () => console.log("stopped"));
' "$h/run/address.json"
"""


def path_of(home: str) -> str:
    return os.path.join(home, FILE)


def _version(text: str) -> Tuple[int, ...]:
    try:
        return tuple(int(x) for x in text.strip().split(".")[:3])
    except ValueError:
        return ()


def _shipped_codes(source: str) -> Optional[Dict[str, Any]]:
    """Each app this checkout ships, with its backend's code as a copy carries it (core's app_backends.shipped_codes
    over the files copied, by this checkout's map of parts); None where they can't be read (no git here)."""
    try:
        _, files = copying.files_of(source)
        return A.shipped_codes(A.WorkTree(source, files), R.parts_at(source, "HEAD"))
    except Exception:  # noqa: BLE001 - unread: its backends left as they run, and said so
        return None


def _words(names: List[str]) -> str:
    """Services by `galaxia restart`'s names, in words: "the agent service and the platform"."""
    said = {name: what for name, what, *_ in (*R.SERVICES, R.WEB)}
    words = [said.get(n, n) for n in names]
    return ", ".join(words[:-1]) + (" and " if len(words) > 1 else "") + words[-1] if words else "nothing"


def _said(ran: Any, most: int = 600) -> str:
    """What a command said, its last lines: stdout and stderr both."""
    text = ((ran.out or b"") + (ran.err or b"")).decode("utf-8", "replace").strip()
    return text[-most:] if text else f"exit {ran.code}"


def address_of(text: str) -> Optional[str]:
    """The address a home's run/address.json says (its last JSON line, among what came before it) -> it, or None."""
    for line in reversed((text or "").strip().splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            got = json.loads(line)
        except ValueError:
            continue
        url = got.get("url") or got.get("address") if isinstance(got, dict) else None
        if isinstance(url, str) and url.startswith("http"):
            return url.rstrip("/")
    return None


def checkout() -> str:
    """This machine's Galaxia checkout: the folder holding the galaxia package, with build.mjs beside it. rpc.Invalid:
    Galaxia is installed some other way (nothing to copy)."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    if not (os.path.isfile(os.path.join(here, "build.mjs")) and os.path.isfile(os.path.join(here, "pyproject.toml"))):
        raise rpc.Invalid("Galaxia here is not a checkout of its repository, so there is nothing to copy there")
    return here


def commit_of(folder: str) -> Optional[str]:
    try:
        got = subprocess.run(["git", "-C", folder, "rev-parse", "HEAD"], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return got.stdout.decode().strip() or None if got.returncode == 0 else None


class Kept:
    """<home>/servers.json, read and written whole under a lock, written atomically."""

    def __init__(self, home: str):
        self.path = path_of(home)
        self.lock = threading.RLock()

    def read(self) -> Dict[str, Dict[str, Any]]:
        with self.lock:
            try:
                with open(self.path, encoding="utf-8") as fh:
                    got = json.load(fh)
            except (OSError, ValueError):
                got = {}
            servers = got.get("servers") if isinstance(got, dict) else None
            return {str(k): dict(v) for k, v in (servers or {}).items() if isinstance(v, dict)}

    def _write(self, servers: Dict[str, Dict[str, Any]]) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = f"{self.path}.{os.getpid()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"servers": servers}, fh, indent=1, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, self.path)

    def put(self, name: str, record: Dict[str, Any]) -> None:
        with self.lock:
            servers = self.read()
            servers[name] = dict(record)
            self._write(servers)

    def drop(self, name: str) -> None:
        with self.lock:
            servers = self.read()
            if servers.pop(name, None) is not None:
                self._write(servers)


class Servers:
    def __init__(self, jobs: Any, home: str):
        self.jobs = jobs
        self.kept = Kept(home)
        self._states: Dict[Tuple[str, str, Any], Tuple[float, str]] = {}

    @property
    def runner(self) -> Any:
        return self.jobs.runner

    def _there(self, transport: K.Transport, script: str, args: List[str], timeout: float) -> Any:
        return self.runner.run(K.there(transport, ["sh", "-c", script, "sh", *args]), timeout=timeout)

    def _transport(self, name: str) -> K.Transport:
        listed = self.jobs.listed()
        if name not in listed:
            raise rpc.NotFound(f"{name}: no such machine")
        return self.jobs.transport(name, listed)

    # -- starting

    def serve(self, name: str, home: Optional[str] = None, port: Optional[int] = None,
              to: Optional[str] = None) -> Dict[str, Any]:
        """Galaxia started on machine `name` (module doc): what is said checked now (rpc.Invalid), the rest a job."""
        transport = self._transport(name)
        if not transport.words:
            raise rpc.Invalid(f"{name} is this machine: its home is the one running here")
        home = (home or "").strip() or DEFAULT_HOME
        if not (home.startswith("/") or home.startswith("~")):
            raise rpc.Invalid(f"Galaxia's home there: a full path (or one under ~), not {home!r}")
        port = DEFAULT_PORT if port in (None, 0) else port
        if not isinstance(port, int) or not 0 < port < 65536:
            raise rpc.Invalid(f"the port there: a number from 1 to 65535, not {port!r}")
        to = (to or "").strip()
        if to and not to.startswith("/"):
            raise rpc.Invalid(f"where to copy Galaxia: a full path there, not {to!r}")
        source = checkout()
        return self.jobs._job("serve", name, f"Starting a Galaxia home on {name}",
                              lambda job: self._serve(job, name, transport, source, home, port, to))

    def _serve(self, job: Any, name: str, transport: K.Transport, source: str, home: str, port: int,
               to: str) -> None:
        job.step("Checking Node and Python there")
        ran = self._there(transport, CHECK, [], run.PROBE_WAIT)
        if not ran.ok:
            raise rpc.Invalid(f"{name} could not be asked: {_said(ran)}")
        lines = (ran.out or b"").decode("utf-8", "replace").splitlines() + ["", "", ""]
        node, python, home_dir = lines[0].strip(), lines[1].strip(), lines[2].strip()
        if _version(node)[:2] < NODE:
            raise rpc.Invalid(f"Node there is {node or 'not installed'}: Galaxia's platform needs "
                              f"{'.'.join(map(str, NODE))} or newer")
        if _version(python)[:2] < PYTHON:
            raise rpc.Invalid(f"Python there is {python or 'not installed'}: Galaxia needs "
                              f"{'.'.join(map(str, PYTHON))} or newer")
        job.said(f"Node {node}, Python {python}")
        if not home_dir.startswith("/"):
            raise rpc.Invalid(f"{name} said no home folder ({home_dir!r})")
        job.step(f"Asking whether its home {home} runs there")
        ran = self._there(transport, RUNNING, [home], run.PROBE_WAIT)
        what: List[str] = []
        if ran.ok and run.first_line(ran) == "running":
            what, full = self._restarting(name, home, source)
            if full:
                raise rpc.Invalid(f"Galaxia's supervisor changed ({full}): updating the home there ends every agent "
                                  "it runs. Stop Galaxia there, then start it again")
            job.said("it runs: an update, which restarts " + _words(what))
        else:
            job.said("it doesn't run: it starts")
        before = self.kept.read().get(name) or {}
        old_codes = before.get("backends") if before.get("home") == home and what else None
        codes = _shipped_codes(source)                     # (what the copy runs: its apps' backends, by their code)
        dest = self.jobs._copy_to(job, name, transport, source, to or posixpath.join(home_dir, "galaxia"))
        if dest is None:
            raise rpc.Invalid("Galaxia was not copied there, so there is nothing to start")
        job.step("Copying Galaxia there")
        copied = copying.copy_in(self.runner, transport, source, dest)
        job.said(f"{copied['files']} files to {dest}")
        job.step("Installing it there (a few minutes)")
        ran = self._there(transport, INSTALL, [dest], INSTALL_WAIT)
        if not ran.ok:
            raise rpc.Invalid(f"installing Galaxia there failed: {_said(ran)}")
        job.step("Building its page there (a few minutes)")
        ran = self._there(transport, BUILD, [dest], BUILD_WAIT)
        if not ran.ok:
            raise rpc.Invalid(f"building Galaxia's page there failed: {_said(ran)}")
        job.step(f"Restarting {_words(what)} of its home {home}" if what else f"Starting its home {home}")
        flags = " ".join(f"--{n}" for n in what)
        ran = self._there(transport, START, [dest, home, str(port), name, flags], START_WAIT)
        address = address_of((ran.out or b"").decode("utf-8", "replace"))
        if not ran.ok or address is None:
            raise rpc.Invalid(f"Galaxia did not start there: {_said(ran)}")
        record = {"code": dest, "home": home, "port": port, "address": address, "started": time.time(),
                  "commit": commit_of(source),
                  "backends": {n: a["code"] for n, a in (codes or {}).items() if a.get("code")}}
        self.kept.put(name, record)
        job.said(f"its platform answers at {address} there")
        job.result = {"machine": name, "address": address, "home": home, "code": dest}
        self._backends(job, transport, dest, home, bool(what), old_codes, codes)

    def _backends(self, job: Any, transport: K.Transport, dest: str, home: str, update: bool,
                  old: Optional[Dict[str, str]], codes: Optional[Dict[str, Any]]) -> None:
        """Its apps' backends after the copy (module doc's AN UPDATE: core's app_backends.after_copy, run there by the
        new copy): in an update, those whose code changed restarted and those whose app is gone stopped; the copy's
        time kept there either way. rpc.Invalid: not every one done (Galaxia itself is updated, and kept so)."""
        if update:
            job.step("Restarting the apps' backends whose code changed")
        plan = {"update": update and codes is not None, "old": old, "apps": codes or {}}
        ran = self._there(transport, BACKENDS, [dest, home, json.dumps(plan)], START_WAIT)
        got: Dict[str, Any] = {}
        for line in reversed((ran.out or b"").decode("utf-8", "replace").strip().splitlines()):
            try:
                got = json.loads(line)
                break
            except ValueError:
                continue
        if not ran.ok or not isinstance(got, dict) or "failed" not in got:
            if update:
                raise rpc.Invalid(f"Galaxia is updated there, but its apps' backends weren't looked at: {_said(ran)}")
            return
        if not update:
            return
        if codes is None:
            job.said("this checkout's apps couldn't be read here: their backends there were left as they run")
            return
        done = [f"restarted {b}" for b in got.get("restarted") or []]
        done += [f"stopped {b}" for b in got.get("stopped") or []]
        job.said("; ".join(done) if done else "none needed it")
        if got.get("failed"):
            raise rpc.Invalid("Galaxia is updated there, but not every app backend: " + ", ".join(got["failed"]))

    def _restarting(self, name: str, home: str, source: str) -> Tuple[List[str], str]:
        """What serving Galaxia again on `name` restarts, its home `home` running there (module doc's AN UPDATE): the
        services by `galaxia restart`'s names, the platform last; and a file that makes it the supervisor's own change
        ("": none)."""
        kept = self.kept.read().get(name) or {}
        since = kept.get("commit") if kept.get("home") == home else None
        files = R.changed_since(source, str(since)) if since else None
        if files is None:                                   # (what it runs unknown: every service)
            return [n for n, *_ in R.SERVICES] + [R.WEB[0]], ""
        plan = R.restarts(files, R.parts_at(source, "HEAD"))
        return [*plan["services"], R.WEB[0]], plan["full"]

    # -- stopping

    def unserve(self, name: str) -> Dict[str, Any]:
        record = self.kept.read().get(name)
        if record is None:
            raise rpc.NotFound(f"Galaxia started no home on {name}")
        transport = self._transport(name)
        return self.jobs._job("unserve", name, f"Stopping the Galaxia home on {name}",
                              lambda job: self._unserve(job, name, transport, record))

    def _unserve(self, job: Any, name: str, transport: K.Transport, record: Dict[str, Any]) -> None:
        job.step(f"Stopping Galaxia there ({record.get('home')})")
        ran = self._there(transport, STOP, [str(record.get("code")), str(record.get("home"))], START_WAIT)
        if not ran.ok:
            raise rpc.Invalid(f"Galaxia could not be stopped there: {_said(ran)}")
        self.kept.drop(name)
        job.step(f"Its folders stay on {name}: {record.get('code')} and {record.get('home')}")

    # -- what is there

    def record(self, name: str) -> Optional[Dict[str, Any]]:
        return self.kept.read().get(name)

    def servers(self) -> List[Dict[str, Any]]:
        listed = self.jobs.listed()
        out = []
        for name, record in sorted(self.kept.read().items()):
            m = listed.get(name)
            state = self._state(name, record, listed) if m is not None and m.get("state") == "reachable" \
                else "unreachable"
            out.append({"machine": name, "state": state, **{k: record.get(k) for k in
                                                            ("code", "home", "port", "address", "started", "commit")}})
        return out

    def _state(self, name: str, record: Dict[str, Any], listed: Dict[str, Dict[str, Any]]) -> str:
        """Whether the home there answers: asked there, the answer kept STATE_KEPT s (a page asks often)."""
        key = (name, str(record.get("home")), record.get("started"))
        had = self._states.get(key)
        if had and time.time() - had[0] < STATE_KEPT:
            return had[1]
        ran = self._there(self.jobs.transport(name, listed), STATE, [str(record.get("home"))], STATE_WAIT)
        word = run.first_line(ran) if ran.ok else ""
        state = "running" if word.startswith("running") else "stopped" if word == "stopped" else "unreachable"
        self._states[key] = (time.time(), state)
        return state


__all__ = ["Servers", "Kept", "FILE", "DEFAULT_HOME", "DEFAULT_PORT", "address_of", "checkout", "path_of"]
