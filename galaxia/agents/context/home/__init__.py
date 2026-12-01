"""The context manager's home, `~/.galaxia` (GALAXIA_HOME moves it): every policy and
poller it knows, and each group's choice of them.

    ~/.galaxia/config.toml               this home's settings: [policies] and [pollers] (used
                                    here: the catalog, the default policy, the LLM the
                                    policies call) and [cli] (ag's; ignored here) -- this
                                    file and each gatherer.toml read, parsed and written by
                                    the settings alone (galaxia/agents/context/settings/)
    ~/.galaxia/plugins/                  your Python files, with your policies and pollers
    ~/.galaxia/gatherers/<name>/             one directory per group:
        gatherer.toml                       its policy, that policy's options, its pollers
        context.db                      its database
    ~/.galaxia/logs/                     every log: gatherers/<name>/server.log (what each request
                                    came to), worker.log, the servers' output, llm/
    ~/.galaxia/hook_server/              ag's (the command line's): the hook servers it started

The CATALOG (`config.toml`, made on first use with the policies and pollers
this clone ships) names each policy and poller available:

    [policies]
    default = "proactive_context_manager"   the policy a new group gets
    [policies.llm]                      the LLM the policies call: model ("provider/model"
                                        through LiteLLM, or claude-code/<model>, codex/<model>
                                        on that CLI's login), api_base, key_env, class;
                                        log_prompts (keep each call's system text and prompt)

    [policies.available.proactive_context_manager]   a policy: its class, "module:Class"
    class = "galaxia.agents.context.policies.proactive_context_manager:ProactiveContextManager"
    options = {}                        (galaxia.agents.context.policies' own, or any importable one; another
                                        entry naming the same class, with other options, is a variant)

    [policies.available.mine]           your own: a class (or factory) in plugins/, built with
    file = "mine.py"                    whichever of format=, llm=, options=, tokenizer=, jobs=
    class = "MyPolicy"                  it takes -- the harness knows no policy but by the catalog

    [pollers]
    default = ["file_changes"]          the pollers a new group gets -- names alone since step 20: a group
                                        that lists any has the context sources on by default (the file activity
                                        app's files_changed, which took the file poller's place); none, none
                                        (galaxia/agents/context/sources/found.py). Nothing is built of them; step 21
                                        makes them `context_sources`

    [pollers.available.file_changes]    a name the catalog knows (its class, kept as it was written, never loaded)

A GATHERER's `gatherer.toml` is made the first time the group is seen,
from `[policies] default` and `[pollers] default`, and read from then on:

    policy = "proactive_context_manager"
    pollers = ["file_changes"]
    [options]                           this group's overrides of the policy's options

Its pollers may be changed at any time (the file is re-read when it
changes). Its policy may not change, once the group has been read with another:
a different policy is a different contract and different tables in the
same database, so that is refused -- start a new group.
"""

import importlib
import importlib.util
import inspect
import os
import sys
import threading
from typing import Any, Dict, List, Optional, Tuple

from galaxia.agents.context import settings
from galaxia.agents.context.settings import context as group_settings
from galaxia.agents.context.settings import files as settings_files

from ..store import paths

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

