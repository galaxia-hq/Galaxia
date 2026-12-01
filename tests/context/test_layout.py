"""The parts stay apart.

  * The harness side -- each harness's folder, `galaxia/agents/harnesses/<folder>/`, and `ag/integrations/tools/`,
    what every harness uses -- reaches the context manager only through its server, over stdio, and the context
    manager (`ag_harness/`) knows nothing of any harness but what the harnesses' classes say of themselves.
  * `galaxia/agents/harnesses/` holds one folder per harness, the stub's, and what they share; each harness's folder
    its class (__init__.py), its plugin's parts (info.py, files.py, launcher.py, calls.py, and for one whose rules
    are here transcript.py, record.py, terminal.py: step 20c), launch.py (as it was, until step 21), its mark, and the
    context manager's two halves of it: for a Python harness adaptor.py (the POLICY-SPECIFIC half: to_events and
    to_messages) and hook.py (the context manager as its hook); for a TypeScript one its plugin's files (adaptor.ts,
    to_events.ts, to_messages.ts, context_manager.ts, setup.ts). `ag/integrations/tools/` holds ag_connection/ (the ag
    server's client, the protocol), ag_orchestrator/ (call_ag, on ag_connection) and hook_server/ (on neither), and
    reaches into no harness's folder but its rules.
  * ROUTING (every ag_orchestrator -- the tools' and each harness's hook -- and each plugin's setup) orchestrates and
    never looks inside a message: that is the adaptor's, which only its hook reaches, and only through its two
    functions. A harness's hook builds on the tools' ag_orchestrator and ag_connection, its adaptor on the protocol
    alone; the hook server runs it, named by its class.
  * The hook server is generic: it names nothing of any harness, and codex's context manager does not know it is
    what calls it.
  * LAUNCHING: each harness's launch (`<folder>/launch.py`) is its class's, and its class names its adaptor and
    hook; the one launch path (`launching.py`) names no harness. `ag`'s code names no harness: it finds a harness's
    class by its name, and its settings in config.toml (written from the classes' defaults)."""

import ast
import io
import os
import re
import tokenize
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AG_SIDE = ("ag_harness", "ag_interface", "ag_tools", "ag_policies")   # the context manager's packages (its pollers
#                                                                         gone at step 20: context sources, apps')
HARNESS_SIDE = ("integrations",)                     # its package, and its folder
H_DIR = os.path.join("galaxia", "agents", "harnesses")
T_DIR = os.path.join("ag", "integrations", "tools")
TOOLS = ("ag_connection", "ag_orchestrator", "hook_server")
HARNESSES = ("codex", "pi", "opencode", "claude", "antigravity")
FOLDER = {"codex": "codex", "pi": "pi", "opencode": "opencode", "claude": "claude", "antigravity": "agy"}
#: Each harness's folder: what every one has -- its plugin's parts, a module each (DESIGN.md, "Step 20c"), launch.py
#: (as it was, for an agent service started before step 20c, until step 21), its mark -- what one whose rules are here
#: has besides (its terminal, transcript and record, and its recordings, tests/), and the context manager's halves of
#: it, by its language.
PARTS = ("__init__.py", "info.py", "files.py", "launcher.py", "calls.py", "launch.py", "mark.svg")
RULES = ("terminal.py", "transcript.py", "record.py", "tests")
HAS_RULES = ("codex", "claude", "antigravity")
HALVES = {".py": ("adaptor.py", "hook.py"),
          ".ts": ("adaptor.ts", "to_events.ts", "to_messages.ts", "context_manager.ts", "setup.ts")}
#: What the harnesses share, beside their folders.
SHARED = ("__init__.py", "base.py", "launching.py", "hook_servers.py", "contract.py", "registry.py",
          "DESIGN.md", "stub", "event_types.gen.ts")   # (the agent layer's event types, pi's and opencode's copy)
TS_IMPORT = re.compile(r"""(?:^|\n)\s*import\s([^;]*?)\sfrom\s+["']([^"']+)["']""")
# The event types the policies expect: named in a harness's adaptor, never in its routing. ("context" is
# left out: it is also pi's event's name.)
TYPE_NAMES = ("user_message", "agent_message", "tool_call", "tool_output")
EXT = {"codex": ".py", "pi": ".ts", "opencode": ".ts", "claude": ".py", "antigravity": ".py"}
TOOLS_CONNECTION = os.path.join(REPO, T_DIR, "ag_connection") + os.sep
TOOLS_ORCHESTRATOR = os.path.join(REPO, T_DIR, "ag_orchestrator") + os.sep
CATALOG_COPY = os.path.join(REPO, H_DIR, "event_types.gen.ts")    # the agent layer's event types, generated


