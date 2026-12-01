"""The context side's tests: ag's own suite until step 21 (ag_tests/), run with the rest of the suite --
`python -m unittest discover` in tests/. They import their helpers by name, as they did in a folder of their own
(test_core's, cli_home, ...): this folder is put on the path, after tests/ (whose helpers they share)."""

import os
import sys

import _suite_home  # noqa: F401 - the suite's homes, never the user's, when this folder runs alone (`-s context -t .`)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)
