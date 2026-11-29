"""What the layout costs the reader as they move around the screen (DESIGN.md, "Step 12: the plan"), measured in Chrome
on several checkouts side by side -- each its own platform on the browser tests' home (tests/web_home.py --serve), its
page as that checkout built it -- a round of each in turn, each round a browser of its own: a screen tab pressed to the
first frame showing the other tab's actor in Chat's frame; each move of the bar between two panes side by side to the
first frame with the page's own pane at its new width; the page's own JS heap once settled. Needs each page built; run
by hand, not by the suite:

    python tests/probe/layout_speed.py out.json --side main=<checkout> --side step1=<checkout> ...
                                        [--rounds N] [--port P]

Measured for step 12's phases: DESIGN.md, "Step 12: the plan"."""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from panel_start_speed import serve  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--side", action="append", required=True, metavar="NAME=CHECKOUT",
                    help="a checkout measured (its page built), by the name its numbers go under")
    ap.add_argument("--rounds", type=int, default=9)
    ap.add_argument("--port", type=int, default=35040, help="the first side's; each next one's 5 more")
    a = ap.parse_args()
    sides = [s.split("=", 1) for s in a.side]
    procs = []
    try:
        urls = {}
        for i, (name, checkout) in enumerate(sides):
            procs.append(serve(os.path.abspath(checkout), a.port + 5 * i))
            urls[name] = f"http://127.0.0.1:{a.port + 5 * i}/"
        env = {**os.environ, "SIDES": json.dumps(urls), "OUT": a.out, "ROUNDS": str(a.rounds)}
        return subprocess.run(["node", os.path.join(HERE, "layout_speed.mjs")],
                              cwd=os.path.join(W, "frontend/compositor"), env=env).returncode
    finally:
        for p in procs:
            p.terminate()                   # serve.py stops its platform and daemon, and removes its home
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    sys.exit(main())
