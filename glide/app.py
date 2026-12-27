"""The conversation loop, the on-screen marks and the shortcuts."""
import ctypes
import collections
import math
import queue
import re
import sys
import threading
import time
import winsound

import pythoncom
import uiautomation as auto
from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from . import brain, hotkeys, sound, store, themes
from .commands import EVERYDAY, choice_number, is_risky, parse
from .desktop import Desktop, take_foreground
from .engine import Engine
from .malayalam import SCRIPT, translate
from .talk import ASKING, NOISE, ends_talk, is_noise, says_wrong, worth_acting_on
from .tray import Tray
from .ui import Orb, Pointer
from .wake import woken

LONG_REPLY = 60         # letters: anything shorter is over before you could interrupt it
QUIET_LIMIT = 120       # seconds of hearing nothing before the microphone closes
DOING = {"open": "Opening {}", "play": "Playing {}", "search": "Searching", "click": "Clicking {}",
         "double": "Double-clicking {}", "right": "Right-clicking {}", "type": "Typing", "key": "Pressing {}",
         "scroll": "Scrolling {}", "close": "Closing {}", "spotify": "Spotify", "numbers": "Looking", "window": "Window", "greet": "", "yes": "On it", "number": "Clicking", "ask": "Thinking", "weather": "Getting the weather", "read_page": "Reading the page",
         "summarise": "Reading the page", "message": "WhatsApp", "screenshot": "Taking a screenshot",
         "file": "Looking for the file"}
STOP_TYPING = {"stop typing", "stop dictation", "stop dictating", "stop writing"}


def log(message):
    """Goes to glide.log, which is rewritten at every start."""
    print(f"{time.strftime('%H:%M:%S')} {message}", flush=True)


class Signals(QObject):
    status = Signal(str)
    line = Signal(str, str)         # who, what
    state = Signal(str)
    level = Signal(float)
    talking = Signal(bool)
    marks = Signal(list, bool)
    ring = Signal(dict)
    words = Signal(str)             # what is being said, so far
    acting = Signal(str)
    clicked = Signal()
    show_bar = Signal()
    panel = Signal(str, str)        # a window to show: title, text


class Overlay(QWidget):
    """Click-through layer over one screen."""

    def __init__(self, screen):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.screen_ref = screen
        self.setGeometry(screen.geometry())
        self.boxes, self.numbered, self.ringed = [], False, False
        self.pulse = QTimer(self, interval=40)
        self.pulse.timeout.connect(self._beat)
        self.since = 0.0

    def ring(self, element):
        """One thing circled, to show where it is."""
        self.set_marks([element], False)
        self.ringed, self.since = bool(self.boxes), time.monotonic()
        if self.ringed:
            self.pulse.start()

    def _beat(self):
        if time.monotonic() - self.since > 15:
            self.set_marks([], False)
        self.update()

    def set_marks(self, elements, numbered):
        area, ratio = self.screen_ref.geometry(), self.screen_ref.devicePixelRatio()
        origin = area.topLeft()         # Qt keeps each screen's origin in physical pixels
        self.numbered, self.boxes, self.ringed = numbered, [], False
        self.pulse.stop()
        for number, element in enumerate(elements, 1):
            left, top, right, bottom = element["box"]
            x = round((left - origin.x()) / ratio)
            y = round((top - origin.y()) / ratio)
            rect = QRect(x, y, round((right - left) / ratio), round((bottom - top) / ratio))
            if QRect(QPoint(0, 0), area.size()).contains(rect.center()):
                self.boxes.append((number, rect))
        self.setVisible(bool(self.boxes))
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
        if self.ringed:
            self._draw_ring(painter, self.boxes[0][1])
            return
        for number, rect in self.boxes:
            painter.setPen(QPen(QColor(themes.current.accent), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-3, -3, 3, 3), 6, 6)
            if self.numbered:
                tag = QRect(rect.left() - 6, rect.top() - 6, 28, 20)
                painter.setPen(QPen(QColor("white"), 1))
                painter.setBrush(QColor("#131417"))
                painter.drawRoundedRect(tag, 10, 10)
                painter.drawText(tag, Qt.AlignCenter, str(number))


    def _draw_ring(self, painter, rect):
        """Drawn round it as if by hand, then breathing gently."""
        age = time.monotonic() - self.since
        room = 12 + 3 * math.sin(age * 5)
        area = rect.adjusted(-round(room * 1.6), -round(room), round(room * 1.6), round(room))
        colour, glow = QColor(themes.current.accent), QColor(themes.current.accent)
        glow.setAlpha(70)
        drawn = min(1.0, age / 0.6)
        painter.setBrush(Qt.NoBrush)
        for pen in (QPen(glow, 8, Qt.SolidLine, Qt.RoundCap), QPen(colour, 3, Qt.SolidLine, Qt.RoundCap)):
            painter.setPen(pen)
            painter.drawArc(area, 100 * 16, -round(372 * 16 * drawn))


