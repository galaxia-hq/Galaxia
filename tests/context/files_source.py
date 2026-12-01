"""The file activity app's context source (apps/file_activity/, step 20: files_changed, which took ag's file poller's
place), run for a test's home as its host runs it: its process on a socket of the home's, its record in the home's run/,
so that a context server of that home (GALAXIA_HOME) asks it before each read with a conversation."""
import json
import os
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class FilesChanged:
    def __init__(self, home: str):
        sys.path[:0] = [p for p in (REPO,) if p not in sys.path]
        from galaxia.core import home as homes
        self.home, self.data = home, tempfile.mkdtemp(prefix="files-changed-")
        self.sock = homes.source_socket(home, "file_activity")
        token = "t3st"
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([REPO, os.path.join(REPO, "application_layer", "sdk")]),
                   GALAXIA_SOURCE_TOKEN=token, GALAXIA_SOURCE_DATA=self.data, GALAXIA_SOURCE_NAME="file_activity")
        env.pop("GALAXIA_APP", None)
        self.log = open(os.path.join(self.data, "log"), "w")
        self.proc = subprocess.Popen([sys.executable, "-P", "-m", "galaxia_app.context_source", "--folder",
                                      os.path.join(REPO, "apps", "file_activity"), "--entry",
                                      "file_activity.source:FileActivity", "--socket", self.sock,
                                      "--name", "file_activity"], env=env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=self.log)
        end = time.time() + 20
        while not os.path.exists(self.sock) and time.time() < end:
            time.sleep(0.02)
        homes.run(home, make=True)
        with open(homes.source_record(home, "file_activity"), "w") as fh:
            json.dump({"name": "file_activity", "socket": self.sock, "token": token, "off": None}, fh)

    def stop(self) -> None:
        import shutil
        self.proc.terminate()
        self.proc.wait(10)
        self.log.close()
        shutil.rmtree(self.data, ignore_errors=True)
