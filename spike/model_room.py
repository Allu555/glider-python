"""Graphics memory and time of the language model: as now, partly on the processor, and freshly loaded."""
import requests, subprocess, time
U = "http://127.0.0.1:11434/api/"; M = "qwen2.5:3b-instruct"
used = lambda: int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout)
def ask(n, **o):
    t = time.perf_counter()
    r = requests.post(U + "chat", json={"model": M, "stream": False, "keep_alive": "5m", "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 40, **o},
        "messages": [{"role": "system", "content": "You turn requests into commands. " * 60}, {"role": "user", "content": f"Request {n}: what is the tallest mountain?"}]}, timeout=60).json()
    return time.perf_counter() - t
def out(): requests.post(U + "generate", json={"model": M, "keep_alive": 0}); time.sleep(2)
out(); base = used(); print("without it", base, "MB")
for name, o in (("no copy in main memory", {"use_mmap": False}),):
    first = ask(1, **o); m = used(); later = [ask(i, **o) for i in (2, 3)]; import psutil; print("main memory:", [round(p.memory_info().rss / 1e6) for p in psutil.process_iter() if p.name().startswith("llama")], "MB, free", round(psutil.virtual_memory().available / 1e9, 1), "GB")
    print(f"{name:28} +{m - base} MB, first {first:.1f}s (with loading), then {min(later):.1f}s", flush=True); out()
