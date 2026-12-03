"""tests/quarantine.toml: tests that still run but whose failure fails nothing -- each with why and when it was put
there -- their results listed in the job's summary. A test leaves the list when it is fixed (or deleted)."""

import os
from typing import Dict, List, Optional

from .model import QUARANTINE_FILE, read_toml


def load(path: str = QUARANTINE_FILE) -> List[dict]:
    if not os.path.exists(path):
        return []
    return read_toml(path).get("test", [])


def _unittest_id(entry_id: str) -> Optional[str]:
    """py:test_x.C.t -> test_x.C.t; ctx:test_x -> context.test_x (unittest's names)."""
    kind, _, rest = entry_id.partition(":")
    return {"py": rest, "ctx": "context." + rest}.get(kind)


def for_unittest(test_id: str, platform: str, entries: Optional[List[dict]] = None) -> Optional[dict]:
    """The entry quarantining a unittest test (its id as unittest names it: module.Class.method), on this platform."""
    for e in load() if entries is None else entries:
        name = _unittest_id(e["id"])
        if name and (test_id == name or test_id.startswith(name + ".")) and e.get("platform", "any") in ("any", platform):
            return e
    return None


def for_playwright(spec_file: str, titles: List[str], entries: Optional[List[dict]] = None) -> Optional[dict]:
    """The entry quarantining a browser test: its spec file (as the report names it, relative to its folder) and its
    title (the test's own, or its describe blocks' and its joined by " › ")."""
    for e in load() if entries is None else entries:
        if not e["id"].startswith("pw:"):
            continue
        path = e["id"][3:]
        if not (path == spec_file or path.endswith("/" + spec_file)):
            continue
        title = e.get("title")
        if title is None or title in titles or title == " › ".join(titles):
            return e
    return None


def problems(tests: Dict[str, object], entries: Optional[List[dict]] = None, root: str = "") -> List[str]:
    """Entries naming no test there is, without a reason or a date."""
    from .model import ROOT
    root = root or ROOT
    wrong = []
    for e in load() if entries is None else entries:
        tid = e.get("id", "")
        for key in ("reason", "added"):
            if not e.get(key):
                wrong.append(f"{tid}: no {key}")
        if tid.startswith("pw:"):
            path = os.path.join(root, tid[3:])
            if not os.path.isfile(path):
                wrong.append(f"{tid}: no such spec file")
            elif e.get("title"):
                with open(path, encoding="utf-8") as fh:
                    if e["title"] not in fh.read():
                        wrong.append(f"{tid}: no test titled {e['title']!r}")
            continue
        base = tid.split(".")[0]
        if not any(t == base or t.startswith(base + ".") for t in tests):
            wrong.append(f"{tid}: no such test module")
            continue
        parts = tid.split(":", 1)[1].split(".")
        if len(parts) == 3 and tid not in tests:                  # module.Class.method: the method is there
            folder = "tests/context" if tid.startswith("ctx:") else "tests"
            with open(os.path.join(root, folder, parts[0] + ".py"), encoding="utf-8") as fh:
                text = fh.read()
            if f"class {parts[1]}" not in text or f"def {parts[2]}(" not in text:
                wrong.append(f"{tid}: no such test")
        if e.get("platform", "any") not in ("any", "python", "ts"):
            wrong.append(f"{tid}: platform is any, python or ts")
    return wrong
