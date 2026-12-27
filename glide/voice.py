"""Speech in (Whisper) and speech out (Piper, else Windows voices). All local."""
import collections
import concurrent.futures
import importlib.util
import os
import queue
import re
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
import webrtcvad
import win32com.client
from faster_whisper import WhisperModel

from . import jobs, malayalam, sound, store
from .commands import EVERYDAY, almost, best_song, nearest, parse, similarity, unfinished
from .phrases import HINT
from .talk import HINT_WORDS, QUIET, is_noise

RATE = 16000
FRAME = 480                     # 30 ms
STT_MODEL = "small"         # the multilingual one: far better than small.en on the user's own voice
FAINT = 0.04            # recordings quieter than this are not trusted
THREADS = 4             # one per processor core; more made it slower
# Names the recogniser should expect, which helps with accents. Whole example commands
# are left out: the recogniser sometimes repeated them instead of what was said.
ALIKE = 0.3
# Silence, in frames of 30 ms: start working the words out; the sentence is over; give up waiting for the rest of it.
EARLY, OVER, PATIENT = 8, 19, 50
INDIAN = ("ml", "ta", "te", "kn", "hi", "si", "bn", "mr", "gu", "pa", "ur", "ne", "sa", "sd")
JOIN = 1.6              # seconds between two pieces that may be one sentence
NUMBERS = " One, two, three, four, five, six."        # only while Glide is asking for a number: noise echoes them
MY_WORDS = Path(__file__).parent.parent / "my_words.txt"
PIPER_VOICE = Path.home() / ".cache/glide/voices/en_US-lessac-medium.onnx"


SURE = -0.28             # readings it had never heard scored -0.21 or better, the clearest noise -0.36


def my_model():
    """The recogniser trained on your voice, when there is one and it is switched on."""
    mine = store.path("my-voice")
    return str(mine) if STT_MODEL == "small" and (mine / "model.bin").exists() and store.get("my_voice", True) else STT_MODEL


def load_whisper(name=STT_MODEL):
    """On the graphics card if it works (about six times faster), else on the processor."""
    try:
        torch = importlib.util.find_spec("torch")
        if torch:                       # PyTorch ships the CUDA libraries Whisper needs
            lib = str(Path(torch.origin).parent / "lib")
            os.add_dll_directory(lib)
            os.environ["PATH"] = lib + os.pathsep + os.environ["PATH"]
        model = WhisperModel(name, device="cuda", compute_type="int8_float16")
        list(model.transcribe(np.zeros(RATE, np.float32), language="en")[0])    # fails here if it will fail
        return model, "graphics card"
    except Exception as error:
        print(f"speech recognition cannot use the graphics card: {error}", flush=True)
        model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=THREADS)
        return model, "processor"


class Mic:
    """The microphone, read all the time, so nothing is lost while the last sentence is worked out."""

    def __init__(self, device=None):
        self.frames = queue.Queue(maxsize=200)          # the last 6 seconds
        self.stream = sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=FRAME,
                                        device=device, callback=self._arrived)
        self.stream.start()

    def _arrived(self, data, *_):
        if self.frames.full():
            try:
                self.frames.get_nowait()                # drop the oldest
            except queue.Empty:
                pass
        self.frames.put_nowait(bytes(data))

    def read(self, _frames):
        try:
            return self.frames.get(timeout=2), False
        except queue.Empty:
            raise sd.PortAudioError("the microphone stopped sending sound")

    def flush(self):
        while not self.frames.empty():
            try:
                self.frames.get_nowait()
            except queue.Empty:
                return

    def close(self):
        self.stream.close()


