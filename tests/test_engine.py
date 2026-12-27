import unittest

from glide.engine import Engine


class FakeDesktop:
    def __init__(self, names):
        self.names = names
        self.done = []

    def elements(self):
        return [{"name": n, "type": "Button", "box": (i, 0, i + 1, 1)} for i, n in enumerate(self.names)]

    def click(self, element, kind="click"):
        self.done.append((kind, element["name"], element["box"][0]))
        return True

    def key(self, combo):
        self.done.append(("key", combo))

    def type(self, text):
        self.done.append(("type", text))

    def scroll(self, direction):
        self.done.append(("scroll", direction))

    def apps(self):
        return ["youtube", "calculator", "notepad"]

    def find_files(self, name):
        return []

    def title(self):
        return ""

    def open(self, name):
        if name not in self.apps():
            return False
        self.done.append(("open", name))
        return True

    def search(self, where, query):
        self.done.append(("search", where, query))
        return True


class Player(FakeDesktop):
    def play(self, what):
        self.done.append(("play", what))


class FakeUI:
    def __init__(self):
        self.said = []
        self.shown = []

    def say(self, text):
        self.said.append(text)

    def mark(self, elements, numbered):
        self.shown.append(([e["name"] for e in elements], numbered))

    def clear(self):
        self.shown.append(([], False))


def make(names=("Save", "Save As", "Delete", "Close", "Close"), plan=()):
    desktop, ui = FakeDesktop(list(names)), FakeUI()
    return Engine(desktop, ui, lambda words, apps, names: list(plan)), desktop, ui


class Flow(unittest.TestCase):
    def test_clear_match_clicks_at_once(self):
        engine, desktop, _ = make()
        engine.handle("click save")
        self.assertEqual(desktop.done, [("click", "Save", 0)])

    def test_duplicates_ask_for_a_number(self):
        engine, desktop, ui = make()
        engine.handle("click close")
        self.assertEqual(desktop.done, [])
        self.assertEqual(ui.shown[-1], (["Close", "Close"], True))
        engine.handle("two")
        self.assertEqual(desktop.done, [("click", "Close", 4)])

    def test_risky_needs_yes(self):
        engine, desktop, _ = make()
        engine.handle("click delete")
        self.assertEqual(desktop.done, [])
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "Delete", 2)])

    def test_risky_cancelled(self):
        engine, desktop, _ = make()
        engine.handle("click delete")
        engine.handle("no")
        engine.handle("yes")
        self.assertEqual(desktop.done, [])

    def test_corrected_open_runs_at_once(self):
        engine, desktop, _ = make(plan=[("open", "youtube")])
        engine.handle("open yootoob")
        self.assertEqual(desktop.done, [("open", "youtube")])

    def test_corrected_click_needs_yes(self):
        engine, desktop, _ = make(plan=[("click", "Save")])
        engine.handle("keep my work")
        self.assertEqual(desktop.done, [])
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "Save", 0)])

    def test_model_cannot_answer_yes_or_invent_targets(self):
        engine, desktop, ui = make(plan=[("yes", ""), ("open", "evil.example"), ("click", "Format disk")])
        engine.handle("click delete")
        engine.handle("no")
        engine.handle("do something odd")
        self.assertEqual(desktop.done, [])
        self.assertIn("another way", ui.said[-1])

    def test_model_finds_nothing(self):
        engine, desktop, ui = make()
        engine.handle("make me a sandwich")
        self.assertEqual(desktop.done, [])
        self.assertIn("another way", ui.said[-1])

    def test_search(self):
        engine, desktop, _ = make()
        engine.handle("search cats on youtube")
        self.assertEqual(desktop.done, [("search", "youtube", "cats")])

    def test_missing_button_stops_the_remaining_steps(self):
        engine, desktop, _ = make()
        engine.handle("click banana then type hello")
        self.assertEqual(desktop.done, [])

    def test_remaining_steps_resume_after_yes(self):
        engine, desktop, _ = make()
        engine.handle("click delete then press enter")
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "Delete", 2), ("key", "enter")])

    def test_a_new_command_drops_the_pending_one(self):
        engine, desktop, _ = make()
        engine.handle("click delete")
        engine.handle("click save")
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "Save", 0)])

    def test_stop_halts_between_steps(self):
        engine, desktop, _ = make()
        desktop.type = lambda text: engine.stop()
        engine.handle("type a")
        engine.handle("click delete")
        engine.stop()
        engine.handle("yes")
        self.assertEqual(desktop.done, [])

    def test_show_numbers(self):
        engine, desktop, ui = make()
        engine.handle("show numbers")
        engine.handle("2")
        self.assertEqual(desktop.done, [("click", "Save As", 1)])

    def test_delete_key_combo_needs_yes(self):
        engine, desktop, _ = make()
        engine.handle("press shift delete")
        self.assertEqual(desktop.done, [])

    def test_changed_window_cancels_the_confirmation(self):
        engine, desktop, ui = make()
        desktop.target = 1
        engine.handle("click delete")
        desktop.target = 2
        engine.handle("yes")
        self.assertEqual(desktop.done, [])
        self.assertIn("window changed", ui.said[-1])

    def test_changed_window_cancels_the_number(self):
        engine, desktop, _ = make()
        desktop.target = 1
        engine.handle("click close")
        desktop.target = 2
        engine.handle("1")
        self.assertEqual(desktop.done, [])

    def test_unconfirmed_app_window_stops_the_remaining_steps(self):
        engine, desktop, _ = make()
        desktop.open = lambda name: None
        engine.handle("open notepad then type hello")
        self.assertEqual(desktop.done, [])

    def test_failed_typing_stops_the_remaining_steps(self):
        engine, desktop, _ = make()
        desktop.type = lambda text: False
        engine.handle("type a then press enter")
        self.assertEqual(desktop.done, [])

    def test_misspelled_match_needs_yes(self):
        engine, desktop, _ = make(names=("Settings",))
        engine.handle("click setings")
        self.assertEqual(desktop.done, [])
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "Settings", 0)])

    def test_control_enter_needs_yes(self):
        engine, desktop, _ = make()
        engine.handle("press control enter")
        self.assertEqual(desktop.done, [])

    def test_correction_does_not_repeat_finished_steps(self):
        engine, desktop, _ = make()
        asked = []
        engine.understand = lambda words, apps, names: asked.append(words) or []
        engine.handle("type hello then click bananna then press enter")
        self.assertEqual(desktop.done, [("type", "hello")])
        self.assertEqual(asked, ["click bananna"])

    def test_one_bad_step_rejects_the_whole_plan(self):
        engine, desktop, _ = make(plan=[("open", "nosuchapp"), ("type", "secret")])
        engine.handle("do the thing")
        engine.handle("yes")
        self.assertEqual(desktop.done, [])

    def test_correction_keeps_the_later_steps(self):
        engine, desktop, _ = make(plan=[("click", "Save")])
        engine.handle("click bananna then press enter")
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "Save", 0), ("key", "enter")])

    def test_unclear_speech_is_checked_first(self):
        engine, desktop, ui = make()
        engine.check("click save")
        self.assertEqual(desktop.done, [])
        self.assertIn("Is that right", ui.said[-1])
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "Save", 0)])

    def test_unclear_yes_confirms_nothing(self):
        engine, desktop, _ = make()
        engine.handle("click delete")
        engine.check("yes")
        self.assertEqual(desktop.done, [])
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "Delete", 2)])

    def test_full_screen_types_nothing_outside_youtube(self):
        engine, desktop, _ = make()
        desktop.title = lambda: "report.docx - Word"
        engine.handle("full screen")
        self.assertEqual(desktop.done, [])
        desktop.title = lambda: "Song - YouTube - Google Chrome"
        engine.handle("full screen")
        self.assertEqual(desktop.done, [("key", "f")])


