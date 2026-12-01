"""`galaxia <harness> ...` and `galaxia attach <agent>`: your terminal attached to an agent Galaxia runs (DESIGN.md, "Steps
16-21", 3.5, "Start from a terminal"). It connects to AgentAPI (the home's agent service, run/galaxia.sock), starts the
agent -- in the group `--group` names, else [start] group's -- and attaches: what you type goes to the agent service
(`type`: never straight to the supervisor, so held stop keys and the paste-then-Enter order apply), what the agent's
terminal prints comes back (`output_after`), your terminal's size is its (`resize`). The agent runs in the supervisor's
terminal, not this one: closing your terminal (or this process ending: a hang-up, Ctrl-\\ to quit) detaches, and the
agent goes on -- in the Sidebar, in Chat, and for `galaxia attach <agent>` again.

    attach(agent)                 this terminal attached to the agent -> 0 when detached
    start(harness, args, group)   the agent started through AgentAPI -> its id
    main(argv)                    `galaxia attach <agent>`

DETACH_KEY: a key that detaches while the terminal stays open is the user's choice still (DESIGN.md, "Steps 16-21",
7: choice 4): none is bound until it is made -- every key goes to the agent.
"""

import os
import select
import signal
import sys
import termios
import threading
import tty
from typing import List, Optional

#: The key that would detach without closing the terminal: WAITING FOR THE USER'S CHOICE (DESIGN.md, "Steps 16-21",
#: 7, choice 4). None: no key is bound -- closing the terminal detaches.
DETACH_KEY: Optional[bytes] = None
POLL = 0.5                              # how long one `output_after` waits for output


def _api():
    """AgentAPI over the home's agent service's socket: the one running (never started here: `galaxia start` runs it)."""
    from galaxia.agents.api import client, where
    return client.SocketAgentAPI(where.home(), live_updates=False, start=False)


def start(harness: str, args: List[str], group: Optional[str], cwd: str) -> str:
    """The agent started through AgentAPI, in a terminal the supervisor holds -> its id."""
    from galaxia.agents.api.types import StartSpec
    api = _api()
    spec = StartSpec(group=group or "", cwd=cwd, harness=harness)
    if args:
        spec.message = " ".join(args)
    return api.start(spec).agent


def attach(agent: str) -> int:
    """This terminal attached to `agent` until it is closed (module doc) -> 0."""
    api = _api()
    stdin, stdout = sys.stdin.fileno(), sys.stdout.fileno()
    tty_in = os.isatty(stdin)
    saved = termios.tcgetattr(stdin) if tty_in else None
    done = threading.Event()

    def resize(*_):
        try:
            cols, rows = os.get_terminal_size(stdout)
            api.resize(agent, cols, rows)
        except OSError:
            pass

    def output():
        since = 0
        while not done.is_set():
            try:
                printed = api.output_after(agent, since, wait=POLL)
            except Exception:  # noqa: BLE001 - the agent service gone: detached
                done.set()
                return
            if printed is None:                            # no terminal (a headless agent, or one ended)
                done.set()
                return
            data, since, _from_back, code = printed[0], printed[1], printed[2], printed[3]
            if data:
                os.write(stdout, data if isinstance(data, bytes) else str(data).encode())
            if code is not None:                           # its process ended
                done.set()
                return

    for sig in (signal.SIGHUP, signal.SIGTERM):           # the terminal closed: detach, the agent goes on
        signal.signal(sig, lambda *_: done.set())
    signal.signal(signal.SIGWINCH, resize)
    try:
        if tty_in:
            tty.setraw(stdin)
        resize()
        threading.Thread(target=output, name="attach-output", daemon=True).start()
        while not done.is_set():
            ready, _, _ = select.select([stdin], [], [], POLL)
            if not ready:
                continue
            data = os.read(stdin, 4096)
            if not data:                                   # end of input: the terminal is gone
                break
            if DETACH_KEY is not None and data == DETACH_KEY:
                break
            api.type(agent, data)
    finally:
        done.set()
        if saved is not None:
            termios.tcsetattr(stdin, termios.TCSADRAIN, saved)
    print(f"\r\ngalaxia: detached from {agent}; it goes on running (galaxia attach {agent})", file=sys.stderr)
    return 0


def main(argv: List[str]) -> int:
    if len(argv) != 1 or argv[0].startswith("-"):
        print("usage: galaxia attach <agent>", file=sys.stderr)
        return 2
    return attach(argv[0])
