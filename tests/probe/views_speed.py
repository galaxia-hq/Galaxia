"""What the reader feels of the agent pane's views (DESIGN.md, "The end", step 4a: History, Details, Messages and the
Transcript ported to the page's `galaxia`), measured in Chrome on two checkouts side by side -- each its own dashboard
on the browser tests' home (tests/web_home.py --serve: the Claude Code and Codex actors of recorded sessions), its
page as that checkout built it -- a round of each in turn, from a fresh page load: an actor's pane first opened (a
click on its row to its Chat drawn), the other actor switched to and back, Details opened (to its Actor part, which
needs the agent's detail), History opened (to its rows) and switched to the other actor (to its turns), the Transcript
and Messages opened from Details. Each timed in the page, from the press to the first frame that shows it.
Needs both pages built and Chrome; run by hand, not by the suite:

    python tests/probe/views_speed.py out.json --before <checkout> [--rounds N]

Measured 2026-11-25 (step 4a): see DESIGN.md, "The end", step 4's as built."""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.dirname(os.path.dirname(HERE))


def serve(checkout: str, port: int) -> subprocess.Popen:
    """`checkout`'s dashboard on the browser tests' home at `port`, until stopped."""
    env = {k: v for k, v in os.environ.items() if k not in ("AG_DASHBOARD", "AG_ACTOR")}
    env["PYTHONPATH"] = os.pathsep.join([checkout, os.path.join(checkout, "application_layer/interface"),
                                         os.path.join(checkout, "application_layer/sdk")])
    proc = subprocess.Popen([sys.executable, os.path.join(checkout, "tests/web_home.py"), "--serve", str(port)],
                            cwd=checkout, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    end = time.time() + 120
    while time.time() < end:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home", timeout=2).read()
            return proc
        except OSError:
            time.sleep(0.5)
    proc.kill()
    raise SystemExit(f"{checkout}: no dashboard at {port}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--before", required=True, help="the checkout to compare with (its page built)")
    ap.add_argument("--rounds", type=int, default=7)
    ap.add_argument("--port", type=int, default=53940, help="the before's; the after's 5 more")
    a = ap.parse_args()
    procs = [serve(a.before, a.port), serve(W, a.port + 5)]
    try:
        env = {**os.environ, "BEFORE": f"http://127.0.0.1:{a.port}/", "AFTER": f"http://127.0.0.1:{a.port + 5}/",
               "OUT": a.out, "ROUNDS": str(a.rounds)}
        return subprocess.run(["node", os.path.join(HERE, "views_speed.mjs")], cwd=os.path.join(W, "frontend/compositor"),
                              env=env).returncode
    finally:
        for p in procs:
            p.terminate()                   # serve.py stops its dashboard and daemon, and removes its home
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    sys.exit(main())
