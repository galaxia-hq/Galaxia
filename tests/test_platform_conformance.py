"""The platform conformance suite (tests/platform_conformance/), one test per part of the platform: its scenarios run
against the platform (skipped where it is not built) on a platform of their own, and what each saw compared with what
was recorded -- the TypeScript platform's answers since step 15b's step 3 (the Python server's before)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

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
