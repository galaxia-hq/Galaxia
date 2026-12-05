# Developing Galaxia

This page is for working on Galaxia itself: how the repository is laid out, building it from source, running its
tests, and its CI. To use Galaxia, start with the [README](README.md).

Galaxia runs coding agents (Claude Code, Codex, Antigravity, OpenCode, Pi) and the applications around them: the
platform, its apps, and the tools agents call. It is built on ag, the context manager (`ag/`), and the harnesses'
classes, everything Galaxia knows of each harness and how it is started (`galaxia/agents/execution/harnesses/`).

It is organized in two layers, described in [DESIGN.md](DESIGN.md):

- **The agent layer** (`agent_layer/`) runs agents, keeps what each one is doing, coordinates them, and reads ag's
  event log. Everything else reaches it through one interface, AgentAPI
  (`galaxia/agents/protocols/agent_api.json`, and the agent service's client).
- **The application layer** (`galaxia/platform/`, `galaxia/sdk/`, `galaxia/testing/`, `frontend/`) is the platform,
  its apps' host and the tools agents call. Galaxia comes with no app but its own, first party (apps/: parts of its screen, such as the Launcher, a new
  tab's page): its apps -- Files, Notes, the Browser, the LaTeX editor, DocWriter, Paper news, Slack
  -- are repositories of their own (github.com/galaxia-hq/galaxia-<app>), installed from git by a new home's first run;
  the file editor Files and the LaTeX editor build on is a library of its own too (github.com/galaxia-hq/galaxia-fileedit).

This repository started as a copy of `actor-gatherer` and is being reorganized stage by stage (DESIGN.md, "Plan").
From stage 8 (step 14) to step 15 ag and harness_kit were a dependency, a repository of their own
(github.com/szeighami/ag); since step 16 they are back in, with their history, and since step 17 harness_kit and
ag's harness integrations are galaxia/agents/execution/harnesses/, a folder and a class per harness, until steps 18-21 move the
rest into the agent layer and core (DESIGN.md, "Steps 16-21: one repo, the plan").

## Layout

```
ag/                  ag, the context manager: the `ag` command, the hook server and the store, the policies and
                     pollers, what every harness's integration shares (ag/integrations/tools/)
galaxia/agents/execution/harnesses/  a folder and a class per harness: its facts (its calls, its own text, its tools), its
                     adaptor and hook, its launch -- the one launch path (launching.py) -- and the stub for tests
agent_layer/         the agent layer: runs agents, keeps what each is doing, coordinates them; AgentAPI is the one
                     way in
galaxia/platform/     the platform, in TypeScript (src/), and beside it its build's outputs (dist/, static/: the page,
                     panel_kit/), Galaxia's index of apps (index.toml), which the platform installs from, and:
  protocols/           the contract between Galaxia and its apps, as data (the definition, the manifest's JSON Schema,
                       the capabilities, the contribution points) and its test vectors (protocols/README.md: its
                       specification)
galaxia/sdk/          the Python SDK, installable alone (`pip install galaxia/sdk`): galaxia_app, the library a Python
                     app is written with (sdk/README.md: writing an app), and galaxia_interface, the contract's Python
                     (the wire's codecs, the checks)
galaxia/testing/      what an app's own repository tests itself with (`galaxia.testing`)
application_layer/   the old names, forwarders for a release (to step 15.13): application_layer.testing ->
                     galaxia.testing
apps/                Galaxia's first party apps, shipped with it (apps/README.md): Chat, the Sidebar, the Launcher,
                     Settings, the Monitor, Groups, Notifications, ...
assets/              the README's pictures, and the script that draws its "works with" badge (assets/src/works_with.py)
home_kit/            the agent layer's kit for the home: where Galaxia's home is, ag's in it, the agent layer's database
frontend/            the front end: one pnpm workspace, at the root (pnpm-workspace.yaml; its imports between packages
                     linted: eslint.config.mjs)
  compositor/          the page the platform serves (React, TypeScript, Vite)
  desktop/             the desktop app: the page in a window of its own (Electron)
  packages/ui/         Markdown, highlighting, LaTeX, the avatar stage, icons, live times
  packages/tokens/     the theme as CSS variables, terminal colours too: one source for the page and kit.css
  packages/protocol/   the protocol's core, environment-neutral (it runs in Node as in a browser)
  packages/kit/        the panel kit (galaxia.js, kit.js, kit.css, their types), built into what the server serves at
                       /_galaxia/
tests/               the Python tests (the front end's own are in its packages)
tests/context/            ag's and the harnesses' own tests, a suite of their own: Python, its TypeScript plugins' (ts/),
                     the harnesses' recorded fixtures (fixtures/harnesses/)
```

## Develop

```
python3 -m venv .venv && .venv/bin/pip install -e .   # Galaxia, ag and the harnesses with it
node build.mjs                                         # the workspace installed; the platform and its page built
```

`galaxia` is the platform's command, on Galaxia's home -- `GALAXIA_HOME`, else `~/.galaxia`, or `--home DIR`; ag's home
is its `ag/`, never your own `~/.ag` (the layout: `galaxia/platform/src/shared/home_folder.ts`):

```
galaxia [start] [--port N] [--open]     # the platform: the home's supervisor runs the log service, the agent
                                        # service and the web server (the TypeScript platform, on Node 22.13 or
                                        # newer), returns once it answers
galaxia stop [--all]                    # the web server stopped, its agents left running (--all: everything)
galaxia restart [--log|--agents|--context|--hooks|--web]   # what is named started again, in that order, on the
                                        # code now on disk (the web server by default; the agent service's agents go
                                        # on); the log service started first wherever it does not run
galaxia status                          # the supervisor and what it runs
galaxia apps list | install <folder | git URL | name> | uninstall <name> | update <name>
galaxia actors | tasks | groups ...     # ag's own commands, on this home and its running platform
galaxia home                            # Galaxia's home, and ag's in it
```

`ag`, Galaxia's other console script (ag's, until step 21 leaves `galaxia` alone), runs a harness with the context
manager.

