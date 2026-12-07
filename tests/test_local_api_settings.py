"""ag's settings through AgentAPI (galaxia/agents/service/handlers/settings.py): config.toml read as the agent layer
reads it (`config`: galaxia/agents/execution/runtime/config.py's `read`), the model ag's policies call set by the real `ag model`
(`set_model`), a new gatherer's defaults and the file itself set (`set_defaults`, `save_config`), their refusals
AgentAPI's. (The system tier's config.* that call them, Settings' calls: the platform's tests.)"""

import json
import os
import sys
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
from galaxia.agents.model.errors import Invalid, Refused
from galaxia.agents.protocols.agent_api import ModelSet  # noqa: E402
from galaxia.agents.service.handlers import AgentParts, LocalAgentAPI  # noqa: E402
from galaxia.agents.execution.runtime import config, launch  # noqa: E402
from galaxia.agents.knowledge import feed  # noqa: E402
from test_platform_settings import SettingsBase  # noqa: E402

# An `ag` that will not set the model: says why, and exits 3.
#: The context code's command line, as the agent layer runs it (launch.py's `home_command`), refusing what it is asked.
REFUSING_HOME = [sys.executable, "-c", "import sys; sys.stderr.write('no such provider: nope\\n'); sys.exit(3)"]


class CallsBase(SettingsBase):
    """test_platform_settings.py's home of the test's own and the real ag, with LocalAgentAPI: its hub a real one, so a
    command's version is the count of what it rang."""

    def setUp(self):
        super().setUp()
        self.hub = feed.Hub()
        self.api = LocalAgentAPI(AgentParts(sessions=None, hub=self.hub))

    def config_file(self, text):
        with open(config.path(), "w", encoding="utf-8") as fh:
            fh.write(text)


class ConfigTest(CallsBase):
    def test_it_is_config_toml_as_the_settings_read_it(self):
        got = self.api.config()
        self.assertEqual(got, config.read())
        self.assertEqual((got["exists"], got["llm"]["model"], got["error"]), (False, "", ""))    # before ag ran here
        self.config_file('[context]\npolicy = "p"\n[context.policies.p]\n\n[context.model]\nmodel = "x/y"\n'
                         'key_env = "K"\n')
        got = self.api.config()
        self.assertEqual(got, config.read())
        self.assertEqual((got["exists"], got["llm"], got["policies"]),
                         (True, {"model": "x/y", "api_base": "", "key_env": "K"}, {"default": "p", "available": ["p", "proactive_context_manager"]}))   # the built-in by name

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
        with unittest.mock.patch.object(launch, "home_command", return_value=REFUSING_HOME):
            with self.assertRaisesRegex(Refused, "^no such provider: nope$"):              # ag's words
                self.api.set_model("nope/x")
        with unittest.mock.patch.object(launch, "home_command", return_value=[os.path.join(self.tmp.name, "no-ag")]):
            with self.assertRaisesRegex(Refused, "could not run ag"):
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

    def test_the_harness_a_new_agent_starts_on_is_set_in_start(self):
        """Step 25: [start] harness, one of the harnesses Galaxia has ("" none), shown as `cli`'s `harness`; read by the
        settings as written."""
        from galaxia.agents.settings import agents as home_settings
        self.api.set_model("claude-code/haiku")
        self.assertEqual(self.api.config()["cli"]["harness"], "")
        got = self.api.set_defaults(self.api.config()["version"], harness="codex")
        self.assertEqual(got["cli"]["harness"], "codex")
        self.assertIn('harness = "codex"', got["text"])
        self.assertEqual(home_settings.start_harness(self.home), "codex")
        self.assertEqual(home_settings.cli(config.path())[0].harness, "codex")
        with self.assertRaisesRegex(Invalid, "no harness 'nope'"):
            self.api.set_defaults(got["version"], harness="nope")
        got = self.api.set_defaults(got["version"], harness="")
        self.assertEqual((got["cli"]["harness"], home_settings.start_harness(self.home)), ("", ""))

    def test_the_file_is_saved_as_edited(self):
        self.api.set_model("claude-code/haiku")
        got = self.api.config()
        with self.assertRaisesRegex(Invalid, "doesn't parse"):
            self.api.save_config(got["text"] + "\n[broken", got["version"])
        with self.assertRaisesRegex(Refused, "changed since it was loaded"):
            self.api.save_config(got["text"], "stale")
        saved = self.api.save_config(got["text"].replace("claude-code/haiku", "claude-code/opus"), got["version"])
        self.assertEqual((saved, saved["llm"]["model"]), (self.api.config(), "claude-code/opus"))


if __name__ == "__main__":
    unittest.main()
