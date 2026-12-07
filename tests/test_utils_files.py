"""A tool call's files (galaxia/utils/files/): the command parser's reading of a call, the checks against the disk
(touches.py), the watcher (on the system the tests run on: FSEvents on macOS, inotify on Linux) and the rules
(rules.json), on real files in a folder of the test's own. The whole of it, as the file activity app runs it on the
agents' calls: tests/test_file_activity.py."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
from galaxia.utils.files import rules, touches as ck, watch  # noqa: E402
from galaxia.agents.execution.harnesses.claude.transcript import tool_call  # noqa: E402
from galaxia.utils.files.shell import (  # noqa: E402
    in_place, opened_script, own_output, printed_output, script_calls, script_output, shell_changes, shell_reads, read_only)

# As codex 0.164 wrote it live: its code-mode script (`exec`), and what the call gave back
SCRIPT = ("const r = await tools.exec_command({cmd:\"printf 'one\\\\n' > notes.txt && printf 'two\\\\n' > notes.txt "
          "&& cat notes.txt\",max_output_tokens:1000});\ntext(r.output);\n")
SCRIPT_OUT = [{"type": "input_text", "text": "Script completed\nWall time 0.1 seconds\nOutput:\n"}, {"type": "input_text", "text": "two\n"}]


class CommandsTest(unittest.TestCase):
    """A call read from its words and output alone: what was found wrong in real sessions."""

    def test_a_command_is_read_once_each_caller_given_lists_of_its_own(self):
        from galaxia.utils.files import shell
        command = "cd sub && echo 1 > a.txt; cat <<'EOF' > b.txt\nhi\nEOF"
        shell._parsed.cache_clear()
        first = shell.simple_commands(command)
        first[0][0].append("changed")                                   # the caller's to change
        second = shell.simple_commands(command)
        self.assertEqual(second, [(["cd", "sub"], []), (["echo", "1"], [(">", "a.txt")]), (["cat"], [("<<", "hi"), (">", "b.txt")])])
        self.assertEqual(shell._parsed.cache_info().misses, 1)         # read once
        self.assertIsNone(shell.simple_commands("echo 'unclosed"))     # what cannot be read: kept as such
        self.assertIsNone(shell.simple_commands("echo 'unclosed"))

    def test_a_quoted_heredoc_marker_with_a_digit_after_it_stands_as_its_word(self):
        """`<<'EOF'1` is read `<< \\x0001`: no heredoc's body is the 1st, nor is `\\x000²` a number -- the word stands, as
        Chat's port reads it (frontend/packages/turns/src/shell.ts; the same cases in work.test.ts)."""
        from galaxia.utils.files import shell
        self.assertEqual(shell.simple_commands("cat <<'EOF'1 > f\nx\nEOF"), [(["cat"], [("<<", "\x0001"), (">", "f")])])
        self.assertEqual(shell.simple_commands("cat <<'EOF'²\nx\nEOF"), [(["cat"], [("<<", "\x000²")])])
        self.assertEqual(shell.simple_commands('cat <<"A"٣\nx\nA'), [(["cat"], [("<<", "\x000٣")])])
        self.assertEqual(shell.simple_commands("cat <<'A' <<'B'0\nx\nA\ny\nB"), [(["cat"], [("<<", "x"), ("<<", "\x0010")])])

    def test_a_line_of_another_command_s_output_is_not_a_search_match(self):
        found, _ = shell_reads("grep -n foo a.py; date", "3:foo\nSat Oct 24 18:12:34 2026", "/r")
        self.assertEqual(found, [("/r/a.py", "hit", 3, "foo")])
        found, _ = shell_reads("grep -n x src/*.py | head -5; ps -o lstart", "src/a.py:3:x\n78938 Sat Oct 24 18:12:34", "/r")
        self.assertEqual(found, [("/r/src/a.py", "hit", 3, "x")])       # a path the pattern matches, only
        self.assertEqual(shell_reads("grep -rn x src --include=*.py", "(eval):1: no matches found", "/r")[0], [])
        self.assertEqual(shell_reads("grep -n x a.py; sqlite3 db 'select 1'", "1|user_message|2026-10-24T21:43:20", "/r")[0], [])

    def test_searches_of_one_file_each_cannot_be_told_apart(self):
        found, _ = shell_reads("grep -n foo a.py; grep -n bar b.py", "3:foo\n12:bar", "/r")
        self.assertEqual(found, [("/r/a.py", "maybe", 3, "foo"), ("/r/b.py", "maybe", 3, "foo"),
                                 ("/r/a.py", "maybe", 12, "bar"), ("/r/b.py", "maybe", 12, "bar")])

    def test_a_search_s_paths_are_from_where_it_ran(self):
        found, _ = shell_reads("cd sub && grep -n foo a.py b.py", "a.py:3:foo\nb.py:9:foo", "/r")
        self.assertEqual(found, [("/r/sub/a.py", "hit", 3, "foo"), ("/r/sub/b.py", "hit", 9, "foo")])

    def test_a_path_with_a_variable_the_command_does_not_set_is_not_known(self):
        self.assertEqual(shell_reads("cat $T/../log.txt", "hello", "/r")[0], [])          # not /r/log.txt
        self.assertEqual(shell_reads("S=/tmp/x; cat $S/../log.txt", "hello", "/r")[0], [("/tmp/log.txt", "lines", 1, ["hello"])])
        self.assertEqual(shell_changes("echo 1 > $Q/../x; S=/s; echo 2 > $S/y", "/r")[0], [("/s/y", "write", "2")])
        self.assertEqual(shell_changes("cd $D && echo 1 > x", "/r")[0], [])               # in a directory not known

    def test_bsd_sed_s_empty_backup_suffix_is_not_its_script(self):
        self.assertEqual(shell_changes("sed -i '' 's/a/b/' conf.toml", "/r")[0], [("/r/conf.toml", "changed", "sed -i s/a/b/")])


