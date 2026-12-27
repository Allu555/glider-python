"""Decides whether to act, ask, or show numbers."""
import re
import threading

import time

from . import extras, jobs, skills, writer
from .talk import ASKING, QUESTION
from .commands import almost, best_song, EVERYDAY, NUMBER_WORDS, choice_number, is_risky, is_weak, match, mentions, parse, similar, sounds_same, spoken

GREETINGS = {"hello": "Hello! What should I do for you?", "how": "I am fine, thank you. What should I do?",
             "thanks": "You are welcome."}
HARMLESS_KEYS = {"play/pause media", "next track", "previous track", "volume mute", "volume up", "volume down"}

# "... and save it", "... and then remind me": a second job, not part of a song or a search.
ALSO = re.compile(r"\band (?:then )?(?:save|note|add|remind|summari[sz]e|write down)\b", re.I)


# Without one of these, a search is only the model's guess at unclear words: ask first.
LOOKUP = re.compile(r"\b(?:search|find|look(?:ing)?|google|youtube|recipes?|score|news|price|cost|weather|videos?|watch|show|"
                    r"learn|information|info|about|online|internet|meaning)\b", re.I)
SHOWN_FOR = 60          # seconds "click it" means the thing circled


def brief(name):
    """The start of a long title: enough to know it, quick to say."""
    words = name.split(" | ")[0].split()
    return " ".join(words[:6]) + ("..." if len(words) > 6 else "")


