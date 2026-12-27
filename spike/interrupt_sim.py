"""Talking over Glide, simulated: its real voice as echo, a noisy room, and the user's recordings. No sound is played."""
import collections, queue, sys, types, wave
import numpy as np, webrtcvad
sys.path.insert(0, ".")
from unittest import mock
from glide import store, voice
from piper import PiperVoice, SynthesisConfig
rng = np.random.default_rng(2)
v = PiperVoice.load(str(voice.PIPER_VOICE)); rate = 0
pieces = []
for c in v.synthesize("Good afternoon. It is Friday, the twenty fifth of December. On your list you have milk, eggs and bread. Nothing else is planned for today.", SynthesisConfig(length_scale=.8)):
    pieces.append(np.frombuffer(c.audio_int16_bytes, np.int16)); rate = c.sample_rate
said = np.concatenate(pieces).astype(float); own = np.interp(np.arange(0, len(said), rate / 16000), np.arange(len(said)), said)
def me(n, t):
    with wave.open(str(store.path("voice") / f"{t}-{n:02}.wav")) as f: a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(float)
    e = np.array([np.abs(a[i:i+480]).mean() for i in range(0, len(a)-480, 480)]); on = np.where(e > e.max()*.1)[0]
    return a[on[0]*480:(on[-1]+1)*480]
def trial(echo, room, mine=None, delay=.25):
    n = len(own); noise = np.cumsum(rng.normal(0, 1, n + 16000)); noise -= np.convolve(noise, np.ones(400)/400, "same"); noise = noise/noise.std()*room
    mic = noise[:n].copy(); d = int(delay*16000); mic[d:] += own[:n-d]*echo
    start = 3.0
    if mine is not None: s = int(start*16000); k = min(len(mine), n-s); mic[s:s+k] += mine[:k]
    mic = np.clip(mic, -32768, 32767).astype(np.int16)
    e = voice.Ears.__new__(voice.Ears); e.echo = 0.0; e.boost, e.carry, e.vad = 1.0, collections.deque(), webrtcvad.Vad(2)
    e.heard = collections.deque([float(np.sqrt(np.mean(noise[n+i*480:n+(i+1)*480]**2))) for i in range(33)])
    e.stream = types.SimpleNamespace(frames=queue.Queue()); clock = [0.0]
    with mock.patch.object(voice.time, "monotonic", lambda: clock[0]):
        h = e.interruption()
        for i in range(0, n - 1600, 1600):
            for j in range(i, i+1600-479, 480): e.stream.frames.put(mic[j:j+480].tobytes())
            clock[0] += .1
            if h(float(np.sqrt(np.mean(own[i:i+1600]**2)))): return clock[0] - (start if mine is not None else 0)
clips = [me(n, t) for t in (1, 2) for n in (1, 2, 3, 6, 10, 12, 13, 14)]
for d in (.25, 1.0, 1.5): print('late by', d, 'stopped by itself', sum(trial(ec, 60, None, d) is not None for ec in (.05, .15, .4) for _ in range(8)), '/ 24')
for echo, name in ((0, "headphones"), (.05, "quiet speakers"), (.15, "normal speakers"), (.4, "loud speakers")):
    for room in (60, 400, 700):
        alone = sum(trial(echo, room) is not None for _ in range(6))
        r = [trial(echo, room, c) for c in clips]; ok = [x for x in r if x is not None and x > 0]
        print(f"{name:16} room {room:3}: stopped by itself {alone}/6, by you {len(ok)}/{len(clips)}" + (f", after {np.median(ok):.1f}s" if ok else ""))
