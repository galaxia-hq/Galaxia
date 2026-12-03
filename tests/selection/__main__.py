"""`python -m tests.selection <command>` from the repository (or `python -m selection` from tests/):

    plan --base REF [--head REF] [--full] [--json] [--tests] [--out-dir DIR] [--github]
                        what the change base...head selects, per suite, and why; --out-dir: plan.json and each job's
                        list there; --github: the jobs' lists as the step's outputs, the summary as the job's
    run --base REF [--head REF] [--suite S]... [--dry-run] [--failfast] [--engine E]...
                        run the plan here (a worker's check before landing: the change since the base it branched from)
    why TEST [--base REF] [--head REF]
                        a test's parts and own files; with --base, why the change selects it or not
    check               the map's checks (tests/test_selection.py runs them)
    check-run NAME...   the repository's checks named (parts.toml's [checks]) -- CI's frontend job
    golive --repo R --base LIVE --head TARGET [--plan-only]
                        a go-live's check: the range's tests on the target, in a worktree of its own (golive.py)
    deps [PART]         each part's dependencies and the parts depending on it
    replay [-n 200] [--window N] [--json]
                        the last n commits of main through the selector: how much each selects
    pyrun [--platform python|ts] [--failfast] NAME...
                        unittest names run with the quarantine (tests/quarantine.toml) -- CI's Python jobs
    judge REPORT...     Playwright JSON reports judged with the quarantine -- CI's browser jobs"""

import argparse
import json
import os
import statistics
import sys
from typing import Dict, List

from .model import ROOT, Map, git


def _selector():
    from .plan import Selector
    return Selector(Map())


def cmd_plan(a) -> int:
    plan = _selector().plan_refs(a.base, a.head, full=a.full, macos=not a.no_macos)
    jobs = plan.jobs()
    if a.out_dir:
        os.makedirs(a.out_dir, exist_ok=True)
        with open(os.path.join(a.out_dir, "plan.json"), "w", encoding="utf-8") as fh:
            json.dump(plan.to_dict(), fh, indent=1)
        for k, v in jobs.items():
            with open(os.path.join(a.out_dir, f"{k}.txt"), "w", encoding="utf-8") as fh:
                fh.write("\n".join(v.split()) + "\n" if v else "")
    if a.github:
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a", encoding="utf-8") as fh:
                for k, v in jobs.items():
                    fh.write(f"{k}={v}\n")
                fh.write(f"head={plan.head}\nbase={plan.base}\n")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as fh:
                fh.write("### Tests selected\n\n```\n" + plan.summary(tests=True) + "\n```\n")
    if a.json:
        print(json.dumps(plan.to_dict(), indent=1))
    else:
        print(plan.summary(tests=a.tests))
    return 0


def cmd_run(a) -> int:
    from .runners import run_plan
    plan = _selector().plan_refs(a.base, a.head, full=a.full)
    print(plan.summary(tests=True))
    return run_plan(plan, suites=a.suite, dry=a.dry_run, failfast=a.failfast, platform=a.platform,
                    engines=a.engine, first_failure=a.first_failure)


def cmd_why(a) -> int:
    s = _selector()
    t = s.tests.get(a.test) or next((t for tid, t in s.tests.items() if tid.endswith(a.test)), None)
    if t is None:
        print(f"no test {a.test} (ids: py:<module>, ctx:<module>, node:<package>, check:<name>, pw:<path>)")
        return 2
    print(f"{t.id} ({t.suite}): runs {t.run}")
    print("own files: " + ", ".join(sorted(t.files)[:8]) + (" ..." if len(t.files) > 8 else ""))
    print(f"its parts ({len(t.parts)}):")
    for p, why in sorted(t.parts.items()):
        print(f"  {p:28} {why}")
    if a.base:
        plan = s.plan_refs(a.base, a.head)
        if t.id in plan.selected:
            print("\nselected:\n  " + "\n  ".join(plan.selected[t.id]))
        else:
            print(f"\nnot selected: the change reaches {len(plan.affected)} parts, none of its"
                  + (f" ({', '.join(sorted(plan.affected)[:10])})" if plan.affected else ""))
    return 0


def cmd_check(a) -> int:
    from .checks import problems
    found = problems(Map())
    bad = 0
    for name, items in found.items():
        print(f"{name}: {'ok' if not items else len(items)}")
        for i in items:
            print(f"  {i}")
        bad += len(items)
    return 1 if bad else 0


def cmd_golive(a) -> int:
    from . import golive
    if a.inner:
        return golive.inner(a.base, a.head, a.log, a.since)
    return golive.golive(a.repo, a.base, a.head, worktree=a.worktree, logs=a.logs, plan_only=a.plan_only)


