"""Speak Malayalam through the speakers while holding Right Ctrl, so Glide hears it with the real microphone."""
import ctypes
import os
import time

import numpy as np
import sounddevice as sd
from piper import PiperVoice

voice = PiperVoice.load(os.path.expanduser("~/.cache/glide/voices/ml_IN-meera-medium.onnx"))
key = ctypes.windll.user32.keybd_event
for sentence in ("ഹലോ, സുഖമാണോ", "കാൽക്കുലേറ്റർ തുറക്കൂ", "കാൽക്കുലേറ്റർ ക്ലോസ് ചെയ്യൂ", "open calculator"):
    chunks = list(voice.synthesize(sentence))
    sound = np.concatenate([np.frombuffer(c.audio_int16_bytes, np.int16) for c in chunks])
    key(0xA3, 0x1D, 1, 0)
    time.sleep(0.9)
    sd.play(sound, chunks[0].sample_rate, blocking=True)
    time.sleep(0.6)
    key(0xA3, 0x1D, 3, 0)
    print("spoke:", sentence)
    time.sleep(16)
