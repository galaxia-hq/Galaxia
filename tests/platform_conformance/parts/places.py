"""places/: where things are -- groups' titles, the list's folders and the folders of groups, tasks, coordinators over
folders, app instances opened, named, attached, detached, closed, and who may use what
(application_layer/server/titles.py, folders/ (calls.py, in_groups.py, of_groups.py, groups.py, manage.py, actors.py,
coordinators.py), tasks.py, task_links.py, home_instances.py, access.py, app_policy.py, coordinator_over.py;
apps/organize.py's calls; api/home.py's and api/sessions.py's routes; `platform_ls`).

Rules held: a folder made, renamed, filed into, moved, deleted -- every group's folders answered; a folder of groups
made and a group filed in it; a refusal answered {error} 400; tasks: items added to a task, renamed, taken out; an
instance opened (one per folder for an app with one), named, attached (its agent put in its task), detached, closed;
`galaxia groups` read and changed by name, each change said; a move's and a merge's plan; `galaxia actors`' folder
operations; `platform_ls` walked as an agent walks it. A folder closed (its actors closed, those not run here said) and
reopened; a task's actors moved to another group together, the task with them; a folder made a group and merged back,
given a group of its own where it is and made a folder again, an actor on its own and back. (Step 35) A folder's
group setting: set to another group, to on its own, unset; a group's own folder's set and back."""


def scenario_a_group_s_folders(s):
    """POST /api/folders: new, rename, file, move, delete, and refusals."""
    _, got = s.http("POST", "/api/folders", {"gatherer": "g", "do": "new", "name": "  Paper   revisions "})
    paper = (got or {}).get("made")
    _, got = s.http("POST", "/api/folders", {"gatherer": "g", "do": "new", "name": "Figures", "parent": paper})
    figures = (got or {}).get("made")
    s.http("POST", "/api/folders", {"gatherer": "g", "do": "rename", "id": figures, "to": "Plots"})
    s.http("POST", "/api/folders", {"gatherer": "g", "do": "file", "channels": ["c1"], "folder": figures})
    s.http("POST", "/api/folders", {"gatherer": "g", "do": "move", "id": figures, "parent": None})
    s.http("POST", "/api/folders", {"gatherer": "g", "do": "delete", "id": paper})
    s.http("POST", "/api/folders", {"gatherer": "g", "do": "frob"}, label="a refusal")
    s.http("POST", "/api/folders", {"gatherer": "g", "do": "rename", "id": 999, "to": "x"}, label="no such folder")


def scenario_folders_of_groups(s):
    """POST /api/gatherer-folders: new, file a group, rename; the system tier's folders.* the same."""
    _, got = s.http("POST", "/api/gatherer-folders", {"do": "new", "name": "Shelf"})
    shelf = (got or {}).get("made")
    s.http("POST", "/api/gatherer-folders", {"do": "file", "gatherers": ["g"], "folder": shelf})
    s.page("tree.rename", {"node": f"folder:{shelf}", "name": "Archive"})
    s.page("tree.make", {"name": "Notes", "parent": "group:g"})


def scenario_tasks(s):
    """POST /api/tasks: add (a task made of an actor and another), rename, out; tasks.* the same."""
    _, got = s.http("POST", "/api/tasks", {"gatherer": "g", "do": "add", "to": "c1", "items": ["c2"]})
    tid = (got or {}).get("task")
    s.http("POST", "/api/tasks", {"gatherer": "g", "do": "rename", "id": tid, "to": "Trip"})
    s.page("tree.rename", {"node": f"task:{tid}", "name": ""})
    s.http("POST", "/api/tasks", {"gatherer": "g", "do": "out", "channels": ["c2"]})
    s.http("POST", "/api/tasks", {"gatherer": "g", "do": "nope"}, label="a refusal")


def scenario_titles_and_groups_by_name(s):
    """A group's title (tree.rename); `galaxia groups` (/api/groups/manage): list, show, rename, a mistake."""
    s.page("tree.rename", {"node": "group:g", "name": "  Lab   work\n"})
    s.http("POST", "/api/groups/manage", {"op": "list"})
    s.http("POST", "/api/groups/manage", {"op": "show", "group": "g"})
    s.http("POST", "/api/groups/manage", {"op": "rename", "group": "g", "title": "Lab", "dry_run": True})
    s.http("POST", "/api/groups/manage", {"op": "nope"}, label="no such command")


