"""Running a plan's tests: the Python suites with quarantine (`pyrun`, which CI's jobs run too), the browser tests'
reports judged with it (`judge`), and the whole plan on this machine (`run_plan`: what a worker runs before landing)."""

import json
import os
import re
import shlex
import subprocess
import sys
import time
import unittest
from typing import Dict, List, Optional, Tuple

from . import quarantine
from .model import ROOT
from .plan import Plan

#: What a test's process must not inherit from an agent's shell: the live home, its sockets, the agent it is
#: (a test dropping PYTHONPATH would run the live checkout's code), a harness's session.
UNSET = ("PYTHONPATH", "GALAXIA_HOME", "GALAXIA_LOG_SOCKET", "GALAXIA_CONTEXT_SOCKET", "GALAXIA_AGENT", "GALAXIA_PLATFORM",
         "GALAXIA_SUPERVISOR", "GALAXIA_SUPERVISOR_TOKEN", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")


def clean_env(**extra: str) -> Dict[str, str]:
    """This environment without the live home's variables: PYTHONPATH this checkout, GALAXIA_HOME a fresh temporary
    folder (what the suite's own guard keeps as it is) -- so nothing a run starts can reach the user's own home."""
    import tempfile
    env = {k: v for k, v in os.environ.items() if k not in UNSET}
    env["PYTHONPATH"] = ROOT
    env["GALAXIA_HOME"] = tempfile.mkdtemp(prefix="galaxia-run-")
    env.update(extra)
    return env


def summary_out(text: str) -> None:
    """Into the job's summary on CI ($GITHUB_STEP_SUMMARY), and here."""
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


# ---------------------------------------------------------------------------------------------------- Python


class _Recording(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.outcomes: Dict[str, str] = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.outcomes.setdefault(test.id(), "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.outcomes[test.id()] = "failed"

    def addError(self, test, err):
        super().addError(test, err)
        self.outcomes[test.id()] = "error"

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.outcomes[test.id()] = "skipped"

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.outcomes[test.id()] = "failed"

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.outcomes[test.id()] = "unexpected success"


def pyrun(names: List[str], platform: str = "python", failfast: bool = False, title: str = "Python tests",
          entries: Optional[List[dict]] = None) -> int:
    """Run unittest names (from tests/: `test_x`, `test_x.C.t`, `context.test_y`); exit 1 if a test failed that is
    not in quarantine, or none ran. Quarantined tests' results are listed apart."""
    if not names:
        print("nothing selected: nothing to run")
        return 0
    entries = quarantine.load() if entries is None else entries
    start = time.time()
    # the suite's guard first, as discovery imports it first (its `_` sorts before every name): it moves the suite off
    # the user's own home before any module reading a home is imported (tests/_suite_home)
    if os.path.isfile(os.path.join(os.getcwd(), "_suite_home", "__init__.py")):
        import importlib
        importlib.import_module("_suite_home")
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    runner = unittest.TextTestRunner(verbosity=1, resultclass=_Recording, failfast=failfast)
    result = runner.run(suite)
    took = time.time() - start
    bad, held = [], []
    for tid, outcome in sorted(result.outcomes.items()):
        e = quarantine.for_unittest(tid, platform, entries)
        if e:
            held.append((tid, outcome, e))
        elif outcome in ("failed", "error", "unexpected success"):
            bad.append((tid, outcome))
    counts: Dict[str, int] = {}
    for o in result.outcomes.values():
        counts[o] = counts.get(o, 0) + 1
    lines = [f"### {title} ({platform} platform): {len(names)} selected, {result.testsRun} tests run in {took:.0f} s",
             ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))]
    if bad:
        lines += ["", "Failed:"] + [f"- `{t}` ({o})" for t, o in bad]
    if held:
        lines += ["", "In quarantine (tests/quarantine.toml: run, not counted):"]
        lines += [f"- `{t}`: **{o}** -- {e['reason']}" for t, o, e in held]
    summary_out("\n".join(lines))
    if result.testsRun == 0:
        print("no test ran", file=sys.stderr)
        return 1
    return 1 if bad else 0


# ---------------------------------------------------------------------------------------------------- browser tests


def _walk(suite: dict, titles: List[str], out: List[Tuple[str, List[str], dict]]) -> None:
    for spec in suite.get("specs", []):
        for t in spec.get("tests", []):
            out.append((spec.get("file", ""), titles + [spec.get("title", "")], t))
    for s in suite.get("suites", []):
        _walk(s, titles + ([s["title"]] if s.get("title") and not s["title"].endswith(".ts") else []), out)


def judge(reports: List[str], title: str = "Browser tests", entries: Optional[List[dict]] = None) -> int:
    """Playwright's JSON reports (scripts/e2e.mjs': playwright-report/<run>.json) judged with the quarantine: 1 if a
    test failed that is not in it, a report is missing, or a run had an error outside its tests (a platform that did
    not start)."""
    entries = quarantine.load() if entries is None else entries
    bad, held, errors = [], [], []
    stats: Dict[str, int] = {}
    if not reports:
        errors.append("no report")
    for path in reports:
        try:
            with open(path, encoding="utf-8") as fh:
                report = json.load(fh)
        except (OSError, ValueError) as e:
            errors.append(f"{path}: {e}")
            continue
        for k, v in (report.get("stats") or {}).items():
            if isinstance(v, int) and k in ("expected", "unexpected", "flaky", "skipped"):
                stats[k] = stats.get(k, 0) + v
        errors += [f"{os.path.basename(path)}: {(e.get('message') or '').splitlines()[0] if e.get('message') else e}"
                   for e in report.get("errors", [])]
        found: List[Tuple[str, List[str], dict]] = []
        for s in report.get("suites", []):
            _walk(s, [], found)
        for spec_file, titles, t in found:
            status = t.get("status")
            if status not in ("unexpected", "flaky"):
                continue
            name = f"[{t.get('projectName')}] {spec_file} › {' › '.join(titles)}"
            e = quarantine.for_playwright(spec_file, titles, entries)
            if e:
                held.append((name, status, e))
            elif status == "unexpected":
                bad.append(name)
            else:
                held.append((name, "flaky (passed on its retry)", None))
    lines = [f"### {title}: " + ", ".join(f"{n} {k}" for k, n in sorted(stats.items()))]
    if bad:
        lines += ["", "Failed:"] + [f"- {n}" for n in bad]
    if errors:
        lines += ["", "Errors:"] + [f"- {e}" for e in errors]
    if held:
        lines += ["", "Flaky, or in quarantine (tests/quarantine.toml: not counted):"]
        lines += [f"- {n}: **{s}**" + (f" -- {e['reason']}" if e else "") for n, s, e in held]
    summary_out("\n".join(lines))
    return 1 if bad or errors else 0


# ---------------------------------------------------------------------------------------------------- a plan, here


def _sh(cmd: List[str], cwd: str, env: Dict[str, str], dry: bool) -> int:
    print(f"\n$ (cd {os.path.relpath(cwd, ROOT) or '.'}) {' '.join(shlex.quote(c) for c in cmd)}", flush=True)
    if dry:
        return 0
    return subprocess.run(cmd, cwd=cwd, env=env).returncode


class _Stop(Exception):
    pass


def run_plan(plan: Plan, suites: Optional[List[str]] = None, dry: bool = False, failfast: bool = False,
             platform: str = "ts", engines: Optional[List[str]] = None, first_failure: bool = False) -> int:
    try:
        return _run_plan(plan, suites, dry, failfast, platform, engines, first_failure)
    except _Stop as stop:
        print(f"\nstopped at the first failure: {stop}")
        return 1


def _run_plan(plan: Plan, suites: Optional[List[str]], dry: bool, failfast: bool, platform: str,
              engines: Optional[List[str]], first_failure: bool) -> int:
    """Each selected suite's tests, here, one suite after another (one heavy run at a time): the Python suite, the
    context side's, the packages' checks and the repository's, the browser tests in Chromium (`engines`) on the
    TypeScript platform (its bundle built first), the desktop app's on macOS. 1 if any failed."""
    # the worktree's own venv where there is one: another's (the live checkout's) would run its code in subprocesses
    own = os.path.join(ROOT, ".venv", "bin", "python")
    py = own if os.path.exists(own) else sys.executable
    tests_dir = os.path.join(ROOT, "tests")
    pnpm = ["corepack", "pnpm"]
    env = clean_env(PATH="/opt/homebrew/bin:" + os.environ.get("PATH", ""))
    jobs = plan.jobs()
    want = set(suites or ["python", "python-ts", "context", "node", "checks", "playwright"])
    failed: List[str] = []
    ff = ["--failfast"] if failfast else []

    def step(name: str, cmd: List[str], cwd: str = ROOT, extra: Optional[Dict[str, str]] = None) -> None:
        if _sh(cmd, cwd, {**env, **(extra or {})}, dry) != 0:
            failed.append(name)
            if first_failure:
                raise _Stop(name)

    if (jobs["node"] or jobs["desktop"] or jobs["checks"] or jobs["browser"]) and \
            not os.path.isdir(os.path.join(ROOT, "node_modules")):
        step("pnpm install", [*pnpm, "install", "--frozen-lockfile", "--ignore-scripts"])
    if "node" in want and (jobs["node"] or jobs["desktop"]):
        names = jobs["node"].split() + (["@galaxia/desktop"] if jobs["desktop"] else [])
        filters = [f"--filter={n}" for n in names]
        for script in ("typecheck", "test", "format:check"):
            step(f"node {script}", [*pnpm, "-r", "--if-present", *filters, script])
    built_ts = os.path.join(ROOT, "galaxia", "platform", "dist", "platform.mjs")
    needs_ts = ("python-ts" in want and jobs["python_ts"]) or ("playwright" in want and jobs["browser"])
    if needs_ts or ("python" in want and jobs["python"]):
        step("build", ["node", "build.mjs"])
    if "python" in want and jobs["python"]:
        step("python", [py, "-m", "selection", "pyrun", "--platform", "python", *ff, *jobs["python"].split()], tests_dir)
    if "python-ts" in want and jobs["python_ts"]:
        step("python-ts", [py, "-m", "selection", "pyrun", "--platform", "ts", *ff, *jobs["python_ts"].split()],
             tests_dir, {"GALAXIA_TEST_PLATFORM": "ts", "GALAXIA_TEST_SERVER": f"node {built_ts}"})
    if "context" in want and jobs["context"]:
        step("context", [py, "-m", "selection", "pyrun", "--platform", "python", *ff, *jobs["context"].split()],
             tests_dir)
    if "context" in want and jobs["context_ts"]:
        import glob
        step("context-ts", ["node", "--test", "--experimental-strip-types", "--no-warnings",
                            *sorted(glob.glob(os.path.join(ROOT, "tests/context/ts/*.test.ts")))])
    if "checks" in want and jobs["checks"]:
        for name in jobs["checks"].split():
            command = re.sub(r"(^|&& )pnpm ", r"\1corepack pnpm ", plan.tests[f"check:{name}"].run)
            step(f"check {name}", ["sh", "-c", command], ROOT, {"GALAXIA_PYTHON": py})
    if "playwright" in want and jobs["browser"]:
        # scripts/e2e.mjs: what the platforms serve built, then one Playwright run, each worker on a platform of its
        # own; --platform says which (GALAXIA_E2E_PLATFORM: an unset GALAXIA_TEST_SERVER is the TypeScript one now)
        import glob
        engines_args = [a for e in (engines or ["chromium"]) for a in ("--engine", e)]
        specs = [] if jobs["browser"] == "all" else jobs["browser"].split()
        comp = os.path.join(ROOT, "frontend", "compositor")
        _sh([*pnpm, "e2e", *engines_args, "--platform", platform, *(["-x"] if failfast else []), *specs], comp,
            {**env, "GALAXIA_PYTHON": py, "GALAXIA_E2E_PLATFORM": platform}, dry)
        # (its one report: playwright-report/e2e.json, chosen.json where projects are named; those before removed)
        if not dry and judge(sorted(glob.glob(os.path.join(comp, "playwright-report", "*.json")))) != 0:
            failed.append("playwright")
    if plan.chosen("desktop-e2e") and "desktop-e2e" not in want:
        print(f"\n(the desktop app's browser tests selected: {len(plan.chosen('desktop-e2e'))} -- "
              "`--suite desktop-e2e` on a Mac runs them)")
    if "desktop-e2e" in want and sys.platform == "darwin":
        specs = [t.run for t in plan.chosen("desktop-e2e")]
        if specs:
            report = os.path.join(ROOT, "frontend", "desktop", "test-results", "selection.json")
            _sh([*pnpm, "--filter", "@galaxia/desktop", "e2e", "--reporter=list,json", *specs], ROOT,
                {**env, "PLAYWRIGHT_JSON_OUTPUT_NAME": report, "GALAXIA_PYTHON": py}, dry)
            if not dry and judge([report], "Desktop browser tests") != 0:
                failed.append("desktop-e2e")
    print("\n" + ("failed: " + ", ".join(failed) if failed else "all selected suites passed"))
    return 1 if failed else 0
