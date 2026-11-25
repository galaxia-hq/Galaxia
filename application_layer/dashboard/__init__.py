"""Deprecated: the old name of `application_layer.server`, Galaxia's server, kept only for what still names it -- the
app repositories' CI and READMEs build the page with `python -m application_layer.dashboard.page_build` -- until they
move onto the test harness alone (DESIGN.md's plan, step 2: the app repositories off `d.host`), when this package goes.
Nothing of Galaxia's own imports it.

    page_build    application_layer.server.page_build, run as it is (`python -m application_layer.dashboard.page_build`)
    __main__      `python -m application_layer.dashboard`: the server, as `python -m application_layer.server` runs it
"""
