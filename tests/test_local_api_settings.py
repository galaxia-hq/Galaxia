"""ag's settings through AgentAPI (agent_layer/api/local/settings.py): config.toml read as the agent layer reads it
(`config`: agent_layer/runtime/config.py's `read`), the model ag's policies call set by the real `ag model`
(`set_model`), a new gatherer's defaults and the file itself set (`set_defaults`, `save_config`), their refusals
AgentAPI's; and the system tier's config.* that call them, as the server answers them (Settings' calls, in place of the
page's routes)."""

import json
import os
import sys
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent_layer.api import Invalid, ModelSet, Refused  # noqa: E402
from agent_layer.api.local import AgentParts, LocalAgentAPI  # noqa: E402
from application_layer.server import server  # noqa: E402
from agent_layer.runtime import config, launch  # noqa: E402
from agent_layer.state import live  # noqa: E402
from test_dashboard_settings import SettingsBase  # noqa: E402
import socket_mode  # noqa: E402

# An `ag` that will not set the model: says why, and exits 3.
REFUSING_AG = f"{sys.executable} -c \"import sys; sys.stderr.write('no such provider: nope\\n'); sys.exit(3)\""


class CallsBase(SettingsBase):
    """test_dashboard_settings.py's home of the test's own and the real ag, with LocalAgentAPI: its hub a real one, so a
    command's version is the count of what it rang."""

    def setUp(self):
        super().setUp()
        self.hub = live.Hub()
        self.api = LocalAgentAPI(AgentParts(sessions=None, hub=self.hub))

    def config_file(self, text):
        with open(config.path(), "w", encoding="utf-8") as fh:
            fh.write(text)


class ConfigTest(CallsBase):
    def test_it_is_config_toml_as_the_settings_read_it(self):
        got = self.api.config()
        self.assertEqual(got, config.read())
        self.assertEqual((got["exists"], got["llm"]["model"], got["error"]), (False, "", ""))    # before ag ran here
        self.config_file('[policies]\ndefault = "p"\n[policies.available.p]\n\n[policies.llm]\nmodel = "x/y"\n'
                         'key_env = "K"\n')
        got = self.api.config()
        self.assertEqual(got, config.read())
        self.assertEqual((got["exists"], got["llm"], got["policies"]),
                         (True, {"model": "x/y", "api_base": "", "key_env": "K"}, {"default": "p", "available": ["p"]}))

    def test_a_file_that_does_not_parse_says_why(self):
        self.config_file("[policies\n")
        got = self.api.config()
        self.assertTrue(got["exists"])
        self.assertTrue(got["error"])


class SetModelTest(CallsBase):
    def test_the_model_is_set_by_ag_which_makes_the_file(self):
        got = self.api.set_model("claude-code/haiku")
        self.assertIsInstance(got, ModelSet)
        self.assertEqual(got.v, self.hub.version)
        self.assertIn("model:     claude-code/haiku", got.said)
        now = self.api.config()
        self.assertTrue(now["exists"])
        self.assertEqual(now["llm"]["model"], "claude-code/haiku")
        self.assertIn("proactive_context_manager", now["policies"]["available"])

    def test_where_it_runs_and_its_key_are_set_and_removed(self):
        self.api.set_model("gemini/gemini-3.8-flash", api_base=" http://127.0.0.1:9/v1 ", key_env="MY_KEY")
        self.assertEqual(self.api.config()["llm"], {"model": "gemini/gemini-3.8-flash",
                                                    "api_base": "http://127.0.0.1:9/v1", "key_env": "MY_KEY"})
        self.api.set_model("gemini/gemini-3.8-flash", api_base="")              # "": removed; None: left as it is
        self.assertEqual(self.api.config()["llm"], {"model": "gemini/gemini-3.8-flash", "api_base": "",
                                                    "key_env": "MY_KEY"})

    def test_what_it_refuses(self):
        with self.assertRaisesRegex(Invalid, "name a model"):
            self.api.set_model("  ")
        with unittest.mock.patch.dict(os.environ, {"AG_COMMAND": REFUSING_AG}):
            with self.assertRaisesRegex(Refused, "^no such provider: nope$"):              # ag's words
                self.api.set_model("nope/x")
        with unittest.mock.patch.dict(os.environ, {"AG_COMMAND": os.path.join(self.tmp.name, "no-ag")}):
            with self.assertRaisesRegex(Refused, "could not run ag"):
                self.api.set_model("claude-code/haiku")
        with unittest.mock.patch.dict(os.environ, {"PATH": self.tmp.name}), \
                unittest.mock.patch.object(launch, "own_ag", return_value=None):      # a Python with no ag of its own
            os.environ.pop("AG_COMMAND")
            with self.assertRaisesRegex(Refused, "no `ag` on the PATH"):
                self.api.set_model("claude-code/haiku")
        self.assertFalse(os.path.exists(config.path()))


