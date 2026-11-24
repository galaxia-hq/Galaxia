"""What a panel's calls of its `galaxia` object are answered with, over its own connection (api/panel_socket.py): ONE
function checks a call against the app's manifest and ONE serves it -- the same two an app's backend's calls go
through over its stdin and stdout, so a call is the same whichever way it came.

    check(host, app, instance, call, args)                  None when the app may make it; AppError otherwise
    dispatch(host, app, instance, call, args, incoming)     its answer, or a Streamed (a stream's items); AppError
    Streamed(items, cancel)                                 an answer that is a stream, as dispatch returns one
    kind_of(status)                                         an AppError's status as the protocol's word for it

Those two are Track A's (application_layer/dashboard/apps/capabilities.py's `check` and apps/calls.py's `serve`, with
side="panel"), not yet on this branch: until it merges, `check` refuses what the definition doesn't give a panel and
`dispatch` serves nothing. No second implementation of the calls or of the checks is written here."""

from typing import Any, Callable, Dict, Iterable, Optional

from application_layer.app_kit import AppError, Instance

from application_layer.galaxia_app.galaxia_app import definition    # (`galaxia_app`, once Track A installs it so)

PANEL = "panel"
#: An AppError's status as the protocol's error kind (galaxia_app's errors.py).
KINDS = {400: "invalid", 401: "refused", 403: "refused", 404: "not_found", 409: "refused", 410: "gone", 413: "invalid",
         502: "gone", 503: "gone"}


def kind_of(status: int) -> str:
    return KINDS.get(int(status or 0), "error")


class Streamed:
    """An answer that is a stream: its items, as they come (an iterable, taken in a thread of its own), and what to do
    when the panel no longer wants them (`cancel`). (galaxia_app's protocol.Streamed, once it merges.)"""

    def __init__(self, items: Iterable[Any], cancel: Optional[Callable[[], None]] = None):
        self.items, self.cancel = items, cancel


def check(host: Any, app: str, instance: Optional[Instance], call: str, args: Dict[str, Any]) -> None:
    """Whether app `app`'s panel, bound to `instance`, may make `call` with `args`.
    TODO(Track A): application_layer/dashboard/apps/capabilities.py's check(host, app, instance, call, args,
    side="panel") -- the one capability check of every app call -- in place of this, once it merges."""
    c = definition.CALLS.get(call)
    if c is None:
        raise AppError(f"{call}: no such call", 404)
    if c.where == definition.BACKEND:
        raise AppError(f"{call}: the backend's alone, not a panel's", 403)
    if instance is not None and instance.app != app:
        raise AppError(f"{instance.id}: not an instance of {app}", 403)


def dispatch(host: Any, app: str, instance: Instance, call: str, args: Dict[str, Any], incoming: Any = None) -> Any:
    """`call` of app `app`'s panel, bound to `instance`, served: its answer, or a Streamed.
    TODO(Track A): application_layer/dashboard/apps/calls.py's serve(host, app, call, {**args, "instance": {"id":
    instance.id, "gatherer": instance.gatherer}}, incoming, side="panel") in place of this, once it merges."""
    raise AppError(f"{call}: not served over a panel's connection until the dashboard's dispatcher (Track A) is in", 501)
