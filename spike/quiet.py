"""Short commands at low volume through the real recorder: how strict detectors affect being heard, and how long it takes."""
import os
import sys
import threading
import time

import numpy as np
import webrtcvad

sys.path.insert(0, ".")
from piper import PiperVoice                     # noqa: E402

from glide import voice                          # noqa: E402

speaker = PiperVoice.load(os.path.expanduser("~/.cache/glide/voices/en_US-lessac-medium.onnx"))
SAID = ["open auto", "open notepad", "pause", "scroll down", "play the second song", "close", "open YouTube", "stop"]
clips = []
for sentence in SAID:
    chunks = list(speaker.synthesize(sentence))
    sound = np.concatenate([np.frombuffer(c.audio_int16_bytes, np.int16) for c in chunks]).astype(np.float32) / 32768
    positions = np.arange(0, len(sound), chunks[0].sample_rate / 16000)
    clips.append(np.interp(positions, np.arange(len(sound)), sound))


class Stream:
    data, at = b"", 0

    def __init__(self, **kwargs):
        pass

    def start(self):
        pass

    def close(self):
        pass

    @property
    def read_available(self):
        return 0

    def read(self, frames):
        chunk = Stream.data[Stream.at:Stream.at + frames * 2]
        Stream.at += frames * 2
        return chunk.ljust(frames * 2, b"\0"), False


voice.sd.RawInputStream = Stream
ears = voice.Ears()
ears.stream = Stream()
original = ears.model.transcribe
noise = np.random.default_rng(1)
for level in (0.15, 0.02):
    for strict, silero in ((2, False),):
        ears.vad = webrtcvad.Vad(strict)
        ears.model.transcribe = lambda audio, **kw: original(audio, **{**kw, "vad_filter": silero})
        right, lost, times = 0, [], []
        for sentence, clip in zip(SAID, clips):
            audio = np.concatenate([np.zeros(8000), clip / np.abs(clip).max() * level, np.zeros(32000)])
            audio = audio + noise.normal(0, 0.0015, len(audio))
            Stream.data, Stream.at = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes(), 0
            start = time.time()
            text = ears.listen(threading.Event())
            times.append(time.time() - start)
            ok = text.lower().strip(" .!?,") == sentence.lower()
            right += ok
            if not ok:
                lost.append(f"{sentence}->{text!r}")
        print(f"volume {level} detector {strict} neural-filter {silero}: {right}/{len(SAID)}, {sorted(times)[4]:.2f}s  {lost}")