class Interrupt:
    """Ends a recording early: conversation closed, or something was typed."""

    def __init__(self, worker):
        self.worker = worker

    def is_set(self):
        return (self.worker.listening_off.is_set() or not self.worker.jobs.empty()
                or self.worker.holding.is_set())


class Asleep:
    """Ends the wait for "Hey Glide" as soon as there is something else to do."""

    def __init__(self, worker):
        self.worker = worker

    def is_set(self):
        w = self.worker
        return w.conversation.is_set() or w.holding.is_set() or not w.jobs.empty() or not w.wake_on


class Worker(threading.Thread):
    """Runs commands one at a time, away from the window."""

    def __init__(self, signals):
        super().__init__(daemon=True)
        self.signals = signals
        self.jobs = queue.Queue()                  # typed commands
        self.stopped = threading.Event()
        self.listening_off = threading.Event()
        self.conversation = threading.Event()      # set: keep listening after every reply
        self.last_heard = 0.0
        self.told_playing = False   # explained once why chatter is ignored during playback
        self.speak_replies = True
        self.holding = threading.Event()    # push-to-talk key or orb held down
        self.bilingual = False              # understand Malayalam too
        self.language = "en"                # of the command being answered
        self.loading = False
        self.speed = 0.25
        self.wake_on = False                # listen for "Hey Glide"
        self.voice_name, self.rate, self.mic = "en_US-lessac-medium", 0.8, ""
        self.quiet_limit = QUIET_LIMIT
        self.checked_timers = 0.0
        self.recent = collections.deque(maxlen=5)       # the last few lines, for "why?"
        self.remember = lambda who, text: None          # the history, once the app is running
        self.correct = lambda text: text                # words learnt from your voice, likewise
        self.learn = lambda pairs: None
        self.raw = self.last_spoken = ""                # just heard, and the command before "that was wrong"
        self.fixing = None                              # what was heard, while waiting for what you meant
        self.one_shot = False                           # one click, one command
        self.lower_sound = True
        self.save_unclear = False                       # switched on from the settings
        self.last_sound = None                          # the recording of the last command
        self.barge_in = True                            # you may talk over Glide
        self.false_cuts = 0                             # times the room, not you, cut it short
        self.cut_short, self.saying = False, ""         # you did, and what it was saying
        self.lowered = None                             # sound.Lowered, once the app is running
        self.shot_started = 0.0
        self.engine = self.desktop = self.ears = self.mouth = None

    # --- called by the engine ---
    def say(self, text):
        if text == "Thinking.":
            self.signals.status.emit("Thinking...")
            return
        log(f"said: {text}")
        language = self.language
        if language == "ml":
            try:
                text = translate(text.partition(" Try saying")[0], "en", "ml")
            except Exception as error:      # offline: answer in English
                log(f"translation failed: {error!r}")
                language = "en"
        self.recent.append(f"Glide: {text[:120]}")
        self.signals.line.emit("Glide", text)
        self.remember("Glide", text[:200])      # not whole pages
        # On the Stop button or Escape this runs on another thread, so it stays silent.
        if self.speak_replies and self.mouth and threading.current_thread() is self:
            self._aloud(text.partition(" Try saying")[0], language)     # advice is only shown

    def _aloud(self, text, language):
        """Speak, unless you talk over it. While Glide waits for an answer it cannot be interrupted: on loudspeakers
        it might take its own "yes or no" for your answer."""
        engine = self.engine
        asking = self.fixing is not None or getattr(engine, "pending", None) or getattr(engine, "choices", None)
        if self.cut_short and not asking:
            return                          # you are talking: the rest is only shown
        self.signals.state.emit("speaking")
        listen = None
        if self.barge_in and len(text) >= LONG_REPLY and self.false_cuts < 2 and self.conversation.is_set() and not asking and not getattr(engine, "dictating", False):
            listen = getattr(self.ears, "interruption", lambda: None)()
            getattr(self.ears, "flush", lambda: None)()
        options = {"interrupted": listen} if listen else {}
        if self.mouth.speak(text, self.stopped, language, **options):
            log("you talked over it")
            self.cut_short, self.saying = True, text
        else:
            getattr(self.ears, "flush", lambda: None)()      # do not listen to our own voice
            self.cut_short = False
        self.signals.state.emit("working")

    def say_in(self, text, code):
        """Words in another language: always shown, and spoken when there is a voice for it."""
        log(f"said in {code}: {text}")
        self.signals.line.emit("Glide", text)
        self.remember("Glide", text[:200])
        if code not in ("ml", "en"):
            self.show("Translation", text)
        elif self.speak_replies and self.mouth and threading.current_thread() is self:
            self._aloud(text, code)

    def show(self, title, body):
        self.signals.panel.emit(title, body)

    def you(self, text):
        self.recent.append(f"Person: {text}")
        self.signals.line.emit("You", text)
        self.remember("You", text)

    def mark(self, elements, numbered):
        self.signals.marks.emit(elements, numbered)

    def ring(self, element):
        self.signals.ring.emit({"box": element["box"], "name": element["name"]})

    def clear(self):
        self.signals.marks.emit([], False)

    def step(self, text):
        """Which part of a longer job is being done."""
        log(text)
        self.signals.status.emit(text)

    # --- called by the window ---
    def submit(self, text):
        if parse(text) == [("stop", "")]:
            self.stop()     # must not wait behind the command it is meant to stop
        else:
            self.jobs.put(text)

    def hold(self, down):
        if not down:
            self.holding.clear()
            return
        log("push to talk")
        self.stopped.set()          # stop Glide talking over you
        self.holding.set()

    def toggle_talk(self, source):
        if self.conversation.is_set():
            if self.loading:        # a second click must not cancel the first
                self.signals.status.emit("Still loading. I will listen in a moment.")
            else:
                self.end_talk()
            return
        log(f"conversation started by {source}")
        self.last_heard = self.shot_started = time.monotonic()
        self.quiet_limit = 30 if source == "the wake word" else QUIET_LIMIT
        self.listening_off.clear()
        self.conversation.set()
        self.cut_short, self.false_cuts = False, 0
        self._watch(True)
        self.signals.talking.emit(True)

    def _watch(self, on):
        if self.desktop and hasattr(self.desktop, "watch"):
            self.desktop.watch(on)

    def end_talk(self):
        log("conversation ended")
        self.conversation.clear()
        self.listening_off.set()
        self._watch(False)
        if self.engine:
            self.engine.dictating = False
        self.signals.talking.emit(False)

    def stop(self):
        """Runs on the caller's thread so it interrupts work in progress."""
        self.end_talk()
        with self.jobs.mutex:
            self.jobs.queue.clear()
        if self.engine:
            self.engine.stop()
        self.signals.status.emit("Stopped.")

    def run(self):
        self.loading = True
        pythoncom.CoInitialize()
        with auto.UIAutomationInitializerInThread():
            from .voice import Ears, Mouth
            self.desktop = Desktop(self.stopped)
            self.desktop.speed = self.speed
            self.desktop.on_click = self.signals.clicked.emit
            engine = Engine(self.desktop, self, brain.understand)
            engine.stopped = self.stopped
            engine.own, engine.summarise = store.own_commands, brain.summarise
            engine.learn = self._learn_guess
            engine.compose = brain.compose
            engine.write, engine.read_fact = brain.write, brain.read_fact
            engine.rewrite, engine.pick, engine.plan, engine.songs = brain.rewrite, brain.pick, brain.plan, store.songs
            engine.find_button = brain.point
            brain.earlier = lambda: " / ".join(list(self.recent)[:-1])
            self.engine = engine
            self.mouth = Mouth()
            self.signals.status.emit("Loading speech recognition...")
            self.ears = Ears()
            self.ears.known = self._known
            names = self.desktop.apps()
            self.ears.apps = lambda: names
            log(f"speech recognition on the {self.ears.device}")
            self.signals.status.emit("Loading the model...")
            ready = brain.warm_up()
            self.signals.status.emit("Ready." if ready else
                                     "Ollama is not running. Simple commands still work.")
            self.signals.state.emit("ready")
            self.loading = False
            if not ready:                   # Ollama may start after Glide does
                threading.Thread(target=self._wait_for_model, daemon=True).start()
            log("ready")
            while True:
                try:
                    self._settings_now()
                    self._announce()
                    if self.lowered and not self.conversation.is_set():
                        self.lowered.restore()
                    if self.holding.is_set():
                        self._held()
                    elif self.conversation.is_set() and self.jobs.empty():
                        self._converse()
                    elif self.wake_on and self.jobs.empty():
                        self._asleep()
                    else:
                        if not self.conversation.is_set():     # not in use: let the microphone go
                            self.ears.close_microphone(idle=30)
                        self._typed()
                except Exception as error:      # keep the app alive and show what went wrong
                    log(f"error: {error!r}")
                    if self.wake_on and not self.conversation.is_set():   # or it would fail for ever
                        self.wake_on = False
                        log("wake word switched off after an error")
                    self.ears.close_microphone()       # it may be the microphone: reopen next time
                    self.signals.line.emit("Glide", f"Something went wrong: {error}")
                    if self.conversation.is_set():
                        self.end_talk()
                    self.signals.state.emit("ready")

    def _wait_for_model(self):
        for _ in range(15):
            time.sleep(20)
            if brain.warm_up():
                self.signals.status.emit("Ready.")
                return

    def _settings_now(self):
        """Voice, speed and microphone, changed on this thread because it is the one using them."""
        self.mouth.choose(self.voice_name, self.rate)
        if self.bilingual:
            self.mouth.prepare_malayalam()
        if self.ears.mic != (self.mic or None):
            self.ears.close_microphone()
            self.ears.mic = self.mic or None

    def _announce(self):
        """Say the timers that are due."""
        if time.monotonic() - self.checked_timers < 1:
            return
        self.checked_timers = time.monotonic()
        for timer in store.due_timers() + store.due_repeats():
            self.stopped.clear()            # an earlier Stop must not silence the reminder
            self.language = "en"
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
            self.say(f"Reminder: {timer['message']}" if timer["message"] else "Your timer is done.")
            self.signals.state.emit("ready")

    def _asleep(self):
        """Wait for "Hey Glide". Anything else heard is dropped: not shown, logged or kept."""
        self.ears.bilingual = False             # nothing leaves this computer while waiting
        usual = getattr(self.ears, "hint", "")
        self.ears.hint = f"Hey Glide. {usual}"      # or the recogniser rarely knows the name
        try:
            text = self.ears.listen(Asleep(self), on_ready=lambda: None, on_level=lambda v: None, wait=3.0, longest=7.0)
        finally:
            self.ears.hint = usual
        rest = woken(text) if text else None
        # A doubtful "Hey Glide" with nothing after it is often the hint echoed out of noise.
        if rest is None or (not rest and self.ears.unsure):
            return
        log(f"wake word, then {rest!r}")
        self.toggle_talk("the wake word")
        self.stopped.clear()
        self.language = "en"
        if rest:
            self.you(rest)
            self.raw = rest
            self._act(rest, self.ears.unsure)
            self._one_shot_done()
        else:
            self.say("Yes?")
            self.signals.state.emit("ready")

    def _own_command(self, text):
        """One of your own command names, which the chatter filter does not know."""
        return text.lower().strip(" .!?") in getattr(self.engine, "own", dict)()

    def _dictate(self, text):
        """While typing for you, everything heard is typed, except the words that end it."""
        bare = text.strip().strip(".,!? ").lower()
        if not bare or (bare in NOISE and (self.ears.unsure or self.ears.level < 0.3)):
            if time.monotonic() - self.last_heard > self.quiet_limit:
                self.end_talk()
                self.say("I have heard nothing for a while, so I stopped typing.")
                self.signals.state.emit("ready")
            return
        self.last_heard = time.monotonic()
        self.stopped.clear()
        ending = next((p for p in STOP_TYPING if bare == p or bare.endswith(f" {p}")), None)
        if ending:
            before = text[:text.lower().rfind(ending)].rstrip(" ,")
            if before and self.desktop.type(before + " ") is False:
                log("the last words could not be typed")
            self.engine.dictating = False
            self.say("Stopped typing.")
        elif self.desktop.type(text.strip() + " ") is False:
            self.engine.dictating = False
            self.say("I stopped typing because the window changed.")
        self.signals.state.emit("ready")

    def _typed(self):
        try:
            text = self.jobs.get(timeout=0.1)
        except queue.Empty:
            return
        self.you(text)
        self.raw = ""
        self.language = "en"
        if self.bilingual and SCRIPT.search(text):
            self.language, text = "ml", translate(text, "ml", "en")
        self._act(text, unsure=False)

    def _listening(self):
        self.signals.state.emit("listening")
        self.signals.status.emit("Listening... speak now.")

    def _held(self):
        """One command, recorded for exactly as long as the key or orb is held."""
        self.ears.bilingual = self.bilingual
        self.listening_off.clear()
        muted_before = sound.mute(True)         # so a video is not recorded along with you
        getattr(self.ears, "flush", lambda: None)()
        done = []

        def restore():
            if muted_before is not None and not done:
                sound.mute(muted_before)
                done.append(True)
        try:
            text = self.ears.listen(self.listening_off, self._listening, on_level=self.signals.level.emit,
                                    held=self.holding.is_set, on_recorded=restore)
        finally:
            restore()
        self.holding.clear()
        if not self.conversation.is_set():
            self.listening_off.set()
        self.signals.state.emit("working")
        self.raw = text
        text = self.correct(text) if text else text
        if text and self.engine.dictating:
            self._dictate(text)
        elif text:
            log(f"heard: {text!r} (held, level {self.ears.level:.2f})")
            self.language = "ml" if self.ears.spoke_malayalam else "en"
            self.last_heard = time.monotonic()
            self.you(self.ears.said or text)
            self._act(text, self.ears.unsure)
        else:
            self._keep_unclear("")
            self.signals.status.emit("I did not catch that. Hold the key while you speak.")
            self.signals.state.emit("ready")

    def _converse(self):
        self.ears.bilingual = self.bilingual
        start = time.perf_counter()
        noisy, ended = [], []
        dictating = self.engine.dictating
        self.ears.numbers = bool(getattr(self.engine, "choices", None))
        if self.lowered and self.lower_sound:
            self.lowered.lower()
        after_cut, self.cut_short = self.cut_short, False
        text = self.ears.listen(Interrupt(self), self._listening, on_level=self.signals.level.emit,
                                longest=20.0 if dictating else 7.0, patient=not dictating,
                                on_words=None if dictating or self.engine.playing else self.signals.words.emit,
                                on_recorded=lambda: (noisy.append(sound.playing()), ended.append(time.perf_counter())))
        playing = self.engine.playing or any(noisy)     # then only clear commands are followed
        if self.holding.is_set():
            return                      # push-to-talk takes over
        if not self.conversation.is_set():
            self.signals.state.emit("ready")
            return
        if dictating:
            self._dictate(text)
            return
        if after_cut and text and self._own_voice(text):
            log(f"that was my own voice: {text!r}")
            self.false_cuts += 1
            self.ears.echo = max(getattr(self.ears, "echo", 0.0) * 2, 0.05)      # it comes back louder than thought
            return
        if after_cut and self.conversation.is_set() and not (text and self._wanted(text, playing)):
            self.false_cuts += 1            # a television, somebody else: twice, and it stops giving way
        self.raw = text
        text = self.correct(text) if text else text
        if text:
            waited = (ended[0] if ended else time.perf_counter()) - start
            log(f"heard: {text!r} (level {self.ears.level:.2f}, clipped {getattr(self.ears, 'clipped', 0):.1%}, "
                f"listened {waited:.1f}s, "
                f"recognised in {time.perf_counter() - start - waited:.1f}s)")
        if ends_talk(text, self.ears.level):
            self.you(text)
            self.end_talk()
            self.say("Okay, I stopped listening.")
            self.signals.state.emit("ready")
        elif self._wanted(text, playing):
            self.last_heard = time.monotonic()
            self.language = "ml" if self.ears.spoke_malayalam else "en"
            self.you(self.ears.said or text)
            self._act(text, self.ears.unsure)
            self._one_shot_done()
        elif self.one_shot and time.monotonic() - self.shot_started > 10:
            self.signals.status.emit("I did not catch a command. Click me to try again.")
            self._one_shot_done()
        elif is_noise(text, self.ears.level):
            self._quiet_too_long()
        elif playing and text and (not self.told_playing or (self.ears.level > 0.3 and ASKING.search(text.lower()))):
            self.told_playing = True            # never silent about something that sounds like a request
            self.signals.status.emit(f"I heard \u201c{text}\u201d, but sound is playing, so I am not sure it was you. "
                                     "Hold Right Ctrl while you talk: I mute it until you let go.")
        elif len(text.split()) > 1 and (self.ears.unsure or (self.ears.level > 0.3 and not playing)):
            self._keep_unclear(text)            # say so rather than ignore it silently
            self.signals.status.emit(f"I heard \u201c{text}\u201d but did not take it as a command.")
        else:
            self._quiet_too_long()

    def _keep_unclear(self, heard, sound=None):
        """Keep the recording on this computer, so you can tell Glide later what it was."""
        sound = getattr(self.ears, "raw", None) if sound is None else sound
        if self.save_unclear and sound is not None and len(sound):
            try:
                store.add_unclear(sound, heard)
            except OSError as error:
                log(f"could not keep the recording: {error!r}")

    def _own_voice(self, text):
        """Mostly the words Glide was just saying."""
        heard, saying = re.findall(r"\w+", text.lower()), set(re.findall(r"\w+", self.saying.lower()))
        return len(heard) > 1 and sum(w in saying for w in heard) >= 0.7 * len(heard)

    def _quiet_too_long(self):
        if time.monotonic() - self.last_heard > self.quiet_limit:
            self.end_talk()         # do not leave a forgotten microphone open
            self.say("I have heard nothing for a while, so I stopped listening.")
            self.signals.state.emit("ready")

    def _wanted(self, text, playing):
        """Is this for Glide, or the room?"""
        if not text or is_noise(text, self.ears.level):
            return False
        choices, pending = getattr(self.engine, "choices", None), getattr(self.engine, "pending", None)
        if self.ears.spoke_malayalam or self._own_command(text) or (choices and choice_number(text)):
            return True
        if says_wrong(text):
            return bool(self.last_spoken)
        steps = parse(text)
        if self.fixing is not None:         # but a video must not answer for you
            return not playing or (bool(steps) and steps[0][0] != "ask")
        if steps and steps[0][0] in ("yes", "number") and not (choices or pending):
            return False            # an answer to nothing: somebody else talking
        return worth_acting_on(text, self.ears.unsure, playing, self.ears.level)

    @staticmethod
    def _bare(text):
        return text.strip().strip(".,!? ").lower().replace("\u2019", "'")

    def _known(self, text):
        """Needs no language check: a name, "that was wrong", your own command, or something learnt."""
        return bool(text) and (self._bare(text) in EVERYDAY or says_wrong(text) or bool(self._own_command(text))
                               or self.correct(text) != text)

    def _one_shot_done(self):
        """With "one command per click", stop listening unless Glide is waiting for an answer."""
        engine = self.engine
        if self.one_shot and self.conversation.is_set() and not (
                self.fixing is not None or engine.dictating
                or getattr(engine, "choices", None) or getattr(engine, "pending", None)):
            self.end_talk()
            self.signals.state.emit("ready")

    def _learn_guess(self, heard, meant):
        """You said yes to a guess: next time it needs no question."""
        joined = {"and", "then"} & set(self._bare(heard).split())         # "open X and pause" is more than X
        if len(parse(heard)) == 1 and not joined and not is_risky(meant):
            self.learn({heard: meant})

    def _correcting(self, text, unsure=False):
        """Handles "that was wrong" and the sentence after it. True if there is nothing more to do."""
        if says_wrong(text):
            if not self.last_spoken:
                self.say("Tell me that right after I get something wrong.")
                return True
            self.fixing = self.last_spoken
            self._keep_unclear(self.fixing, self.last_sound if self.last_sound is not None else ())
            self.say(f"Sorry. I heard: {self.fixing.strip(' .')}. What did you mean? Say it or type it.")
            return True
        if self.fixing is None:
            return False
        heard, self.fixing, self.last_spoken = self.fixing, None, ""
        steps = parse(text)
        if not steps or steps[0][0] == "stop":
            self.say("Okay, never mind.")
            return True
        known = parse(heard)
        # A clear command keeps its own meaning, or one mistake would break it for good.
        if (steps[0][0] != "ask" and not unsure and self._bare(heard) != self._bare(text)
                and len(self._bare(heard)) >= 4 and not is_noise(heard) and not is_risky(text)
                and known and known[0][0] in ("ask", "open", "play", "search", "click", "close", "window")
                and self.engine_would_fail(known[0])):
            self.learn({heard: text.strip()})
            self.signals.status.emit(f"I will remember: \u201c{heard}\u201d means \u201c{text}\u201d.")
        else:
            self.signals.status.emit(f"I will do it now, but \u201c{heard}\u201d keeps its own meaning.")
        return False

    def engine_would_fail(self, step):
        """Not a real command: free talk, or a name that does not exist."""
        action, argument = step
        if action in ("open", "close"):
            return argument not in self.desktop.apps()
        return action in ("ask", "click", "play", "search") and argument not in ("#here", "popular songs")

    def _act(self, text, unsure):
        self.signals.state.emit("working")
        if self._correcting(text, unsure):
            self.signals.state.emit("ready")
            return
        steps = parse(text)
        if self.raw and not (steps and steps[0][0] in ("yes", "stop", "number")):    # "no" is not what went wrong
            self.last_spoken = self.raw
            self.last_sound = getattr(self.ears, "raw", None)
        steps = parse(text)
        log(f"doing: {steps}")
        if steps and steps[0][0] in DOING:
            self.signals.acting.emit(DOING[steps[0][0]].format(steps[0][1].replace("#", "number ")))
        start = time.perf_counter()
        if unsure:
            self.engine.check(text)
        else:
            self.engine.handle(text)
        log(f"finished in {time.perf_counter() - start:.1f}s")
        self.last_heard = time.monotonic()
        if self.engine.dictating and not self.conversation.is_set():
            self.toggle_talk("dictation")
        self.signals.state.emit("ready")


