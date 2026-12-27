"""Can the user's own recordings recognise their commands? Practice turn 1 against turn 2, by the recogniser's inner picture
of the sound. Also: how sure the language check is. All local."""
import sys, time, wave
import numpy as np
sys.path.insert(0, ".")
from glide import store, voice
from teach import MALAYALAM, MORE, PHRASES
import ctranslate2
model, dev = voice.load_whisper()
def load(name):
    with wave.open(str(store.path("voice") / name)) as f: a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32767
    e = np.array([np.abs(a[i:i+480]).mean() for i in range(0, len(a)-480, 480)]); on = np.where(e > max(e.max()*.08, .001))[0]
    a = a[max(0, on[0]-3)*480:(on[-1]+4)*480]
    return np.clip(a * min(.7 / max(float(np.percentile(np.abs(a), 99.5)), .003), 30), -1, 1).astype(np.float32)
def inner(a):
    f = model.feature_extractor(a)[:, :3000]; n = f.shape[1]
    f = np.pad(f, ((0, 0), (0, max(0, 3000 - n))), constant_values=f.min())
    out = np.array(model.encode(f.astype(np.float32)).to_device(ctranslate2.Device.cpu).to_dtype(ctranslate2.DataType.float32) if hasattr(ctranslate2.StorageView, "to_dtype") else model.encode(f.astype(np.float32)).to_device(ctranslate2.Device.cpu)).astype(np.float32)[0]
    out = out[:max(8, len(a) // 320)]; return out
def norm(x, mean): x = x - mean; return x / np.linalg.norm(x, axis=1, keepdims=True)
def dtw(x, y):
    d = 1 - x @ y.T; n, m = d.shape; D = np.full((n+1, m+1), np.inf); D[0, 0] = 0
    for i in range(1, n+1):
        r, p = D[i], D[i-1]; best = np.minimum(p[1:], p[:-1]) + d[i-1]
        for j in range(1, m+1): r[j] = min(best[j-1], r[j-1] + d[i-1, j-1])
    return D[n, m] / (n + m)
names = [(p, f"{{}}-{n:02}.wav") for n, p in enumerate(PHRASES, 1)] + [(p, f"more-{{}}-{n:02}.wav") for n, p in enumerate(MORE, 1)]
t = time.time(); A = [inner(load(f.format(1))) for _, f in names]; print(f"encode {(time.time()-t)/len(A):.2f}s each", A[0].shape)
B = [inner(load(f.format(2))) for _, f in names]; mean = np.concatenate(A + B).mean(0)
A, B = [norm(x[::2], mean) for x in A], [norm(x[::2], mean) for x in B]
t = time.time(); S = np.array([[dtw(a, b) for b in B] for a in A]); print(f"compare {(time.time()-t)/S.size*1000:.0f} ms each")
for M, w in ((S, "1 against 2"), (S.T, "2 against 1")):
    o = np.sort(M, 1); pick = M.argmin(1); ok = pick == np.arange(len(M))
    print(w, f"right {ok.sum()}/{len(M)}; wrong:", [(names[i][0], names[pick[i]][0], round(o[i, 0], 3), round(o[i, 1]-o[i, 0], 3)) for i in np.where(~ok)[0]])
    print("   right ones: distance", np.percentile(o[ok, 0], (50, 90, 100)).round(3), "lead", np.percentile((o[:, 1]-o[:, 0])[ok], (0, 10, 50)).round(3))
np.savez(str(store.path("voice") / "spike.npz"), mean=mean)
print("language: en, ml")
def lang(a): d = dict(model.transcribe(a, beam_size=1)[1].all_language_probs); return round(d["en"], 2), round(d.get("ml", 0), 2)
L = [(lang(load(f.format(k))), p) for k in (1, 2) for p, f in names]
print("English clips under 0.5:", [x for x in L if x[0][0] < .5]); print("Malayalam:", [lang(load(f"ml-{n:02}.wav")) for n in range(1, 7)])
