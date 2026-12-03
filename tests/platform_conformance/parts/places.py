"""places/: where things are -- groups' titles, the list's folders and the folders of groups, tasks, coordinators over
folders, app instances opened, named, attached, detached, closed, and who may use what
(application_layer/server/titles.py, folders/ (calls.py, in_groups.py, of_groups.py, groups.py, manage.py, actors.py,
coordinators.py), tasks.py, task_links.py, home_instances.py, access.py, app_policy.py, coordinator_over.py;
apps/organize.py's calls; api/home.py's and api/sessions.py's routes; `platform_ls`).

Rules held: a folder made, renamed, filed into, moved, deleted -- every group's folders answered; a folder of groups
made and a group filed in it; a refusal answered {error} 400; tasks: items added to a task, renamed, taken out; an
instance opened (one per folder for an app with one), named, attached (its agent put in its task), detached, closed;
`galaxia groups` read and changed by name, each change said; a move's and a merge's plan; `galaxia actors`' folder
operations; `platform_ls` walked as an agent walks it."""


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
    s.page("folders.rename", {"id": shelf, "to": "Archive"})
    s.page("folders.create", {"group": "g", "name": "Notes"})


def scenario_tasks(s):
    """POST /api/tasks: add (a task made of an actor and another), rename, out; tasks.* the same."""
    _, got = s.http("POST", "/api/tasks", {"gatherer": "g", "do": "add", "to": "c1", "items": ["c2"]})
    tid = (got or {}).get("task")
    s.http("POST", "/api/tasks", {"gatherer": "g", "do": "rename", "id": tid, "to": "Trip"})
    s.page("tasks.rename", {"group": "g", "id": tid, "to": ""})
    s.http("POST", "/api/tasks", {"gatherer": "g", "do": "out", "channels": ["c2"]})
    s.http("POST", "/api/tasks", {"gatherer": "g", "do": "nope"}, label="a refusal")


def scenario_titles_and_groups_by_name(s):
    """A group's title (groups.title); `galaxia groups` (/api/groups/manage): list, show, rename, a mistake."""
    s.page("groups.title", {"group": "g", "title": "  Lab   work\n"})
    s.http("POST", "/api/groups/manage", {"op": "list"})
    s.http("POST", "/api/groups/manage", {"op": "show", "group": "g"})
    s.http("POST", "/api/groups/manage", {"op": "rename", "group": "g", "title": "Lab", "dry_run": True})
    s.http("POST", "/api/groups/manage", {"op": "nope"}, label="no such command")


def scenario_groups_moved_and_merged_planned(s):
    """A new group (groups.create); the plans of moving an actor into it and of merging it (move_plan, merge_plan)."""
    made = s.page("groups.create", {"name": "Other"})
    other = ((made.get("value") or {}).get("made") or {}).get("group") or "Other"
    s.page("groups.move_plan", {"group": "g", "to": other, "channels": ["c1"]})
    s.page("groups.merge_plan", {"group": other, "to": "g"})
    s.page("groups.move", {"group": "g", "to": other, "channels": ["c2"]})
    home = s.d.get("/api/home")
    s.saw("where each actor is", sorted((g["name"], a["channel"]) for g in home["gatherers"] for a in g["agents"]))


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
