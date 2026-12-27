"""Pauses, interrupting, the live map, checking after a click, and circles."""
import collections
import queue
import threading
import time
import types
import unittest
from unittest import mock

import numpy as np

from glide import seeing, voice
from glide.commands import nearest, parse, unfinished
from glide.talk import worth_acting_on
from tests.test_app import worker
from tests.test_engine import FakeUI, make


class Pauses(unittest.TestCase):
    def test_waits_when_the_sentence_is_not_over(self):
        for text in ("Remind me every day", "It might be everyday.", "remind me every day at 8", "Search", "open the", "set volume to"):
            self.assertTrue(unfinished(text), text)
        for text in ("pause", "click", "turn it on", "I love it", "remind me at 5 pm to call mom", "what is it for", "open youtube", ""):
            self.assertFalse(unfinished(text), text)

    def ears(self, words):
        """Ears whose recogniser answers from the number of loud frames it was given."""
        e = voice.Ears.__new__(voice.Ears)
        e.heard, e.carry, e.last = collections.deque([20.0] * 50, maxlen=200), collections.deque(), None
        e.pool = voice.concurrent.futures.ThreadPoolExecutor(1)
        e.vad = types.SimpleNamespace(is_speech=lambda data, rate: data[0] != 0)
        e.boost, e.mic, e.device, e.bilingual, e.numbers, e.hint, e.unsure = 1.0, None, "processor", False, False, "", False
        e.confidence, e.level, e.apps = 0.0, 0.0, lambda: None
        e.transcribe = lambda audio: words(int((np.abs(audio) > 0.05).sum() / voice.FRAME + 0.5))
        return e

    def listen(self, e, pattern):
        """`pattern`: loud and quiet frames in turn."""
        frames = [np.full(voice.FRAME, 8000 if n % 2 == 0 else 0, np.int16).tobytes() for n, count in enumerate(pattern) for _ in range(count)]

        def read(_):
            time.sleep(0.001)
            return (frames.pop(0) if frames else bytes(voice.FRAME * 2)), False
        e._microphone = lambda: types.SimpleNamespace(read=read)
        with mock.patch.object(voice.sound, "mic_boost", return_value=1.0), mock.patch.object(voice.store, "songs", return_value=[]):
            return [e.listen(threading.Event(), wait=0.2, patient=True) for _ in range(2)]

    def test_a_pause_in_an_unfinished_sentence(self):
        e = self.ears(lambda loud: "remind me every day" if loud < 25 else "remind me every day at 8 to take medicine")
        self.assertEqual(self.listen(e, (20, 35, 20, 60)), ["remind me every day at 8 to take medicine", ""])

    def test_two_senseless_pieces_are_heard_together(self):
        e = self.ears(lambda loud: "watch site" if loud < 25 else "what time is it")
        self.assertEqual(self.listen(e, (20, 40, 20, 60))[1], "what time is it")

    def test_two_commands_stay_two(self):
        e = self.ears(lambda loud: "pause" if loud < 25 else "pause scroll down")
        self.assertEqual(self.listen(e, (20, 40, 20, 60)), ["pause", "pause"])

    def test_second_command_after_a_comma(self):
        self.assertEqual(parse("Search lofi, make it louder."), [("search", "google:lofi"), ("louder", "+")])
        self.assertEqual(parse("search cats, dogs"), [("search", "google:cats, dogs")])
        self.assertEqual(parse("type hello, scroll down"), [("type", "hello, scroll down")])


class Unsure(unittest.TestCase):
    def test_a_guessed_search_is_asked_about(self):
        engine, desktop, ui = make(plan=[("search", "google:age to take medicine")])
        engine.handle("that age to take medicine")
        self.assertEqual(desktop.done, [])
        self.assertIn("not sure", ui.said[-1])
        engine.handle("yes")
        self.assertEqual(desktop.done, [("search", "google", "age to take medicine")])

    def test_a_real_question_is_not(self):
        engine, desktop, _ = make(plan=[("search", "google:cricket score")])
        engine.handle("what is the cricket score")
        self.assertEqual(desktop.done, [("search", "google", "cricket score")])

    def test_nearly_minimize(self):
        self.assertIsNone(nearest("Minimars."))
        self.assertTrue(worth_acting_on("Minimars.", False, level=0.9))
        self.assertFalse(worth_acting_on("Minimars.", False, playing=True, level=0.9))
        engine, _, ui = make()
        learnt = []
        engine.learn = lambda heard, meant: learnt.append((heard, meant))
        engine.desktop.window = lambda verb, what: engine.desktop.done.append((verb, what)) or True
        engine.handle("Minimars")
        self.assertIn("minimize", ui.said[-1])
        engine.handle("yes")
        self.assertEqual(engine.desktop.done, [("minimize", "")])
        self.assertEqual(learnt, [("minimars", "minimize")])

    def test_language_misheard(self):
        engine, _, ui = make()
        engine.handle("How do you say good morning in Valero?")
        self.assertIn("Malayalam", ui.said[-1])


class Checked(unittest.TestCase):
    def test_says_when_a_click_did_nothing_and_does_not_repeat_it(self):
        engine, desktop, ui = make(names=("Like",))
        desktop.changed = lambda: False
        engine.handle("click like")
        self.assertEqual(len(desktop.done), 1)
        self.assertIn("nothing seems to have changed", ui.said[-1])