TEMPLATE = '''# This home's settings, by who reads them:
#   [policies], [pollers]   the context manager: which policies and pollers are
#                           available, the policy a new gatherer gets, the LLM
#                           the policies call
#   [cli]                   ag, the command line: how it launches each harness
#                           (added by ag the first time it runs)
#   [platform]             a platform that runs on this home, if any: its own
#                           settings, as its documentation says (ag reads none)
#
# The policies and pollers below are a CATALOG -- what is AVAILABLE, not what
# runs. What a gatherer runs is its own gatherers/<name>/gatherer.toml, made when
# the gatherer is first seen:
#   - its policy: `ag --gatherer NAME --policy P` (or `ag home new NAME
#     --policy P`), else [policies] default -- fixed once the gatherer has been
#     read with it;
#   - its pollers: `--poller X ...`, else [pollers] default -- edit
#     gatherer.toml to change them at any time.
# Policies and pollers are chosen apart and know nothing of each other: any
# pair runs so long as every event type the pollers output is one of the
# policy's (ag refuses a run otherwise).
# `ag home list` shows the catalog as it resolves; `ag home show NAME` a gatherer.

# ================================================================ policies

[policies]
default = "proactive_context_manager"   # the policy a new gatherer gets when none is named

# The LLM the policies call. `model` is a coding agent on its own login,
# claude-code/<model> or codex/<model>, or any other "provider/model" through LiteLLM,
# e.g. "gemini/gemini-3.8-flash". `api_base` and `key_env` are for LiteLLM only; without
# `key_env`, the key is the provider's own variable, e.g. GEMINI_API_KEY.
[policies.llm]
model = ""                              # required: no default (GALAXIA_LLM_MODEL)
# api_base = "http://127.0.0.1:4011/v1" # a LiteLLM proxy, or any OpenAI-compatible endpoint (GALAXIA_LLM_URL)
# key_env = "LITELLM_KEY"               # the variable holding the key (GALAXIA_LLM_KEY)

# ---------------------------------------------------------------- available policies
# Every policy a gatherer may run.

# Earlier history as sections, built in the background; file-change notices; the user's
# requests to the other channels, shown during a task.
[policies.available.proactive_context_manager]
class = "galaxia.agents.context.policies.proactive_context_manager:ProactiveContextManager"

# A variant: the same class, other options. Its budgets must add up to less than its
# max_context_tokens; the rest is headroom before the next build.
# [policies.available.pcm_small]
# class = "galaxia.agents.context.policies.proactive_context_manager:ProactiveContextManager"
# [policies.available.pcm_small.options]
# max_context_tokens = 100000
# all_task_tokens = 30000
# parallel_index_tokens = 15000
# keep_temporal_relevant_tokens = 7500
# keep_task_relevant_tokens = 7500
# keep_previous_task_tokens = 7500
# keep_so_far_tokens = 7500
# keep_pinned_tokens = 5000

# Your own: a Policy subclass (or a factory) in plugins/mine.py, built with whichever of
# format=, llm=, options= it takes.
# [policies.available.mine]
# file = "mine.py"
# class = "MyPolicy"
# options = {}

# ================================================================ pollers

[pollers]
default = ["file_changes"]              # the pollers a new gatherer gets, whatever its policy

# ---------------------------------------------------------------- available pollers
# Every poller a gatherer may list: where its events come from outside the conversation.

# The files a conversation names that changed on disk, as environment_update events: since step 20 the file activity
# app's context source (files_changed), on in every gatherer whose `pollers` lists any -- a name, nothing is built.
[pollers.available.file_changes]
'''


#: The settings' error (galaxia/agents/context/settings/errors.py: one for ag's home, ag's command and the agent layer):
#: a policy or poller that cannot be resolved or built, or a group config that asks for something not allowed.
ConfigError = settings.ConfigError
#: A policy, a poller and a group's config as the settings read them (galaxia/agents/context/settings/context.py).
PolicySpec = settings.PolicyEntry
PollerSpec = settings.PollerEntry
GroupConfig = settings.GroupSettings
#: Writing TOML (the little we need), and a group's file: the settings' (text.py, context.py).
_value = group_settings.toml_value
group_toml = group_settings.group_toml
set_keys = settings.set_keys
set_table_keys = group_settings.set_table_keys
group_file = settings.group_file
write_whole = settings_files.write_whole

# ---------------------------------------------------------------- the home