#: Every package lives under ag/: `ag.ag_harness` in ag/ag_harness/, `galaxia.agents.context.calls` in ag/integrations/.
AG_PACKAGES = ("ag_harness", "ag_interface", "ag_tools", "ag_policies", "integrations", "cli")


def folder(top: str) -> str:
    """A package's folder: ag/<name>."""
    first = top.split(os.sep)[0]
    return os.path.join("ag", top) if first in AG_PACKAGES else top


def name_of(module: str) -> str:
    """A module, named the way the rules name packages: `ag.ag_harness.x` is `ag_harness.x`,
    `galaxia.agents.context.calls.x` is `integrations.x`."""
    head, _, rest = module.partition(".")
    return rest if head == "ag" and rest.split(".")[0] in AG_PACKAGES else module


def files(top: str, ext: str):
    for root, dirs, names in os.walk(os.path.join(REPO, folder(top))):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in names:
            if name.endswith(ext):
                yield os.path.join(root, name)


def python_imports(path: str):
    """The top-level package of each absolute import in a Python file."""
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (name_of(alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield name_of(node.module).split(".")[0]


def part(harness: str, name: str) -> str:
    return os.path.join(REPO, H_DIR, FOLDER[harness], name)


def routing_files():
    """Every file of the harness side's routing: the tools, and each harness's hook (a TypeScript one's
    context_manager.ts and setup.ts)."""
    yield from files(T_DIR, ".ts")
    yield from files(T_DIR, ".py")
    for harness in HARNESSES:
        if EXT[harness] == ".py":
            yield part(harness, "hook.py")
        else:
            yield part(harness, "context_manager.ts")
            yield part(harness, "setup.ts")


def ts_relative(path: str):
    """(names, the file it resolves to) for each relative import of a TypeScript file."""
    for names, spec in TS_IMPORT.findall(open(path, encoding="utf-8").read()):
        if spec.startswith("."):
            yield names.strip(), os.path.normpath(os.path.join(os.path.dirname(path), spec))


def rel(path):
    return os.path.relpath(path, REPO)


class ContextManagerTest(unittest.TestCase):
    """The context manager's own packages: ag_interface the contract, ag_harness what runs it, ag_policies what
    plugs into it (ag_pollers, until step 20: context sources took their place)."""

    def imports(self, top):
        for path in files(top, ".py"):
            yield path, set(python_imports(path))

    def test_the_interface_imports_none_of_the_others(self):
        for path, imported in self.imports("ag_interface"):
            self.assertEqual(imported & {"ag_harness", "ag_tools", "ag_policies"}, set(), rel(path))

    def test_the_tools_import_the_interface_and_themselves_alone(self):
        for path, imported in self.imports("ag_tools"):
            self.assertLessEqual(imported & set(AG_SIDE + HARNESS_SIDE), {"ag_interface", "ag_tools"}, rel(path))

    def test_policies_import_the_interface_and_themselves_alone(self):
        for top in ("ag_policies",):
            for path, imported in self.imports(top):
                ours = imported & set(AG_SIDE + HARNESS_SIDE)
                self.assertLessEqual(ours, {"ag_interface", top}, rel(path))
                tree = ast.parse(open(path, encoding="utf-8").read())
                deep = [n.level for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level]
                self.assertLessEqual(max(deep, default=0), 2 if top == "ag_policies" else 1, rel(path))  # stays inside

    def test_the_interface_defines_no_event_type(self):
        for path in files("ag_interface", ".py"):
            tree = ast.parse(open(path, encoding="utf-8").read())
            made = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "EventType"]
            self.assertEqual(made, [], f"{rel(path)} defines an event type")
            for node in tree.body:
                if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Constant, ast.Tuple)):
                    names = [t.id for t in node.targets if isinstance(t, ast.Name)]
                    self.assertFalse(set(names) & {"TYPES", "USER_MESSAGE", "ENVIRONMENT_UPDATE", "CONTEXT_STREAM"},
                                     f"{rel(path)} defines {names}")

    def test_the_harness_imports_no_policy(self):
        for path, imported in self.imports("ag_harness"):
            self.assertEqual(imported & {"ag_policies"}, set(), rel(path))

    def test_the_harness_names_no_property(self):
        """What an event's properties are is the policies': no name or string
        in the harness's code (its comments and docs aside) is a channel."""
        for path in files("ag_harness", ".py"):
            with open(path, encoding="utf-8") as fh:
                tokens = list(tokenize.generate_tokens(io.StringIO(fh.read()).readline))
            for tok in tokens:
                docs = tok.type == tokenize.STRING and tok.string.lstrip("rbfu").startswith(('"' * 3, "'" * 3))
                if tok.type == tokenize.NAME or (tok.type == tokenize.STRING and not docs):
                    self.assertNotIn("channel", tok.string.lower(), f"{rel(path)}:{tok.start[0]}")

    def test_the_catalog_names_the_policies_by_class_path_and_the_pollers_alone(self):
        import tomllib
        from galaxia.agents.context.home import TEMPLATE
        cfg = tomllib.loads(TEMPLATE)
        for name, entry in cfg["policies"]["available"].items():
            self.assertTrue(entry["class"].startswith("galaxia.agents.context.policies."), f"policies.{name}: {entry['class']}")
        for name, entry in cfg["pollers"]["available"].items():
            self.assertEqual(entry, {}, f"pollers.{name}: a name alone (step 20)")