class WriteTest(CallsBase):
    """A new gatherer's defaults and the file itself, written by the agent layer (config.py): what config.toml says
    after, and what is refused -- Invalid what ag does not take, Refused a file not as it was read, or none."""

    def test_defaults_are_set_in_the_file_as_it_was_read(self):
        with self.assertRaisesRegex(Refused, "no config.toml yet"):
            self.api.set_defaults(self.api.config()["version"], gatherer="work")
        self.api.set_model("claude-code/haiku")
        before = self.api.config()
        got = self.api.set_defaults(before["version"], pollers=[], gatherer="work")
        self.assertEqual(got, self.api.config())
        self.assertEqual((got["pollers"]["default"], got["cli"]["gatherer"]), ([], "work"))
        with self.assertRaisesRegex(Invalid, "no policy 'nope'"):
            self.api.set_defaults(got["version"], policy="nope")
        with self.assertRaisesRegex(Invalid, "a gatherer name can only contain"):
            self.api.set_defaults(got["version"], gatherer="a b")
        with self.assertRaisesRegex(Refused, "changed since it was loaded"):
            self.api.set_defaults(before["version"], gatherer="other")

    def test_the_file_is_saved_as_edited(self):
        self.api.set_model("claude-code/haiku")
        got = self.api.config()
        with self.assertRaisesRegex(Invalid, "doesn't parse"):
            self.api.save_config(got["text"] + "\n[broken", got["version"])
        with self.assertRaisesRegex(Refused, "changed since it was loaded"):
            self.api.save_config(got["text"], "stale")
        saved = self.api.save_config(got["text"].replace("claude-code/haiku", "claude-code/opus"), got["version"])
        self.assertEqual((saved, saved["llm"]["model"]), (self.api.config(), "claude-code/opus"))


class CallsOverTheServerTest(SettingsBase):
    """The system tier's config.* (application_layer/server/apps/config.py, what Settings calls) over AgentAPI, as the
    dashboard's server answers them -- the compositor's, through the one dispatcher: in place of the page's routes."""

    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def call(self, name, args=None):
        """`name` made by the compositor -> (status, its answer or {"error": why})."""
        from application_layer.server.app_backend import AppError
        from application_layer.server.apps import calls, compositor
        try:
            return 200, calls.serve(self.httpd.app_host, compositor.PRINCIPAL, name, dict(args or {}), side="panel")
        except AppError as exc:
            return exc.status, {"error": str(exc)}

    def read(self):
        return self.call("config.read")[1]

    def test_the_settings_are_the_agent_layer_s_config(self):
        self.assertEqual(self.read(), self.httpd.agent_api.config())

    def test_the_model_set_answers_the_settings_with_what_ag_said(self):
        code, got = self.call("config.model", {"model": "claude-code/sonnet", "key_env": "MY_KEY"})
        self.assertEqual(code, 200)
        said = got.pop("said")
        self.assertIn("model:     claude-code/sonnet", said)
        self.assertEqual(got, self.read())
        self.assertEqual((got["llm"]["model"], got["llm"]["key_env"]), ("claude-code/sonnet", "MY_KEY"))

    def test_its_refusals_said_of_their_kind(self):
        self.assertEqual(self.call("config.model", {"model": " "}),
                         (400, {"error": "name a model, e.g. claude-code/sonnet or gemini/gemini-3.8-flash"}))
        socket_mode.rest_in_process(self, "AG_COMMAND, set after the daemon started")
        with unittest.mock.patch.dict(os.environ, {"AG_COMMAND": REFUSING_AG}):
            self.assertEqual(self.call("config.model", {"model": "nope/x"}),
                             (403, {"error": "no such provider: nope"}))          # (refused: ag would not set it)
        self.assertFalse(self.read()["exists"])
        self.assertEqual(self.call("config.defaults", {"version": self.read()["version"], "group": "w"}),
                         (403, {"error": "there is no config.toml yet. Set the model first or run ag once."}))
        _, got = self.call("config.model", {"model": "claude-code/sonnet"})
        self.assertEqual(self.call("config.defaults", {"version": got["version"], "group": "a b"}),
                         (400, {"error": "a gatherer name can only contain letters, digits, '.', '_' and '-' "
                                         "(or \".\" for one per session)"}))
        self.assertEqual(self.call("config.save", {"version": "stale", "text": got["text"]}),
                         (403, {"error": "config.toml changed since it was loaded. Reload and try again."}))

    def test_defaults_and_the_file_are_set_through_the_agent_layer(self):
        _, got = self.call("config.model", {"model": "claude-code/sonnet"})
        code, got = self.call("config.defaults", {"version": got["version"], "policy": None, "pollers": [],
                                                  "group": "work"})
        self.assertEqual(code, 200)
        self.assertEqual(got, self.httpd.agent_api.config())
        self.assertEqual((got["pollers"]["default"], got["cli"]["gatherer"]), ([], "work"))
        code, got = self.call("config.save", {"version": got["version"],
                                              "text": got["text"].replace("claude-code/sonnet", "x/y")})
        self.assertEqual((code, got["llm"]["model"]), (200, "x/y"))

    def test_the_page_s_routes_are_gone(self):
        with self.assertRaises(urllib.error.HTTPError) as got:
            urllib.request.urlopen(f"http://127.0.0.1:{self.httpd.server_port}/api/settings", timeout=10)
        self.assertEqual(got.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
