"""What Sandboxes does (apps/sandboxes/app.toml): machines added to Galaxia and taken off again, a container started for
one and deleted with it, a folder copied onto one, and a task's commands run on one -- each a JOB of steps, run on a
thread of its own and followed by the panel (`state`).

    Sandboxes(calls, runner, kept)
      state()              {machines, jobs}: every machine Galaxia reaches -- with what the app knows of those it added
                           -- and those it added that are not listed (an add cut off): each removable by it
      add(form)            a machine added -> a job: a container started first (kind "container"), Python tested
                           there, a folder copied in -- where a folder is there already at the copy's place, the
                           user asked first: into it, another folder, or no copy (the job's `asking`; `answer`) -- the
                           machine listed (machines.add), its link watched coming up
      answer(form)         the user's answer to what a job asks: {job, choice: into | other | skip, folder}
      remove(name)         one the app added taken off -> a job: its executor windows the app opened closed, the
                           machine unlisted (machines.remove), its container deleted -- only one this app started --
                           or, where adding it made Galaxia's folder there, Galaxia stopped there and the folder deleted
      run_here(form)       a task's commands run on a machine -> a job: the executor put there (apps.place), its window
                           opened at a folder there (apps.open), put in the task (tree.move; tree.task for an actor on
                           its own), the task's executor window before closed
      back_here(group, id) a task's executor window closed: its agents' commands back on this Mac

It touches nothing it did not make: a machine it did not add is not removed; a container is deleted only if it has
the label the app gave it and is kept in its data; Galaxia's folder on a machine only if adding the machine made it.
`calls` is what it asks of Galaxia (backend.py's GalaxiaCalls; a test's fake); `runner` runs commands on this Mac
(runner.Runner; a test's fake)."""
import os
import posixpath
import secrets
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote

from galaxia_app import GalaxiaError, Invalid, NotFound, Refused

from . import copying, reach as R, runner as run
from .kept import Kept

#: the executor app, whose windows run a task's commands
EXECUTOR = "executor"
#: Galaxia's folder on a machine where none is said (galaxia/core/machines/store.py's DEFAULT_HOME)
DEFAULT_HOME = "~/.galaxia-node"
#: seconds a container's image may take to come and start
START_WAIT = 900
#: seconds the link to a machine just added is watched coming up
CONNECT_WAIT = 120
#: seconds a finished job is still told
JOB_KEPT = 600
#: the label a container the app starts carries: the machine's name
LABEL = "galaxia.sandboxes"
#: seconds a job waits for the user's answer to what it asks
ASK_WAIT = 3600
#: what a job asks where a folder is there already at a copy's place: the answers it takes
CHOICES = ("into", "other", "skip")
#: whether a path is there, as `sh -c` says it (the path its $1): "there", else nothing
THERE = 'if [ -e "$1" ]; then echo there; fi'

STOP_GALAXIA = """import json, os, shutil, signal, time
h = os.path.expanduser({home!r})
try:
    with open(os.path.join(h, "run", "supervisor.pid")) as fh:
        pid = int(json.load(fh)["pid"])
    os.kill(pid, signal.SIGTERM)
    for _ in range(100):
        os.kill(pid, 0)
        time.sleep(0.1)
except Exception:
    pass
shutil.rmtree(h, ignore_errors=True)
print(json.dumps({{"removed": not os.path.exists(h)}}))
"""


class Job:
    def __init__(self, what: str, machine: str, title: str):
        self.id = secrets.token_hex(6)
        self.what, self.machine, self.title = what, machine, title
        self.steps: List[Dict[str, Any]] = []
        self.state = "running"
        self.error = ""
        self.started = time.time()
        self.ended: Optional[float] = None
        self.result: Dict[str, Any] = {}
        self.asking: Optional[Dict[str, Any]] = None     # what it asks the user now (the panel shows it)
        self._answer: Dict[str, Any] = {}
        self._answered = threading.Event()

    def ask(self, question: Dict[str, Any], wait: float = ASK_WAIT) -> Dict[str, Any]:
        """`question` put to the user, the job waiting -> their answer (`answered`). Invalid: none in `wait` s."""
        self._answer, self.asking = {}, {"id": secrets.token_hex(4), **question}
        self._answered.clear()
        try:
            if not self._answered.wait(wait):
                raise Invalid("no answer came in time")
            return dict(self._answer)
        finally:
            self.asking = None

    def answered(self, answer: Dict[str, Any]) -> None:
        self._answer = dict(answer)
        self._answered.set()

    def step(self, text: str) -> None:
        for s in self.steps:
            if s["state"] == "doing":
                s["state"] = "done"
        self.steps.append({"text": text, "state": "doing", "said": ""})

    def said(self, text: str) -> None:
        if self.steps:
            self.steps[-1]["said"] = text

    def end(self, error: str = "") -> None:
        for s in self.steps:
            if s["state"] == "doing":
                s["state"] = "failed" if error else "done"
        self.state = "failed" if error else "done"
        self.error = error
        self.ended = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "what": self.what, "machine": self.machine, "title": self.title, "state": self.state,
                "error": self.error, "steps": [dict(s) for s in self.steps], "started": self.started,
                "ended": self.ended, "result": dict(self.result),
                "asking": dict(self.asking) if self.asking else None}


