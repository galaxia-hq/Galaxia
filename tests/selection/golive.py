"""`python -m tests.selection golive --repo <checkout> --base <live> --head <target>`: a go-live's check, here, before
the live checkout changes (DESIGN.md, "Testing": going live) -- the tests the commits going live can affect, run on the
target in a worktree of its own, never in the live checkout, whose files change only after they passed.

    the worktree   <repo>-worktrees/golive (--worktree): made once, a worktree of the repository, checked out
                   detached at the target each time; its own .venv (made once, `pip install -e .` again when
                   pyproject.toml, setup.py or requirements.txt changed since its last install) and node_modules
                   (`pnpm install --frozen-lockfile` when the lockfile changed)
    the tests      `run`'s, on the target's own selector: each selected suite, with the quarantine; the browser tests in
                   Chromium on the TypeScript platform in parallel workers; the live home's variables unset, every
                   process on a scratch home, every platform at a free port (never the live one's)
    what it says   a short summary -- each suite's step, how many tests, how long, passed or failed, the tests that
                   failed -- and the log of everything (<worktree>-logs/); exit 0 passed, 1 failed, 2 not run (another
                   check running: one at a time, <worktree>.lock)
    --plan-only    the worktree at the target, and the plan's summary: what would run (nothing installed, nothing run)

It runs in two halves: this one (any copy of the selector -- update-platform.sh runs the target's, read out of git)
takes the lock and readies the worktree; then the worktree's own copy -- the target's -- plans and runs (`--inner`)."""

import datetime
import fcntl
import hashlib
import os
import shutil
import subprocess
import sys
import time
from typing import List, Optional

GIT_STAMP = ".golive-installed"           # in .venv/ and node_modules/: what they were last installed from


def default_worktree(repo: str) -> str:
    repo = os.path.realpath(repo)
    return os.path.join(os.path.dirname(repo), os.path.basename(repo) + "-worktrees", "golive")


def _git(*args: str, cwd: str) -> str:
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, check=True).stdout.strip()


def _common_dir(checkout: str) -> str:
    """Its repository's own folder (a worktree's is its repository's), as an absolute path."""
    return os.path.realpath(os.path.join(checkout, _git("rev-parse", "--git-common-dir", cwd=checkout)))


def _digest(root: str, files: List[str]) -> str:
    h = hashlib.sha256()
    for f in files:
        path = os.path.join(root, f)
        h.update(f.encode() + b"\0" + (open(path, "rb").read() if os.path.exists(path) else b"-"))
    return h.hexdigest()


def _stamped(folder: str, digest: str) -> bool:
    try:
        with open(os.path.join(folder, GIT_STAMP), encoding="utf-8") as fh:
            return fh.read().strip() == digest
    except OSError:
        return False


def _stamp(folder: str, digest: str) -> None:
    with open(os.path.join(folder, GIT_STAMP), "w", encoding="utf-8") as fh:
        fh.write(digest + "\n")


def _say(text: str) -> None:
    print(text, flush=True)


