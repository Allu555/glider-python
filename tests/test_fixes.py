"""Full screen, tabs, YouTube, unclear recordings, language: from the log of 25 December."""
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from glide import desktop, panels, store, voice
from glide.commands import parse
from glide.talk import worth_acting_on
from tests.test_app import worker
from tests.test_engine import make


class Said(unittest.TestCase):
    def test_full_screen_however_it_is_said(self):
        for text in ("Make it full screen.", "full screen", "go full screen", "put the video in full screen"):
            self.assertEqual(parse(text), [("fullscreen", "")], text)
        self.assertEqual(parse("Make it full screen, show numbers."), [("fullscreen", ""), ("numbers", "")])
        self.assertTrue(worth_acting_on("Make it full screen.", False, playing=True))

    def test_tabs(self):
        for text, step in (("Close number two.", ("close_tab", "2")), ("go to tab three", ("tab", "3")),
                           ("close the last tab", ("close_tab", "-1")), ("next tab", ("key", "ctrl+tab")), ("close tab", ("key", "ctrl+w"))):
            self.assertEqual(parse(text), [step], text)

    def test_inside_a_video(self):
        for text, what in (("skip thirty seconds", "+30"), ("go back 10 seconds", "-10"), ("fast forward two minutes", "+120"),
                           ("skip the ad", "ad"), ("turn on captions", "captions")):
            self.assertEqual(parse(text), [("video", what)], text)
        self.assertEqual(parse("go back"), [("key", "alt+left")])

    def test_a_video_cannot_like_itself(self):
        self.assertFalse(worth_acting_on("Like this video.", False, playing=True))
        self.assertTrue(worth_acting_on("Like this video.", False, playing=False))
        self.assertFalse(worth_acting_on("Close tab two.", False, playing=True))


class Done(unittest.TestCase):
    def test_close_with_the_name_in_the_wrong_place(self):
        engine, desktop, ui = make()
        closed = []
        desktop.close = lambda name: closed.append(name) or name == "youtube"
        engine.handle("YouTube, close to you.")
        self.assertIn("youtube", ui.said[-1])
        engine.handle("yes")
        self.assertEqual(closed, ["to you", "youtube"])

    def test_a_tab_that_is_not_there(self):
        engine, desktop, ui = make()
        desktop.tab = lambda number, close: 2
        engine.handle("close tab five")
        self.assertIn("only 2 tabs", ui.said[-1])

    def test_the_wrong_tab_is_never_closed(self):
        d = desktop.Desktop.__new__(desktop.Desktop)
        d.target, d.eyes, d.stopped, keys = 7, types.SimpleNamespace(page=1), types.SimpleNamespace(is_set=lambda: False), []
        d.elements = lambda: [{"name": n, "type": "TabItem", "box": (x, 5, x + 50, 30), "found": n} for x, n in ((100, "two"), (0, "one"))]
        d.key = lambda combo: keys.append(combo)
        with mock.patch.object(desktop, "browser") as web, mock.patch.object(desktop, "windows", return_value=[7]), \
                mock.patch.object(desktop, "usable", return_value=True), mock.patch.object(desktop, "auto"), \
                mock.patch.object(desktop.win32gui, "GetWindowRect", return_value=(0, 0, 9, 9)), mock.patch.object(desktop.time, "sleep"):
            web.browsers.return_value, web.selected.return_value = [7], False
            self.assertIsNone(d.tab(2, close=True))
            self.assertEqual(keys, [])
            web.selected.return_value = True
            self.assertEqual((d.tab(2, close=True), keys), ("two", ["ctrl+w"]))

    def test_video_keys(self):
        engine, desktop, ui = make()
        engine.handle("skip 30 seconds")
        self.assertEqual(desktop.done, [])                      # no video in front
        desktop.title = lambda: "Song - YouTube"
        engine.handle("skip 30 seconds")
        self.assertEqual(desktop.done, [("key", "l")] * 3)
        desktop.writing = lambda: True
        engine.handle("captions")
        self.assertEqual(len(desktop.done), 3)                  # not typed into the search box
        self.assertIn("search box", ui.said[-1])

    def test_a_like_is_not_taken_back(self):
        engine, desktop, ui = make(names=("like this video along with 5 others",))
        desktop.title, desktop.pressed = lambda: "Song - YouTube", lambda e: True
        engine.handle("like this video")
        self.assertEqual(desktop.done, [])

    def test_a_request_over_music_is_never_ignored_silently(self):
        w = worker("give me the big one now", "give me the big one now")
        w.engine.playing = True
        w._converse()
        w._converse()
        self.assertEqual(sum("not sure it was you" in str(s) for s in w.signals.status.seen), 2)


class Recordings(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        change = mock.patch.object(store, "FOLDER", Path(self.folder.name))
        change.start()
        self.addCleanup(change.stop)

    def test_kept_explained_and_forgotten(self):
        for n in range(3):
            store.add_unclear(np.zeros(1600, np.float32), f"heard {n}")
        first = store.unclear()[0]
        store.explain_unclear(first, "open gmail")
        self.assertEqual(store.unclear()[0]["meant"], "open gmail")
        store.forget_unclear(store.unclear()[1])
        self.assertEqual(len(list(store.path("unclear").iterdir())), 2)
        store.forget_unclear()
        self.assertEqual((store.unclear(), list(store.path("unclear").iterdir())), ([], []))

    def test_old_and_too_many_go_but_explained_ones_stay(self):
        with mock.patch.object(store, "KEEP_SOUNDS", 2):
            for n in range(3):
                store.add_unclear(np.zeros(160, np.float32), str(n))
                if n == 0:
                    store.explain_unclear(store.unclear()[0], "pause")
            store.add_unclear(np.zeros(160, np.float32), "3")
        self.assertEqual([i["heard"] for i in store.unclear()], ["0", "2", "3"])
        items = store.unclear()
        items[1]["when"] -= 15 * 86400
        store.save_unclear(items)
        store.add_unclear(np.zeros(160, np.float32), "4")
        self.assertEqual([i["heard"] for i in store.unclear()], ["0", "3", "4"])

    def test_only_with_the_setting_and_not_over_music(self):
        for on, playing, kept in ((True, False, 1), (False, False, 0), (True, True, 0)):
            store.forget_unclear()
            w = worker("so many clouds up there")
            w.ears.raw, w.save_unclear, w.engine.playing = np.zeros(1600, np.float32), on, playing
            with mock.patch("glide.app.sound.playing", return_value=False):
                w._converse()
            self.assertEqual(len(store.unclear()), kept)

    def test_what_may_be_learnt(self):
        self.assertTrue(panels.worth_learning("so many clouds", "open gmail"))
        self.assertFalse(panels.worth_learning("open calculator", "open gmail"))        # a real command keeps its meaning
        self.assertFalse(panels.worth_learning("so many clouds", "shut down the computer now please delete"))


class Language(unittest.TestCase):
    def chance(self, **chances):
        e = voice.Ears.__new__(voice.Ears)
        e.detector = types.SimpleNamespace(transcribe=lambda audio, beam_size: (None, types.SimpleNamespace(all_language_probs=list(chances.items()))))
        return e._english_chance(None)

    def test_an_accent_is_still_english(self):
        self.assertGreaterEqual(self.chance(en=0.36, ko=0.2, ml=0.02), 0.5)
        self.assertLess(self.chance(en=0.30, hi=0.25, ml=0.06, ta=0.24), 0.5)
        self.assertLess(self.chance(en=0.11, ko=0.4), 0.5)


if __name__ == "__main__":
    unittest.main()
