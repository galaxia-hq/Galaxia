"""The Notes backend as its unit tests drive it: its setup(galaxia) given galaxia_app's FakeGalaxia's object -- an
in-memory Galaxia that serves every call over the protocol itself and checks each against app.toml, as the dashboard
does -- in the shapes the tests read: a tool's answer a ToolResult, a panel's request its Response, what the backend
told the panels in order.

    b = Backend(data_folder)            the backend started, its data folder that one
    inst = b.open("g")                  group g's instance, opened by its `open` handler
    b.call(inst, "add", {...}, caller)  an agent's tool call (caller: galaxia_app's Caller, or a channel) -> ToolResult
    b.request(inst, "POST", "ops", {}, body)   its panel's request -> Response (a file's real path in `file`)
    b.at(inst)                          the object bound to it (galaxia.at(inst)), for the backend's own methods
    b.told                              each message panels.tell sent, in order
    b.notes                             what setup made (galaxia_notes.backend.Notes): its notebooks, pictures, Figma"""
import os

from galaxia_app import Caller, ToolResult
from galaxia_app.testing import FakeGalaxia

from galaxia_notes.backend import Notes, setup

FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # its app.toml: what it may call


class Backend:
    def __init__(self, data: str):
        os.makedirs(data, exist_ok=True)
        made = []
        self.fake = FakeGalaxia(lambda galaxia: made.append(setup(galaxia)), folder=FOLDER, data=data)
        self.notes: Notes = made[0]

    def open(self, gatherer: str = "g"):
        return self.fake.open(gatherer=gatherer)

    def at(self, inst):
        return self.fake.galaxia.at(inst)

    @property
    def told(self) -> list:
        return [m for _, m in self.fake.told]

    def call(self, inst, tool: str, args: dict, caller) -> ToolResult:
        who = caller.to_dict() if isinstance(caller, Caller) else caller
        got = self.fake.tool(inst, tool, args, who)
        return ToolResult(list(got["content"]), bool(got["isError"]))

    def request(self, inst, method: str, path: str, query: dict, body: bytes):
        return self.fake.request(inst, method, path, query, body)

    def close(self) -> None:
        self.fake.close()


__all__ = ["Backend", "FOLDER"]
