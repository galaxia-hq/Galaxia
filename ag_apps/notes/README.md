# Notes

Pages of to-dos, lists and notes -- a minimal Notion, a notebook per group -- that you write in its panel
and your agents read and change with its tools. Lines are sent to agents from it and tracked on its Work page; pages
hold tables, pictures and Figma frames. DESIGN.md has how its editor is made.

An app of [Galaxia](https://github.com/szeighami/Galaxia) (`app.toml`: what it is, its tools, what it may do). Its
backend is the Python package `galaxia_notes` (`python -m galaxia_notes.backend`), its panel `panel/`.

## Install

From Galaxia's Apps page, or:

```sh
ag apps install https://github.com/szeighami/galaxia-notes
```

Galaxia shows what the app may do and asks before it installs it.

## Develop

A venv with Galaxia and this app installed (Python 3.11 or newer), and the browser tests' Node packages (Node 22,
pnpm through corepack):

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install "galaxia[dashboard] @ git+https://github.com/szeighami/Galaxia"   # or: pip install -e "../Galaxia[dashboard]"
pip install -e .
corepack pnpm install --frozen-lockfile
corepack pnpm exec playwright install chromium firefox webkit
```

Galaxia installed with `-e` from a checkout builds its dashboard's page when the dashboard first starts; build it once
before the browser tests: `python -m application_layer.dashboard.page_build`. To try the app in a dashboard of your
own, add the folder holding this one to `AG_APPS_PATH` and restart the dashboard.

Its panel's libraries (ProseMirror, DOMPurify) are a committed bundle, `panel/vendor/`. To build them
again: `cd src && npm ci && npm run build`.

## Test

With the venv active (Galaxia's `application_layer/testing/README.md` says how each works):

```sh
python -m unittest discover -s tests                                           # its Python tests
python -m galaxia_app.conformance --app . -- python -m galaxia_notes.backend   # its backend against the protocol
corepack pnpm test                                                             # its panel's unit tests (Vitest)
corepack pnpm e2e                                                              # its browser tests: Chromium, Firefox, WebKit
```

`corepack pnpm e2e --project=firefox` runs one engine; `GALAXIA_E2E_PORT` sets the test dashboard's port.

## CI

`.github/workflows/tests.yml` runs all of these on each pull request and push to `main` (and by hand, against a
Galaxia branch if given). Galaxia's repository is private, so CI checks it out with a deploy key:

1. `ssh-keygen -t ed25519 -N "" -C galaxia-notes-ci -f galaxia_deploy_key`
2. In szeighami/Galaxia, Settings > Deploy keys: add `galaxia_deploy_key.pub`, read-only.
3. Here, Settings > Secrets and variables > Actions: a secret `GALAXIA_DEPLOY_KEY` holding `galaxia_deploy_key` (the
   private key). Then delete both files.

Without the secret, a run says so in a notice and runs no tests.