class SidesTest(unittest.TestCase):
    def harness_side(self, ext):
        yield from files(T_DIR, ext)
        for harness in HARNESSES:
            yield from files(os.path.join(H_DIR, FOLDER[harness]), ext)

    def test_the_harness_side_imports_nothing_of_the_context_manager(self):
        for path in self.harness_side(".py"):
            self.assertEqual(set(python_imports(path)) & set(AG_SIDE), set(), rel(path))

    def test_the_harness_side_s_typescript_stays_on_the_harness_side(self):
        inside = (os.path.join(REPO, T_DIR) + os.sep, os.path.join(REPO, H_DIR) + os.sep)
        for path in self.harness_side(".ts"):
            for _names, target in ts_relative(path):
                self.assertTrue(target.startswith(inside), f"{rel(path)} imports {target}")

    def test_the_context_manager_side_imports_no_harness(self):
        """What it may know of harnesses is what their classes say of themselves (their facts, galaxia/agents/
        harnesses' registry: a policy reads a call's tools by its harness's rules) -- never a harness's hook,
        adaptor or launch, nor the tools."""
        for top in AG_SIDE:
            for path in files(top, ".py"):
                imported = set(python_imports(path))
                self.assertEqual(imported & set(HARNESS_SIDE), set(), rel(path))
                for _level, module in imports_of(path):
                    if module.startswith("galaxia.agents.harnesses."):
                        leaf = module.split(".")[-1]
                        self.assertNotIn(leaf, ("adaptor", "hook", "launch", "launching"), f"{rel(path)} imports {module}")

    def test_there_is_no_adapter_layer_between_them(self):
        self.assertFalse(os.path.exists(os.path.join(REPO, "adapters")))

    def test_the_context_manager_names_no_harness(self):
        for path in (p for top in AG_SIDE for p in files(top, ".py")):
            source = open(path, encoding="utf-8").read()
            for harness in ("codex", "opencode"):
                # openai_codex is OpenAI's SDK, an LLM backend (galaxia/agents/context/llm/cli_client.py), not the harness side
                self.assertNotRegex(source, rf"\bimport\s+{harness}\b|from\s+(?!openai_codex\b)\S*{harness}\S*\s+import",
                                    rel(path))

    def test_every_harness_speaks_to_the_same_server(self):
        server = "galaxia.agents.context.worker"
        for client in ("ag_client.ts", "ag_client.py"):
            self.assertIn(f'"-m", "{server}"', open(os.path.join(REPO, T_DIR, "ag_connection", client)).read())


