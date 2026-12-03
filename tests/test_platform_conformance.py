"""The platform conformance suite (tests/platform_conformance/), one test per part of the platform: its scenarios run
against the server GALAXIA_TEST_PLATFORM names ("python", the default; "ts", the TypeScript platform once it is built)
on a platform of their own, and what each saw compared with what the Python server answered when it was recorded."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from platform_conformance.session import PARTS, compare, platform_named, run  # noqa: E402

PLATFORM = os.environ.get("GALAXIA_TEST_PLATFORM") or "python"


class ConformanceTest(unittest.TestCase):
    def check(self, part: str) -> None:
        why = platform_named(PLATFORM)
        if why:
            self.skipTest(why)
        diffs = compare(part, run(part, PLATFORM))
        self.assertFalse(diffs, f"{part}: what the {PLATFORM} platform answers is not what was recorded:\n  "
                         + "\n  ".join(diffs))


for _part in PARTS:
    setattr(ConformanceTest, f"test_{_part}", lambda self, part=_part: self.check(part))


class SortedTest(unittest.TestCase):
    def test_every_test_of_the_python_server_is_sorted_and_marked(self):
        from platform_conformance import sorted as sorting
        self.assertEqual(sorting.check(), [])


class RecordedTest(unittest.TestCase):
    def test_every_part_has_its_scenarios_recorded(self):
        from platform_conformance.session import recorded, scenarios
        for part in PARTS:
            with self.subTest(part):
                self.assertEqual(sorted(recorded(part)), sorted(name for name, _ in scenarios(part)))


if __name__ == "__main__":
    unittest.main()
