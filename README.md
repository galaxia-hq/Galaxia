# Galaxia

Galaxia runs coding agents (Claude Code, Codex, Antigravity, OpenCode, Pi) and the applications around them: the
dashboard, its apps, and the tools agents call. It is built on [ag](https://github.com/szeighami/ag), the context
manager, and harness_kit, what is known of each harness: a repository of their own, which Galaxia depends on.

It is organized in two layers, described in [DESIGN.md](DESIGN.md):

- **The agent layer** (`agent_layer/`) runs agents, keeps what each one is doing, coordinates them, and reads ag's
  event log. Everything else reaches it through one interface, `agent_layer.api`.
- **The application layer** (`application_layer/`, `frontend/`) is the dashboard, its apps' host and the tools agents
  call. Galaxia comes with no app but its own, first party (apps/: parts of its screen, such as the Launcher, a new
  tab's page): its apps -- Files, Notes, the Browser, the LaTeX editor, DocWriter, Paper news, Slack
  -- are repositories of their own (github.com/szeighami/galaxia-<app>), installed from git by a new home's first run;
  the file editor Files and the LaTeX editor build on is a library of its own too (github.com/szeighami/galaxia-fileedit).

This repository started as a copy of `actor-gatherer` and is being reorganized stage by stage (DESIGN.md, "Plan").
Since stage 8 ag and harness_kit are a dependency (pyproject.toml: github.com/szeighami/ag, at a tag), no longer part of
it.

## Layout

```
agent_layer/         the agent layer: runs agents, keeps what each is doing, coordinates them; agent_layer.api is
                     the one way in
application_layer/   the application layer:
  server/              the dashboard's server: its routes and views, the apps' host, the page it serves
  installer/           installing apps, and Galaxia's index of apps (index.toml)
  interface/           galaxia_interface: the contract between Galaxia and its apps, as data (the definition, the
                       manifest's JSON Schema, the capabilities) and its test vectors; the wire's codecs, the checks
                       (interface/README.md: its specification)
  sdk/                 galaxia_app: the library a Python app is written with (sdk/README.md: writing an app)
  testing/             what an app's own repository tests itself with
apps/                Galaxia's first party apps, shipped with it (apps/README.md): none yet
home_kit/            the agent layer's kit for the home: where Galaxia's home is, ag's in it, the agent layer's database
frontend/            the front end: one pnpm workspace, at the root (pnpm-workspace.yaml; its imports between packages
                     linted: eslint.config.mjs)
  compositor/          the page the dashboard serves (React, TypeScript, Vite)
  desktop/             the desktop app: the page in a window of its own (Electron)
  packages/ui/         Markdown, highlighting, LaTeX, the avatar stage, icons, live times
  packages/tokens/     the theme as CSS variables, terminal colours too: one source for the page and kit.css
  packages/protocol/   the protocol's core, environment-neutral (it runs in Node as in a browser)
  packages/kit/        the panel kit (galaxia.js, kit.js, kit.css, their types), built into what the server serves at
                       /_galaxia/
tests/               the Python tests (the front end's own are in its packages)
```

## Develop

```
python3 -m venv .venv && .venv/bin/pip install -e ".[dashboard]"   # Galaxia, and ag at its tag (from git, over SSH)
.venv/bin/python -m application_layer.server.page_build             # the workspace installed, the page built
```

`galaxia` is the platform's command, on Galaxia's home -- `GALAXIA_HOME`, else `~/.galaxia`, or `--home DIR`; ag's home
is its `ag/`, never your own `~/.ag` (the layout: `application_layer/server/galaxia_home.py`):

```
galaxia [start] [--port N] [--open]     # the platform, until stopped (python -m application_layer.server --help)
galaxia stop | restart | status         # the platform this home's address.json names; its agents run on in the
                                        # home's agent daemon
galaxia apps list | install <folder | git URL | name> | uninstall <name> | update <name>
galaxia actors | tasks | groups ...     # ag's own commands, on this home and its running platform
galaxia home                            # Galaxia's home, and ag's in it
```

`ag`, from ag's package, runs a harness with the context manager.

To work on ag too, an editable install of a clone of it in the same environment, after Galaxia's -- it takes the tag's
place; installing Galaxia again puts the tag back unless `--no-deps`:

```
git clone git@github.com:szeighami/ag.git ../ag
.venv/bin/pip install -e ../ag
.venv/bin/pip install --no-deps -e .                                # Galaxia again, keeping that ag
```

Tests:

```
cd tests && PYTHONPATH=.. ../.venv/bin/python -m unittest discover -s .   # Python
corepack pnpm -r typecheck && corepack pnpm lint && corepack pnpm -r test   # the front end's packages, at the root
cd frontend/compositor && corepack pnpm e2e                                  # the page's browser tests
```

The Python suite runs on homes of its own unless GALAXIA_HOME and AG_HOME name ones in the temporary folder: never your
`~/.galaxia` nor your `~/.ag`, whatever your shell says (tests/_suite_home).

The platform on a scratch home, never your own `~/.galaxia`. Its agents run in the home's agent daemon, which it starts
and which outlives it (`GALAXIA_AGENT_API=in-process` keeps them in the platform's process; `python -m agent_layer.daemon
--home H --stop` stops the daemon and its agents):

```
.venv/bin/galaxia --home /tmp/scratch-home start --port 4700
.venv/bin/galaxia --home /tmp/scratch-home stop
```

## CI

`.github/workflows/tests.yml` runs every check above on each pull request. ag's repository is private, so pip fetches
it with a deploy key:

1. `ssh-keygen -t ed25519 -N "" -C galaxia-ag-ci -f ag_deploy_key`
2. In szeighami/ag, Settings > Deploy keys: add `ag_deploy_key.pub`, read-only.
3. Here, Settings > Secrets and variables > Actions: a secret `AG_DEPLOY_KEY` holding `ag_deploy_key` (the private
   key). Then delete both files.

Each app repository's CI installs Galaxia, and so ag, the same way, with a secret `AG_DEPLOY_KEY` of its own.
