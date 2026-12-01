"""(Kept as it was before step 20c, for an agent service started before it: in the window between the update and
its restart it imports this module at its first launch of the harness, its facts.py and base.py the old ones
it has loaded -- launcher.py, the parts, cannot load beside those. Nothing else imports it; deleted at step 21.)

How Antigravity's CLI (agy) is started (its class's `launch`, for the runtime's agents and `ag antigravity ...` alike):
agy on its Gemini API route, that API pointed at a hook server that runs its hook (hook.py), for this run only:

    --settings '{"modelProvider": "gemini", ...}'     agy calls the Gemini API itself, not Google's Cloud Code API
    GOOGLE_GEMINI_BASE_URL  "http://127.0.0.1:<port>[/h/<gatherer>][/r/<run>][/a/<channel>]/l/<limit><path>"

The hook server relays to where agy would have gone: GOOGLE_GEMINI_BASE_URL as the environment has it, else
https://generativelanguage.googleapis.com. The key (GEMINI_API_KEY), the model and everything else stay as they were;
nothing is written to agy's settings.json (`--settings` is for the session only -- settings given with it are kept,
`modelProvider` set over them). Each agy conversation is a channel in the run's group.

<limit> is where agy compacts by itself, 256,000 tokens (its class's OWN_LIMIT), for the context manager to keep under
(its `harness_limit_fraction` of it).

agy's title call names no conversation: the run (`/r/<run>`, the id of the process agy runs as: `Run.pid`) says which
it is for. A conversation resumed by id (`--conversation <id>`) is claimed for the run (`Launch.session`); a new one is
not.

`--append-system-prompt <text>` is Galaxia's, not agy's (its facts' `instruction_args`: agy has no option for it):
taken out of agy's arguments and kept for the run, by the run's process, for agy's hook to add after the system
instruction of each of the run's calls:

    <home>/runs/antigravity/<run>.txt

The run's directory is kept the same way, beside them, for the hook to use when agy names none: agy states its
`Command Working Directory:` only when it has a workspace, and run in a folder it does not trust yet, with its first
message given (`--prompt-interactive`), it has none:

    <home>/runs/antigravity/<run>.cwd

A run's files stay while its process does; the next launch clears those whose process is gone (`tidy`). The hook
reads them (hook.py's `Told`, which has its own copy of `path`: the two sides share nothing else).
"""

import json
import os
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from ..hook_servers import HookServers
from ..launching import Launch, LaunchError, Run
from galaxia.utils.processes import running
from .facts import APPEND

KINDS = ("txt", "cwd")                  # its instructions, its directory


def path(home: str, run: str, kind: str = "txt") -> str:
    return os.path.join(home, "run", "runs", "antigravity", f"{run}.{kind}")


def keep(home: str, run: str, text: Optional[str], kind: str = "txt") -> None:
    """`text` kept as the run's instructions (`kind` "txt") or its directory ("cwd"); None: the run has none (a file
    left by an earlier process of the same id removed)."""
    p = path(home, run, kind)
    if text is None:
        try:
            os.remove(p)
        except OSError:
            pass
        return
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(p + ".tmp", p)


def tidy(home: str) -> None:
    """The files of runs whose process is gone, removed."""
    folder = os.path.dirname(path(home, "0"))
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        run, _, kind = name.partition(".")
        if kind not in KINDS or not run.isdigit():
            continue
        if not running(int(run)):                      # another user's process counts as still there
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass


DEFAULT_API = "https://generativelanguage.googleapis.com"
BASE_URL, KEY = "GOOGLE_GEMINI_BASE_URL", "GEMINI_API_KEY"
PROVIDER = {"modelProvider": "gemini"}                          # agy's Gemini API route (its 1.1.13 changelog)


def instructions_of(args: List[str]) -> Tuple[Optional[str], List[str]]:
    """(the run's instructions, `--append-system-prompt`'s -- the last given -- or None; the arguments without it)."""
    out, told, i = [], None, 0
    while i < len(args):
        a = args[i]
        if a == "--":
            out += args[i:]
            break
        if a == APPEND and i + 1 < len(args):
            told, i = args[i + 1], i + 2
            continue
        if a.startswith(APPEND + "="):
            told, i = a[len(APPEND) + 1:], i + 1
            continue
        out.append(a)
        i += 1
    return told, out


def session_args(args: List[str]) -> Tuple[List[str], Optional[str]]:
    """(agy's arguments, `modelProvider: "gemini"` set in its `--settings`, or added; the conversation they resume by
    id, else None). Raises LaunchError for settings that are not inline JSON, or that name another provider."""
    out, settings, session, i = [], {}, None, 0
    while i < len(args):
        a = args[i]
        if a == "--":
            out += args[i:]
            break
        name, _, value = a.partition("=") if a.startswith("--") else (a, "", "")
        if name in ("--settings", "--conversation") and not value and i + 1 < len(args):
            value, i = args[i + 1], i + 1
        if name == "--settings":
            try:                        # shortcut: inline JSON only, not agy's settings-file path; read the file if asked
                settings = json.loads(value)
            except ValueError:
                settings = None
            if not isinstance(settings, dict):
                raise LaunchError("ag takes agy's --settings as an inline JSON object")
            if settings.get("modelProvider", "gemini") != "gemini":
                raise LaunchError("ag hooks agy on its Gemini API route only (modelProvider \"gemini\")")
        elif name == "--conversation":
            session = value
            out += ["--conversation", value]
        else:
            out.append(a)
        i += 1
    return ["--settings", json.dumps({**settings, **PROVIDER}), *out], session


def launch(h, run: Run, settings: Dict[str, Any], home: str) -> Launch:
    """agy on its Gemini API route, GOOGLE_GEMINI_BASE_URL pointed at the hook server -- started if none with its
    upstream is running (not in a dry run)."""
    told, args = instructions_of(run.args)
    args, session = session_args(args)
    if not run.env.get(KEY) and not run.dry_run:
        raise LaunchError(f"agy's Gemini API route needs a key: set {KEY}")
    url = urlsplit(run.env.get(BASE_URL) or DEFAULT_API)
    origin, path = f"{url.scheme}://{url.netloc}", url.path.rstrip("/")
    options = {"adaptor": run.adaptor} if run.adaptor else {}
    server_url, _ = HookServers(home).serving(h.hook, origin, int(settings["port"]), run.dry_run,
                                              f"{BASE_URL} already points at a hook server ag started ({origin})", "",
                                              options)
    named = None if run.dry_run or not run.pid else str(run.pid)              # the process agy runs as
    server_url += (f"/h/{run.group}" if run.group else "") + (f"/r/{named}" if named else "") \
        + (f"/a/{run.channel}" if run.channel else "") \
        + f"/l/{h.OWN_LIMIT}"                       # where it compacts by itself: the context manager keeps under it
    if named:
        tidy(home)
        keep(home, named, told or None)
        keep(home, named, os.path.abspath(run.cwd or os.getcwd()), "cwd")
    return Launch([*run.command, *args], {**run.env, BASE_URL: server_url + path},
                  [f"{BASE_URL}={server_url + path} -> {origin}{path}",
                   f"agy's own limit: {h.OWN_LIMIT} tokens, where it compacts by itself; the context manager keeps "
                   f"under it"], session)
