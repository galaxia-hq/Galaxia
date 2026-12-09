"""The platform conformance suite (tests/platform_conformance/), one test per part of the platform: its scenarios run
against the platform (skipped where it is not built) on a platform of their own, and what each saw compared with what
was recorded -- the TypeScript platform's answers since step 15b's step 3 (the Python server's before)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
from platform_conformance.session import PARTS, compare, platform_named, run  # noqa: E402

PLATFORM = "ts"


class ConformanceTest(unittest.TestCase):
    def check(self, part: str) -> None:
        why = platform_named(PLATFORM)
        if why:
            self.skipTest(why)
        later: list = []
        diffs = compare(part, run(part, PLATFORM), not_here_yet=later)
        self.assertFalse(diffs, f"{part}: what the {PLATFORM} platform answers is not what was recorded:\n  "
                         + "\n  ".join(diffs))
        if later:
            print(f"\n{part}: {len(later)} not here yet on the {PLATFORM} platform", file=sys.stderr)


for _part in PARTS:
    setattr(ConformanceTest, f"test_{_part}", lambda self, part=_part: self.check(part))


class RecordedTest(unittest.TestCase):
    def test_every_part_has_its_scenarios_recorded(self):
        from platform_conformance.session import recorded, scenarios
        for part in PARTS:
            with self.subTest(part):
                self.assertEqual(sorted(recorded(part)), sorted(name for name, _ in scenarios(part)))


if __name__ == "__main__":
    unittest.main()


class NormaliseTest(unittest.TestCase):
    """What differs from run to run made the same placeholder wherever it is said (platform_conformance/normalise.py)."""

    @staticmethod
    def answers(request: str) -> list:
        """The answers of installer/an_agent_asks that name an agent's install request, its id as the platform made it:
        the request waiting (its `id`), then answered twice, the second refused with its id in the message."""
        return [{"body": {"waiting": {"id": request, "args": {"id": "4f2c09b1aa"}}}},
                {"value": {"id": request}},
                {"status": 404, "message": f"{request}: no request waiting"}]

    def test_an_id_made_of_digits_alone_is_the_same_placeholder_in_a_message(self):
        from platform_conformance.normalise import Norm, same
        # 12 hexadecimal digits made at random are digits alone about 1 time in 280 ((10/16)**12): the `id` rule takes
        # such an id, the message's text has to say it the same
        lettered, digits = Norm().value(self.answers("45172737843a")), Norm().value(self.answers("451727378435"))
        self.assertIsNone(same(lettered, digits))
        self.assertEqual(digits[2]["message"], digits[0]["body"]["waiting"]["id"] + ": no request waiting")

    def test_a_long_number_in_text_that_is_no_id_is_left_as_it_is(self):
        from platform_conformance.normalise import Norm
        n = Norm()
        n.value({"id": "451727378435"})
        self.assertEqual(n.value({"file": "chat-1790874000123.json"}), {"file": "chat-1790874000123.json"})


class NormaliseTest(unittest.TestCase):
    def test_an_instance_s_id_of_digits_alone_is_an_id_wherever_it_is(self):
        """An app instance's id (16 hexadecimal digits) that by chance has no letter: "<id:N>" as an `id` and in text,
        as one with a letter is -- not "<hex:N>" as an `id` alone (37.3a: the gateway part's flake, `usable[0].id`)."""
        from platform_conformance.normalise import Norm
        got = Norm().value({"usable": [{"id": "1234567890123456"}], "said": "instance 1234567890123456",
                            "other": {"id": "0123456789abcdef"}})
        self.assertEqual(got, {"usable": [{"id": "<id:1>"}], "said": "instance <id:1>", "other": {"id": "<id:2>"}})
        self.assertEqual(Norm().value({"id": "123456789012"}), {"id": "<hex:1>"})      # a notice's, digits alone
