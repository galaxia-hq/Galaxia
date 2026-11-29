"""The system tier's `layout` calls the server answers (definition.SYSTEM; DESIGN.md, "The end", step 5): the page's
frame host's -- what the compositor follows of each app panel it shows, and hands it. The rest of `layout` (watch,
show, close) is the page's own, answered by the compositor for the frame that asks (`where` "panel").

    apps.watch    GET /api/apps/stream (types none, messages): the instance's word as the host tells its panels --
                  {name, attached} first and as it changes, {closed: by} last as it is closed
    apps.handle   POST /api/apps/handle: a handler's call handed to one of the instance's panels (api/panel_socket.py's
                  `deliver`)

Kept beside the home's `instances` (home.watch), which lists the same name and agents: the word comes as the host
tells it, not after a read of the whole home -- and says who closed an instance, where a group's merge closed it
("group": its move shows the panel anew), which the home, where it is gone either way, cannot."""

import queue
from typing import Any

from galaxia_interface.protocol import Streamed

from application_layer.server.app_backend import AppError

TELL_WAIT = 1.0               # seconds a wait on the instance's word lasts, its cancel looked at between


def watch(c: Any, a: dict) -> Streamed:
    """The instance's word (module doc), from its subscription to what the host tells its panels: the panel's base
    stream's, as one of the instance's panels follows it (panels.count counts it)."""
    h = c.host
    inst = h.instance(str(a["group"]), str(a["id"]))
    sub, leave = h.subscribe(inst.app, inst, [], 0, True)

    def items():
        try:
            yield {"name": inst.name, "attached": h.agents_of(inst)}
            while not c.cancelled():
                try:
                    got = sub.queue.get(timeout=TELL_WAIT)
                except queue.Empty:
                    continue
                if got is None:
                    return
                name, value = got
                if name != "message" or not isinstance(value, dict) or value.get("ag") != "instance":
                    continue
                word = {k: v for k, v in value.items() if k != "ag"}
                if word.get("closed"):
                    yield {"closed": word["closed"]}
                    return
                yield {"name": word.get("name") or "", "attached": list(word.get("attached") or [])}
        finally:
            leave()

    def cancel() -> None:
        sub.queue.put(None)
    return Streamed(items(), cancel=cancel)


def handle(c: Any, a: dict) -> dict:
    """A handler's call -- intent, link, notice_opened, drop -- handed to the instance's panel on connection `panel` ->
    {value}: a drop's, whether the panel took it (waited for, as /api/apps/handle waits), else none."""
    from ..api import panel_socket                   # (it imports the calls: here, once a call is made)
    inst = c.host.instance(str(a["group"]), str(a["id"]))
    args = a.get("args") if isinstance(a.get("args"), dict) else {}
    got = panel_socket.deliver(str(a["panel"]), inst.app, inst.id, str(a["handler"]), args)
    return {"value": got} if str(a["handler"]) == "drop" else {}


CALLS = {
    "apps.watch": watch,
    "apps.handle": handle,
}
