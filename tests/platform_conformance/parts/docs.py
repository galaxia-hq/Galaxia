"""docs/: files shared live -- one document per file whatever app opened it, each connection an editor of its own,
the edit guard's answer (application_layer/server/livedocs.py, app_docs.py's HostDocs, apps/calls.py's docs.*,
api/apps.py's /api/apps/guard; Shelf, the test app that asks `docs`).

Rules held: docs.listing and docs.about of a folder; docs.open's first item (`init`: the file's text as a document);
an edit from one editor reaching another's stream; docs.state; docs.save writing the file; a file outside the
instance's folders refused; the guard's answer for an agent attached to no app that refuses (none). Added with the
TypeScript platform's docs/ (step 15.7): the file's change on disk merged around a page's edit and sent as the
disk's, a change to the page's own line a conflict (the pages' lines kept; the file's beside them) settled as the
file's, the zone, a save; an actor's change put in live (its lines in at once, marked, written) and proposed (held,
in its own view, accepted and written), the refusals of a put; a page that asks about every change ("ask"), Reject
writing its lines back; what a file is (about), a new file and folder, Go to file's list, a listing's writers and
`since`, branches none and refused; the guard of an attached app that asks `edit_guard` (Scribe), and the guard's and
/api/files/changes' refusals as FastAPI answered them. And a file large enough that the TypeScript platform merges it
in a worker thread: its change on disk, an actor's change and a save the same as on the event loop."""

import os
import time


def _write(path, text):
    with open(path, "w") as fh:
        fh.write(text)


def _read(path):
    with open(path) as fh:
        return fh.read()


def _page(p, stream):
    """A page's copy of the document, from its stream's init (pycrdt: the update format the browser's Yjs shares)."""
    from pycrdt import Doc, Text
    doc = Doc()
    doc.apply_update(p.item(stream, "init")["update"])
    return doc, doc.get("text", type=Text)


def _state(got):
    """A state with its conflicts' ids put aside (each 12 random hexadecimal digits: not always one normalise.py
    knows)."""
    v = got.get("value") if isinstance(got, dict) else None
    if isinstance(v, dict):
        v = {**v, "conflicts": [{**c, "id": "<conflict>"} for c in v.get("conflicts") or []]}
        if isinstance(v.get("state"), dict):
            v["state"] = _state({"value": v["state"]})["value"]
        return {**got, "value": v}
    return got


def _until(s, p, path, root, ok, wait=10.0):
    """docs.state, asked again until `ok` of its answer holds (the platform looks at the file every 0.4 s)."""
    deadline = time.time() + wait
    while True:
        got = p.call("docs.state", {"path": path, "root": root})
        if ok(got.get("value") or {}) or time.time() > deadline:
            return got
        time.sleep(0.05)


def scenario_a_file_shared_live(s):
    """Shelf's two panels: one opens a file, edits it, the other sees it; saved; state; listing."""
    import os
    path = os.path.join(s.work, "a.txt")
    with open(path, "w") as fh:
        fh.write("hello\n")
    inst = s.d.open("shelf", "g", s.work)
    one, two = s.panel("shelf", inst), s.panel("shelf", inst)
    s.panel_call(one, "docs.listing", {"dir": s.work, "root": s.work})
    got = s.panel_call(one, "docs.open", {"path": path, "root": s.work, "client": 1}, label="opened")
    if "stream" in got:
        init = one.item(got["stream"], "init")
        s.saw("its init", sorted(init) if isinstance(init, dict) else init)
    got2 = s.panel_call(two, "docs.open", {"path": path, "root": s.work, "client": 2}, label="opened again")
    if "stream" in got2:
        two.item(got2["stream"], "init")
    s.panel_call(one, "docs.state", {"path": path, "root": s.work})
    s.panel_call(one, "docs.save", {"path": path, "root": s.work})
    with open(path) as fh:
        s.saw("the file", fh.read())
    s.panel_call(one, "docs.open", {"path": "/etc/hosts", "root": s.work, "client": 3}, label="outside its folders")


