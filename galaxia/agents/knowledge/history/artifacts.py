"""Artifacts: what an agent made for the user to look at -- a page it published, a visualization it drew in its reply --
found in its messages, whatever its harness, so that a reader of the events (Chat's backend) shows them without
reading a tool's answer or a reply's markdown. events.py's `_read` puts each part's on it, as `artifacts`.

An artifact, whatever found it:

    kind      what it is, which picks how a reader shows it: "page" (a page published with claude.ai's artifacts), "doc"
              (a Claude Doc), "html" (a ```html page drawn live in the agent's reply)
    key       its identity: an artifact found again with the same key is the same one -- a later version of it, or it
              deleted
    title     its name to show it by ("" where its source names none)
    action    "made", "changed" or "deleted"
    version   its version, where its source names one; else None
    show      what showing it needs: a page's or a doc's {url} (None for one deleted that its answer names no link of);
              an html block's {index}, its place among the live blocks of its text

Each source of artifacts is a finder -- FINDERS: one function a source, (part, its call) -> [artifact] -- given each part
of a message: an agent's reply text (`role` "assistant"), a call's result with the call it answers ({name, input}, as
events.py's _Calls keeps it; None where none is kept). A finder of a new source is one more function in FINDERS; a
reader shows each kind its own way, one it has no way for by its title.

    found(part, call)   every finder's artifacts in one part, in the finders' order

The sources read now:

    published   claude.ai's artifacts, as their answers say them: the artifacts MCP server's tools (publish_files,
                publish_version, edit_version, create_from_type, delete_artifact: its answer's JSON, {slug, url, title,
                version}), the built-in tool before it ("Published <file> at <url> (Version 2, version id ...)",
                "Updated the Artifact at <url> ... with <file>", one made from a type "Created a new Artifact at <url>
                (version ...)", "Artifact deleted: <url>"), and a Claude Doc made (the docs server's answer with the
                doc it `created` and its `frame` {slug, url}) -- read by the answer's form, whichever harness or MCP
                prefix made the call
    html_pages  a ```html block in an agent's reply drawn live (@galaxia/ui html-blocks.ts's rule: its info string just
                "html", closed by its fence; ```html source stays code), and only one that draws: it has an <svg> or a
                <canvas>, or its script loads a chart library (DRAWS) -- a block of text, a table, styles or a script
                alone (controls, a form) is HTML shown, not a visualization. Its title where it names itself (NAMES).
                The cases both sides hold to: frontend/packages/ui/src/html-artifacts.cases.json.

Standard library only, but for the agent layer's own.
"""

import hashlib
import html
import json
import re
from typing import Any, Callable, Dict, List, Optional, cast

Artifact = Dict[str, Any]
Finder = Callable[[Dict[str, Any], Optional[Dict[str, Any]]], List[Artifact]]

MADE, CHANGED, DELETED = "made", "changed", "deleted"
PAGE, DOC, HTML = "page", "doc", "html"
#: The most of a title kept (characters).
TITLE_CHARS = 120

# ------------------------------------------------------------------ published: claude.ai's artifacts

#: The artifacts MCP server's tools that publish, change or delete one, by their names after any MCP prefix.
PUBLISHES = frozenset({"publish_files", "publish_version", "create_from_type"})
EDITS, DELETES = "edit_version", "delete_artifact"
#: An artifact's link, and the built-in tool's words about one.
URL = r"https://claude\.ai/artifact/[A-Za-z0-9_-]+"
BUILT_IN = re.compile(rf"^(?:Published (?P<file>.+?) at (?P<made>{URL})|Updated the Artifact at (?P<changed>{URL}))"
                      r" \(Version (?P<n>\d+), version id (?P<version>[^)\s]+)\)(?: with (?P<with>\S+))?")
BUILT_IN_TYPED = re.compile(rf"^Created a new Artifact at (?P<url>{URL}) \(version (?P<version>[^)\s]+)\)")
BUILT_IN_DELETED = re.compile(rf"^Artifact deleted: (?P<url>{URL})")


