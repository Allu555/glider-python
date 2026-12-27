"""The conversation loop, with a scripted microphone instead of a real one."""
import time
import unittest

from glide.app import QUIET_LIMIT, Worker


class Signal:
    def __init__(self):
        self.seen = []

    def emit(self, *values):
        self.seen.append(values[0] if len(values) == 1 else values)


class Signals:
    def __init__(self):
        for name in ("status", "line", "state", "level", "talking", "marks", "acting", "clicked", "words", "ring", "panel"):
            setattr(self, name, Signal())


class Ears:
    unsure, level = False, 0.5
    spoke_malayalam, said = False, ""

    def __init__(self, *heard):
        self.heard = list(heard)

    def listen(self, cancelled, on_ready, on_level, **options):
        on_ready()
        return self.heard.pop(0)


class Engine:
    playing = dictating = False

    def __init__(self):
        self.done = []

    def handle(self, text):
        self.done.append(text)

    check = handle

    def stop(self):
        pass


def worker(*heard):
    w = Worker(Signals())
    w.ears, w.engine = Ears(*heard), Engine()
    w.toggle_talk("test")
    return w


class Conversation(unittest.TestCase):
    def test_keeps_listening_after_each_command(self):
        w = worker("open youtube", "", "pause")
        for _ in range(3):
            self.assertTrue(w.conversation.is_set())
            w._converse()
        self.assertEqual(w.engine.done, ["open youtube", "pause"])
        self.assertTrue(w.conversation.is_set())

    def test_stop_listening_ends_it(self):
        w = worker("Stop listening.")
        w._converse()
        self.assertFalse(w.conversation.is_set())
        self.assertEqual(w.engine.done, [])

    def test_talk_button_again_ends_it(self):
        w = worker()
        w.toggle_talk("test")
        self.assertFalse(w.conversation.is_set())
        self.assertEqual(w.signals.talking.seen, [True, False])

    def test_clicking_again_while_loading_does_not_cancel(self):
        w = worker()
        w.loading = True
        w.toggle_talk("test")
        self.assertTrue(w.conversation.is_set())

    def test_long_silence_closes_the_microphone(self):
        w = worker("")
        w.last_heard = time.monotonic() - QUIET_LIMIT - 1
        w._converse()
        self.assertFalse(w.conversation.is_set())

    def test_nothing_is_done_with_speech_heard_after_closing(self):
        w = worker("open youtube")
        w.listening_off.set()
        w.conversation.clear()
        w._converse()
        self.assertEqual(w.engine.done, [])


if __name__ == "__main__":
    unittest.main()


class Helpers(unittest.TestCase):
    def test_wake_word_starts_a_conversation_and_runs_the_rest(self):
        w = Worker(Signals())
        w.signals.panel = Signal()
        w.ears, w.engine, w.stopped = Ears("Hey Glide, open YouTube."), Engine(), w.stopped
        w.wake_on = True
        w._asleep()
        self.assertEqual(w.engine.done, ["open YouTube."])
        self.assertTrue(w.conversation.is_set())

    def test_other_talk_is_dropped_while_asleep(self):
        w = Worker(Signals())
        w.ears, w.engine = Ears("open youtube"), Engine()
        w.wake_on = True
        w._asleep()
        self.assertEqual((w.engine.done, w.conversation.is_set(), w.signals.line.seen), ([], False, []))

    def test_while_dictating_words_are_typed_not_obeyed(self):
        w = worker("open calculator", "Thank you.", "stop typing")
        typed = []
        w.desktop = type("D", (), {"type": lambda self, text: typed.append(text)})()
        w.engine.dictating = True
        w.ears.level = 0.1
        for _ in range(3):
            w._converse()
        self.assertEqual(typed, ["open calculator "])
        self.assertEqual(w.engine.done, [])
        self.assertFalse(w.engine.dictating)

    def test_your_own_command_is_followed_in_conversation(self):
        w = worker("Study mode.")
        w.engine.own = lambda: {"study mode": ["open notepad"]}
        w.engine.playing = True
        w._converse()
        self.assertEqual(w.engine.done, ["Study mode."])

    def test_stop_typing_at_the_end_of_a_sentence(self):
        w = worker("thank you all, stop typing")
        typed = []
        w.desktop = type("D", (), {"type": lambda self, text: typed.append(text)})()
        w.engine.dictating = True
        w._converse()
        self.assertEqual(typed, ["thank you all "])
        self.assertFalse(w.engine.dictating)