class Guessing(unittest.TestCase):
    def test_open_it_asks_what_instead_of_guessing(self):
        engine, desktop, ui = make(plan=[("open", "notepad")])
        engine.handle("open it")
        self.assertEqual(desktop.done, [])
        self.assertEqual(ui.said[-1], "Open what? Say the name.")

    def test_misheard_name_is_asked_about_then_opened(self):
        engine, desktop, ui = make()
        engine.handle("open calcutta")
        self.assertEqual(desktop.done, [])
        self.assertIn("Did you mean calculator?", ui.said[-1])
        engine.handle("yes")
        self.assertEqual(desktop.done, [("open", "calculator")])

    def test_saying_no_opens_nothing(self):
        engine, desktop, _ = make()
        engine.handle("open calcutta")
        engine.handle("no")
        self.assertEqual(desktop.done, [])

    def test_model_may_not_open_an_app_you_never_named(self):
        engine, desktop, ui = make(plan=[("open", "notepad")])
        engine.handle("open views")
        self.assertEqual(desktop.done, [])
        self.assertIn("Did you mean: open notepad?", ui.said[-1])

    def test_model_opens_at_once_what_you_did_name(self):
        engine, desktop, _ = make(plan=[("open", "calculator")])
        engine.handle("get me the calculator thing")
        self.assertEqual(desktop.done, [("open", "calculator")])


if __name__ == "__main__":
    unittest.main()


