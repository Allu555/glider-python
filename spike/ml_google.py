"""Google's free web recogniser and translator on the synthetic clips."""
import json
import time

import requests
import speech_recognition as sr

from glide.commands import parse

recogniser, session = sr.Recognizer(), requests.Session()
results = []
for clip in json.load(open("spike/results/ml/clips.json", encoding="utf-8")):
    with sr.AudioFile(clip["path"]) as source:
        audio = recogniser.record(source)
    start = time.time()
    try:
        heard = recogniser.recognize_google(audio, language="ml-IN")
    except sr.UnknownValueError:
        heard = ""
    english = ""
    if heard:
        reply = session.get("https://translate.googleapis.com/translate_a/single", timeout=10,
                            params={"client": "gtx", "sl": "ml", "tl": "en", "dt": "t", "q": heard}).json()
        english = "".join(part[0] for part in reply[0])
    results.append({**clip, "heard": heard, "english": english, "seconds": time.time() - start})
    print(f"{clip['means']:32} -> {english!r:45} {parse(english)}  {time.time() - start:.1f}s")
json.dump(results, open("spike/results/ml/google.json", "w", encoding="utf-8"), ensure_ascii=False)
