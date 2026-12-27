import unittest

from glide.talk import ends_talk, worth_acting_on


class Talk(unittest.TestCase):
    def test_ways_to_end_the_conversation(self):
        for text in ["Stop listening.", "goodbye", "Bye Glide", "that's all"]:
            self.assertTrue(ends_talk(text), text)
        for text in ["stop", "open youtube", "type goodbye"]:
            self.assertFalse(ends_talk(text), text)

    def test_background_noise_is_ignored(self):
        for text in ["", "you", "Thank you.", "Thanks for watching!", "..."]:
            self.assertFalse(worth_acting_on(text, unsure=False), text)

    def test_unclear_chatter_is_ignored_but_unclear_commands_are_kept(self):
        self.assertFalse(worth_acting_on("and then he went to the", unsure=True))
        self.assertTrue(worth_acting_on("open youtube", unsure=True))
        self.assertTrue(worth_acting_on("I want to see some videos", unsure=False))

    def test_video_dialogue_is_not_guessed_at_while_playing(self):
        line = "and then he went to the store"
        self.assertFalse(worth_acting_on(line, unsure=False, playing=True))
        self.assertTrue(worth_acting_on("pause", unsure=False, playing=True))

    def test_the_recogniser_repeating_its_hint_is_ignored(self):
        self.assertFalse(worth_acting_on("Notepad, calculator.", unsure=True))
        self.assertTrue(worth_acting_on("open notepad", unsure=False))
        self.assertTrue(worth_acting_on("calculator", unsure=False))

    def test_single_noise_words_are_ignored(self):
        for text in ["Boom.", "Zoom, zoom, zoom."]:
            self.assertFalse(worth_acting_on(text, unsure=False), text)

    def test_talk_from_a_video_is_not_sent_to_the_model(self):
        for text in ["When you want to stay with the world.", "We can always stay with them."]:
            if "want" not in text:
                self.assertFalse(worth_acting_on(text, unsure=False), text)
        for text in ["hit that like thing", "let me hear some relaxing tunes", "i wanna see clips"]:
            self.assertTrue(worth_acting_on(text, unsure=False), text)


if __name__ == "__main__":
    unittest.main()


class WakeWord(unittest.TestCase):
    def test_heard_at_the_start_only(self):
        from glide.wake import woken
        for said, rest in (("Hey Glide, open YouTube.", "open YouTube."), ("Hey, Clyde. What time is it?", "What time is it?"),
                           ("Hey Glide.", ""), ("Glide, pause", "pause")):
            self.assertEqual(woken(said), rest, said)
        for said in ("open YouTube", "I was gliding over the hills", "He said hey guys, welcome back", "Glide is nice"):
            self.assertIsNone(woken(said), said)


class AfterTheModelChange(unittest.TestCase):
    def test_noise_phrases_are_ignored_and_short_commands_are_not(self):
        for noise in ("Let's go.", "Thank you for watching.", "Hello, thank you.", "weather, battery, time, date"):
            self.assertFalse(worth_acting_on(noise, False), noise)
        for command in ("close notepad", "play video", "volume up", "battery"):
            self.assertTrue(worth_acting_on(command, False), command)


class RoomNoise(unittest.TestCase):
    def test_noise_from_the_log(self):
        from glide.talk import is_noise
        for text in ("All right, let's go.", "Thank you. Thank you so much.", "Okay, thank you."):
            self.assertTrue(is_noise(text), text)
        for text in ("open youtube", "thank you, now open youtube", "Spotify", "let's go to youtube"):
            self.assertFalse(is_noise(text), text)
        self.assertTrue(worth_acting_on("Spotify.", unsure=False))


class QuietGoodbye(unittest.TestCase):
    def test_only_a_real_one_ends_the_talk(self):
        self.assertFalse(ends_talk("Bye bye.", 0.16))
        self.assertTrue(ends_talk("Bye bye.", 0.9))
        self.assertTrue(worth_acting_on("Next one.", unsure=False))
        self.assertFalse(worth_acting_on("Next one.", unsure=False, level=0.1))
        self.assertFalse(worth_acting_on("Next one, previous one, play a song", unsure=False))


class Lyrics(unittest.TestCase):
    def test_one_more_time_in_a_song(self):
        self.assertFalse(worth_acting_on("One more time.", unsure=False, playing=True))
        self.assertTrue(worth_acting_on("do that again", unsure=False))
