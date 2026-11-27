"""Whether a busy app's panel slows the page and Chat (DESIGN.md, "The end": every app's panel a frame on its own
origin -- one renderer main thread for all of them, or a process each): on several checkouts, each its own dashboard on
the browser tests' home, its page loaded with the Sidebar's frame (`?sidebar`) in each engine asked, with and without
that frame made busy (its main thread spun 200 ms of every 300); a key and a press in the page and in Chat's frame, each
timed from the input sent to the first frame showing its answer; and the renderer processes the page takes. With
--memory, instead: every shipped panel open (tests/probe/panel_memory.mjs), the renderers' count and their physical
footprint, in Chrome or the desktop app. Needs each page built; run by hand, not by the suite:

    python tests/probe/busy_app.py out.json --side step1=<checkout> --side step2=<checkout> ...
                                   [--engine chromium --engine firefox --engine webkit --engine electron]
                                   [--samples N] [--port P] [--memory [--rounds N]]

Measured 2026-11-27 (each panel's start): see DESIGN.md, "The end", step 11's as built."""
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
    ap.add_argument("--side", action="append", required=True, metavar="NAME=CHECKOUT")
    ap.add_argument("--engine", action="append", choices=["chromium", "firefox", "webkit", "electron"],
                    help="electron: the desktop app (frontend/desktop, built) showing each side's dashboard")
    ap.add_argument("--samples", type=int, default=15)
    ap.add_argument("--port", type=int, default=35040, help="the first side's; each next one's 5 more")
    ap.add_argument("--memory", action="store_true", help="what every shipped panel open takes (chromium, electron)")
    ap.add_argument("--rounds", type=int, default=3, help="--memory's rounds")
    a = ap.parse_args()
    sides = [s.split("=", 1) for s in a.side]
    procs, urls, out, status = [], {}, {}, 0
    try:
        for i, (name, checkout) in enumerate(sides):
            procs.append(serve(os.path.abspath(checkout), a.port + 5 * i))
            urls[name] = f"http://127.0.0.1:{a.port + 5 * i}/"
        for engine in a.engine or ["chromium"]:
            one = f"{a.out}.{engine}.json"
            env = {**os.environ, "SIDES": json.dumps(urls), "OUT": one, "ENGINE": engine, "SAMPLES": str(a.samples),
                   "ROUNDS": str(a.rounds)}
            driver = "panel_memory.mjs" if a.memory else "busy_app.mjs"
            status |= subprocess.run(["node", os.path.join(HERE, driver)],
                                     cwd=os.path.join(W, "frontend/compositor"), env=env).returncode
            if os.path.exists(one):
                with open(one, encoding="utf-8") as fh:
                    got = json.load(fh)
                    out[engine] = got if a.memory else got["summary"]
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
        return status
    finally:
        for p in procs:
            p.terminate()
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    sys.exit(main())
