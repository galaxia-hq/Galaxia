"""The executor's search (DESIGN.md, "Step 23", 4): ripgrep where it is installed (RG), else Python's own -- the same
answers either way, but that ripgrep leaves out what .gitignore names and Python's walk does not read it (both leave
out hidden files and folders, .git among them, and binary files).

    grep {pattern, path?, glob?, ignore_case?, files?, max?, call?}
        lines matching `pattern` (a regular expression) in the files under `path` (one file, or a folder; the
        instance's folder by default) whose names match `glob` -> {matches: [{path, line, text}], cut?}; `files`: the
        files alone -> {files: [...], cut?}. At most `max` (MOST) of them: `cut`, how many more
    glob {pattern, path?, max?, call?}
        the files under `path` whose path from it matches `pattern` (`*` within a folder's name, `**` across folders,
        `?`, `[...]`), newest first -> {files: [...], cut?}

What each found is recorded (`file_touched`, how "hit"): a file's matching lines, or its name listed."""
import fnmatch
import json
import os
import re
import shutil
import subprocess
from typing import Iterator, List, Optional, Tuple

from galaxia_app import Invalid, NotFound

from . import places, records

MOST = 1000                # the most matches (or files) one search answers
TEXT_CHARS = 2000          # the most of a matching line shown
MOST_RECORDED = 200        # the most files one search records
RG: Optional[str] = shutil.which("rg")


def _root(here, args: dict) -> places.Place:
    p = places.place(here, args.get("path") or places.folder_of(here))
    if not os.path.exists(p.real):
        raise NotFound(f"{p.path}: nothing there")
    return p


def _most(args: dict) -> int:
    return max(1, min(int(args.get("max") or MOST), 100_000))


def _hidden(name: str) -> bool:
    return name.startswith(".")


def _walk(top: str) -> Iterator[str]:
    """Every file under `top` (itself, if a file), hidden ones and folders left out, in a steady order."""
    if os.path.isfile(top):
        yield top
        return
    for folder, dirs, names in os.walk(top):
        dirs[:] = sorted(d for d in dirs if not _hidden(d))
        for n in sorted(names):
            if not _hidden(n):
                yield os.path.join(folder, n)


def _glob_matches(pattern: str, rel: str) -> bool:
    """Whether `rel` (a path from where the search began) is `glob`'s, as ripgrep's --glob takes one: a pattern with
    no "/" matches a file's name, wherever it is."""
    if "/" not in pattern.strip("/"):
        return fnmatch.fnmatchcase(os.path.basename(rel), pattern)
    return bool(translate(pattern.lstrip("/")).match(rel))


def translate(pattern: str) -> "re.Pattern":
    """A path pattern as a regular expression: `**/` any folders (none too), `**` anything, `*` and `?` within one
    name, `[...]` one of."""
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif c == "*":
            out, i = out + "[^/]*", i + 1
        elif c == "?":
            out, i = out + "[^/]", i + 1
        elif c == "[":
            j = pattern.find("]", i + 2)
            if j < 0:
                out, i = out + re.escape(c), i + 1
            else:
                body = pattern[i + 1:j]
                out, i = out + "[" + ("^" + body[1:] if body.startswith("!") else body) + "]", j + 1
        else:
            out, i = out + re.escape(c), i + 1
    return re.compile(out + r"\Z")


def _binary(path: str) -> bool:
    try:
        with open(path, "rb") as fh:
            return b"\x00" in fh.read(8192)
    except OSError:
        return True


