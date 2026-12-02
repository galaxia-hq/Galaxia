"""Policies stay pluggable without a change to Galaxia's code (DESIGN.md, "Step 21: ag's code into the agent layer, the
plan": "Proved by a test"): a policy that is not in the `galaxia` package -- once a file in the home's plugins/, once a
package installed apart (pip, into a folder of its own) -- chosen only through the settings (config.toml's
[context.policies.<name>], a group's `policy`), builds a model call's context end to end: the home's log service and
context service running (a worker of it, galaxia/agents/context/service.py), a model call's request sent over
run/context.sock as a hook sends it (its interface's generated client), its context the policy's (newest first: no
built-in policy reads so)."""

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from galaxia.agents.context import service as context_service  # noqa: E402
from galaxia.agents.protocols import context_client  # noqa: E402
from galaxia.core import home as homes  # noqa: E402
from galaxia.utils import rpc  # noqa: E402

PY = sys.executable

#: A policy of the user's own: the interface alone, nothing else of Galaxia's (the standard event types, the interface's).
POLICY = textwrap.dedent('''
    from galaxia.agents.context.interface import Context, Policy, Ref
    from galaxia.agents.context.interface.event_types import EVENT_TYPES


    class NewestFirst(Policy):
        """The conversation newest first: an order no built-in policy reads it in."""
        name = "newest_first"
        event_types = EVENT_TYPES               # what the adaptors and context sources emit

        def __init__(self, format=None, options=None):
            self.format, self.options = format, dict(options or {})

        def read(self, store, read):
            rows = [r for r in store.rows(match=read.properties) if r.row_id <= read.row_id]
            return Context([r.payload for r in reversed(rows)], [Ref(row_id=r.row_id) for r in reversed(rows)],
                           basis="newest-first")
''')


def make_wheel(path: str, files: dict) -> None:
    """A wheel of `files` ({name: text}), as a build backend makes one: what pip installs with no index."""
    import base64
    import hashlib
    import zipfile
    info = "newest_policy-0.1.dist-info"
    files = dict(files, **{f"{info}/METADATA": "Metadata-Version: 2.1\nName: newest-policy\nVersion: 0.1\n",
                           f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: tests\nRoot-Is-Purelib: true\n"
                                            "Tag: py3-none-any\n"})
    record = []
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            data = text.encode()
            z.writestr(name, data)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            record.append(f"{name},sha256={digest},{len(data)}")
        z.writestr(f"{info}/RECORD", "\n".join(record + [f"{info}/RECORD,,"]) + "\n")


def asked(n: int) -> list:
    return [{"type": "user_message", "id": f"u{k}", "payload": {"role": "user", "content": f"question {k}"}}
            for k in range(1, n + 1)]


class PluggedPolicyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gx-plug-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "h")
        os.makedirs(os.path.join(self.home, "plugins"))
        os.makedirs(os.path.join(self.home, "groups"))
        with open(os.path.join(self.home, "plugins", "newest.py"), "w") as fh:
            fh.write(POLICY)
        self.site = os.path.join(self.tmp, "site")                  # a package installed apart: pip, into its own
        wheel = os.path.join(self.tmp, "newest_policy-0.1-py3-none-any.whl")     # folder (no index: a wheel made here)
        make_wheel(wheel, {"newest_policy/__init__.py": POLICY})
        got = subprocess.run([PY, "-m", "pip", "install", "-q", "--no-deps", "--no-index", "--target", self.site,
                              wheel], capture_output=True, text=True, timeout=300)
        self.assertEqual(got.returncode, 0, got.stderr[-2000:])
        with open(os.path.join(self.home, "config.toml"), "w") as fh:
            fh.write('[context]\npolicy = "proactive_context_manager"\n\n[context.model]\nmodel = "claude-code/sonnet"\n\n'
                     '[context.policies.from_plugins]\nfile = "newest.py"\nclass = "NewestFirst"\n\n'
                     '[context.policies.from_a_package]\nclass = "newest_policy:NewestFirst"\n')
        for group, policy in (("p", "from_plugins"), ("q", "from_a_package")):
            with open(os.path.join(self.home, "groups", f"{group}.toml"), "w") as fh:
                fh.write(f'policy = "{policy}"\ncontext_sources = []\n')
        self.saved = {k: os.environ.get(k) for k in ("GALAXIA_HOME", context_service.ENV)}
        self.addCleanup(self.restore)
        env = dict(os.environ, GALAXIA_HOME=self.home, PYTHONPATH=os.pathsep.join([ROOT, self.site]))
        env.pop(context_service.ENV, None)
        self.procs = []
        from galaxia.core.clients import log as log_client
        self.spawn([PY, "-P", "-m", "galaxia.core.log.service", "--home", self.home], env, "log")
        self.assertTrue(log_client.wait_for(homes.log_socket(self.home), 20), "the log service did not answer")
        self.path = homes.context_socket(self.home)
        self.spawn([PY, "-P", "-m", context_service.RUN, "--home", self.home, "--socket", self.path], env, "context")
        end = time.time() + 20
        while rpc.ping(self.path, 0.5) is None:
            self.assertLess(time.time(), end, "the context service did not answer")
            time.sleep(0.05)
        os.environ[context_service.ENV] = self.path

    def spawn(self, argv, env, name):
        out = open(os.path.join(self.tmp, f"{name}.log"), "ab")
        proc = subprocess.Popen(argv, env=env, stdout=out, stderr=out, start_new_session=True)
        out.close()
        self.procs.append(proc)
        self.addCleanup(self.end, proc)

    @staticmethod
    def end(proc):
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()

    def restore(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_a_policy_of_the_user_s_own_builds_the_context_from_plugins_or_a_package(self):
        for group in ("p", "q"):
            with self.subTest(group=group):
                client = context_client.connect(self.path)
                try:
                    got = client.rewrite(group=group, events=asked(3), properties={"channel": f"c-{group}"})
                finally:
                    client.rpc.close()
                self.assertNotIn("error", got, got)
                said = [e.get("payload", {}).get("content") for e in got["context"] if e.get("type") == "user_message"]
                self.assertEqual(said, ["question 3", "question 2", "question 1"])     # the plugged policy's order

    def test_galaxia_s_context_code_names_no_policy(self):
        """Nothing in the context side (the manager, the service and its ops) imports a policy by name: it loads the one
        the settings name (tests/test_layers.py holds the built-in policy to the interface)."""
        import ast
        top = os.path.join(ROOT, "galaxia", "agents", "context")
        found = []
        for folder, dirs, files in os.walk(top):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "policies")]
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(folder, name)
                    tree = ast.parse(open(path, encoding="utf-8").read(), path)
                    for node in ast.walk(tree):
                        mods = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                            [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                        found += [(os.path.relpath(path, ROOT), m) for m in mods
                                  if m.startswith("galaxia.agents.context.policies")]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