class Numbers(unittest.TestCase):
    def test_a_sound_alike_picks_the_number(self):
        engine, desktop, ui = make()
        engine.handle("click close")
        engine.handle("to")
        self.assertEqual(desktop.done, [("click", "Close", 4)])

    def test_a_loose_guess_is_asked_about(self):
        engine, desktop, ui = make(names=("A x", "A y", "A z", "A w"))
        engine.handle("show numbers")
        engine.handle("Fortnite.")
        self.assertEqual(desktop.done, [])
        self.assertEqual(ui.said[-1], "Did you say four?")
        engine.handle("yes")
        self.assertEqual(desktop.done, [("click", "A w", 3)])


class JustTheName(unittest.TestCase):
    def test_opens_without_the_model(self):
        class Ui:
            def __getattr__(self, name):
                return lambda *a, **k: None

        def model(*a, **k):
            raise AssertionError("asked the model")
        desktop = FakeDesktop([])
        Engine(desktop, Ui(), model).handle("YouTube.")
        self.assertIn(("open", "youtube"), desktop.done)


class LongNames(unittest.TestCase):
    def test_shortened(self):
        from glide.engine import brief
        self.assertEqual(brief("Ithihasa Malayalam Movie Official Song | Lock Akkikko Mone | 3 minutes"),
                         "Ithihasa Malayalam Movie Official Song")
        self.assertEqual(brief("one two three four five six seven"), "one two three four five six...")


class Bigger(unittest.TestCase):
    def make(self, **kinds):
        engine, desktop, ui = make((), ())
        ui.show = lambda *a: ui.shown.append(a)
        for name, value in kinds.items():
            setattr(engine, name, value)
        return engine, desktop, ui

    def test_play_it_means_what_was_searched(self):
        engine, desktop, _ = self.make()
        desktop.play = lambda what: desktop.done.append(("play", what))
        for said in ("search lofi beats", "play it", "again"):
            engine.handle(said)
        self.assertEqual([d[-1] for d in desktop.done], ["lofi beats"] * 3)

    def test_a_misheard_song_from_your_list(self):
        engine, desktop, _ = self.make(songs=lambda: ["Shape of You", "Tragedy"])
        desktop.play = lambda what: desktop.done.append(what)
        for said in ("Play, shape, or few.", "play tragedy song", "play lofi music"):
            engine.handle(said)
        self.assertEqual(desktop.done[1:], ["Tragedy", "lofi music"])

    def test_a_job_is_shown_then_done_after_yes(self):
        plan = [("search", "google:biryani"), ("note", "try this")]
        engine, desktop, ui = self.make(plan=lambda words: plan)
        import tempfile
        from pathlib import Path
        from glide import store
        old, store.FOLDER = store.FOLDER, Path(tempfile.mkdtemp())
        try:
            engine.handle("find biryani recipes and save the best one in my notes")
            self.assertEqual(desktop.done, [])
            engine.handle("yes")
            self.assertEqual(desktop.done, [("search", "google", "biryani")])
            self.assertEqual(len(store.notes()), 1)
        finally:
            store.FOLDER = old

    def test_a_job_with_an_unsafe_step_is_not_done(self):
        engine, desktop, ui = self.make(plan=lambda words: [("type", "x"), ("key", "enter"), ("search", "google:x")])
        engine.handle("do this: write to my boss and send it now")
        self.assertIsNone(engine.pending)

    def test_words_on_the_picture_are_clicked_when_no_button_has_the_name(self):
        engine, desktop, _ = self.make()
        desktop.read_words = lambda words: [{"name": "Subscribe", "type": "Text", "control": None, "box": (1, 1, 5, 5)}]
        engine.handle("click subscribe")
        self.assertEqual(desktop.done, [("click", "Subscribe", 1)])
        desktop.read_words = lambda words: [{"name": "Delete", "type": "Text", "control": None, "box": (1, 1, 5, 5)}]
        engine.handle("click delete")
        self.assertEqual(len(desktop.done), 1)
        self.assertIsNotNone(engine.pending)


    def test_which_sentences_are_jobs(self):
        asked = []
        engine, desktop, ui = self.make(plan=lambda words: asked.append(words) or [])
        desktop.play = lambda what: None
        for said in ("search for laptops under 50000 and note down the best one", "find biryani recipes and save the best one in my notes",
                     "open youtube and play some relaxing music and remind me in 30 minutes to sleep"):
            engine.handle(said)
        self.assertEqual(len(asked), 3)
        for said in ("what is the difference between a cat and a dog", "play love me like you do and more", "open youtube and play lofi",
                     "add milk and eggs and bread to my list"):
            engine.handle(said)
        self.assertEqual(len(asked), 3, asked[3:])

    def test_again_is_not_harmless_after_typing(self):
        engine, desktop, _ = self.make()
        engine.handle("type hello")
        self.assertFalse(engine._harmless(("again", "")))
        engine.handle("scroll down")
        self.assertTrue(engine._harmless(("again", "")))
