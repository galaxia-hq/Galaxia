"""The tests of the Python server, sorted (DESIGN.md, "Step 15", 6.2): every test module that imports
application_layer.server -- 58 that test it in their own process and 8 of the harness's black-box tests that reach into
it -- each listed with where it goes as the platform becomes TypeScript:

    agent     the agent layer's, tested through the server: moved to the agent service or its parts (by 15.12)
    platform  the platform's, as anything outside it meets it: carried by its part's conformance scenarios
              (parts/<part>.py) and moved onto the harness or the suite when the phase that ports the part begins
              (15.3 places and reader, 15.4 home, 15.5 apps, ...); until then run against the Python server alone
    python    the Python server's own: its internals, gone with it (15.12) -- the phase that ports the part brings a
              unit test of its own; each such module says so at its top ("Dies with the Python server")
    stays     Python that stays (the `galaxia` command, the Python SDK, the harness, the import rules): re-pointed
              as the Python server goes (15.12)
    harness   a black-box test on the harness's Platform that still reaches into the server (its import named): the
              reach replaced in its part's phase

`check()` lists what is wrong with the list: a module that imports the server not in it, one in it that no longer
does (tests/test_platform_conformance.py runs it)."""

import os
import re
from typing import Dict, List, Tuple

#: module -> (where it goes, the part of the platform it is about, why).
SORTED: Dict[str, Tuple[str, str, str]] = {
    # -- the harness's black-box tests (a Platform each) that reach into the server
    "test_app_contributions": ("harness", "apps", "contributions.Contributions, read in-process for a unit case"),
    "test_app_notifications": ("harness", "gateway", "tool_gateway's constants"),
    "test_galaxia_dx_platform": ("harness", "apps", "app_settings, api.apps, apps.calls and process, for unit cases"),
    "test_galaxia_instances_close": ("harness", "apps", "server.serve for an in-process case"),
    "test_galaxia_pane": ("harness", "agents", "panel_socket, calls, capabilities, pane.record_now"),
    "test_page_socket": ("harness", "gate", "calls, capabilities, compositor: the call lists compared"),
    "test_platform_editor": ("harness", "docs", "livedocs, for its merge's unit cases (15.7: ported to @galaxia/livedocs' "
                             "and docs/' tests; its panels' cases black box on either server)"),
    "test_testing_harness": ("harness", "front", "app, app_host, tool_gateway: the control routes' own checks"),
    # -- the agent layer's, tested through the server
    "test_coordination_application": ("agent", "link", "coordination driven by a fake application side"),
    "test_daemon": ("agent", "link", "the agent service's socket and the platform as its client"),
    "test_harness_conformance": ("agent", "agents", "the harnesses' plugins"),
    "test_home_db": ("agent", "home", "the home's one database (ag home merge)"),
    "test_local_api_apps": ("agent", "apps", "the apps on AgentAPI: their events through the log service"),
    "test_local_api_history": ("agent", "agents", "AgentAPI's history calls"),
    "test_local_api_settings": ("agent", "agents", "ag's settings through AgentAPI"),
    "test_local_api_terminal": ("agent", "agents", "an agent's terminal through AgentAPI"),
    "test_log_service": ("agent", "link", "the log service's writers"),
    "test_loopback": ("agent", "link", "AgentAPI through JSON (loopback)"),
    "test_permissions": ("agent", "agents", "Claude Code's permissions asked in its terminal, answered"),
    "test_platform_answers": ("agent", "agents", "a question's keys typed (answers.py)"),
    "test_platform_codex_rollout": ("agent", "agents", "codex's rollout followed by ag's hook"),
    "test_platform_coordination": ("agent", "places", "actors messaging each other, the gatherer agent"),
    "test_platform_naming": ("agent", "agents", "an actor's name (naming.py), its harness's store"),
    "test_platform_sessions": ("agent", "agents", "the runtime's sessions; its EndpointTest: agents' routes"),
    "test_platform_settings": ("agent", "agents", "ag's config.toml read and written"),
    "test_state_follow": ("agent", "home", "the reducer followed over a home"),
    # -- the platform's, black box: its part's scenarios carry them
    "test_app_agent_messages": ("platform", "apps", "an app's backend messaging its own agents"),
    "test_app_capabilities": ("platform", "gate", "every call's capability check"),
    "test_app_first_party": ("platform", "gate", "the system tier's capabilities, first party apps alone"),
    "test_app_host_served": ("platform", "apps", "the host's side of the test apps, served"),
    "test_app_kit": ("platform", "apps", "an app's manifest and its event types as the platform declares them"),
    "test_app_notices": ("platform", "apps", "notifications"),
    "test_app_ports": ("platform", "front", "each app's panel on a port of its own, kept"),
    "test_app_process": ("platform", "apps", "a backend's process: started, ended, started again"),
    "test_app_replaces": ("platform", "apps", "an app taking another's place"),
    "test_app_schedules": ("platform", "apps", "apps' schedules"),
    "test_local_api_organization": ("platform", "places", "the list's folders and groups' changes"),
    "test_panel_socket": ("platform", "gate", "a panel's own connection, its protocol"),
    "test_platform": ("platform", "home", "what the platform reads of a home"),
    "test_platform_app_catalog": ("platform", "apps", "the app manager as the other parts meet it: an app's choices "
                                  "and settings, its windows, its tools given (the installer's own: test_app_installer, "
                                  "black box since 15.9)"),
    "test_platform_app_host": ("platform", "apps", "the platform as the apps' host"),
    "test_platform_app_policy": ("platform", "places", "what adding an app to an actor or a task does"),
    "test_platform_avatars": ("platform", "reader", "each actor's avatar"),
    "test_platform_editor_open": ("platform", "docs", "Go to file's list (15.7: ported, docs_files.test.ts)"),
    "test_platform_editor_view": ("platform", "docs", "files shown, not edited (15.7: ported, docs_files.test.ts)"),
    "test_platform_folders": ("platform", "places", "a group's folders"),
    "test_platform_gatherer_folders": ("platform", "places", "the folders of groups"),
    "test_platform_groups": ("platform", "places", "actors and folders moved between groups"),
    "test_platform_live": ("platform", "home", "the streams, woken by each change"),
    "test_platform_scopes": ("platform", "places", "coordinators' scopes"),
    "test_platform_tasks": ("platform", "places", "tasks"),
    "test_platform_views_home": ("platform", "home", "the home as the page gets it"),
    # -- the Python server's own, gone with it
    "test_application_store": ("python", "places", "store.py: galaxia.db's tables as Python declares them"),
    "test_galaxia_home": ("python", "front", "galaxia_home.py's layout of the home"),
    "test_page_build": ("python", "front", "page_build.py's `ensure` (the build is build.mjs since 15.1)"),
    "test_platform_app": ("python", "front", "the FastAPI app: its routes, threads, models, the schema"),
    "test_platform_apps": ("python", "apps", "no module of the Python server names an app"),
    "test_sync_patch": ("python", "home", "sync/patch.py's diff and apply"),
    "test_livedocs_parity": ("python", "docs", "livedocs.py's merge and difflib against @galaxia/livedocs' (15.7)"),
    # -- what stays Python
    "test_app_venvs": ("stays", "installer", "an app's environment: the Python SDK's command (choice 9)"),
    "test_galaxia_command": ("stays", "front", "the `galaxia` command"),
    "test_galaxia_packaging": ("stays", "apps", "galaxia_app and galaxia_interface found"),
    "test_layers": ("stays", "front", "the import rules (15.12: the new layout's)"),
    "test_platform_restart": ("stays", "front", "an unsupervised restart (galaxia/cli/restart.py since 15.1)"),
    "test_web_home": ("stays", "home", "the browser tests' home builder"),
}

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMPORTS = re.compile(r"application_layer\.server|from application_layer import server")
MARK = "Dies with the Python server"


