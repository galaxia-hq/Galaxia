"""Every test the plan can choose, each with its own files and its parts (parts.toml's header says how)."""

import os
import re
from typing import Dict, Iterable, List, Set

from .model import Map, Test, matches_any

TESTS = "tests"
CONTEXT = "tests/context"
SPEC_DIRS = {                                   # browser tests: folder -> suite
    "frontend/compositor/e2e": "playwright",
    "frontend/desktop/e2e": "desktop-e2e",
    "tests/apps/notepad/e2e": "app-e2e",
}
PACKAGE_TEST = re.compile(r"(\.test\.[cm]?[jt]sx?$)|(/test/)|(/__tests__/)")
NODE_SCRIPTS = ("test", "typecheck", "format:check")


def conformance_parts(m: Map) -> List[str]:
    folder = os.path.join(m.root, TESTS, "platform_conformance", "parts")
    return sorted(n[:-3] for n in os.listdir(folder) if n.endswith(".py") and not n.startswith("_"))


def python_modules(m: Map) -> List[str]:
    """tests/'s test modules as unittest's discovery finds them (tests/ the top: its own modules, its packages')."""
    out = []
    for f in m.files:
        if not (f.startswith(TESTS + "/") and f.endswith(".py")):
            continue
        name = os.path.basename(f)
        if not name.startswith("test"):
            continue
        folder = os.path.dirname(f)
        # a module in a package of tests/ (every folder between tests/ and it a package), or at tests/'s top
        chain, ok = folder, True
        while chain != TESTS:
            if not os.path.isfile(os.path.join(m.root, chain, "__init__.py")):
                ok = False
                break
            chain = os.path.dirname(chain)
        if ok:
            out.append(f)
    return sorted(out)


def _closure(m: Map, start: str, imports) -> Set[str]:
    """The files `start` imports, and those its test helpers import, at any depth (outside tests' own folders the
    first file reached: a part's file, or the harness's, whose imports are the part's)."""
    seen: Set[str] = set()
    todo = [start]
    while todo:
        f = todo.pop()
        for g in imports(f):
            if g in seen:
                continue
            seen.add(g)
            if _is_test_side(g):
                todo.append(g)
    return seen


def _is_test_side(path: str) -> bool:
    return path.startswith(TESTS + "/") or any(path.startswith(d + "/") for d in SPEC_DIRS)


def _tag_by_files(m: Map, t: Test, files: Set[str], harness: List[str]) -> None:
    for g in sorted(files):
        part = m.part_of(g)
        if part:
            t.tag(part, f"imports {g}")
        elif any(g.startswith(h) for h in harness):
            for p in sorted(m.expand(["@stack"])):
                t.tag(p, f"starts a platform (imports {g})")


def find_tests(m: Map) -> Dict[str, Test]:
    tests: Dict[str, Test] = {}
    harness = [h.replace(".", "/") + "/" for h in m.data.get("suites", {}).get("python", {}).get("harness", [])]
    uses: Dict[str, Set[str]] = {}                  # a helper file -> the tests importing it

    def add(t: Test, closure: Set[str]) -> None:
        tests[t.id] = t
        for g in closure:
            if _is_test_side(g):
                uses.setdefault(g, set()).add(t.id)

    # -- Python: tests/ (python), tests/context (context)
    for f in python_modules(m):
        module = f[len(TESTS) + 1:-3].replace("/", ".")
        closure = _closure(m, f, m.py_imports)
        if f.startswith(CONTEXT + "/"):
            items = [Test(f"ctx:{module.split('.', 1)[1]}", "context", module, {f})]
        elif module == "test_platform_conformance":
            items = [Test(f"py:{module}.ConformanceTest.test_{p}", "python", f"{module}.ConformanceTest.test_{p}",
                          {f, f"tests/platform_conformance/parts/{p}.py",
                           f"tests/platform_conformance/recorded/{p}.json"}) for p in conformance_parts(m)]
            items += [Test(f"py:{module}.{c}", "python", f"{module}.{c}", {f}) for c in ("SortedTest", "RecordedTest")]
        else:
            items = [Test(f"py:{module}", "python", module, {f})]
        for t in items:
            _tag_by_files(m, t, closure, harness)
            add(t, closure)

    # -- the TypeScript plugins' tests (tests/context/ts), one item
    ts_files = [f for f in m.files if f.startswith(CONTEXT + "/ts/")]
    if ts_files:
        t = Test("ctx:ts", "context", "tests/context/ts", set(ts_files))
        closure: Set[str] = set()
        for f in ts_files:
            closure |= _closure(m, f, m.ts_imports)
        _tag_by_files(m, t, closure, [])
        add(t, closure)

    # -- each workspace package's own checks: its typecheck, unit tests, formatting
    for name, folder in sorted(m.packages().items()):
        scripts = m.package_json(os.path.join(folder, "package.json")).get("scripts", {})
        if not any(s in scripts for s in NODE_SCRIPTS) or folder.startswith(tuple(SPEC_DIRS)):
            continue
        own = [f for f in m.files if f.startswith(folder + "/")]
        t = Test(f"node:{name}", "node", name)
        closure = set()
        for f in own:
            if PACKAGE_TEST.search("/" + f[len(folder):]) or f.startswith(TESTS + "/"):
                t.files.add(f)
                if f.endswith((".ts", ".tsx", ".mjs", ".js")):
                    closure |= _closure(m, f, m.ts_imports)
            part = m.part_of(f)
            if part:
                t.tag(part, f"its package's own ({folder})")
        _tag_by_files(m, t, closure, [])
        add(t, closure)

    # -- the repository's checks (parts.toml's [checks])
    for name, c in m.data.get("checks", {}).items():
        t = Test(f"check:{name}", "checks", c["run"], set(c.get("files", [])))
        for p in sorted(m.expand(c.get("parts", []))):
            t.tag(p, c.get("why", "checked"))
        tests[t.id] = t

    # -- browser tests: each spec file
    for folder, suite in SPEC_DIRS.items():
        for f in m.files:
            if f.startswith(folder + "/") and f.endswith(".spec.ts") and "/" not in f[len(folder) + 1:]:
                t = Test(f"pw:{f}", suite, os.path.relpath(f, os.path.dirname(folder)), {f})   # (as its runner names it)
                closure = _closure(m, f, m.ts_imports)
                _tag_by_files(m, t, closure, [])
                add(t, closure)
                for g in m.files:                  # its screenshots
                    if g.startswith(f + "-snapshots/"):
                        t.files.add(g)

    # -- the map's tags of black-box tests
    for tag in m.tags():
        hit = [t for tid, t in tests.items() if matches_any(tid, tag["tests"])]
        for t in hit:
            for p in sorted(m.expand(tag["parts"])):
                t.tag(p, f"tagged ({tag.get('why', ', '.join(tag['tests']))})")

    m.uses = uses
    return tests


def untagged(tests: Dict[str, Test], always: Iterable[str] = ()) -> List[str]:
    """Tests with no part: nothing would ever select them but a change to their own files (but those run always)."""
    return sorted(tid for tid, t in tests.items() if not t.parts and tid not in set(always))
