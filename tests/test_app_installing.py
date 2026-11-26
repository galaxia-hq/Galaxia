"""application_layer/installer/installing.py: an app staged from a folder or a git URL (or by its name in Galaxia's index),
installed into the home's own folder of Galaxia's, <home>/galaxia/apps -- never <home>/apps, actor-gatherer's --
updated, uninstalled (its data/ kept unless asked): what `finding` then finds; an app's data folder, taking over once
what it kept in <home>/apps/<name>/data before; Galaxia's index; why git couldn't clone, in the user's words."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import unittest
import unittest.mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from application_layer.installer import finding, installing  # noqa: E402
from application_layer.installer.installing import InstallError  # noqa: E402

MANIFEST = textwrap.dedent('''
    name = "{name}"
    label = "Pager"
    version = "{version}"
    description = "pages you"

    [[tools]]
    name = "page"
    description = "Page the user."
    input_schema = {{ type = "object" }}
    handled_by = "panel"

    [panel]
    entry = "panel/index.html"
''')


def write_app(folder: str, name: str = "pager", version: str = "1") -> str:
    os.makedirs(os.path.join(folder, "panel"), exist_ok=True)
    with open(os.path.join(folder, "app.toml"), "w") as fh:
        fh.write(MANIFEST.format(name=name, version=version))
    with open(os.path.join(folder, "panel", "index.html"), "w") as fh:
        fh.write("<p>pager</p>")
    return folder


def git(*args: str, cwd: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


class InstallingBase(unittest.TestCase):
    """A home of the test's own, and Galaxia's index read from a file of the test's (none, until it writes one)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self._path = os.environ.pop(finding.PATH_ENV, None)
        self.addCleanup(lambda: self._path is not None and os.environ.__setitem__(finding.PATH_ENV, self._path))
        self.index = os.path.join(self.tmp, "index.toml")
        env = unittest.mock.patch.dict(os.environ, {installing.INDEX_ENV: self.index})
        env.start()
        self.addCleanup(env.stop)

    def found(self):
        return set(finding.find(self.home)[0])

    def apps(self, *rest: str) -> str:
        return os.path.join(self.home, "galaxia", "apps", *rest)


class FromAFolderTest(InstallingBase):
    def test_staged_then_installed_it_is_found_and_says_where_it_came_from(self):
        src = write_app(os.path.join(self.tmp, "src"))
        os.makedirs(os.path.join(src, "data"))                                 # its author's own files: not copied
        st = installing.stage(self.home, src)
        self.assertEqual((st.manifest.name, st.source["kind"]), ("pager", "folder"))
        self.assertFalse(os.path.exists(os.path.join(st.folder, "data")))
        self.assertNotIn("pager", self.found())                                # staged is not installed
        m = installing.install(self.home, st.id)
        self.assertEqual(m.folder, self.apps("pager"))                         # Galaxia's own folder of the home
        self.assertFalse(os.path.exists(os.path.join(self.home, "apps")))      # actor-gatherer's: untouched
        self.assertIn("pager", self.found())
        self.assertEqual(installing.source(m.folder)["source"], os.path.realpath(src))
        self.assertFalse(os.path.exists(st.folder))                            # out of staging

    def test_a_bad_manifest_is_refused_at_once_and_nothing_is_left_staged(self):
        src = write_app(os.path.join(self.tmp, "src"))
        with open(os.path.join(src, "app.toml"), "a") as fh:
            fh.write('\npanels = "x"\n')
        with self.assertRaises(InstallError) as got:
            installing.stage(self.home, src)
        self.assertIn("app.toml", str(got.exception))
        self.assertEqual(os.listdir(self.apps(installing.INCOMING)), [])

    def test_a_folder_that_is_not_an_app_or_not_there_is_refused(self):
        os.makedirs(os.path.join(self.tmp, "empty"))
        for where in (os.path.join(self.tmp, "empty"), os.path.join(self.tmp, "nope"), ""):
            with self.assertRaises(InstallError):
                installing.stage(self.home, where)

    def test_installed_twice_is_refused_but_an_update_replaces_it_keeping_its_data(self):
        src = write_app(os.path.join(self.tmp, "src"))
        m = installing.install(self.home, installing.stage(self.home, src).id)
        os.makedirs(os.path.join(m.folder, "data"))
        with open(os.path.join(m.folder, "data", "kept.txt"), "w") as fh:
            fh.write("mine")
        with open(os.path.join(m.folder, "old.txt"), "w") as fh:
            fh.write("gone after an update")
        again = installing.stage(self.home, write_app(src, version="2"))
        with self.assertRaises(InstallError):
            installing.install(self.home, again.id)
        self.assertEqual(installing.install(self.home, again.id, update=True).version, "2")
        self.assertTrue(os.path.isfile(os.path.join(m.folder, "data", "kept.txt")))
        self.assertFalse(os.path.exists(os.path.join(m.folder, "old.txt")))

    def test_an_app_in_actor_gatherer_s_folder_of_the_home_is_not_found(self):
        write_app(os.path.join(self.home, "apps", "pager"))                    # actor-gatherer's: not Galaxia's
        self.assertEqual(self.found(), {"chat", "notifications"})                 # (Galaxia's own alone: shipped)

    def test_discarded_it_is_gone_and_can_no_longer_be_installed(self):
        st = installing.stage(self.home, write_app(os.path.join(self.tmp, "src")))
        installing.discard(self.home, st.id)
        with self.assertRaises(InstallError):
            installing.install(self.home, st.id)
        with self.assertRaises(InstallError):
            installing.staged(self.home, "../../etc")


