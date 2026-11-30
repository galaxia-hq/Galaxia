"""`files_changed`: which of the files a conversation names changed on disk since its last call -- notices
(`environment_update`) the policy shows where the conversation refers to the file. ag's file poller's rules, unchanged
(galaxia/utils/files/mentions.py), and its events, the same ones: what it found and what this finds of one change is
one event. Told before each call only what is new in the conversation (the host's `texts`), it keeps each
conversation's names, in the order first named, and looks again at every one of them each call -- as the poller did,
reading the whole conversation each call -- so a file named before it existed is watched once it does."""

import threading
from collections import OrderedDict
from typing import Dict, List

from galaxia_app.context_source import Call, NeedReset
from galaxia.utils.files import mentions

CONVERSATIONS = 4000        # conversations whose names are kept (the least recently asked let go: told all again)


class Changed:
    def __init__(self):
        self.lock = threading.Lock()
        self.names: "OrderedDict[str, List[str]]" = OrderedDict()      # by mark: the names, in the order first named
        self.known: Dict[str, set] = {}

    def before_call(self, call: Call) -> List[dict]:
        if call.texts is None:
            return []
        with self.lock:
            if call.reset or call.mark not in self.names:
                if not call.reset:
                    raise NeedReset()                    # started again since its last ask: told all of it next
                names, known = [], set()
            else:
                names, known = self.names[call.mark], self.known[call.mark]
            for text in call.texts:
                for n in mentions.names_in(text):
                    if n not in known:
                        known.add(n)
                        names.append(n)
            self.names[call.mark], self.known[call.mark] = names, known
            self.names.move_to_end(call.mark)
            while len(self.names) > CONVERSATIONS:
                gone, _ = self.names.popitem(last=False)
                self.known.pop(gone, None)
            names = list(names)
        return mentions.changes(call.folder, names, call.since)
