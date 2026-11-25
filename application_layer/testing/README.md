# Testing an app against Galaxia

What an app's own repository uses to test itself against an installed Galaxia: a home of a test's own, a dashboard
on it with the app installed, and the same home served for Playwright with Galaxia's helpers. The test app
`tests/apps/notepad` is set up this way; copy its `package.json`, `playwright.config.ts`, `tsconfig.json`,
`.gitignore` and `e2e/` to start.

## 1. Install Galaxia

In the app repository's own environment (a venv), Galaxia with the dashboard's dependencies:

```sh
python -m venv .venv
.venv/bin/pip install "galaxia[dashboard] @ git+https://github.com/szeighami/Galaxia"   # or: pip install -e ../Galaxia[dashboard]
```

That installs `galaxia_app` (what the app is written with) and `application_layer.testing` (this harness).

## 2. Python tests

Three levels, from the fastest:

- **Unit tests, no dashboard.** `galaxia_app.testing.FakeGalaxia` runs the app's `App` in the test's process against an
  in-memory Galaxia that checks each call against the app's manifest, as the dashboard does, and records what it did.

  ```python
  from galaxia_app.testing import FakeGalaxia
  from backend import Notepad

  with FakeGalaxia(Notepad, folder=".") as fake:
      inst = fake.open(folder="/tmp/x")
      fake.tool(inst, "add", {"text": "milk"}, caller="c1")
      assert fake.events("notepad.added") == [{"text": "milk"}]
  ```

- **Conformance.** The app's own process, checked against the protocol:
  `python -m galaxia_app.conformance --app . -- python -m galaxia_app.run backend:Notepad`.

- **Against a real dashboard.** `HomeBase` gives each test a home of its own, removed after: group `g`, a Codex actor
  `c1` and a Claude Code actor `c2`. `Dashboard(apps=[...])` runs a dashboard on it in the test's process, with the
  app folders given installed and none of the apps that came with Galaxia.

  ```python
  import os
  from application_layer.testing import Dashboard, HomeBase

  class NotepadTest(HomeBase):
      def setUp(self):
          super().setUp()
          self.d = Dashboard(apps=[os.getcwd()]).within(self)       # stopped before the home goes

      def test_a_note_kept_is_exported(self):
          inst = self.d.open("notepad", "g", self.tmp.name)            # as the page opens one
          self.d.post("/api/apps/call", {"app": "notepad", "gatherer": "g", "instance": inst.id,
                                         "tool": "add", "args": {"text": "milk"}})
          status, body, _ = self.d.app_ask("notepad", inst, "GET", "export")   # its backend, on its own origin
          assert (status, body) == (200, b"- milk\n")
  ```

  `self.d.host` is the apps' host (instances, `attach`, `call`, `tell`, ...); `self.d.desktop_token()` what the desktop
  app connects to its link (/api/desktop) with, for a test that plays it. `application_layer.testing` also has
  `Panel(d, app, inst)` (its panel's own connection, by hand: the calls the panel makes, as the panel --
  `p.call("docs.open", {...})`, then `p.item(stream, "init")`), `installed(folders)` (an `AG_APPS_PATH` for them),
  `write_app`, `insert_here` (the host's writes, run in the test's process) and `until`.

## 3. Browser tests (Playwright)

Galaxia serves its test home for Playwright, with the app installed:

```sh
python -m application_layer.testing.serve --app . --port 47931
```

The home: group `demo`, a Claude Code actor the list shows as "Parser fixes" and a Codex actor shown by its last
request, stored at a fixed time, and the dashboard's clock an hour after (`AT`, `NOW`) -- its apps' processes' too
(`GALAXIA_CLOCK_BEHIND`, galaxia_app's `held_clock`) -- so every run draws the same page.

Galaxia's Playwright helpers come with it (`application_layer/testing/e2e/`). `python -m
application_layer.testing.e2e_path --link e2e/galaxia` makes `e2e/galaxia` a link to them, whichever Galaxia is
installed; they load Playwright from the app's own `node_modules`. The steps:

1. `package.json`: `@playwright/test` as a dev dependency, at the version Galaxia's `frontend/package.json` has. Then
   `npm install` and `npx playwright install chromium firefox webkit`.
2. `playwright.config.ts`: link the helpers as the config loads, and start the dashboard as its `webServer`:

   ```ts
   const PYTHON = process.env.GALAXIA_PYTHON || "python3";
   execFileSync(PYTHON, ["-m", "application_layer.testing.e2e_path", "--link", "e2e/galaxia"]);
   export default defineConfig({
     testDir: "e2e",
     workers: 1,
     projects: [/* chromium, firefox, webkit */],
     webServer: { command: `${PYTHON} -m application_layer.testing.serve --app . --port ${PORT}`,
                  url: `http://127.0.0.1:${PORT}/api/home` },
     use: { baseURL: `http://127.0.0.1:${PORT}` },
   });
   ```

3. `tsconfig.json`: `"preserveSymlinks": true`, so the type checker finds Playwright for the linked helpers.
4. `.gitignore`: `e2e/galaxia`.
5. Specs import the helpers from the link:

   ```ts
   import { appFrame, appOrigin, expect, test } from "./galaxia/test";
   import { CLAUDE, GATHERER, openActor } from "./galaxia/home";
   ```

   `test` fails a test whose page threw, and closes the apps a test opened after it. `test.ts` also has `appOrigin`,
   `appFrame`, `closePanel`, `panelMenu`, `attachTo`, `fakePanelSocket`, `streamsAsRequests`, `skipIn` and `fixmeIn`
   (a test that can't run in an engine, or a bug known there), `caretAt`, `modKey`, and `desktopApp` (the desktop app
   played in the page, for a panel's native pages: where the page asks them kept, a still picture sent, those drawn).
   `home.ts` has the home's actors, `open` and `openActor`. `app-panels.ts` has `alone` (an app opened with no agent of its own).

6. Run: `GALAXIA_PYTHON=.venv/bin/python npx playwright test` (one engine: `--project=firefox`).

## What it does not cover

- With `GALAXIA_AGENT_API=socket`, `serve` starts the home's agent daemon itself, on the same clock.
- An app that reaches the outside world (a web API) fakes it in its own tests. Its backend runs in a process of its own,
  so it reads where its fake is from its environment, which the dashboard passes on: Slack's names a fake Slack client
  (`SLACK_FAKE=<a .py file or module>:<class>`), Paper news's a file of arXiv's pages (`PAPER_NEWS_ARXIV`); each app's
  `playwright.config.ts` sets its own before the dashboard starts.
