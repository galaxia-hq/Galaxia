"""The application layer: the dashboard and what apps are written against (DESIGN.md, "The application layer").

    dashboard     the dashboard's server: its routes, its views of the agents, the sync hub, the apps' host and their
                  tool gateway (`/mcp`), and the page it serves (built from frontend/)
    app_kit       what an app is, apart from the dashboard: the contract an app is written against and plugs into a host
                  by -- its manifest, its backend, its panel's SDK

The apps that come with Galaxia are beside it, in ag_apps/, until they move to repositories of their own. The layer
reaches the agent layer only through agent_layer.api; tests/test_layers.py checks it.
"""