def write(path, text):
    with open(path, "w") as fh:
        fh.write(text)


def sh(command, cwd):
    return subprocess.run(["/bin/sh", "-c", command], cwd=cwd, capture_output=True, text=True).stdout


class ReadOnlyTest(unittest.TestCase):
    """Commands that only read: nothing on disk changes for them, whatever files they name."""

    def test_reading_commands_and_those_that_may_write(self):
        reads = ["ls -l a.tex", "cat a.tex | grep x | wc -l", "sed -n 1,5p a.tex", "git log -1 -- a.tex",
                 "git -C ../p diff", "git branch -a", "find . -name '*.tex'", "curl -s --resolve h:1:127.0.0.1 http://h/x",
                 "sqlite3 -readonly db 'select 1'", "echo hi >/dev/null 2>&1", "cd .. && ls", "env -u X ls a",
                 "for f in a b; do cat $f; done", "cat <<EOF\nhi\nEOF", "ls -l a | awk '{print $6}'",
                 "x=$(date +%s); ls", "since=$(( $(date +%s) - 1800 )); ls",
                 "curl -s http://h/x | python3 -c \"import json,sys; print(json.load(sys.stdin)['a'])\""]
        writes = ["echo hi > a.tex", "sed -i s/a/b/ a.tex", "rm a.tex", "make", "npm run build", "git pull",
                  "git branch -d x", "find . -delete", "curl -o out http://h/x", "curl -sO http://h/x",
                  "curl -X POST http://h/x", "curl -d a=1 http://h/x", "sqlite3 db 'select 1'", "tee a < b",
                  "x=$(rm a); ls", "ls `touch a`", "diff <(ls) b", "cat > a <<EOF\nhi\nEOF", "env X=1 rm a",
                  "awk '{print > \"o\"}' a", "python3 x.py", "python3 -c \"open('x', 'w').write('1')\"",
                  "python3 -c \"import subprocess\"", "python3 -c \"import os; os.remove('a')\"",
                  "python3 -c \"from pathlib import Path; Path('a').write_text('x')\"", "osascript -e 'x'"]
        self.assertEqual([c for c in reads if not read_only(c)], [])
        self.assertEqual([c for c in writes if read_only(c)], [])


