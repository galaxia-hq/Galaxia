"""`ag`: run a harness with the context manager set up in it.

    ag                                     what ag does: its options and commands (`ag --help`)
    ag claude                              Claude Code, with the context manager
    ag codex exec "fix the tests"          codex exec, with the context manager
    ag pi | ag opencode run "..."          pi, opencode, the same way
    ag codex                               file every thread into the gatherer `default` ([cli] gatherer)
    ag --gatherer demo codex                   file every thread into the named gatherer `demo`
    ag --gatherer demo codex resume <id>       resume in it: a named gatherer has to be named again on a resume,
                                           or the thread files into `default`
    ag --gatherer . codex                      each thread a new gatherer of its own, named by its id
    ag --gatherer demo --policy <policy> pi    ... made with this policy (and --poller X ... or --no-pollers)
    ag --dry-run codex exec "..."          print what would run, and run nothing

ag's own commands -- help, home, config, status, stop, actors, apps, tasks, groups, gatherers,
show, new, model -- are not harness names: a [cli.harnesses.<name>] named after one is refused.

    ag actors                              from an actor's shell: the other actors of its gatherer, and
                                           how to message them and the gatherer agent (galaxia/cli/actors.py)

Everything after the harness's name goes to the harness as it is. Nothing the
harness reads is changed: no config file of the harness is written, and
running it without `ag` behaves as before. What ag adds -- a flag, an
environment variable, a hook server its API calls go through -- is for that
run alone, and so is the gatherer it passes on; each harness's launch
(galaxia/agents/harnesses/<folder>/launch.py) says what it adds -- the one
launch path the platform's agents take too (galaxia/agents/harnesses/launching.py).
GALAXIA_GROUP, which the plugins fall back on when run by hand, is not passed on.
Where GALAXIA_STUB_HARNESS is set, the stub stands in for every harness
(galaxia/agents/harnesses/stub/): nothing real runs.

Every setting is in <home>/config.toml (GALAXIA_HOME, default ~/.galaxia): ag's are
its [cli] section, added with the defaults written out the first time ag
runs; the context manager's -- the default policy, the LLM the policies
call, the catalog of policies and pollers -- are its [policies] and
[pollers].

ag runs a harness its config.toml has a section for, [cli.harnesses.<name>]:
a built-in one's class found by its name -- claude, codex, antigravity, pi,
opencode: galaxia/agents/harnesses/<folder>/ -- one of the user's own named by
its `class` ("file.py:Class", relative to the home), each section its
settings over the class's defaults. A section that still names a `launcher`
or an `adaptor` (as config.toml did before step 17) is refused, naming the
key and the file. `ag <name>` checks that the policy the run would use takes
every event type the adaptor and the gatherer's pollers output -- and refuses
to run otherwise -- then runs what the class's launch returns.
"""
