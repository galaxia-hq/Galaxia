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
         "GALAXIA_SUPERVISOR", "GALAXIA_SUPERVISOR_TOKEN", "GALAXIA_SUPERVISOR_PID", "GALAXIA_STUB_HARNESS",
         "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "AG_ACTOR", "AG_PLATFORM", "AG_HOME", "AG_COMMAND",
         "ANTHROPIC_BASE_URL", "GALAXIA_TEST_SERVER", "GALAXIA_TEST_PLATFORM", "GALAXIA_E2E_PLATFORM")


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


#: Lines of a step's output that name a test that failed: unittest's, the Python runner's and the judge's lists, Node's
#: test runner's, Vitest's.
FAILED_LINE = re.compile(r"^(FAIL|ERROR): \S+ \(.*\)$|^- `[^`]+` \((failed|error|unexpected success)\)$|^- \[\w[\w-]*\] .*"
                         r"|^\s*not ok \d+ - .*$|^\s*(×|FAIL)\s+\S.*$")


class Step:
    """One step of a run: its name, how many tests it was given, how long it took, how it ended, what failed."""

    def __init__(self, name: str, count: int = 0):
        self.name, self.count, self.seconds, self.ok, self.failed = name, count, 0.0, True, []  # type: ignore


class Runner:
    """Runs a plan's steps, here: each command's output to this terminal, or all of it to `log` (a go-live's check);
    each step recorded (`steps`)."""

    def __init__(self, dry: bool = False, log=None, first_failure: bool = False):
        self.dry, self.log, self.first_failure = dry, log, first_failure
        self.steps: List[Step] = []

    def say(self, text: str) -> None:
        print(text, file=self.log or sys.stdout, flush=True)

    def sh(self, name: str, cmd: List[str], cwd: str, env: Dict[str, str], count: int = 0,
           judged=None) -> Step:
        """`cmd` run as the step `name`; `judged`: a function that says, after it, whether it passed (the browser
        tests' reports with the quarantine) -- else its exit status does."""
        step = Step(name, count)
        self.say(f"\n$ (cd {os.path.relpath(cwd, ROOT) or '.'}) {' '.join(shlex.quote(c) for c in cmd)}")
        start = time.time()
        if not self.dry:
            out = self.log if self.log else None
            at = self.log.tell() if self.log else 0
            rc = subprocess.run(cmd, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT if out else None).returncode
            if judged is not None:
                if self.log:
                    from contextlib import redirect_stdout
                    with redirect_stdout(self.log):
                        rc = judged()
                else:
                    rc = judged()
            step.ok = rc == 0
            if self.log and not step.ok:
                self.log.flush()
                with open(self.log.name, encoding="utf-8", errors="replace") as fh:
                    fh.seek(at)
                    seen = []
                    for line in fh:
                        line = line.rstrip()
                        if FAILED_LINE.match(line) and "recursive run" not in line and line not in seen:
                            seen.append(line)
                    step.failed = seen[:12]
        step.seconds = time.time() - start
        self.steps.append(step)
        if not step.ok and self.first_failure:
            raise _Stop(name)
        return step


class _Stop(Exception):
    pass


def run_plan(plan: Plan, suites: Optional[List[str]] = None, dry: bool = False, failfast: bool = False,
             platform: str = "ts", engines: Optional[List[str]] = None, first_failure: bool = False,
             runner: Optional[Runner] = None) -> int:
    """Each selected suite's tests, here, one suite after another (one heavy run at a time): the packages' checks, the
    Python suite, its black-box tests on the TypeScript platform, the context side's, the repository's checks, the
    browser tests in Chromium (`engines`) on the TypeScript platform (`platform`) in parallel workers, the desktop
    app's on macOS (asked for). 1 if any failed."""
    r = runner or Runner(dry=dry, first_failure=first_failure)
    r.first_failure = first_failure
    try:
        _run_plan(plan, r, suites, failfast, platform, engines)
    except _Stop as stop:
        r.say(f"\nstopped at the first failure: {stop}")
    failed = [s.name for s in r.steps if not s.ok]
    r.say("\n" + ("failed: " + ", ".join(failed) if failed else "all selected suites passed"))
    return 1 if failed else 0


