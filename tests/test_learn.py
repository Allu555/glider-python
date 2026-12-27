"""Training on your voice: what is used, and that a worse result is never installed."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from glide import learn, store, voice


class Install(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        for change in (mock.patch.object(store, "FOLDER", Path(self.folder.name)), mock.patch.object(learn, "ready_to_train"),
                       mock.patch.object(learn, "recordings", lambda: [(t, "x", None) for t in (1, 2) for _ in range(20)]),
                       mock.patch("builtins.print")):
            change.start()
            self.addCleanup(change.stop)

    def run_with(self, *scores):
        scores = iter(scores)

        def made(*what):
            Path(what[-1]).mkdir()
            (Path(what[-1]) / "model.bin").write_text("new")
        with mock.patch.object(learn, "score", lambda *a: next(scores)), mock.patch.object(learn, "_run", made):
            return learn.everything()

    def test_only_a_better_one_is_used(self):
        old = {"right": 27, "of": 34, "english": 98, "noise": 0, "malayalam": 6}
        no_malayalam = {**old, "right": 34, "malayalam": 3}
        better, noisy, forgets = {**old, "right": 32}, {**old, "right": 32, "noise": 4}, {**old, "right": 33, "english": 80}
        mine = store.path("my-voice")
        for trial, final in ((old, old), (noisy, noisy), (forgets, forgets), (no_malayalam, no_malayalam), (better, noisy)):
            self.assertFalse(self.run_with(old, trial, final))
            self.assertEqual((mine.exists(), store.path("new-voice").exists(), store.path("trial-voice").exists()), (False,) * 3)
        self.assertTrue(self.run_with(old, better, better))
        self.assertEqual(voice.my_model(), str(mine))
        store.put("my_voice", False)
        self.assertEqual(voice.my_model(), "small")
        self.assertFalse(self.run_with(old, noisy, noisy))          # a bad second training leaves the good one alone
        self.assertTrue((mine / "model.bin").exists())


class SecondOpinion(unittest.TestCase):
    def test_the_ordinary_one_decides_when_the_trained_one_is_not_sure(self):
        from types import SimpleNamespace as Part
        for sure, expected in ((-0.05, "Open Gmail."), (-0.9, "")):
            ears = voice.Ears.__new__(voice.Ears)
            ears.level, ears.plain = 0.6, "ordinary"
            ears._segments = lambda audio, model=None: [] if model else [Part(text=" Open Gmail.", avg_logprob=sure, no_speech_prob=0.1)]
            self.assertEqual(ears.transcribe(None), expected)


class Material(unittest.TestCase):
    def test_noise_and_variations_are_sound(self):
        rng = np.random.default_rng(0)
        voices = [np.sin(np.arange(8000) / 9).astype(np.float32)]
        for audio in [learn.room(rng, voices) for _ in range(20)] + [learn.varied(voices[0], rng) for _ in range(5)]:
            self.assertTrue(np.isfinite(audio).all() and 0 < np.abs(audio).max() <= 1)

    def test_written_as_the_recogniser_would(self):
        self.assertEqual([learn.written("what time is it"), learn.written("open YouTube")], ["What time is it?", "Open YouTube."])


if __name__ == "__main__":
    unittest.main()