class Circles(unittest.TestCase):
    def test_shows_then_clicks(self):
        engine, desktop, _ = make(names=("Home", "Search"))
        rings = []
        FakeUI.ring = lambda self, element: rings.append(element["name"])
        engine.handle("where is the search button")
        self.assertEqual((rings, desktop.done), (["Search"], []))
        engine.handle("click it")
        self.assertEqual(desktop.done, [("click", "Search", 1)])

    def test_risky_things_still_ask(self):
        engine, desktop, ui = make(names=("Home", "Delete"))
        FakeUI.ring = lambda self, element: None
        engine.handle("show me where the delete is")
        engine.handle("click it")
        self.assertEqual(desktop.done, [])
        self.assertIn("are you sure", ui.said[-1])

    def test_other_questions_are_not_about_the_screen(self):
        for text in ("where can I find good shoes", "where is Goa", "where is my phone"):
            self.assertEqual(parse(text)[0][0], "ask", text)


class TalkingOver(unittest.TestCase):
    def interrupt(self, *loudness, voiced=True):
        e = voice.Ears.__new__(voice.Ears)
        e.heard, e.carry, e.boost, e.echo = collections.deque([20.0] * 50), collections.deque(), 1.0, 0.0
        e.vad = types.SimpleNamespace(is_speech=lambda data, rate: voiced)
        e.stream = types.SimpleNamespace(frames=queue.Queue())
        clock = [0.0]
        with mock.patch.object(voice.time, "monotonic", lambda: clock[0]):
            heard = e.interruption()
            for volume in loudness:
                for _ in range(3):
                    e.stream.frames.put(np.full(voice.FRAME, volume, np.int16).tobytes())
                clock[0] += 0.1
                if heard(2000.0):
                    return True, len(e.carry)
        return False, len(e.carry)

    def test_your_voice_stops_it_and_is_kept(self):
        stopped, kept = self.interrupt(*[30] * 30, *[2500] * 6)
        self.assertTrue(stopped)
        self.assertGreater(kept, 9)

    def test_its_own_echo_does_not(self):
        self.assertFalse(self.interrupt(*[900, 1500, 1200] * 12)[0])

    def test_a_bang_does_not(self):
        self.assertFalse(self.interrupt(*[30] * 30, 6000, *[30] * 8)[0])

    def test_never_while_it_waits_for_an_answer(self):
        w = worker()
        given = []
        w.mouth = types.SimpleNamespace(speak=lambda text, stopped, language, **o: given.append(o))
        w.ears.interruption = lambda: (lambda loudness: False)
        w._aloud("a long reply " * 6, "en")
        w._aloud("Done.", "en")                 # too short to be worth it
        w.engine.pending = lambda: None
        w._aloud("Shut down? Say yes or no.", "en")
        self.assertEqual([bool(o) for o in given], [True, False, False])

    def test_the_room_may_cut_it_short_only_twice(self):
        w = worker("", "so nice of him", "pause")
        given = []
        w.mouth = types.SimpleNamespace(speak=lambda text, stopped, language, **o: given.append(bool(o)) or bool(o))
        w.ears.interruption = lambda: (lambda loudness: False)
        for _ in range(3):
            w._aloud("a long reply " * 6, "en")
            w._converse()
        self.assertEqual(given, [True, True, False])

    def test_its_own_words_are_not_a_command(self):
        w = worker()
        w.saying = "On your list: milk, eggs, bread. Say open settings to change it."
        self.assertTrue(w._own_voice("open settings"))
        self.assertFalse(w._own_voice("open youtube"))


class LiveMap(unittest.TestCase):
    def eyes(self):
        e = seeing.Eyes.__new__(seeing.Eyes)
        e.changes = types.SimpleNamespace(moment=lambda hwnd: e.now)
        e.now, e.page, e.used = 1, None, 0
        e.read = mock.Mock(side_effect=lambda hwnd: ["new"])
        return e

    def test_used_only_while_nothing_changed(self):
        e = self.eyes()
        e.page = seeing.Page(7, 1, ["kept"])
        self.assertEqual(e.glance(7), ["kept"])
        self.assertEqual(e.glance(8), ["new"])          # another window
        e.now = 2
        self.assertEqual(e.glance(7), ["new"])

    def test_a_change_only_the_picture_shows(self):
        e, pictures = self.eyes(), [1, 1, 2]
        e._picture = lambda hwnd: pictures.pop(0) if len(pictures) > 1 else pictures[0]
        with mock.patch.object(seeing.win32gui, "IsWindow", return_value=True):
            before = e.state(7)
            self.assertTrue(e.changed(before, 7, wait=0.5))
            self.assertFalse(e.changed((1, 2), 7, wait=0.05))

    def test_an_old_map_is_not_trusted(self):
        e = self.eyes()
        e.page = seeing.Page(7, 1, ["kept"])
        e.page.when -= 10
        self.assertEqual(e.glance(7), ["new"])

    def test_a_frozen_program_does_not_freeze_glide(self):
        e = self.eyes()
        del e.read
        e.reader = types.SimpleNamespace(jobs=queue.Queue())
        with mock.patch.object(seeing, "WAIT", 0.05), mock.patch.object(seeing, "Reader"):
            self.assertEqual(e.read(7), [])

    def test_only_the_changed_part_is_read_again(self):
        w, parts = seeing.Words(), []
        picture = np.zeros((400, 50, 4), np.uint8)
        w._shot = lambda *a: picture.tobytes()

        def recognise(part, down):
            parts.append((down, len(part)))
            return [[(f"line{y}", (0, y, 40, y + 20))] for y in range(0, 400, 100) if down <= y < down + len(part)]
        w._recognise = recognise
        with mock.patch.object(seeing.win32gui, "GetWindowRect", return_value=(10, 10, 60, 410)):
            first = w.read(5)
            self.assertEqual(w.read(5), first)
            self.assertEqual(len(parts), 1)
            picture[205:210] = 255
            self.assertEqual(w.read(5), first)
        self.assertEqual(len(parts), 2)
        self.assertLess(parts[1][1], 120)


if __name__ == "__main__":
    unittest.main()
