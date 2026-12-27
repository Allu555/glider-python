import ctypes, sys, time
sys.path.insert(0, ".")
from pycaw.pycaw import IAudioEndpointVolume
from glide import hotkeys, sound
key = ctypes.windll.user32.keybd_event
speakers = sound._speakers(IAudioEndpointVolume)
print("keys already down:", [hex(k) for k in range(8, 255) if hotkeys._down(k)])
print("muted before:", bool(speakers.GetMute()))
key(0xA3, 0x1D, 1, 0)
time.sleep(1.2)
print("muted while held:", bool(speakers.GetMute()))
key(0xA3, 0x1D, 3, 0)
time.sleep(3)
print("muted after:", bool(speakers.GetMute()))
