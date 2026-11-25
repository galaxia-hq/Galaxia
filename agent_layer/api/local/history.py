"""History: events, event, turns, transcript, read, search, files, file_changes, image, build, complete,
save_for_harness (DESIGN.md, "AgentAPI"), done with today's code until stage 3 moves it into the agent layer: the reads
of a group's log (ag_dashboard's data.py, history.py, files.py), its model run over picked events as a job
(history.py's), and what it made saved where a harness reads it (runtime/saves.py).

A read answers what today's function does, its `{"error": ...}` for a group with no log yet included, as the page
reads it. Where the page reads a shape of today's that is not a call's, a transitional call answers it (DESIGN.md,
"Transitional calls"): `read_by_kind`, `agent_history`, `outline`, `event_parts`, `history_text`, `stored_events`, and
`job` and `stop_job` until `changes` carries jobs."""

import contextlib
from typing import Any, Dict, List, Optional, Sequence, Tuple

from agent_layer.log import data, files, history
from agent_layer.runtime import saves

from ..errors import NotFound, Refused
from .parts import AgentParts
from .today import today_errors


@contextlib.contextmanager
def _history_errors():
    """Today's HistoryError (rows not picked, too many for one call, ag not run, ...) as Refused, with its reason; a
    SessionError as `today_errors` makes it."""
    with today_errors():
        try:
            yield
        except history.HistoryError as exc:
            raise Refused(str(exc)) from exc


class HistoryCalls:
    parts: AgentParts

    def detail(self, agent: str, *, group: str) -> Dict[str, Any]:
        """data.agent: its calls and reads, what is pending, its tasks, builds and checks, the group's model calls for
        it (the Server's call log, when it keeps one)."""
        calls = self.parts.calls.get() if self.parts.calls is not None else None
        return data.agent(group, agent, calls)

    def read(self, read_id: int, *, group: str) -> Dict[str, Any]:
        """data.context: every item the read put in the context, in order, each one's text clipped."""
        return data.context(group, read_id)

    def transcript(self, agent: str, *, group: str, after: Optional[int] = None,
                   before: Optional[int] = None) -> Dict[str, Any]:
        """data.transcript: its conversation, after row `after` or before row `before`."""
        return data.transcript(group, agent, after, before)

    def search(self, group: str, query: str, *, agent: Optional[str] = None) -> Dict[str, Any]:
        """history.search: the events (the agent's only, with one) whose words hold the query."""
        return history.search(group, agent, query)

    def files(self, agent: str, *, group: str, turn: Optional[int] = None, cwd: str = "") -> Dict[str, Any]:
        """files.files: its turns, and the files and commands of one (the latest, without `turn`)."""
        return files.files(group, agent, turn, cwd)

    def file_changes(self, agent: str, path: str, since: float, *, group: str, cwd: str = "") -> Dict[str, Any]:
        """files.changes: its calls that changed the file `path` since `since` (seconds)."""
        return files.changes(group, agent, path, since, cwd)

    def image(self, row: int, call_id: str, *, group: str) -> Tuple[str, bytes]:
        """files.image: the image the call's result holds, as stored in event `row`."""
        got = files.image(group, row, call_id)
        if got is None:
            raise NotFound(f"no image of call {call_id} in event {row}")
        return got

    def build(self, agent: str, *, group: str) -> Dict[str, Any]:
        """history.build: ag asked to build the agent's history, once it has enough new; what ag says came of it."""
        with _history_errors():
            return history.build(group, agent)

    def complete(self, group: str, rows: Sequence[Any], instruction: str, *, request: str = "",
                 purpose: str = "complete") -> str:
        """history.complete: the group's model asked, in the background, for what `instruction` says of the events
        `rows`: the job's id (`job` answers what it is given, and once it is over, its answer)."""
        with _history_errors():
            return history.complete(group, rows, instruction, request, purpose)["id"]

    def save_for_harness(self, kind: str, made: Dict[str, Any], target: str, *, directory: str = "",
                         harness: Optional[str] = None, version: str = "") -> Dict[str, Any]:
        """runtime/saves.py's `save`: planned, or written once the plan is the one seen; its refusals Refused."""
        try:
            return saves.save(kind, made, target, directory, harness, version)
        except saves.SaveRefused as exc:
            raise Refused(str(exc)) from exc

    # -- transitional: today's shapes, as the page reads them (DESIGN.md, "Transitional calls") --------------------------

    def read_by_kind(self, read_id: int, *, group: str) -> Dict[str, Any]:
        """data.read: what the read put in the context, by kind -- each group's and each name's tokens and items."""
        return data.read(group, read_id)

    def agent_history(self, agent: str, first_row: int, last_row: Optional[int] = None, *,
                      group: str) -> Dict[str, Any]:
        """data.history: the agent's own events from row `first_row` (to `last_row`), each clipped; to its newest,
        what its model answered that no call has stored yet."""
        return data.history(group, agent, first_row, last_row)

    def outline(self, group: str, *, agent: Optional[str] = None, after: int = 0) -> Dict[str, Any]:
        """history.outline: the group's events after row `after` (the agent's only, with one), light; ag's tasks of
        them, and each agent's latest build."""
        return history.outline(group, agent, after)

    def event_parts(self, row: int, *, group: str) -> Dict[str, Any]:
        """history.event: one event as the transcript shows it, in parts."""
        return history.event(group, row)

    def history_text(self, group: str, rows: Sequence[Any]) -> str:
        """history.render, whole: the events `rows` as one Markdown transcript, by agent, task and turn."""
        with _history_errors():
            return history.render(group, rows, None)[0]

    def stored_events(self, group: str, rows: Sequence[Any]) -> List[Dict[str, Any]]:
        """history.stored: the events `rows` as stored, each payload parsed."""
        with _history_errors():
            return history.stored(group, rows)

    def job(self, job_id: str, *, wait: float = 0) -> Dict[str, Any]:
        """A `complete` job as it is once it is over, or `wait` seconds have passed (0: now): {id, rows, messages,
        turns, channels, dirs, tokens, prompt_tokens, running, model, output, error, finished}. NotFound: no such job,
        or one over long ago."""
        got = history.job(job_id, wait)
        if got is None:
            raise NotFound(f"no job {job_id}")
        return got

    def stop_job(self, job_id: str) -> None:
        """A `complete` job's process stopped, if it runs: its answer says so ("stopped")."""
        history.stop_job(job_id)
