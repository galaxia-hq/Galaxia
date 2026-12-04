"""galaxia_interface: the `galaxia` interface, the contract between Galaxia and its apps -- nothing that runs an app.
What both sides read: the server (application_layer/server/) and the library apps are written with (galaxia_app,
application_layer/sdk/), and, as data, any other implementation (a TypeScript server, the panel kit's generator). The
README beside this package is its specification.

The data (data/, JSON that every language reads; the Python here loads it):

    definition.json         every call and handler of both tiers -- its sides, parameters and their types, what it
                            answers, the capability it needs, whether a stream answers it, its doc, the version it came
                            in -- and the protocol's version, what each minor added
    capabilities.json       what an app may ask in its manifest's [capabilities], each in the words the user is shown,
                            and which only a first party app may ask
    manifest.schema.json    app.toml's format as JSON Schema: its tables and keys, their types, enums and defaults
    contributions.json      (1.4) Galaxia's contribution points: each one's target and the facts a `when` there tests

The test vectors (vectors/): cases any implementation must pass, the Python here among them (tests/test_interface.py)

    capabilities.json       a manifest, a call and its context -> allowed, or refused by which kind of error
    manifest.json           an app.toml -> what it says (its defaults applied), or refused at which key
    wire.json               messages and frames, as they go on the wire and back; links, read and matched
    schedules.json          a schedule and a time -> when it was last due, when next
    contributions.json      a `when` at a point -> whether it holds, or refused; a target -> as given

The Python, standard library only:

    definition      the definition, loaded: CALLS, HANDLERS, SYSTEM, PROTOCOL, ADDED, schema(), system_schema()
    protocol        the connection: JSON lines, raw bytes after them, requests both ways, events, streams
    frames          a stream of {head, data} frames over one HTTP body (Response.stream, the kit's galaxia.stream)
    errors          GalaxiaError and its kinds: Refused (and Busy), NotFound, Gone, Invalid
    events          context_stream, environment_update: what an app tells its agents
    manifest        an app's app.toml, read and checked, as plain data
    capabilities    what an app may call, by its manifest: `check`, which the server and FakeGalaxia both use
    contributions   (1.4) the contribution points; a menu's `when`, read and tested; a command's target, checked
    links           `ag://<app>/<path>` links, an app's [[links]] forms
    schedules       an app's [[schedules]], read, and when each is due
    schema          `python -m galaxia_interface.schema`: the public contract as JSON Schema

    read_data(name)      a file of data/, parsed; DATA its folder
    read_vectors(name)   a file of vectors/, parsed; VECTORS its folder"""

import json as _json
import os as _os
from typing import Any as _Any

__version__ = "0.1.0"
_HERE = _os.path.dirname(_os.path.abspath(__file__))
#: The interface as data: what any implementation reads.
DATA = _os.path.join(_HERE, "data")
#: The cases any implementation must pass.
VECTORS = _os.path.join(_HERE, "vectors")


def read_data(name: str) -> _Any:
    """data/<name> (JSON), parsed."""
    with open(_os.path.join(DATA, name), encoding="utf-8") as fh:
        return _json.load(fh)


def read_vectors(name: str) -> _Any:
    """vectors/<name> (JSON), parsed."""
    with open(_os.path.join(VECTORS, name), encoding="utf-8") as fh:
        return _json.load(fh)
