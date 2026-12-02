"""The context side (DESIGN.md, "Step 22"): the context service, one per home -- its declaration (service.py: a pool
of workers behind a front, through core/services), its operations (ops.py: galaxia/agents/protocols/context.json's),
its policies' jobs (jobs.py), its read log read back (history.py), its change feed (feed.py), and its clients of
before step 22.2 answered for one release (legacy.py; server.py and worker/, forwarders) -- the context manager, its
policies, its store, and the home's settings, read in one place (settings/). What the harnesses' hooks and plugins call
it with is calls/ (reach.py, reach.ts: its generated clients)."""
