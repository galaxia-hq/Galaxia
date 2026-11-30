"""The app's context source (its manifest's [context_source]): asked before each model call of a group it is on --
`files_changed`'s notices -- and handed the agents' calls, answers and results as they are stored, whose files it
finds on disk and records (`file_touched`) through its host."""

import time

from galaxia_app.context_source import ContextSource, run

from file_activity.activity import Activity
from file_activity.changed import Changed


class FileActivity(ContextSource):
    def started(self) -> None:
        self.changed = Changed()
        self.activity = Activity(self._insert, log=self.galaxia.log, look_back=self._look_back)
        self.galaxia.log("started: following agents' calls, and asked before their calls")

    def before_call(self, call):
        # (its folder is not watched from here: macOS's watcher, starting a folder's stream, holds the process --
        # 50 ms to 1 s -- which would make this answer late; it is watched once its events come, after the answer)
        return self.changed.before_call(call)

    def watched(self, events):
        self.activity.take(events)

    def stopping(self) -> None:
        self.activity.close()

    def _look_back(self, db: str, channel: str, before: int):
        """An agent's answers before a row, newest first, as the host reads the log."""
        return self.galaxia.events.query(db=db, agent=channel, before=before,
                                         types=["reply_part", "reply_end", "model_call"], limit=500).get("events") or []

    def _insert(self, events, group: str, channel: str) -> None:
        for e in events:
            e["properties"] = {**(e.get("properties") or {}), "channel": channel}
        self.galaxia.events.insert(events, group=group)


if __name__ == "__main__":
    run(FileActivity)
