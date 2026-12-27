"""Does the recording step (not the recogniser) start and stop in the right place, with fan noise?"""
import glob
import sys
import threading

import numpy as np

sys.path.insert(0, ".")
from faster_whisper.audio import decode_audio    # noqa: E402

from glide import voice                          # noqa: E402

rng = np.random.default_rng(5)


def fan(length):
    brown = np.cumsum(rng.normal(0, 1, length))
    brown -= np.convolve(brown, np.ones(400) / 400, "same")
    mix = brown / brown.std() * 0.8 + rng.normal(0, 0.6, length)
    return mix / mix.std()


class Stream:
    """Plays an array as if it were the microphone."""
    read_available = 0

    def __init__(self, audio):
        self.data, self.at = (np.clip(audio, -1, 1) * 32767).astype(np.int16), 0

    def read(self, frames):
        piece = self.data[self.at:self.at + frames]
        self.at += frames
        return np.pad(piece, (0, frames - len(piece))).tobytes(), False


def record(audio):
    """(first sample kept, seconds recorded), or None if nothing was recorded."""
    ears = voice.Ears.__new__(voice.Ears)
    ears.vad, ears.bilingual, ears.used = voice.webrtcvad.Vad(2), False, 0.0
    ears.heard = voice.collections.deque(maxlen=200)
    ears.stream = Stream(audio)
    got = {}

    def keep(sound):
        got["seconds"] = len(sound) / voice.RATE
        return "x"

    ears.transcribe = keep
    ears.listen(threading.Event(), wait=4.0, longest=7.0)
    if "seconds" not in got:
        return None
    end = ears.stream.at / voice.RATE
    return end - got["seconds"], got["seconds"]


clips = [decode_audio(p) for p in sorted(glob.glob("spike/results/clips/*.wav"))]
for loudness in (0.3, 0.05):
    for label, under in (("quiet room", 0), ("fan 20 dB under", 0.1), ("fan 10 dB under", 0.32), ("fan 6 dB under", 0.5)):
        missed = clipped = ran_on = 0
        lengths = []
        for clip in clips:
            clip = clip / np.abs(clip).max() * loudness
            speech = np.flatnonzero(np.abs(clip) > loudness * 0.08)
            first, last = 16000 + speech[0], 16000 + speech[-1]
            audio = np.concatenate([np.zeros(16000), clip, np.zeros(16000 * 9)]).astype(np.float32)
            level = np.sqrt(np.mean(clip[np.abs(clip) > loudness * 0.08] ** 2))
            audio = audio + (fan(len(audio)) * level * under).astype(np.float32)
            result = record(audio)
            if result is None:
                missed += 1
                continue
            start, seconds = result
            lengths.append(seconds)
            clipped += start * 16000 > first + 1600 or (start + seconds) * 16000 < last - 1600
            ran_on += (start + seconds) * 16000 > last + 16000 * 1.5
        print(f"voice {loudness:<4} {label:16}: missed {missed:2}, cut off {clipped:2}, ran on {ran_on:2} of {len(clips)}, "
              f"typical length {np.median(lengths) if lengths else 0:.1f}s", flush=True)

for under in (0.005, 0.02, 0.05):
    print(f"fan alone, loudness {under}: recorded something" if record((fan(16000 * 6) * under).astype(np.float32))
          else f"fan alone, loudness {under}: ignored", flush=True)
