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

- **Unit tests, no dashboard.** `galaxia_app.testing.FakeGalaxia` gives the app's `setup(galaxia)` an object of an
  in-memory Galaxia, in the test's process, that checks each call against the app's manifest, as the dashboard does,
  and records what it did. Notepad's own, `tests/apps/notepad/tests/test_notepad.py`, are such tests: run from the
  app's folder (`python -m unittest discover -s tests`), or anywhere after `pip install -e .`.

  ```python
  from galaxia_app.testing import FakeGalaxia
  from notepad.backend import setup

  with FakeGalaxia(setup, folder=".") as fake:
      inst = fake.open(folder="/tmp/x")
      fake.attach(inst, "c1")                                  # its on_attached handler told
      fake.tool(inst, "add", {"text": "milk"}, caller="c1")
      assert fake.events("notepad.added") == [{"text": "milk"}]
      assert fake.request(inst, "GET", "count").json()["notes"] == 1
      panel = fake.panel_open(inst)                            # its panels.on_open: the panel's id
      fake.request(inst, "POST", "remind", {"after": 5}, panel=panel)   # as that panel asked (Request.panel)
      fake.set_settings(remind_after="30")                     # as the Apps page sets them: its on_change told
  ```

  `fake.request(...)` answers a Response (`.json()`; a stream's items as they come: frames as `(head, data)`);
  `fake.end_subscriptions()` ends every events.subscribe stream, as a dashboard going does (what follows them, events.on,
  subscribes again); what the fake answers is set on it: `fake.home`, `fake.settings`, `fake.states`, `fake.panels` --
  and, for a `setup` that asks them as it starts, given to it: `FakeGalaxia(setup, folder=".", data=..., home=...)`.

- **Conformance.** The app's own process, checked against the protocol:
  `python -m galaxia_app.conformance --app . -- python -m notepad.backend`.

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

      def test_a_tool_its_panel_answers(self):
          inst = self.d.open("notepad", "g", self.tmp.name, channel="c1")   # in c1's task: c1 may use it
          with Panel(self.d, "notepad", inst) as p:
              p.handle("panel_tool", lambda args: "the user picked: milk")  # as its panel answers one
              with p.serving():                                        # (read in a thread while the call waits)
                  got = self.d.panel_tool("notepad", inst, "picked", {}, caller="c1")
          assert got["content"][0]["text"] == "the user picked: milk"
  ```

  `self.d.host` is the apps' host (instances, `attach`, `call`, `tell`, ...); `self.d.tool(app, inst, tool, args,
  caller)` calls a tool as an agent; `self.d.panel_tool(...)` one its panel answers (above: an open panel's answer,
  waited for); `self.d.set_settings(app, **values)` sets its settings as the Apps page does (its backend and panels
  told); `self.d.desktop_token()` is what the desktop app connects to its link (/api/desktop) with, for a test that plays
  it. `application_layer.testing` also has `Panel(d, app, inst)` (its panel's own connection, by hand: the calls the
  panel makes, as the panel -- `p.call("docs.open", {...})`, then `p.item(stream, "init")`; `p.handle(name, fn)` answers
  the dashboard's calls of a handler, `p.asked("settings_changed")` gives the next one's args, `p.id` and `p.headers`
  are what its requests carry), `installed(folders)` (an `AG_APPS_PATH` for them), `write_app`, `insert_here` (the
  host's writes, run in the test's process) and `until`.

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
   (a test that can't run in an engine, or a bug known there), `caretAt`, `modKey`, `desktopApp` (the desktop app
   played in the page, for a panel's native pages: where the page asks them kept, a still picture sent, those drawn),
   and `holdCalls` (the calls a panel makes over its own connection, held by the test: what would message or start an
   actor -- the test home's actors have no terminal to type into -- answered by it, or refused, `throw new
   Refusal("busy", ...)`; the dashboard's answers to others changed on their way back):

   ```ts
   const held = await holdCalls(page, { "agents.send": (args) => ({ channel: args.channel }) });   // before it opens
   // ... the panel sends ...
   expect(held.map((c) => c.args.text)).toEqual(["hello"]);
   ```

   `home.ts` has the home's actors, `open` and `openActor`. `app-panels.ts` has `alone` (an app opened with no agent of
   its own).

6. Run: `GALAXIA_PYTHON=.venv/bin/python npx playwright test` (one engine: `--project=firefox`).

## What it does not cover

- With `GALAXIA_AGENT_API=socket`, `serve` starts the home's agent daemon itself, on the same clock.
- An app that reaches the outside world (a web API) fakes it in its own tests. Its backend runs in a process of its own,
  so it reads where its fake is from its environment, which the dashboard passes on: Slack's names a fake Slack client
  (`SLACK_FAKE=<a .py file or module>:<class>`), Paper news's a file of arXiv's pages (`PAPER_NEWS_ARXIV`); each app's
  `playwright.config.ts` sets its own before the dashboard starts.