class CheckTest(unittest.TestCase):
    """An answer's calls checked against real files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = os.path.realpath(self.tmp.name)
        write(self.p("a.py"), "x = 1\nfoo()\ny = 2\n")
        write(self.p("b.py"), "bar()\nz = 3\n")

    def p(self, name):
        return os.path.join(self.d, name)

    def run_calls(self, *calls, change=None, watched=None):
        """The calls' named files looked at, `change` run (what the calls do), the calls' commands run for
        their output, then checked: {(call id, file name, how): touch}."""
        read = {cid: tool_call({"type": "tool_use", "id": cid, "name": name, "input": inp}) for cid, name, inp in calls}
        was = ck.before(read, self.d)                       # each call as Claude Code's rules read it
        if change:
            change()
        entries = [(cid, read[cid], sh(inp["command"], self.d) if name == "Bash" else inp.get("_out", ""), False)
                   for cid, name, inp in calls]
        got = ck.check(entries, self.d, was, watched or {})
        return {(t["call_id"], os.path.basename(t["path"]) if t.get("path") else None, t.get("how")): t for t in got}

    def test_each_match_is_kept_for_the_file_whose_line_it_is(self):
        got = self.run_calls(("c", "Bash", {"command": "grep -n foo a.py; grep -n bar b.py; date"}))
        self.assertEqual(set(got), {("c", "a.py", "hit"), ("c", "b.py", "hit")})
        self.assertEqual((got["c", "a.py", "hit"]["detail"], got["c", "a.py", "hit"]["checked"]), ({"hits": [[2, "foo()"]]}, True))
        self.assertEqual(got["c", "b.py", "hit"]["detail"], {"hits": [[1, "bar()"]]})

    def test_a_read_is_checked_and_a_tail_found_where_it_is(self):
        got = self.run_calls(("r", "Bash", {"command": "sed -n 1,2p a.py"}), ("t", "Bash", {"command": "tail -n 1 a.py"}),
                             ("n", "Read", {"file_path": self.p("b.py"), "_out": "1\tbar()\n2\tz = 9"}))
        self.assertEqual((got["r", "a.py", "read"]["detail"], got["r", "a.py", "read"]["checked"]),
                         ({"lines": [[1, ["x = 1", "foo()"]]]}, True))
        self.assertEqual(got["t", "a.py", "read"]["detail"], {"lines": [[3, ["y = 2"]]]})   # not "where unknown"
        self.assertIs(got["n", "b.py", "read"]["checked"], False)              # its line 2 is not on disk

    def test_a_path_that_is_no_file_is_left_out(self):
        got = self.run_calls(("c", "Read", {"file_path": self.p("gone.py"), "_out": "1\tx"}))
        self.assertEqual(list(got), [("c", None, None)])                       # checked, and it touched none

    def test_a_change_goes_to_the_call_that_says_it_makes_it_at_its_lines(self):
        def change():
            write(self.p("b.py"), "bar()\nz = 4\n")
            write(self.p("new.txt"), "hi\n")
            os.remove(self.p("a.py"))
        got = self.run_calls(("r", "Bash", {"command": "cat b.py"}),
                             ("w", "Bash", {"command": "sed -i.bak 's/3/4/' b.py && echo hi > new.txt && rm a.py"}),
                             change=change)
        hunk, = got["w", "b.py", "modified"]["detail"]["hunks"]
        self.assertEqual((hunk["at"], hunk["old"], hunk["new"], hunk["above"]), (2, ["z = 3"], ["z = 4"], [[1, "bar()"]]))
        self.assertEqual(got["w", "new.txt", "created"]["detail"], {"lines": ["hi"]})
        self.assertIn(("w", "a.py", "deleted"), got)
        self.assertNotIn(("r", "b.py", "modified"), got)                     # it only names it
        self.assertIs(got["r", "b.py", "read"]["checked"], True)              # as it was before the change

    def test_a_file_sed_edits_in_place_not_looked_at_before_is_changed_not_made(self):
        # sed -i writes a new file and renames it over the old: born while the call ran, as the watcher tells it, yet
        # the same file changed (a program's command, not looked at before it ran: File activity's ProgramTest)
        cmd = "sed -i.bak 's/z = 3/z = 4/' b.py && rm b.py.bak"
        call = tool_call({"type": "tool_use", "id": "s", "name": "Bash", "input": {"command": cmd}})
        sh(cmd + " && printf 'new\\n' > c.py", self.d)
        got = ck.check([("s", call, "", False)], self.d, {}, {self.p("b.py"): "created", self.p("c.py"): "created"})
        self.assertEqual({(os.path.basename(t["path"]), t["how"], t["named"]): t["detail"] for t in got},
                         {("b.py", "modified", True): {}, ("c.py", "created", False): {"lines": ["new"]}})
        self.assertEqual(in_place("sed -i '' -e 1d a.py; printf x > c.py; sed -n 1p b.py", self.d), {self.p("a.py")})

    def test_a_file_no_call_names_changed_while_they_ran_is_a_command_s_unnamed(self):
        write(self.p("out.txt"), "made\n")
        got = self.run_calls(("s", "Bash", {"command": "make"}), ("e", "Edit", {"file_path": self.p("a.py")}),
                             watched={self.p("out.txt"): "created"})
        self.assertEqual((got["s", "out.txt", "created"]["named"], got["s", "out.txt", "created"]["detail"]),
                         (False, {"lines": ["made"]}))
        self.assertNotIn(("e", "out.txt", "created"), got)                     # an edit changes its own file only

    def test_a_file_changed_while_a_reading_command_naming_it_ran_is_not_its(self):
        # a sync (Dropbox) writes the file while a command that only reads it runs: not the command's, named or not;
        # one that may write it (a script) is credited as before
        def synced():
            write(self.p("b.py"), "bar()\nz = 9\n")
        got = self.run_calls(("r", "Bash", {"command": "ls -l b.py && curl -s http://127.0.0.1:9/x?path=b.py || true"}),
                             change=synced, watched={self.p("b.py"): "modified"})
        self.assertFalse([k for k in got if k[2] in ("created", "modified", "deleted")])
        write(self.p("b.py"), "bar()\nz = 3\n")
        got = self.run_calls(("s", "Bash", {"command": "python3 tools.py b.py"}), change=synced,
                             watched={self.p("b.py"): "modified"})
        self.assertTrue(got["s", "b.py", "modified"]["named"])

    def unnamed_of(self, command, cwd, changed):
        """The files changed while `command` ran (none of them named by it) that are taken as its: {name: how}."""
        call = tool_call({"type": "tool_use", "id": "s", "name": "Bash", "input": {"command": command}})
        for path in changed:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write(path, "made\n")
        got = ck.check([("s", call, "", False)], cwd, {}, {path: "created" for path in changed})
        return {os.path.relpath(t["path"], self.d): t["how"] for t in got if t.get("path")}

    def test_a_file_changed_in_another_project_while_a_command_ran_is_not_the_command_s(self):
        mine, theirs = self.p("mine"), self.p("theirs")                       # two worktrees, side by side
        for top in (mine, theirs):
            os.makedirs(top)
            write(os.path.join(top, ".git"), "gitdir: /elsewhere\n")
        out, built, other = os.path.join(mine, "out.txt"), os.path.join(mine, "static", "app.js"), os.path.join(theirs, "x.py")
        self.assertEqual(self.unnamed_of("make", mine, [out, other]), {"mine/out.txt": "created"})
        self.assertEqual(self.unnamed_of("cd frontend && npm run build", mine, [built, other]),   # its project's, anywhere
                         {"mine/static/app.js": "created"})
        self.assertEqual(self.unnamed_of("cd ../theirs && make", mine, [out, other]), {"theirs/x.py": "created"})
        self.assertEqual(self.unnamed_of("(cd ../theirs && make); make", mine, [out, other]),
                         {"mine/out.txt": "created", "theirs/x.py": "created"})
        self.assertEqual(self.unnamed_of("git -C ../theirs pull", mine, [out, other]),
                         {"mine/out.txt": "created", "theirs/x.py": "created"})
        self.assertEqual(self.unnamed_of(f"T={theirs}; cd $T && make", mine, [other]), {"theirs/x.py": "created"})
        self.assertEqual(self.unnamed_of("git worktree add ../theirs", mine, [other]), {"theirs/x.py": "created"})
        self.assertEqual(self.unnamed_of("ls .. && ls ../theirs/..", mine, [other]), {})   # a folder in no repository:
                                                                                         # not where it works
        self.assertEqual(self.unnamed_of("git status && ls", mine, [out]), {})           # only reads: none is its
        self.assertEqual(self.unnamed_of("cd $SOMEWHERE && make", mine, [out, other]),     # where it runs not known:
                         {"mine/out.txt": "created", "theirs/x.py": "created"})            # any change may be its
        plain = self.p("plain")                                                 # a folder in no repository: itself
        self.assertEqual(self.unnamed_of("make", plain, [os.path.join(plain, "o.txt"), other]), {"plain/o.txt": "created"})
        loose = self.p("loose.txt")                                             # one holding repositories: not theirs
        self.assertEqual(self.unnamed_of("cd .. && sqlite3 db 'select 1'", mine, [loose, out, other]), {"loose.txt": "created"})

    def test_galaxia_s_own_writes_in_its_home_are_not_a_call_s_change(self):
        home = os.path.join(self.d, "ghome")
        os.makedirs(os.path.join(home, "ag"))
        db, notes = os.path.join(home, "log.db"), os.path.join(home, "notes.txt")
        write(db, "rows\n")
        write(notes, "old\n")
        saved = os.environ.get("GALAXIA_HOME")
        os.environ["GALAXIA_HOME"] = home
        self.addCleanup(lambda: os.environ.pop("GALAXIA_HOME") if saved is None else
                        os.environ.__setitem__("GALAXIA_HOME", saved))

        def change():                                                     # Galaxia writes its database as calls run
            write(db, "rows\nmore rows\n")
            write(notes, "new\n")
        got = self.run_calls(("q", "Bash", {"command": f"sqlite3 {db} 'SELECT 1' || true"}),
                             ("w", "Bash", {"command": f"echo new > {notes}"}), change=change, watched={db: "modified"})
        self.assertEqual({k for k in got if k[1] == "context.db"}, set())       # a query names it: not an edit of it
        self.assertIn(("w", "notes.txt", "modified"), got)                     # a command that says it writes there: is


def until(test, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        got = test()
        if got:
            return got
        time.sleep(0.02)
    return test()


class WatchTest(unittest.TestCase):
    """The watcher on the system the tests run on."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = os.path.realpath(self.tmp.name)
        os.makedirs(os.path.join(self.d, ".git"))
        os.makedirs(os.path.join(self.d, "src"))
        self.w = watch.Watcher()
        self.addCleanup(self.w.close)
        self.w.watch(self.d)
        if self.w._backend() is None:
            self.skipTest("no watcher on this system")
        self.assertEqual(until(lambda: self.w.status.get(self.d) == "watched" and self.w.status[self.d]), "watched")
        time.sleep(0.2)

    def test_what_changed_and_how_it_came_out(self):
        t0 = time.time()
        write(os.path.join(self.d, "src", "new.py"), "x\n")
        write(os.path.join(self.d, ".git", "index"), "x")                       # under a hidden directory: left out
        write(os.path.join(self.d, "tmp.txt"), "x")
        os.remove(os.path.join(self.d, "tmp.txt"))                                # made and gone: left out
        os.makedirs(os.path.join(self.d, "made", "deep"))                        # a directory made while watched
        write(os.path.join(self.d, "made", "deep", "f.txt"), "x")
        new, deep = os.path.join(self.d, "src", "new.py"), os.path.join(self.d, "made", "deep", "f.txt")
        got = until(lambda: (lambda b: b if new in b and deep in b else None)(self.w.between(t0, time.time())))
        self.assertEqual(got, {new: "created", deep: "created"})
        time.sleep(0.1)
        t1 = time.time()
        with open(new, "a") as fh:
            fh.write("y\n")
        os.rename(os.path.join(self.d, "made", "deep", "f.txt"), os.path.join(self.d, "src", "g.txt"))
        g = os.path.join(self.d, "src", "g.txt")
        got = until(lambda: (lambda b: b if len(b) == 2 else None)(self.w.between(t1, time.time())))
        self.assertEqual(got.get(new), "modified")                  # though FSEvents may say created
        self.assertIn(got.get(g), ("created", "modified"))          # moved in: by inotify created; by its birth not
        self.assertNotIn(deep, got)                                 # gone: not reported (see `between`)

    def test_a_change_reported_late_from_before_the_window_is_not_in_it(self):
        old = os.path.join(self.d, "old.txt")
        write(old, "x")
        time.sleep(0.2)
        t0 = time.time()
        self.w.report(old, "created")                               # as FSEvents may: late
        self.assertEqual(self.w.between(t0, time.time()), {})

    @unittest.skipUnless(sys.platform.startswith("linux"), "inotify's walk: Linux")
    def test_a_tree_too_big_is_not_watched(self):
        saved, watch.MAX_DIRS = watch.MAX_DIRS, 3
        self.addCleanup(setattr, watch, "MAX_DIRS", saved)
        big = os.path.join(self.d, "src")
        for i in range(5):
            os.makedirs(os.path.join(big, f"d{i}"))
        w = watch.Watcher()
        self.addCleanup(w.close)
        w.watch(big)
        self.assertTrue(until(lambda: w.status[os.path.realpath(big)].startswith("too big")))

    @unittest.skipUnless(sys.platform.startswith("linux"), "inotify: Linux")
    def test_a_watcher_given_a_descriptor_past_1024_still_reports(self):
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        want = 1200
        if soft < want:
            if hard != resource.RLIM_INFINITY and hard < want:
                self.skipTest("too few file descriptors allowed")
            resource.setrlimit(resource.RLIMIT_NOFILE, (want, hard))
            self.addCleanup(resource.setrlimit, resource.RLIMIT_NOFILE, (soft, hard))
        held = []                                                   # a process holding many: a platform's sockets
        self.addCleanup(lambda: [os.close(fd) for fd in held])
        while not held or held[-1] < 1100:
            held.append(os.open(os.devnull, os.O_RDONLY))
        w = watch.Watcher()
        self.addCleanup(w.close)
        d = os.path.join(self.d, "src")
        w.watch(d)
        self.assertGreater(w.backend.fd, 1024)
        root = os.path.realpath(d)
        self.assertEqual(until(lambda: w.status.get(root) == "watched" and w.status[root]), "watched")
        t0 = time.time()
        f = os.path.join(d, "late.py")
        write(f, "x\n")
        self.assertEqual(until(lambda: w.between(t0, time.time())), {f: "created"})


