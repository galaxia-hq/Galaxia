"""A policy's background job (DESIGN.md, step 22: "the context service's jobs"): run one policy method, then exit;
how one is started (`start`); and `PolicyJobs`, the `galaxia.agents.context.interface.Jobs` a policy is given to start
one without knowing how.

    python3 -P -m galaxia.agents.context.jobs --factory MODULE:CALLABLE --group S --job NAME --id N
        [--properties JSON] [--path DIR ...]

A read must return quickly, but analysing a long history takes minutes of model calls, so a policy starts this
process (`start`) and goes on. Where the process that starts it was started by the home's supervisor with a token of
its own -- the context service's workers are -- the job is the supervisor's (core/services' `run_job`, the context
service's JOBS: `galaxia status` lists it as it runs; its exit status collected once it ends; its output in the home's
logs/jobs/<its name>.log); elsewhere (a test, a command run outside the platform) it is a process of its own, detached,
its output in the same log. It runs from the checkout's root, which is first on its PYTHONPATH, with `-P`: the galaxia
it imports is this one, whatever the caller's PYTHONPATH and working directory.

The factory is how the job gets the SAME policy the caller runs -- its format, model client, config and tokenizer --
which the package cannot know. It is imported (with each --path on sys.path) and called with the group if it takes an
argument, else with none; it returns a context manager (with `.policy` leading to the policy). The job decides nothing:
it calls `policy.<job>(gatherer, properties, id)` -- the properties the policy started the job with. What a job does,
and what follows from its result, is the policy's method -- what a failed job leaves behind too (a claim released, a
verdict recorded), which the method records itself before it raises. The job only logs the failure.
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import traceback
from typing import Any, Dict, List, Optional, Sequence

from galaxia.agents.context.interface.store import Jobs

from .diagnostics import warn
from .imports import call, load_factory
from .llm.calllog import JOB_ENV

#: The folder that holds galaxia/ (this file is <it>/galaxia/agents/context/jobs.py): first on a job's PYTHONPATH.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RUN = "galaxia.agents.context.jobs"

_supervisor: Any = None
_lock = threading.Lock()


def args_of(gatherer_id: str, properties: Optional[Dict[str, Any]], job: str, job_id: int, *, factory: str,
            paths: Sequence[str] = ()) -> List[str]:
    """The job's arguments: run the policy method `job` for `job_id` (a build id, or the row id of the message to check)
    on `gatherer_id`, with `properties`, getting the policy from `factory` ("module:callable"), with each of `paths` on
    sys.path."""
    out = ["--factory", factory, "--group", gatherer_id, "--job", job, "--id", str(job_id)]
    if properties:
        out += ["--properties", json.dumps(properties)]
    for path in paths:
        out += ["--path", path]
    return out


def command(gatherer_id: str, properties: Optional[Dict[str, Any]], job: str, job_id: int, *, factory: str,
            paths: Sequence[str] = ()) -> List[str]:
    """The job's command line, as a process of its own runs it."""
    return [sys.executable, "-P", "-m", RUN, *args_of(gatherer_id, properties, job, job_id, factory=factory,
                                                     paths=paths)]


def _client() -> Any:
    """This process's client of the supervisor that started it with a token of its own; None where none did."""
    global _supervisor
    from galaxia.core.clients import supervisor as sv
    with _lock:
        if _supervisor is not None and _supervisor.lost is None:
            return _supervisor
        found = sv.supervised()
        _supervisor = sv.Client(*found) if found is not None else None
        return _supervisor


def log_of(job: str, home: str) -> str:
    """Where a job's output goes: the home's logs/jobs/<its name>.log (the context service's JOBS)."""
    from galaxia.core import home as homes
    from . import service
    return os.path.join(homes.logs(home), "jobs", service.job(job).log_name)


