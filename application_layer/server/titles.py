"""The reader's names for gatherers, kept in the application's own database (<home>/galaxia.db,
store.py), so every platform on this home shows the same. Table `titles`, one row per gatherer named:

    gatherer  its name: ag's, its directory's, the one every actor and command goes by
    title     the reader's name for it, which the page shows in its place
    at        when it was given (ISO, UTC)

Only what the page shows: the gatherer itself, its directory and its actors keep its name."""

from datetime import datetime, timezone
from typing import Dict

from . import store

TITLE_CHARS = 80
SCHEMA = """CREATE TABLE IF NOT EXISTS titles (
    group_name TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    at         TEXT NOT NULL
)"""
store.table("titles", SCHEMA, merged=store.DROP)      # a group merged into another is gone: the other keeps its own name


def stored() -> Dict[str, str]:
    """{gatherer: title}, read-only: {} when nothing is kept yet."""
    with store.reading() as conn:
        if conn is None or not store.has(conn, "titles"):
            return {}
        return {g: t for g, t in conn.execute("SELECT group_name, title FROM titles ORDER BY group_name")}


def give(gatherer: str, title: str) -> Dict[str, str]:
    """`title` (one line, its spaces single; "" takes it back) for `gatherer`: every title, after."""
    if not gatherer:
        raise ValueError("which gatherer?")
    title = " ".join((title or "").split())[:TITLE_CHARS].strip()
    with store.transaction("titles") as conn:
        if title and title != gatherer:
            conn.execute("INSERT INTO titles (group_name, title, at) VALUES (?, ?, ?) "
                         "ON CONFLICT (group_name) DO UPDATE SET title = excluded.title, at = excluded.at",
                         (gatherer, title, datetime.now(timezone.utc).isoformat()))
        else:
            conn.execute("DELETE FROM titles WHERE group_name = ?", (gatherer,))
    return stored()
