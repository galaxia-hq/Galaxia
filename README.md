# Galaxia

Galaxia runs coding agents (Claude Code, Codex, Antigravity, OpenCode, Pi) and the applications around them: the
dashboard, its apps, and the tools agents call. It is built on [ag](https://github.com/ucbepic/actor-gatherer), the
context manager.

It is organized in two layers, described in [DESIGN.md](DESIGN.md):

- **The agent layer** (`agent_layer/`) runs agents, keeps what each one is doing, coordinates them, and reads ag's
  event log. Everything else reaches it through one interface, `agent_layer.api`.
- **The application layer** (`ag_dashboard/`, `app_kit/`, `ag_apps/`, `frontend/`) is the dashboard, its apps and
  the tools agents call.

This repository started as a copy of `actor-gatherer` and is being reorganized stage by stage (DESIGN.md, "Plan").
Until the last stage it still contains ag (`ag/`, `harness_kit/`); after it, ag is a dependency.

## Develop

```
python3 -m venv .venv && .venv/bin/pip install -e ".[dashboard]"
cd frontend && corepack pnpm install && corepack pnpm build && cd ..
```

Tests:

```
cd tests && PYTHONPATH=.. ../.venv/bin/python -m unittest discover -s .   # Python
cd frontend && corepack pnpm typecheck && corepack pnpm lint && corepack pnpm test && corepack pnpm e2e
```

A dashboard on a scratch home, never your own `~/.ag`:

```
.venv/bin/python -m ag_dashboard --home /tmp/scratch-home --port 4700
```