Tests:

```
cd tests && PYTHONPATH=.. ../.venv/bin/python -m unittest discover -s .   # Python
cd tests/context && PYTHONPATH=.. ../.venv/bin/python -m unittest discover -s .   # ag's own (its suite apart)
node --test --experimental-strip-types --no-warnings tests/context/ts/*.test.ts  # ag's TypeScript plugins (Node 22)
corepack pnpm -r typecheck && corepack pnpm lint && corepack pnpm -r test   # the front end's packages, at the root
cd frontend/compositor && corepack pnpm e2e                                  # the page's browser tests
```

The Python suite runs on homes of its own unless GALAXIA_HOME and GALAXIA_HOME name ones in the temporary folder: never your
`~/.galaxia` nor your `~/.ag`, whatever your shell says (tests/_suite_home); ag's, unless GALAXIA_HOME does
(tests/context/_suite_home).

The platform on a scratch home, never your own `~/.galaxia`. The home's supervisor runs it (galaxia/core/supervisor/):
the agent service, which holds its agents' terminals there and starts the context server and the hook servers, and the
web server; it ends with its home (`GALAXIA_AGENT_API=in-process` keeps the agents in the platform's process, no
supervisor):

```
.venv/bin/galaxia --home /tmp/scratch-home start --port 4700
.venv/bin/galaxia --home /tmp/scratch-home stop --all
```

## CI

`.github/workflows/tests.yml` runs every check above on each pull request, ag's own suite as a job of its own, on Linux
and macOS. Each app repository's CI checks Galaxia out with a read-only deploy key of this repository's (its secret
`GALAXIA_DEPLOY_KEY`) and installs it, ag and the harnesses with it.
