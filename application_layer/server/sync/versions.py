"""A read of the home as the streams send it: whole to a stream's page first, then as the changes from the read it sent
before (patch.py), each made once for every stream that sent that one."""

import itertools
import json
import threading
from collections import OrderedDict
from typing import List

from .patch import diff

_serials = itertools.count(1)


class Version:
    """One read of the home: the hub's version it was read at (`v`, which the page is told), the home as JSON has it
    (`home`: what the page gets, never changed), and the changes to it from each read a stream sent before it (`since`).
    Two reads can have the same `v` -- the time alone changes a home, read again with nothing rung -- so a read is known
    by itself, not by its `v`."""

    KEPT = 8                    # the reads it keeps its changes from: the streams open are at a few at most

    def __init__(self, v: int, home: dict):
        self.v = v
        self.home = json.loads(json.dumps(home))
        self._serial = next(_serials)
        self._since: "OrderedDict[int, List[dict]]" = OrderedDict()
        self._lock = threading.Lock()

    def since(self, base: "Version") -> List[dict]:
        """The changes that make `base`'s home this one's (patch.py's `diff`): made by the first stream that asks, the
        others at that base given the same."""
        with self._lock:
            got = self._since.get(base._serial)
            if got is None:
                got = self._since[base._serial] = diff(base.home, self.home)
                while len(self._since) > self.KEPT:
                    self._since.popitem(last=False)
            else:
                self._since.move_to_end(base._serial)
            return got
