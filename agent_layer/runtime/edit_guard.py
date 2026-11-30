"""Where Claude Code agents launched before step 19b run the edit guard from: their --settings name this path, before
every edit, until they are started again. The guard is galaxia/agents/runtime/edit_guard.py now, run here as it is run
there. A path that ran nothing would refuse every edit (Python's exit 2 is a hook's refusal): delete this file once no
agent launched before step 19b runs (step 21's home move at the latest)."""
import os
import runpy

runpy.run_path(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "galaxia", "agents", "runtime", "edit_guard.py"), run_name="__main__")