#: Models of a coding agent's CLI, run on its login: CLIClient's (galaxia/agents/context/llm/cli_client.py).
CLI_MODELS = settings.CLI_MODELS
#: [policies.llm]'s own keys; any other is offered to the LLM's constructor.
LLM_KEYS = settings.LLM_KEYS
#: [policies.llm]'s settings, as the docs list them: (key, for which models, default, what it
#: does, the environment variable that overrides it).
LLM_SETTINGS = (
    ("model", "all", "none", "The model: claude-code/<model> or codex/<model> for a coding agent on its "
                             "own login, any other \"provider/model\" through LiteLLM. Without one, `ag` warns "
                             "at launch and every Gatherer call fails.", "GALAXIA_LLM_MODEL"),
    ("api_base", "LiteLLM", "the provider's", "Send every call to this server instead.", "GALAXIA_LLM_URL"),
    ("key_env", "LiteLLM", "the provider's variable", "The environment variable that holds the API key.",
     "GALAXIA_LLM_KEY (the key itself)"),
    ("claude_command", "claude-code", "\"claude\"", "The Claude Code executable, found on `PATH`.", ""),
    ("codex_command", "codex", "\"codex\"", "The Codex executable, found on `PATH`.", ""),
    ("log_prompts", "all", "false", "Keep each call's system text and prompt, whole, in `~/.galaxia/logs/llm/`. "
                                    "Usage, timing and the answer are always logged.", ""),
    ("class", "your own", "none", "An LLM implementation of your own, named like a policy's `class` (with "
                                  "`file` or `module` if needed), instead of the two above.", ""),
)
#: What the home holds, as the docs show it.
LAYOUT = """\
~/.galaxia/
├── config.toml                     every setting: policies, pollers, the LLM, harnesses
├── plugins/                        your own policies and pollers (Python files)
├── gatherers/<name>/               one directory per gatherer:
│   ├── gatherer.toml               its policy, its options and its pollers
│   └── context.db                  its database (SQLite): every event, and every context it sent
├── hook_server/<port>.json         the proxies ag started (Claude Code, Codex)
└── logs/
    ├── gatherers/<name>/server.log what each model call came to
    ├── gatherers/<name>/worker.log the gatherer's background builds
    ├── <harness>_server.log        each Gatherer server's own output
    ├── hook_servers/<port>.log     each proxy's output
    └── llm/                        one JSON file per LLM call the policies make"""

