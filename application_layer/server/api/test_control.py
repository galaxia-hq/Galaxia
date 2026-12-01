"""The test harness's control routes (application_layer/testing/README.md, "The control routes"): what a test needs of the
server that no route of the page's, an app's or an agent's gives it -- on a server started with --test-control alone
(app.py includes them then: the harness's server, never a platform of anyone's; elsewhere each is "not found"), asked
of this host as named, as every route is. They are the harness's contract with any server it tests: a server written
in another language answers them the same.

    POST /_test/call    {app, gatherer, instance, tool, args?, caller?, panel?, folder?, harness?, wait?}
                        a tool of the app called as the tool gateway calls one for agent `caller` of the group -- one
                        that may use the instance, as every call is checked; no session of the server's needed -- or,
                        `caller` null, by the user from its panel (`panel`: that panel's id) -> MCP's result, {content,
                        isError}. `wait`: seconds a tool its panel answers waits for one of its panels to be open
    POST /_test/flush   {} -> {}: the apps' records handed to be written so far, written (a read of them after sees them)
    POST /_test/backend {app} -> {pid}: the app's backend started, if it was not; its process's id (null: one in the
                        server's own process)
    POST /_test/adopt   {rows: [{session_id, gatherer, cwd, role}]} -> {}: actors an older version of an app started --
                        sessions as the agent layer lists them, the role naming the app and its instance -- attached to
                        their instances, as the server does as it starts with live updates (app_agents.py's
                        `adopt_all`)
    POST /_test/schedules        {groups, now} -> {}: the apps' [[schedules]] looked at by the test from now on, afresh
                        (nothing run yet): `groups` the groups whose instances are read first, `now` the clock's time
    POST /_test/schedules/tick   {at, now?} -> {ran: ["<app>/<schedule>", ...]}: one look at time `at`, each run due
                        then done before it answers (`now`: the clock's time from then on)
    GET  /_test/schedules        -> {state: {"<app>/<schedule>": {ran, pending, retry_at, last: {at, due, ok, ...}}}}

What else a test needs it reads from the home, whose layout is the server's contract too: an app's data folder
(<home>/apps/<app>/data, the installer's `data_path`) and the desktop app's token
(<home>/desktop-token, desktop.py)."""

import os
import threading
from typing import Any, Optional

from fastapi import APIRouter, Depends
from starlette.responses import Response

from .. import app_agents, app_schedules, galaxia_home, own_agents
from ..app_backend import AppError, Caller
from .common import Body, Errors, Parts, answer, failure, local_only

router = APIRouter(route_class=Errors, dependencies=[Depends(local_only)])
_waiting = threading.Lock()          # one call at a time sets how long a panel is waited for


def _host(srv):
    if getattr(srv, "app_host", None) is None:
        raise AppError("no apps here", 404)
    return srv.app_host


