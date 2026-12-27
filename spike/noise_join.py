"""Noise and murmur in two pieces through the joining rule: is a command ever invented?"""
import sys, time
exec(open("spike/noise_commands.py", encoding="utf-8").read().split("invented, acted = [], []")[0])
made, tried = [], 0
clips = []
for i in range(60):
    length = int(rng.uniform(1, 2.5) * 16000); brown = np.cumsum(rng.normal(0, 1, length)); brown -= np.convolve(brown, np.ones(400) / 400, "same")
    a = (brown / brown.std() + rng.normal(0, 0.7, length)) * [0.05, 0.1, 0.2][i % 3]
    other = (talk[i % len(talk)][::-1] if i % 2 else talk[i % len(talk)])[:length]; a[:len(other)] += other * 0.5
    a = np.clip(a / np.abs(a).max() * .7, -1, 1).astype(np.float32); ears.level = 0.6
    text = ears.transcribe(a); ears.last = ears.last and (ears.last[0], time.monotonic(), ears.last[2])
    t0 = ears.last; new, _ = ears._joined(text, a, time.monotonic()); tried += bool(t0 and ears.last or new != text)
    if new != text and worth_acting_on(new, ears.unsure, level=.6): made.append((t0[2], text, new))
print("joined tries:", tried, "commands invented:", len(made), made)
