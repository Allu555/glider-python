"""How long does it take to bring the ordinary recogniser onto the card only when it is asked?"""
import sys, time; sys.path.insert(0, ".")
import importlib.util, os
from pathlib import Path
lib = str(Path(importlib.util.find_spec("torch").origin).parent / "lib"); os.add_dll_directory(lib); os.environ["PATH"] = lib + os.pathsep + os.environ["PATH"]
import numpy as np, subprocess
from faster_whisper import WhisperModel
used = lambda: int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout)
a = np.random.default_rng(0).normal(0, .05, 48000).astype(np.float32)
print("before", used()); m = WhisperModel("small", device="cuda", compute_type="int8_float16"); list(m.transcribe(a, language="en")[0]); print("loaded", used())
for _ in range(4):
    t = time.perf_counter(); m.model.unload_model(to_cpu=True); u = time.perf_counter() - t; low = used()
    t = time.perf_counter(); m.model.load_model(); l = time.perf_counter() - t
    t = time.perf_counter(); m.transcribe(a, beam_size=1)[1]; print(f"put away {u:.2f}s ({low} MB), bring back {l:.2f}s, language check {time.perf_counter() - t:.2f}s", flush=True)
