"""Glide speaks through the real speakers with the real microphone open: does its own voice stop it?
Then the user's recorded voice is mixed into the microphone: does that stop it, and are the words kept?"""
import sys, threading, time, wave
import numpy as np
sys.path.insert(0, ".")
from glide import store, voice, sound
import webrtcvad, collections, sounddevice as sd
e = voice.Ears.__new__(voice.Ears)
e.heard, e.carry, e.boost = collections.deque(maxlen=200), collections.deque(), sound.mic_boost()
e.vad, e.stream, e.mic = webrtcvad.Vad(2), None, None
m = voice.Mouth(); stream = e._microphone()
for _ in range(60):
    e.heard.append(float(np.sqrt(np.mean(np.frombuffer(stream.read(480)[0], np.int16).astype(np.float32) ** 2))))
print("output:", sd.query_devices(sd.default.device[1])["name"], "| boost", round(e.boost, 2), "| room", round(float(np.percentile(e.heard, 10))), flush=True)
levels = lambda x: [round(float(np.percentile([np.sqrt(np.mean(x[i:i+480].astype(float)**2)) for i in range(0, len(x)-480, 480)], q))) for q in (10, 50, 90, 98)]
with wave.open(str(store.path('voice') / '1-01.wav')) as f: print('recorded voice', levels(np.frombuffer(f.readframes(f.getnframes()), np.int16)))
text = "Good afternoon. It is Friday, the twenty fifth of December. On your list you have milk, eggs and bread. Nothing else is planned for today."
for n in range(2):
    e.flush(); t = time.time(); r = m.speak(text, threading.Event(), "en", interrupted=e.interruption()); print(f"alone: stopped itself {bool(r)} after {time.time()-t:.1f}s", flush=True)
with wave.open(str(store.path("voice") / "1-01.wav")) as f: me = np.frombuffer(f.readframes(f.getnframes()), np.int16)
real = stream._arrived
for quieter in (1.0, 0.4):
    began, at = time.time(), [0]
    def mixed(data, *a):
        x = np.frombuffer(bytes(data), np.int16).astype(int)
        if time.time() - began > 3 and at[0] + 480 <= len(me): x = x + (me[at[0]:at[0] + 480] * quieter).astype(int); at[0] += 480
        real(np.clip(x, -32768, 32767).astype(np.int16).tobytes())
    stream.stream.stop(); stream.stream.close()
    stream.stream = sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=480, callback=mixed); stream.stream.start(); time.sleep(.6)
    e.flush(); began = time.time(); r = m.speak(text, threading.Event(), "en", interrupted=e.interruption())
    print(f"your voice at {quieter:.0%} from 3 s: stopped {bool(r)} after {time.time()-began:.1f}s, kept {len(e.carry)*.03:.1f}s", flush=True)
