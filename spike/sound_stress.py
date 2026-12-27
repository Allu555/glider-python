import gc
import sys
import threading

sys.path.insert(0, ".")
import pythoncom                                 # noqa: E402

from glide import sound                          # noqa: E402


def work():
    pythoncom.CoInitialize()                     # as Glide's worker thread does
    for i in range(1500):
        sound.playing()
        if i % 10 == 0:
            before = sound.mute(False)
            sound.mute(before)
            gc.collect()
    print("1500 checks and 150 mute round trips, no crash", flush=True)


threads = [threading.Thread(target=work)]
threads[0].start()
threads[0].join()
gc.collect()
