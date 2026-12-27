"""The real decision on the recordings made through the microphone."""
import glob
import sys

import numpy as np

sys.path.insert(0, ".")
from glide import voice                          # noqa: E402
from glide.commands import parse                 # noqa: E402

ears = voice.Ears()
ears.bilingual = True
for path in sorted(glob.glob(sys.argv[1] + "/*.npy")):
    audio = np.load(path)
    ears.spoke_malayalam, ears.said, ears.level = False, "", float(np.abs(audio).max())
    english = ears.transcribe(audio * min(1.0, 1.0))
    text = ears._bilingual(english, audio)
    print(f"spoken {path[-6:-4]}: shows {ears.said or text!r} | acts on {parse(text)}")