class FoldersTest(unittest.TestCase):
    def test_integrations_holds_what_the_harnesses_share(self):
        found = {n for n in os.listdir(os.path.join(REPO, "ag", "integrations")) if n not in ("__init__.py", "__pycache__")}
        self.assertEqual(found, {"tools"})

    def test_harnesses_holds_a_folder_per_harness_and_what_they_share(self):
        found = {n for n in os.listdir(os.path.join(REPO, H_DIR)) if n != "__pycache__"}
        self.assertEqual(found, set(FOLDER.values()) | set(SHARED))

    def test_each_harness_is_its_class_facts_launch_and_halves(self):
        for harness in HARNESSES:
            found = {n for n in os.listdir(os.path.join(REPO, H_DIR, FOLDER[harness])) if n != "__pycache__"}
            self.assertEqual(found, set(PARTS) | set(HALVES[EXT[harness]]) | (set(RULES) if harness in HAS_RULES else set()),
                             harness)

    def test_tools_holds_its_three_tools_alone(self):
        found = {n for n in os.listdir(os.path.join(REPO, T_DIR)) if n not in ("__init__.py", "__pycache__")}
        self.assertEqual(found, set(TOOLS))

    def test_the_tools_reach_into_no_harness(self):
        """Of a harness's folder, the tools may read its rules alone (what a harness is: its parts' modules)."""
        for path in files(T_DIR, ".py"):
            for _level, module in imports_of(path):
                if module.startswith("galaxia.agents.harnesses."):
                    rest = module[len("galaxia.agents.harnesses."):].split(".")
                    if rest[0] in FOLDER.values():
                        self.assertIn(rest[1:], [["transcript"], ["record"], ["terminal"], ["info"], ["files"]],
                                      f"{rel(path)} imports {module}")
            tree = ast.parse(open(path, encoding="utf-8").read())
            self.assertFalse([n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level > 1], rel(path))
        for path in files(T_DIR, ".ts"):
            for _names, target in ts_relative(path):
                self.assertTrue(target.startswith(os.path.join(REPO, T_DIR) + os.sep),
                                f"{rel(path)} imports {target}")