def _python_grep(top: str, regex: "re.Pattern", glob: Optional[str], files: bool,
                 most: int) -> Tuple[list, int]:
    found: list = []
    more = 0
    for path in _walk(top):
        rel = os.path.relpath(path, top) if os.path.isdir(top) else os.path.basename(path)
        if glob and not _glob_matches(glob, rel):
            continue
        if _binary(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for n, line in enumerate(fh, 1):
                    if not regex.search(line):
                        continue
                    if files:
                        if len(found) < most:
                            found.append(path)
                        else:
                            more += 1
                        break
                    if len(found) < most:
                        found.append({"path": path, "line": n, "text": line.rstrip("\n")[:TEXT_CHARS]})
                    else:
                        more += 1
        except OSError:
            continue
    return found, more


def _rg_grep(top: str, pattern: str, ignore_case: bool, glob: Optional[str], files: bool,
             most: int) -> Tuple[list, int]:
    argv = [RG, "--no-config", "--color", "never"] + (["-i"] if ignore_case else []) + \
        (["--glob", glob] if glob else []) + (["-l"] if files else ["--json"]) + ["-e", pattern, "--", top]
    got = subprocess.run(argv, capture_output=True, timeout=120)
    if got.returncode not in (0, 1):
        raise Invalid(f"grep: {got.stderr.decode('utf-8', 'replace').strip()[:500]}")
    found: list = []
    more = 0
    for raw in got.stdout.decode("utf-8", "replace").splitlines():
        if files:
            item = raw
        else:
            msg = json.loads(raw)
            if msg.get("type") != "match":
                continue
            d = msg["data"]
            item = {"path": d["path"].get("text", ""), "line": d.get("line_number"),
                    "text": (d["lines"].get("text") or "").rstrip("\n")[:TEXT_CHARS]}
        if len(found) < most:
            found.append(item)
        else:
            more += 1
    return found, more


def grep(here, args: dict, caller) -> dict:
    pattern = args.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        raise Invalid("pattern: a regular expression, please")
    root = _root(here, args)
    ignore_case, files, glob = bool(args.get("ignore_case")), bool(args.get("files")), args.get("glob") or None
    most = _most(args)
    if RG:
        found, more = _rg_grep(root.path, pattern, ignore_case, glob, files, most)
    else:
        try:
            regex = re.compile(pattern, re.IGNORECASE if ignore_case else 0)
        except re.error as exc:
            raise Invalid(f"pattern: {exc}") from None
        found, more = _python_grep(root.path, regex, glob, files, most)
    call = records.call_id(args)
    if files:
        records.insert(here, caller, [records.touched(call, f, "hit", {"listed": True})
                                      for f in found[:MOST_RECORDED]])
        return {"files": found, **({"cut": more} if more else {})}
    hits: dict = {}
    for m in found:
        if m["path"] in hits or len(hits) < MOST_RECORDED:
            hits.setdefault(m["path"], []).append([m["line"], m["text"][:records.LINE_CHARS]])
    records.insert(here, caller, [records.touched(call, path, "hit", {"hits": h[:records.MAX_LINES]})
                                  for path, h in hits.items()])
    return {"matches": found, **({"cut": more} if more else {})}


def _listed(top: str) -> Iterator[str]:
    """The files under `top`: ripgrep's list (what .gitignore names left out), else the walk's."""
    if RG and os.path.isdir(top):
        got = subprocess.run([RG, "--no-config", "--files", "--", top], capture_output=True, timeout=120)
        if got.returncode in (0, 1):
            yield from got.stdout.decode("utf-8", "replace").splitlines()
            return
    yield from _walk(top)


def glob(here, args: dict, caller) -> dict:
    pattern = args.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        raise Invalid("pattern: a path pattern (`**/*.py`), please")
    root = _root(here, args)
    regex = translate(pattern.lstrip("/"))
    found: List[Tuple[float, str]] = []
    for path in _listed(root.path):
        rel = os.path.relpath(path, root.path)
        if regex.match(rel):
            try:
                found.append((os.stat(path).st_mtime, path))
            except OSError:
                continue
    found.sort(key=lambda f: (-f[0], f[1]))
    most = _most(args)
    shown = [p for _, p in found[:most]]
    call = records.call_id(args)
    records.insert(here, caller, [records.touched(call, f, "hit", {"listed": True}) for f in shown[:MOST_RECORDED]])
    return {"files": shown, **({"cut": len(found) - most} if len(found) > most else {})}
