"""Dies with the Python server (15.12): it holds the TypeScript platform's merge to the Python one's while both are.

The live documents' merge, parity (DESIGN.md, "Step 15", phase 15.7 and choice 8): the same changes merged by the
Python server's livedocs.py and by the TypeScript platform's library, @galaxia/livedocs (frontend/packages/livedocs) --
the same text, the same conflicts (where, what the file had, what it has, whether the zone's), the same count kept --
and difflib's SequenceMatcher and its port (difflib.ts) giving the same matching blocks and opcodes, autojunk and junk
and all, on a large random corpus.

The corpus: successive versions of files of this repository's own history (git's: a few files edited often, each
version an edit of the one before), merged three ways in the orders an editor meets them (the pages' lines a version,
the file's the next; one reverted; one ahead), with conflict zones and conflicts still open at random lines and the
"never asked" hold; where the checkout has no history (a shallow clone), and always besides, histories made of the
files as they are by random edits -- lines changed, put in, taken out, moved, a character within a line, wide
characters among them. Each case is made by Python here and by the library in Node (test/parity-driver.ts, its types
stripped), and compared whole."""
import difflib
import json
import os
import random
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.server import livedocs  # noqa: E402

DRIVER = os.path.join(ROOT, "frontend", "packages", "livedocs", "test", "parity-driver.ts")
#: files of this repository edited often, and how many of their first lines a version is cut to (DESIGN.md's are many)
HISTORIES = {"DESIGN.md": 2500, "tests/test_layers.py": None, "pyproject.toml": None, "README.md": None,
             "application_layer/server/app_host.py": None, "application_layer/server/server.py": None,
             "application_layer/interface/README.md": None, "application_layer/server/livedocs.py": None}
VERSIONS = 9             # the latest versions of each read
WIDE = ["😀", "é", "日本", "\t", "  ", "x = 1", "return", "#", "\r"]


def node() -> str:
    return shutil.which("node") or ""


def run_ts(cases: list) -> list:
    done = subprocess.run([node(), "--experimental-strip-types", "--no-warnings", DRIVER],
                          input=json.dumps(cases).encode(), capture_output=True, timeout=600, cwd=ROOT)
    if done.returncode:
        raise AssertionError(done.stderr.decode()[-2000:])
    return json.loads(done.stdout)


def py_opcodes(case: dict) -> dict:
    a, b = case["opcodes"]
    junk = (lambda s: s.strip() == "") if case.get("junk") == "blank" else None
    m = difflib.SequenceMatcher(junk, a, b, autojunk=case.get("autojunk", True))
    return {"opcodes": [list(o) for o in m.get_opcodes()], "blocks": [list(b) for b in m.get_matching_blocks()]}


def py_merge(case: dict) -> dict:
    base, mine, theirs = case["merge"]
    text, found, kept = livedocs.merge(base, mine, theirs, [tuple(g) for g in case.get("guard", [])],
                                       [tuple(h) for h in case.get("held", [])], theirs_wins=case.get("theirs_wins", False))
    return {"text": text, "conflicts": [list(c) for c in found], "kept": kept}


