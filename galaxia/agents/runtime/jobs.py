"""The group's model asked, in the background, as a job (AgentAPI's `complete`, `job`, `stop_job`): the prompt the
caller made given to the model ag's policies name ([context.model]), through ag's command (`ag home complete`) as the
runtime runs ag for everything else, never imported -- the call logged with the group's others, and put to the group,
and to one of its agents where the caller names one. What becomes of its answer is the caller's.

    complete(group, prompt, system, purpose, agent)   the job (the model's Job), as it is given: its id, group,
                                         purpose, agent, prompt_tokens (its prompt's characters / 4), running, model,
                                         output, error, finished; its answer in it once it is over
    job(job_id, wait)                    the job as it is once it is over, or `wait` seconds have passed; None: no such
                                         job, or one over so long ago it was let go (JOBS_KEPT)
    stop_job(job_id)                     its process stopped, if it runs: its answer then says so ("stopped")
"""

import dataclasses
import json
import os
import signal
import subprocess
import threading
import time
import uuid
from typing import Any, Dict, Optional

from galaxia.agents.model.job import Job
from galaxia.agents.model.agent import GroupId

from . import sessions

TIMEOUT = 900               # seconds the model has to answer
JOBS_KEPT = 100             # the most jobs over that `job` still answers for (the oldest let go first)
_lock = threading.Lock()
_jobs: Dict[str, Job] = {}                     # each job by its id: what its model is given; once over, its answer
_over: Dict[str, threading.Event] = {}         # each running job's: set as it ends
_procs: Dict[str, "subprocess.Popen[str]"] = {}   # each running job's `ag home complete`


def complete(group: GroupId, prompt: str, system: str, purpose: str = "complete", agent: Optional[str] = None) -> Job:
    job = Job(id=uuid.uuid4().hex[:12], group=group, purpose=purpose, agent=agent, prompt_tokens=len(prompt) // 4)
    with _lock:
        _jobs[job.id], _over[job.id] = job, threading.Event()
    threading.Thread(target=_run, args=(dataclasses.replace(job), system, prompt), daemon=True).start()
    return dataclasses.replace(job)


def _run(job: Job, system: str, prompt: str) -> None:
    """The job: `ag home complete` with the prompt on its input, its answer put in the job."""
    ag_job = {"gatherer": job.group, "job": job.purpose, "id": job.id,
              "properties": {"channel": job.agent} if job.agent else {}}
    out, err = "", ""
    try:
        argv = [*sessions.home_command(), "complete", "--purpose", job.purpose,
                "--system", system, "--timeout", str(TIMEOUT), "--json"]
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                env={**sessions.agent_env(), "GALAXIA_JOB": json.dumps(ag_job)}, start_new_session=True)
        with _lock:
            _procs[job.id] = proc
        try:
            out, err = proc.communicate(prompt, timeout=TIMEOUT + 60)
        except subprocess.TimeoutExpired:
            _kill(proc)
            out, err = proc.communicate()
            err = f"no answer within {TIMEOUT}s"
        try:
            answer: Dict[str, Any] = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
        except ValueError:
            answer = {}
        job.model = answer.get("model") or ""
        job.output = answer.get("text") or ""
        job.error = answer.get("error") or ("" if job.output else (err.strip()[-600:] or
                                                                    f"ag exited {proc.returncode}"))
        if proc.returncode and proc.returncode < 0:
            job.error = "stopped"
    except (OSError, sessions.SessionError) as exc:
        job.error = f"could not run ag: {exc}"
    finally:
        with _lock:
            _procs.pop(job.id, None)
    job.running, job.finished = False, time.time()
    with _lock:
        _jobs[job.id] = job
        over = _over.pop(job.id, None)
        ended = [i for i, j in _jobs.items() if not j.running]
        for i in ended[:-JOBS_KEPT]:
            del _jobs[i]
    if over is not None:
        over.set()


def job(job_id: str, wait: float = 0) -> Optional[Job]:
    with _lock:
        over = _over.get(job_id)
    if over is not None and wait > 0:
        over.wait(wait)
    with _lock:
        got = _jobs.get(job_id)
        return dataclasses.replace(got) if got is not None else None


def stop_job(job_id: str) -> None:
    with _lock:
        proc = _procs.get(job_id)
    if proc is not None:
        _kill(proc)


def _kill(proc: "subprocess.Popen[str]") -> None:
    """The job's process and every one it started (the model's CLI): its own session's group."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (OSError, AttributeError):
        try:
            proc.kill()
        except OSError:
            pass
