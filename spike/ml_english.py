"""English clips through the same online route, against the rules' answer for what was said."""
import json
import sys

sys.path.insert(0, ".")
import speech_recognition as sr                 # noqa: E402

from glide.commands import parse                # noqa: E402

source = open("spike/results/clips.py", encoding="utf-8").read()
space = {}
exec(source[source.index("PHRASES"):source.index("VOICES")], space)
phrases = space["PHRASES"]
recogniser = sr.Recognizer()
for language in ("ml-IN", "en-IN"):
    right = total = 0
    shown = 0
    for voice in (0, 2, 4):
        for i, phrase in enumerate(phrases):
            with sr.AudioFile(f"spike/results/clips/{voice}_{i}.wav") as audio:
                data = recogniser.record(audio)
            try:
                heard = recogniser.recognize_google(data, language=language)
            except sr.UnknownValueError:
                heard = ""
            said = phrase
            ok = parse(heard) == parse(said)
            right += ok
            total += 1
            if not ok and shown < 6:
                shown += 1
                print(f"   {said!r} -> {heard!r}")
    print(f"{language}: right {right}/{total}")