def scenario_groups_moved_and_merged_planned(s):
    """A new group (tree.make); an actor filed in it, its group kept (tree.move, step 35: nothing to ask); the plans of
    putting an actor in it and of merging it (tree.regroup: plan, items and from_group)."""
    made = s.page("tree.make", {"name": "Other", "kind": "group"})
    other = ((made.get("value") or {}).get("made") or "group:Other").split(":", 1)[1]
    s.page("tree.move", {"to": f"group:{other}", "items": ["c1"], "group": "g", "plan": True})
    s.page("tree.regroup", {"to": other, "items": ["c1"], "plan": True})
    s.page("tree.regroup", {"to": "g", "from_group": other, "plan": True})
    s.page("tree.move", {"to": f"group:{other}", "items": ["c2"], "group": "g"})
    home = s.d.get("/api/home")
    s.saw("where each actor is", sorted((g["name"], a["channel"]) for g in home["gatherers"] for a in g["agents"]))


def scenario_a_folder_closed_and_reopened(s):
    """tree.close: every actor in it closed (one the platform runs none of left open, said why), its folders marked
    closed; tree.reopen; no such folder, and a node not a folder, refused."""
    s.page("tree.close", {"node": "folder:2"})
    s.page("tree.reopen", {"node": "folder:2"})
    s.page("tree.close", {"node": "folder:999"}, label="no such folder")
    s.page("tree.close", {"node": "group:g"}, label="not a folder")


def scenario_galaxia_actors_of_an_actor(s):
    """`galaxia actors` of the actor c1 (/api/actors/<op>): a folder made with its path, actors moved into it, saved
    into a folder (made if new), unsaved, a folder renamed, moved to the top, deleted; the folders after; mistakes."""
    s.http("POST", "/api/actors/folder", {"actor": "c1", "do": "new", "name": "Drafts/Week 1"})
    s.http("POST", "/api/actors/move", {"actor": "c1", "refs": ["c1"], "folder": "Drafts"})
    s.http("POST", "/api/actors/save", {"actor": "c1", "ref": "c1", "folder": "Drafts/Week 2"})
    s.http("POST", "/api/actors/unsave", {"actor": "c1", "ref": "c1"})
    s.http("POST", "/api/actors/folder", {"actor": "c1", "do": "rename", "name": "Drafts/Week 1", "to": "Week one"})
    s.http("POST", "/api/actors/folder", {"actor": "c1", "do": "move", "name": "Drafts/Week one", "to": "top"})
    s.http("POST", "/api/actors/folder", {"actor": "c1", "do": "delete", "name": "Week one"})
    s.http("POST", "/api/actors/folders", {"actor": "c1"}, label="the folders after")
    s.http("POST", "/api/actors/folder", {"actor": "c1", "do": "frob", "name": "Drafts"}, label="no such do")
    s.http("POST", "/api/actors/folder", {"actor": "c1", "do": "rename", "name": "Nowhere", "to": "x"},
           label="no such folder")
    s.http("POST", "/api/actors/move", {"actor": "c1", "refs": ["c1"], "folder": "a/b/"}, label="made on the way")


def scenario_a_task_moves_with_its_actors(s):
    """Two actors of one task (tree.task), one put in another group (tree.regroup): its task's other item with it, the
    task the other group's; then back, and out of it again."""
    s.page("tree.regroup", {"to": "Other", "items": ["c1"]})
    s.page("tree.task", {"group": "Other", "items": ["c2", "c1"], "name": "Pair"})
    s.page("tree.regroup", {"to": "g", "items": ["c1"]})
    s.http("POST", "/api/tasks", {"gatherer": "g", "do": "rename", "id": 2, "to": "Pair, moved"})
    s.page("tree.move", {"to": "group:g", "items": ["c2"], "group": "g"})
    s.page("tree.task", {"group": "g", "items": ["c1", "c1"]}, label="no item to add")


