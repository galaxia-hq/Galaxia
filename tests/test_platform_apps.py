"""The host names no app (DESIGN.md, "Apps: the platform"; application_layer/server/DESIGN.md, rule 3; DESIGN.md,
"Apps: plan" C): no module of its server, no part of its page or of the desktop app, none of its commands an agent runs
and nothing it tells agents says the name of one of the apps of Galaxia's index -- it reaches each only through the
app host and the app contract (a capability, a manifest key, an intent, an app that offers an agent), as it would one
written by anyone else -- and mcp.py's tools/list record."""
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import tokenize
import time
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from application_layer.server import mcp  # noqa: E402

PLATFORM = os.path.join(ROOT, "application_layer", "server")
#: Where stage 3 moved part of the platform's code: the agent layer's packages, and the home's kit both layers use.
MOVED_TO = ("agent_layer/log", "agent_layer/state", "agent_layer/runtime", "agent_layer/coordination", "home_kit")
#: Galaxia's commands an agent runs, in ag (a dependency since stage 8: DESIGN.md): `ag actors`, `ag apps`, and agapps.
CLI = ("ag/cli/actors.py", "ag/cli/apps.py", "ag/cli/pylib/agapps.py")
#: What agents are told by the host: the coordinator agent's instructions, and the guide every actor is given (ag's).
TOLD = ("agent_layer/coordination/gatherer_agent.md", "ag/ag_policies/proactive_context_manager/core/prompts.py")
#: The folder that holds ag's package where it is installed: its files named above are found there.
AG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(importlib.util.find_spec("ag").origin)))


def _source(name: str) -> str:
    """A file named as above: ag's where it is installed, the rest this repository's."""
    return os.path.join(AG_ROOT if name.startswith("ag/") else ROOT, name)
#: The page's code, the packages it is built on and the desktop app's (TypeScript; its tests, and what is generated,
#: aside).
PAGE = ("frontend/compositor/src", "frontend/packages", "frontend/desktop/src")
OWN: set = set()                                                  # none of the platform's modules is an app's own
#: The apps Galaxia's index lists (application_layer/installer/index.toml: each a repository of its own), by their names
#: and labels, which no module of the host may say.
APPS = {"browser": "Browser", "docwriter": "DocWriter", "files": "Files", "latex": "LaTeX Editor", "notes": "Notes",
        "paper_news": "Paper news", "slack": "Slack"}
#: Words an app is named by that are the platform's own, from before the app was: "files", its Files view's (files.py,
#: Chat's files and commands) -- the Files app's name and label; "notes", a harness's notes (Chat's, the transcript's).
#: Not looked for: a module naming that app would not be told apart from one saying its own word.
OWN_WORDS = {"files", "notes"}
NAMES = sorted({w.lower() for name, label in APPS.items() for w in (name, label)} - OWN_WORDS)
SAID = re.compile("(?i)" + "|".join(map(re.escape, NAMES)))        # in any text, and any part of a name: DocWriters

#: What the platform's code may still say that names an app, and why it is not about one: (file, words of the line
#: where it is found).
ALLOWED = {
    ("application_layer/server/__main__.py", "webbrowser"): "Python's module that opens the page in the user's web browser",
    ("application_layer/server/__main__.py", "the browser"): "the user's web browser, which `galaxia` opens the page in",
    ("application_layer/server/__main__.py", "open a browser"): "the same",
}


def python_names(path: str) -> list:
    """Where a module's code names an app: (line, what, the line's text) of a string (not a docstring), or an
    f-string's text, that holds one's name, and of an identifier that does. Comments and docstrings say what they
    like."""
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    lines = src.split("\n")
    out, prev = [], tokenize.NEWLINE
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type in (tokenize.COMMENT, tokenize.NL):
            continue
        found = None
        if t.type == tokenize.STRING and prev not in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
            body = re.sub(r"^[A-Za-z]*('''|\"\"\"|'|\")|('''|\"\"\"|'|\")$", "", t.string)
            found = t.string[:100] if SAID.search(body) else None
        elif t.type == getattr(tokenize, "FSTRING_MIDDLE", -1) and SAID.search(t.string):
            found = t.string[:100]
        elif t.type == tokenize.NAME and SAID.search(t.string):
            found = t.string
        if found is not None:
            out.append((t.start[0], found, lines[t.start[0] - 1].strip()))
        prev = t.type
    return out


