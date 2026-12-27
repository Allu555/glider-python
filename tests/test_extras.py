"""Lists, facts, songs, repeating reminders and the computer controls."""
import datetime
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from glide import extras, store
from glide.commands import parse
from glide.talk import worth_acting_on
from test_skills import make


class Kept(unittest.TestCase):
    def setUp(self):
        self.old, store.FOLDER = store.FOLDER, Path(tempfile.mkdtemp())
        self.engine, self.desktop, self.ui = make()

    def tearDown(self):
        store.FOLDER = self.old

    def say(self, *sentences):
        for sentence in sentences:
            self.engine.handle(sentence)
        return self.ui.said[-1]

    def test_what_sentences_mean(self):
        store.save_facts(["my exam is on Monday"])
        for said, meant in (
            ("Remind me every day at 8 to take medicine.", ("repeat", "day|08:00|take medicine")),
            ("remind me every evening at 7 to walk", ("repeat", "evening|19:00|walk")),
            ("remind me to drink water every day at 5 p.m.", ("repeat", "day|17:00|drink water")),
            ("remind me every Monday at 9 am to call Ravi and Anu", ("repeat", "monday|09:00|call ravi and anu")),
            ("add milk and eggs to my list", ("todo_add", "milk and eggs")),
            ("remember to buy bread", ("todo_add", "buy bread")),
            ("What's on my list?", ("todos", "")),
            ("remove milk from my list", ("todo_done", "milk")),
            ("Remember my exam is on Monday", ("fact", "my exam is on Monday")),
            ("remember that my keys are in the blue bag", ("fact", "my keys are in the blue bag")),
            ("When is my exam?", ("recall", "when is my exam")),
            ("lock the computer", ("lock", "")),
            ("shut down in 30 minutes", ("off", "shut down|1800")),
            ("restart the laptop", ("off", "restart|0")),
            ("cancel shutdown", ("off_cancel", "")),
            ("turn off the wifi", ("radio", "wifi|off")),
            ("Bluetooth on", ("radio", "bluetooth|on")),
            ("Put YouTube on the left and Notepad on the right.", ("arrange", "youtube=left|notepad=right")),
            ("How do you say good morning in Malayalam?", ("say_in", "malayalam|good morning")),
            ("translate this to Hindi", ("translate_selection", "hindi")),
            ("make this shorter", ("rewrite", "Make it shorter. Keep the meaning.")),
            ("fix the grammar", ("rewrite", "Correct the spelling and grammar. Change nothing else.")),
            ("read what I selected", ("read_selection", "")),
            ("good morning", ("morning", "")),
            ("make it louder", ("louder", "+")),
            ("add Shape of You to my songs", ("song_add", "Shape of You")),
            ("save the best recipe in my notes", ("save_page", "the best recipe")),
        ):
            self.assertEqual(parse(said), [meant], said)

    def test_older_commands_still_mean_the_same(self):
        for said, action in (("turn off", "ask"), ("play tragedy song", "play"), ("what is my battery", "battery"), ("open youtube", "open"),
                             ("remind me at 5 pm to call Ravi", "alarm"), ("read this page", "read_page"), ("good night", "greet"),
                             ("put on some music", "play"), ("scroll down", "scroll"), ("when is my birthday", "ask"), ("move down", "scroll")):
            self.assertEqual(parse(said)[0][0], action, said)

    def test_list(self):
        self.assertIn("milk, eggs", self.say("add milk and eggs to my list"))
        self.assertIn("1 left", self.say("remove the milk from my list"))
        self.say("undo that")
        self.assertEqual(store.todos(), ["milk", "eggs"])
        self.say("clear my list")
        self.assertEqual(len(store.todos()), 2)
        self.say("yes")
        self.assertEqual(store.todos(), [])

    def test_facts(self):
        self.say("remember my exam is on Monday", "remember that my keys are in the blue bag")
        self.assertEqual(self.say("when is my exam?"), "Your exam is on Monday.")
        self.assertEqual(self.say("where are my keys?"), "Your keys are in the blue bag.")
        self.say("forget my exam")
        self.assertEqual(store.facts(), ["my keys are in the blue bag"])
        self.assertEqual(extras.fixed_day("my exam is tomorrow", datetime.date(2026, 12, 25)), "my exam is on Saturday 26 December")

    def test_repeats_come_back_every_time(self):
        self.say("remind me every day at 8 am to take medicine")
        item = store.repeats()[0]
        self.assertGreater(item["next"], time.time())
        store.save_repeats([{**item, "next": time.time() - 5}])
        self.assertEqual([r["message"] for r in store.due_repeats()], ["take medicine"])
        self.assertEqual(store.due_repeats(), [])
        self.assertGreater(store.repeats()[0]["next"], time.time())
        friday = datetime.datetime(2026, 12, 25, 10, 0).timestamp()
        for when, day in (("day", 26), ("weekday", 28), ("monday", 28), ("friday", 1), ("weekend", 26)):
            self.assertEqual(datetime.datetime.fromtimestamp(store.next_repeat(when, "09:00", friday)).day, day, when)

    def test_switching_off_always_asks(self):
        with mock.patch.object(extras, "switch_off") as off, mock.patch.object(extras, "switch", return_value=True) as switch:
            self.say("shut down the computer", "no", "turn off the wifi", "no")
            off.assert_not_called(), switch.assert_not_called()
            self.say("shut down in 30 minutes", "yes")
            off.assert_called_once_with("shut down", 1800)

    def test_a_video_cannot_use_them(self):
        for said in ("remember my name is John", "lock the computer", "shut down", "good morning", "add milk to my list"):
            self.assertFalse(worth_acting_on(said, unsure=False, playing=True), said)
            self.assertTrue(worth_acting_on(said, unsure=False), said)

    def test_morning(self):
        store.save_todos(["buy milk"])
        self.assertIn("buy milk", self.say("good morning"))

    def test_rewriting_asks_before_replacing(self):
        pasted = []
        self.desktop.selection, self.desktop.paste = (lambda: "i has a apple"), (lambda text: pasted.append(text) or True)
        self.engine.rewrite = lambda text, wish: "I have an apple."
        self.say("fix the grammar")
        self.assertEqual(pasted, [])
        self.say("yes")
        self.assertEqual(pasted, ["I have an apple."])


if __name__ == "__main__":
    unittest.main()
