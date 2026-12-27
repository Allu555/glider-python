import unittest

from glide.commands import is_risky, match, parse


class Parse(unittest.TestCase):
    def one(self, text):
        steps = parse(text)
        self.assertEqual(len(steps), 1, steps)
        return steps[0]

    def test_open_with_speech_punctuation(self):
        self.assertEqual(self.one("Open Notepad."), ("open", "notepad"))
        self.assertEqual(self.one("could you please launch the calculator"), ("open", "calculator"))

    def test_click_variants(self):
        self.assertEqual(self.one("click Save As"), ("click", "save as"))
        self.assertEqual(self.one("double click Documents"), ("double", "documents"))
        self.assertEqual(self.one("right-click the desktop"), ("right", "desktop"))
        self.assertEqual(self.one("press the seven button"), ("click", "seven"))

    def test_keys(self):
        self.assertEqual(self.one("press enter"), ("key", "enter"))
        self.assertEqual(self.one("press control s"), ("key", "ctrl+s"))
        self.assertEqual(self.one("copy"), ("key", "ctrl+c"))

    def test_type_keeps_case_and_words(self):
        self.assertEqual(self.one("Type Hello World, then bye"), ("type", "Hello World, then bye"))

    def test_scroll(self):
        self.assertEqual(self.one("scroll down"), ("scroll", "down"))
        self.assertEqual(self.one("Scroll up please"), ("scroll", "up"))

    def test_replies_and_numbers(self):
        self.assertEqual(self.one("Yes."), ("yes", ""))
        self.assertEqual(self.one("no"), ("stop", ""))
        self.assertEqual(self.one("stop"), ("stop", ""))
        self.assertEqual(self.one("number three"), ("number", "3"))
        self.assertEqual(self.one("12"), ("number", "12"))
        self.assertEqual(self.one("show numbers"), ("numbers", ""))

    def test_several_steps(self):
        self.assertEqual(parse("open calculator then click seven and then click equals"),
                         [("open", "calculator"), ("click", "seven"), ("click", "equals")])

    def test_command_after_typed_text(self):
        self.assertEqual(parse("type hello then press enter"), [("type", "hello"), ("key", "enter")])
        self.assertEqual(parse("type a then b then click save"), [("type", "a then b"), ("click", "save")])

    def test_websites_and_search(self):
        self.assertEqual(self.one("Open You Tube."), ("open", "youtube"))
        self.assertEqual(self.one("go to gmail"), ("open", "gmail"))
        self.assertEqual(self.one("search lofi songs on YouTube"), ("search", "youtube:lofi songs"))
        self.assertEqual(self.one("search for cheap flights"), ("search", "google:cheap flights"))

    def test_and_splits_only_before_a_command(self):
        self.assertEqual(parse("open calculator and click seven"), [("open", "calculator"), ("click", "seven")])
        self.assertEqual(parse("search rock and roll"), [("search", "google:rock and roll")])
        self.assertEqual(parse("type salt and pepper"), [("type", "salt and pepper")])

    def test_play(self):
        self.assertEqual(self.one("Play Spider-Verse."), ("play", "spider verse"))
        self.assertEqual(self.one("play any music"), ("play", "popular songs"))
        self.assertEqual(self.one("play lofi on youtube"), ("play", "lofi"))
        self.assertEqual(parse("Open YouTube and play any music."), [("play", "popular songs")])

    def test_media_keys(self):
        self.assertEqual(self.one("pause the video"), ("key", "play/pause media"))
        self.assertEqual(self.one("mute"), ("key", "volume mute"))
        self.assertEqual(self.one("full screen"), ("fullscreen", ""))

    def test_leading_no_is_a_correction(self):
        self.assertEqual(self.one("No, play some music"), ("play", "popular songs"))
        self.assertEqual(self.one("no"), ("stop", ""))

    def test_everyday_phrasing_needs_no_model(self):
        self.assertEqual(self.one("could you fire up the calculator for me"), ("open", "calculator"))
        self.assertEqual(self.one("put on some music"), ("play", "popular songs"))

    def test_unknown_goes_to_model(self):
        self.assertEqual(self.one("wipe everything and start over"), ("ask", "wipe everything and start over"))

    def test_nothing(self):
        self.assertEqual(parse("  ...  "), [])


