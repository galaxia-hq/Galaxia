"""Core's declared processes (DESIGN.md, "Step 22", "How it runs: `utils/rpc` and `core/services`"): each layer
declares the services it runs -- a Service, with a Pool of workers behind a front where one process is not enough --
and the one-off Jobs it hands out, and this package runs them through the home's supervisor, from one place: the
supervisor's spec made once (running.py's `spec`), started unless it runs, waited for until it answers (`ensure`),
listed with its pool's workers and its jobs (`status`). Standard library, galaxia.core and galaxia.utils alone.

    declared.py    Service, Pool, Job; socket_path
    running.py     environment, spec, ensure, start_all, stop, status, run_job, job_done
    process.py     a service's own process: `main(interface, handlers, ...)`, from its module's __main__
    front.py       a pool's front: `python -P -m galaxia.core.services.front`, started by `ensure`

Nothing uses it yet (step 22.1): the log service, the agent service, the context service and the rest move onto it
in 22.2 and 22.3, replacing the five `ensure`s written by hand.
"""

from .declared import Job, Pool, Service, socket_path, worker_name, worker_socket
from .running import (Ensured, JobRun, Running, ensure, environment, in_order, job_done, run_job, spec, start_all,
                      status, stop)

__all__ = ["Job", "Pool", "Service", "socket_path", "worker_name", "worker_socket", "Ensured", "JobRun", "Running",
           "ensure", "environment", "in_order", "job_done", "run_job", "spec", "start_all", "status", "stop"]
