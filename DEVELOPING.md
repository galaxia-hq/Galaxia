# Developing Galaxia

This page is for working on Galaxia itself. To use Galaxia, start with the [README](README.md). The full guide,
with the repository's layout, the build's options and what each CI job runs, is
[Developing Galaxia](https://galaxia-hq.github.io/docs/developers/developing-galaxia/) in the docs.

## Set up a checkout

You need Python 3.11 or newer, Node.js 22.13 or newer, and git. From the repository's root:

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # Galaxia, with what the checks need
node build.mjs                                                 # installs the front end's packages, then builds
```

## Run Galaxia on a scratch home

Your own home, `~/.galaxia`, holds your real agents and their history. Work on a scratch home instead:

```sh
.venv/bin/galaxia --home /tmp/scratch-home start --port 4700
.venv/bin/galaxia --home /tmp/scratch-home stop --all
```

Set `GALAXIA_STUB_HARNESS=1` to run a stub in place of every coding agent.

## Tests

```sh
cd tests && PYTHONPATH=.. ../.venv/bin/python -m unittest discover -s .           # Python
node --test --experimental-strip-types --no-warnings tests/context/ts/*.test.ts   # the TypeScript plugins
corepack pnpm -r typecheck && corepack pnpm lint && corepack pnpm -r test          # the front end's packages
cd frontend/compositor && corepack pnpm e2e                                        # the page's browser tests
```

The Python suite never runs on your own home. To run only the tests a change can affect, as CI does:

```sh
.venv/bin/python -m tests.selection run --base origin/main
```

## CI

`.github/workflows/tests.yml` runs the tests a pull request can affect, on Linux, and every test once a week. Each
app repository's CI checks Galaxia out with a read-only deploy key (the secret `GALAXIA_DEPLOY_KEY`).
