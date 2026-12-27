"""Read some sentences aloud so Glide can learn how your voice comes out. Everything stays on this computer."""
import ctypes
import json
import re
import threading
import wave

import numpy as np

from glide import store
from glide.commands import is_risky, parse
from glide.phrases import MALAYALAM, MORE, PHRASES, THIRD
from glide.talk import NOISE
from glide.voice import RATE, Ears

def words(text):
    text = text.lower().replace("you tube", "youtube").replace("what's", "what is")
    text = re.sub(r"\b([ap])\.m\b\.?", r"\1m", text.replace("5", "five") if "50" not in text else text)
    text = text.replace("minimise", "minimize").replace("what's app", "whatsapp").replace("50", "fifty").replace("2nd", "second")
    return re.findall(r"[a-z0-9]+", text.replace("note pad", "notepad").replace("screen shot", "screenshot"))


def worth_learning(said, heard):
    """A safe correction: what came out is not itself a command, so nothing else is taken over."""
    steps = parse(heard)
    return (len(store.bare(heard)) >= 4 and store.bare(heard) not in NOISE and len(words(said)) > 0
            and said not in ("four", "Hey Glide", "that was wrong") and not is_risky(said) and bool(steps) and steps[0][0] == "ask")


def save(audio, file):
    with wave.open(str(file), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())


def read_all(ears, ask, turn, folder, phrases=PHRASES, mark=""):
    results = []
    for number, phrase in enumerate(phrases, 1):
        ears.numbers = phrase == "four"         # as when Glide has asked which one
        ask(f"\n[{turn}/2  {number}/{len(phrases)}]  Press Enter, then say:   {phrase.upper()}  ")
        ears.flush()
        ears.raw = None
        heard = ears.listen(threading.Event(), wait=6.0, longest=7.0)
        right = words(heard) == words(phrase)
        print(f"      heard: {heard or '(nothing)'}" + ("    OK" if right else ""))
        if ears.raw is not None:
            save(ears.raw, folder / f"{mark}{turn}-{number:02}.wav")
        results.append({"said": phrase, "heard": heard, "level": round(float(ears.level), 3),
                        "clipped": round(float(getattr(ears, "clipped", 0)), 4)})
    return results


def read_malayalam(ears, ask, folder):
    print("\nNow some Malayalam, once each.")
    found = 0
    for number, phrase in enumerate(MALAYALAM, 1):
        ask(f"\n[{number}/{len(MALAYALAM)}]  Press Enter, then say:   {phrase}  ")
        ears.flush()
        ears.raw = None
        ears.listen(threading.Event(), wait=6.0, longest=7.0)
        if ears.raw is not None:
            save(ears.raw, folder / f"ml-{number:02}.wav")
            chance = ears._english_chance(ears.raw)
            found += chance < 0.5
            print("      sounded like " + ("Malayalam    OK" if chance < 0.5 else "English"))
        else:
            print("      (nothing heard)")
    print(f"\nRecognised as Malayalam: {found} of {len(MALAYALAM)}.")


def main(ears, ask=input, phrases=PHRASES, mark=""):
    folder = store.path("voice")
    folder.mkdir(exist_ok=True)
    print("\nRead each sentence in your normal voice, the way you talk to Glide.")
    print("Pause videos and music first. The recordings stay on this computer:", folder)
    first = read_all(ears, ask, 1, folder, phrases, mark)
    learnt = {r["heard"]: r["said"] for r in first if words(r["heard"]) != words(r["said"])
              and worth_learning(r["said"], r["heard"])}
    store.learn(learnt)
    print(f"\nLearnt {len(learnt)} of the ways your words came out. Now once more, to test.")
    second = read_all(ears, ask, 2, folder, phrases, mark)
    plain = sum(words(r["heard"]) == words(r["said"]) for r in second)
    helped = sum(words(store.corrected(r["heard"])) == words(r["said"]) for r in second)
    loud = sum(r["clipped"] > 0.001 for r in first + second)
    quiet = sum(r["level"] < 0.1 for r in first + second)
    (folder / f"{mark}results.json").write_text(json.dumps({"first": first, "second": second}, indent=1), encoding="utf-8")
    print(f"\nSecond reading: {plain} of {len(phrases)} exactly right, {helped} with what was learnt.")
    if loud > len(phrases) // 4:
        print(f"Your microphone is TOO LOUD: {loud} recordings were cut off at the top, which spoils the words.\n"
              "In Windows: Settings, System, Sound, your microphone: lower the input volume to about 70.")
    elif quiet > len(phrases) // 2:
        print("Your microphone is very quiet. Raise its input volume in Windows sound settings.")
    if mark == "more-":
        read_malayalam(ears, ask, folder)
    ask("\nDone. To let Glide learn from this, open Teach my voice again and choose 4. Press Enter to close.")


if __name__ == "__main__":
    if ctypes.windll.kernel32.OpenMutexW(0x00100000, False, "Glide.running"):
        input("Please close Glide first (right-click its tray icon, Quit Glide). Press Enter to close.")
    else:
        done = [(store.path("voice") / f"{m}results.json").exists() for m in ("", "more-", "third-")]
        lists = [(PHRASES, ""), (MORE, "more-"), (THIRD, "third-")]
        for n, what in enumerate(("everyday commands", "songs, apps, Malayalam", "the commands misheard most (5 minutes)"), 1):
            print(f"{n} = practice: {what}" + ("   you have done this one" if done[n - 1] else ""))
        print("4 = train Glide on my recordings (about 25 minutes)")
        usual = str(done.index(False) + 1 if False in done else 4)
        chosen = input(f"Which one? Enter = {usual}: ").strip() or usual
        if chosen == "4":
            from glide.learn import everything
            try:
                everything()
            except Exception as error:
                print(f"It did not work, and nothing was changed.\n{error}")
            input("Press Enter to close.")
        elif chosen in ("1", "2", "3"):
            print("Loading...")
            phrases, mark = lists[int(chosen) - 1]
            main(Ears(), phrases=phrases, mark=mark)