class Match(unittest.TestCase):
    names = ["Save", "Save As", "Save All", "Seven", "Clear", "Clear entry", "Close", "Close", "Open history flyout"]

    def test_exact_wins_over_longer(self):
        self.assertEqual(match("save", self.names), [0])
        self.assertEqual(match("clear", self.names), [4])

    def test_digit_matches_word(self):
        self.assertEqual(match("7", self.names), [3])

    def test_partial_single(self):
        self.assertEqual(match("history", self.names), [8])

    def test_duplicates_are_all_returned(self):
        self.assertEqual(match("close", self.names), [6, 7])

    def test_tied_partial_returns_all(self):
        self.assertEqual(match("sav", self.names), [0, 1, 2])

    def test_misspelled_number_word(self):
        self.assertEqual(match("sevn", self.names), [3])

    def test_no_match(self):
        self.assertEqual(match("banana", self.names), [])
        self.assertEqual(match("", self.names), [])


class Risk(unittest.TestCase):
    def test_risky(self):
        for name in ["Send", "Delete", "Buy now", "Empty Recycle Bin", "Uninstall", "Place order", "Shut down"]:
            self.assertTrue(is_risky(name), name)

    def test_safe(self):
        for name in ["Save", "Seven", "Sender details", "Display", "Payment history"]:
            self.assertFalse(is_risky(name), name)

    def test_close_and_spotify(self):
        self.assertEqual(parse("Close the calculator."), [("close", "calculator")])
        self.assertEqual(parse("close this window"), [("key", "alt+f4")])
        self.assertEqual(parse("close tab"), [("key", "ctrl+w")])
        self.assertEqual(parse("Play it using my Spotify."), [("spotify", "it")])
        self.assertEqual(parse("open spotify and play believer"), [("spotify", "believer")])

    def test_first_one_on_the_page(self):
        self.assertEqual(parse("Play the first song on that YouTube."), [("play", "#1")])
        self.assertEqual(parse("play believer on that youtube"), [("play", "believer")])

    def test_close_however_it_is_heard(self):
        for said in ["Clause calculator.", "close all notpads", "The calculator is closed"]:
            self.assertEqual(parse(said)[0][0], "close", said)
        self.assertEqual(parse("clause YouTube"), [("close", "youtube")])

    def test_greetings(self):
        self.assertEqual(parse("Hello, good morning."), [("greet", "hello")])
        self.assertEqual(parse("hello"), [("greet", "hello")])

    def test_things_on_screen_and_windows(self):
        self.assertEqual(parse("TV, click on the first song."), [("play", "#1")])
        self.assertEqual(parse("click this one"), [("click", "#here")])
        self.assertEqual(parse("Can you maximize the input?"), [("window", "maximize:")])
        self.assertEqual(parse("minimise chrome"), [("window", "minimize:chrome")])
        self.assertEqual(parse("scroll to the bottom"), [("ends", "bottom")])
        self.assertEqual(parse("go down"), [("scroll", "down")])
        self.assertEqual(parse("click the song Aeroplane"), [("click", "aeroplane")])

    def test_a_title_said_partly(self):
        names = ["Paal Dabba - Aeroplane (Music Video) 3 minutes", "Am I Dreaming (Spider-Verse) 4 minutes"]
        self.assertEqual(match("am i dreaming spiders", names), [1])
        self.assertEqual(match("aeroplane video", names), [0])
        self.assertEqual(match("something else entirely", names), [])

    def test_which_one_on_the_screen(self):
        cases = {"play the second song": "#2", "play third song": "#3", "click on the fourth video": "#4",
                 "play song number 5": "#5", "play the last one": "#-1", "the third video": "#3",
                 "Play the second song on YouTube.": "#2"}
        for said, place in cases.items():
            self.assertEqual(parse(said), [("play", place)], said)
        self.assertEqual(parse("play second hand serenade"), [("play", "second hand serenade")])