class Engine:
    def __init__(self, desktop, ui, understand):
        self.desktop = desktop
        self.ui = ui
        self.understand = understand    # (words, apps, button names) -> [(action, argument)]
        self.stopped = threading.Event()
        self.played = self.playing = False     # did Glide start something that makes sound
        self.where = "youtube"                 # the player you last asked for
        self.sentence = ""
        self.reminded = False
        self.undo = None                    # how to take back the last thing
        self.dictating = False
        self.own = lambda: {}               # your own commands: {name: [sentence, ...]}
        self.summarise = lambda text: ""
        self.rewrite = lambda text, wish: ""
        self.compose = lambda what: ""
        self.write = lambda kind, what: iter(())    # a longer text or a program, growing
        self.read_fact = lambda question, text: ""  # an answer found in a text
        self.pick = lambda text, what: ""           # one useful thing out of a page
        self.plan = lambda words: []                # a job -> steps
        self.songs = lambda: []                     # your own list
        self.find_button = lambda words, names: None        # the model's choice among what is on screen
        self.shown = None                           # (element, window, when) last circled
        self.last_steps, self.topic = [], ""        # for "again" and "play it"
        self.job = 0                                # how many steps the sentence had
        self.ui_step = getattr(ui, "step", None) or (lambda text: None)
        self.learn = lambda heard, meant: None      # remember how your words come out
        self._reset()

    def _reset(self):
        self.pending = None             # action waiting for "yes"
        self.choices = None             # (kind, elements) waiting for a number
        self.queue = []                 # steps still to run
        self.asked_about = None         # window the question was about
        self.soft = False               # the question may be answered by an unclear "yes"

    def _window(self):
        return getattr(self.desktop, "target", None)

    def _window_changed(self):
        if self._window() == self.asked_about:
            return False
        self._reset()
        self.ui.clear()
        self.ui.say("The window changed, so I cancelled that.")
        return True

    def stop(self):
        self.stopped.set()
        self.played = self.playing = self.dictating = False
        self._reset()
        self.ui.clear()

    def steps(self, text):
        """What a sentence means, including your own commands."""
        own = self.own().get(text.lower().strip(" .!?"))
        if own:                                 # one level only, so a command cannot call itself
            return [step for sentence in own for step in parse(sentence)]
        return parse(text)

    def answer_number(self, text):
        """While numbers are showing, take the answer in whatever way it was heard."""
        found = choice_number(text) if self.choices else None
        if not found or not 1 <= found[0] <= len(self.choices[1]):
            return False
        number, sure = found
        if sure:
            self._number(number)
        else:
            def chosen():
                self._number(number)
                return False
            name = NUMBER_WORDS[number] if number < len(NUMBER_WORDS) else number
            self._confirm(f"Did you say {name}?", chosen)
        return True

    def _number(self, number):
        if not self.choices or self._window_changed():
            return
        kind, elements = self.choices
        self.choices = self.pending = None
        self.ui.clear()
        if kind == "file":
            self.desktop.open_path(elements[number - 1])
            self._run()
        elif self._click(elements[number - 1], kind):
            self._run()

    def handle(self, text):
        self.stopped.clear()
        if self.answer_number(text):
            return
        steps = self.steps(text)
        if not steps:
            return
        action, argument = steps[0]
        if action not in ("yes", "number"):
            self.sentence = text.lower()
        self.stopped.clear()
        if self._not_an_answer(steps):
            return
        if action == "stop":
            self.stop()
            self.ui.say("Stopped.")
        elif action in ("yes", "number") and (self.pending or self.choices) and self._window_changed():
            return
        elif action == "yes" and self.pending:
            pending, self.pending = self.pending, None
            self.ui.clear()
            if pending() is not False:
                self._run()
        elif action == "number" and self.choices:
            kind, elements = self.choices
            index = int(argument) - 1
            if not 0 <= index < len(elements):
                self.ui.say("There is no such number.")
                return
            self.choices = None
            self.ui.clear()
            if kind == "file":
                self.desktop.open_path(elements[index])
                self._run()
            elif self._click(elements[index], kind):
                self._run()
        elif action in ("yes", "number"):
            self.ui.say("There is nothing to confirm or choose.")
        else:
            self._reset()
            self.ui.clear()
            if action != "again" and action != "undo":
                self.last_steps = list(steps)
            self.queue, self.job = steps, len(steps)
            if action != "undo":            # "undo that" means the last thing only
                self.undo = None
            self.guessed = False        # the model gets one try per sentence
            # Several things asked at once, and not all of them understood: plan it as one job.
            if self._several(text, steps) and self.plan_task(text):
                return
            if self.pending:
                return
            self._run()

    def check(self, text):
        """For speech that was faint or unclear: ask before acting on it."""
        if self.answer_number(text):
            return
        steps = self.steps(text)
        if not steps:
            return
        if self._not_an_answer(steps):
            return
        if steps[0][0] == "stop" or all(self._harmless(step) for step in steps):
            self.handle(text)
        elif steps[0][0] == "yes" and self.pending and self.soft:
            self.handle(text)
        elif steps[0][0] in ("yes", "number"):
            self.ui.say("I did not hear that clearly. Say it again, or type it.")
        elif steps[0][0] == "ask" and not (almost(text) or QUESTION.match(text) or ASKING.search(text.lower())):
            self.ui.say("I did not catch that. Please say it again.")       # no use asking whether nonsense is right
        else:
            def go():
                self.handle(text)
                return False
            self._reset()
            self.stopped.clear()
            self._confirm(f"I heard: {text} Is that right?", go)
            self.soft = all(action in ("open", "search", "play", "scroll") for action, _ in steps)

    def _not_an_answer(self, steps):
        """Chatter while a question is open must not throw the question away."""
        if not (self.pending or self.choices) or any(action != "ask" for action, _ in steps):
            self.reminded = False
            return False
        if self.reminded:               # asked twice: drop the question and treat this as new
            self._reset()
            self.ui.clear()
            return False
        self.reminded = True
        self.ui.say("Please say yes or no." if self.pending else "Say a number, or say no.")
        return True

    def _harmless(self, step):
        """Easy to undo, so worth doing even when the speech was faint."""
        action, argument = step
        if action == "again":
            return all(a != "again" and self._harmless((a, b)) for a, b in self.last_steps)
        if action in skills.HARMLESS:
            return True
        if action == "key":
            return argument in HARMLESS_KEYS
        return action in ("scroll", "play", "window", "wait") or (action == "open" and argument in self.desktop.apps())

    def _run(self):
        while self.queue and not self.stopped.is_set():
            action, argument = self.queue.pop(0)
            self.current, left = (action, argument), len(self.queue)
            if self.job > 1:
                self.ui_step(f"Step {max(1, self.job - left)} of {self.job}: {self._told(self.current)}")
            title = self.desktop.title() if self.queue and hasattr(self.desktop, "wait_for") else ""
            if not self._step(action, argument):
                if not (self.pending or self.choices):
                    if left and self.job > 1 and not self.stopped.is_set():
                        self.ui.say(f"So I did not do the rest: {', '.join(self._told(s) for s in self.queue[:3])}.")
                    self.queue = []     # a failed step cancels the rest
                return
            if self.queue and not self._arrived(action, title):
                self.ui.say(f"The page is taking too long, so I stopped before: {self._told(self.queue[0])}.")
                self.queue = []
                return

    def _arrived(self, action, title):
        """Between two steps: is the page there that the next one needs?"""
        wait, following = getattr(self.desktop, "wait_for", None), self.queue[0]
        if not wait or action not in ("play", "search", "open"):
            return True
        if following[0] == "fullscreen" or (following[0] == "video" and action == "play"):
            return wait("video", title)
        if following[0] == "play" and following[1].startswith("#"):
            return wait("videos", title, max(1, int(following[1][1:])))
        if following[0] in jobs.PAGE and action == "search":
            wait("page", title)             # a page that keeps its title is no reason to stop
        return True

    def _page_key(self, combo, times=1):
        """A key YouTube itself listens to; in its search box it would be typed instead."""
        if getattr(self.desktop, "writing", lambda: False)():
            self.ui.say("The search box is active. Click on the video first, then ask me again.")
            return False
        return all(self.desktop.key(combo) is not False for _ in range(times))

    def _video(self, what):
        if what != "small" and "youtube" not in self.desktop.title().lower():
            self.ui.say("I can do that when a YouTube video is in front.")
            return False
        if what == "small":
            if self.desktop.is_full_screen():
                return self.desktop.key("esc") is not False
            self.ui.say("The video is not in full screen.")
            return False
        if what[0] in "+-":
            tens = max(1, min(60, round(int(what[1:]) / 10)))
            done = self._page_key("l" if what[0] == "+" else "j", tens)
            if done:
                self.undo = lambda: self._page_key("j" if what[0] == "+" else "l", tens)
            return done
        if what in ("ad", "like"):
            names = ("skip ad", "skip") if what == "ad" else ("like this video", "i like this")
            found = next((e for e in self._look() if e["type"] in ("Button", "CheckBox") and e["name"].lower().startswith(names)
                          and "navigation" not in e["name"].lower()), None)
            if not found:
                self.ui.say("I don't see a skip button yet." if what == "ad" else "I can't see the like button.")
                return False
            if what == "like" and getattr(self.desktop, "pressed", lambda e: False)(found):
                self.ui.say("You already like this video.")
                return True
            return self._click(found, "click")
        return self._page_key({"captions": "c", "faster": "shift+.", "slower": "shift+,", "start": "0"}[what])

    def _look(self):
        """What can be clicked, from the live map when there is one."""
        return getattr(self.desktop, "glance", self.desktop.elements)()

    def point(self, what):
        """Circle the thing asked about, without clicking it."""
        page = extras.settings_page(what)
        elements = self._look()
        element, sure = self._pointed(what, elements)
        if not element and page:
            self.ui.say("That is in Windows settings. I am opening it.")
            self.desktop.open_path(page[0])
            for _ in range(12):
                if self.stopped.wait(0.5):
                    return False
                if "settings" in self.desktop.title().lower():
                    elements = self.desktop.elements()
                    element = (self._pointed(what, elements)[0]
                               or next((e for e in elements if page[1] in e["name"].lower()), None))
                    if element:
                        break
            sure = True
            if not element:
                self.ui.say("It is on this page.")
                return True
        if not element:
            seen = getattr(self.desktop, "read_words", lambda words: [])(what)
            element, sure = (seen[0], True) if len(seen) == 1 else (None, False)
        if not element and elements:
            name = self.find_button(what, [e["name"] for e in elements])
            element = next((e for e in elements if e["name"] == name), None)
        if not element:
            self.ui.say(f"I can't see {what} in this window.")
            return False
        self.shown = (element, self._window(), time.monotonic())
        self.ui.ring(element)
        self.ui.say(f"{'Here it is' if sure else 'I think it is this one'}: {brief(element['name'])}. Say 'click it' and I will.")
        return True

    @staticmethod
    def _pointed(what, elements):
        found = match(what, [e["name"] for e in elements])
        return (elements[found[0]], not is_weak(what, elements[found[0]]["name"])) if found else (None, False)

    def _step(self, action, argument):
        """True to carry on with the next step."""
        if action in ("play", "spotify", "search") and not argument.startswith("#"):
            where, _, what = argument.rpartition(":") if action == "search" else ("", "", argument)
            if what in ("it", "that", "this", "that one", "this one"):
                if action == "play" and self.played and not self.playing:
                    return self._step("key", "play/pause media")       # paused: carry on with it
                if self.topic:
                    what = self.topic
                elif action == "search":
                    self.ui.say("Search for what?")
                    return False
                elif action == "play":
                    return self._step("key", "play/pause media")
            elif action != "search":
                what = best_song(what, self.songs()) or what
            if what not in ("it", "that", "this", "that one", "this one", "popular songs"):
                self.topic = what
            argument = f"{where}:{what}" if where else what
        if action in skills.ACTIONS:
            return skills.run(self, action, argument)
        if action == "open":
            if argument in ("it", "this", "that", "them", "one", "app", "application", "program", "window"):      # no name to go on: do not guess
                self.ui.say("Open what? Say the name.")
                return False
            opened = self.desktop.open(argument)
            if opened:
                if argument in ("youtube", "spotify"):
                    self.where = argument
                self.ui.say(f"Opening {argument}.")
                new = getattr(self.desktop, "opened", None)
                if new:                     # only a window that was not there before may be undone
                    self.undo = lambda: self.desktop.close_window(new)
                return True
            if opened is None:
                self.ui.say(f"I started {argument} but did not see its window, so I stopped there.")
                return False
            if self.desktop.find_files(argument):
                return self.open_file(argument, ask=True)
            guess = similar(argument, self.desktop.apps())
            if guess and sounds_same(argument, guess):
                self.queue.insert(0, ("open", guess))
                return True
            if guess:                   # a misheard name: ask, never open a guess unasked
                heard = self.sentence

                def agreed():
                    self.learn(heard, f"open {guess}")       # next time without asking
                    self.queue.insert(0, ("open", guess))
                done = self._confirm(f"I heard {argument}. Did you mean {guess}?", agreed)
                self.soft = True
                return done
            return self._ask(f"I could not find {argument}.")
        if action == "write":
            return writer.run(self, argument)
        if action == "compose":
            self.ui.say("Thinking.")
            text = self.compose(argument)
            if not text or self.stopped.is_set():
                self.ui.say("I could not write that.")
                return False
            put = self.desktop.paste if len(text) > 500 else self.desktop.type      # typing a page out is slow
            done = put(text) is not False
            self.ui.say("I wrote it." if done else "I could not type it. Click where it should go and ask again.")
            return done
        if action == "wait":
            return not self.stopped.wait(float(argument))
        if action == "fullscreen":
            if "youtube" in self.desktop.title().lower():
                return self._page_key("f")                    # anywhere else "f" would be typed
            return self._step("click", "full screen")
        if action == "play" and argument.startswith("#"):
            number = int(argument[1:])
            shown = self.desktop.play_nth("youtube" if "youtube" in self.sentence else self.where, number)
            if shown is not True:
                self.ui.say(f"I can see only {shown} here. Scroll down for more." if shown
                            else "I could not find a video to play on that page.")
                return False
            self.played = self.playing = True
            self.ui.say("Okay.")            # short, so you can carry on
            return True
        if action == "play":
            if self.where == "spotify" and "youtube" not in self.sentence:
                return self._spotify(argument)
            self.where = "youtube"
            done = self.desktop.play(argument) is not False
            if done:
                self.played = self.playing = True
            self.ui.say(f"Playing {argument}.")    # talking after acting, so you do not wait
            return done
        if action == "window":
            verb, what = argument.split(":", 1)
            if not self.desktop.window(verb, what):
                if what and verb != "restore":      # "minimize quote": the name was misheard
                    return self._confirm(f"I don't see {what}. {verb.capitalize()} the window in front?",
                                         lambda: self.queue.insert(0, (action, f"{verb}:")))
                self.ui.say(f"I don't see {what or 'a window'} to {verb}.")
                return False
            if verb == "minimize":
                self.undo = lambda: self.desktop.window("restore", what)
            return True
        if action == "click" and argument == "#here" and self.shown:
            (element, window, when), self.shown = self.shown, None
            if window == self._window() and time.monotonic() - when < SHOWN_FOR:
                return self._click(element, "click")
        if action == "click" and argument == "#here":
            return self.desktop.click_here() is not False
        if action == "greet":
            self.ui.say(GREETINGS[argument])
            return True
        if action == "close":
            if not self.desktop.close(argument):
                # "YouTube, close to you": the name is there, only not where it belongs
                named = (next((n for n in sorted(EVERYDAY) if re.search(rf"\b{n}\b", self.sentence) and n != argument), None)
                         or similar(argument, sorted(EVERYDAY)))
                if named and named != argument:
                    done = self._confirm(f"Did you mean: close {named}?", lambda: self.queue.insert(0, ("close", named)))
                    self.soft = True
                    return done
                self.ui.say(f"I don't see {argument} open.")
                return False
            self.ui.say(f"Closed {argument}.")
            return True
        if action == "spotify":
            return self._spotify(argument)
        if action in ("tab", "close_tab"):
            name = self.desktop.tab(int(argument), close=action == "close_tab")
            if name is None:
                self.ui.say("I could not bring that tab forward, so I closed nothing.")
                return False
            if not isinstance(name, str):
                self.ui.say(f"I see only {name} tab{'s' if name != 1 else ''}." if name else "I don't see any browser tabs.")
                return False
            if action == "close_tab":
                self.undo = lambda: self.desktop.key("ctrl+shift+t")
                self.ui.say(f"Closed {brief(name)}.")
            return True
        if action == "video":
            return self._video(argument)
        if action == "search":
            where, query = argument.split(":", 1)
            # "search cooking" while YouTube is in front means on YouTube.
            if where == "google" and "google" not in self.sentence and "youtube" in self.desktop.title().lower():
                where = "youtube"
            done = self.desktop.search(where, query) is not False
            self.ui.say(f"Searching {where} for {query}.")
            return done
        if action == "type":
            done = self.desktop.type(argument) is not False
            if done:
                self.undo = lambda: self.desktop.key("ctrl+z")
            return done
        if action == "key":
            if "delete" in argument or argument == "ctrl+enter":
                return self._confirm(f"Press {argument}?", lambda: self.desktop.key(argument))
            if argument == "next track" and "youtube" in self.desktop.title().lower():
                return self.desktop.key("shift+n") is not False      # YouTube's own "next video"
            done = self.desktop.key(argument) is not False
            if done and argument == "play/pause media" and self.played:
                self.playing = not self.playing
            return done
        if action == "scroll":
            done = self.desktop.scroll(argument) is not False
            if done:
                self.undo = lambda: self.desktop.scroll("down" if argument == "up" else "up")
            return done
        if action == "numbers":
            elements = self._look()
            return self._choose("click", elements[:60], "Say a number.")       # short: you are waiting to answer
        if action in ("click", "double", "right"):
            elements = self._look()
            found = match(argument, [e["name"] for e in elements])
            if not found:           # the app may not name its buttons: look for the words themselves
                seen = getattr(self.desktop, "read_words", lambda words: [])(argument)
                if len(seen) == 1:
                    return self._click(seen[0], action)
                if seen:
                    return self._choose(action, seen[:20], "Which one? Say a number.")
                return self._ask(f"I can't find {argument}.")
            if len(found) > 1:
                return self._choose(action, [elements[i] for i in found][:20], "Which one? Say a number.")
            element = elements[found[0]]
            if is_weak(argument, element["name"]):
                self.ui.mark([element], False)
                return self._confirm(f"Did you mean {brief(element['name'])}?",
                                     lambda: self.desktop.click(element, action))
            return self._click(element, action)
        if action == "ask" and argument in EVERYDAY and argument in self.desktop.apps():
            return self._step("open", argument)         # just "YouTube": no need to think
        if action == "ask" and argument.startswith("play") and best_song(argument, self.songs()):
            return self._step("play", best_song(argument, self.songs()))        # "play, shape, or fill"
        if action == "ask":
            return self._ask("I didn't get that.")
        return True

    @staticmethod
    def _several(text, steps):
        """Is this a job in several parts that the plain rules would take as one command?"""
        if len(text.split()) < 6 or QUESTION.match(text) or " and " not in text or steps[0][0] in skills.ACTIONS:
            return False
        if any(action == "ask" for action, _ in steps):
            return True
        return steps[0][0] in ("play", "search", "open") and bool(ALSO.search(text))

    def plan_task(self, words):
        """Show the steps for a bigger job and ask first. False if there is no sensible plan."""
        self.ui.say("Thinking.")
        steps = [s for s in self.plan(words) if self._planned(s)][:6]
        if len(steps) < 2:
            return False
        self.ui.show("My plan", "\n".join(f"{n}. {self._told(s)}" for n, s in enumerate(steps, 1)))

        def go():
            self.sentence += " google"          # "search" means Google here, even with YouTube in front
            self.queue, self.job = steps, len(steps)
        self._confirm(f"My plan: {', then '.join(self._told(s) for s in steps)}. Shall I?", go)
        return True

    def _planned(self, step):
        """Only steps that cannot send, delete, buy or type anything."""
        action, argument = step
        return (action in ("search", "play", "scroll", "note", "todo_add", "timer", "alarm", "repeat", "save_page", "summarise")
                or (action == "open" and argument in self.desktop.apps()))

    @staticmethod
    def _told(step):
        action, argument = step
        return {"save_page": f"save {argument or 'a summary'} in your notes", "summarise": "sum up the page",
                "note": f"note down {argument}", "todo_add": f"add {argument} to your list",
                "timer": "set a reminder", "alarm": "set a reminder", "repeat": "set a repeating reminder",
                }.get(action) or spoken(step)

    def open_file(self, name, problem="", ask=False):
        """Open the file called that; if several are, ask which."""
        found = self.desktop.find_files(name)
        if not found:
            self.ui.say(problem or f"I can't find a file called {name}.")
            return False
        if len(found) == 1:
            if ask:                             # you did not say "file", so it may be a mishearing
                return self._confirm(f"Open the file {found[0].name}?", lambda: self.desktop.open_path(found[0]))
            self.desktop.open_path(found[0])
            self.ui.say(f"Opening {found[0].name}.")
            return True
        self.choices, self.asked_about = ("file", found[:5]), self._window()
        self.ui.show("Which file?", "\n".join(f"{n}. {f.name}" for n, f in enumerate(found[:5], 1)))
        self.ui.say(f"I found {len(found[:5])} files. Say a number.")
        return False

    def message(self, name, text):
        """Type it into the chat. Sending is left to you: you can see who it is going to."""
        ready = self.desktop.whatsapp_draft(name, text)
        if ready is not True:
            self.ui.say(ready)
            return False
        self.ui.say(f"I typed it in the chat with {name}. Check it, then press Enter to send.")
        return True

    def _spotify(self, what):
        self.where = "spotify"
        if what in ("it", "this", "that", "music", "some music", "song", "a song", "songs", "something",
                    "the music", "the song"):
            if not self.desktop.open("spotify"):
                self.ui.say("I could not open Spotify.")
                return False
            self.desktop.key("play/pause media")
            self.ui.say("Playing on Spotify.")
        elif self.desktop.spotify("top hits" if what == "popular songs" else what):
            self.ui.say(f"Playing {what} on Spotify.")
        else:
            self.ui.say(f"I searched Spotify for {what} but could not press play. Pick the one you want.")
            return False
        self.played = self.playing = True
        return True

    def _ask(self, problem):
        """The rules failed: let the model work out what the whole sentence meant."""
        if self.guessed:
            self.ui.say(problem)
            return False
        self.guessed = True
        guess = almost(self.sentence) if self.current[0] == "ask" else None
        if guess:                       # "Minimars"
            heard = self.sentence

            def meant():
                self.learn(heard, guess)
                self.queue[:0] = parse(guess)
            done = self._confirm(f"Did you mean: {guess}?", meant)
            self.soft = True
            return done
        start = time.monotonic()
        # Reading the window is the slow part, and a question is not about its buttons.
        elements, apps = [] if QUESTION.match(spoken(self.current)) else self._look(), self.desktop.apps()
        looked = time.monotonic()
        self.ui.say("Thinking.")
        names = [e["name"] for e in elements]
        # Only the step that failed goes to the model. Finished steps must not run again,
        # and the ones still waiting are kept.
        words, rest = spoken(self.current), self.queue
        plan = self.understand(words, apps, names)
        print(f"thought: read the window {looked - start:.1f}s, model {time.monotonic() - looked:.1f}s", flush=True)
        if len(plan) == 1 and plan[0][0] == "say":
            self.queue = rest
            self.ui.say(plan[0][1])
            return True
        if not all(self._allowed(step, apps, names) for step in plan):
            plan = []
        self.queue = []
        if self.stopped.is_set():
            return False
        if not plan:
            self.ui.say(f"{problem} Try saying it another way, or say 'show numbers'.")
            return False

        def run():
            self.queue = [*plan, *rest]

        if plan[0][0] == "search" and self.current[0] == "ask" and not (QUESTION.match(words) or LOOKUP.search(words)):
            where, query = plan[0][1].split(":", 1)
            done = self._confirm(f"I am not sure I heard you. Search {where} for {query}?", run)
            self.soft = True
            return done
        # Harmless, and about what you said. An app whose name you never said is only a guess.
        if all(action in ("search", "scroll", "play") or (action == "open" and mentions(argument, words) >= 0.5)
               for action, argument in plan):
            run()
            return True
        heard = self.sentence
        if len(plan) == 1 and plan[0][0] == "open" and not rest:
            def agreed():
                self.learn(heard, f"open {plan[0][1]}")
                run()
            return self._confirm(f"Did you mean: open {plan[0][1]}?", agreed)
        said = ", then ".join(f"{action} {brief(argument)}" for action, argument in plan)
        return self._confirm(f"Did you mean: {said}?", run)

    @staticmethod
    def _allowed(step, apps, names):
        """The model may only choose from what really exists, and may never answer yes."""
        action, argument = step
        if action == "open":
            return argument in apps
        if action == "click":
            return argument in names
        if action == "search":
            return argument.startswith(("youtube:", "google:"))
        if action == "play":
            return bool(argument)
        if action == "scroll":
            return argument in ("up", "down")
        return action in ("type", "key") and bool(argument)

    def _click(self, element, kind):
        if is_risky(element["name"]):
            self.ui.mark([element], False)
            return self._confirm(f"{element['name']}: are you sure? Say yes or no.",
                                 lambda: self.desktop.click(element, kind))
        if not self.desktop.click(element, kind):
            self.ui.say(f"I did not click {element['name']}. It is covered, or you moved the mouse.")
            return False
        if getattr(self.desktop, "changed", lambda: True)():
            self.ui.say(f"Clicked {brief(element['name'])}.")
        else:                           # never clicked twice: that could undo a Like, or send again
            self.ui.say(f"I clicked {brief(element['name'])}, but nothing seems to have changed.")
        return True

    def _confirm(self, question, action):
        self.pending = action
        self.asked_about = self._window()
        self.ui.say(question)
        return False

    def _choose(self, kind, elements, prompt):
        if not elements:
            self.ui.say("I can't see any buttons in this window.")
            return False
        self.choices = (kind, elements)
        self.asked_about = self._window()
        self.ui.mark(elements, True)
        self.ui.say(prompt)
        return False
