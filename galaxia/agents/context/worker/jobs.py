"""FORWARDER, for one release (step 22.2): a context server's worker of before started a policy's job by this path
(`python -P -m galaxia.agents.context.worker.jobs --factory ... --group ... --job ... --id ...`), and one still running
from before an update starts its jobs so. The job is galaxia/agents/context/jobs.py's, with the same arguments."""

import sys

if __name__ == "__main__":
    from galaxia.agents.context.jobs import main
    sys.exit(main())