class Corrections(unittest.TestCase):
    def fixing(self, *heard):
        w = worker(*heard)
        w.learnt = {}
        w.learn = w.learnt.update
        w.desktop = type("D", (), {"apps": lambda self: ["youtube", "spotify"]})()
        return w

    def test_that_was_wrong_learns_what_you_meant_and_does_it(self):
        w = self.fixing("open spot fire", "That was wrong.", "open spotify")
        for _ in range(3):
            w._converse()
        self.assertEqual(w.learnt, {"open spot fire": "open spotify"})
        self.assertEqual(w.engine.done, ["open spot fire", "open spotify"])

    def test_a_real_command_keeps_its_meaning(self):
        w = self.fixing("open youtube", "that was wrong", "open spotify")
        for _ in range(3):
            w._converse()
        self.assertEqual((w.learnt, w.engine.done[-1]), ({}, "open spotify"))

    def test_a_video_does_not_answer_for_you(self):
        w = self.fixing("open spot fire", "that was wrong", "and then we want to go home")
        w._converse(), w._converse()
        w.engine.playing = True
        w._converse()
        self.assertEqual((w.learnt, w.engine.done), ({}, ["open spot fire"]))
        self.assertIsNotNone(w.fixing)

    def test_yes_to_a_guess_is_remembered(self):
        w = self.fixing()
        w._learn_guess("open spot right", "open spotify")
        w._learn_guess("open spot right and pause", "open spotify")
        self.assertEqual(w.learnt, {"open spot right": "open spotify"})


class OneCommandPerClick(unittest.TestCase):
    def test_stops_after_one(self):
        w = worker("Thank you very much.", "open youtube")
        w.one_shot = True
        w._converse()
        self.assertTrue(w.conversation.is_set())        # noise is not the command
        w._converse()
        self.assertFalse(w.conversation.is_set())

    def test_waits_for_the_answer_to_a_question(self):
        w = worker("open spot right", "yes")
        w.one_shot = True
        w.engine.pending = lambda: None
        w._converse()
        self.assertTrue(w.conversation.is_set())
        w.engine.pending = None


class FromTheLog(unittest.TestCase):
    def test_what_the_room_said_is_not_answered(self):
        noise = ["Thank you very much.", "Okay, thank you very much.", "One, two, three, four, five.",
                 "Click, click, click, click.", "Open, scroll, click", "yes"]
        w = worker(*noise)
        for _ in noise:
            w._converse()
        self.assertEqual(w.engine.done, [])


class Volume:
    def __init__(self, value):
        self.value = value

    def GetMasterVolume(self):
        return self.value

    def SetMasterVolume(self, value, _):
        self.value = value


class OtherSound(unittest.TestCase):
    def setUp(self):
        from glide.sound import Lowered
        self.saved, self.video, self.music = [None], Volume(1.0), Volume(0.5)
        self.make = lambda: Lowered(lambda v: self.saved.__setitem__(0, v), lambda: self.saved[0],
                                    programs=lambda: [("video", self.video), ("music", self.music)])

    def test_down_while_listening_and_exactly_back(self):
        sound = self.make()
        sound.lower(), sound.lower()
        self.assertAlmostEqual(self.video.value, 0.3)
        sound.restore()
        self.assertEqual((self.video.value, self.music.value, self.saved[0]), (1.0, 0.5, None))

    def test_back_after_glide_was_closed_suddenly(self):
        self.make().lower()
        self.make().restore()
        self.assertEqual((self.video.value, self.music.value), (1.0, 0.5))

    def test_your_own_change_is_kept(self):
        sound = self.make()
        sound.lower()
        self.video.value = 0.8
        sound.restore()
        self.assertEqual((self.video.value, self.music.value), (0.8, 0.5))


class ReviewedCases(unittest.TestCase):
    def test_a_program_closed_while_lowered_gets_its_volume_back_later(self):
        from glide.sound import Lowered
        saved, video, programs = [None], Volume(1.0), []
        programs.append(("video", video))
        sound = Lowered(lambda v: saved.__setitem__(0, v), lambda: saved[0], programs=lambda: list(programs))
        sound.lower()
        programs.clear()
        sound.restore()
        programs.append(("video", video))       # opened again, still low
        sound.next_try = 0
        sound.restore()
        self.assertEqual((video.value, saved[0], sound.on), (1.0, None, False))

    def test_no_then_that_was_wrong_means_the_command_before(self):
        w = worker("open spot fire", "no", "that was wrong")
        for _ in range(3):
            w._converse()
        self.assertEqual(w.fixing, "open spot fire")

    def test_known_words_skip_the_language_check(self):
        from glide.voice import Ears
        w = worker()
        w.correct = lambda text: {"what dime": "what time is it"}.get(text, text)
        ears = Ears.__new__(Ears)
        ears.unsure, ears.level, ears.cut, ears.known = False, 0.5, False, w._known

        def check(audio):
            raise AssertionError("language checked")
        ears._english_chance = check
        for text in ("YouTube.", "That was wrong.", "what dime"):
            self.assertEqual(ears._bilingual(text, None), text)


class TalksBack(unittest.TestCase):
    def test_failure_is_spoken_too(self):
        w = worker()
        w.language, spoken = "en", []
        w.mouth = type("M", (), {"speak": lambda self, text, *a: spoken.append(text)})()
        import threading
        from unittest import mock
        with mock.patch.object(threading, "current_thread", return_value=w):
            w.say("I didn't get that. Try saying it another way.")
        self.assertEqual(spoken, ["I didn't get that."])

    def test_questions_reach_glide(self):
        w = worker("Why are you so slow?", "Who is Mohanlal?")
        w._converse(), w._converse()
        self.assertEqual(len(w.engine.done), 2)
