# ag

ag is the Actor-Gatherer context manager: `ag <harness>` runs a coding agent's harness (Claude Code, Codex,
Antigravity, OpenCode, Pi) with a **Gatherer** that decides, before every model call, what the agent's context holds.
It keeps each group's events in a database in its home (`~/.ag`, or `AG_HOME`), which the harness's hooks write and a
platform may read.

It holds two packages:

- `ag/`: the `ag` command (`ag/cli/`), the hook servers and the store (`ag/ag_harness/`), the context manager's
  interfaces, policies and pollers (`ag/ag_interface/`, `ag/ag_policies/`, `ag/ag_pollers/`), and each harness's
  integration (`ag/integrations/`).
- `harness_kit/`: what is true of each harness without ag -- what each call is, which text is the harness's own,
  what each tool does (`harness_kit/DESIGN.md`).

`ag actors`, `ag apps`, `ag tasks` and `ag groups` are clients of a platform that runs the agents: the one
`AG_PLATFORM` names (it sets it in the sessions it starts), else the one serving the home, as it names itself there
(`<home>/platform.json`). ag itself starts none. A platform that does not know `platform_ls` -- one started before
0.3.0, until it is restarted -- is asked for `dashboard_ls`, its name before then, by `ag tasks` and agapps.

## Where it came from

ag and harness_kit were part of [actor-gatherer](https://github.com/ucbepic/actor-gatherer), which also holds a
platform and its apps. This repository is those two packages alone, with their history and their tests, as Galaxia
(a platform for running agents and the applications around them) depends on them, and with the changes Galaxia made to
its copy of them since.

## Install

```
pip install "ag @ git+ssh://git@github.com/szeighami/ag.git@v0.2.1"
```

For development, an editable install of a clone:

```
python3 -m venv .venv && .venv/bin/pip install -e ".[codex]"
```

## Tests

```
cd tests && PYTHONPATH=.. ../.venv/bin/python -m unittest discover -s .     # Python
node --test --experimental-strip-types --no-warnings tests/ts/*.test.ts     # the TypeScript plugins (Node 22)
```

The Python suite runs on a home of its own unless `AG_HOME` names one in the temporary folder: never your `~/.ag`
(tests/_suite_home).

## Packages that add to ag

A package installed beside ag can add pollers to every gatherer of a home: an entry point of the group `ag.pollers`,
a function of the home's folder that returns `{owner: {"<owner>.<name>": catalog entry}}` (`ag/ag_harness/home`'s
`POLLER_SOURCES`). A process that reads a home's databases without opening them as ag does -- a platform -- says so
with `ag.ag_harness.store.migrate.reader()`, so that moving a database to a newer layout does not wait for it.

A platform serving a home -- one that runs ag's agents on it and answers their `ag actors` -- names itself with
`ag.ag_harness.platform.serving(url, home)` as it starts: `<home>/platform.json` ({url, pid, started}), removed as it
stops (`stopped`). ag's clients read it outside an agent, and `ag home merge` waits for that platform to stop; ag reads
nothing else of a platform's.

## License

MIT (LICENSE).
