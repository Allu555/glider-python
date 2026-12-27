"""You read some commands once; Glide and Windows both listen, and the results are put side by side.
The Windows one sends your voice to Microsoft, so it asks first. No sound is saved."""
import asyncio
import ctypes
import json
import threading
import time
import winreg

import numpy as np

from glide import store
from glide.phrases import MORE, PHRASES, THIRD

READ = ["open YouTube", "open Gmail", "open settings", "pause", "search cooking videos", "set volume to fifty",
        "play Shape of You", "play Malayalam songs", "what time is it", "minimize this window",
        # never practised, so neither has an advantage
        "make the video small", "maximize", "close tab", "go to the bottom of the page", "find rice on this page",
        "who is Mohanlal", "convert five km to miles", "open YouTube and find a cooking video and play it",
        "remind me to call my friend tomorrow", "write a short poem about rain"]
NOT_ALLOWED = -2147199735           # 0x80045509: "online speech recognition" is off in Windows


def allowed():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Speech_OneCore\Settings\OnlineSpeechPrivacy")
        return winreg.QueryValueEx(key, "HasAccepted")[0] == 1
    except OSError:
        return False


class Windows:
    """Windows' dictation in Indian English, without its window."""
    def __init__(self):
        from datetime import timedelta
        from winsdk.windows.globalization import Language
        from winsdk.windows.media import speechrecognition as sr
        self.loop = asyncio.new_event_loop()
        self.it = sr.SpeechRecognizer(Language("en-IN"))
        self.it.constraints.append(sr.SpeechRecognitionTopicConstraint(sr.SpeechRecognitionScenario.DICTATION, "dictation"))
        self.it.timeouts.initial_silence_timeout = timedelta(seconds=7)
        self.it.timeouts.end_silence_timeout = timedelta(seconds=0.8)
        self.open = threading.Event()
        self.it.add_state_changed(lambda _, e: self.open.set() if e.state == sr.SpeechRecognizerState.CAPTURING else None)
        self.loop.run_until_complete(self._wait(self.it.compile_constraints_async()))

    @staticmethod
    async def _wait(work):
        return await work

    def listen(self):
        """The words, '' for nothing. Blocks until you stop talking."""
        self.open.clear()
        return self.loop.run_until_complete(asyncio.wait_for(self._wait(self.it.recognize_async()), 25)).text


class Glide:
    """The same moment through Glide's own recogniser."""
    def __init__(self):
        from glide.voice import FRAME, Ears, Mic
        self.ears, self.mic, self.frame = Ears(), Mic(), FRAME

    def record(self, until):
        self.mic.flush()
        frames = []
        while not until.is_set():
            frames.append(self.mic.read(self.frame)[0])
        return frames

    def understand(self, frames):
        start = time.perf_counter()
        return self.ears._work_out(frames)["text"], time.perf_counter() - start


def stopped_talking(frames):
    """How many seconds of quiet are at the end."""
    loud = np.array([np.sqrt(np.mean(np.frombuffer(f, np.int16).astype(np.float32) ** 2)) for f in frames])
    if not len(loud):
        return 0.0
    voice = np.where(loud > max(np.percentile(loud, 95) * 0.15, np.percentile(loud, 10) * 2))[0]
    return (len(loud) - 1 - voice[-1]) * 0.03 if len(voice) else 0.0


def one(phrase, glide, windows):
    """One reading heard by both: (Glide's words, its seconds, Windows' words, its seconds)."""
    done, kept, heard = threading.Event(), [], {}

    def windows_side():
        try:
            heard["text"] = windows.listen()
        except Exception as error:
            heard["error"] = error
        done.set()
    side = threading.Thread(target=windows_side, daemon=True)
    side.start()
    while not windows.open.wait(0.05) and not done.is_set():
        pass
    if not done.is_set():
        print(f"      SPEAK NOW:   {phrase.upper()}", flush=True)
    kept = glide.record(done)
    side.join()
    if "error" in heard:
        raise heard["error"]
    text, took = glide.understand(kept)
    return text, 0.57 + took, heard["text"], stopped_talking(kept)     # Glide waits 0.57 s to be sure you have finished


def table(rows):
    """The result in plain words."""
    practised = {p.lower() for p in [*PHRASES, *MORE, *THIRD]}
    lines = []
    for name, some in (("Commands you have practised", [r for r in rows if r["said"].lower() in practised]),
                       ("Sentences not on the practice lists", [r for r in rows if r["said"].lower() not in practised]), ("All together", rows)):
        if some:
            lines.append(f"{name}: Glide {sum(r['glide_ok'] for r in some)}, Windows {sum(r['windows_ok'] for r in some)}, of {len(some)}")
    if rows:
        lines.append(f"Answer ready after your last word: Glide {np.median([r['glide_s'] for r in rows]):.1f} s, "
                     f"Windows {np.median([r['windows_s'] for r in rows]):.1f} s")
        gap = sum(r["glide_ok"] for r in rows) - sum(r["windows_ok"] for r in rows)
        lines.append("Too close to call: a difference of one or two can be luck." if abs(gap) < 3
                     else f"{'Glide' if gap > 0 else 'Windows'} understood you better.")
    return "\n".join(lines)


def main(ask=input, make_glide=Glide, make_windows=Windows):
    from glide.score import right
    from teach import words
    print("\nThis compares Glide's hearing with the one in Windows. You read 20 short commands, once each.\n\n"
          "Glide's part stays on this computer.\nThe Windows part SENDS WHAT YOU SAY TO MICROSOFT over the internet, only while a command is being read.\n"
          "Pause videos and music, and do not say anything private.")
    if ask("\nType YES to agree, or just press Enter to stop: ").strip().lower() != "yes":
        print("Nothing was recorded or sent.")
        return None
    if not allowed():
        print("\nWindows does not allow it yet. Open Settings > Privacy & security > Speech, turn on\n"
              "'Online speech recognition', then start this test again. (Turn it off afterwards if you like.)")
        return None
    print("Loading...")
    glide, windows = make_glide(), make_windows()
    rows = []
    for n, phrase in enumerate(READ, 1):
        if ask(f"\n[{n}/{len(READ)}]  Next: {phrase.upper()}\n      Press Enter, wait for SPEAK NOW (or type stop): ").strip().lower() == "stop":
            break
        try:
            mine, mine_s, theirs, theirs_s = one(phrase, glide, windows)
        except Exception as error:
            if getattr(error, "winerror", None) == NOT_ALLOWED:
                print("Windows refused: 'Online speech recognition' is off in Settings > Privacy & security > Speech.")
                break
            print(f"      Windows could not listen ({error!r}). Skipped.")
            continue
        rows.append({"said": phrase, "glide": mine, "glide_ok": right(phrase, mine, words), "glide_s": round(mine_s, 2),
                     "windows": theirs, "windows_ok": right(phrase, theirs, words), "windows_s": round(theirs_s, 2)})
        for name in ("glide", "windows"):
            print(f"      {name.capitalize():8} {'OK   ' if rows[-1][name + '_ok'] else 'WRONG'} {rows[-1][name] or '(nothing)'}")
    print("\n" + "=" * 60 + "\n" + table(rows) + "\n" + "=" * 60)
    store.path("compare.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return rows


if __name__ == "__main__":
    if ctypes.windll.kernel32.OpenMutexW(0x00100000, False, "Glide.running"):
        print("Please close Glide first (right-click its tray icon, Quit Glide).")
    else:
        main()
    input("\nPress Enter to close.")
