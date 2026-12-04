"""What the app keeps, in its data folder (sandboxes.json): what it made, and nothing else -- so it removes only that.

    {"machines": {name: {kind, reach, transport, home, made_home, hostname, home_dir, python, added,
                         container?: {name, host, transport, image},
                         copied?: {from, to, how, files, bytes}}},
     "windows": {instance id: {group, machine, folder, opened}}}

  machines   each machine it added to Galaxia: how it reaches it (`transport` too, so a container is still removed after
             its host is gone), its Galaxia folder there and whether adding it made it (`made_home`: removing takes it
             away only then), what its Python said, the container it started for it, the folder it copied in
  windows    each executor window it opened (an instance of the executor app, on a machine, in a task): closed when its
             machine is removed

Read and written whole under a lock, written atomically."""
import json
import os
import threading
from typing import Any, Dict

FILE = "sandboxes.json"


class Kept:
    def __init__(self, folder: str):
        self.path = os.path.join(folder, FILE)
        self.lock = threading.RLock()

    def read(self) -> Dict[str, Any]:
        with self.lock:
            try:
                with open(self.path, encoding="utf-8") as fh:
                    got = json.load(fh)
            except (OSError, ValueError):
                got = {}
            got = got if isinstance(got, dict) else {}
            return {"machines": dict(got.get("machines") or {}), "windows": dict(got.get("windows") or {})}

    def write(self, data: Dict[str, Any]) -> None:
        with self.lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = f"{self.path}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=1, sort_keys=True)
            os.replace(tmp, self.path)

    def change(self, fn) -> Dict[str, Any]:
        """`fn(data)` changes what is kept, in place; written after -> the data."""
        with self.lock:
            data = self.read()
            fn(data)
            self.write(data)
            return data
