"""warn(): a line to stderr -- where a background job's output goes."""

import sys


def warn(message: str) -> None:
    print(f"[galaxia.agents.context.policies] {message}", file=sys.stderr, flush=True)