def stay_in_memory(megabytes=700):
    """When memory is short Windows puts idle programs away, and the next command then took 5 to 12 seconds."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetProcessWorkingSetSizeEx.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint32]
    if not kernel.SetProcessWorkingSetSizeEx(kernel.GetCurrentProcess(), megabytes << 20, 3000 << 20, 1):      # 1: keep at least that
        log(f"could not keep Glide in memory: {ctypes.get_last_error()}")


def bring_up(bar):
    bar.open_typing()
    take_foreground(int(bar.typing.winId()))
    bar.typing.entry.setFocus()


def main():
    app = QApplication(sys.argv)
    stay_in_memory()
    app.setQuitOnLastWindowClosed(False)
    signals = Signals()
    worker = Worker(signals)
    orb = Orb(worker)
    pointer = Pointer()
    overlays = [Overlay(screen) for screen in app.screens()]

    orb.captions.keep = lambda: bool(worker.conversation.is_set() and worker.engine
                                     and (worker.engine.pending or worker.engine.choices))
    signals.status.connect(orb.show_status)
    signals.line.connect(orb.add_line)
    signals.state.connect(orb.set_state)
    signals.level.connect(orb.set_level)
    signals.talking.connect(orb.set_talking)
    signals.acting.connect(pointer.begin)
    signals.clicked.connect(pointer.click)
    signals.state.connect(lambda name: pointer.finish() if name in ("ready", "listening") else None)
    signals.marks.connect(lambda elements, numbered:
                          [o.set_marks(elements, numbered) for o in overlays])
    signals.ring.connect(lambda element: [o.ring(element) for o in overlays])
    signals.words.connect(orb.show_words)
    signals.show_bar.connect(lambda: bring_up(orb))
    signals.panel.connect(orb.show_panel)
    worker.remember = store.add_history
    worker.correct, worker.learn = store.corrected, store.learn
    worker.lowered = sound.Lowered(lambda value: store.put("lowered", value), lambda: store.get("lowered"))

    def sound_back():
        worker.lower_sound = False          # the other thread must not turn it down again
        worker.lowered.restore()
    app.aboutToQuit.connect(sound_back)
    app.aboutToQuit.connect(brain.stop_server)

    tray = Tray(worker, orb)
    signals.state.connect(tray.set_state)
    signals.acting.connect(tray.set_task)
    signals.line.connect(tray.add_line)
    orb.themed = tray.new_theme
    app.aboutToQuit.connect(tray.hide)       # or a dead icon stays by the clock

    hotkeys.start(on_show=signals.show_bar.emit, on_talk=lambda: worker.toggle_talk("Ctrl+Alt+Space"),
                  on_stop=worker.stop, on_problem=signals.status.emit,
                  on_hold=worker.hold)

    worker.start()
    orb.restore_place()
    orb.show()
    tray.show()
    sys.exit(app.exec())
