r"""The harnesses Galaxia runs its agents on: one folder and one class per harness, everything of a harness in it -- what
it is (how it shapes its model calls, which of the text it sends is its own, what its tools do, what its own records of
a session hold), its adaptor and hook, and how it is started. What reads harnesses (the agent layer, ag's hook servers
and policies) reads them through this package, naming none of them.

    harnesses.get("claude")          a harness's class (Claude, Codex, ...): its rules, `call`, `items`, `read`; a
                                     session's name given in the harness's own store (`rename`, `rename_command`);
                                     how a person tells it apart and how its terminal behaves (`mark`, `fullscreen`,
                                     ...); its settings, adaptor, hook and `launch`
    harnesses.HARNESSES              every harness known here, by name, in the order a reader is offered them
    harnesses.runnable()             the names of those a session can be started on in a terminal (`command`)
    harnesses.DEFAULT                the harness of a session that names none

Each harness's folder (its name's, but Antigravity's: agy/; the harness is "antigravity" in every record):

    __init__.py  its class: the facts (facts.py) with its settings' defaults, its adaptor and hook by name, its launch
    facts.py     what it is, standard library only (ag_tests/test_harness_kit.py): its calls, pieces, tools, records
    adaptor.py   its calls as the context manager's events (to_events), and the context back as its calls (to_messages)
    hook.py      the context manager as its hook, in ag's hook server (its context_manager; counting, its tokens as its
                 provider counts them)
    launch.py    how one run of it is started, what its class's `launch` does
    mark.svg     its mark
    pi/, opencode/  their TypeScript plugin -- adaptor.ts, to_events.ts, to_messages.ts, context_manager.ts and the
                 setup.ts the harness loads -- in place of adaptor.py and hook.py: they run the context manager inside
                 themselves, no hook server

Beside them:

    base.py      the Harness class, and what reading gives: Call, Part (of a Kind), ToolCall, ToolResult; and what
                 reading its own record of a session gives: a Follower's Facts (`follow`)
    launching.py the one launch path: Run, Launch, `launch` -- for the runtime's agents and `ag <harness>` alike
    hook_servers.py  the hook servers the launches start: one per harness kind and upstream, on its port
    stub/        the stub harness: in every harness's place where GALAXIA_STUB_HARNESS is set (tests, test homes, a dry
                 run on a copied home), its launch a stand-in's -- nothing real is started or resumed

and from galaxia/utils/ (libraries of no layer): files/shell.py, what a shell command reads and writes, read from its
words; processes/, whether a process runs, on every OS (`running`); terminal/screen.py, a terminal's screen read back
from what was printed to it (Screen): what each harness's `box` reads to tell whether its message box, empty, has the
keys.

A new harness is a folder here with its class, and its line in HARNESSES (or a class of the user's own, named by its
section of config.toml, `class = "file.py:Class"`: launching.py's `harness_of`). Each class's `own_folders` are what
the agent layer leaves out of a session's work (galaxia/agents/view/calls.py's HARNESS_FOLDERS).

| harness | type | what the launch does | group | channel | the context model's own messages arrive as | turned off | token counts |
|---|---|---|---|---|---|---|---|
| Pi | hook | Loads the extension with `-e`, unless Pi already has the package installed. | `--ag-gatherer NAME` | the session | a hidden custom message | Pi's compaction | ag's, and each call's own |
| OpenCode | hook | Adds the plugin through `OPENCODE_CONFIG_CONTENT`. | the plugin's `gatherer` option | the session | a synthetic user message | auto-compaction and tool-output pruning | ag's, and each call's own |
| Claude Code | proxy | Starts a hook server if none is running for the upstream, and points `ANTHROPIC_BASE_URL` at it. | URL path `/h/<gatherer>/` | the session | system messages, or user-turn reminders (`system_messages`) | nothing | Anthropic's `count_tokens` |
| Codex | proxy | Starts a hook server if none is running for the upstream, and points the active provider's `base_url` at it (`-c`). | URL path `/h/<gatherer>/` | the thread | developer messages (`AG_CODEX_AG_ROLE=user`: user messages) | nothing | OpenAI's `input_tokens` |
| Antigravity | proxy | Starts a hook server if none is running for the upstream, points `GOOGLE_GEMINI_BASE_URL` at it, and has agy call the Gemini API itself (`--settings`). | URL path `/h/<gatherer>/` | the conversation | user messages in agy's `<SYSTEM_MESSAGE>` wrapper | nothing (its compaction is answered by a build) | Gemini's `countTokens` |

Token counts: the provider's own count of each call's events, set in place of ag's tokenizer's (see "Counting tokens"
in ag/integrations); "ag's, and each call's own" -- ag's tokenizer, scaled by how far each call's reported input
tokens ran over it.
"""

from typing import Dict, List, Optional

from .base import (MODELS, USERS, Action, AnswerError, Box, Call, CallKind, Fact, Facts, Follower,  # noqa: F401 - the
                   Harness, InstructionsError, Kind, Named, Part, RenameError, SaveError, Shape, ToolCall, TrustError,
                   ToolResult, follow)  # package's API
from galaxia.agents.model.agent import DEFAULT_HARNESS

from .agy import Agy
from .claude import Claude
from .codex import Codex
from .opencode import Opencode
from .pi import Pi

HARNESSES: Dict[str, Harness] = {h.name: h for h in (Claude(), Codex(), Agy(), Pi(), Opencode())}
#: The harness a session that names none ran on: the model's (agent.py's DEFAULT_HARNESS, applied by its
#: `harness_or_default`).
DEFAULT = DEFAULT_HARNESS


def register(harness: Harness) -> Harness:
    """`harness` added to HARNESSES (or put in place of the one of its name): a harness whose class lives outside this
    package, known to everything that reads harnesses through it -- ag, and the platform, once registered before they
    load. Returns it."""
    if not isinstance(harness, Harness) or not harness.name:
        raise ValueError("a Harness with a name")
    HARNESSES[harness.name] = harness
    return harness


def runnable() -> List[str]:
    """The names of the harnesses a session can be started on in a terminal (`Harness.runs_in_terminal`), in order."""
    return [n for n, h in HARNESSES.items() if h.runs_in_terminal]


def get(name: Optional[str]) -> Optional[Harness]:
    """The harness named `name` ("claude", "codex", "antigravity"); None for one this package has no class for."""
    return HARNESSES.get(name or "")


def words(text: str, harness: Optional[str] = None) -> tuple:
    """(the Kind, the user's words as they typed them) of a message's text in the user's name, its harness's wrappers
    taken off (Harness.words): `harness`'s, else whichever harness's wrapper it is in (they do not overlap)."""
    h = get(harness)
    if h is not None:
        return h.words(text)
    for h in (HARNESSES["codex"], HARNESSES["claude"], HARNESSES["antigravity"]):
        got = h.words(text)
        if got != (Kind.USER, text):
            return got
    return Kind.USER, text
