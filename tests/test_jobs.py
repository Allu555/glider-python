"""Several things asked in one sentence."""
import unittest

from glide.commands import parse
from glide.jobs import begun
from tests.test_engine import make


class Split(unittest.TestCase):
    def test_each_part(self):
        for text, steps in (
                ("open YouTube, find a cooking video and play it", [("play", "cooking video")]),
                ("open YouTube and search for lofi music and play the second one", [("search", "youtube:lofi music"), ("play", "#2")]),
                ("open youtube and play a cooking video and make it full screen after that turn the volume down",
                 [("play", "cooking video"), ("fullscreen", ""), ("key", "volume down")]),
                ("open notepad and type hello world and save it", [("open", "notepad"), ("type", "hello world"), ("key", "ctrl+s")]),
                ("open notepad, write a short poem about rain, then maximize it",
                 [("write", "notepad|text|a short poem about rain"), ("window", "maximize:")]),
                ("go to wikipedia and search for Kerala", [("search", "wikipedia:kerala")]),
                ("open youtube wait five seconds and scroll down", [("open", "youtube"), ("wait", "5"), ("scroll", "down")])):
            self.assertEqual(parse(text), steps, text)

    def test_one_thing_stays_one_thing(self):
        for text in ("play sit down and make it rain", "play stop and stare", "play go your own way", "search bread and butter pudding",
                     "type open the door and close the window", "search for how to make tea"):
            self.assertEqual(len(parse(text)), 1, text)

    def test_private_and_final_things_are_not_slipped_in(self):
        for text in ("open youtube and lock the computer", "open youtube and delete my history", "find x and save it"):
            self.assertFalse({a for a, _ in parse(text)} & {"lock", "off", "forget_all", "search"}, text)

    def test_worth_listening_longer(self):
        self.assertTrue(begun("Open YouTube, find a cooking video"))
        for text in ("Open YouTube", "I went out and played football", "play go your own way"):
            self.assertFalse(begun(text), text)


class Done(unittest.TestCase):
    def job(self, arrives=True, plays=True):
        engine, desktop, ui = make()
        told, waited = [], []
        engine.ui_step = told.append
        desktop.play = lambda what: desktop.done.append(("play", what)) or plays
        desktop.title = lambda: "x - YouTube"
        desktop.wait_for = lambda what, before="": waited.append(what) or arrives
        engine.handle("play despacito and make it full screen and scroll down")
        return desktop.done, told, waited, ui.said, engine

    def test_waits_for_the_page_between_steps(self):
        done, told, waited, _, _ = self.job()
        self.assertEqual([d[0] for d in done], ["play", "key", "scroll"])
        self.assertEqual(waited, ["video"])
        self.assertEqual([t[:11] for t in told], ["Step 1 of 3", "Step 2 of 3", "Step 3 of 3"])

    def test_stops_and_says_so_when_the_page_does_not_come(self):
        done, _, _, said, engine = self.job(arrives=False)
        self.assertEqual([d[0] for d in done], ["play"])
        self.assertIn("full screen", said[-1])
        self.assertEqual(engine.queue, [])

    def test_the_rest_is_not_done_after_a_failure(self):
        done, _, _, said, _ = self.job(plays=False)
        self.assertEqual([d[0] for d in done], ["play"])
        self.assertIn("did not do the rest", said[-1])


if __name__ == "__main__":
    unittest.main()