if __name__ == "__main__":
    unittest.main()


class FromTheLog(unittest.TestCase):
    """Sentences the user's voice produced."""

    def test_numbers_however_they_come_out(self):
        from glide.commands import choice_number
        for heard, meant in (("For.", (4, True)), ("Fourth click.", (4, True)), ("click four", (4, True)),
                             ("the fourth one", (4, True)), ("to", (2, True)), ("Perf, for.", (4, False)),
                             ("Fortnite.", (4, False))):
            self.assertEqual(choice_number(heard), meant, heard)
        for heard in ("Thank you.", "Here we are.", "I love you.", "Click, click.", "open youtube"):
            self.assertIsNone(choice_number(heard), heard)

    def test_near_misses(self):
        from glide.commands import parse
        self.assertEqual(parse("That's the weather."), [("weather", "")])
        self.assertEqual(parse("It's a battery."), [("battery", "")])
        self.assertEqual(parse("Read this page, summarize this page."), [("read_page", ""), ("summarise", "")])
        self.assertEqual(parse("It's a category.")[0][0], "ask")


class FromTheLog(unittest.TestCase):
    def test_words_that_were_misunderstood(self):
        from glide.commands import parse
        for said, step in (("Can you minimize the audio?", ("volume", "-")), ("Next one.", ("key", "next track")),
                           ("Tragedy song.", ("play", "tragedy song")), ("minimize this window", None),
                           ("reduce the music", ("key", "volume down"))):
            if step:
                self.assertEqual(parse(said), [step], said)
            else:
                self.assertEqual(parse(said)[0][0], "window", said)
        for remark in ("this is a nice song", "i love that song"):
            self.assertEqual(parse(remark)[0][0], "ask", remark)

    def test_misheard_everyday_names(self):
        from glide.commands import similar
        apps = ["youtube", "spotify", "whatsapp", "notepad", "steps recorder", "vlc media player"]
        self.assertEqual(similar("spot right", apps), "spotify")
        for other in ("means", "the door", "your eyes", "a new one"):
            self.assertIsNone(similar(other, apps), other)


class SecondLog(unittest.TestCase):
    def test_volume_to_a_number(self):
        from glide.commands import parse
        for said in ("volume up to 90", "turn up the volume to 90", "turn the volume up to 90", "increase the volume to 90 percent",
                     "Volume 90."):
            self.assertEqual(parse(said), [("volume", "90")], said)
        self.assertEqual(parse("volume up"), [("key", "volume up")])

    def test_a_command_after_a_few_words_of_talk(self):
        from glide.commands import parse
        self.assertEqual(parse("That's all. Volume up."), [("key", "volume up")])
        self.assertEqual(parse("Open YouTube. Thank you."), [("open", "youtube")])
        self.assertEqual(parse("Play Mr. Brown"), [("play", "mr. brown")])
        self.assertEqual(parse("type Hello. open youtube")[0][0], "type")
        self.assertEqual(parse("I was talking to him about it. Pause.")[0][0], "ask")

    def test_nearly_a_command(self):
        from glide.commands import nearest
        for said, meant in (("Next to one.", "next one"), ("volume app", "volume up"), ("What type is it?", "what time is it")):
            self.assertEqual(nearest(said), meant)
        for said in ("next month", "calm down", "that's it", "you can put it", "because", "slow down", "holy map"):
            self.assertIsNone(nearest(said), said)
        self.assertEqual(nearest("Holy map", 0.62), "volume up")


class Pauses(unittest.TestCase):
    def test_a_pause_after_the_first_word(self):
        from glide.commands import parse
        self.assertEqual(parse("Open, Spotify."), [("open", "spotify")])
        self.assertEqual(parse("Play, shape of you."), [("play", "shape of you")])
        self.assertEqual(parse("Open, you will do."), [("open", "you will do")])
