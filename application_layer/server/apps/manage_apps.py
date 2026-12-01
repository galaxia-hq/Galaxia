"""The calls of `manage_apps`, the system tier's (definition.SYSTEM; DESIGN.md, "The end": Settings, with the app
manager in it): the apps installed, installing, updating and uninstalling them, each app's choices and settings, and the
user's answer to an agent's request -- each answered by what answered the Apps page's routes (api/app_catalog.py's,
those `galaxia apps` asks kept; the page's alone -- the updates, a Retry, the user's answer -- removed with it):
app_catalog.py (the installer's installing.py does the work on disk),
app_settings.py and app_policy.py, app_requests.py.

    apps.catalog          GET /api/apps/catalog: app_catalog's `catalog` -- the app folders read again first -- and
                          `requests`, the agents' requests waiting for the user (app_requests' `pending`, the home's
                          app_requests), each with `who`: the agent as the home names it
    apps.updates          app_catalog's `updates`, {name: commit} (was GET /api/apps/updates, {updates})
    apps.stage            POST /api/apps/stage
    apps.install          POST /api/apps/install {id, update?}
    apps.retry            an app of Galaxia's index installed in the background (was POST /api/apps/install {retry})
    apps.discard          POST /api/apps/discard
    apps.uninstall        POST /api/apps/uninstall {name, data?}
    apps.choose           POST /api/apps/settings: `choose` below, the route's too -- each choice checked before any
                          is kept; the app's settings changed told to its backend and its open panels
    apps.decide           app_requests' `settle` (was POST /api/apps/requests/<id>)

What the installer refuses (InstallError: a folder or URL with no app, one installed already, one that comes with
Galaxia) is `invalid`, as the routes answered it (400). Each is `fn(c, args)`, c being calls.py's _Ctx: its host the
app host (`c.host`), AgentAPI `c.agents`."""

from typing import Any, Callable, Dict

from application_layer.installer.installing import InstallError
from galaxia_interface.manifest import ON_TASK, setting_value

from application_layer.server.app_backend import AppError

from .. import app_catalog, app_policy, app_requests, app_settings


def choose(host: Any, config: Callable[[], dict], app: str, chosen: dict) -> dict:
    """The user's choices of app `app` (`chosen`: any of agent, on_task, settings), each checked before any is kept,
    then kept -- `agent`, opened with an agent of its own from now on, or on its own (an app that can have one);
    `on_task`, what adding it to an actor or a task does (app_policy.py: one it can take); `settings`, {name: value} of
    its [[settings]], each checked against its type, the app's backend and its open panels told (settings_changed) ->
    those kept: {agent?, on_task?, settings?}. `config`: AgentAPI's, for a setting's first value (app_settings.py)."""
    m = host.hosted(app).manifest
    if not any(k in chosen for k in ("agent", "on_task", "settings")):
        raise AppError("which choice? agent, on_task or settings")
    if "settings" in chosen:
        if not isinstance(chosen["settings"], dict) or not chosen["settings"]:
            raise AppError("settings: {name: value}")
        for k, v in chosen["settings"].items():
            x = m.setting(k)
            if x is None:
                raise AppError(f"{k}: not a setting of {m.label}")
            try:
                setting_value(x, v)
            except ValueError as exc:
                raise AppError(str(exc)) from None
    if "agent" in chosen and not isinstance(chosen["agent"], bool):
        raise AppError("agent: true or false")
    if "agent" in chosen and not m.agent.offered:
        raise AppError(f"{app} has no agent of its own to open with")
    if "on_task" in chosen and not app_policy.allowed(m, chosen["on_task"]):
        can = [v for v in ON_TASK if app_policy.allowed(m, v)]
        raise AppError(f"on_task: one of {', '.join(can)} for {m.label}")
    got = app_settings.choose(app, chosen["agent"]) if "agent" in chosen else {}
    if "on_task" in chosen:
        got = {**got, "on_task": app_policy.choose(m, chosen["on_task"])}
    if "settings" in chosen:
        from ..api import panel_socket
        now = app_settings.set_values(m, chosen["settings"], config)
        host.settings_changed(app, now)                         # its backend told, if it runs
        panel_socket.settings_changed(app, now)                 # and its open panels
        got = {**got, "settings": now}
    return got


def _who(home: dict, actor: str, group: str) -> str:
    """The agent `actor` as the home names it, and its group: its name, else its first words, else its channel's
    start -- "Ada (g)"."""
    for g in home.get("gatherers") or ():
        for a in g.get("agents") or ():
            if actor in (a.get("channel"), (a.get("session") or {}).get("started_as")):
                name = a.get("name")
                name = name.get("text") if isinstance(name, dict) else name
                said = str(a.get("last_user_message") or "").strip().split("\n", 1)[0][:40]
                return f"{name or said or 'Agent ' + actor[:8]} ({g.get('name')})"
    return f"Agent {actor[:8]}" + (f" ({group})" if group else "")


def _catalog(c: Any, a: dict) -> dict:
    got = app_catalog.catalog(c.host)
    waiting = app_requests.pending()
    if waiting:
        try:
            home = c.agents.home_agents()
        except Exception:  # noqa: BLE001 - named by their channels, then
            home = {}
        waiting = [{**r, "who": _who(home, str(r.get("actor") or ""), str(r.get("gatherer") or ""))}
                   for r in waiting]
    return {**got, "requests": waiting}


def _installing(fn: Callable[..., Any]) -> Callable[..., Any]:
    """`fn`, the installer's refusals the call's: invalid (400), as the routes answered them."""
    def run(*args: Any) -> Any:
        try:
            return fn(*args)
        except InstallError as exc:
            raise AppError(str(exc), 400) from None
    return run


@_installing
def _discard(c: Any, a: dict) -> None:
    app_catalog.discard(str(a["id"]))


CALLS: Dict[str, Callable[[Any, dict], Any]] = {
    "apps.catalog": _installing(_catalog),
    "apps.updates": _installing(lambda c, a: app_catalog.updates(c.host)),
    "apps.stage": _installing(lambda c, a: app_catalog.stage(c.host, str(a["source"]))),
    "apps.install": _installing(lambda c, a: app_catalog.install(c.host, str(a["id"]), bool(a.get("update")))),
    "apps.retry": _installing(lambda c, a: app_catalog.retry(c.host, str(a["name"]))),
    "apps.discard": _discard,
    "apps.uninstall": _installing(lambda c, a: app_catalog.uninstall(c.host, str(a["name"]), bool(a.get("data")))),
    "apps.choose": lambda c, a: choose(c.host, c.agents.config, str(a["app"]),
                                       {k: v for k, v in a.items() if k != "app"}),
    "apps.decide": lambda c, a: app_requests.settle(c.host, str(a["id"]), bool(a["approve"])),
}