def scenario_the_edit_guard(s):
    """/api/apps/guard: an agent attached to no app that refuses: nothing said."""
    s.http("POST", "/api/apps/guard?gatherer=g&channel=c1", {"path": s.work + "/a.txt"})
    s.http("POST", "/api/apps/guard?gatherer=g&channel=c1", {}, label="no path")


def scenario_a_change_on_disk_and_a_conflict(s):
    """A page types; the file changes on disk on another line (merged in, sent as the disk's), then on the page's own
    line (a conflict: the pages' lines kept, the file's beside them); settled as the file's; saved."""
    path, root = os.path.join(s.work, "b.txt"), s.work
    _write(path, "one\ntwo\nthree\n")
    inst = s.d.open("shelf", "g", s.work)
    p = s.panel("shelf", inst)
    sid = p.call("docs.open", {"path": path, "root": root, "client": 7})["stream"]
    doc, text = _page(p, sid)
    before = doc.get_state()
    text.insert(len("one\ntwo"), " (typed)")
    s.saw("typed", _state(p.call("docs.edit", {"path": path, "root": root, "update": doc.get_update(before)})))
    _write(path, "ONE\ntwo\nthree\n")                            # another line: merged in
    got = p.item(sid, "update")
    doc.apply_update(got["update"])
    s.saw("the disk's", [got.get("disk"), str(text)])
    time.sleep(0.5)
    _write(path, "ONE\nTWO\nthree\n")                            # the page's own line: a conflict
    got = _until(s, p, path, root, lambda v: v.get("conflicts"))
    s.saw("a conflict", _state(got))
    cid = got["value"]["conflicts"][0]["id"]
    s.saw("settled again", p.call("docs.settle", {"path": path, "root": root, "conflict": "nothing", "take": "mine"}))
    s.saw("a take not one", p.call("docs.settle", {"path": path, "root": root, "conflict": cid, "take": "half"}))
    s.saw("taken as the file's", _state(p.call("docs.settle", {"path": path, "root": root, "conflict": cid,
                                                             "take": "theirs"})))
    s.saw("saved", _state(p.call("docs.save", {"path": path, "root": root})))
    s.saw("the file", _read(path))
    s.saw("the zone cleared", _state(p.call("docs.clear_zone", {"path": path, "root": root})))


def scenario_an_actor_s_change_put_in(s):
    """An actor's change through an app: live (in at once, marked in its hue, written), proposed (held, in its own
    view alone, accepted and written); a put's refusals."""
    path, root = os.path.join(s.work, "c.py"), s.work
    _write(path, "def f():\n    return 1\n\nx = f()\n")
    inst = s.d.open("shelf", "g", s.work)
    p = s.panel("shelf", inst)
    by = {"gatherer": "g", "channel": "c1", "via": "conformance"}
    seen = p.call("docs.view", {"path": path, "root": root})["value"]
    s.saw("viewed, no page", seen)
    s.saw("live", _state(p.call("docs.put", {"path": path, "root": root, "seen": seen,
                                             "wanted": seen.replace("x = f()", "x = f() + 1"), "by": by,
                                             "how": "live"})))
    s.saw("written", _read(path))
    seen = p.call("docs.view", {"path": path, "root": root, "channel": "c1"})["value"]
    got = p.call("docs.put", {"path": path, "root": root, "seen": seen,
                              "wanted": seen.replace("return 1", "return 2"), "by": by, "how": "propose"})
    proposed = got["value"]["proposed"]
    s.saw("proposed", {**_state(got), "value": {**_state(got)["value"], "proposed": len(proposed)}})
    s.saw("its own view", p.call("docs.view", {"path": path, "root": root, "channel": "c1"}))
    s.saw("another's", p.call("docs.view", {"path": path, "root": root, "channel": "c2"}))
    s.saw("not yet written", _read(path))
    s.saw("accepted", _state(p.call("docs.settle", {"path": path, "root": root, "conflict": proposed[0],
                                                    "take": "theirs"})))
    s.saw("written again", _read(path))
    s.saw("how not one", p.call("docs.put", {"path": path, "root": root, "seen": seen, "wanted": seen, "by": by,
                                             "how": "sometimes"}))
    s.saw("by nobody", p.call("docs.put", {"path": path, "root": root, "seen": seen, "wanted": seen, "by": {},
                                           "how": "live"}))
    stale = "def f():\n    return 9\n\nx = f() + 1\n"
    s.saw("from what changed since", p.call("docs.put", {"path": path, "root": root, "seen": stale,
                                                         "wanted": stale.replace("return 9", "return 8"), "by": by,
                                                         "how": "live"}))


