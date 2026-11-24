"""What an app may call (galaxia_app's capabilities.py: what each call needs of its manifest), checked by the dashboard
on every call of the `galaxia` object, whichever way it came: its backend's over its connection (calls.py), its panel's
over postMessage. ONE function for both:

    check(host, app, instance, call, args, side="backend")
        app      the app's name (its manifest, the host's)
        instance the instance the call is bound to (app_kit's Instance, the host's own), or None for the app's own calls
                 (instances.list, data.folder): whose attached agents an agent-addressed call is checked against
        call     the definition's name, "agents.send"
        args     its arguments, as the call carries them
        side     "backend" or "panel": a panel's call is the panel's alone (ui.*), a backend's the backend's
    -> None when it may; AppError otherwise -- 403 refused, 404 no such call, 400 not its arguments -- in words the
    app (and its user) can read.
"""

from typing import Any, Dict, Optional

from galaxia_app import capabilities as _rules
from galaxia_app import definition
from galaxia_app.errors import GalaxiaError

from application_layer.app_kit import AppError, Instance

STATUS = {"refused": 403, "not_found": 404, "invalid": 400, "gone": 410}


def check(host: Any, app: str, instance: Optional[Instance], call: str, args: Dict[str, Any],
          side: str = definition.BACKEND) -> None:
    """Whether app `app` may make `call` with `args` from `side`, bound to `instance` (module doc)."""
    m = host.hosted(app).manifest
    if instance is not None and instance.app != app:
        raise AppError(f"{instance.id}: not an instance of {app}", 403)
    attached = host.agents_of(instance) if instance is not None else []
    try:
        _rules.check(m, call, args, attached, side)
    except GalaxiaError as exc:
        raise AppError(str(exc), STATUS.get(exc.kind, 400)) from None
