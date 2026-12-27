"""The speakers: whether something is playing, and muting them while you talk."""
import os
import time

import comtypes


def _speakers(interface):
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    device = AudioUtilities.GetSpeakers()
    raw = getattr(device, "_dev", device)           # newer pycaw wraps the device
    return raw.Activate(interface._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(interface)


def playing():
    """True while the speakers are putting out sound."""
    try:
        from pycaw.pycaw import IAudioMeterInformation
        return _speakers(IAudioMeterInformation).GetPeakValue() > 0.006      # low enough for a video Glide turned down
    except Exception:
        return False


def mute(on):
    """Mute or unmute; returns how it was before, or None if Windows would not say."""
    try:
        from pycaw.pycaw import IAudioEndpointVolume
        volume = _speakers(IAudioEndpointVolume)
        before = bool(volume.GetMute())
        volume.SetMute(int(on), None)
        return before
    except Exception as error:
        print(f"could not mute: {error!r}", flush=True)
        return None


def level():
    """Speaker volume, 0 to 100, or None if Windows would not say."""
    try:
        from pycaw.pycaw import IAudioEndpointVolume
        return round(_speakers(IAudioEndpointVolume).GetMasterVolumeLevelScalar() * 100)
    except Exception:
        return None


def set_level(percent):
    from pycaw.pycaw import IAudioEndpointVolume
    volume = _speakers(IAudioEndpointVolume)
    volume.SetMasterVolumeLevelScalar(percent / 100, None)
    volume.SetMute(0, None)


def others():
    """The other programs making sound now or lately: [(name that survives a restart, volume control)]."""
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    return [(s.Identifier, s.SimpleAudioVolume) for s in AudioUtilities.GetAllSessions()
            if s.ProcessId not in (0, os.getpid())]


class Lowered:
    """Turns other programs down while Glide listens, and back afterwards, even if Glide was closed in between.
    Only their own volume is touched: not yours, and not Glide's voice."""

    def __init__(self, keep, recall, share=0.3, programs=others):
        self.keep, self.recall, self.share, self.programs = keep, recall, share, programs
        self.on = bool(recall())            # left turned down by a Glide that was closed suddenly
        self.next_try = 0.0

    def lower(self):
        try:
            saved = dict(self.recall() or {})
            new = {}
            for name, volume in self.programs():
                before = volume.GetMasterVolume()
                # audiodg is Windows' own mixer: turning that down would turn Glide's voice down too
                if name not in saved and before > 0.05 and "audiodg.exe" not in name:
                    new.setdefault(name, [before, before * self.share])
            self.on, self.next_try = bool(saved or new), 0.0
            if new:
                self.keep({**saved, **new})         # written first: a crash must not lose the old volume
                for name, volume in self.programs():
                    if name in new:
                        volume.SetMasterVolume(new[name][1], None)
        except Exception as error:
            print(f"could not turn other sound down: {error!r}", flush=True)

    def restore(self):
        if not self.on or time.monotonic() < self.next_try:
            return
        self.next_try = time.monotonic() + 5        # only matters while a program is missing
        try:
            saved = dict(self.recall() or {})
            found = set()
            for name, volume in self.programs():
                if name in saved:
                    before, lowered = saved[name]
                    if abs(volume.GetMasterVolume() - lowered) < 0.02:      # else you changed it: leave it
                        volume.SetMasterVolume(before, None)
                    found.add(name)
            # A program closed meanwhile keeps its low volume in Windows: put right when it is next seen.
            missing = {n: v for n, v in saved.items() if n not in found}
            if missing != saved:
                self.keep(missing or None)
            self.on = bool(missing)
        except Exception as error:
            print(f"could not turn other sound back up: {error!r}", flush=True)


def mic_boost(name=None):
    """How many times quieter the microphone's Windows volume makes you than at full volume (1.0 = full).
    Without this, turning the microphone down makes a real voice look like room noise."""
    try:
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        comtypes.CoInitialize()
        found = AudioUtilities.GetMicrophone()
        if name:
            start = name.split(",")[0].strip()[:28]
            every = AudioUtilities.GetDeviceEnumerator().EnumAudioEndpoints(1, 1)       # microphones in use
            for i in range(every.GetCount()):
                device = every.Item(i)
                if (AudioUtilities.CreateDevice(device).FriendlyName or "").startswith(start):
                    found = device
        volume = found.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
        return min(10 ** ((volume.GetVolumeRange()[1] - volume.GetMasterVolumeLevel()) / 20), 30.0)
    except Exception as error:
        print(f"could not read the microphone volume: {error!r}", flush=True)
        return 1.0