def history(path: str, cut) -> list:
    """The file's latest VERSIONS versions, the oldest first ([] where git has none)."""
    try:
        done = subprocess.run(["git", "-C", ROOT, "log", "--format=%H", f"-n{VERSIONS * 3}", "--", path],
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for commit in done.stdout.split()[::3][:VERSIONS]:
        shown = subprocess.run(["git", "-C", ROOT, "show", f"{commit}:{path}"], capture_output=True, timeout=60)
        if shown.returncode == 0:
            try:
                text = shown.stdout.decode("utf-8")
            except UnicodeDecodeError:
                continue
            out.append("".join(text.splitlines(True)[:cut]) if cut else text)
    return out[::-1]


def edited(rng: random.Random, text: str, n: int) -> str:
    """`text` with `n` random edits: a line changed, put in, taken out or moved; a character within one."""
    lines = text.splitlines(True)
    for _ in range(n):
        at = rng.randrange(len(lines) + 1)
        what = rng.random()
        new = rng.choice(WIDE) + rng.choice(["", " " + rng.choice(WIDE)]) + "\n"
        if what < 0.3 and at < len(lines):
            lines[at] = new
        elif what < 0.55:
            lines.insert(at, new)
        elif what < 0.75 and at < len(lines):
            del lines[at]
        elif what < 0.85 and at < len(lines) and len(lines) > 2:
            line = lines.pop(at)
            lines.insert(rng.randrange(len(lines) + 1), line)
        elif at < len(lines) and lines[at]:
            line = lines[at]
            k = rng.randrange(len(line))
            lines[at] = line[:k] + rng.choice(WIDE) + line[k:]
    return "".join(lines)


def ranges(rng: random.Random, text: str, n: int) -> list:
    count = len(text.splitlines()) + 1
    out = []
    for _ in range(n):
        a = rng.randrange(count)
        out.append([a, min(count, a + rng.choice([0, 1, 1, 2, 5]))])
    return out


def merges() -> list:
    rng = random.Random(15_7)
    cases = []

    def add(base, mine, theirs):
        cases.append({"merge": [base, mine, theirs]})
        cases.append({"merge": [base, mine, theirs], "guard": ranges(rng, mine, 3), "held": ranges(rng, mine, 2)})
        cases.append({"merge": [base, mine, theirs], "held": ranges(rng, mine, 1), "theirs_wins": True})

    for path, cut in HISTORIES.items():
        v = history(path, cut)
        for i in range(len(v) - 2):
            add(v[i], v[i + 1], v[i + 2])                   # the pages a version behind the file
            add(v[i], v[i + 2], v[i + 1])                   # the pages ahead of it
            add(v[i + 1], v[i], v[i + 2])                   # the pages' lines reverted
        with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
            now = "".join(fh.read().splitlines(True)[:cut or 400])
        for _ in range(12):                                 # histories made by random edits
            lo = rng.randrange(max(1, len(now.splitlines()) - 120))
            base = "".join(now.splitlines(True)[lo:lo + rng.choice([5, 30, 120])])
            add(base, edited(rng, base, rng.randint(1, 8)), edited(rng, base, rng.randint(1, 8)))
    alphabet = ["a\n", "b\n", "c\n", "d\n", "😀\n", "e"]
    for _ in range(400):                                    # small texts, many collisions
        base = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12)))
        add(base, edited(rng, base, rng.randint(0, 3)), edited(rng, base, rng.randint(0, 3)))
    return cases


def opcode_cases() -> list:
    rng = random.Random(7_15)
    cases = []
    lines = ["a\n", "b\n", "c\n", "\n", "   \n", "x = 1\n", "😀\n", "end"]
    for _ in range(1500):                                   # lists of lines, few kinds
        a = [rng.choice(lines[:rng.randint(1, 8)]) for _ in range(rng.randint(0, 40))]
        b = [rng.choice(lines[:rng.randint(1, 8)]) for _ in range(rng.randint(0, 40))]
        cases.append({"opcodes": [a, b], "autojunk": rng.random() < 0.5, **({"junk": "blank"} if rng.random() < 0.2 else {})})
    for _ in range(300):                                    # long ones: autojunk's popular elements (b of 200 or more)
        weights = [rng.random() ** 3 for _ in lines]
        a = rng.choices(lines, weights, k=rng.randint(150, 500))
        b = rng.choices(lines, weights, k=rng.randint(190, 600))
        cases.append({"opcodes": [a, b], "autojunk": rng.random() < 0.7, **({"junk": "blank"} if rng.random() < 0.2 else {})})
    chars = "ab\n😀é "
    for _ in range(1500):                                   # texts, by character (code points)
        a = "".join(rng.choice(chars) for _ in range(rng.randint(0, 60)))
        b = "".join(rng.choice(chars) for _ in range(rng.randint(0, 60)))
        cases.append({"opcodes": [a, b], "autojunk": rng.random() < 0.5})
    for _ in range(200):
        a = "".join(rng.choice(chars) for _ in range(rng.randint(150, 400)))
        b = "".join(rng.choice(chars) for _ in range(rng.randint(200, 450)))
        cases.append({"opcodes": [a, b], "autojunk": rng.random() < 0.7})
    return cases


@unittest.skipUnless(node(), "Node is not installed")
class ParityTest(unittest.TestCase):
    def check(self, cases: list, made) -> None:
        theirs = run_ts(cases)
        self.assertEqual(len(theirs), len(cases))
        differ = [i for i, (case, got) in enumerate(zip(cases, theirs)) if made(case) != got]
        if differ:
            i = differ[0]
            self.fail(f"{len(differ)} of {len(cases)} differ; the first: {json.dumps(cases[i])[:2000]}\n"
                      f"python: {json.dumps(made(cases[i]))[:2000]}\nts:     {json.dumps(theirs[i])[:2000]}")

    def test_sequence_matcher_s_opcodes_and_blocks(self):
        self.check(opcode_cases(), py_opcodes)

    def test_merges_of_real_histories_and_random_edits(self):
        cases = merges()
        made = [py_merge(c) for c in cases]
        self.assertGreater(sum(bool(m["conflicts"]) for m in made), len(cases) // 10)   # conflicts among them
        by = {id(c): m for c, m in zip(cases, made)}
        self.check(cases, lambda c: by[id(c)])


if __name__ == "__main__":
    unittest.main()