def modules() -> list:
    """The platform's modules, its server's routers (api/), and the modules of the packages part of its code moved to
    (MOVED_TO), as paths from the repository's top."""
    out = sorted("application_layer/server/" + n for n in os.listdir(PLATFORM) if n.endswith(".py")) + \
        sorted("application_layer/server/api/" + n for n in os.listdir(os.path.join(PLATFORM, "api")) if n.endswith(".py"))
    for package in MOVED_TO:
        for folder, dirs, names in os.walk(os.path.join(ROOT, package)):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            out += sorted(os.path.relpath(os.path.join(folder, n), ROOT) for n in names if n.endswith(".py"))
    return out


def _ts_code(src: str) -> str:
    """TypeScript with its comments blanked (lines kept), its strings kept."""
    out, i, n = [], 0, len(src)
    while i < n:
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("\n" * src.count("\n", i, j))
            i = j
        elif src[i] in "\"'`":
            j = i + 1
            while j < n and src[j] != src[i]:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        else:
            out.append(src[i])
            i += 1
    return "".join(out)


#: A string of the page's that names an app: one of their names as the whole string, a link to one (ag://<name>/, its
#: mark), or a label no word of the page's own is.
_TS_NAMED = re.compile(
    r"""["'`](?:%s)["'`]|ag://(?:%s)\b|/apps/mark/(?:%s)\b|(?:%s)""" % (
        "|".join(n for n in APPS if n not in OWN_WORDS), "|".join(APPS), "|".join(APPS),
        "|".join(re.escape(label) for name, label in APPS.items() if " " in label or label not in ("Browser", "Files", "Notes", "Slack"))
        + "|LaTeX editor|Paper News"))


def ts_names(path: str) -> list:
    """Where the page's (or the desktop app's) code names an app: (line, what, the line's text)."""
    with open(path, encoding="utf-8") as fh:
        code = _ts_code(fh.read())
    return [(k, m.group(0), line.strip()) for k, line in enumerate(code.split("\n"), 1) for m in [_TS_NAMED.search(line)]
            if m]


def page_files() -> list:
    out = []
    for top in PAGE:
        for folder, dirs, names in os.walk(os.path.join(ROOT, top)):
            dirs[:] = sorted(d for d in dirs if d not in ("node_modules", "dist"))
            out += sorted(os.path.relpath(os.path.join(folder, n), ROOT) for n in names
                          if re.search(r"\.(ts|tsx|cts|mts)$", n) and ".test." not in n and not n.endswith(".gen.ts"))
    return out


#: What agents are told that names an app: an app's flag of `ag actors new`, or its label.
_TOLD_NAMED = re.compile(r"--(?:%s)\b|\b(?:DocWriter|LaTeX [Ee]ditor|Paper news|the Editor|Notes app|Files app|Slack)\b"
                         % "|".join(APPS))


def _allowed(name: str, text: str) -> bool:
    return any(f == name and words in text for f, words in ALLOWED)


class OnlyTheAppsNameAnAppTest(unittest.TestCase):
    def test_the_platform_s_code_names_no_app_but_the_apps_own(self):
        found = []
        for name in modules():
            if name not in OWN:
                found += [f"{name}:{line}: {what}" for line, what, text in python_names(os.path.join(ROOT, name))
                          if not _allowed(name, text)]
        self.assertEqual(found, [], "an app named in the platform: reach it through the app host and galaxia_app's "
                                    "contract instead (DESIGN.md, 'Apps: the platform')")

    def test_galaxia_s_commands_name_no_app(self):
        found = [f"{name}:{line}: {what}" for name in CLI for line, what, text in python_names(_source(name))
                 if not _allowed(name, text)]
        self.assertEqual(found, [], "an app named in a command of Galaxia's: `ag actors new --<app>` for any app that "
                                    "offers an agent, `ag apps call <app>_<tool>` for its tools")

    def test_the_page_and_the_desktop_app_name_no_app(self):
        found = [f"{name}:{line}: {what}" for name in page_files() for line, what, text in ts_names(os.path.join(ROOT, name))]
        self.assertGreater(len(page_files()), 100)                 # (the page's files are where they are looked for)
        self.assertEqual(found, [], "an app named in the page: reach it by its manifest (a capability, a key), an intent "
                                    "it takes, or the agent it offers")

    def test_what_agents_are_told_names_no_app(self):
        found = []
        for name in TOLD:
            with open(_source(name), encoding="utf-8") as fh:
                found += [f"{name}:{k}: {m.group(0)}" for k, line in enumerate(fh, 1)
                          for m in [_TOLD_NAMED.search(line)] if m]
        self.assertEqual(found, [], "an app named in what the host tells agents: each app tells its own agents "
                                    "(its manifest's instructions)")

    def test_the_page_s_check_would_find_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod = os.path.join(tmp, "m.ts")
            with open(mod, "w") as fh:
                fh.write('// the Browser, DocWriter: a comment says what it likes\nconst LINK_APP = "browser";\n'
                         'const v = "files"; /* notes */ const w = "notes";\nopen(`ag://latex/file${p}`);\n'
                         'say("accept it in the LaTeX editor");\nconst m = "/apps/mark/slack.svg";\nok("a browser tab");\n')
            self.assertEqual([line for line, _, _ in ts_names(mod)], [2, 4, 5, 6])

    def test_every_allowance_is_still_needed(self):
        used = set()
        for name in modules():
            if name not in OWN:
                used |= {(f, words) for _, _, text in python_names(os.path.join(ROOT, name))
                         for f, words in ALLOWED if f == name and words in text}
        self.assertEqual(set(ALLOWED) - used, set())

    def test_it_would_be_found(self):
        """The check itself: what the platform had is found; what is only words about one is not."""
        with tempfile.TemporaryDirectory() as tmp:
            mod = os.path.join(tmp, "m.py")
            with open(mod, "w") as fh:
                fh.write('"""A DocWriter\'s, a Browser\'s."""\nfrom . import browser as bw, docwriter\n'
                         'if role.get("docwriter"):  # a DocWriter\'s\n    x = srv.browsers.compose(row, text)\n'
                         '    y = f"{a} no DocWriter started {b}"\nz = "/browser/w/"\nw = "a page"\n')
            self.assertEqual([line for line, _, _ in python_names(mod)], [2, 2, 3, 4, 5, 6])