class FromGitTest(InstallingBase):
    def setUp(self):
        super().setUp()
        if shutil.which("git") is None:
            self.skipTest("no git")
        self.repo = write_app(os.path.join(self.tmp, "repo"))
        git("init", "-q", cwd=self.repo)
        git("add", ".", cwd=self.repo)
        git("commit", "-qm", "first", cwd=self.repo)
        self.url = "file://" + self.repo

    def test_cloned_at_its_newest_commit_without_its_history(self):
        st = installing.stage(self.home, self.url)
        head = git("rev-parse", "HEAD", cwd=self.repo)
        self.assertEqual(st.source, {"kind": "git", "source": self.url, "commit": head})
        self.assertFalse(os.path.exists(os.path.join(st.folder, ".git")))
        self.assertEqual(installing.latest(self.url), head)
        m = installing.install(self.home, st.id)
        self.assertEqual(installing.source(m.folder)["commit"], head)

    def test_a_url_git_cannot_clone_is_refused_with_git_s_words(self):
        with self.assertRaises(InstallError) as got:
            installing.stage(self.home, "file://" + os.path.join(self.tmp, "nowhere"))
        self.assertIn("couldn't clone", str(got.exception))
        self.assertIsNone(installing.latest("file://" + os.path.join(self.tmp, "nowhere")))

    def test_why_git_failed_says_no_network_or_no_access(self):
        url = "https://github.com/someone/galaxia-pager"
        self.assertTrue(installing.git_failed(url, "fatal: unable to access 'https://github.com/someone/galaxia-pager/'"
                                              ": Could not resolve host: github.com").startswith(f"couldn't reach {url}"))
        for said in ("fatal: could not read Username for 'https://github.com': terminal prompts disabled",
                     "remote: Repository not found.\nfatal: repository 'x' not found",
                     "git@github.com: Permission denied (publickey)."):
            self.assertTrue(installing.git_failed(url, said).startswith(f"no access to {url}"), said)
        self.assertEqual(installing.git_failed(url, "fatal: something else\n"), f"git couldn't clone {url}: fatal: "
                                                                                  "something else")

    def test_an_app_of_the_index_is_staged_by_its_name(self):
        with open(self.index, "w") as fh:
            fh.write(f'[[apps]]\nname = "pager"\nlabel = "Pager"\nsource = "{self.url}"\n')
        st = installing.stage(self.home, "pager")                              # `ag apps install pager`
        self.assertEqual((st.manifest.name, st.source["source"]), ("pager", self.url))

    def test_what_counts_as_a_git_url(self):
        self.assertEqual(installing.git_url("github.com/a/b"), "https://github.com/a/b")
        for url in ("https://example.org/a/b", "git@github.com:a/b.git", "ssh://h/a", "file:///x/y"):
            self.assertEqual(installing.git_url(url), url)
        self.assertIsNone(installing.git_url(self.repo))                       # a folder: copied, not cloned


