"""The platform conformance suite (DESIGN.md, "Step 15", 6: what "passes" means): the platform as everything outside it
meets it -- the page's files and its own-page rules, the page's and panels' sockets (/_galaxia/ws: every call, per
capability, streams and cancels), an app's origin and its process through the apps' protocol, MCP as harnesses ask
it, the routes the `galaxia` command and agents use, the desktop link, the control routes the harness uses, and what
the agent service calls back, by its effects -- each a black-box exchange, recorded from the Python server and replayed
against either server.

    cd tests && PYTHONPATH=.. python -m platform_conformance [--platform python|ts] [--part P ...] [--record] [--list]
    cd tests && GALAXIA_TEST_PLATFORM=ts PYTHONPATH=.. python -m unittest test_platform_conformance

(The platform's page and the shipped apps' panels built first -- `node build.mjs`, as CI builds them: the page's files
and the actors' avatars are what the build makes.)

Each part of the platform (section 2's eleven: front, gate, link, apps, places, reader, home, agents, docs, gateway,
installer) has its scenarios in parts/<part>.py -- each a function of a Session (session.py) that makes requests and
calls and says what it saw (`s.saw(label, value)`; s.http, s.page, s.stream, s.panel_call, s.mcp say theirs), its
docstring the rules it holds and the Python modules they are written in. A part runs on a platform of its own, on a
fresh test home (application_layer/testing: group g, a Codex actor c1 and a Claude Code actor c2, the stub in every
harness's place, the test apps installed), under its own supervisor, as `galaxia start` runs one.

What it saw is normalised (normalise.py: times, ids, ports, tokens, process ids, the home's and the test's paths each
a placeholder, the same value the same placeholder) and compared as data -- objects by their keys, numbers by value,
lists in order -- with what the Python server answered when it was recorded (recorded/<part>.json, written by
--record: on the Python server alone, and only for a change of behaviour that is meant). The server under test is
`--platform` (or GALAXIA_TEST_PLATFORM): "python", `python -P -m application_layer.server`; "ts", the TypeScript
platform's bundle (galaxia/platform/dist/platform.mjs, from step 15.2) -- each run by the harness as the home's web
service (GALAXIA_TEST_SERVER). Each phase of the port runs its own parts' scenarios; 15.10 runs them all.

sorted.py lists, beside it, the in-process tests of the Python server -- each module the agent layer's, the platform's
(the part whose scenarios carry its rules) or the Python server's own (gone with it) -- and checks the list is whole."""