def scenario_groups_split_placed_and_merged(s):
    """(Step 35) A folder's group setting with what is in it moved (tree.set_group, `move`); a group placed in another
    group's folder (tree.move) and merged into it (tree.regroup from_group: plan, then made); a group at another's
    top made a folder of it again (`galaxia groups folder ... parent`); an actor on its own (tree.regroup to "self:"),
    and back (`galaxia groups actor`); refusals."""
    made = s.page("tree.make", {"name": "Side", "parent": "group:g"})
    side = (made.get("value") or {}).get("made")
    s.page("tree.move", {"to": side, "items": ["c2"], "group": "g"})
    made = s.page("tree.make", {"name": "Lab side", "kind": "group"})
    lab = ((made.get("value") or {}).get("made") or "group:Lab_side").split(":", 1)[1]
    s.page("tree.set_group", {"node": side, "group": lab, "move": True, "plan": True})
    s.page("tree.move", {"to": side, "nodes": [f"group:{lab}"]})
    s.page("tree.regroup", {"to": "g", "from_group": lab, "plan": True})
    s.page("tree.regroup", {"to": "g", "from_group": lab})
    s.page("tree.make", {"name": "Own", "kind": "group"})
    s.page("tree.move", {"to": "group:g", "nodes": ["group:Own"]})
    s.http("POST", "/api/groups/manage", {"op": "folder", "path": "Lab work/Own", "to": "parent", "dry_run": True})
    s.http("POST", "/api/groups/manage", {"op": "folder", "path": "Lab work/Own", "to": "parent"})
    s.http("POST", "/api/tasks", {"gatherer": "g", "do": "out", "items": ["c1"]})
    s.page("tree.regroup", {"to": "self:", "items": ["c1"]})
    s.http("POST", "/api/groups/manage", {"op": "list"}, label="the groups, one actor on its own")
    s.http("POST", "/api/groups/manage", {"op": "actor", "actor": "c1", "to": "folder"})
    s.page("tree.regroup", {"to": "g", "from_group": "g"}, label="merged into itself")
    s.page("tree.set_group", {"node": "folder:999", "group": "g"}, label="no such folder")


def scenario_an_instance_s_place(s):
    """Notepad opened (one per folder: the same again), named, its agent attached (put in its task), detached,
    closed; Scribe's (access "task") agents."""
    _, a = s.http("POST", "/api/apps/open", {"app": "notepad", "gatherer": "g", "folder": s.work})
    s.http("POST", "/api/apps/open", {"app": "notepad", "gatherer": "g", "folder": s.work}, label="again")
    iid = (a or {}).get("id")
    s.http("POST", "/api/apps/rename", {"gatherer": "g", "instance": iid, "name": "Shopping"})
    s.http("POST", "/api/apps/attach", {"gatherer": "g", "instance": iid, "channel": "c1"})
    s.http("GET", "/api/apps?gatherer=g", label="the group's instances")
    s.http("POST", "/api/apps/detach", {"gatherer": "g", "instance": iid, "channel": "c1"})
    s.http("POST", "/api/apps/close", {"gatherer": "g", "instance": iid})
    s.http("POST", "/api/apps/open", {"app": "nope", "gatherer": "g"}, label="no such app")
    s.http("POST", "/api/apps/attach", {"gatherer": "g", "instance": "0" * 16, "channel": "c1"}, label="no such instance")


def scenario_galaxia_actors_and_platform_ls(s):
    """`galaxia actors` of an actor the platform started (/api/actors/<op>): folders, a folder made and an actor moved
    into it, saved, a mistake; one not started here; `platform_ls` as it walks it."""
    _, made = s.http("POST", "/api/sessions", {"gatherer": "g", "cwd": s.work, "harness": "codex"})
    me = (made or {}).get("session_id")
    s.http("POST", "/api/actors/folders", {"actor": me})
    s.http("POST", "/api/actors/folder", {"actor": me, "do": "new", "path": "Drafts"})
    s.http("POST", "/api/actors/move", {"actor": me, "actors": ["c2"], "folder": "Drafts"})
    s.http("POST", "/api/actors/save", {"actor": me, "actors": ["c2"]})
    s.http("POST", "/api/actors/nope", {"actor": me}, label="no such op")
    s.http("POST", "/api/actors/folders", {"actor": "c1"}, label="not started here")
    for path in ("", "/", "g", "g/Drafts"):
        s.http("POST", "/api/apps/agent/call", {"actor": me, "tool": "platform_ls", "args": {"path": path}},
               label=f"platform_ls {path!r}")