def _text(form: Dict[str, Any], key: str) -> str:
    v = form.get(key)
    return v.strip() if isinstance(v, str) else ""


class Sandboxes:
    def __init__(self, calls: Any, runner: Any, kept: Kept, wait: Callable[[float], None] = time.sleep):
        self.calls, self.runner, self.kept, self.wait = calls, runner, kept, wait
        self.jobs: Dict[str, Job] = {}
        self.lock = threading.Lock()

    # -- what is there

    def listed(self) -> Dict[str, Dict[str, Any]]:
        return {str(m.get("name")): m for m in self.calls.machines_list() or [] if isinstance(m, dict)}

    def state(self) -> Dict[str, Any]:
        listed = self.listed()
        kept = self.kept.read()["machines"]
        out = []
        for name, m in listed.items():
            k = kept.get(name) or {}
            out.append({**{key: m.get(key) for key in ("name", "reach", "home", "state", "since", "why", "there")},
                        "local": name == R.LOCAL, "added_here": bool(k), "listed": True, **self._known(k)})
        for name, k in kept.items():
            if name not in listed:                         # (an add cut off, or a remove: still the app's to undo)
                out.append({"name": name, "reach": k.get("reach") or [], "home": k.get("home"), "state": "not added",
                            "since": None, "why": None, "there": None, "local": False, "added_here": True,
                            "listed": False, **self._known(k)})
        with self.lock:
            now = time.time()
            for jid in [j.id for j in self.jobs.values() if j.ended and now - j.ended > JOB_KEPT]:
                del self.jobs[jid]
            jobs = [j.to_dict() for j in sorted(self.jobs.values(), key=lambda j: j.started)]
        return {"machines": out, "jobs": jobs}

    @staticmethod
    def _known(k: Dict[str, Any]) -> Dict[str, Any]:
        return {key: k.get(key) for key in ("kind", "hostname", "python", "home_dir", "container", "copied", "added")
                if k.get(key) is not None}

    def transport(self, name: str, listed: Optional[Dict[str, Dict[str, Any]]] = None) -> R.Transport:
        """What runs a command on machine `name`: this Mac's none; one the app added, as it kept it; another, from its
        reach."""
        if name == R.LOCAL:
            return R.Transport([], False)
        k = self.kept.read()["machines"].get(name)
        if k and k.get("transport"):
            return R.Transport.of(k["transport"])
        m = (listed if listed is not None else self.listed()).get(name)
        if m is None:
            raise NotFound(f"{name}: no such machine")
        return R.transport_of(m.get("reach") or [])

    # -- jobs

    def _job(self, what: str, machine: str, title: str, work: Callable[[Job], None]) -> Dict[str, Any]:
        with self.lock:
            busy = [j for j in self.jobs.values() if j.machine == machine and j.state == "running"]
            if busy:
                raise Refused(f"{machine}: {busy[0].title.lower()} is not done yet")
            job = Job(what, machine, title)
            self.jobs[job.id] = job

        def go() -> None:
            try:
                work(job)
                job.end()
            except GalaxiaError as exc:
                job.end(str(exc))
            except Exception as exc:                       # noqa: BLE001 - said in the panel, and in the log
                traceback.print_exc()
                job.end(f"{type(exc).__name__}: {exc}")
        threading.Thread(target=go, name=f"sandboxes-{what}-{machine}", daemon=True).start()
        return job.to_dict()

    # -- adding a machine

    def add(self, form: Dict[str, Any]) -> Dict[str, Any]:
        """A machine added (module doc): what the form says checked now (Invalid), the rest a job."""
        listed = self.listed()
        kept = self.kept.read()["machines"]
        name = R.check_name(form.get("name"), taken=[*listed, *kept])
        kind = _text(form, "kind")
        home = _text(form, "home") or DEFAULT_HOME
        folder = _text(form, "folder")
        if folder:
            folder = os.path.abspath(os.path.expanduser(folder))
            if not os.path.isdir(folder):
                raise Invalid(f"{folder}: no such folder on this Mac")
        dest = _text(form, "dest")
        if dest and not dest.startswith("/"):
            raise Invalid(f"where to copy it: a full path there, not {dest!r}")
        if kind == "container":
            host = _text(form, "host") or R.LOCAL
            if host not in listed:
                raise Invalid(f"{host}: no such machine to run the container on")
            if (kept.get(host) or {}).get("kind") == "container":
                raise Invalid(f"{host} is a container itself: run the container on this Mac or on a server")
            if host != R.LOCAL and listed[host].get("state") != "reachable":
                raise Invalid(f"{host} is not reachable now")
            image = R.image_of(form)
            host_t = self.transport(host, listed)
            plan: Dict[str, Any] = {"host": host, "host_t": host_t, "image": image}
            title = f"Adding {name}, a container on {'this Mac' if host == R.LOCAL else host}"
        else:
            reach = R.reach_of(kind, form)
            plan = {"reach": reach, "transport": R.transport_of(reach, kind)}
            title = f"Adding {name}"
        return self._job("add", name, title,
                         lambda job: self._add(job, name, kind, home, folder, dest, form, plan))

    def _add(self, job: Job, name: str, kind: str, home: str, folder: str, dest: str, form: Dict[str, Any],
             plan: Dict[str, Any]) -> None:
        record: Dict[str, Any] = {"kind": kind, "home": home, "added": time.time(), "form": self._form_kept(kind, form)}
        started = False
        try:
            if kind == "container":
                host, host_t, image = plan["host"], plan["host_t"], plan["image"]
                cname = R.container_name(name)
                job.step(f"Starting a container from {image}")
                ran = self.runner.run(R.there(host_t, ["docker", "run", "-d", "--name", cname, "--label",
                                                       f"{LABEL}={name}", image, "sleep", "infinity"]),
                                      timeout=START_WAIT)
                if not ran.ok:
                    raise Invalid(f"Docker could not start it: {ran.said()}")
                started = True
                transport = R.container_transport(host_t, cname)
                reach = R.container_reach(host_t, cname)
                record.update({"reach": reach, "transport": transport.to_dict(),
                               "container": {"name": cname, "host": host, "transport": host_t.to_dict(),
                                             "image": image, "id": run.first_line(ran)[:12]}})
                self.kept.change(lambda d: d["machines"].__setitem__(name, dict(record)))
            else:
                reach, transport = plan["reach"], plan["transport"]
                record.update({"reach": reach, "transport": transport.to_dict()})
            job.step("Checking Python there")
            info = run.probe(self.runner, reach, home)
            job.said(f"Python {info['python']} on {info['hostname']}")
            record.update({"hostname": info["hostname"], "python": info["python"], "home_dir": info["home_dir"],
                           "made_home": not info["existed"]})
            to = None
            if folder:
                to = self._copy_to(job, name, transport, folder, dest or posixpath.join(
                    info["home_dir"], os.path.basename(folder.rstrip("/")) or "work"))
            if folder and to:
                job.step(f"Copying {folder}")
                copied = copying.copy_in(self.runner, transport, folder, to)
                job.said(f"{copied['files']} files ({_size(copied['bytes'])}) to {to}"
                         + (", as git sees them" if copied["how"] == "git" else ""))
                record["copied"] = copied
            job.step("Adding it to Galaxia")
            self.calls.machines_add(name, reach, home)
            self.kept.change(lambda d: d["machines"].__setitem__(name, dict(record)))
            job.result = {"machine": name, "folder": (record.get("copied") or {}).get("to") or info["home_dir"]}
        except BaseException:
            if started:                                     # (a container it started, for nothing: deleted)
                self._delete_container(record["container"], name)
                self.kept.change(lambda d: d["machines"].pop(name, None))
            raise
        job.step("Connecting")
        deadline = time.time() + CONNECT_WAIT
        while True:
            m = self.listed().get(name) or {}
            if m.get("state") == "reachable":
                job.said(f"connected: Galaxia's folder there is {m.get('there') or home}")
                return
            if time.time() >= deadline:
                job.said(f"still connecting{': ' + str(m.get('why')) if m.get('why') else ''} -- see its state above")
                return
            self.wait(1.0)

    def _copy_to(self, job: Job, name: str, transport: R.Transport, folder: str, to: str) -> Optional[str]:
        """Where `folder` is copied on machine `name`: `to` -- or, where something is there already, what the user
        says (the job asks): into it, another folder (asked again if that is there too), or no copy (None)."""
        while self._is_there(transport, to):
            job.step(f"Asking where to copy it: {to} is there already")
            said = job.ask({"kind": "folder_there", "folder": to, "machine": name, "from": folder})
            if said.get("choice") == "into":
                job.said(f"into {to}")
                return to
            if said.get("choice") == "skip":
                job.said("not copied")
                return None
            to = str(said.get("folder") or "")
            job.said(f"to {to}")
        return to

    def _is_there(self, transport: R.Transport, path: str) -> bool:
        """Whether something is at `path` on the transport's machine. Invalid: it could not be asked."""
        ran = self.runner.run(R.there(transport, ["sh", "-c", THERE, "sh", path]), timeout=run.PROBE_WAIT)
        if not ran.ok:
            raise Invalid(f"whether {path} is there could not be asked: {ran.said()}")
        return run.first_line(ran) == "there"

    def answer(self, form: Dict[str, Any]) -> Dict[str, Any]:
        """The user's answer to what a job asks now (its `asking`): {job, choice (CHOICES), folder: another one's full
        path there, for "other"} -> the job."""
        jid, choice = _text(form, "job"), _text(form, "choice")
        with self.lock:
            job = self.jobs.get(jid)
        if job is None or job.asking is None:
            raise NotFound(f"{jid or 'which job?'}: no job asks anything now")
        if choice not in CHOICES:
            raise Invalid(f"the answer: one of {', '.join(CHOICES)}")
        said: Dict[str, Any] = {"choice": choice}
        if choice == "other":
            folder = _text(form, "folder")
            if not folder.startswith("/"):
                raise Invalid(f"where to copy it: a full path there, not {folder!r}")
            said["folder"] = posixpath.normpath(folder)
        job.answered(said)
        return job.to_dict()

    @staticmethod
    def _form_kept(kind: str, form: Dict[str, Any]) -> Dict[str, Any]:
        """What of the form is kept, to show: no secret is in it (a key is a path to the user's own file)."""
        keys = {"ssh": ("host", "user", "key", "port"), "gcloud": ("zone", "instance", "project"),
                "container": ("image", "host"), "command": ("command",)}.get(kind, ())
        return {k: _text(form, k) for k in keys if _text(form, k)}

    # -- removing one

    def remove(self, name: str) -> Dict[str, Any]:
        k = self.kept.read()["machines"].get(name)
        if not k:
            raise Refused(f"Sandboxes did not add {name}, so it leaves it as it is "
                          f"(`galaxia machines remove {name}` takes it off)")
        return self._job("remove", name, f"Removing {name}", lambda job: self._remove(job, name, k))

    def _remove(self, job: Job, name: str, k: Dict[str, Any]) -> None:
        windows = {i: w for i, w in self.kept.read()["windows"].items() if w.get("machine") == name}
        if windows:
            job.step(f"Closing its {_plural(len(windows), 'executor window')}")
            for i, w in windows.items():
                try:
                    self.calls.apps_close(str(w.get("group") or ""), i)
                except NotFound:
                    pass                                    # (closed already)
                self.kept.change(lambda d, i=i: d["windows"].pop(i, None))
        if name in self.listed():
            job.step("Taking it off Galaxia's list")
            self.calls.machines_remove(name)
        if k.get("container"):
            job.step(f"Deleting the container {k['container'].get('name')}")
            job.said(self._delete_container(k["container"], name))
        elif k.get("made_home") and k.get("reach"):
            job.step(f"Stopping Galaxia there and deleting {k.get('home') or DEFAULT_HOME}")
            ran = self.runner.run(list(k["reach"]) + ["-"],
                                  STOP_GALAXIA.format(home=k.get("home") or DEFAULT_HOME).encode(), run.PROBE_WAIT)
            if not ran.ok:
                raise Invalid(f"Galaxia's folder there could not be deleted: {ran.said()}")
        if (k.get("copied") or {}).get("to") and not k.get("container"):
            job.step(f"The copied folder {k['copied']['to']} stays on {name}")
        self.kept.change(lambda d: d["machines"].pop(name, None))

    def _delete_container(self, c: Dict[str, Any], name: str) -> str:
        """Container `c` (as kept) deleted -- if it carries the app's label for `name` -> what was done."""
        host_t = R.Transport.of(c.get("transport"))
        cname = str(c.get("name") or "")
        if not cname.startswith(R.CONTAINER_PREFIX):
            return f"{cname}: not one Sandboxes names, left"
        ran = self.runner.run(R.there(host_t, ["docker", "inspect", "-f",
                                               '{{index .Config.Labels "' + LABEL + '"}}', cname]), timeout=120)
        if not ran.ok:
            if "no such" in ran.said().lower():
                return f"{cname} was gone already"
            raise Invalid(f"Docker could not be asked about {cname}: {ran.said()}")
        if run.first_line(ran) != name:
            return f"{cname} is not the one Sandboxes started, so it was left"
        ran = self.runner.run(R.there(host_t, ["docker", "rm", "-f", cname]), timeout=300)
        if not ran.ok:
            raise Invalid(f"Docker could not delete {cname}: {ran.said()}")
        return f"{cname} deleted"

    # -- a task's commands run on a machine

    def run_here(self, form: Dict[str, Any]) -> Dict[str, Any]:
        group = _text(form, "group")
        if not group:
            raise Invalid("the group: required")
        task = form.get("task")
        actor = _text(form, "actor")
        if not (isinstance(task, int) and not isinstance(task, bool)) and not actor:
            raise Invalid("which task: a task's number, or an actor on its own")
        machine = _text(form, "machine") or R.LOCAL
        folder = _text(form, "folder")
        if not folder.startswith("/"):
            raise Invalid(f"the folder: a full path on {machine}, not {folder!r}")
        folder = posixpath.normpath(folder)
        listed = self.listed()
        m = listed.get(machine)
        if m is None:
            raise Invalid(f"{machine}: no such machine")
        if machine != R.LOCAL and m.get("state") != "reachable":
            raise Invalid(f"{machine} is not reachable now")
        if machine == R.LOCAL and not os.path.isdir(folder):
            raise Invalid(f"{folder}: no such folder on this Mac")
        replace = _text(form, "replace")
        transport = self.transport(machine, listed)
        where = "this Mac" if machine == R.LOCAL else machine
        return self._job("run", machine, f"Running a task's commands on {where}",
                         lambda job: self._run_here(job, group, task if isinstance(task, int) else None, actor,
                                                    machine, folder, replace, transport))

    def _run_here(self, job: Job, group: str, task: Optional[int], actor: str, machine: str, folder: str,
                  replace: str, transport: R.Transport) -> None:
        if machine != R.LOCAL:
            job.step(f"Making {folder} there, if it is missing")
            ran = self.runner.run(R.there(transport, ["mkdir", "-p", folder]), timeout=run.PROBE_WAIT)
            if not ran.ok:
                raise Invalid(f"{folder} could not be made there: {ran.said()}")
            job.step(f"Putting the executor on {machine}")
            self.calls.apps_place(EXECUTOR, machine)
        before = {str(i.get("id")) for i in self.calls.apps_instances(group)}
        job.step(f"Opening an executor at {folder}")
        inst = self.calls.apps_open(EXECUTOR, group, folder, None if machine == R.LOCAL else machine)
        iid = str(inst.get("id"))
        if iid not in before:
            self.kept.change(lambda d: d["windows"].__setitem__(iid, {"group": group, "machine": machine,
                                                                      "folder": folder, "opened": time.time()}))
        job.step("Putting it in the task")
        item = f"app:{iid}"
        if task is not None:
            self.calls.tree_move(f"task:{task}", [item], group)
        else:
            got = self.calls.tree_task(group, [actor, item]) or {}
            task = got.get("task") if isinstance(got.get("task"), int) else task
        if replace and replace != iid:
            job.step("Closing the executor it had before")
            try:
                self.calls.apps_close(group, replace)
            except NotFound:
                pass
            self.kept.change(lambda d: d["windows"].pop(replace, None))
        job.said("Agents in the task run their commands here from their next start")
        job.result = {"instance": iid, "group": group, "task": task, "machine": machine, "folder": folder}

    def back_here(self, group: str, instance: str) -> None:
        """A task's executor window closed (the user's word): its agents' commands back on this Mac."""
        if not group or not instance:
            raise Invalid("which executor: {group, instance}")
        try:
            self.calls.apps_close(group, instance)
        except NotFound:
            pass
        self.kept.change(lambda d: d["windows"].pop(instance, None))


def task_link(group: str, task: str) -> str:
    """The link to the panel's place for a task ("t<n>" of group `group`): where its machine is picked."""
    return f"ag://sandboxes/task/{quote(group, safe='')}/{quote(task, safe='')}"


def _size(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} bytes"


def _plural(n: int, what: str) -> str:
    return f"{n} {what}" if n == 1 else f"{n} {what}s"
