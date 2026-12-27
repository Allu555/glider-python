"""The user's recordings through the real Ears.listen, with pauses. Arguments: folder holding glide/, then parts to run.
Speech arrives at once, silence in real time, so waiting and recognising overlap as in life."""
import sys, time, wave
import numpy as np
root, parts = sys.argv[1], sys.argv[2:] or ["plain", "split", "pairs"]
sys.path[:0] = [root, "."]
import threading
from glide import store, voice, sound
from glide.commands import choice_number, nearest, parse
from glide.wake import woken
from teach import MORE, PHRASES, words
print("testing", voice.__file__)
rng = np.random.default_rng(1)
sound.mic_boost = lambda name=None: 1.0
def quiet(s, loud=25): return rng.normal(0, loud, int(16000 * s)).astype(np.int16)
def load(name):
    with wave.open(str(store.path("voice") / name)) as f:
        a = np.frombuffer(f.readframes(f.getnframes()), np.int16)
    # cut to the speech itself
    e = np.array([np.abs(a[i:i + 480].astype(float)).mean() for i in range(0, len(a) - 480, 480)])
    on = np.where(e > max(e.max() * 0.08, 30))[0]
    return a[max(0, (on[0] - 5) * 480):(on[-1] + 6) * 480]
class Tape:
    def __init__(self, *pieces):
        self.f = [(d.tobytes(), talk) for p, talk in pieces for d in np.split(p[:len(p) // 480 * 480], len(p) // 480)]
        self.at, self.spoken = 0, 0.0
    def read(self, n):
        if self.at >= len(self.f):
            time.sleep(0.03); self.at += 1
            return quiet(0.03).tobytes(), False
        d, talk = self.f[self.at]; self.at += 1
        if talk: self.spoken = time.perf_counter()
        elif self.spoken: time.sleep(0.03)          # silence before the first word costs nothing
        return d, False
    def flush(self): pass
def right(said, heard):
    if words(said) == words(heard): return True
    if said == "four": return (choice_number(heard) or (0,))[0] == 4
    if said == "Hey Glide": return woken(heard) is not None
    return parse(heard) == parse(said) and parse(said)[0][0] != "ask"
ears = voice.Ears()
from glide.sites import SITES
ears.apps = lambda: [*SITES, 'calculator', 'notepad', 'settings', 'paint', 'files']
EXTRA = {"patient": True, "on_words": lambda t: None} if hasattr(voice, "EARLY") else {}
def run(tape):
    ears._microphone = lambda: tape
    ears.heard.clear(); ears.heard.extend([25.0] * 100)
    if hasattr(ears, "last"): ears.last = None
    out = []
    while any(talk for _, talk in tape.f[tape.at:]) or getattr(ears, 'carry', None):
        t = ears.listen(threading.Event(), wait=1.0, longest=7.0, **EXTRA)
        if t: out.append((t, time.perf_counter() - tape.spoken))
    return out
def halves(a):
    """Cut at the quietest moment in the middle, as when somebody stops to think."""
    e = np.array([np.abs(a[i:i + 960].astype(float)).mean() for i in range(0, len(a) - 960, 160)])
    lo, hi = len(e) * 3 // 10, len(e) * 7 // 10
    at = (lo + int(np.argmin(e[lo:hi]))) * 160 + 480
    return a[:at], a[at:]
turns = (1, 2) if "both" in parts else (2,) if "second" in parts else (1,)
sets = [(p, load(f"{t}-{n:02}.wav")) for t in turns for n, p in enumerate(PHRASES, 1)] + [(p, load(f"more-{t}-{n:02}.wav")) for t in turns for n, p in enumerate(MORE, 1)]
if "plain" in parts:
    bad, waits = [], []
    for said, a in sets:
        ears.numbers = said == "four"
        got = run(Tape((quiet(.4), 0), (a, 1), (quiet(1.2), 0)))
        ears.numbers = False
        waits += [w for _, w in got[:1]]
        if not (len(got) == 1 and right(said, got[0][0])): bad.append(f"{said} -> {[g[0] for g in got]}")
    print(f"plain {len(sets) - len(bad)}/{len(sets)}; answer ready {np.median(waits):.2f}s after the last word (slowest {max(waits):.2f})"); print("   " + "\n   ".join(bad))
if "split" in parts:
    long = [(p, a) for p, a in sets if len(p.split()) >= 4]
    bad = []
    for said, a in long:
        x, y = halves(a)
        got = run(Tape((quiet(.4), 0), (x, 1), (quiet(.9), 0), (y, 1), (quiet(1.2), 0)))
        if not (got and right(said, got[-1][0])): bad.append(f"{said} -> {[g[0] for g in got]}")
    print(f"split by a 0.9s pause {len(long) - len(bad)}/{len(long)}"); print("   " + "\n   ".join(bad))
if "pairs" in parts:
    clear = [(p, a) for p, a in sets if p in ("open YouTube", "scroll down", "pause", "battery", "what time is it", "what is the date")][:6]
    bad = []
    for (p, a), (q, b) in zip(clear, clear[1:] + clear[:1]):
        got = run(Tape((quiet(.4), 0), (a, 1), (quiet(1.3), 0), (b, 1), (quiet(1.2), 0)))
        if not (len(got) == 2 and right(p, got[0][0]) and right(q, got[1][0])): bad.append(f"{p} | {q} -> {[g[0] for g in got]}")
    print(f"two commands in a row kept apart {len(clear) - len(bad)}/{len(clear)}"); print("   " + "\n   ".join(bad))
