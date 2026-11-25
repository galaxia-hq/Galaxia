"""Installing apps (DESIGN.md, "The end": the structure): where a home's apps are and which Galaxia ships, an app
staged from a folder, a git URL or Galaxia's index and installed into <home>/galaxia/apps, updated and uninstalled,
each app's own Python environment, and a home's first run. Apart from any host: the server's Apps page and app host,
ag's catalog of pollers and `ag apps` use it alike. Standard library, galaxia_app and home_kit (first_run's home) only.

    finding.py     where apps are: find(home), search_path(home), apps_dir(home), origin(folder, home); the apps
                   Galaxia ships (SHIPPED) and whether an app is one of them (first_party)
    installing.py  an app staged, installed, updated, uninstalled; its data folder; Galaxia's index (index.toml,
                   shipped with the package)
    venvs.py       an app's own Python environment, made as it is installed when it has dependencies
    first_run.py   a home's first run: the index's defaults installed from git in the background (FirstRun)
"""
