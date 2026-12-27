"""Windows, zoom, facts, conversions, repeated commands and near misses."""
import unittest
from unittest import mock

from glide import more, store
from glide.commands import almost, parse
from tests.test_engine import make


class Said(unittest.TestCase):
    def test_understood(self):
        for text, step in (("Make the video small.", ("video", "small")), ("exit full screen", ("key", "esc")),
                           ("switch to chrome", ("switch", "chrome")), ("what is open", ("opened", "")), ("zoom in", ("zoom", "+")),
                           ("go to the bottom of the page", ("ends", "bottom")), ("find Rice on this page", ("find_here", "Rice")),
                           ("why is my laptop slow", ("computer", "status")), ("focus for 25 minutes", ("focus", "25")),
                           ("who is Mohanlal", ("about", "who is Mohanlal"))):
            self.assertEqual(parse(text), [step], text)

    def test_personal_questions_stay_here(self):
        for text in ("what's my name", "what is playing", "who is my doctor", "what is the time", "what is this page about", "what is on the screen"):
            self.assertNotEqual(parse(text)[0][0], "about", text)

    def test_repeats(self):
        up = ("key", "volume up")
        self.assertEqual(parse("Volume up. Volume up."), [up, up])
        self.assertEqual(parse("scroll down three times"), [("scroll", "down")] * 3)
        self.assertEqual(parse("Open YouTube. Open YouTube."), [("open", "youtube")])
        self.assertNotEqual(len(parse("play the video three times")), 3)
        self.assertNotEqual(len(parse("close tab five times")), 5)

    def test_near_misses(self):
        self.assertEqual(almost("Rolls, YouTube."), "close youtube")
        self.assertEqual(almost("Make videos more."), "make the video small")
        for text in ("I'll stay with you.", "Thank you YouTube", "Lots of people", "See you next time", "What's wrong?"):
            self.assertIsNone(almost(text), text)

    def test_conversions(self):
        self.assertEqual(more.convert("5", "km", "mile"), "5 km is 3.107 miles.")
        self.assertEqual(more.convert("100", "fahrenheit", "celsius"), "100 degrees fahrenheit is 37.78 degrees celsius.")
        self.assertIsNone(more.convert("5", "km", "kg"))


class FromTheLog(unittest.TestCase):
    def test_hello_before_a_command(self):
        self.assertEqual(parse("Hello, click the second one."), [("play", "#2")])
        self.assertEqual(parse("Hello."), [("greet", "hello")])
        self.assertEqual(parse("Hi there, how are you")[0][0], "greet")

    def test_show_numbers_however_it_is_said(self):
        for text in ("Show the numbers.", "Can you show the numbers?", "Show number.", "show me the numbers", "Show numbers. Show numbers."):
            self.assertEqual(parse(text), [("numbers", "")], text)

    def test_optimize_is_asked_about(self):
        self.assertEqual(almost("Optimize."), "maximize")

    def test_open_the_app_opens_nothing(self):
        engine, desktop, ui = make()
        engine.handle("open the app")
        self.assertEqual(desktop.done, [])
        self.assertIn("Say the name", ui.said[-1])


class Facts(unittest.TestCase):
    def ask(self, allowed, found=("Kerala", "Kerala is a state on the coast of India.")):
        engine, _, ui = make()
        kept = {"wikipedia": allowed}
        with mock.patch.object(store, "get", lambda k, d=None: kept.get(k, d)), \
                mock.patch.object(store, "put", lambda k, v: kept.update({k: v})), \
                mock.patch.object(more, "look_up", return_value=found) as look:
            engine.handle("tell me about Kerala")
            before = look.call_count
            if allowed is None:
                engine.handle("yes")
        return before, look.call_count, ui.said, kept

    def test_asks_before_the_first_time(self):
        before, after, said, kept = self.ask(None)
        self.assertEqual((before, after, kept["wikipedia"]), (0, 1, True))
        self.assertIn("May I", said[0])
        self.assertIn("state", said[-1])

    def test_switched_off_means_nothing_is_sent(self):
        self.assertEqual(self.ask(False)[1], 0)


class NotAsked(unittest.TestCase):
    def test_a_video_or_a_doubtful_question_sends_nothing(self):
        from glide.talk import worth_acting_on
        for text in ("What is love?", "Who is Mohanlal?"):
            self.assertFalse(worth_acting_on(text, False, playing=True), text)
            self.assertFalse(worth_acting_on(text, True), text)
            self.assertTrue(worth_acting_on(text, False), text)
        self.assertFalse(worth_acting_on("focus for ten minutes", False, playing=True))
        self.assertTrue(worth_acting_on("zoom in", False, playing=True))

    def test_not_the_names_of_windows(self):
        for text in ("go back to the previous song", "go back to the home page", "switch to dark mode", "change to Malayalam", "focus"):
            self.assertEqual(parse(text)[0][0], "ask", text)
        self.assertEqual(parse("go back to the previous page"), [("key", "alt+left")])

    def test_misheard_maximize_is_asked_about(self):
        self.assertEqual([almost("Maxi base."), almost("Back to mice.")], ["maximize"] * 2)
        self.assertIsNone(almost("Opening youtube"))

    def test_one_odd_translated_word_is_not_a_request(self):
        import numpy as np
        from glide import malayalam, voice
        ears = voice.Ears.__new__(voice.Ears)
        for english, kept in (("chicken", False), ("YouTube", True)):
            ears.level, ears.unsure, ears.confidence, ears.cut, ears.said, ears.known = 1.0, True, -1.5, False, "", lambda t: False
            ears._english_chance = lambda a: 0.2
            with mock.patch.object(malayalam, "recognise", return_value=("\u0d15\u0d4b\u0d34\u0d3f", english)):
                ears._bilingual("Go there", np.zeros(1600, np.float32))
            self.assertEqual(ears.spoke_malayalam, kept, english)


class Learning(unittest.TestCase):
    def test_an_unsure_correction_is_not_remembered(self):
        from tests.test_app import worker
        for unsure in (True, False):
            w = worker()
            w.fixing, w.learn = "roll is the pad", mock.Mock()
            w._correcting("open notepad", unsure)
            self.assertEqual(w.learn.called, not unsure)


if __name__ == "__main__":
    unittest.main()
