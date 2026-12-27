"""Faint or unclear speech, chatter during a question, and knowing when something is playing."""
import unittest

from glide.engine import Engine
from tests.test_engine import FakeUI, Player, make


class Faint(unittest.TestCase):
    def test_easy_to_undo_commands_run_at_once(self):
        engine, desktop, _ = make()
        engine.check("pause")
        engine.check("open calculator")
        self.assertEqual(desktop.done, [("key", "play/pause media"), ("open", "calculator")])

    def test_unclear_yes_answers_a_harmless_question(self):
        engine, desktop, _ = make()
        engine.check("search cats")
        engine.check("yes")
        self.assertEqual(desktop.done, [("search", "google", "cats")])

    def test_unclear_yes_never_confirms_a_click(self):
        engine, desktop, _ = make()
        engine.check("click close")
        engine.check("yes")
        self.assertEqual(desktop.done, [])

    def test_chatter_keeps_the_question(self):
        engine, desktop, ui = make()
        engine.handle("click delete")
        engine.handle("notepad calculator thing")
        self.assertEqual(ui.said[-1], "Please say yes or no.")
        engine.handle("yes")
        self.assertEqual([d[1] for d in desktop.done], ["Delete"])

    def test_playing_follows_what_was_really_done(self):
        desktop = Player([])
        engine = Engine(desktop, FakeUI(), lambda *a: [("play", "lofi")])
        engine.handle("I want to hear some lofi")
        self.assertTrue(engine.playing)
        engine.handle("pause")
        self.assertFalse(engine.playing)
        engine.handle("resume")
        self.assertTrue(engine.playing)
        engine.handle("stop")
        self.assertFalse(engine.playing)

    def test_play_goes_to_the_player_you_asked_for(self):
        class Both(Player):
            def apps(self):
                return ["spotify", "youtube"]

            def spotify(self, what):
                self.done.append(("spotify", what))
                return True

        desktop = Both([])
        engine = Engine(desktop, FakeUI(), lambda *a: [])
        engine.handle("open spotify")
        engine.handle("play believer")
        engine.handle("play believer on youtube")
        engine.handle("play thunder")
        self.assertEqual(desktop.done[1:], [("spotify", "believer"), ("play", "believer"), ("play", "thunder")])

    def test_an_unconfirmed_play_is_not_playing(self):
        engine = Engine(Player([]), FakeUI(), lambda *a: [])
        engine.check("play lofi")
        engine.handle("no")
        self.assertFalse(engine.playing)


if __name__ == "__main__":
    unittest.main()
