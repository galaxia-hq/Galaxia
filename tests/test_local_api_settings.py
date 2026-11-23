"""ag's settings through AgentAPI (agent_layer/api/local/settings.py): config.toml read as the dashboard's settings.py
reads it (`config`), and the model ag's policies call set by the real `ag model` (`set_model`), its refusals AgentAPI's;
and the routes of api/settings.py that call them, answering as they did before."""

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
from ag_dashboard import server, settings  # noqa: E402
from agent_layer.state import live  # noqa: E402
from test_dashboard_settings import SettingsBase  # noqa: E402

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
        with open(settings.path(), "w", encoding="utf-8") as fh:
            fh.write(text)


class ConfigTest(CallsBase):
    def test_it_is_config_toml_as_the_settings_read_it(self):
        got = self.api.config()
        self.assertEqual(got, settings.read())
        self.assertEqual((got["exists"], got["llm"]["model"], got["error"]), (False, "", ""))    # before ag ran here
        self.config_file('[policies]\ndefault = "p"\n[policies.available.p]\n\n[policies.llm]\nmodel = "x/y"\n'
                         'key_env = "K"\n')
        got = self.api.config()
        self.assertEqual(got, settings.read())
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
        config = self.api.config()
        self.assertTrue(config["exists"])
        self.assertEqual(config["llm"]["model"], "claude-code/haiku")
        self.assertIn("proactive_context_manager", config["policies"]["available"])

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
        with unittest.mock.patch.dict(os.environ, {"PATH": self.tmp.name}):
            os.environ.pop("AG_COMMAND")
            with self.assertRaisesRegex(Refused, "no `ag` on the PATH"):
                self.api.set_model("claude-code/haiku")
        self.assertFalse(os.path.exists(settings.path()))


class RoutesTest(SettingsBase):
    """api/settings.py's read and model routes over AgentAPI."""

    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def post(self, path, body):
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as exc:
            return exc.code, json.load(exc)

    def read(self):
        with urllib.request.urlopen(self.url + "/api/settings", timeout=10) as r:
            return json.load(r)

    def test_the_settings_are_the_agent_layer_s_config(self):
        self.assertEqual(self.read(), self.httpd.agent_api.config())

    def test_the_model_set_answers_the_settings_with_what_ag_said(self):
        code, got = self.post("/api/settings/model", {"model": "claude-code/sonnet", "key_env": "MY_KEY"})
        self.assertEqual(code, 200)
        said = got.pop("said")
        self.assertIn("model:     claude-code/sonnet", said)
        self.assertEqual(got, self.read())
        self.assertEqual((got["llm"]["model"], got["llm"]["key_env"]), ("claude-code/sonnet", "MY_KEY"))

    def test_its_refusals_answer_as_before(self):
        self.assertEqual(self.post("/api/settings/model", {"model": " "}),
                         (400, {"error": "name a model, e.g. claude-code/sonnet or gemini/gemini-3.8-flash"}))
        with unittest.mock.patch.dict(os.environ, {"AG_COMMAND": REFUSING_AG}):
            self.assertEqual(self.post("/api/settings/model", {"model": "nope/x"}),
                             (400, {"error": "no such provider: nope"}))
        self.assertFalse(self.read()["exists"])


if __name__ == "__main__":
    unittest.main()
