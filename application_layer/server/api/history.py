"""The History panel: a gatherer's events (outline, one event, search), and what the Gatherer's model makes of them
(extracts: a summary, memory or skill), saved where a harness reads it."""

from typing import List, Optional, Union

from fastapi import APIRouter, Query
from starlette.responses import Response

from .. import agent_pane
from .. import extracts as kept_extracts
from ..models import Event, Extract, Failed, Outline, Search
from .common import Agents, Body, Errors, Whole, answer

router = APIRouter(route_class=Errors)


@router.get("/api/outline", response_model=Union[Outline, Failed])
def outline(agents: Agents, gatherer: str, channel: Optional[str] = None, after: Whole = 0) -> Response:
    """history.outline(G, C, A): the events after row A (the channel's only, with one), light, and the tasks."""
    return answer(agents.outline(gatherer, agent=channel, after=after))


@router.get("/api/event", response_model=Union[Event, Failed])
def event(agents: Agents, gatherer: str, row_id: Whole) -> Response:
    """history.event(G, R): one event, as the transcript shows it."""
    return answer(agents.event_parts(row_id, group=gatherer))


@router.get("/api/search", response_model=Union[Search, Failed])
def search(agents: Agents, gatherer: str, channel: Optional[str] = None, q: str = "") -> Response:
    """history.search(G, C, Q): the events whose words hold Q (the channel's only, with one)."""
    return answer(agents.search(gatherer, q, agent=channel))


# The records' routes -- /api/extracts, /api/history/record (GET, POST), /api/history/extract, /api/history/delete and
# /api/history/save -- are REMOVED AT THE SWITCH (step 4c): Chat's backend (apps/chat/backend) keeps the records now,
# its panel's GET/POST records, GET/DELETE records/<id> (extracts.py's module doc).
@router.get("/api/extracts", response_model=List[Extract])
def extracts(gatherer: str) -> Response:
    """history.extracts(G): what the model made of the history, newest first."""
    return answer(kept_extracts.extracts(gatherer))


@router.get("/api/history/record")
def record(rid: str = Query(alias="id")) -> Response:
    """history.record(I): one record as kept, or null (the History view's host: `get`)."""
    return answer(kept_extracts.record(rid))


@router.post("/api/history/record")
def put_record(body: Body) -> Response:
    """{record}: a record written as the History view made or finished it -> it, as kept (its host: `save`)."""
    return answer(kept_extracts.put(body.get("record")))


@router.post("/api/history/export")
def export(agents: Agents, body: Body) -> Response:
    """{gatherer, rows, format}: those events as a file -> {name, text} (agent_pane.py's `export`)."""
    return answer(agent_pane.export(agents, str(body.get("gatherer") or ""), body.get("rows"),
                                       str(body.get("format") or "md")))


@router.post("/api/history/extract", response_model=Extract)
def extract(agents: Agents, body: Body) -> Response:
    """{gatherer, rows, kind, ask?}: the Gatherer's model asked for a summary, memory or skill of them, in the
    background -> its record."""
    return answer(kept_extracts.start(agents, str(body.get("gatherer") or ""), str(body.get("kind") or ""),
                                      body.get("rows"), str(body.get("ask") or "")))


@router.post("/api/history/delete")
def delete(agents: Agents, body: Body) -> Response:
    """{id}: a record removed, its job stopped -> {id}."""
    return answer(kept_extracts.delete(agents, str(body.get("id") or "")))


@router.post("/api/history/build")
def build(agents: Agents, body: Body) -> Response:
    """{gatherer, channel}: ag asked to build the actor's history (history.build)."""
    return answer(agents.build(str(body.get("channel") or ""), group=str(body.get("gatherer") or "")))


@router.post("/api/history/save")
def save(agents: Agents, body: Body) -> Response:
    """{id, target, dir?, version?, harness?}: where the harness reads it -- the plan, without `version`; with the
    plan's, the files written -> {saved, where} (the agent layer's: AgentAPI's save_for_harness)."""
    return answer(kept_extracts.save(agents, str(body.get("id") or ""), str(body.get("target") or ""),
                                     str(body.get("dir") or ""), str(body.get("version") or ""),
                                     str(body.get("harness") or "") or None))
