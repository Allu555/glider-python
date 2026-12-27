import tempfile
import unittest
from pathlib import Path

import numpy as np

import teach
from glide import store


class Ears:
    level, clipped = 0.5, 0.0

    def __init__(self, heard):
        self.heard = iter(heard)

    def flush(self):
        pass

    def listen(self, *a, **k):
        self.raw = np.zeros(160, np.float32)
        return next(self.heard)


class Teaching(unittest.TestCase):
    def test_learns_only_what_cannot_take_over_a_command(self):
        old, store.FOLDER = store.FOLDER, Path(tempfile.mkdtemp())
        try:
            first = list(teach.PHRASES)
            first[0] = "Open you tube."              # the same words
            first[2] = "What dime is it"             # learnt
            first[7] = "open paint"                  # itself a command: must not be learnt
            second = list(teach.PHRASES)
            second[2] = "what dime is it"
            teach.main(Ears(first + second), ask=lambda prompt: "")
            self.assertEqual(store.corrected("What dime is it?"), "what time is it")
            self.assertEqual(store.corrected("open paint"), "open paint")
        finally:
            store.FOLDER = old

    def test_second_practice_runs_through(self):
        old, store.FOLDER = store.FOLDER, Path(tempfile.mkdtemp())
        try:
            ears = Ears(teach.MORE * 2 + teach.MALAYALAM)
            ears._english_chance = lambda audio: 0.2
            teach.main(ears, ask=lambda prompt: "", phrases=teach.MORE, mark="more-")
            folder = store.path("voice")
            self.assertTrue((folder / "more-results.json").exists())
            self.assertEqual(len(list(folder.glob("*.wav"))), len(teach.MORE) * 2 + len(teach.MALAYALAM))
            self.assertEqual([p for p in teach.MORE if teach.words(p) != teach.words(p + ".")], [])
            self.assertEqual(teach.words("Remind me at 5 p.m."), teach.words("remind me at five pm"))
        finally:
            store.FOLDER = old