def scenario_a_folder_s_group_setting(s):
    """(Step 35) tree.set_group: a folder of g given another group, then on its own, then unset; g's own folder given
    another group and back to its own (none kept); no such group, folder or node refused, and nothing moved."""
    made = s.page("tree.make", {"name": "Side", "kind": "group"})
    side = ((made.get("value") or {}).get("made") or "group:Side").split(":", 1)[1]
    made = s.page("tree.make", {"name": "Starts", "parent": "group:g"})
    drafts = (made.get("value") or {}).get("made") or "folder:1"
    s.page("tree.set_group", {"node": drafts, "group": side})
    s.page("tree.set_group", {"node": drafts, "group": "self:"})
    s.page("tree.set_group", {"node": drafts})
    s.page("tree.set_group", {"node": "group:g", "group": side})
    s.page("tree.set_group", {"node": "group:g", "group": "g"})
    s.page("tree.set_group", {"node": drafts, "group": "nope"}, label="no such group")
    s.page("tree.set_group", {"node": "folder:999", "group": "g"}, label="no such folder")
    s.page("tree.set_group", {"node": "task:1", "group": "g"}, label="neither a folder nor a group")
    home = s.d.get("/api/home")
    s.saw("how many actors each group has", sorted((g["name"], len(g["agents"])) for g in home["gatherers"]))


def scenario_regrouped_where_it_is(s):
    """(Step 35) tree.regroup: an actor put in another group, kept where it is filed (its plan first); one in no group
    refused. Then a folder's setting with `move`: its plan, and what is under it moved, each where it is."""
    made = s.page("tree.make", {"name": "Elsewhere", "kind": "group"})
    other = ((made.get("value") or {}).get("made") or "group:Elsewhere").split(":", 1)[1]
    made = s.page("tree.make", {"name": "Kept here", "parent": "group:g"})
    kept = (made.get("value") or {}).get("made") or "folder:1"
    s.page("tree.move", {"to": kept, "group": "g", "items": ["c1"]})
    s.page("tree.regroup", {"items": ["c1"], "to": other, "plan": True})
    s.page("tree.regroup", {"items": ["c1"], "to": other})
    home = s.d.get("/api/home")
    s.saw("c1's group, and where it is filed",
          [[g["name"] for g in home["gatherers"] if any(a["channel"] == "c1" for a in g["agents"])],
           (home.get("items") or {}).get("c1") == kept])
    s.page("tree.regroup", {"items": ["nope"], "to": other}, label="in no group")
    s.page("tree.set_group", {"node": kept, "group": "g", "move": True, "plan": True})
    s.page("tree.set_group", {"node": kept, "group": "g", "move": True})
    home = s.d.get("/api/home")
    s.saw("c1's group again, and where it is filed",
          [[g["name"] for g in home["gatherers"] if any(a["channel"] == "c1" for a in g["agents"])],
           (home.get("items") or {}).get("c1") == kept])


def scenario_group_settings_by_name(s):
    """(Step 35) `galaxia groups` (/api/groups/manage): set a folder's group setting by path (said first, --dry-run;
    unset), with `move`; an actor put in another group by name, staying where it is filed; an app window by no id;
    mistakes."""
    made = s.page("tree.make", {"name": "Named", "parent": "group:g"})
    named = (made.get("value") or {}).get("made") or "folder:1"
    s.page("tree.move", {"to": named, "group": "g", "items": ["c2"]})
    s.page("tree.make", {"name": "Lab B", "kind": "group"})
    s.http("POST", "/api/groups/manage", {"op": "group", "path": "g/Named", "group": "Lab B", "dry_run": True})
    s.http("POST", "/api/groups/manage", {"op": "group", "path": "g/Named", "group": "Lab B"})
    s.http("POST", "/api/groups/manage", {"op": "group", "path": "g/Named", "group": ""})
    s.http("POST", "/api/groups/manage", {"op": "group", "path": "g/Named", "group": "alone", "dry_run": True})
    s.http("POST", "/api/groups/manage", {"op": "actor", "actor": "c2", "to": "Lab B", "dry_run": True})
    s.http("POST", "/api/groups/manage", {"op": "actor", "actor": "c2", "to": "Lab B"})
    home = s.d.get("/api/home")
    s.saw("c2's group, and where it is filed",
          [[g["name"] for g in home["gatherers"] if any(a["channel"] == "c2" for a in g["agents"])],
           (home.get("items") or {}).get("c2") == named])
    s.http("POST", "/api/groups/manage", {"op": "actor", "actor": "c2", "to": "Lab B"}, label="there already")
    s.http("POST", "/api/groups/manage", {"op": "app", "app": "zzzz", "to": "Lab B"}, label="no such app window")
    s.http("POST", "/api/groups/manage", {"op": "group", "path": "g/Nowhere", "group": "Lab B"}, label="no folder")
    s.http("POST", "/api/groups/manage", {"op": "actor", "actor": "c2", "to": "nope"}, label="no group")
