"""The context side (DESIGN.md, "Step 22"): the context service, one per home -- its declaration (service.py: a pool
of workers behind a front, through core/services), its operations (ops.py: galaxia/agents/protocols/context.json's),
its jobs (jobs.py: the policies' and the context model's), its read log read back (history.py), its change feed
(feed.py), and its clients of before step 22.2 answered for one release (legacy.py; server.py and worker/,
forwarders) -- the context manager (manager.py) and the making of a group's (building.py: its policy, the context
model and the token counter, models/), the policies' contract (interface/) and the policies (policies/), the store
(store/: the context side's database), the context sources asked (sources/), and the home's settings, read in one place
(settings/). It names no harness and imports nothing of execution: the harnesses' hooks and plugins ask it over its
interface alone, from galaxia/agents/execution/model_calls/ (reach.py, reach.ts: its generated clients; step 22.5a).
home/ forwards to building.py for one release, and hook_server/ to the relay (execution's), for one release too."""