class RoutingTest(unittest.TestCase):
    def test_every_harness_has_its_two_policy_specific_halves(self):
        for harness in HARNESSES:
            if EXT[harness] == ".py":
                source = open(part(harness, "adaptor.py"), encoding="utf-8").read()
                for name in ("to_events", "to_messages"):
                    self.assertRegex(source, rf"def {name}\(", harness)
            else:
                for module, name in (("to_events", "toEvents"), ("to_messages", "toMessages")):
                    path = part(harness, module + ".ts")
                    self.assertRegex(open(path, encoding="utf-8").read(), rf"function {name}\(", rel(path))

    def test_routing_names_no_event_type(self):
        for path in routing_files():
            source = open(path, encoding="utf-8").read()
            for name in TYPE_NAMES:
                self.assertNotIn(f'"{name}"', source, f"{rel(path)} names {name}")

    def test_each_tool_builds_only_on_the_ones_below_it(self):
        below = {"ag_connection": (), "ag_orchestrator": ("ag_connection",), "hook_server": ()}
        for tool, uses in below.items():
            allowed = tuple(os.path.join(REPO, T_DIR, t) + os.sep for t in (tool, *uses))
            for path in files(os.path.join(T_DIR, tool), ".ts"):
                for _names, target in ts_relative(path):
                    self.assertTrue(target.startswith(allowed), f"{rel(path)} imports {target}")
            for path in files(os.path.join(T_DIR, tool), ".py"):
                for level, module in imports_of(path):
                    if level == 0 and module.startswith("integrations."):
                        self.assertIn(module.split(".")[2], uses, f"{rel(path)} imports {module}")
                    self.assertLess(level, 2, f"{rel(path)} imports {'.' * level}{module}")

    def test_an_orchestrator_reaches_its_adaptor_only_through_its_adaptor_class(self):
        for harness in ("pi", "opencode"):
            path = part(harness, "context_manager.ts")
            mine = os.path.join(REPO, H_DIR, FOLDER[harness]) + os.sep
            for names, target in ts_relative(path):
                if names.startswith("type "):
                    continue                                   # a type, erased: no code reached
                if target.startswith(mine):
                    self.assertEqual((target, names), (mine + "adaptor.ts", f"{{ {harness.capitalize()}Adaptor }}"),
                                     rel(path))
                else:                                          # the tools' orchestrator and connection alone
                    self.assertTrue(target.startswith((TOOLS_ORCHESTRATOR, TOOLS_CONNECTION)),
                                    f"{rel(path)} imports {target}")
        path = part("codex", "hook.py")
        tree = ast.parse(open(path, encoding="utf-8").read())
        for level, module in imports_of(path):
            if level == 0 and module.startswith("integrations."):        # (the tools' counting, as `counting`)
                self.assertTrue(module.startswith(("integrations.tools.ag_orchestrator.", "integrations.tools.ag_connection."))
                                or module == "integrations.tools.ag_orchestrator", f"{rel(path)} imports {module}")
        relative = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level]
        self.assertEqual(sorted((n.level, n.module, [a.name for a in n.names]) for n in relative),
                         [(1, "adaptor", ["CodexAdaptor"])])

    def test_an_adaptor_class_declares_what_it_outputs_and_accepts(self):
        for harness in ("pi", "opencode"):
            source = open(part(harness, "adaptor.ts"), encoding="utf-8").read()
            for field in ("adaptorName", "outputs", "accepts"):
                self.assertRegex(source, rf"static readonly {field} =", harness)
        source = open(part("codex", "adaptor.py"), encoding="utf-8").read()
        for field in ("name", "outputs", "accepts"):
            self.assertRegex(source, rf"\n    {field} = ", "codex")

    def test_only_its_orchestrator_reaches_an_adaptor_s_code(self):
        interface = TOOLS_ORCHESTRATOR + "adaptor.ts"
        for harness in ("pi", "opencode"):
            mine = os.path.join(REPO, H_DIR, FOLDER[harness]) + os.sep
            adaptor = tuple(mine + n for n in ("adaptor.ts", "to_events.ts", "to_messages.ts"))
            for name in ("setup.ts", "adaptor.ts", "to_events.ts", "to_messages.ts"):
                path = part(harness, name)
                for names, target in ts_relative(path):
                    if target in adaptor and name == "setup.ts":
                        self.assertTrue(names.startswith("type "), f"{rel(path)} imports {names} from the adaptor")
                    if name != "setup.ts":             # the protocol and the adaptor interface, of the tools
                        self.assertTrue(target in adaptor or target in (TOOLS_CONNECTION + "protocol.ts", interface,
                                                                        CATALOG_COPY),
                                        f"{rel(path)} imports {target}")
        for name in ("launch.py", "__init__.py", "info.py", "files.py", "transcript.py", "record.py", "terminal.py",
                     "launcher.py", "calls.py"):
            tree = ast.parse(open(part("codex", name), encoding="utf-8").read())
            self.assertFalse([n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
                              and (n.module or "").startswith("adaptor")], name)
        for level, module in imports_of(part("codex", "adaptor.py")):
            if level == 0 and module.startswith("integrations."):
                self.assertEqual(module, "integrations.tools.ag_orchestrator.adaptor")

    def test_a_setup_reaches_only_its_orchestrator(self):
        for harness in ("pi", "opencode"):
            path = part(harness, "setup.ts")
            for names, target in ts_relative(path):
                if not names.startswith("type ") and target != TOOLS_ORCHESTRATOR + "adaptor.ts":   # loadAdaptor
                    self.assertEqual(target, part(harness, "context_manager.ts"), rel(path))

    def test_a_hook_server_runs_the_hook_its_harness_s_class_names(self):
        from galaxia.agents import harnesses
        for harness in ("claude", "codex", "antigravity"):
            module, _, cls = harnesses.get(harness).hook.partition(":")
            self.assertEqual(module, f"galaxia.agents.harnesses.{FOLDER[harness]}.hook")
            self.assertRegex(open(part(harness, "hook.py"), encoding="utf-8").read(), rf"\nclass {cls}\(ProxyHook\)")
        for harness in ("pi", "opencode"):
            self.assertIsNone(harnesses.get(harness).hook)          # inside the harness itself: no hook server


