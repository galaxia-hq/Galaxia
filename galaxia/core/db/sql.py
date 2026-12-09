"""What the database service and its clients both read of a statement and its values (step 38; server.py,
client.py): a statement's first word, the savepoint it names; a value as JSON carries it, both ways. Standard library
only.

    keyword(sql)            its first word, upper case ("" for none), leading spaces and comments passed over
    savepoint_name(sql)     the savepoint a SAVEPOINT or RELEASE names, as SQLite compares them (no quotes, any case)
    value_out(v), value_in(v)   a blob as {"$b": base64}, a float JSON cannot write as {"$f": "inf"|"-inf"|"nan"}
    statements(script)      a script's statements, each whole (a trigger's body, a quoted ";" kept inside its own),
                            in order; none that is only spaces and comments
    DML, READS, ENDS, LEGACY_DML   the kinds of statement the service and the clients tell apart
"""

import base64
import math
import re
import sqlite3
from typing import Any, Dict, List, Optional, cast

#: Statements that write rows: run on their own, each a transaction of its own, its id recorded (server.py)
DML = frozenset(("INSERT", "UPDATE", "DELETE", "REPLACE", "WITH"))
#: The statements before which sqlite3's legacy transaction control begins a transaction (isolation_level not None)
LEGACY_DML = frozenset(("INSERT", "UPDATE", "DELETE", "REPLACE"))
#: Statements that take no turn when run on their own (SQLite's lock still the rule for what they write)
READS = frozenset(("SELECT", "VALUES", "EXPLAIN", "PRAGMA", ""))
#: Statements that end a transaction by committing it
ENDS = frozenset(("COMMIT", "END"))

_LEAD = re.compile(r"(?:\s+|--[^\n]*(?:\n|$)|/\*.*?(?:\*/|$))*", re.S)
_WORD = re.compile(r"[A-Za-z]+")
_NAMED = re.compile(r"\s*(?:SAVEPOINT\s+)?(\"[^\"]*\"|`[^`]*`|\[[^\]]*\]|[A-Za-z_][A-Za-z0-9_]*)", re.I)


def keyword(sql: str) -> str:
    lead = _LEAD.match(sql)
    word = _WORD.match(sql, lead.end() if lead else 0)
    return word.group(0).upper() if word else ""


def savepoint_name(sql: str) -> Optional[str]:
    lead = _LEAD.match(sql)
    word = _WORD.match(sql, lead.end() if lead else 0)
    if word is None:
        return None
    named = _NAMED.match(sql, word.end())
    if named is None:
        return None
    name = named.group(1)
    if name[:1] in "\"`[":
        name = name[1:-1]
    return name.lower()


def value_out(v: Any) -> Any:
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"$b": base64.b64encode(bytes(cast(Any, v))).decode("ascii")}
    if isinstance(v, float) and not math.isfinite(v):
        return {"$f": "nan" if math.isnan(v) else ("inf" if v > 0 else "-inf")}
    return v


def value_in(v: Any) -> Any:
    if isinstance(v, dict):
        d = cast(Dict[str, Any], v)
        if len(d) == 1 and isinstance(d.get("$b"), str):
            return base64.b64decode(cast(str, d["$b"]))
        if len(d) == 1 and isinstance(d.get("$f"), str):
            return float(cast(str, d["$f"]))
    return cast(Any, v)


def statements(script: str) -> List[str]:
    """`script`'s statements, each whole, in order: cut at each ";" that ends one as SQLite reads it
    (sqlite3.complete_statement -- a trigger's BEGIN ... END, a ";" in quotes or a comment, kept inside), those that
    are only spaces and comments left out. What the service runs one by one for a script, in the session's own
    transaction (step 38.3: never committing one that is open, as Python's executescript would)."""
    out: List[str] = []
    buf = ""
    for part in script.split(";"):
        buf += part + ";"
        if sqlite3.complete_statement(buf):
            if keyword(buf):
                out.append(buf)
            buf = ""
    if buf.strip() and keyword(buf):
        out.append(buf)
    return out
