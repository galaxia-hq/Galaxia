"""A terminal's first message never typed into a menu, a dialog, or a screen that does not say (runner.py's
`_first_message`, the terminal driver's `at_box` and `watch_ready`), on harnesses' starts as recorded live: Codex 0.169.1
offering its update, its screen cleared to draw the menu again when its terminal's size changed (codex 2026-12-07: the
message's Enter, typed then, picked "Update now" and updated the user's Codex), and the empty composer it draws for a
moment between two of its screens; Claude Code 2.1.337's folder-trust question, drawn again at each size."""

import io
import json
import os
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
from galaxia.agents.execution.harnesses.base import Box  # noqa: E402
from galaxia.agents.execution.runtime import runner  # noqa: E402
from galaxia.agents.execution.runtime.drivers import terminal  # noqa: E402
from galaxia.agents.execution.runtime.errors import NotAtBox  # noqa: E402
from galaxia.agents.model.ports import ToolServer  # noqa: E402
from galaxia.utils.terminal.screen import Screen  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "galaxia", "agents", "execution",
                        "harnesses")
TOOLS = [ToolServer("ag-apps", "http://127.0.0.1:9/mcp/0123456789abcdef")]


def recorded(name):
    """A harness's start as recorded live (<harness>/tests/menus/<name>.json: each event ["size", t, cols, rows],
    ["out", t, what it printed, latin-1] or ["keys", t, what was typed])."""
    with open(os.path.join(FIXTURES, name.split("-")[0], "tests", "menus", name + ".json"), encoding="utf-8") as fh:
        return json.load(fh)["events"]


def term(harness, cols=120, rows=32):
    t = terminal.Terminal(0, -1, io.StringIO(), cols=cols, rows=rows)
    t.harness, t.group, t.session_id = harness, "g", "s1"
    return t


def play(t, events, gap=0.0):
    """`events` as its reader takes them (`take`): each piece printed, the screen made each size -- `gap` seconds
    between two pieces, as a reader across a link gets them. -> each piece's screen, as `box` read it."""
    seen = []
    for kind, _at, *rest in events:
        if kind == "size":
            t.sized(*rest)
        elif kind == "out":
            t.take(rest[0].encode("latin-1"))
            seen.append(t.box())
            time.sleep(gap)
    return seen


def first(events, harness, shows, start=0):
    """Where in `events`, from `start`, a screen they draw first shows `shows`: True for a box blank ("cleared"), else
    a Box -- read on a terminal of its own, from the first event on."""
    for i in range(start, len(events)):
        if events[i][0] != "out":
            continue
        t = term(harness)
        play(t, events[:i + 1])
        with t.screen_lock:
            blank = not any(line.strip() for line in t.screen.lines())
        if (blank if shows is True else t.box() == shows):
            return i
    raise AssertionError(f"no {shows} in them")


def at_box(t, harness):
    """`at_box` looked at once (BOX_SETTLE 0): False/True/None, or the NotAtBox it raises."""
    with mock.patch.object(terminal, "BOX_SETTLE", 0):
        try:
            return t.at_box(SimpleNamespace(harness=harness, group="g", id="s1"))
        except NotAtBox as exc:
            return exc


class Waiting:
    """A runner's `_first_message` on the terminal `t` (its tools never listed), on a thread of its own: what it
    pastes kept in `pasted`. Its waits made short: READY_SECONDS 0.3, TOOLS_WAIT 0.3, BOX_POLL 0.02."""

    def __init__(self, t, harness, tools=TOOLS):
        self.t, self.pasted = t, []
        t.paste = lambda text, clear=False: self.pasted.append((text, clear))
        row = SimpleNamespace(harness=harness, group="g", id="s1", session=lambda: "s1")
        self.runner = SimpleNamespace(terminal=t, lock=threading.Lock(), row=lambda: row,
                                      registry=SimpleNamespace(contributions=SimpleNamespace(listed=lambda s, x: None)))
        self.patches = [mock.patch.object(terminal, "READY_SECONDS", 0.3), mock.patch.object(runner, "TOOLS_WAIT", 0.3),
                        mock.patch.object(runner, "BOX_POLL", 0.02), mock.patch.object(terminal, "BOX_SETTLE", 0.05)]
        for p in self.patches:
            p.start()
        self.thread = threading.Thread(target=runner.Runner._first_message, args=(self.runner, t, "hello", tools),
                                       daemon=True)
        self.thread.start()

    def stop(self):
        self.t.exited = 0
        self.thread.join(timeout=5)
        for p in self.patches:
            p.stop()


class ScreenTest(unittest.TestCase):
    """A synchronized update (mode 2026) as the screen keeps it: a frame half drawn until it ends."""

    def test_drawing_until_it_ends(self):
        s = Screen(20, 5)
        self.assertFalse(s.drawing())
        s.feed(b"\x1b[?2026h\x1b[1;1H\x1b[J")
        self.assertTrue(s.drawing())
        s.feed(b"\x1b[?2026h")                                   # again: from the first
        self.assertTrue(s.drawing())
        s.feed(b"hi\x1b[?2026l")
        self.assertFalse(s.drawing())

    def test_one_left_open_is_shown(self):
        s = Screen(20, 5)
        s.feed(b"\x1b[?2026h")
        self.assertFalse(s.drawing(most=0))


