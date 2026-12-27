import ctypes
import os
import sys
from pathlib import Path

# A second copy would fight the first for the shortcuts and the microphone. Checked before
# the log below, so it is not wiped. Windows frees the name when Glide closes.
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
running = kernel.CreateMutexW(None, False, "Glide.running")
if ctypes.get_last_error() == 183:       # it already exists
    ctypes.windll.user32.MessageBoxW(None, "Glide is already running. Look for the round orb on your screen.",
                                     "Glide", 0x40040)
    sys.exit()

if sys.stderr is None:      # started with pyw: keep messages in a file instead of losing them
    # Outside the project folder, which OneDrive copies online: the log holds what you say.
    folder = Path(os.environ["LOCALAPPDATA"], "Glide")
    folder.mkdir(exist_ok=True)
    sys.stdout = sys.stderr = open(folder / "glide.log", "w", encoding="utf-8")

from glide.app import main

main()
