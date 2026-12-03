"""What an app's own tests use, in its own repository, against an installed Galaxia (README.md says how):

    home        HomeBase: a test with a home of its own (group "g", a Codex actor c1 and a Claude Code one c2), removed
                after; build(), the same home anywhere
    platform   Platform: Galaxia's server on that home, run by the home's supervisor as `galaxia start` runs it, the
                app folders given installed and no other, reached over HTTP and its sockets alone -- its routes, its
                apps' origins, its control routes (/_test/...) for what no route gives: a black box, so any server
                passes or fails the same tests
    apps        installed(folders): GALAXIA_APPS_PATH for them; write_app; until; insert_here (what the host writes through
                `ag home insert`, run in the test's process: for Galaxia's own tests of its Python server in-process)
    panel       Panel: a panel's own connection to the platform, by hand -- the calls its panel makes, as its panel
                (each an editor of the shared files of its own)
    system      System: the page's own connection, for the platform's system tier -- what no route answers (an
                agent's pane, the home arranged, an app started with its agent); `python -m
                application_layer.testing.system --port N <call> [JSON]` from another language
    serve       `python -m application_layer.testing.serve --app <folder> --port N`: the browser tests' home, served
                for Playwright (the server a process of its own, as Platform starts it)
    e2e_path    `python -m application_layer.testing.e2e_path`: where Galaxia's Playwright helpers are (e2e/)

The library an app is written with has its own test double, for unit tests that need no platform: galaxia_app.testing's
FakeGalaxia, and the conformance check (`python -m galaxia_app.conformance`)."""

from .apps import insert_here, installed, until, write_app  # noqa: F401
from .platform import Platform, Schedules, Stream  # noqa: F401
from .home import AT, NOW, HomeBase, build  # noqa: F401
from .panel import Panel  # noqa: F401
from .system import System  # noqa: F401

__all__ = ["HomeBase", "build", "Platform", "Schedules", "Stream", "Panel", "System", "installed", "write_app", "insert_here", "until", "AT", "NOW"]