def _tool(name: Any) -> str:
    """A tool's own name, after any MCP server's prefix (mcp__<server>__, <server>., <server>/)."""
    text = str(name or "")
    return re.split(r"__|[./]", text)[-1] if text else ""


def _object(value: Any) -> Optional[Dict[str, Any]]:
    return cast(Dict[str, Any], value) if isinstance(value, dict) else None


def _answer(output: str) -> Any:
    """The JSON value a tool's answer begins with (a note may follow it) -- or, an MCP answer kept whole ({"content":
    [{"type": "text", "text": ...}]}, or its list of blocks), the one its text begins with; None: none."""
    text = (output or "").strip()
    if not text.startswith(("{", "[")):
        return None
    try:
        got, _ = json.JSONDecoder().raw_decode(text)
    except ValueError:
        return None
    whole = _object(got)
    blocks = whole.get("content") if whole is not None and "content" in whole else got
    if isinstance(blocks, list):
        texts = [str(b.get("text") or "") for b in map(_object, cast(List[Any], blocks))
                 if b is not None and b.get("type") == "text"]
        said = "".join(texts)
        return _answer(said) if said else None
    return got


def _input(call: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """A call's arguments as an object ({} for none; a harness's JSON text of them read)."""
    inp = (call or {}).get("input")
    if isinstance(inp, str):
        try:
            inp = json.loads(inp)
        except ValueError:
            return {}
    return _object(inp) or {}


def _title(text: Any) -> str:
    """A title as shown: one line, cut to TITLE_CHARS."""
    one = " ".join(str(text or "").split())
    return one if len(one) <= TITLE_CHARS else one[:TITLE_CHARS - 1].rstrip() + "…"


def _artifact(kind: str, key: str, title: Any, action: str, version: Any, show: Dict[str, Any]) -> Artifact:
    return {"kind": kind, "key": key, "title": _title(title), "action": action,
            "version": str(version) if version not in (None, "") else None, "show": show}


def published(part: Dict[str, Any], call: Optional[Dict[str, Any]]) -> List[Artifact]:
    """The claude.ai artifact a call's result (`part`) says it published, changed or deleted (module doc): [] for any
    other result, or a failed one."""
    if part.get("kind") != "result" or part.get("error"):
        return []
    text = str(part.get("text") or "")
    inp, tool = _input(call), _tool((call or {}).get("name"))
    m = BUILT_IN.match(text)
    if m:
        url = m.group("made") or m.group("changed")
        name = inp.get("title") or (m.group("file") or m.group("with") or "").rstrip("/").rsplit("/", 1)[-1]
        return [_artifact(PAGE, url, name, MADE if m.group("made") else CHANGED, m.group("version"), {"url": url})]
    m = BUILT_IN_TYPED.match(text)
    if m:
        return [_artifact(PAGE, m.group("url"), inp.get("title") or "", MADE, m.group("version"), {"url": m.group("url")})]
    m = BUILT_IN_DELETED.match(text)
    if m:
        return [_artifact(PAGE, m.group("url"), "", DELETED, None, {"url": m.group("url")})]
    got = _object(_answer(text))
    if got is None:
        return []
    frame = _object(got.get("frame"))
    if frame is not None and got.get("created") is not None and re.fullmatch(URL, str(frame.get("url") or "")):
        made = _object(_object(inp.get("container")) and inp["container"].get("create")) or {}
        return [_artifact(DOC, str(frame.get("slug") or frame["url"]), made.get("name") or got.get("title"), MADE,
                          None, {"url": frame["url"]})]
    if tool == DELETES and (inp.get("slug") or got.get("slug")):
        url = got.get("url") if re.fullmatch(URL, str(got.get("url") or "")) else None
        return [_artifact(PAGE, str(inp.get("slug") or got.get("slug")), got.get("title") or "", DELETED, None,
                          {"url": url})]
    url, slug = str(got.get("url") or ""), got.get("slug")
    if (tool in PUBLISHES or tool == EDITS) and slug and re.fullmatch(URL, url):
        action = CHANGED if tool == EDITS or inp.get("slug") else MADE
        return [_artifact(PAGE, str(slug), got.get("title") or inp.get("title") or "", action, got.get("version"),
                          {"url": url})]
    return []


# ------------------------------------------------------------------ html_pages: live pages in a reply

#: A fence opening a code block (up to 3 spaces in, ``` or ~~~), and its info string.
OPENS = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\n]*?)[ \t]*$")
#: What makes a live block a visualization: it draws -- a surface to draw on, or a chart library its script loads. A
#: script alone (controls, a form, text it writes) is a page shown, not one.
DRAWS = re.compile(r"<(?:svg|canvas)\b|<script\b[^>]*\bsrc\s*=\s*[\"']?[^\"'>\s]*"
                   r"(?:d3|plotly|chart|vega|echarts|highcharts|apexcharts|observablehq|three)[^\"'>\s]*", re.I)
