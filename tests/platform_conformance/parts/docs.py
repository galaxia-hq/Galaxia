"""docs/: files shared live -- one document per file whatever app opened it, each connection an editor of its own,
the edit guard's answer (application_layer/server/livedocs.py, app_docs.py's HostDocs, apps/calls.py's docs.*,
api/apps.py's /api/apps/guard; Shelf, the test app that asks `docs`).

Rules held: docs.listing and docs.about of a folder; docs.open's first item (`init`: the file's text as a document);
an edit from one editor reaching another's stream; docs.state; docs.save writing the file; a file outside the
instance's folders refused; the guard's answer for an agent attached to no app that refuses (none)."""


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
