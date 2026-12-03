"""The map's own checks (tests/test_selection.py runs them; `python -m tests.selection check` says them): what is
wrong with parts.toml against the repository as it is."""

import fnmatch
import os
from typing import Dict, List

from .model import Map, matches_any
from .found import SPEC_DIRS, untagged
from .plan import Selector
from . import quarantine


def unmapped_files(m: Map) -> List[str]:
    """Files that are no part's, no test's, not the shared base's nor docs: each would select every test."""
    s = Selector(m)
    return [f for f in m.files if s.classify(f) == "unmapped"]


def undeclared_imports(m: Map) -> Dict[str, Dict[str, str]]:
    """part -> {part it imports but does not declare: where} (Python)."""
    out: Dict[str, Dict[str, str]] = {}
    for src, targets in m.py_part_imports().items():
        missing = {dst: why for dst, why in targets.items() if dst not in m.declared(src)}
        if missing:
            out[src] = missing
    return out


def unknown_names(m: Map) -> List[str]:
    """Parts named in deps, groups, tags and checks that the map has not; groups named that it has not."""
    wrong = []
    names = set(m.parts)

    def look(where: str, items: List[str]) -> None:
        for n in items:
            if n.startswith("@"):
                if n[1:] not in m.groups:
                    wrong.append(f"{where}: no group {n}")
            elif n not in names:
                wrong.append(f"{where}: no part {n}")

    for p, d in m.parts.items():
        look(f"parts.{p}.deps", d.get("deps", []))
    for g, items in m.groups.items():
        look(f"groups.{g}", items)
    for i, t in enumerate(m.tags()):
        look(f"tag {i} ({t.get('why', '')[:40]})", t["parts"])
    for c, d in m.data.get("checks", {}).items():
        look(f"checks.{c}", d.get("parts", []))
    return wrong


def stale_entries(m: Map) -> List[str]:
    """Paths no file matches, tag and support globs no test matches, suite modules that are gone."""
    from .model import Pattern
    wrong = []
    for p, d in m.parts.items():
        for path in d.get("paths", []):
            pat = Pattern(path)
            if not any(pat.matches(f) for f in m.files):
                wrong.append(f"parts.{p}: {path} matches no file")
    tests = m.tests()
    for i, t in enumerate(m.tags()):
        for g in t["tests"]:
            if not any(fnmatch.fnmatchcase(tid, g) for tid in tests):
                wrong.append(f"tag {i}: {g} matches no test")
    for s in m.data.get("support", []):
        for g in s["tests"]:
            if not any(fnmatch.fnmatchcase(tid, g) for tid in tests):
                wrong.append(f"support {s['paths']}: {g} matches no test")
    for mod in m.data.get("suites", {}).get("python-ts", {}).get("modules", []):
        if not any(t.run.split(".")[0] == mod for t in tests.values() if t.suite == "python"):
            wrong.append(f"suites.python-ts: no test module {mod}")
    wrong += [f"unrun: {f} is no file" for f in m.data.get("unrun", {}) if f not in m.files]
    wrong += [f"always: no test {t}" for t in m.data.get("always", {}).get("tests", []) if t not in m.tests()]
    for doc, ids in m.docs_checked.items():
        wrong += [f"docs.checked_by {doc}: no test {i}" for i in ids if i not in tests]
    return wrong


def tests_run_by_nothing(m: Map) -> List[str]:
    """Test files the plan never runs: a browser test outside the known folders, a Python test module in a folder no
    discovery reaches, a unit test file outside any package."""
    tests = m.tests()
    own = {f for t in tests.values() for f in t.files}
    unrun = m.data.get("unrun", {})
    s = Selector(m)
    wrong = []
    for f in m.files:
        if f in own or f in unrun or (f.startswith("tests/") and s.support_tests(f)):
            continue
        name = os.path.basename(f)
        if name.endswith(".spec.ts"):
            wrong.append(f"{f}: a browser test in no folder the plan knows ({', '.join(SPEC_DIRS)})")
        elif f.startswith("tests/") and name.startswith("test") and name.endswith(".py"):
            wrong.append(f"{f}: a test module unittest's discovery does not reach (a folder that is no package)")
        elif ".test." in name and f.endswith((".ts", ".tsx", ".mjs", ".js")) and not f.startswith("build.test"):
            wrong.append(f"{f}: a unit test of no package with a test script")
    return wrong


def problems(m: Map) -> Dict[str, List[str]]:
    """Every check's findings, by check (empty lists: all is well)."""
    tests = m.tests()
    return {
        "unmapped files": unmapped_files(m),
        "undeclared imports": [f"{src} -> {dst} ({why})" for src, d in sorted(undeclared_imports(m).items())
                               for dst, why in sorted(d.items())],
        "unknown names": unknown_names(m),
        "stale entries": stale_entries(m),
        "tests with no part": untagged(tests, m.data.get("always", {}).get("tests", [])),
        "tests run by nothing": tests_run_by_nothing(m),
        "quarantine": quarantine.problems(tests),
    }
