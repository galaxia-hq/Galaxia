"""The context side as it moves here (DESIGN.md, "Steps 16-21", 3.4): the context server, one per home (server.py,
step 18), its synchronous client for the agent layer's own asks (client.py), and the home's settings, read in one place
(settings/: config.toml and each group's gatherer.toml, step 20c's phase 6). The context manager itself, its
policies and the hook server are ag's (ag/) until the steps after."""