def scenario_a_page_that_asks(s):
    """A page holding the file "ask": each change on disk asked about, not merged in; Reject (mine) writes the page's
    lines back over the file's; a hold not one refused."""
    path, root = os.path.join(s.work, "d.txt"), s.work
    _write(path, "alpha\nbeta\n")
    inst = s.d.open("shelf", "g", s.work)
    p = s.panel("shelf", inst)
    sid = p.call("docs.open", {"path": path, "root": root, "client": 9, "hold": "ask"})["stream"]
    _page(p, sid)
    s.saw("held so", _state(p.call("docs.hold", {"path": path, "root": root, "how": "ask"})))
    s.saw("a hold not one", p.call("docs.hold", {"path": path, "root": root, "how": "sometimes"}))
    _write(path, "alpha\nBETA\n")
    got = _until(s, p, path, root, lambda v: v.get("conflicts"))
    s.saw("asked", _state(got))
    cid = got["value"]["conflicts"][0]["id"]
    s.saw("rejected", _state(p.call("docs.settle", {"path": path, "root": root, "conflict": cid, "take": "mine"})))
    s.saw("written back", _read(path))


def scenario_the_folders(s):
    """What a file is; a new file and folder, and one where one is; Go to file's list; a listing with its writers and a
    window; branches none, approve refused; a file not open; writers of the folders; what an actor changed of a file
    (Chat's backend's)."""
    root = s.work
    os.makedirs(os.path.join(root, "pics"), exist_ok=True)
    with open(os.path.join(root, "pics", "p.png"), "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + bytes(range(40)))
    _write(os.path.join(root, "e.md"), "# e\n")
    inst = s.d.open("shelf", "g", s.work)
    p = s.panel("shelf", inst)
    s.saw("about text", p.call("docs.about", {"path": os.path.join(root, "e.md"), "root": root}))
    s.saw("about a picture", p.call("docs.about", {"path": os.path.join(root, "pics", "p.png"), "root": root}))
    s.saw("about nothing", p.call("docs.about", {"path": os.path.join(root, "none.md"), "root": root}))
    s.saw("a new file", p.call("docs.create", {"path": os.path.join(root, "new", "n.txt"), "root": root}))
    s.saw("a new folder", p.call("docs.create", {"path": os.path.join(root, "made"), "root": root, "folder": True}))
    s.saw("where one is", p.call("docs.create", {"path": os.path.join(root, "e.md"), "root": root}))
    s.saw("no name", p.call("docs.create", {"path": root + "/..", "root": root}))
    s.saw("Go to file", p.call("docs.files", {"dir": root, "root": root}))
    s.saw("Go to file of a file", p.call("docs.files", {"dir": os.path.join(root, "e.md"), "root": root}))
    s.saw("a listing in a window", p.call("docs.listing", {"dir": root, "root": root, "since": time.time() - 60}))
    s.saw("a listing of a file", p.call("docs.listing", {"dir": os.path.join(root, "e.md"), "root": root}))
    s.saw("branches", p.call("docs.branches", {"root": root}))
    s.saw("approved", p.call("docs.approve", {"session": "x", "on": True}))
    s.saw("not open", p.call("docs.state", {"path": os.path.join(root, "e.md"), "root": root}))
    s.saw("not open, an edit", p.call("docs.edit", {"path": os.path.join(root, "e.md"), "root": root,
                                                     "update": b"\x00\x00"}))
    s.saw("writers", p.call("docs.writers", {"dirs": [root], "since": 0}))
    s.saw("changes", p.call("docs.changes", {"channel": "c1", "path": os.path.join(root, "e.md"), "since": 0}))


def scenario_the_guard_of_an_attached_app(s):
    """Scribe (`edit_guard`) attached to c1: its .scribe files denied to c1's own edit tools, others let be; the
    guard's and /api/files/changes' refusals as FastAPI answered them."""
    s.d.open("scribe", "g", channel="c1")
    s.http("POST", "/api/apps/guard?gatherer=g&channel=c1", {"path": s.work + "/desk.scribe"}, label="a .scribe")
    s.http("POST", "/api/apps/guard?gatherer=g&channel=c1", {"path": s.work + "/a.txt"}, label="another")
    s.http("POST", "/api/apps/guard?gatherer=g&channel=c2", {"path": s.work + "/desk.scribe"}, label="not attached")
    s.http("POST", "/api/apps/guard?gatherer=g", {"path": s.work + "/a.txt"}, label="no channel")
    s.http("POST", "/api/apps/guard?gatherer=g&channel=c1", b"[1]", label="not an object")
    s.http("GET", "/api/files/changes?gatherer=g&channel=c1", label="changes, no path")
    s.http("GET", "/api/files/changes?gatherer=g&channel=c1&path=/x&since=soon", label="changes, no number")
    s.http("GET", "/api/files/changes?gatherer=g&channel=c1&path=/x&since=0", label="changes")


def _large(lines):
    """A text of `lines` lines, as prose's: most different, every fourth blank and some a fence."""
    return "".join("\n" if i % 4 == 3 else "```\n" if i % 9 == 5 else f"line {i} {'word ' * (i % 23)}\n"
                   for i in range(lines))


def _digest(text):
    import hashlib
    return {"length": len(text), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def scenario_a_large_file(s):
    """A file large enough that the TypeScript platform merges it in a worker thread, not on its event loop (docs/'
    merges.ts): a page types in it; it changes on disk elsewhere (merged around the page's line, sent as the disk's);
    an actor's change put in live (in at once, marked, written); saved -- the same text, state and file as on the
    event loop. (Its texts by their length and digest.)"""
    path, root = os.path.join(s.work, "large.md"), s.work
    _write(path, _large(3000))
    inst = s.d.open("shelf", "g", s.work)
    p = s.panel("shelf", inst)
    sid = p.call("docs.open", {"path": path, "root": root, "client": 11})["stream"]
    doc, text = _page(p, sid)
    before = doc.get_state()
    text.insert(len("line 0 "), "(typed) ")
    s.saw("typed", _state(p.call("docs.edit", {"path": path, "root": root, "update": doc.get_update(before)})))
    _write(path, _read(path).replace("line 2500 ", "line 2500 changed on disk ", 1))
    got = p.item(sid, "update")
    doc.apply_update(got["update"])
    s.saw("the disk's", [got.get("disk"), _digest(str(text))])
    s.saw("its state", _state(p.call("docs.state", {"path": path, "root": root})))
    by = {"gatherer": "g", "channel": "c1", "via": "conformance"}
    seen = p.call("docs.view", {"path": path, "root": root})["value"]
    wanted = seen.replace("line 1000 ", "line 1000 an actor's ", 1)
    put = p.call("docs.put", {"path": path, "root": root, "seen": seen, "wanted": wanted, "by": by, "how": "live"})
    s.saw("put in live", _state(put))
    s.saw("written", _digest(_read(path)))
    s.saw("saved", _state(p.call("docs.save", {"path": path, "root": root})))
    s.saw("the file", _digest(_read(path)))
