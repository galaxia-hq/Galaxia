"""What an app may call (galaxia_interface's capabilities.py: what each call needs of its manifest), checked by the
dashboard on every call of the `galaxia` object, whichever way it came: its backend's over its connection (calls.py),
its panel's over postMessage. ONE function for both:

    check(host, app, instance, call, args, side="backend")
        app      the app's name (its manifest, the host's) -- or who calls, a Principal: an app's, or the
                 compositor's (the page itself, compositor.py), its manifest and whether it is first party its own
        instance the instance the call is bound to (app_backend.py's Instance, the host's own), or None for the app's own calls
                 (instances.list, data.folder): whose attached agents an agent-addressed call is checked against
        call     the definition's name, "agents.send"
        args     its arguments, as the call carries them
        side     "backend" or "panel": a panel's call is the panel's alone (ui.*), a backend's the backend's
    -> None when it may; AppError otherwise -- 403 refused, 404 no such call, 400 not its arguments -- in words the
    app (and its user) can read. Whether the app is first party (a `chat` call's need) is the installer's first_party: an
    app shipped with Galaxia, in the repository's apps/.

    served_file(host, app, instance, named)
        the real path of the file an app's answer to its panel's request names (galaxia_app's Response.file_at), if it
        may serve it: under its data folder (<home>/galaxia/apps/<name>/data), the instance's folder, the app's own folder --
        or, for an app asking `docs`, under the root it names -- which the server then serves from disk, ranges and
        all (api/apps.py). AppError 403 / 404 otherwise.
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional, Union

from galaxia_interface import capabilities as _rules
from galaxia_interface import definition
from galaxia_interface.errors import GalaxiaError

from application_layer.server.app_backend import AppError, Instance
from application_layer.installer.finding import first_party

STATUS = {"refused": 403, "not_found": 404, "invalid": 400, "gone": 410}


@dataclass(frozen=True)
class Principal:
    """Who makes a call (DESIGN.md, "The end"): an app -- its manifest as the host found it, first party or not -- or
    the compositor, the page itself (compositor.py), Galaxia's own: trusted as a first party app, bound to no instance
    of its own (`instanced` False: a call of its bound to an instance only where it names one, any app's), making only
    the calls it `serves` (None: an app's, all its manifest lets it)."""
    name: str
    manifest: Any
    first_party: bool
    instanced: bool = True
    serves: Optional[frozenset] = None


def principal(host: Any, app: Union[str, Principal]) -> Principal:
    """Who `app` is: as given, or the app of that name as the host found it."""
    if isinstance(app, Principal):
        return app
    m = host.hosted(app).manifest
    return Principal(app, m, first_party(m))


def check(host: Any, app: Union[str, Principal], instance: Optional[Instance], call: str, args: Dict[str, Any],
          side: str = definition.BACKEND) -> None:
    """Whether app `app` (or the Principal) may make `call` with `args` from `side`, bound to `instance` (module
    doc)."""
    who = principal(host, app)
    if instance is not None and who.instanced and instance.app != who.name:
        raise AppError(f"{instance.id}: not an instance of {who.name}", 403)
    if who.serves is not None and call not in who.serves:
        raise AppError(f"{call}: not a call {who.manifest.label} makes", 404)
    attached = host.agents_of(instance) if instance is not None else []
    try:
        _rules.check(who.manifest, call, args, attached, side, who.first_party)
    except GalaxiaError as exc:
        raise AppError(str(exc), STATUS.get(exc.kind, 400)) from None


def served_file(host: Any, app: str, instance: Optional[Instance], named: Any) -> str:
    """The file `named` ({path, root?}) app `app` answered its panel's request with, bound to `instance` (or none):
    its real path, if it may serve it (module doc)."""
    m = host.hosted(app).manifest
    if not isinstance(named, dict):
        raise AppError(f"{app}: its answer named no file", 502)
    if instance is not None and instance.app != app:
        raise AppError(f"{instance.id}: not an instance of {app}", 403)
    try:
        return _rules.served_file(m, named, (host.data_folder(app), instance.folder if instance else None, m.folder))
    except GalaxiaError as exc:
        raise AppError(str(exc), STATUS.get(exc.kind, 400)) from None