class UninstallTest(InstallingBase):
    def test_an_installed_app_s_folder_goes_but_its_data_stays_unless_asked(self):
        src = write_app(os.path.join(self.tmp, "src"))
        m = installing.install(self.home, installing.stage(self.home, src).id)
        os.makedirs(os.path.join(m.folder, "data"))
        self.assertEqual(installing.uninstall(self.home, "pager", m.folder), "home")
        self.assertNotIn("pager", self.found())
        self.assertEqual(os.listdir(m.folder), ["data"])
        m = installing.install(self.home, installing.stage(self.home, src).id)   # back, beside its data
        self.assertTrue(os.path.isdir(os.path.join(m.folder, "data")))
        installing.uninstall(self.home, "pager", m.folder, data=True)
        self.assertFalse(os.path.exists(m.folder))

    def test_one_from_ag_apps_path_is_removed_there(self):
        path = os.path.join(self.tmp, "mine")
        write_app(os.path.join(path, "pager"))
        os.environ[finding.PATH_ENV] = path
        self.addCleanup(os.environ.pop, finding.PATH_ENV, None)
        with self.assertRaises(InstallError) as got:
            installing.uninstall(self.home, "pager", os.path.join(path, "pager"))
        self.assertIn("AG_APPS_PATH", str(got.exception))


class DataFolderTest(InstallingBase):
    def test_made_in_galaxia_s_folder_of_the_home_taking_over_what_it_kept_before_once(self):
        before = os.path.join(self.home, "apps", "pager", "data")               # where the app kept it before
        os.makedirs(os.path.join(before, "profile"))
        with open(os.path.join(before, "profile", "Cookies"), "w") as fh:
            fh.write("logins")
        os.symlink("host-123", os.path.join(before, "profile", "SingletonLock"))   # a Chrome's lock: left out
        sock = socket.socket(socket.AF_UNIX)                                     # not a file: left out
        try:
            sock.bind(os.path.join(before, "s"))
        except OSError:                                                          # (a path too long for a socket)
            pass
        got = installing.data_folder(self.home, "pager")
        sock.close()
        self.assertEqual(got, self.apps("pager", "data"))
        with open(os.path.join(got, "profile", "Cookies")) as fh:
            self.assertEqual(fh.read(), "logins")
        self.assertFalse(os.path.lexists(os.path.join(got, "profile", "SingletonLock")))
        self.assertFalse(os.path.lexists(os.path.join(got, "s")))
        self.assertTrue(os.path.lexists(os.path.join(before, "profile", "SingletonLock")))   # copied, never moved
        with open(os.path.join(before, "profile", "Cookies"), "w") as fh:                  # what actor-gatherer
            fh.write("changed there")                                                      # does there after
        installing.data_folder(self.home, "pager")
        with open(os.path.join(got, "profile", "Cookies")) as fh:
            self.assertEqual(fh.read(), "logins")                                          # once: not again

    def test_one_with_nothing_from_before_is_made_empty(self):
        self.assertEqual(os.listdir(installing.data_folder(self.home, "pager")), [])
        self.assertEqual(installing.data_path(self.home, "pager"), self.apps("pager", "data"))


class IndexTest(InstallingBase):
    def test_galaxia_s_index_lists_the_apps_a_home_starts_with_from_their_repositories(self):
        os.environ.pop(installing.INDEX_ENV)                                    # (the test's: none)
        got = installing.index()
        self.assertEqual({e["name"] for e in got},
                         {"browser", "docwriter", "files", "latex", "notes", "paper_news", "slack", "terminal"})
        for e in got:
            self.assertEqual(e["source"], f"https://github.com/szeighami/galaxia-{e['name'].replace('_', '-')}")
            self.assertTrue(e["default"] and e["label"] and e["description"], e)

    def test_one_named_instead_or_none(self):
        with open(self.index, "w") as fh:
            fh.write('[[apps]]\nname = "pager"\nsource = "file:///x"\ndefault = true\n\n[[apps]]\nname = "other"\n'
                     'source = "file:///y"\nneeds = "a Mac"\n')
        self.assertEqual(installing.index(), [
            {"name": "pager", "label": "pager", "description": "", "source": "file:///x", "default": True, "needs": ""},
            {"name": "other", "label": "other", "description": "", "source": "file:///y", "default": False,
             "needs": "a Mac"}])
        os.environ[installing.INDEX_ENV] = ""
        self.assertEqual(installing.index(), [])


if __name__ == "__main__":
    unittest.main()