class Home:
    """The registry and the gatherers under one home directory."""

    def __init__(self, root: Optional[str] = None):
        self.root = os.path.abspath(os.path.expanduser(root or paths.HOME))
        self.config_path = settings.config_file(self.root)
        self.plugins = os.path.join(self.root, "plugins")
        self._loaded = group_settings.config_cached(self.config_path)   # its parse, read again when it changes
        self._model: Optional[Tuple[dict, settings.ModelSettings]] = None   # [policies.llm] typed, of that parse
        self._modules: Dict[str, Any] = {}
        self._lock = threading.RLock()                    # the server's lanes share the home: its loads

    # ---- the registry

    def ensure(self) -> None:
        """The home, its plugins directory, and a config.toml listing every
        policy and poller this clone ships, if there is none."""
        os.makedirs(self.plugins, exist_ok=True)
        group_settings.make_config(self.config_path, TEMPLATE)

    def config(self) -> dict:
        """config.toml, parsed (by the settings: galaxia/agents/context/settings/); re-read when it changes."""
        self.ensure()
        return self._loaded.read()

    # ---- the file's sections: the settings' reads of them (context.py), typed

    def _section(self, kind: str) -> dict:
        return group_settings.section(self.config(), kind)

    def _available(self, kind: str) -> dict:
        """[<kind>.available]: the catalog."""
        return group_settings.available(self.config(), kind)

    def model_settings(self) -> settings.ModelSettings:
        """[policies.llm]: the context model's settings -- made again when config.toml was read again (`config`'s parse
        a new one), else the ones made of it already: an LLM's build asks them a few times."""
        cfg = self.config()
        made = self._model
        if made is not None and made[0] is cfg:
            return made[1]
        got = group_settings.model(cfg)
        self._model = (cfg, got)
        return got

    def _llm_config(self) -> dict:
        return self.model_settings().table

    _where = staticmethod(group_settings.class_of)

    def policies(self) -> Dict[str, PolicySpec]:
        """Every policy the catalog names ([policies.available]): nothing else
        is known -- the harness knows no policy of its own."""
        return group_settings.policies(self.config())

    def pollers(self) -> Dict[str, PollerSpec]:
        """Every poller the catalog names ([pollers.available]): names alone since step 20 (module doc) -- what a
        group's `pollers` may list; nothing of them is loaded or built."""
        return group_settings.pollers(self.config())

    def default_pollers(self) -> List[str]:
        """[pollers] default: the pollers a new gatherer gets, whatever its policy."""
        return group_settings.default_pollers(self.config())

    def default_policy(self) -> str:
        return group_settings.default_policy(self.config())

    # ---- loading classes

    def _load(self, file: Optional[str], module: Optional[str], cls: Optional[str], what: str):
        if not cls:
            raise ConfigError(f"{what}: no `class`")
        if self.plugins not in sys.path:
            sys.path.insert(0, self.plugins)                 # plugins may import each other
        if file:
            path = file if os.path.isabs(file) else os.path.join(self.plugins, file)
            path = os.path.expanduser(path)
            if not os.path.exists(path):
                raise ConfigError(f"{what}: {path} does not exist")
            key = f"ag_plugins.{os.path.splitext(os.path.basename(path))[0]}"
            with self._lock:                                 # loaded once, whole, before any lane uses it
                mod = self._modules.get(path)
                if mod is None:
                    spec = importlib.util.spec_from_file_location(key, path)
                    mod = importlib.util.module_from_spec(spec)
                    sys.modules[key] = mod
                    try:
                        spec.loader.exec_module(mod)
                    except Exception as exc:  # noqa: BLE001
                        raise ConfigError(f"{what}: {path} failed to load: {exc!r}") from exc
                    self._modules[path] = mod
        elif module:
            try:
                mod = importlib.import_module(module)
            except Exception as exc:  # noqa: BLE001
                raise ConfigError(f"{what}: cannot import {module}: {exc!r}") from exc
        else:
            raise ConfigError(f"{what}: needs `file` (in plugins/) or `module`")
        try:
            return getattr(mod, cls)
        except AttributeError as exc:
            raise ConfigError(f"{what}: no {cls} in {file or module}") from exc

    def policy_class(self, spec: PolicySpec):
        return self._load(spec.file, spec.module, spec.cls, f"policy {spec.name}")

    # ---- building

    def llm_class(self):
        """The LLM implementation [policies.llm] names (`class`, as a policy's:
        "module:Class", or `file`/`module` with "Class"); without one,
        CLIClient for a coding agent's CLI (claude-code/..., codex/...), else
        LiteLLMClient."""
        from galaxia.agents.context.llm import CLIClient, LiteLLMClient
        cfg = self.model_settings()
        if cfg.own_class:
            return self._load(*self._where(cfg.table, "[policies.llm]"), "[policies.llm]")
        return CLIClient if self.model().partition("/")[0] in CLI_MODELS else LiteLLMClient

    def llm(self):
        """The LLM the policies call: llm_class(), built with whichever of these
        its constructor takes -- api_base, api_key, log_dir, log_prompts, home,
        and [policies.llm]'s other keys (e.g. claude_command) -- and the model
        a policy's calls default to set on it.

        Raises:
            ConfigError: the class cannot be loaded or built.
        """
        cfg = self.model_settings()
        base = self.api_base()
        key_env = cfg.key_env                                # url: api_base's other name (LITELLM_KEY)
        key = os.environ.get("GALAXIA_LLM_KEY") or (os.environ.get(key_env) if key_env else None)
        if base and not key:
            key = "sk-local"                                 # a server of our own may want some key
        offered = cfg.offered
        offered.update(api_base=base, api_key=key, log_dir=os.path.join(self.root, "agents", "logs", "llm"),
                       log_prompts=cfg.log_prompts,
                       home=self.root)
        cls = self.llm_class()
        try:
            params = inspect.signature(cls).parameters
            takes_all = any(p.kind is p.VAR_KEYWORD for p in params.values())
            client = cls(**{k: v for k, v in offered.items() if takes_all or k in params})
        except Exception as exc:  # noqa: BLE001
            raise ConfigError(f"[policies.llm]: {getattr(cls, '__name__', cls)} could not be built: {exc!r}") from exc
        client.model = self.model()                          # the model a policy's calls default to
        return client

    def api_base(self) -> Optional[str]:
        """The server every call goes to, or None for the provider's own API. A
        `url` (a Responses API endpoint, ".../v1/responses") is taken as its
        base."""
        return self.api_base_of(os.environ.get("GALAXIA_LLM_URL") or self.model_settings().api_base)

    def model(self) -> str:
        """The model the policies call: GALAXIA_LLM_MODEL, else [policies.llm] model; "" when
        neither is set -- there is no default, and every call then fails (logged)."""
        return os.environ.get("GALAXIA_LLM_MODEL") or self.model_settings().model

    def llm_problem(self) -> str:
        """Why the context model's LLM cannot run in this Python, or "": a codex/ model
        needs OpenAI's Codex SDK (openai_codex) importable here."""
        model = self.model()
        if self.model_settings().own_class or model.partition("/")[0] != "codex":
            return ""
        if importlib.util.find_spec("openai_codex") is None:
            return (f"the Gatherer's model {model} runs through OpenAI's Codex SDK, which is not installed "
                    f"for {sys.executable}: pip install openai-codex")
        return ""

    def set_llm(self, model: Optional[str] = None, api_base: Optional[str] = None,
                key_env: Optional[str] = None) -> dict:
        """Write [policies.llm] in config.toml: each of `model`, `api_base`,
        `key_env` that is given (None: left as it is; "": removed). Only those
        lines change -- the rest of the file, comments included, stays. An
        older config's `url` becomes `api_base` (unless one is given) and goes.
        Every group reads it on its next call. Returns the section as written.

        Raises:
            ConfigError: the file would not parse after the change.
        """
        self.ensure()
        old = self._llm_config()
        if old.get("url") and api_base is None and not old.get("api_base"):
            api_base = str(self.api_base_of(old["url"]) or "")
        values = {"model": model, "api_base": api_base, "key_env": key_env}
        if old.get("url"):
            values["url"] = ""
        group_settings.set_llm_keys(self.config_path, values)     # ConfigError where it would not parse: not written
        self._loaded.forget()
        return dict(self._llm_config())

    @staticmethod
    def api_base_of(url) -> Optional[str]:
        """A base URL as LiteLLM takes it: without a trailing / or /responses."""
        base = str(url or "").rstrip("/")
        return base[:-len("/responses")] if base.endswith("/responses") else (base or None)

    def tokenizer(self):
        from galaxia.agents.context.tokenizers import Tiktoken
        return Tiktoken()

    def build_policy(self, spec: PolicySpec, options: Dict[str, Any]):
        """The policy, given whichever of these its constructor takes: the
        format of the context manager's own messages, the LLM (its default
        model on it), its options (the catalog's, then the group's), the
        tokenizer, and Jobs, to start background work (a worker that gets the
        same policy from this home). It imports nothing of the harness."""
        from galaxia.agents.context.interface import FORMAT as format
        from galaxia.agents.context.worker.jobs import WorkerJobs
        options = {**spec.options, **options}
        cls = self.policy_class(spec)
        offered = {"format": format, "llm": self.llm(), "options": options, "tokenizer": self.tokenizer(),
                   "jobs": WorkerJobs("galaxia.agents.context.home:manager", [REPO, self.plugins], log=paths.worker_log)}
        try:
            params = inspect.signature(cls).parameters
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"policy {spec.name}: {spec.origin} is not a class that can be built: {exc}") from exc
        takes_all = any(p.kind is p.VAR_KEYWORD for p in params.values())
        try:
            return cls(**{k: v for k, v in offered.items() if takes_all or k in params})
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"policy {spec.name}: bad options {sorted(options)}: {exc}") from exc
        except Exception as exc:  # noqa: BLE001
            raise ConfigError(f"policy {spec.name}: could not be built: {exc!r}") from exc

    # ---- gatherers

    def group_path(self, group: str) -> str:
        return settings.group_file(paths.group_dir(group))

    def group(self, group: str, create: bool = True) -> GroupConfig:
        """The group's config: gatherer.toml, made from the defaults the
        first time."""
        path = self.group_path(group)
        if not settings_files.exists(path):
            if not create:
                raise ConfigError(f"gatherer {group}: no {path}")
            policy = self.default_policy()
            spec = self.policies().get(policy)
            if spec is None:
                raise ConfigError(f"[policies] default = {policy!r} is not a known policy")
            self.write_group(GroupConfig(group, policy, self.default_pollers(), {}, path))
        return group_settings.group(path, group, self.default_policy)

    def write_group(self, cfg: GroupConfig) -> None:
        group_settings.write_group(cfg)

    def new_group(self, group: str, policy: Optional[str] = None, pollers: Optional[List[str]] = None,
                     force: bool = False, none: bool = False) -> str:
        """A group's config made ahead of use (`ag home new`): with `policy`, else the default, and `pollers`, else
        [pollers] default (`none`: no pollers) -> its path. ConfigError: it exists (unless `force`), or names a policy
        or a poller the home does not know."""
        path = self.group_path(group)
        if settings_files.exists(path) and not force:
            raise ConfigError(f"{path} exists (--force to replace it)")
        policy = policy or self.default_policy()
        if self.policies().get(policy) is None:
            raise ConfigError(f"no policy {policy!r}; `list` shows them")
        chosen = [] if none else (list(pollers) if pollers else self.default_pollers())
        unknown = [p for p in chosen if p not in self.pollers()]
        if unknown:
            raise ConfigError(f"no poller {', '.join(unknown)}; `list` shows them")
        self.write_group(GroupConfig(group, policy, chosen, {}, path))
        return path

    def locked_policy(self, group: str) -> Optional[str]:
        """The policy the gatherer's reads were made by, if any."""
        import sqlite3
        db = paths.db_path(group)
        if not os.path.exists(db):
            return None
        conn = sqlite3.connect(db)
        try:
            row = conn.execute("SELECT manager FROM _reads WHERE manager IS NOT NULL ORDER BY read_id DESC LIMIT 1") \
                .fetchone()
        except sqlite3.Error:
            row = None
        finally:
            conn.close()
        return row[0] if row else None

    def manager(self, group: str):
        """A new manager for the group: its policy, with its options.
        Refused if the group was read with another policy."""
        from ..manager import Manager
        cfg = self.group(group)
        spec = self.policies().get(cfg.policy)
        if spec is None:
            raise ConfigError(f"gatherer {group}: policy {cfg.policy!r} is not known ({cfg.path})")
        policy = self.build_policy(spec, cfg.options)
        locked = self.locked_policy(group)
        if locked and locked != policy.name:
            raise ConfigError(f"gatherer {group} was read with policy {locked!r}; {cfg.path} asks for "
                              f"{cfg.policy!r} ({policy.name}). A gatherer keeps its policy: start a new one.")
        return Manager(policy)

    def problems(self) -> List[str]:
        """What in the registry cannot be resolved, or does not fit."""
        out = []
        try:
            policies, pollers = self.policies(), self.pollers()
        except ConfigError as exc:
            return [str(exc)]
        for spec in policies.values():
            try:
                self.policy_class(spec)
            except ConfigError as exc:
                out.append(str(exc))
        try:
            unknown = [p for p in self.default_pollers() if p not in pollers]
        except ConfigError as exc:
            unknown, out = [], out + [str(exc)]
        if unknown:
            out.append(f"[pollers] default names {', '.join(unknown)}, which [pollers.available] does not")
        if self.default_policy() not in policies:
            out.append(f"[policies] default = {self.default_policy()!r} is not a known policy")
        return out


# ---------------------------------------------------------------- what the server and the worker call

_HOMES: Dict[str, Home] = {}
_HOMES_LOCK = threading.Lock()


def home(root: Optional[str] = None) -> Home:
    """The Home at `root` (default: GALAXIA_HOME, or ~/.galaxia), one per process."""
    root = os.path.abspath(os.path.expanduser(root or paths.HOME))
    with _HOMES_LOCK:
        if root not in _HOMES:
            _HOMES[root] = Home(root)
        return _HOMES[root]


def manager(group: str):
    """A new manager for `gatherer`, as its config says: the server's
    factory, and the background worker's."""
    return home().manager(group)

