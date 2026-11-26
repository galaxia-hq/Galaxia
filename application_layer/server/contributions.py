"""What the apps add to the shared screen without a panel -- their contributions (protocol 1.4; the interface's README,
"Contributions"): each app's [[commands]], [[menus]], [[badges]] and [[status]], as its manifest declares them, with
the values it sets -- a badge's on an actor (badges.set), a status item's text (status.set) -- kept here, in memory, by
the host (app_host.py's `contributions`), for whoever draws a contribution point to read (the system tier's
contributions.watch: the compositor, the Sidebar and Chat once they are apps).

    Contributions(host)
        set_badge(app, instance, badge, channel, value, tip)    a badge on an actor: "" takes it off
        set_status(app, item, text, tip)                       a status item's text: "" hides it
        closed(instance_id)                                    an instance closed: its badges taken off
        now() -> {commands, menus, badges, status}             what every app found contributes, as it is now
        watch(cancelled) -> each `now()` as it changes         (the first at once)

A value is kept until set again, or -- a badge -- its instance closes; an app no longer found contributes nothing, its
values let go of. Nothing is written: an app sets them again as its backend starts (a restarted dashboard starts it
anew)."""

import json
import threading
from typing import Any, Callable, Dict, Iterator, List, Tuple

WATCH_EVERY = 1.0               # seconds between looks at the apps found, for a change of theirs (install, update)


class Contributions:
    """The apps' contributions and the values they set (module doc)."""

    def __init__(self, host: Any):
        self.host = host
        self.changed = threading.Condition()
        self.version = 0
        self.badges: Dict[Tuple[str, str, str, str], dict] = {}     # (app, badge, group, channel) -> {value, tip,
        #                                                             instance}
        self.status: Dict[Tuple[str, str], dict] = {}              # (app, item) -> {text, tip}

    def _rung(self) -> None:
        self.version += 1
        self.changed.notify_all()

    def set_badge(self, app: str, instance: Any, badge: str, channel: str, value: str, tip: str = "") -> None:
        key = (app, badge, instance.gatherer, channel)
        with self.changed:
            if value:
                now = {"value": value, "tip": tip, "instance": instance.id}
                if self.badges.get(key) == now:
                    return
                self.badges[key] = now
            elif self.badges.pop(key, None) is None:
                return
            self._rung()

    def set_status(self, app: str, item: str, text: str, tip: str = "") -> None:
        key = (app, item)
        with self.changed:
            if text:
                now = {"text": text, "tip": tip}
                if self.status.get(key) == now:
                    return
                self.status[key] = now
            elif self.status.pop(key, None) is None:
                return
            self._rung()

    def closed(self, instance_id: str) -> None:
        with self.changed:
            gone = [k for k, v in self.badges.items() if v.get("instance") == instance_id]
            for k in gone:
                del self.badges[k]
            if gone:
                self._rung()

    def now(self) -> dict:
        """What every app found contributes, by app (in name order), its values as they are now."""
        with self.host.lock:
            found = sorted(self.host.apps.items())
        with self.changed:
            badges, status = dict(self.badges), dict(self.status)
        out: Dict[str, List[dict]] = {"commands": [], "menus": [], "badges": [], "status": []}
        for name, hosted in found:
            m = hosted.manifest
            out["commands"] += [{"app": name, "label": m.label, **c.to_dict()} for c in m.commands]
            out["menus"] += [{"app": name, **x.to_dict()} for x in m.menus]
            declared = {b.name: b for b in m.badges}
            for (app, badge, group, channel), v in sorted(badges.items()):
                if app == name and badge in declared:
                    b = declared[badge]
                    out["badges"].append({"app": name, "label": m.label, "badge": badge, "title": b.title,
                                          "icon": b.icon, "group": group, "channel": channel, "value": v["value"],
                                          "tip": v["tip"]})
            for x in m.status:
                v = status.get((name, x.name))
                if v is not None:
                    out["status"].append({"app": name, "label": m.label, "item": x.name, "title": x.title,
                                          "icon": x.icon, "command": x.command, "text": v["text"], "tip": v["tip"]})
        return out

    def watch(self, cancelled: Callable[[], bool]) -> Iterator[dict]:
        """`now()`, then again each time it changes -- a value set, an app installed, updated or uninstalled -- until
        `cancelled()`."""
        last = None
        while not cancelled():
            got = self.now()
            said = json.dumps(got, sort_keys=True)
            if said != last:
                last = said
                yield got
            with self.changed:
                seen = self.version
                self.changed.wait_for(lambda: self.version != seen, WATCH_EVERY)

    def wake(self) -> None:
        """Every watcher told to look again (the apps found changed)."""
        with self.changed:
            self._rung()