def importing() -> List[str]:
    """The test modules that import the Python server."""
    out = []
    for name in sorted(os.listdir(TESTS)):
        if name.startswith("test_") and name.endswith(".py"):
            with open(os.path.join(TESTS, name), encoding="utf-8") as fh:
                if IMPORTS.search(fh.read()):
                    out.append(name[:-3])
    return out


def check() -> List[str]:
    """What is wrong with the list (module doc)."""
    found = set(importing())
    wrong = [f"{m}: imports the Python server, not sorted" for m in sorted(found - set(SORTED))]
    wrong += [f"{m}: sorted, but imports the Python server no longer" for m in sorted(set(SORTED) - found)]
    for m, (where, _, _) in SORTED.items():
        if where == "python" and m in found:
            with open(os.path.join(TESTS, m + ".py"), encoding="utf-8") as fh:
                if MARK not in fh.read(3000):
                    wrong.append(f"{m}: the Python server's own, not marked ({MARK!r} at its top)")
    return wrong


def counts() -> Dict[str, Tuple[int, int]]:
    """Each kind's (modules, tests): a test a `def test_...`."""
    out: Dict[str, Tuple[int, int]] = {}
    for m, (where, _, _) in SORTED.items():
        path = os.path.join(TESTS, m + ".py")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            n = len(re.findall(r"^\s+def test_", fh.read(), re.M))
        mods, tests = out.get(where, (0, 0))
        out[where] = (mods + 1, tests + n)
    return out