def _run_plan(plan: Plan, r: Runner, suites: Optional[List[str]], failfast: bool, platform: str,
              engines: Optional[List[str]]) -> None:
    import glob
    # the worktree's own venv where there is one: another's (the live checkout's) would run its code in subprocesses
    own = os.path.join(ROOT, ".venv", "bin", "python")
    py = own if os.path.exists(own) else sys.executable
    tests_dir = os.path.join(ROOT, "tests")
    pnpm = ["corepack", "pnpm"]
    env = clean_env(PATH="/opt/homebrew/bin:" + os.environ.get("PATH", ""))
    jobs = plan.jobs()
    want = set(suites or ["python", "python-ts", "context", "node", "checks", "playwright"])
    ff = ["--failfast"] if failfast else []
    n = {s: len(plan.chosen(s)) for s in ("python", "context", "node", "checks", "playwright", "desktop-e2e")}

    def step(name: str, cmd: List[str], cwd: str = ROOT, extra: Optional[Dict[str, str]] = None, count: int = 0,
             judged=None) -> None:
        r.sh(name, cmd, cwd, {**env, **(extra or {})}, count, judged)

    if (jobs["node"] or jobs["desktop"] or jobs["checks"] or jobs["browser"]) and \
            not os.path.isdir(os.path.join(ROOT, "node_modules")):
        step("pnpm install", [*pnpm, "install", "--frozen-lockfile", "--ignore-scripts"])
    if "node" in want and (jobs["node"] or jobs["desktop"]):
        names = jobs["node"].split() + (["@galaxia/desktop"] if jobs["desktop"] else [])
        filters = [f"--filter={x}" for x in names]
        for script in ("typecheck", "test", "format:check"):
            step(f"node {script}", [*pnpm, "-r", "--if-present", *filters, script], count=len(names))
    built_ts = os.path.join(ROOT, "galaxia", "platform", "dist", "platform.mjs")
    needs_ts = ("python-ts" in want and jobs["python_ts"]) or ("playwright" in want and jobs["browser"])
    if needs_ts or ("python" in want and jobs["python"]):
        step("build", ["node", "build.mjs"])
    if "python" in want and jobs["python"]:
        step("python", [py, "-m", "selection", "pyrun", "--platform", "python", *ff, *jobs["python"].split()], tests_dir,
             count=n["python"])
    if "python-ts" in want and jobs["python_ts"]:
        step("python-ts", [py, "-m", "selection", "pyrun", "--platform", "ts", *ff, *jobs["python_ts"].split()],
             tests_dir, {"GALAXIA_TEST_PLATFORM": "ts", "GALAXIA_TEST_SERVER": f"node {built_ts}"},
             count=len(jobs["python_ts"].split()))
    if "context" in want and jobs["context"]:
        step("context", [py, "-m", "selection", "pyrun", "--platform", "python", *ff, *jobs["context"].split()],
             tests_dir, count=len(jobs["context"].split()))
    if "context" in want and jobs["context_ts"]:
        step("context-ts", ["node", "--test", "--experimental-strip-types", "--no-warnings",
                            *sorted(glob.glob(os.path.join(ROOT, "tests/context/ts/*.test.ts")))], count=1)
    if "checks" in want and jobs["checks"]:
        for name in jobs["checks"].split():
            command = re.sub(r"(^|&& )pnpm ", r"\1corepack pnpm ", plan.tests[f"check:{name}"].run)
            step(f"check {name}", ["sh", "-c", command], ROOT, {"GALAXIA_PYTHON": py}, count=1)
    if "playwright" in want and jobs["browser"]:
        # scripts/e2e.mjs: what the platforms serve built, then one Playwright run, each worker on a platform of its
        # own; --platform says which (GALAXIA_E2E_PLATFORM: an unset GALAXIA_TEST_SERVER is the TypeScript one now).
        # Its one report (playwright-report/e2e.json, chosen.json where projects are named) judged with the quarantine.
        engines_args = [a for e in (engines or ["chromium"]) for a in ("--engine", e)]
        specs = [] if jobs["browser"] == "all" else jobs["browser"].split()
        comp = os.path.join(ROOT, "frontend", "compositor")
        # (screenshots ignored, as CI's job on the TypeScript platform: they are checked on the Python server's leg)
        step("playwright", [*pnpm, "e2e", *engines_args, "--platform", platform, "--ignore-snapshots",
                            *(["-x"] if failfast else []), *specs],
             comp, {"GALAXIA_PYTHON": py, "GALAXIA_E2E_PLATFORM": platform}, count=n["playwright"],
             judged=lambda: judge(sorted(glob.glob(os.path.join(comp, "playwright-report", "*.json")))))
    if plan.chosen("desktop-e2e") and "desktop-e2e" not in want:
        r.say(f"\n(the desktop app's browser tests selected: {n['desktop-e2e']} -- `--suite desktop-e2e` on a Mac runs "
              "them)")
    if "desktop-e2e" in want and sys.platform == "darwin" and n["desktop-e2e"]:
        report = os.path.join(ROOT, "frontend", "desktop", "test-results", "selection.json")
        step("desktop-e2e", [*pnpm, "--filter", "@galaxia/desktop", "e2e", "--reporter=list,json",
                             *[t.run for t in plan.chosen("desktop-e2e")]], ROOT,
             {"PLAYWRIGHT_JSON_OUTPUT_NAME": report, "GALAXIA_PYTHON": py}, count=n["desktop-e2e"],
             judged=lambda: judge([report], "Desktop browser tests"))