class HookServerTest(unittest.TestCase):
    SERVER = os.path.join(REPO, T_DIR, "hook_server", "hook_server.py")

    def test_the_hook_server_names_no_harness(self):
        tree = ast.parse(open(self.SERVER, encoding="utf-8").read())
        doc = ast.get_docstring(tree) or ""
        code = open(self.SERVER, encoding="utf-8").read().replace(doc, "")     # the docstring may give examples
        for word in ("codex", "thread-id", "prompt_cache_key", "environment_context", '"input"', "/responses"):
            self.assertNotIn(word, code, word)

    def test_codex_s_context_manager_does_not_know_what_calls_it(self):
        path = part("codex", "hook.py")
        tree = ast.parse(open(path, encoding="utf-8").read())
        modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        self.assertFalse(any("hook_server" in m for m in modules), modules)
        self.assertFalse(any(isinstance(n, ast.Import) and any("aiohttp" in a.name for a in n.names)
                             for n in ast.walk(tree)))


def imports_of(path):
    """(level, module) of every import in a Python file; level 0 for absolute."""
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from ((0, name_of(alias.name)) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield node.level, name_of(node.module or "") if node.level == 0 else (node.module or "")


class LaunchTest(unittest.TestCase):
    def test_every_harness_has_its_launch(self):
        for harness in HARNESSES:
            self.assertTrue(os.path.exists(part(harness, "launch.py")), harness)

    def test_the_launch_path_names_no_harness(self):
        for name in ("launching.py",):
            path = os.path.join(REPO, H_DIR, name)
            source = open(path, encoding="utf-8").read()
            for harness in HARNESSES:
                self.assertNotRegex(source, rf"\b{harness}\b", f"{rel(path)} names {harness}")

    def test_a_launch_reaches_the_launch_path_and_its_harness_s_facts_alone(self):
        for harness in HARNESSES:
            path = part(harness, "launcher.py")
            for level, module in imports_of(path):
                top = module.split(".")[0]
                if level == 0:
                    if module.startswith("galaxia.utils."):                              # a library of no layer
                        continue
                    self.assertNotIn(top, HARNESS_SIDE + AG_SIDE + ("galaxia",), f"{rel(path)} imports {module}")
                elif level == 1:
                    self.assertIn(module, ("info", "files", "transcript", "record", "terminal"),
                                  f"{rel(path)} imports .{module}")      # its own rules
                else:
                    self.assertIn(module, ("launching", "hook_servers", "base"), rel(path))

    def test_ag_imports_nothing_of_the_harness_side(self):
        for path in files("cli", ".py"):
            for level, module in imports_of(path):
                top = module.split(".")[0]
                self.assertNotIn(top, HARNESS_SIDE + AG_SIDE, f"{rel(path)} imports {module}")   # found, or run
                if top == "galaxia" and not module.startswith("galaxia.agents.context.settings"):   # (its config.toml
                    self.assertIn(module, ("galaxia.agents", "galaxia.agents.harnesses",            # read by the settings
                                           "galaxia.agents.harnesses.launching"), rel(path))     # alone: step 20c)
            self.assertNotRegex(open(path, encoding="utf-8").read(), r"integrations[./]harnesses", rel(path))

    def test_every_harness_is_in_ag_s_default_config_by_its_name_alone(self):
        import tomllib
        from galaxia.cli import config
        from galaxia.agents import harnesses
        entries = tomllib.loads(config.template())["cli"]["harnesses"]
        self.assertEqual(sorted(entries), sorted(HARNESSES))
        for harness, entry in entries.items():
            self.assertFalse(set(entry) & {"launcher", "adaptor", "class"}, harness)    # its class: by its name
            h = harnesses.get(harness)
            self.assertEqual(entry, h.defaults, harness)
            spec = h.adaptor
            where, _, export = spec.rpartition(":") if EXT[harness] == ".ts" else \
                (spec.partition(":")[0].replace(".", "/") + ".py", None, spec.partition(":")[2])
            self.assertEqual(os.path.normpath(os.path.join(REPO, where)), part(harness, "adaptor" + EXT[harness]))
            self.assertRegex(open(os.path.join(REPO, where), encoding="utf-8").read(), rf"class {export}\b")

    def test_ag_names_no_harness(self):
        for name in ("main.py", "config.py"):
            path = os.path.join(REPO, "ag", "cli", name)
            source = open(path, encoding="utf-8").read()
            for harness in HARNESSES:
                self.assertNotRegex(source, rf"\b{harness}\b", f"{rel(path)} names {harness}")


if __name__ == "__main__":
    unittest.main()
