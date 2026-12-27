import unittest

from glide.brain import read_answer

NAMES = ["Full screen", "Like", "Save", "Mix - Am I Dreaming || Spider-Verse and more, then some!"]


class Answer(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(read_answer("open youtube", NAMES), [("open", "youtube")])
        self.assertEqual(read_answer("search youtube lofi music", NAMES), [("search", "youtube:lofi music")])
        self.assertEqual(read_answer("click 1", NAMES), [("click", "Full screen")])
        self.assertEqual(read_answer("click 4", NAMES), [("click", NAMES[3])])
        self.assertEqual(read_answer("click 9", NAMES), [])
        self.assertEqual(read_answer("press Like", NAMES), [("click", "Like")])
        self.assertEqual(read_answer("press enter", NAMES), [("key", "enter")])
        self.assertEqual(read_answer("play spider verse", NAMES), [("play", "spider verse")])
        self.assertEqual(read_answer("none", NAMES), [])
        self.assertEqual(read_answer("yes", NAMES), [])


if __name__ == "__main__":
    unittest.main()


class Talking(unittest.TestCase):
    def test_a_reply_is_only_words(self):
        self.assertEqual(read_answer("say I am fine, thanks.", NAMES), [("say", "I am fine, thanks.")])
        self.assertEqual(read_answer("open youtube.", NAMES), [("open", "youtube")])


class Jobs(unittest.TestCase):
    def plan(self, words, answer):
        from unittest import mock
        from glide import brain
        with mock.patch.object(brain, "_chat", return_value=answer):
            return brain.plan(words)

    def test_plans(self):
        self.assertEqual(self.plan("search for laptops and note down the best one", "search google laptops\nnote the best laptop"),
                         [("search", "google:laptops"), ("save_page", "the best laptop")])
        self.assertEqual(self.plan("find x and save it", "1. search google x\n2. save x from page\n3. note x"),
                         [("search", "google:x"), ("save_page", "x")])
        self.assertEqual(self.plan("email my boss and say hi", "search google boss\nnote hi"), [])
        self.assertEqual(self.plan("do things and more", "search google x\nfly to the moon"), [])

    def test_questions_are_answered_or_searched(self):
        from unittest import mock
        from glide import brain
        with mock.patch.object(brain, "_chat", return_value="SEARCH who is Mohanlal."):
            self.assertEqual(brain.understand("who is mohanlal", [], []), [("search", "google:who is Mohanlal")])
        with mock.patch.object(brain, "_chat", return_value="Because it is."):
            self.assertEqual(brain.understand("why is that", [], []), [("say", "Because it is.")])
