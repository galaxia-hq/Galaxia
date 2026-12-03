"""`python -m platform_conformance` (from tests/, PYTHONPATH the repository): the conformance suite's scenarios run
against a platform and compared with what was recorded -- or, --record, recorded anew (the Python server's answers:
for a change of behaviour that is meant, the recording's diff read before it is committed).

    --platform python|ts    the server under test (default: GALAXIA_TEST_PLATFORM, else python)
    --part P                only that part (front, gate, link, apps, places, reader, home, agents, docs, gateway,
                            installer); again for more
    --scenario S            only that scenario's result of the part(s) (every scenario is run: a scenario sees the
                            platform as those before it left it)
    --record                what is seen written to recorded/<part>.json (the Python server alone)
    --list                  the parts' scenarios, each with the first line of what it holds

Exit 0: every part's scenarios saw what was recorded; 1: a difference (each said); 2: not run (the server not built).
On the TypeScript platform, built part by part, an answer saying its part is "not here yet" is no difference: each is
listed after the differences, with the part and phase that bring it."""

import argparse
import os
import sys
import time

from .session import PARTS, compare, platform_named, record, run, scenarios


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m platform_conformance", description=__doc__.split("\n\n")[0])
    ap.add_argument("--platform", default=os.environ.get("GALAXIA_TEST_PLATFORM") or "python")
    ap.add_argument("--part", action="append", choices=PARTS)
    ap.add_argument("--scenario", action="append")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    parts = a.part or list(PARTS)
    if a.list:
        for part in parts:
            listed = scenarios(part)
            print(f"{part} ({len(listed)})")
            for name, fn in listed:
                print(f"  {name}: {(fn.__doc__ or '').strip().splitlines()[0] if fn.__doc__ else ''}")
        return 0
    why = platform_named(a.platform)
    if why:
        print(why, file=sys.stderr)
        return 2
    if a.record and a.platform != "python":
        print("--record: the Python server's answers alone are recorded", file=sys.stderr)
        return 2
    failed = 0
    for part in parts:
        start = time.time()
        got = run(part, a.platform)                         # every scenario: each sees what those before it left
        if a.scenario:
            got = {k: v for k, v in got.items() if k in a.scenario}
        if a.record:
            path = record(part, got) if not a.scenario else None
            if a.scenario:                                  # those scenarios alone, the others' kept
                from .session import recorded
                was = recorded(part)
                was.update(got)
                path = record(part, was)
            raised = [n for n, seen in got.items() if any(label == "raised" for label, _ in seen)]
            print(f"{part}: {len(got)} scenarios recorded in {time.time() - start:.1f} s -> {path}"
                  + (f"; raised: {', '.join(raised)}" if raised else ""))
            continue
        later: list = [] if a.platform != "python" else None     # (the Python server: every part is there)
        diffs = compare(part, got, not_here_yet=later)
        if a.scenario:
            diffs = [d for d in diffs if d.split("/", 1)[1].split(":", 1)[0] in a.scenario]
            later = [d for d in later or [] if d.split("/", 1)[1].split(":", 1)[0] in a.scenario]
        print(f"{part}: {len(got)} scenarios, {len(diffs)} differences"
              + (f", {len(later)} not here yet" if later else "") + f" ({time.time() - start:.1f} s)")
        for d in diffs:
            print(f"  {d}")
        for d in later or []:
            print(f"  not here yet: {d}")
        failed += bool(diffs)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
