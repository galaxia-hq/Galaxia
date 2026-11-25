"""An app's manifest, as the dashboard reads it: galaxia_app's reader (galaxia_app/manifest.py: app.toml read and
checked, as plain data), and ag's own event types made of it -- an app's events are ag's, its types ag EventTypes with
ag Propertys, and the host's records of it ag EventTypes too.

    event_types(m)      its own event types as ag registers them: each with the host's properties first
    HOST_PROPERTIES     the properties the host puts on every app event, as ag's Propertys
    HOST_TYPES          the host's records of each app (HOST_RECORDS), as ag's EventTypes
    SHIPPED             where Galaxia keeps the apps it ships (application_layer/apps/): first party
    first_party(m)      whether the app is one of them (galaxia_app's capabilities.first_party, given SHIPPED): the
                        only apps that may ask a capability FIRST_PARTY_ONLY names (`chat`)

Everything else is galaxia_app's, the same objects. Standard library, galaxia_app and ag.ag_interface only."""

import os
from typing import Tuple

from ag.ag_interface import EventType, Property
from galaxia_app import capabilities as _rules
from galaxia_app.manifest import *  # noqa: F401,F403 - the manifest itself is galaxia_app's
from galaxia_app.manifest import HOST_PROPERTIES as _HOST_PROPERTIES
from galaxia_app.manifest import HOST_RECORDS, EventDef, Manifest

HOST_PROPERTIES = tuple(Property(name, required=required, identifies=identifies)
                        for name, required, identifies in _HOST_PROPERTIES)
HOST_TYPES = tuple(EventType(name, HOST_PROPERTIES) for name in HOST_RECORDS)
SHIPPED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "apps")


def first_party(m: Manifest) -> bool:
    """Whether app `m` is first party: shipped with Galaxia, read from its folder in SHIPPED (or, for tests, in one
    GALAXIA_FIRST_PARTY_APPS names) -- galaxia_app's capabilities.first_party, which alone decides it."""
    return _rules.first_party(m, (SHIPPED,))


def event_type(e: EventDef) -> EventType:
    """One of an app's [[events]] as ag registers it: the host's properties (HOST_PROPERTIES) before its own. A record:
    no policy groups it, so it never reaches a context."""
    return EventType(e.name, HOST_PROPERTIES + tuple(Property(p.name, required=p.required, identifies=p.identifies)
                                                     for p in e.properties))


def event_types(m: Manifest) -> Tuple[EventType, ...]:
    """Its own event types as ag registers them (`event_type`)."""
    return tuple(event_type(e) for e in m.events)
