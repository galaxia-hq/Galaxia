"""The latest live reply per agent, separate from the durable event and home change feeds."""

from collections import OrderedDict
import threading
import time
from typing import Iterator, Optional

from galaxia.utils import rpc

KEPT = 128
ACTIVE_SECONDS = 1800
SAVED_SECONDS = 10


class LiveReplies:
    def __init__(self):
        self.changed = threading.Condition()
        self.latest: OrderedDict[tuple[str, str], tuple[float, str, Optional[dict], float]] = OrderedDict()
        self.closed = False

    def update(self, group: str, channel: str, props: dict) -> None:
        call, began, preview = props.get("call"), props.get("began"), props.get("preview")
        if not isinstance(call, str) or not isinstance(began, (int, float)):
            return
        if preview is not None and not (isinstance(preview, dict) and isinstance(preview.get("part"), str)
                                        and isinstance(preview.get("text"), str)):
            return
        key = group, channel
        with self.changed:
            old = self.latest.get(key)
            if old is not None and (began < old[0] or (preview is None and call != old[1])):
                return
            if old is None and preview is None:
                return
            ttl = ACTIVE_SECONDS if preview and "saved" not in preview else SAVED_SECONDS
            self.latest[key] = (began, call, preview, time.monotonic() + ttl)
            self.latest.move_to_end(key)
            while len(self.latest) > KEPT:
                self.latest.popitem(last=False)
            self.changed.notify_all()

    def follow(self, group: str, channel: str) -> Iterator[dict]:
        request = rpc.current()
        previous: object = object()
        key = group, channel
        while request is None or not request.stopped():
            with self.changed:
                if self.closed:
                    return
                entry = self.latest.get(key)
                if entry is not None and entry[3] <= time.monotonic():
                    del self.latest[key]
                    entry = None
                preview = entry[2] if entry is not None else None
                if preview is previous:
                    self.changed.wait(timeout=1)
                    continue
                previous = preview
            yield {"live_reply": preview}

    def reset(self) -> None:
        with self.changed:
            self.latest.clear()
            self.changed.notify_all()

    def close(self) -> None:
        with self.changed:
            self.closed = True
            self.changed.notify_all()
