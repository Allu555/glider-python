"""Play sentences, record them with the real microphone, and compare ways of telling the language."""
import json
import os
import sys
import threading
import time

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from piper import PiperVoice

sys.path.insert(0, ".")
from glide import voice as gv                 # noqa: E402

folder = sys.argv[1]
speakers = {k: PiperVoice.load(os.path.expanduser(f"~/.cache/glide/voices/{n}.onnx"))
            for k, n in (("ml", "ml_IN-meera-medium"), ("en", "en_US-lessac-medium"))}
SENTENCES = [("ml", "കാൽക്കുലേറ്റർ തുറക്കൂ"), ("ml", "കാൽക്കുലേറ്റർ ക്ലോസ് ചെയ്യൂ"), ("ml", "യൂട്യൂബ് തുറക്കൂ"),
             ("ml", "ഒരു പാട്ട് പ്ലേ ചെയ്യൂ"), ("ml", "ഹലോ, സുഖമാണോ"), ("en", "open calculator"),
             ("en", "close the calculator"), ("en", "what is the weather like today"), ("en", "hello, good morning")]
ears = gv.Ears()
small = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=4)
tiny = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=4)
for number, (language, sentence) in enumerate(SENTENCES):
    speaker = speakers[language]
    chunks = list(speaker.synthesize(sentence))
    sound = np.concatenate([np.frombuffer(c.audio_int16_bytes, np.int16) for c in chunks])
    holding = threading.Event()
    holding.set()

    def play():
        time.sleep(0.8)
        sd.play(sound, chunks[0].sample_rate, blocking=True)
        time.sleep(0.6)
        holding.clear()

    threading.Thread(target=play).start()
    captured = {}
    ears._microphone()
    original = ears.transcribe
    ears.transcribe = lambda audio: (captured.update(audio=audio), original(audio))[1]
    text = ears.listen(threading.Event(), held=holding.is_set)
    ears.transcribe = original
    if "audio" not in captured:
        print(language, "nothing recorded")
        continue
    audio = captured["audio"]
    np.save(f"{folder}/{number}_{language}.npy", audio)
    scores, times = [], []
    for model in (tiny, small):
        start = time.time()
        info = model.transcribe(audio, beam_size=1)[1]
        probabilities = dict(info.all_language_probs or [])
        scores.append((probabilities.get("en", 0), probabilities.get("ml", 0)))
        times.append(time.time() - start)
    segments = list(ears.model.transcribe(audio, language="en", beam_size=5, initial_prompt=ears.hint)[0])
    confidence = min((s.avg_logprob for s in segments), default=-9)
    print(f"{language} level {ears.level:.2f} heard {text!r:42} en-conf {confidence:.2f} | tiny en {scores[0][0]:.2f} ml {scores[0][1]:.2f} "
          f"({times[0]:.1f}s) | small en {scores[1][0]:.2f} ml {scores[1][1]:.2f} ({times[1]:.1f}s)")
    time.sleep(0.5)
