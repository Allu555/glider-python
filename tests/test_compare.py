"""The comparison with Windows' own recogniser. Nothing here listens or sends."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import compare
from glide import store


class FakeWindows:
    def __init__(self, text="Open YouTube.", error=None):
        self.open, self.text, self.error = threading.Event(), text, error

    def listen(self):
        self.open.set()
        if self.error:
            raise self.error
        return self.text


class FakeGlide:
    def record(self, until):
        until.wait(2)
        return []

    def understand(self, frames):
        return "Open Gmail.", 0.4


class Compare(unittest.TestCase):
    def run_with(self, answers, on=True, windows=FakeWindows):
        answers, made = iter(answers), []
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(store, "FOLDER", Path(folder)), \
                mock.patch.object(compare, "allowed", lambda: on), mock.patch("builtins.print") as shown:
            rows = compare.main(lambda q: next(answers), FakeGlide, lambda: made.append(1) or windows())
        return rows, made, " ".join(str(c.args[0]) for c in shown.call_args_list if c.args)

    def test_without_a_yes_or_the_setting_nothing_listens(self):
        self.assertEqual(self.run_with([""])[:2], (None, []))
        rows, made, said = self.run_with(["yes"], on=False)
        self.assertEqual((rows, made), (None, []))
        self.assertIn("Online speech recognition", said)

    def test_both_are_judged_on_the_same_reading(self):
        rows, _, _ = self.run_with(["YES", "", "", "stop"])
        self.assertEqual([(r["said"], r["glide_ok"], r["windows_ok"]) for r in rows],
                         [("open YouTube", False, True), ("open Gmail", True, False)])

    def test_a_refusal_ends_it_kindly(self):
        error = OSError("no")
        error.winerror = compare.NOT_ALLOWED
        rows, _, said = self.run_with(["yes", ""], windows=lambda: FakeWindows(error=error))
        self.assertEqual(rows, [])
        self.assertIn("is off", said)

    def test_small_differences_are_not_called_a_win(self):
        row = {"said": "x", "glide_s": 1, "windows_s": 1}
        rows = [{**row, "glide_ok": i < 5, "windows_ok": i < 6} for i in range(10)]
        self.assertIn("Too close", compare.table(rows))
        self.assertIn("Windows understood you better", compare.table([{**r, "glide_ok": False} for r in rows]))


if __name__ == "__main__":
    unittest.main()
