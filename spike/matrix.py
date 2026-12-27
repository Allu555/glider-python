"""English clips only: which setting costs accuracy?"""
import glob
import sys
import threading

import numpy as np
import webrtcvad

sys.path.insert(0, ".")
source = open("spike/ml_full.py", encoding="utf-8").read()
exec(source[:source.index("space = {}")].replace("ears.bilingual = True", "ears.bilingual = False"))
space = {}
clips_source = open("spike/results/clips.py", encoding="utf-8").read()
exec(clips_source[clips_source.index("PHRASES"):clips_source.index("VOICES")], space)
original = ears.model.transcribe
code = open("glide/voice.py", encoding="utf-8").read()
for strict, silero, silence in ((2, False, 19), (3, False, 19), (2, True, 19), (2, False, 27), (3, True, 27)):
    patched = code.replace("quiet >= 19", f"quiet >= {silence}")
    module = {"__name__": "glide.voice_test", "__package__": "glide", "__file__": "glide/voice.py"}
    exec(compile(patched, "voice", "exec"), module)
    voice.Ears.listen = module["Ears"].listen
    ears.vad = webrtcvad.Vad(strict)
    ears.model.transcribe = lambda audio, **kw: original(audio, **{**kw, "vad_filter": silero})
    noise = np.random.default_rng(2)
    right = sum(parse(hear(f"spike/results/clips/{v}_{i}.wav")[0]) == parse(p)
                for v in (0, 2, 4) for i, p in enumerate(space["PHRASES"]))
    print(f"detector {strict}, neural filter {silero}, end silence {silence * 0.03:.1f}s: {right}/42", flush=True)