class CodeModeTest(unittest.TestCase):
    """Codex's code mode: one `exec` call whose JavaScript script makes the calls that touch files."""

    def test_the_calls_a_script_makes_and_what_it_writes_out(self):
        self.assertEqual(script_calls(SCRIPT), [("exec_command", {"cmd": "printf 'one\\n' > notes.txt && printf 'two\\n' > "
                                                                       "notes.txt && cat notes.txt", "max_output_tokens": 1000})])
        patch = '// @exec: {"yield_time_ms": 10000}\nawait tools.apply_patch(`*** Begin Patch\n*** Add File: a.txt\n+hi \\`x\\`\n*** End Patch`);'
        self.assertEqual(script_calls(patch), [("apply_patch", "*** Begin Patch\n*** Add File: a.txt\n+hi `x`\n*** End Patch")])
        many = ('for (const f of ["a", "b"]) { const r = await tools.exec_command({cmd: "cat " + f}); text(r.output); }\n'
                "await tools.exec_command({ 'cmd': 'sed -n 1,5p x.py', workdir: '/w', tty: false, n: 1.5e3, list: [1, 'a'] });")
        self.assertEqual(script_calls(many), [("exec_command", None), ("exec_command", {"cmd": "sed -n 1,5p x.py", "workdir": "/w",
                                                                                       "tty": False, "n": 1500.0, "list": [1, "a"]})])
        tricky = ('const cmd = "ls"; await tools.exec_command({cmd}); mytools.exec_command({cmd: "no"});\n'
                  '// tools.exec_command({cmd: "a comment"})\nconst s = "tools.exec_command({cmd: 1})"; await tools.exec_command(`ls ${d}`);'
                  'await tools.exec_command("echo \\u00e9\\uD83D\\uDE00");')
        self.assertEqual(script_calls(tricky), [("exec_command", None), ("exec_command", None), ("exec_command", "echo \u00e9\U0001F600")])
        self.assertEqual(script_calls("text(1)"), [])

    def test_whose_output_a_script_printed_is_told_exactly_or_not_at_all(self):
        result = {"chunk_id": "7b868d", "wall_time_seconds": 0.38, "exit_code": 0, "original_token_count": 5,
                  "output": "the word is HERON\n"}            # exec_command's result, as codex 0.174.0 printed it
        out, j = result["output"], json.dumps(result, separators=(",", ":"))
        cat = 'const r = await tools.exec_command({cmd:"cat notes.txt"});\n'
        say = 'await tools.mcp__ag_apps__chat_say({text:"Reading the notes.", type:"progress_update"});\n'
        told = [
            (cat + "text(r.output);", out, {0: out}),
            (cat.rstrip(";\n") + "\ntext(r.output)", out, {0: out}),                           # no semicolons
            ('text((await tools.exec_command({cmd:"cat notes.txt"})).output)', out, {0: out}),
            (cat + "text(r);", j, {0: out}),                                                     # text's JSON.stringify
            (cat + "text(JSON.stringify(r));", j, {0: out}),
            (cat + "text(JSON.stringify(r, null, 2));", json.dumps(result, indent=2), {0: out}),
            ('const a = await tools.exec_command({cmd:"cat notes.txt", workdir:"/w"});\n'   # as Codex 0.174.0
                                                                                            # wrote it live
             "const n = ALL_TOOLS.find(x=>/notes_read/.test(x.name));\ntext(JSON.stringify({shell:a, notes:n}));",
             json.dumps({"shell": result, "notes": {"name": "n"}}, separators=(",", ":")), {0: out}),
            (say + cat + "text(r.output);", out, {1: out}),                       # chat_say prints nothing
            ("const m = " + say + cat + "text(r.output);", out, {1: out}),
            (cat + 'text(JSON.stringify({"out": r.output, code: r.exit_code}, null, 2));',
             json.dumps({"out": out, "code": 0}, indent=2), {0: out}),
            ('const a = await tools.exec_command({cmd:"cat a"});\nconst b = await tools.exec_command({cmd:"cat b"});\n'
             "text(JSON.stringify({a: a.output, b: b.output}));", '{"a":"A\\n","b":"B\\n"}', {0: "A\n", 1: "B\n"}),
            ('const a = await tools.exec_command({cmd:"cat a"});\nconst b = await tools.exec_command({cmd:"cat b"});\n'
             "text(b.output);", "B\n", {1: "B\n"}),
            (cat + "text(r.output);", j, {0: j}),                   # a cat of a JSON file: its output, not unwrapped
            (cat + 'const s = "text(x)";\ntext(r.output);', out, {0: out}),
        ]
        not_told = [
            (cat + "text(r.output);\ntext(`exit_code=${r.exit_code}`);", out + "\nexit_code=0"),   # two prints
            (cat + "if (r.exit_code === 0) text(r.output);", out),
            (cat + "if (r.exit_code === 0) { text(r.output); }", out),
            (cat + "if (!r) {} else text(r.output);", out),
            (cat + "text(r.output.trim());", out),
            (cat + 'text(r.output || "done");', out),
            (cat + "text(r.exit_code);", "0"),
            (cat + "text(JSON.stringify(r.output));", json.dumps(out)),
            ('for (const f of ["a","b"]) { const r = await tools.exec_command({cmd:"cat "+f}); text(r.output); }', "x\ny"),
            (cat + "for (const x of [1,2]) text(r.output);", "x\nx"),
            (cat + "const f = () => text(r.output);\nf();", "x"),
            ('const [a,b] = await Promise.all([tools.exec_command({cmd:"cat a"}), tools.exec_command({cmd:"cat b"})]);\n'
             "text(JSON.stringify({a,b}));", json.dumps({"a": result, "b": result})),
            (cat + 'r = {output: "x"};\ntext(r.output);', "x"),
            (cat + 'r.output = "x";\ntext(r.output);', "x"),
            (cat + 'text(JSON.stringify({r, before: load("x")}));', json.dumps({"r": result})),
            (cat + "const n = 1;\ntext(JSON.stringify({code: r.exit_code, n}));", '{"code":0,"n":1}'),
            (cat + 'notify("hi");\ntext(r.output);', out),
            (cat + "text(r.output);", "Warning: truncated output (original token count: 9)\nTotal output lines: 1\n\nx"),
            (cat + "const o = {}; text(JSON.stringify({...o, out: r.output}));", '{"out":"x"}'),
            (cat + "text(JSON.stringify({out: r.output}, (k, v) => v));", '{"out":"x"}'),
            (cat + "text(JSON.stringify({out: r.output, out: 1}));", '{"out":1}'),
            (cat + 'const k = "o"; text(JSON.stringify({[k]: r.output}));', '{"o":"x"}'),
            (cat + "text(JSON.stringify({out: r.output.trim()}));", '{"out":"x"}'),
            (cat + "text(JSON.stringify({out: r.output /* , x: 1 */}));", '{"out":"x"}'),
            (cat + "text(JSON.stringify({out: r.output}));", '{"out":null}'),
            (cat + "text(r);", '{"output":"x"}'),                                 # not a result: no time
        ]
        for script, printed, want in told:
            self.assertEqual(printed_output(script, printed), want, script)
        for script, printed in not_told:
            self.assertEqual(printed_output(script, printed), {}, script)

    def test_each_call_of_a_script_its_own_output_or_the_script_s_whole_saying_so(self):
        self.assertEqual(script_output("Script completed\nWall time 0.1 seconds\nOutput:\n\ntwo\n"), ("two\n", "completed"))
        self.assertEqual(script_output("Script failed\nWall time 0.1 seconds\nOutput:\n\nError: x")[1], "failed")
        self.assertEqual(script_output("plain"), ("plain", None))
        done = ("Script completed\nWall time 0.1 seconds\nOutput:\ntwo\n", False)
        (cid, name, inp, got), = opened_script("c1", SCRIPT, done)
        self.assertEqual((cid, name, inp["cmd"].split(" > ")[0], got), ("c1", "exec_command", "printf 'one\\n'", ("two\n", False)))
        self.assertTrue(own_output(got))
        two = opened_script("c2", 'await tools.exec_command({cmd: "ls"});\nawait tools.exec_command({cmd: "pwd"});', done)
        self.assertEqual([(i, r) for i, _, _, r in two], [("c2#1", ("two\n", False, False)), ("c2#2", ("two\n", False, False))])
        self.assertFalse(own_output(two[0][3]))                  # whose output: somewhere in the script's, not known
        said = opened_script("c6", 'await tools.mcp__ag_apps__chat_say({text: "Looking.", type: "progress_update"});\n'
                                   'const r = await tools.exec_command({cmd: "ls"});\ntext(r.output);', done)
        self.assertEqual([(i, n, r) for i, n, _, r in said], [("c6#1", "mcp__ag_apps__chat_say", ("", False)),
                                                               ("c6#2", "exec_command", ("two\n", False))])
        patch = opened_script("c7", 'await tools.apply_patch("*** Begin Patch");\nconst r = await tools.exec_command('
                                    '{cmd: "ls"});\ntext(r.output);\ntext(r.exit_code);', done)
        self.assertEqual([r for _, _, _, r in patch], [("", False), ("two\n", False, False)])   # a patch prints nothing
        failed = opened_script("c3", SCRIPT, ("Script failed\nWall time 0.1 seconds\nOutput:\n\nError: x", False))
        self.assertEqual(failed[0][3], ("", True))
        running = opened_script("c8", SCRIPT, ("Script running\nWall time 10.0 seconds\nOutput:\n\none\n", False))
        self.assertEqual(running[0][3], ("", False))
        self.assertEqual(opened_script("c4", SCRIPT), [("c4", "exec_command", script_calls(SCRIPT)[0][1], None)])
        self.assertEqual(opened_script("c5", "text(1)", done), [])


