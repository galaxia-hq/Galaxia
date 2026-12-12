"""The moved data server's update job, run over its configured command transport.

Keep this bootstrap independent of the installed Galaxia version. The caller
sends it alongside the selected commit so an older server can update too.
"""

import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

JOB = "server-update.json"
APPLIED = "server-update-applied.json"
COMMIT = ".galaxia-commit"
SERVICES = ("log", "db-watch", "router", "server-machines")


def read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def save(path, data):
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as sink:
            json.dump(data, sink)
            sink.flush()
            os.fsync(sink.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def check(home, folder, code, epoch):
    configured = Path(read(home / "data.json").get("folder", "")).expanduser()
    if (home / configured).resolve() != folder or read(folder / "role.json").get("role") != "server":
        raise ValueError("the destination is not the configured data server")
    state = read(folder / "server-move.json")
    if (state.get("phase"), state.get("move")) != ("open", epoch):
        raise ValueError("the data server moved again")
    if not (code / ".galaxia-instance.json").is_file() or (code / ".git").exists():
        raise ValueError("the data server's code is not a Galaxia-managed copy")


def status(folder, code, epoch):
    run = folder / "run"
    job = read(run / JOB)
    if job.get("epoch") != epoch:
        job = {}
    applied = read(run / APPLIED)
    if job.get("state") == "running":
        with (folder / "server-switch.lock").open("r") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                # Refresh after taking the lock since the worker may have just finished.
                job = read(run / JOB)
                applied = read(run / APPLIED)
                if job.get("state") == "running":
                    job.update(state="failed", detail="the server update worker exited")
    try:
        commit = (code / COMMIT).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        commit = ""
    revision = applied.get("commit") if applied.get("epoch") == epoch and applied.get("commit") == commit else None
    return {"commit": commit, "applied": revision, "job": job}


def install(code, target, archive):
    installer = [str(code / ".venv/bin/python"), "-m", "pip", "install", "--disable-pip-version-check", "-e", "."]
    if not hasattr(tarfile, "data_filter"):
        raise ValueError("the server's Python needs tarfile extraction filters to install an update")
    deleted = read(archive.with_suffix(".json"))
    with tarfile.open(archive, "r:gz") as source:
        _install(code, target, source, deleted, installer)


def _install(code, target, source, deleted, installer):
    with tempfile.TemporaryFile() as backup:
        changed = set(deleted) | {member.name for member in source.getmembers() if not member.isdir()} | {COMMIT}
        with tarfile.open(fileobj=backup, mode="w") as saved:
            for name in sorted(changed):
                path = code / name
                if not path.parent.resolve().is_relative_to(code) or path.is_dir() and not path.is_symlink():
                    raise ValueError(f"cannot replace the existing path {path}")
                if os.path.lexists(path):
                    saved.add(path, arcname=name, recursive=False)
        try:
            for name in changed:
                path = code / name
                if path.is_symlink() or name in deleted:
                    path.unlink(missing_ok=True)
            source.extractall(code, filter="data")
            subprocess.run(installer, cwd=code, check=True, timeout=1800)
            (code / COMMIT).write_text(target + "\n", encoding="utf-8")
        except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError):
            for name in changed:
                (code / name).unlink(missing_ok=True)
            backup.seek(0)
            with tarfile.open(fileobj=backup) as saved:
                saved.extractall(code, filter="data")
            raise


def run_update(folder, code, epoch, target, names, full, archive, log):
    run = folder / "run"
    job = {"epoch": epoch, "target": target, "state": "running", "detail": ""}
    command = [str(code / ".venv/bin/galaxia"), "--home", str(folder)]

    def step(detail):
        save(run / JOB, dict(job, detail=detail))

    def invoke(words, timeout):
        subprocess.run(words, cwd=code, check=True, timeout=timeout)

    try:
        step("Installing the selected commit")
        install(code, target, archive)
        step("Restarting the data server")
        if full:
            invoke([*command, "server", "stop", "--folder", str(folder), "--force"], 120)
        elif names:
            invoke([*command, "restart", *(f"--{name}" for name in names)], 300)
        step("Checking that the data server is ready")
        invoke([*command, "server", "start", "--folder", str(folder)], 300)
        save(run / APPLIED, {"epoch": epoch, "commit": target})
        save(run / JOB, dict(job, state="done", detail="the data server is ready"))
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr, flush=True)
        save(run / JOB, dict(job, state="failed", detail=f"{exc}. Server log: {log}"))
    finally:
        archive.unlink(missing_ok=True)
        archive.with_suffix(".json").unlink(missing_ok=True)


def submit(home, folder, code, epoch, target, expected, names, full, source):
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", target) or set(names) - set(SERVICES):
        raise ValueError("invalid server update request")
    run = folder / "run"
    with (folder / "server-switch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            running = status(folder, code, epoch)["job"]
            if running.get("state") == "running" and running.get("target") == target:
                return
            raise ValueError("another server update or move is running") from None
        check(home, folder, code, epoch)
        before = status(folder, code, epoch)
        if before["applied"] == target and before["job"].get("state") == "done":
            return
        if before["commit"] != expected:
            raise ValueError("the data server's version changed. Check for updates again")
        logs = folder / "logs"
        logs.mkdir(exist_ok=True)
        log = logs / f"server-update-{target[:12]}.log"
        fd, name = tempfile.mkstemp(dir=run, suffix=".tar.gz")
        archive = Path(name)
        try:
            with os.fdopen(fd, "wb") as stream:
                deleted = json.loads(sys.stdin.buffer.readline())
                if not isinstance(deleted, list) or any(not isinstance(path, str) for path in deleted):
                    raise ValueError("invalid deleted file list")
                shutil.copyfileobj(sys.stdin.buffer, stream)
            save(archive.with_suffix(".json"), deleted)
            job = {"epoch": epoch, "target": target, "state": "running", "detail": "Starting the data server update"}
            save(run / JOB, job)
            args = [str(folder), str(code), epoch, target, ",".join(names), str(int(full)), name, str(log)]
            # The worker inherits the move lock and keeps it held through the restart.
            worker = source + "\nmain(sys.argv[1:], '')\n"
            with log.open("ab") as output:
                subprocess.Popen([sys.executable, "-I", "-c", worker, "work", *args], start_new_session=True,
                                 stdin=subprocess.DEVNULL, stdout=output, stderr=output, pass_fds=(lock.fileno(),))
        except (OSError, ValueError):
            archive.unlink(missing_ok=True)
            archive.with_suffix(".json").unlink(missing_ok=True)
            raise


def main(argv, source):
    action = argv[0]
    if action == "work":
        folder, code, epoch, target, services, full, archive, log = argv[1:]
        run_update(Path(folder), Path(code), epoch, target, services.split(",") if services else [],
                   full == "1", Path(archive), log)
        return
    home, folder, code = (Path(arg).expanduser().resolve() for arg in argv[1:4])
    epoch = argv[4]
    try:
        check(home, folder, code, epoch)
        if action == "start":
            target, expected, services, full = argv[5:]
            submit(home, folder, code, epoch, target, expected, services.split(",") if services else [],
                   full == "1", source)
        print(json.dumps(status(folder, code, epoch)))
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