def _text(body: dict, key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value:
        raise AppError(f"{key}: required")
    return value


def _optional(body: dict, key: str) -> Optional[str]:
    value = body.get(key)
    if value is not None and not isinstance(value, str):
        raise AppError(f"{key}: a string, or null")
    return value or None


@router.post("/_test/call")
def call(srv: Parts, body: Body) -> Response:
    """A tool of the app called as agent `caller` of the group, as the tool gateway calls it, or by the user from its
    panel (module doc) -> MCP's result."""
    try:
        h = _host(srv)
        name, gatherer, instance, tool = (_text(body, k) for k in ("app", "gatherer", "instance", "tool"))
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        caller = Caller(channel=_optional(body, "caller"), gatherer=gatherer, harness=_optional(body, "harness"),
                        folder=_optional(body, "folder"), panel=_optional(body, "panel"))
        inst = h.instance(gatherer, instance, name)
        wait = body.get("wait")
        if wait is None:
            got = h.call(name, inst, tool, args, caller, from_panel=caller.channel is None)
        else:
            with _waiting:
                was, h.page_wait = h.page_wait, float(wait)
                try:
                    got = h.call(name, inst, tool, args, caller, from_panel=caller.channel is None)
                finally:
                    h.page_wait = was
        return answer(got.to_dict())
    except AppError as exc:
        return failure(exc.status if 400 <= exc.status < 600 else 400, str(exc))


@router.post("/_test/flush")
def flush(srv: Parts, body: Body) -> Response:
    """The apps' records handed to be written so far, written."""
    _host(srv).flush()
    return answer({})


@router.post("/_test/backend")
def backend(srv: Parts, body: Body) -> Response:
    """The app's backend, started if it was not -> {pid}: its process's (null: in the server's own process)."""
    try:
        got = _host(srv).backend(_text(body, "app"))
    except AppError as exc:
        return failure(exc.status if 400 <= exc.status < 600 else 400, str(exc))
    process = getattr(got, "process", None)
    return answer({"pid": getattr(process, "pid", None)})


@router.post("/_test/adopt")
def adopt(srv: Parts, body: Body) -> Response:
    """Actors an older version of an app started, attached to their instances (app_agents.py's `adopt_all`): each
    row's role, as the agent layer kept such an actor's before the platform kept its own records, taken in first, as the
    platform takes in the agent layer's rows from before as it starts (own_agents.py's `taken_in`)."""
    rows = body.get("rows")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return failure(400, "rows: a list of sessions, {session_id, gatherer, cwd, role}")
    own_agents.taken_in({str(r.get("session_id")): got for r in rows for got in [own_agents.role_of(r)] if got})

    class Listed:                                   # the agent layer's list of sessions, as the server reads it
        def sessions(self) -> list:
            return [dict(r) for r in rows]
    app_agents.adopt_all(Listed(), _host(srv))
    return answer({})


class _Clock:
    """The schedules' clock: the time a test last gave."""

    def __init__(self, now: float):
        self.now = now

    def __call__(self) -> float:
        return self.now


@router.post("/_test/schedules")
def schedules_new(srv: Parts, body: Body) -> Response:
    """The apps' schedules looked at by the test alone from now on, afresh: none run yet."""
    groups, now = body.get("groups"), body.get("now")
    if not isinstance(groups, list) or not all(isinstance(g, str) for g in groups):
        return failure(400, "groups: a list of the groups' names")
    if not isinstance(now, (int, float)):
        return failure(400, "now: the clock's time, in seconds since the epoch")
    if srv.test_schedules is not None:
        srv.test_schedules.close()
    path = galaxia_home.test_schedules_file()
    try:
        os.remove(path)
    except OSError:
        pass
    names = list(groups)
    srv.test_schedules = app_schedules.Schedules(_host(srv), path=path, clock=_Clock(float(now)), threads=False,
                                                 gatherers=lambda: names)
    return answer({})


def _schedules(srv) -> Any:
    if srv.test_schedules is None:
        raise AppError("no schedules looked at yet: POST /_test/schedules first", 409)
    return srv.test_schedules


@router.post("/_test/schedules/tick")
def schedules_tick(srv: Parts, body: Body) -> Response:
    """One look at time `at`: each run due then done -> {ran}."""
    try:
        s = _schedules(srv)
    except AppError as exc:
        return failure(exc.status, str(exc))
    at = body.get("at")
    if not isinstance(at, (int, float)):
        return failure(400, "at: a time, in seconds since the epoch")
    if isinstance(body.get("now"), (int, float)):
        s.clock.now = float(body["now"])
    return answer({"ran": s.tick(float(at))})


@router.get("/_test/schedules")
def schedules_state(srv: Parts) -> Response:
    """What the test's schedules keep of each: {state}."""
    try:
        s = _schedules(srv)
    except AppError as exc:
        return failure(exc.status, str(exc))
    with s.lock:
        return answer({"state": {k: dict(v) for k, v in s.state.items()}})
