"""Wait after the last word, with speech at natural speed. Argument: folder holding glide/."""
import sys, time
src = open("spike/bench_listen.py", encoding="utf-8").read().split("turns = (1, 2)")[0].replace("if talk: self.spoken = time.perf_counter()", "if talk: self.spoken = time.perf_counter(); time.sleep(0.03)")
sys.argv = [sys.argv[0], sys.argv[1], "none"]; exec(src)
picks = [(p, load(f"{'2' if s else 'more-2'}-{n:02}.wav")) for s, ns in ((1, (1, 3, 6, 7, 10, 12, 13, 14)), (0, (3, 8, 10, 11, 12))) for n in ns for p in [(PHRASES if s else MORE)[n - 1]]]
modes = [("with live words", {"patient": True, "on_words": lambda t: None}), ("without", {"patient": True})] if hasattr(voice, "EARLY") else [("old", {})]
import numpy as np
run(Tape((quiet(.3), 0), (picks[0][1], 1), (quiet(1), 0)))
for name, EXTRA in modes:
    w = [g[0][1] for _, a in picks if (g := run(Tape((quiet(.3), 0), (a, 1), (quiet(1), 0))))]
    print(f"{name}: typical {np.median(w):.2f}s, 9 of 10 under {np.percentile(w, 90):.2f}, slowest {max(w):.2f} ({len(w)} clips)", flush=True)