class RulesTest(unittest.TestCase):
    """rules.json: the one list of what is left out or marked (the user's choice 2: Galaxia's home, ~/.claude and
    ~/.codex left out unless a call says it writes the file)."""

    def test_what_is_left_out_always_and_what_is_marked(self):
        home = os.path.expanduser("~")
        self.assertTrue(rules.skipped(os.path.join(home, "w", ".git", "index")))
        self.assertTrue(rules.skipped(os.path.join(home, "w", "node_modules", "x", "a.js")))
        self.assertTrue(rules.skipped("/w/__pycache__/a.pyc"))
        self.assertFalse(rules.skipped("/w/src/a.py"))
        self.assertEqual(watch.skipped("/w/.venv/x/a.py"), True)
        self.assertTrue(rules.temporary("/tmp/x/a.py"))
        self.assertTrue(rules.temporary(os.path.join(tempfile.gettempdir(), "a.py")))
        self.assertFalse(rules.temporary("/w/a.py"))

    def test_galaxia_s_home_and_the_harnesses_folders_are_left_out_unless_written(self):
        home = os.path.expanduser("~")
        g = os.path.join(tempfile.gettempdir(), "a-galaxia-home")
        for path in (os.path.join(g, "log.db"), os.path.join(g, "galaxia.db"),
                     os.path.join(home, ".claude", "projects", "x", "s.jsonl"), os.path.join(home, ".codex", "a.jsonl")):
            self.assertTrue(rules.unless_written(path, g), path)
        self.assertFalse(rules.unless_written(os.path.join(home, "w", "a.py"), g))
        self.assertFalse(rules.unless_written(os.path.join(home, ".claude-not", "a"), g))


if __name__ == "__main__":
    unittest.main()
