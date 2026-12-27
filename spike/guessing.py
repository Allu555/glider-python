"""How freely may the recogniser guess? Every retry limit on the user's recordings and on noise. Same clips for all."""
import sys, time
sys.path.insert(0, ".")
LIMITS = {"now 1.0": (0, .2, .4, .6, .8, 1.0), "0.4": (0, .2, .4), "0.2": (0, .2), "none": (0,)}
sys.argv = ["x", ".", "nothing"]
exec(compile(open("spike/bench_listen.py", encoding="utf-8").read().split("turns = (1, 2)")[0], "bench", "exec"))
from glide.talk import worth_acting_on
limit = [LIMITS["now 1.0"]]
real = ears._segments
ears._segments = lambda audio, lead="", beam=5, **o: real(audio, lead, beam, **{"temperature": list(limit[0]), **o})
def hear(audio):
    ears.level = float(np.abs(audio).max())
    t = time.perf_counter(); text = ears.transcribe((audio / max(ears.level, 1e-3) * .7).astype(np.float32))
    return text, time.perf_counter() - t
from teach import PHRASES, MORE
mine = [(p, load(f"{t}-{n:02}.wav").astype(np.float32) / 32768) for t in (1, 2) for n, p in enumerate(PHRASES, 1)]
mine += [(p, load(f"more-{t}-{n:02}.wav").astype(np.float32) / 32768) for t in (1, 2) for n, p in enumerate(MORE, 1)]
noise = []
for i in range(60):
    n = int(rng.uniform(1, 5) * 16000); b = np.cumsum(rng.normal(0, 1, n)); b -= np.convolve(b, np.ones(400) / 400, "same")
    a = (b / b.std() + rng.normal(0, .7, n)) * [.01, .05, .2][i % 3]
    if i % 2 and mine:
        o = mine[i % len(mine)][1][::-1][:n]; a[:len(o)] += np.convolve(o, np.ones(8) / 8, "same") * .4
    noise.append(np.clip(a, -1, 1).astype(np.float32))
spy, model = [], ears.model.transcribe
def watched(*a, **k):
    segments, info = model(*a, **k); segments = list(segments); spy[:] = [max((x.temperature for x in segments), default=9)]
    return segments, info
ears.model.transcribe = watched
# Where the first try was good enough the limit changes nothing, so only the others are heard again.
score = {name: [0, [], []] for name in LIMITS}
for said, a in [*mine, *((None, n) for n in noise)]:
    for name, value in LIMITS.items():
        if name == "now 1.0" or spy[0] > 0 or retried:
            limit[0] = value; text, took = hear(a)
        if name == "now 1.0": retried = spy[0] > 0
        s = score[name]
        if said: s[0] += right(said, text); s[1].append(took)
        elif text and worth_acting_on(text, ears.unsure, level=ears.level): s[2].append(("asks: " if ears.unsure else "ACTS: ") + text)
for name, (ok, slow, bad) in score.items():
    print(f"{name:8} right {ok}/{len(mine)}  mean {np.mean(slow):.2f}s slowest {max(slow):.2f}s | noise reacts {len(bad)}/{len(noise)} {bad[:5]}", flush=True)
