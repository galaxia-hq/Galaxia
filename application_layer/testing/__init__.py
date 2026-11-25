"""What an app's own tests use, in its own repository, against an installed Galaxia (README.md says how):

    home        HomeBase: a test with a home of its own (group "g", a Codex actor c1 and a Claude Code one c2), removed
                after; build(), the same home anywhere
    dashboard   Dashboard: Galaxia's server on that home, a process of its own, the app folders given installed and no
                other, reached over HTTP alone -- its routes, its apps' origins, its control routes (/_test/...) for what
                no route gives: a black box, so any server passes or fails the same tests
    apps        installed(folders): AG_APPS_PATH for them; write_app; until; insert_here (what the host writes through
                `ag home insert`, run in the test's process: for Galaxia's own tests of its Python server in-process)
    panel       Panel: a panel's own connection to the dashboard, by hand -- the calls its panel makes, as its panel
                (each an editor of the shared files of its own)
    serve       `python -m application_layer.testing.serve --app <folder> --port N`: the browser tests' home, served
                for Playwright (the server a process of its own, as Dashboard starts it)
    e2e_path    `python -m application_layer.testing.e2e_path`: where Galaxia's Playwright helpers are (e2e/)

The library an app is written with has its own test double, for unit tests that need no dashboard: galaxia_app.testing's
FakeGalaxia, and the conformance check (`python -m galaxia_app.conformance`)."""

from .apps import insert_here, installed, until, write_app  # noqa: F401
from .dashboard import Dashboard, Schedules, Stream  # noqa: F401
from .home import AT, NOW, HomeBase, build  # noqa: F401
from .panel import Panel  # noqa: F401

__all__ = ["HomeBase", "build", "Dashboard", "Schedules", "Stream", "Panel", "installed", "write_app", "insert_here", "until", "AT", "NOW"]