class AtBoxTest(unittest.TestCase):
    """What a message typed now would go into, on each piece of a recorded start."""

    def test_codex_s_update_menu_drawn_again_at_a_new_size(self):
        t = term("codex")
        events = recorded("codex-update-resize")
        cut = next(i for i, e in enumerate(events) if e[0] == "size" and e[1] > 0)
        boxes = play(t, events[:cut])
        self.assertIn(Box.EMPTY, boxes)                          # its composer a moment, as it starts
        self.assertEqual(boxes[-1], Box.AWAY)                    # then its update menu
        self.assertEqual(t.shown["title"], "Update available · 0.169.1 → 0.174.0")
        steps = []
        for e in events[cut:]:                                   # made 140x40: its screen cleared, the menu drawn again
            play(t, [e])
            if e[0] == "out":
                with t.screen_lock:
                    blank = not any(line.strip() for line in t.screen.lines())
                steps.append((blank, t.drawing(), at_box(t, "codex")))
        self.assertIn((True, True), [(blank, drawing) for blank, drawing, _ in steps])   # the moment that typed it in
        for _blank, _drawing, got in steps:
            self.assertIsInstance(got, NotAtBox)                 # never its box: blank, half drawn, or the menu
        self.assertIn("dialog, menu or question", str(steps[-1][2]))

    def test_a_blank_screen_is_not_its_box(self):
        t = term("codex")
        got = at_box(t, "codex")
        self.assertIsInstance(got, NotAtBox)
        self.assertIn("has not drawn its message box yet", str(got))

    def test_a_screen_that_cannot_be_read_is_refused(self):
        t = term("codex")
        t.screen = None
        got = at_box(t, "codex")
        self.assertIsInstance(got, NotAtBox)
        self.assertIn("could not be read", str(got))

    def test_a_harness_with_no_rule_for_its_box_does_not_say(self):
        self.assertIsNone(at_box(term("pi"), "pi"))

    def test_claude_code_s_trust_question_drawn_again_at_each_size(self):
        t = term("claude")
        seen = []
        for e in recorded("claude-trust-resize"):
            play(t, [e])
            if e[0] == "out":
                seen.append(at_box(t, "claude"))
        for got in seen:
            self.assertIsInstance(got, NotAtBox)
        self.assertEqual(t.shown["options"], ["No, exit", "Yes, I trust this folder"])


class ReadyTest(unittest.TestCase):
    """`watch_ready`: its box counted from when it was seen, read before it is said."""

    def test_a_menu_after_a_composer_seen_long_ago(self):
        t = term("codex")
        events = recorded("codex-update-resize")
        cleared = first(events, "codex", True, first(events, "codex", Box.EMPTY))
        play(t, events[:cleared])                                # its composer, as long as it shows
        t.watch_ready()
        t.box_seen -= 10                                         # seen long ago, nothing read since
        play(t, [e for e in events[cleared:] if e[1] < 1])       # then its update menu
        t.watch_ready()
        self.assertFalse(t.ready)
        self.assertEqual(t.box_seen, 0.0)


class FirstMessageTest(unittest.TestCase):
    """Its first message, typed only once its harness has started and its box has the keys."""

    def waiting(self, harness):
        t = term(harness)
        w = Waiting(t, harness)
        self.addCleanup(w.stop)
        return t, w

    def test_not_into_codex_s_update_menu_drawn_again(self):
        t, w = self.waiting("codex")
        events = recorded("codex-update-resize")
        cut = next(i for i, e in enumerate(events) if e[0] == "size" and e[1] > 0)
        play(t, events[:cut])
        time.sleep(0.8)                                          # past TOOLS_WAIT and READY_SECONDS at its menu
        play(t, events[cut:], gap=0.15)                          # made another size: cleared, the menu again, as a link
        time.sleep(0.5)                                          #   brings it, a piece at a time
        self.assertEqual(w.pasted, [])

    def test_not_into_the_screen_after_codex_s_composer_of_a_moment(self):
        t, w = self.waiting("codex")
        events = recorded("codex-skip-next")
        keys = next(i for i, e in enumerate(events) if e[0] == "keys")
        play(t, events[:keys])                                   # its update menu
        time.sleep(0.8)
        composer = first(events, "codex", Box.EMPTY, keys)
        play(t, events[keys:composer + 1])                       # "Skip": its composer, empty, with the keys
        time.sleep(0.1)                                          #   a moment (3 ms when recorded)
        play(t, events[composer + 1:])                           # then its next screen (signing in)
        time.sleep(0.8)
        self.assertEqual(w.pasted, [])

    def test_typed_once_its_composer_stays(self):
        t, w = self.waiting("codex")
        events = recorded("codex-skip-next")
        keys = next(i for i, e in enumerate(events) if e[0] == "keys")
        play(t, events[:keys])
        time.sleep(0.5)
        composer = first(events, "codex", Box.EMPTY, keys)
        play(t, events[keys:composer + 1])                       # its composer, staying
        deadline = time.time() + 5
        while not w.pasted and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(w.pasted, [("hello", False)])
        self.assertTrue(t.ready)

    def test_not_into_claude_code_s_trust_question(self):
        t, w = self.waiting("claude")
        events = recorded("claude-trust-resize")
        play(t, events[:3])
        time.sleep(0.8)
        play(t, events[3:], gap=0.1)
        time.sleep(0.5)
        self.assertEqual(w.pasted, [])

    def test_a_harness_with_no_rule_for_its_box_as_before(self):
        t, w = self.waiting("pi")                                # its screen says nothing: typed once its tools are
        deadline = time.time() + 5                               # there, or TOOLS_WAIT on
        while not w.pasted and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(w.pasted, [("hello", False)])


if __name__ == "__main__":
    unittest.main()