class Ears:
    def __init__(self):
        # Downloaded once, then used offline.
        self.model_name = my_model()
        try:
            self.model, self.device = load_whisper(self.model_name)
        except Exception as error:              # damaged: the ordinary one still works
            print(f"your own voice model could not be used: {error}", flush=True)
            self.model_name = STT_MODEL
            self.model, self.device = load_whisper(STT_MODEL)
        self.plain = None           # the ordinary recogniser, asked whenever the one trained on your voice is not sure
        if self.model_name != STT_MODEL:
            try:
                self.plain = WhisperModel(STT_MODEL, device="cuda" if self.device == "graphics card" else "cpu", compute_type=
                                          "int8_float16" if self.device == "graphics card" else "int8", cpu_threads=THREADS)
            except Exception as error:          # on its own the trained one hears commands in noise
                print(f"no room for both recognisers, using the ordinary one: {error}", flush=True)
                self.model_name = STT_MODEL
                self.model, self.device = load_whisper(STT_MODEL)
        self.level = 0.0            # loudness of the last recording, for the log
        self.unsure = False         # faint or doubtful: Glide asks before acting
        self.bilingual = False      # also understand Malayalam (sends speech to Google)
        self.detector, self.said, self.confidence = None, "", 0.0
        self.stream, self.used = None, 0.0
        self.mic = None             # None: whatever Windows uses
        self.spoke_malayalam = False
        self.hint, self.numbers, self.seen = HINT, False, ""
        self.known = lambda text: False         # words Glide understands though they are not a command
        self.apps = lambda: None                # every name that can be opened
        self.boost = 1.0            # see sound.mic_boost
        self.cut = False            # the last recording ran into the time limit
        if MY_WORDS.exists():
            mine = [w.strip() for w in MY_WORDS.read_text(encoding="utf-8-sig").splitlines()
                    if w.strip() and not w.startswith("#")]
            self.hint = ", ".join([*mine, HINT])
        self.vad = webrtcvad.Vad(2)       # 3 threw away quiet commands
        self.heard = collections.deque(maxlen=200)     # last 6 s of loudness, to learn the background noise
        self.pool = concurrent.futures.ThreadPoolExecutor(1)    # recognising goes on while the microphone is read
        self.carry = collections.deque()        # sound already read that belongs to the next sentence
        self.echo = 0.0                         # how loud Glide's own voice comes back, learnt while it speaks
        self.last = None                        # (sound, when it ended) of a piece that made no sense

    def _song(self, text, audio):
        """After "play", listen again with the names in your song list in mind. Not the first time: noise
        would come out as one of them."""
        songs = store.songs()[:12]
        steps = parse(text)
        if not songs or not re.match(r"(?:play|put on)\b", text.strip(), re.I) or len(steps) != 1:
            return text
        what = steps[0][1]
        if (steps[0][0] not in ("play", "ask", "spotify") or what.startswith("#") or len(text.split()) < 2
                or what in ("popular songs", "it", "that", "this", "music") or re.search(r"\b(?:video|music)\b", text, re.I)):
            return text
        where = re.search(r"(?: (?:on|in|from) (?:my )?(?:spotify|youtube))[.!?]?$", text, re.I)
        end = where[0] if where else ""
        text, whole = text[:len(text) - len(end)] if end else text, text
        if best_song(text, songs):
            return f"play {best_song(text, songs)}{end}"
        again = " ".join(s.text.strip() for s in self._segments(audio, f"Play {', play '.join(songs)}. "))
        found = best_song(again, songs)
        # The names were suggested to it, so what was heard the first time must be at least a little alike.
        return f"play {found}{end}" if found and best_song(text, [found], sure=ALIKE) else whole

    def _app(self, text, audio):
        """"Open GBA": there is no such thing, so listen again with the usual names in mind."""
        steps, names = parse(text), self.apps()
        if not names or len(steps) != 1 or steps[0][0] != "open" or len(text.split()) > 3 or steps[0][1] in names:
            return text
        again = " ".join(s.text.strip() for s in self._segments(audio, f"Open {', open '.join(sorted(EVERYDAY))}. "))
        found = parse(again)
        if len(found) == 1 and found[0][0] == "open" and found[0][1] in EVERYDAY and similarity(steps[0][1], found[0][1]) >= ALIKE:
            return f"open {found[0][1]}"
        return text

    def listen(self, cancelled, on_ready=lambda: None, wait=7.0, longest=10.0, on_level=lambda v: None, held=None,
               on_recorded=lambda: None, on_words=None, patient=False):
        """Record one sentence and return it as text; '' if nothing was said.
        `patient`: wait longer after an unfinished sentence, and join pieces. `on_words` gets the words so far."""
        speech, loud, quiet, self.cut = [], [], 0, False
        before = collections.deque(maxlen=12)
        stream = self._microphone()
        self.boost = sound.mic_boost(self.mic)
        start = time.monotonic()
        on_ready()                  # only now is the microphone really open
        job = first = None          # the words being worked out; the same, when more was said meanwhile
        mark, shown, showing, began, self.seen = 0, 0, None, 0.0, ""
        while not cancelled.is_set():
            data = self.carry.popleft() if self.carry else bytes(stream.read(FRAME)[0])
            volume = float(np.sqrt(np.mean(np.frombuffer(data, np.int16).astype(np.float32) ** 2)))
            voiced = self.vad.is_speech(data, RATE)
            on_level(min(1.0, volume * self.boost / 4000))       # for the window's level bar
            self.heard.append(volume)
            floor = float(np.percentile(self.heard, 10))       # the fan, the room: what is always there
            elapsed = time.monotonic() - start
            if held:                        # push-to-talk: exactly what was said while held
                speech.append(data)
                if not held() or len(speech) * 0.03 > 20:
                    break
            elif speech:
                speech.append(data)
                loud.append(volume)
                # Silence is judged against your own voice too, so room noise cannot
                # keep the recording open.
                spoke = np.percentile(loud, 90)
                gate = max(spoke * 0.15, min(floor * 2.0, spoke * 0.5))
                talking = voiced and volume > gate
                if talking and quiet >= OVER and job:       # you went on: a new command, or the rest of this one?
                    first, mark = job, len(speech) - 1
                if talking:
                    job = None
                quiet = 0 if talking else quiet + 1
                if first and first.done():
                    if self._whole(first.result()):
                        self.carry.extendleft(reversed(speech[max(0, mark - 6):]))
                        speech, job = speech[:mark], first
                        break
                    first = None
                self.cut = len(speech) * 0.03 > longest + (9 if patient and self.long_job else 5 if patient and quiet else 0)
                if self.cut:
                    job = None
                    break
                if quiet == EARLY:
                    job = self.pool.submit(self._work_out, list(speech))
                elif quiet >= OVER and job and job.done():
                    if not (patient and quiet < PATIENT and unfinished(job.result()["text"])):
                        break
                elif (on_words and quiet == 0 and self.device == "graphics card" and len(speech) - shown > 27
                      and len(speech) > 45 and (showing is None or showing.done())):
                    shown = len(speech)
                    showing = self.pool.submit(self._so_far, list(speech), on_words)
            else:
                before.append((data, voiced and volume > floor * 1.3, volume))     # a fan is not a voice
                if sum(v for _, v, _ in before) >= 5:
                    speech = [d for d, _, _ in before]
                    loud = [x for _, v, x in before if v]
                    began = time.monotonic()
                elif elapsed > wait:
                    break
        self.used = time.monotonic()
        on_recorded()
        self.spoke_malayalam, self.said = False, ""
        if len(speech) < (10 if held else 1) or cancelled.is_set():
            self.level, self.unsure = 0.0, False
            return ""
        if job is None:
            job = self.pool.submit(self._work_out, speech)
        found = job.result()
        text, audio = found["text"], found["audio"]
        self.level, self.clipped, self.raw = found["level"], found["clipped"], found["raw"]
        self.unsure, self.confidence = found["unsure"], found["confidence"]
        if patient:
            text, audio = self._joined(text, audio, began)
        if not text:
            print(f"sound but no words (level {self.level:.2f}, {len(speech) * 0.03:.1f}s)", flush=True)
        if self.bilingual:
            return self._bilingual(text, audio)
        steps = parse(text)
        return (steps and steps[0][0] == "ask" and nearest(text)) or text

    @property
    def long_job(self):
        """The words so far are the start of several commands in one sentence."""
        return bool(self.seen) and jobs.begun(self.seen)

    @staticmethod
    def _whole(found):
        """A clear command that needs nothing more."""
        steps = parse(found["text"])
        return bool(steps) and steps[0][0] != "ask" and not found["unsure"] and not unfinished(found["text"])

    def _joined(self, text, audio, began):
        """Two pieces that make no sense alone may be one sentence with a pause in it: listen to them together."""
        steps, before = parse(text), self.last
        unclear = not nearest(text) and (not steps or steps[0][0] == "ask")
        self.last = (audio, time.monotonic(), text) if unclear and self.level >= QUIET and not is_noise(text, self.level) else None
        if not (self.last and before and began - before[1] < JOIN and len(before[0]) + len(audio) < RATE * 14):
            return text, audio
        both = np.concatenate([before[0], audio])
        level, unsure, confidence = self.level, self.unsure, self.confidence
        whole = self.pool.submit(self.transcribe, both).result()
        steps = parse(whole)
        if steps and steps[0][0] != "ask" and not self.unsure and len(whole.split()) > 1:
            print(f"joined: {before[2]!r} + {text!r} -> {whole!r}", flush=True)
            self.last = None
            return whole, both
        self.level, self.unsure, self.confidence = level, unsure, confidence
        return text, audio

    def _so_far(self, frames, on_words):
        """The words up to now, only to be shown: half a sentence is often misheard, so nothing acts on it."""
        try:
            audio = np.frombuffer(b"".join(frames), np.int16).astype(np.float32) / 32768
            peak = max(float(np.percentile(np.abs(audio), 99.5)), 0.003)
            if peak * self.boost < QUIET:
                return
            found = self._segments(np.clip(audio * min(0.7 / peak, 30.0), -1.0, 1.0), beam=1,
                                   temperature=0.0, max_new_tokens=40)       # one try: the final words must not wait for it
            text = " ".join(s.text.strip() for s in found if s.no_speech_prob < 0.6 and s.avg_logprob > -0.8)
            if text and not is_noise(text):
                self.seen = text
                on_words(text)
        except Exception as error:
            print(f"could not show the words: {error!r}", flush=True)

    def _work_out(self, speech):
        """Sound -> the words and how sure they are. Runs beside the microphone."""
        audio = np.frombuffer(b"".join(speech), np.int16).astype(np.float32) / 32768
        self.level = min(1.0, float(np.abs(audio).max()) * self.boost)      # as if the microphone were at full volume
        self.clipped = float(np.mean(np.abs(audio) > 0.98))     # share of the sound that hit the ceiling
        self.raw = audio
        if self.level > 0.003:                  # lift a quiet microphone
            # Judged without the loudest instants, so one click or bump does not leave the voice quiet.
            peak = max(float(np.percentile(np.abs(audio), 99.5)), 0.003)
            audio = np.clip(audio * min(0.7 / peak, 30.0), -1.0, 1.0)
        text = self.transcribe(audio)
        if text and not self.unsure and self.level >= QUIET:
            text = self._app(self._song(text, audio), audio)
        return {"text": text, "audio": audio, "level": self.level, "clipped": self.clipped, "raw": self.raw,
                "unsure": self.unsure, "confidence": self.confidence}

    def _bilingual(self, english, audio):
        """Noise and clear English commands stay on this computer. Otherwise the local model says which
        language it was, and only what is not English goes to Google."""
        steps = parse(english)
        if (steps and steps[0][0] != "ask" and (not self.unsure or self.confidence > -1.0)) or self.known(english):
            return english
        if nearest(english):                    # "next to one"
            return nearest(english)
        if almost(english):                     # close to a command: Glide asks about it
            return english
        nothing = not english or is_noise(english, self.level)
        if nothing and (self.cut or self.level < 0.3):          # louder than that may be Malayalam
            return english
        if self.level < QUIET and (not steps or steps[0][0] == "ask"):     # the room: not worth the wait, nor sending
            return english
        answer = {}

        def ask_google():
            try:
                pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
                answer["heard"], answer["english"] = malayalam.recognise(pcm, RATE)
            except Exception as error:  # no internet, or Google refused
                print(f"Malayalam recognition failed: {error!r}", flush=True)

        chance = self._english_chance(audio)
        print(f"language check: {chance:.2f} English", flush=True)
        if chance >= 0.5:
            return english
        google = threading.Thread(target=ask_google, daemon=True)     # a thread, so it can be given up on
        google.start()
        google.join(10)
        heard, translated = answer.get("heard", ""), answer.get("english", "")
        if not malayalam.SCRIPT.search(heard):
            return english or translated
        print(f"Malayalam: {heard} -> {translated}", flush=True)
        self.spoke_malayalam, self.unsure, self.said = True, False, heard
        if len(translated.split()) == 1 and parse(translated)[0][0] == "ask" and translated.lower().strip(" .") not in HINT_WORDS | EVERYDAY:
            self.spoke_malayalam, self.said = False, ""     # "chicken": judged like any other odd word
            return nearest(translated, sure=0.62) or translated
        # English words said in Malayalam come back odd: "volume up" as "Holy map".
        if len(translated.split()) == 2 and parse(translated)[0][0] == "ask":
            return nearest(translated, sure=0.62) or translated
        return translated

    def _english_chance(self, audio):
        """A multilingual model says which language it was: 0.8 s on the graphics card, 2.6 s without."""
        if not self.detector and STT_MODEL == "small":
            self.detector = self.plain or self.model        # the recogniser already knows both languages
        if not self.detector:
            if self.device == "graphics card":
                try:
                    self.detector = WhisperModel("small", device="cuda", compute_type="int8_float16")
                except Exception as error:      # no room left on the card
                    print(f"language check on the processor: {error}", flush=True)
            self.detector = self.detector or WhisperModel("small", device="cpu", compute_type="int8",
                                                          cpu_threads=THREADS)
        info = self.detector.transcribe(audio, beam_size=1)[1]     # the text itself is never decoded
        chances = dict(info.all_language_probs or [])
        english, best = chances.get("en", 0.0), max(chances.values(), default=0.0)
        # An accent alone lowers the number. English is still first then, and above the Indian languages together.
        if english == best and english > sum(chances.get(k, 0.0) for k in INDIAN):
            return max(english, 0.51)
        return english

    def _microphone(self):
        """The open microphone. Opening it makes a thump about half a second in, so it stays open
        between sentences and the first second after opening is thrown away."""
        if self.stream is None:
            try:
                self.stream = Mic(self.mic)
            except (ValueError, sd.PortAudioError) as error:     # unplugged or renamed
                print(f"microphone {self.mic!r} not usable: {error}", flush=True)
                self.stream = Mic()
            for _ in range(34):
                self.stream.read(FRAME)
        return self.stream

    def interruption(self):
        """For Mouth.speak: called with the loudness just played, True once you are clearly talking over it."""
        if not hasattr(self.stream, "frames"):
            return None
        floor = float(np.percentile(self.heard, 10)) if self.heard else 50.0
        recent, played, votes = collections.deque(maxlen=28), collections.deque(maxlen=22), collections.deque(maxlen=12)
        echo, begun = self.echo * 0.9, None      # `begun`: when its voice first came out, which Bluetooth delays

        def heard(loudness):
            nonlocal echo, begun
            played.append(loudness)
            if begun is None and loudness > 500:
                begun = time.monotonic()
            while not self.stream.frames.empty():
                data = self.stream.frames.get_nowait()
                volume = float(np.sqrt(np.mean(np.frombuffer(data, np.int16).astype(np.float32) ** 2)))
                recent.append(data)
                expected = echo * max(played)
                over = volume > max(floor * 1.8, floor + expected * 2.2, 250 / self.boost)
                if begun is None or time.monotonic() - begun < 2.5 or not over:      # the first second shows what the echo is like
                    if max(played) > 500:                           # what the room adds is not echo
                        echo = self.echo = max(echo, (volume - floor * 1.3) / max(played))
                    over = False
                votes.append(over and self.vad.is_speech(data, RATE))
                if sum(votes) >= 9:
                    self.carry.extend(recent)       # your first words are not lost
                    return True
            return False
        return heard

    def flush(self):
        """Forget what has arrived, for example Glide's own voice."""
        self.carry.clear()
        if hasattr(self.stream, "flush"):
            self.stream.flush()

    def close_microphone(self, idle=0.0):
        if self.stream is not None and time.monotonic() - self.used >= idle:
            self.stream.close()
            self.stream = None

    def transcribe(self, audio):
        try:
            segments = self._segments(audio)
        except Exception as error:      # for example, a video filled the graphics memory
            if self.device != "graphics card":
                raise
            print(f"speech recognition moved to the processor: {error}", flush=True)
            self.model_name, self.plain, self.detector = STT_MODEL, None, None
            self.model = WhisperModel(STT_MODEL, device="cpu", compute_type="int8", cpu_threads=THREADS)
            self.device = "processor"
            segments = self._segments(audio)
        kept = [s for s in segments if s.no_speech_prob < 0.6]
        if self.plain and min((s.avg_logprob for s in kept), default=-9.0) < SURE:
            kept = [s for s in self._segments(audio, model=self.plain) if s.no_speech_prob < 0.6]
        self.unsure = self.level < FAINT or any(s.avg_logprob < -0.8 for s in kept)
        self.confidence = min((s.avg_logprob for s in kept), default=-9.0)
        return " ".join(s.text.strip() for s in kept).strip()

    def _segments(self, audio, lead="", beam=5, model=None, **options):
        # Above 0.2 it starts to make things up out of noise, a different thing each time. It helped none of the 68 recordings.
        options.setdefault("temperature", [0.0, 0.2])
        segments, _ = (model or self.model).transcribe(audio, language="en", beam_size=beam,
                                            initial_prompt=lead + self.hint + (NUMBERS if self.numbers else ""),
                                            condition_on_previous_text=False, without_timestamps=True, **options)
        return list(segments)


