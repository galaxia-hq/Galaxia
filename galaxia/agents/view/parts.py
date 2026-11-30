"""One event read into plain parts (the view, DESIGN.md "Step 19b"): a text, a tool call and its kind, a result -- through
its harness's class (data.py's `parts`), the only place a harness's format is read for anyone outside the agent layer.

    event_parts(group, row)   {row_id, type, parts}: the event as a transcript shows it, each text clipped (a tool call
                              opened in a list: its input whole where its stored text is cut); {"error"} for none
"""

from typing import Any, Dict

from galaxia.agents.log import data
from galaxia.agents.store import db as store


def event_parts(group: str, row: int) -> Dict[str, Any]:
    conn = store.gatherer(group)
    if conn is None:
        return {"error": f"no database for gatherer {group!r}"}
    try:
        r = conn.execute("SELECT e.row_id, t.name AS type, e.text, e.payload_json FROM events e "
                         "LEFT JOIN event_types t ON t.event_type_id = e.event_type_id WHERE e.row_id = ?",
                         (row,)).fetchone()
        if r is None:
            return {"error": f"no event {row}"}
        return {"row_id": r["row_id"], "type": r["type"],
                "parts": data.parts(r["type"] or "?", r["payload_json"], r["text"])}
    finally:
        conn.close()