class ListedTest(unittest.TestCase):
    """mcp.py keeps when each endpoint last answered `tools/list` (`listed`), for a first message to wait on."""

    def call(self, method, at, id_=1):
        return mcp.handle(json.dumps({"jsonrpc": "2.0", "id": id_, "method": method}).encode(), [], lambda n, a: {},
                          at=at)

    def test_a_list_is_kept_by_its_endpoint(self):
        at = mcp.endpoint("listedtest", "0123456789abcdef")
        self.assertIsNone(mcp.listed(at))
        before = time.time()
        self.call("initialize", at)
        self.call("ping", at)
        self.assertIsNone(mcp.listed(at))                    # only a list of its tools counts
        self.assertEqual(self.call("tools/list", at), (200, {"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}))
        self.assertGreaterEqual(mcp.listed(at), before)
        self.assertIsNone(mcp.listed(mcp.endpoint("listedtest", "fedcba9876543210")))     # another endpoint's: not
        batch = json.dumps([{"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]).encode()
        mcp.handle(batch, [], lambda n, a: {}, at="listedbatch/0123456789abcdef")    # in a batch, too
        self.assertIsNotNone(mcp.listed("listedbatch/0123456789abcdef"))
        self.call("tools/list", None)                         # a server that names no endpoint: none kept
        self.assertNotIn(None, mcp._listed)


class OldToolNameTest(unittest.TestCase):
    """dashboard_ls, platform_ls's name before: called by an agent started then (its tools listed as its session
    started) and by an older ag's `ag tasks`, it is platform_ls (to remove after the next restart)."""

    def test_an_agent_s_call_by_the_old_name_is_the_new_one_s(self):
        from application_layer.server import tool_gateway
        called = []
        tools = [{"name": "platform_ls", "inputSchema": {"type": "object"}, "description": ""}]
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": "dashboard_ls", "arguments": {"path": "/"}}}).encode()
        status, got = mcp.handle(body, tools, lambda n, a: called.append((n, a)) or mcp.result("top"),
                                 unknown=lambda n: f"{n}: no such tool", aliases=tool_gateway.OLD_NAMES)
        self.assertEqual((status, got["result"]["content"][0]["text"]), (200, "top"))
        self.assertEqual(called, [("platform_ls", {"path": "/"})])
        status, got = mcp.handle(body, tools, lambda n, a: mcp.result("top"), unknown=lambda n: f"{n}: no such tool")
        self.assertEqual(got["result"]["content"][0]["text"], "dashboard_ls: no such tool")     # none given: unknown

    def test_ag_s_call_by_the_old_name_is_the_new_one_s(self):
        from application_layer.server import tool_gateway
        asked = []
        with unittest.mock.patch.object(tool_gateway, "row_of", lambda rows, actor: {"gatherer": "g"}), \
                unittest.mock.patch.object(tool_gateway, "_ag_tool", lambda row, name, args: asked.append(name) or {}):
            tool_gateway.call([], "c1", "dashboard_ls", {"path": "/"})
            tool_gateway.call([], "c1", "platform_ls", {})
        self.assertEqual(asked, ["platform_ls", "platform_ls"])


if __name__ == "__main__":
    unittest.main()
