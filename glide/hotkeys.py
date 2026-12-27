"""Global shortcuts without a keyboard hook, so no key can get "stuck" and fire one by mistake."""
import ctypes
import ctypes.wintypes
import threading
import time

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, WM_HOTKEY = 0x1, 0x2, 0x4000, 0x312
VK_SPACE, VK_ESCAPE, VK_RCONTROL = 0x20, 0x1B, 0xA3


def _down(key):
    return bool(ctypes.windll.user32.GetAsyncKeyState(key) & 0x8000)


def _other_key():
    """Any key besides Right Ctrl (and the generic Ctrl it also reports)."""
    return any(_down(key) for key in range(0x08, 0xFF) if key not in (0x11, VK_RCONTROL))


def start(on_show, on_talk, on_stop, on_problem, on_hold):
    def shortcuts():
        user32 = ctypes.windll.user32
        keys = {1: (ord("G"), on_show, "Ctrl+Alt+G"), 2: (VK_SPACE, on_talk, "Ctrl+Alt+Space")}
        for number, (key, _action, label) in keys.items():
            if not user32.RegisterHotKey(None, number, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, key):
                on_problem(f"{label} is already used by another program.")
        message = ctypes.wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY and message.wParam in keys:
                keys[message.wParam][1]()

    def double_escape():
        was_down, last = False, 0.0
        while True:
            down = bool(ctypes.windll.user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)
            if down and not was_down:
                if time.monotonic() - last < 0.5:
                    on_stop()
                last = time.monotonic()
            was_down = down
            time.sleep(0.02)

    def push_to_talk():
        """Hold Right Ctrl on its own to talk; in a shortcut such as Ctrl+C it is left alone."""
        since, talking, spoiled = None, False, False
        while True:
            if not _down(VK_RCONTROL):
                if talking:
                    on_hold(False)
                since, talking, spoiled = None, False, False
            elif not talking and not spoiled:
                since = since or time.monotonic()
                if _other_key():
                    spoiled = True
                elif time.monotonic() - since > 0.25:
                    talking = True
                    on_hold(True)
            time.sleep(0.03)

    for loop in (shortcuts, double_escape, push_to_talk):
        threading.Thread(target=loop, daemon=True).start()