def start(gatherer_id: str, properties: Optional[Dict[str, Any]], job: str, job_id: int, *, factory: str,
          paths: Sequence[str] = (), home: Optional[str] = None) -> str:
    """The job started (module doc), not waited for: through the supervisor where this process has one, else a process
    of its own. What it is ("job.<name>...", the supervisor's; "pid N" of its own). OSError: it could not be started."""
    from galaxia.core import home as homes
    from galaxia.core.services import run_job
    from . import service
    home = home or homes.galaxia_home()
    given = args_of(gatherer_id, properties, job, job_id, factory=factory, paths=paths)
    client = _client()
    if client is not None:
        try:
            run = run_job(service.job(job), given, home, client, wait=0, cwd=REPO)
        except Exception as exc:  # noqa: BLE001 - the supervisor refused it, or is gone: a process of its own
            warn(f"{job} {job_id} for {gatherer_id}: not started through the supervisor ({exc!r}); started alone")
        else:
            threading.Thread(target=_collect, args=(client, run), name=f"job-{run.name}", daemon=True).start()
            return run.name
    return f"pid {spawn(gatherer_id, properties, job, job_id, factory=factory, paths=paths, home=home)}"


def _collect(client: Any, run: Any) -> None:
    from galaxia.core.services import job_done
    try:
        job_done(client, run)
    except Exception:  # noqa: BLE001 - the supervisor gone: its jobs with it
        pass


def spawn(gatherer_id: str, properties: Optional[Dict[str, Any]], job: str, job_id: int, *, factory: str,
          paths: Sequence[str] = (), home: Optional[str] = None) -> int:
    """The job as a process of its own, detached from the caller, which does not wait: its pid. Its output in the
    home's logs/jobs/. OSError if it cannot be started."""
    from galaxia.core import home as homes
    log = log_of(job, home or homes.galaxia_home())
    os.makedirs(os.path.dirname(log), exist_ok=True)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([REPO] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep)
                                                  if p and p != REPO])
    with open(log, "a", encoding="utf-8") as out:
        proc = subprocess.Popen(command(gatherer_id, properties, job, job_id, factory=factory, paths=paths), cwd=REPO,
                                env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                start_new_session=True)
    return proc.pid


class PolicyJobs(Jobs):
    """`galaxia.agents.context.interface.Jobs`, as the context side gives a policy: each job started (`start`), getting
    the same policy from `factory` (the home's `manager`, with `paths` on sys.path) and calling its method of the job's
    name."""

    def __init__(self, factory: str, paths: Sequence[str] = ()):
        self.factory, self.paths = factory, list(paths)

    def start(self, gatherer_id: str, properties: Optional[Dict[str, Any]], job: str, job_id: int) -> None:
        start(gatherer_id, properties, job, job_id, factory=self.factory, paths=self.paths)


def unwrap(manager: Any) -> Any:
    """The policy inside whatever the factory returned: through a manager's `.policy`."""
    while hasattr(manager, "policy"):
        manager = manager.policy
    return manager


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m galaxia.agents.context.jobs")
    ap.add_argument("--factory", required=True)
    ap.add_argument("--group", dest="gatherer", required=True)
    ap.add_argument("--job", required=True, help="the policy method to run")
    ap.add_argument("--id", type=int, required=True, help="what it runs on: a build id, or a row id")
    ap.add_argument("--properties", type=json.loads, default={}, help="the job's properties, as a JSON object")
    ap.add_argument("--path", action="append", default=[])
    args = ap.parse_args(argv)
    os.environ[JOB_ENV] = json.dumps({"gatherer": args.gatherer, "job": args.job, "id": args.id,
                                      "properties": args.properties})    # named on its model calls (CallLog)
    try:
        policy = unwrap(call(load_factory(args.factory, args.path), args.gatherer))      # a factory may take the group
        if getattr(policy, "gatherers", None) is None:
            raise RuntimeError(f"{args.factory} gave a policy with no `gatherers` to open the gatherer with: "
                               f"return a manager (galaxia.agents.context.manager.Manager), which gives it one")
        result = getattr(policy, args.job)(args.gatherer, args.properties, args.id)
        warn(f"{args.job} {args.id} for {args.gatherer} {args.properties}: {result!r}"[:300])
        return 0
    except Exception as exc:  # noqa: BLE001 - the job recorded what its failure leaves behind; logged here
        traceback.print_exc()
        warn(f"{args.job} {args.id} for {args.gatherer} failed: {exc!r}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