MALAYALAM_VOICE = Path.home() / ".cache/glide/voices/ml_IN-meera-medium.onnx"


def speaker():
    """The output that follows Windows: the plain default stays with what was connected when Glide started."""
    for number, device in enumerate(sd.query_devices()):
        if device["max_output_channels"] and device["name"].startswith("Microsoft Sound Mapper"):
            return number
    return None


class Mouth:
    """Create and use on the same thread."""

    def __init__(self):
        self.piper = self.sapi = self.malayalam = None
        self.name, self.rate = PIPER_VOICE.stem, 0.8
        if PIPER_VOICE.exists():
            from piper import PiperVoice
            self.piper = PiperVoice.load(str(PIPER_VOICE))
        else:
            self.sapi = win32com.client.Dispatch("SAPI.SpVoice")
            self.sapi.Rate = 2

    def prepare_malayalam(self):
        """Loaded before it is needed, or the first answer is late."""
        if not self.malayalam and MALAYALAM_VOICE.exists():
            from piper import PiperVoice
            self.malayalam = PiperVoice.load(str(MALAYALAM_VOICE))

    def choose(self, name, rate):
        """Another voice or speed, taken from the settings."""
        self.rate = rate
        if name != self.name:
            self.name = name            # even if it fails, so it is tried once
            file = PIPER_VOICE.with_name(f"{name}.onnx")
            if file.exists():
                from piper import PiperVoice
                self.piper, self.sapi = PiperVoice.load(str(file)), None

    def speak(self, text, cancelled, language="en", interrupted=None):
        """Blocks until said, but ends early when cancelled. True if you talked over it."""
        voice = self.piper
        if language == "ml" and MALAYALAM_VOICE.exists():
            if not self.malayalam:
                from piper import PiperVoice
                self.malayalam = PiperVoice.load(str(MALAYALAM_VOICE))
            voice = self.malayalam
        elif self.sapi:
            self.sapi.Speak(text, 1)                    # 1: don't block
            while not self.sapi.WaitUntilDone(50):
                if cancelled.is_set():
                    self.sapi.Speak("", 3)              # 3: drop what is left
            return
        from piper import SynthesisConfig
        for chunk in voice.synthesize(text, SynthesisConfig(length_scale=self.rate)):     # a brisker voice
            data = bytes(chunk.sample_rate // 7 * 2) + chunk.audio_int16_bytes      # Bluetooth swallows the start
            step = chunk.sample_rate // 10 * 2          # tenth of a second
            with sd.RawOutputStream(samplerate=chunk.sample_rate, channels=1, dtype="int16", device=speaker()) as out:
                for i in range(0, len(data), step):
                    if cancelled.is_set():
                        out.abort()
                        return
                    out.write(data[i:i + step])
                    if interrupted:
                        block = np.frombuffer(data[i:i + step], np.int16).astype(np.float32)
                        if interrupted(float(np.sqrt(np.mean(block ** 2)))):
                            out.abort()
                            return True