def _clean_env() -> dict:
    from .runners import UNSET
    env = {k: v for k, v in os.environ.items() if k not in UNSET}
    env["PATH"] = "/opt/homebrew/bin:" + env.get("PATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _minutes(seconds: float) -> str:
    return f"{int(seconds // 60)}m {int(seconds % 60):02d}s"


def golive(repo: str, base: str, head: str, worktree: Optional[str] = None, logs: Optional[str] = None,
           plan_only: bool = False) -> int:
    repo = os.path.realpath(repo)
    worktree = os.path.realpath(worktree or default_worktree(repo))
    os.makedirs(os.path.dirname(worktree), exist_ok=True)
    lock = open(worktree + ".lock", "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.seek(0)
        _say(f"golive: another go-live check is running ({lock.read().strip() or 'its lock: ' + lock.name}); not run")
        return 2
    lock.seek(0)
    lock.truncate()
    lock.write(f"pid {os.getpid()}, since {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n")
    lock.flush()
    start = time.time()
    env = _clean_env()
    try:
        base_sha = _git("rev-parse", "--verify", base + "^{commit}", cwd=repo)
        head_sha = _git("rev-parse", "--verify", head + "^{commit}", cwd=repo)
        # the worktree: made once, then checked out at each target; only ever this one (never the live checkout)
        if os.path.isdir(worktree):
            if _common_dir(worktree) != _common_dir(repo):
                _say(f"golive: {worktree} is no worktree of {repo}; not run")
                return 2
            _git("checkout", "-q", "--detach", "--force", head_sha, cwd=worktree)
            _git("clean", "-fdq", "-e", ".venv", "-e", "node_modules", cwd=worktree)   # (and what git ignores: builds)
        else:
            _git("worktree", "add", "-q", "--detach", worktree, head_sha, cwd=repo)
        if plan_only:
            return subprocess.run([sys.executable, "-B", "-m", "tests.selection", "plan", "--base", base_sha,
                                   "--head", head_sha], cwd=worktree, env=env).returncode
        logs = logs or worktree + "-logs"
        os.makedirs(logs, exist_ok=True)
        log = os.path.join(logs, f"{datetime.datetime.now():%Y%m%d-%H%M%S}-{base_sha[:8]}..{head_sha[:8]}.log")
        with open(log, "a", encoding="utf-8") as out:
            ready = _ready(worktree, env, out)
        if ready:
            _say(f"golive: could not ready {worktree} ({ready}); log: {log}")
            return 1
        py = os.path.join(worktree, ".venv", "bin", "python")
        # the target's own selector plans and runs
        rc = subprocess.run([py, "-B", "-m", "tests.selection", "golive", "--inner", "--base", base_sha, "--head",
                             head_sha, "--log", log, "--since", str(start)], cwd=worktree, env=env).returncode
        return rc if rc in (0, 1) else 1
    except subprocess.CalledProcessError as e:
        _say(f"golive: git {' '.join(e.cmd[3:])} failed: {(e.stderr or '').strip()}")
        return 2
    finally:
        lock.seek(0)
        lock.truncate()
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def _ready(worktree: str, env: dict, out) -> str:
    """The worktree's .venv and node_modules as its files want them: '' when ready, else what failed."""
    venv = os.path.join(worktree, ".venv")
    digest = _digest(worktree, ["pyproject.toml", "setup.py", "requirements.txt"])
    if not os.path.exists(os.path.join(venv, "bin", "python")):
        # (the interpreter itself, not a venv's link to it: the live checkout's .venv may come first on PATH)
        python = os.path.realpath(shutil.which("python3.13") or shutil.which("python3.12") or shutil.which("python3.11")
                                  or sys.executable)
        _say(f"golive: a .venv for {worktree} ({python})")
        if subprocess.run([python, "-m", "venv", venv], stdout=out, stderr=subprocess.STDOUT).returncode != 0:
            return "python -m venv"
    if not _stamped(venv, digest):
        _say("golive: pip install -e '.[platform,dev]' (its dependencies changed)")
        if subprocess.run([os.path.join(venv, "bin", "pip"), "install", "-q", "-e", ".[platform,dev]"], cwd=worktree,
                          env=env, stdout=out, stderr=subprocess.STDOUT).returncode != 0:
            return "pip install"
        _stamp(venv, digest)
    modules = os.path.join(worktree, "node_modules")
    digest = _digest(worktree, ["pnpm-lock.yaml", "pnpm-workspace.yaml"])
    if not os.path.isdir(modules) or not _stamped(modules, digest):
        _say("golive: pnpm install --frozen-lockfile (the lockfile changed)")
        if subprocess.run(["corepack", "pnpm", "install", "--frozen-lockfile", "--ignore-scripts"], cwd=worktree,
                          env=env, stdout=out, stderr=subprocess.STDOUT).returncode != 0:
            return "pnpm install"
        _stamp(modules, digest)
    return ""


def inner(base: str, head: str, log: str, since: float) -> int:
    """In the worktree, at the target: the plan, run, and its summary."""
    from .plan import Selector
    from .runners import Runner, run_plan
    plan = Selector().plan_refs(base, head)
    with open(log, "a", encoding="utf-8") as out:
        out.write(plan.summary(tests=True) + "\n")
        out.flush()
        runner = Runner(log=out)
        rc = run_plan(plan, runner=runner)
    took = time.time() - since
    counts = plan.counts()
    head_line = (f"go-live check {base[:8]}..{head[:8]}: {'PASSED' if rc == 0 else 'FAILED'} in {_minutes(took)}"
                 f" -- {sum(n for n, _ in counts.values())} of {sum(t for _, t in counts.values())} tests selected")
    lines = [head_line]
    if plan.everything:
        lines.append(f"  every test: {plan.everything[0]}")
    for s in runner.steps:
        lines.append(f"  {s.name:20} {str(s.count) + ' ' if s.count else '':>5}{'passed' if s.ok else 'FAILED':7}"
                     f" {_minutes(s.seconds)}")
        lines += [f"      {f}" for f in s.failed]
    if not runner.steps:
        lines.append("  nothing to run: the range changes no test's parts")
    lines.append(f"  log: {log}")
    print("\n".join(lines), flush=True)
    return rc