def cmd_check_run(a) -> int:
    """The repository's checks named (parts.toml's [checks]), each run whatever the one before did; 1 if any failed."""
    import subprocess
    from .runners import summary_out
    checks = Map().data.get("checks", {})
    failed = []
    for name in a.names:
        print(f"\n==== {name}: {checks[name]['run']}", flush=True)
        if subprocess.run(checks[name]["run"], shell=True, cwd=ROOT).returncode != 0:
            failed.append(name)
    summary_out(f"### Checks: {len(a.names) - len(failed)} of {len(a.names)} passed"
                + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


def cmd_deps(a) -> int:
    m = Map()
    deps = m.deps()
    for p in [a.part] if a.part else sorted(m.parts):
        print(f"{p}: {', '.join(sorted(deps[p])) or '-'}")
        if a.part:
            for d, why in sorted(deps[p].items()):
                print(f"  -> {d}: {why}")
            print("depended on by: " + ", ".join(sorted(set(m.dependents([p])) - {p})))
    return 0


# ---------------------------------------------------------------------------------------------------- replay

#: CI's minutes (the last full run's, 2026-12-03): each job's set-up, and its tests' all together. A selected run
#: costs a job's set-up and its share of the tests; GitHub bills each job's minutes rounded up, macOS's tenfold.
COSTS = {                      # job: (set-up, every test of it), minutes
    "python": (0.8, 28.5),
    "python_ts": (0.7, 4.6),
    "context": (0.5, 1.5),
    "frontend": (0.5, 4.8),
    "desktop": (0.3, 0.2),
    # the browser tests in parallel workers (each its own platform), 2 on CI's 2 vCPUs: Chromium's every test 3.5
    # minutes on 4 workers here, so about 10 there (an estimate until a run measures it; 28 one at a time before);
    # the set-up builds what the platforms serve, the TypeScript platform among it (scripts/e2e-build.mjs)
    "browser": (2.0, 10.0),
}
FULL_EXTRA = {                 # what a full run adds: Firefox and WebKit, the Python server's leg, macOS
    "browser_engines": 2 * 10.0,   # (one run of every engine's projects: about 10 minutes here, 30 there)
    "browser_python": 11.0,        # Chromium alone (the TypeScript leg runs all three engines)
    "context_macos": 3.0 * 10,
}


def billed(plan) -> Dict[str, int]:
    """A plan's billed minutes by job (estimated: each job's tests counted evenly)."""
    import math
    counts = plan.counts()
    jobs = plan.jobs()

    def share(suite: str) -> float:
        n, total = counts.get(suite, [0, 0])
        return n / total if total else 0.0

    py_ts = [t for t in plan.chosen("python") if t.run.split(".")[0] in set(plan.python_ts)]
    py_ts_total = [t for t in plan.every("python") if t.run.split(".")[0] in set(plan.python_ts)]
    fe_n = len(plan.chosen("node")) + len(plan.chosen("checks"))
    fe_total = len(plan.every("node")) + len(plan.every("checks"))
    shares = {
        "python": share("python") if jobs["python"] else None,
        "python_ts": len(py_ts) / max(1, len(py_ts_total)) if jobs["python_ts"] else None,
        "context": share("context") if jobs["context"] or jobs["context_ts"] else None,
        "frontend": fe_n / max(1, fe_total) if jobs["frontend"] else None,
        "desktop": 1.0 if jobs["desktop"] else None,
        "browser": share("playwright") if jobs["browser"] else None,
    }
    out = {"plan": 1, "gate": 1}
    for job, s in shares.items():
        if s is not None:
            setup, total = COSTS[job]
            out[job] = math.ceil(setup + s * total)
    if plan.full:
        out["browser"] = out.get("browser", 0) + math.ceil(FULL_EXTRA["browser_engines"])
        out["browser_python"] = math.ceil(FULL_EXTRA["browser_python"] + COSTS["browser"][0])
        if plan.macos:
            out["context_macos"] = int(FULL_EXTRA["context_macos"])
    return out


def cmd_replay(a) -> int:
    s = _selector()
    commits = git("rev-list", "--first-parent", f"-{a.n + a.window}", a.ref, root=ROOT).split()
    rows = []
    for i in range(a.n):
        head = commits[i]
        if i + a.window >= len(commits):
            break
        base = commits[i + a.window]
        files = [line.split("\t", 1)[1] for line in
                 git("diff", "--name-status", "--no-renames", base, head, root=ROOT).splitlines()]
        plan = s.plan(files, base=base, head=head)
        counts = plan.counts()
        cost = billed(plan)
        rows.append({
            "commit": head[:10], "subject": git("log", "-1", "--format=%s", head, root=ROOT).strip()[:70],
            "files": len(files), "counts": counts, "everything": plan.everything[:3],
            "share": sum(n for n, _ in counts.values()) / max(1, sum(t for _, t in counts.values())),
            "billed": sum(cost.values()), "jobs": cost,
            "parts": sorted(plan.touched),
        })
    if a.json:
        print(json.dumps(rows, indent=1))
        return 0
    print(replay_table(rows, a.window))
    return 0


def replay_table(rows: List[dict], window: int) -> str:
    def pct(xs: List[float]) -> str:
        xs = sorted(xs)
        p90 = xs[min(len(xs) - 1, int(round(0.9 * (len(xs) - 1))))]
        return f"{100 * statistics.mean(xs):5.1f}% {100 * statistics.median(xs):6.1f}% {100 * p90:5.1f}%"

    suites = sorted({s for r in rows for s in r["counts"]})
    head = f"{len(rows)} {'commits' if window == 1 else f'ranges of {window} commits'} of main"
    lines = [head, "", f"{'suite':14} {'mean':>6} {'median':>7} {'p90':>6}  nothing  everything"]
    for suite in suites + ["all tests"]:
        if suite == "all tests":
            xs = [r["share"] for r in rows]
        else:
            xs = [r["counts"].get(suite, [0, 1])[0] / max(1, r["counts"].get(suite, [0, 1])[1]) for r in rows]
        lines.append(f"{suite:14} {pct(xs)}  {sum(x == 0 for x in xs):7}  {sum(x == 1 for x in xs):10}")
    costs = [r["billed"] for r in rows]
    lines.append(f"\nbilled minutes per run (estimated): mean {statistics.mean(costs):.1f}, median "
                 f"{statistics.median(costs):.0f}, p90 {sorted(costs)[int(0.9 * (len(costs) - 1))]}, max {max(costs)}")
    why: Dict[str, int] = {}
    for r in rows:
        for e in r["everything"][:1]:
            key = e.split(" (")[1].rstrip(")") if " (" in e else e
            why[key] = why.get(key, 0) + 1
    if why:
        lines.append("selects everything, why (first file): " + "; ".join(f"{k}: {n}" for k, n in
                                                                          sorted(why.items(), key=lambda kv: -kv[1])))
    examples: Dict[str, List[str]] = {}
    for r in rows:
        for e in r["everything"][:1]:
            examples.setdefault(e.split(" (")[1].rstrip(")") if " (" in e else e, []).append(e.split(" (")[0])
    for k, v in examples.items():
        lines.append(f"  {k}: e.g. {', '.join(sorted(set(v))[:6])}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tests.selection", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--base", default="")
    p.add_argument("--head", default="HEAD")
    p.add_argument("--full", action="store_true")
    p.add_argument("--no-macos", action="store_true", help="a full run without the context tests on macOS")
    p.add_argument("--json", action="store_true")
    p.add_argument("--tests", action="store_true", help="list each selected test and why")
    p.add_argument("--out-dir")
    p.add_argument("--github", action="store_true")
    p.set_defaults(fn=cmd_plan)
    p = sub.add_parser("run")
    p.add_argument("--base", default="origin/main")
    p.add_argument("--head", default="HEAD")
    p.add_argument("--full", action="store_true")
    p.add_argument("--suite", action="append",
                   choices=["python", "python-ts", "context", "node", "checks", "playwright", "desktop-e2e"])
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--failfast", action="store_true", help="each suite stops at its first failure")
    p.add_argument("--first-failure", action="store_true", help="the run stops at the first suite that fails")
    p.add_argument("--platform", default="ts", choices=["ts", "python"], help="the browser tests' platform")
    p.add_argument("--engine", action="append", choices=["chromium", "firefox", "webkit"])
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("why")
    p.add_argument("test")
    p.add_argument("--base", default="")
    p.add_argument("--head", default="HEAD")
    p.set_defaults(fn=cmd_why)
    p = sub.add_parser("check")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("golive", help="a go-live's check, in a worktree of its own (selection/golive.py)")
    p.add_argument("--repo", default=ROOT, help="the repository (the live checkout: read, never changed)")
    p.add_argument("--base", required=True, help="the live commit")
    p.add_argument("--head", required=True, help="the commit going live")
    p.add_argument("--worktree", help="default: <repo>-worktrees/golive")
    p.add_argument("--logs", help="default: <worktree>-logs")
    p.add_argument("--plan-only", action="store_true")
    p.add_argument("--inner", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--log", help=argparse.SUPPRESS)
    p.add_argument("--since", type=float, default=0.0, help=argparse.SUPPRESS)
    p.set_defaults(fn=cmd_golive)
    p = sub.add_parser("check-run")
    p.add_argument("names", nargs="+")
    p.set_defaults(fn=cmd_check_run)
    p = sub.add_parser("deps")
    p.add_argument("part", nargs="?")
    p.set_defaults(fn=cmd_deps)
    p = sub.add_parser("replay")
    p.add_argument("-n", type=int, default=200)
    p.add_argument("--window", type=int, default=1, help="commits per range (a go-live's range: about 45)")
    p.add_argument("--ref", default="origin/main")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_replay)
    p = sub.add_parser("pyrun")
    p.add_argument("--platform", default="python", choices=["python", "ts"])
    p.add_argument("--failfast", action="store_true")
    p.add_argument("--title", default="Python tests")
    p.add_argument("names", nargs="*")
    p.set_defaults(fn=lambda a: __import__(__package__ + ".runners", fromlist=["pyrun"]).pyrun(
        a.names, a.platform, a.failfast, a.title))
    p = sub.add_parser("judge")
    p.add_argument("--title", default="Browser tests")
    p.add_argument("reports", nargs="*")
    p.set_defaults(fn=lambda a: __import__(__package__ + ".runners", fromlist=["judge"]).judge(a.reports, a.title))
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
