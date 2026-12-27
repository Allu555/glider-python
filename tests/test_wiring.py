"""The engine must only call things the real desktop has (the tests otherwise use a fake one)."""
import re
import unittest
from pathlib import Path

from glide.desktop import Desktop


class Wiring(unittest.TestCase):
    def test_every_desktop_call_exists(self):
        folder = Path(__file__).parents[1] / "glide"
        source = "".join((folder / f).read_text(encoding="utf-8") for f in ("engine.py", "skills.py"))
        for name in set(re.findall(r"desktop\.(\w+)", source)) - {"py"}:
            self.assertTrue(hasattr(Desktop, name), name)


if __name__ == "__main__":
    unittest.main()