#: Where a page names itself, in order: its <title>, its first heading, its drawing's label, its first bold line.
NAMES = (re.compile(r"<title\b[^>]*>(.*?)</title\s*>", re.I | re.S),
         re.compile(r"<h[1-3]\b[^>]*>(.*?)</h[1-3]\s*>", re.I | re.S),
         re.compile(r"<(?:svg|canvas|figure)\b[^>]*\baria-label\s*=\s*\"([^\"]*)\"", re.I),
         re.compile(r"<(?:b|strong)\b[^>]*>(.*?)</(?:b|strong)\s*>", re.I | re.S))
TAG = re.compile(r"<[^>]*>")


def live_blocks(text: str) -> List[str]:
    """The ```html blocks a reply's markdown draws live, each its source, in order: its info string just "html" (any
    case), closed by a fence of its own character at least as long (html-blocks.ts's isLiveHtml, fence.ts's
    fenceClosed); a block left open -- a reply still streaming -- is not one."""
    out: List[str] = []
    lines = (text or "").split("\n")
    i = 0
    while i < len(lines):
        m = OPENS.match(lines[i])
        if not m or (m.group(1)[0] == "`" and "`" in m.group(2)):
            i += 1
            continue
        fence, info = m.group(1), m.group(2)
        close = re.compile(rf"^ {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$")
        end = next((j for j in range(i + 1, len(lines)) if close.match(lines[j])), None)
        if end is None:
            break                                    # open to the end: code, still coming
        if info.lower() == "html":
            out.append("\n".join(lines[i + 1:end]))
        i = end + 1
    return out


def _page_title(source: str) -> str:
    """A page's name, where it names itself (NAMES); "" for none."""
    for found in NAMES:
        m = found.search(source)
        said = html.unescape(TAG.sub(" ", m.group(1))).strip() if m else ""
        if said:
            return said
    return ""


def html_pages(part: Dict[str, Any], call: Optional[Dict[str, Any]]) -> List[Artifact]:
    """The visualizations an agent's reply text (`part`) draws live (module doc): [] for any other part."""
    if part.get("kind") != "text" or part.get("role") != "assistant":
        return []
    out: List[Artifact] = []
    for index, source in enumerate(live_blocks(str(part.get("text") or ""))):
        if DRAWS.search(source):
            key = "html:" + hashlib.sha1(source.encode("utf-8", "replace")).hexdigest()[:16]
            out.append(_artifact(HTML, key, _page_title(source), MADE, None, {"index": index}))
    return out


#: Every source of artifacts, in the order a part's are given.
FINDERS: List[Finder] = [published, html_pages]


def found(part: Dict[str, Any], call: Optional[Dict[str, Any]] = None) -> List[Artifact]:
    """Every finder's artifacts in `part` (a result: with `call`, the call it answers), in FINDERS' order."""
    return [a for finder in FINDERS for a in finder(part, call)]
