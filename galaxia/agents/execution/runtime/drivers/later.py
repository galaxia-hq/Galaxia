"""A process that becomes an agent's harness once the platform has launched it: started first, so that the launch knows
the process the harness will run as (its pid: the run's id in its hook's URL, the process its session is claimed for)
and so that what a launch takes -- Claude Code's /context probe, codex's catalog, a hook server's start -- is not waited
for before the agent's terminal is there (galaxia/agents/execution/harnesses/launching.py). Its terminal or pipes are already the
harness's: what is typed in meanwhile waits there for it.

    python -I -S later.py <fd>

It reads the launch from `fd` -- JSON, {"argv", "env"}, or {"error"} -- to its end, then execs `argv` in `env` (the
same process: its pid is the harness's), or, given an error, says it ("ag: <error>", on its stderr: its terminal, or
its agent's log) and exits 1. Nothing to read (the platform gone before the launch was done): it exits 0. Standard
library only, and no site: it is the first thing of the harness's process."""

import json
import os
import sys
import time
from typing import Any, Dict, List

SAID = 0.2                               # how long a launch that failed waits, once it has said why, before it ends


def main(fd: int) -> int:
    chunks: List[bytes] = []
    while True:
        try:
            got = os.read(fd, 1 << 16)
        except InterruptedError:
            continue
        if not got:
            break
        chunks.append(got)
    os.close(fd)
    if not chunks:
        return 0
    launch = json.loads(b"".join(chunks))
    if launch.get("error"):
        os.write(2, f"ag: {launch['error']}\r\n".encode("utf-8", "replace"))
        time.sleep(SAID)                 # read before it ends: a terminal's last words can go with it (macOS)
        return int(launch.get("code") or 1)
    try:
        os.execvpe(launch["argv"][0], launch["argv"], launch["env"])
    except OSError as exc:
        os.write(2, f"ag: could not run {launch['argv'][0]}: {exc}\r\n".encode("utf-8", "replace"))
    return 127


class Later:
    """The platform's side of a process that waits for its launch (module doc): `argv` starts it (in a terminal, or
    with pipes, `fd` its own: kept open in it, and only in it), then `go` or `fail` once the launch is done."""

    def __init__(self):
        self.fd, self._write = os.pipe()             # neither is inherited but where asked (`fd`, in its child alone)
        self._sent = False

    @property
    def argv(self) -> List[str]:
        return [sys.executable, "-I", "-S", os.path.abspath(__file__), str(self.fd)]

    @staticmethod
    def env() -> Dict[str, str]:
        """What it runs in until its launch: only what finds this Python's libraries, nothing of the agent's."""
        return {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TMPDIR", "SYSTEMROOT")}

    def started(self) -> None:
        """Once it runs: its end of the pipe closed here."""
        try:
            os.close(self.fd)
        except OSError:
            pass

    def go(self, argv: List[str], env: Dict[str, str]) -> None:
        """It execs `argv` in `env`."""
        self._send({"argv": list(argv), "env": dict(env)})

    def fail(self, error: str, code: int = 1) -> None:
        """It says `error` and exits `code`."""
        self._send({"error": error, "code": code})

    def drop(self) -> None:
        """It exits with nothing run (its terminal closed before its launch was done)."""
        if not self._sent:
            self._sent = True
            try:
                os.close(self._write)
            except OSError:
                pass

    def _send(self, launch: Dict[str, Any]) -> None:
        if self._sent:
            return
        self._sent = True
        data = json.dumps(launch).encode()
        try:
            while data:
                data = data[os.write(self._write, data):]
        except OSError:                              # it is gone: closed, or killed, before its launch was done
            pass
        finally:
            try:
                os.close(self._write)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1])))
