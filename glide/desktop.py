"""Everything that touches Windows: finding buttons, mouse, keyboard, opening apps.

All coordinates are physical pixels.
"""
import _ctypes
import concurrent.futures
import ctypes
import ctypes.wintypes
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import keyboard
import uiautomation as auto
import win32api
import win32con
import win32gui
import win32process

from . import browser, sound, writer
from .commands import _normal, match, mentions
from .seeing import Eyes, Words
from .sites import SITES, first_video, search_url

ALIASES = {"calculator": "calc.exe", "notepad": "notepad.exe", "paint": "mspaint.exe",
           "file explorer": "explorer.exe", "explorer": "explorer.exe", "files": "explorer.exe",
           "settings": "ms-settings:", "task manager": "taskmgr.exe", "character map": "charmap.exe"}


# Taskbar, tray and Alt+Tab: passing through them must not change where commands go.
SHELL = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "XamlExplorerHostIslandWindow", "ForegroundStaging",
         "TaskListThumbnailWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland"}


def usable(hwnd):
    """A window commands can be sent to: not Glide's own and not part of the Windows shell."""
    if not hwnd or win32process.GetWindowThreadProcessId(hwnd)[1] == os.getpid():
        return False
    kind = win32gui.GetClassName(hwnd)
    launcher = kind == "Windows.UI.Core.CoreWindow" and win32gui.GetWindowText(hwnd) in ("Start", "Search")
    return kind not in SHELL and not launcher


def uncover(x, y):
    """Hide any of Glide's own floating windows over this point, and say which they were."""
    hidden = []
    for _ in range(3):
        hwnd = win32gui.GetAncestor(win32gui.WindowFromPoint((x, y)), win32con.GA_ROOT)
        if not hwnd or win32process.GetWindowThreadProcessId(hwnd)[1] != os.getpid():
            break
        win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
        hidden.append(hwnd)
        time.sleep(0.05)
    return hidden


# A video's link is read out with its length: "... 3 minutes, 5 seconds".
VIDEO = re.compile(r"\d+ (hour|minute|second)s?\b", re.I)


def take_foreground(hwnd):
    """Windows refuses focus changes from background apps unless we briefly share the front app's input."""
    if win32gui.IsIconic(hwnd):         # minimised: being in front alone would leave it out of sight
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    front = win32gui.GetForegroundWindow()
    if front == hwnd:
        return
    mine = win32api.GetCurrentThreadId()
    other = win32process.GetWindowThreadProcessId(front)[0] if front else 0
    try:
        if other and other != mine:
            win32process.AttachThreadInput(mine, other, True)
        try:
            win32gui.SetForegroundWindow(hwnd)
        finally:
            if other and other != mine:
                win32process.AttachThreadInput(mine, other, False)
    except (win32gui.error, win32process.error):
        pass        # the caller checks which window is in front


def on_screen(hwnd):
    """Visible, titled and not one of the hidden ("cloaked") windows Store apps keep around."""
    if not (win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd)):
        return False
    cloaked = ctypes.c_int(0)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    return not cloaked.value


def windows():
    found = []
    win32gui.EnumWindows(lambda w, _: found.append(w) if on_screen(w) else None, None)
    return found


class _KEY(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("extra", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _Body(ctypes.Union):
        _fields_ = [("key", _KEY), ("room", ctypes.c_byte * 32)]     # as large as Windows' own union
    _fields_ = [("type", ctypes.c_ulong), ("body", _Body)]


def send_character(character):
    """Type one character as Windows text, whatever the keyboard layout. New Notepad garbled the other way."""
    data = character.encode("utf-16-le")
    for i in range(0, len(data), 2):
        pair = (_INPUT * 2)()
        for press, flags in zip(pair, (4, 6)):           # text down, text up
            press.type = 1
            press.body.key = _KEY(0, int.from_bytes(data[i:i + 2], "little"), flags, 0, 0)
        ctypes.windll.user32.SendInput(2, pair, ctypes.sizeof(_INPUT))


def clipboard():
    """The text on the clipboard; '' if it is empty; None if it holds something else, such as a picture."""
    import win32clipboard
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
            break
        except win32clipboard.error:        # another program has it for a moment
            time.sleep(0.05)
    else:
        return None
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        return None if win32clipboard.EnumClipboardFormats(0) else ""
    finally:
        win32clipboard.CloseClipboard()


def set_clipboard(text):
    import win32clipboard
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        if text:
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


class Desktop:
    def __init__(self, stopped):
        self.stopped = stopped          # threading.Event shared with the engine
        self.speed = 0.25               # seconds the pointer takes to travel
        self.target = None              # last window that was not Glide's
        self.on_click = lambda: None    # lets the screen show a ripple
        self.minimized = None
        self.placed = (None, 0.0, "")   # the window arrange() moved last
        self.opened = None              # a window open() has just created
        self.eyes, self.words = Eyes(), Words()
        self.background = concurrent.futures.ThreadPoolExecutor(1)
        self.eyes.window = lambda: self.target
        self.clicked = (None, None)     # the window clicked in, and how it was before
        threading.Thread(target=self._remember_window, daemon=True).start()

    def _remember_window(self):
        while True:
            hwnd = win32gui.GetForegroundWindow()
            if usable(hwnd):
                self.target = hwnd
            time.sleep(0.15)

    def _focus(self):
        if not (self.target and win32gui.IsWindow(self.target)):
            return False
        if win32gui.IsIconic(self.target):
            win32gui.ShowWindow(self.target, win32con.SW_RESTORE)
        if win32gui.GetForegroundWindow() != self.target:
            take_foreground(self.target)
            time.sleep(0.15)
        return win32gui.GetForegroundWindow() == self.target

    def elements(self):
        """Clickable things in the target window, as Windows describes them."""
        if not self._focus():
            return []
        return self.eyes.read(self.target)

    def glance(self):
        """The same from the live map, when nothing has changed since it was made."""
        if not self._focus():
            return []
        return self.eyes.glance(self.target)

    def watch(self, on):
        """Keep the live map fresh, only during a conversation."""
        (self.eyes.looking.set if on else self.eyes.looking.clear)()

    def changed(self, wait=1.0):
        """Did anything happen since the last click?"""
        hwnd, before = self.clicked
        return self.eyes.changed(before, hwnd, wait) if hwnd else True

    def click(self, element, kind="click"):
        """False if it did not click: stopped, window covered, or you moved the mouse."""
        if not self._focus():
            return False
        if element.get("found") and not element.get("control"):
            element["control"] = auto.Control.CreateControlFromElement(element["found"])
        if element.get("control"):
            try:
                r = element["control"].BoundingRectangle     # it may have moved since we looked
            except (OSError, _ctypes.COMError):
                return False                    # it is gone
            left, top, right, bottom = r.left, r.top, r.right, r.bottom
        else:                                       # words read off the picture of the window
            left, top, right, bottom = element["box"]
        if right <= left or bottom <= top:
            return False
        x, y = (left + right) // 2, (top + bottom) // 2
        if not self._glide_to(x, y):
            return False
        hidden = uncover(x, y)
        self.clicked = (self.target, self.eyes.state(self.target))
        self.eyes.page = None
        try:
            return self._press(x, y, kind) or (
                kind == "click" and bool(element.get("control")) and self._invoke(element["control"]))
        finally:
            for hwnd in hidden:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNA)

    def _invoke(self, control):
        """Something lies over it or it is half off screen: ask the control itself to act."""
        if self.stopped.is_set():
            return False
        try:
            control.GetInvokePattern().Invoke()
            self.on_click()
            return True
        except (AttributeError, OSError, _ctypes.COMError):
            return False

    def click_here(self):
        """Click where the mouse is, if that is in your window."""
        if not self._focus():
            return False
        x, y = win32api.GetCursorPos()
        hidden = uncover(x, y)
        try:
            return self._press(x, y, "click")
        finally:
            for hwnd in hidden:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNA)

    def window(self, action, name=""):
        """minimize, maximize or restore your window, or the one named."""
        hwnd = self.target
        if name:
            found = [w for w in windows() if usable(w) and name in win32gui.GetWindowText(w).lower()]
            hwnd = found[0] if found else None
        elif action != "minimize" and self.minimized and win32gui.IsWindow(self.minimized) \
                and win32gui.IsIconic(self.minimized):
            hwnd = self.minimized           # "maximize" right after "minimize" means the same window
        if not (hwnd and win32gui.IsWindow(hwnd)):
            return False
        if action == "minimize":
            self.minimized = hwnd
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            for _ in range(10):
                if win32gui.IsIconic(hwnd):
                    return True
                time.sleep(0.05)
            return False                    # Windows did not do it: say so
        else:
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE if action == "maximize" else win32con.SW_RESTORE)
            take_foreground(hwnd)
            self.target = hwnd
        return True

    def _press(self, x, y, kind):
        under = win32gui.GetAncestor(win32gui.WindowFromPoint((x, y)), win32con.GA_ROOTOWNER)
        if under != win32gui.GetAncestor(self.target, win32con.GA_ROOTOWNER):
            return False
        down, up = ((win32con.MOUSEEVENTF_RIGHTDOWN, win32con.MOUSEEVENTF_RIGHTUP) if kind == "right"
                    else (win32con.MOUSEEVENTF_LEFTDOWN, win32con.MOUSEEVENTF_LEFTUP))
        self.on_click()
        for _ in range(2 if kind == "double" else 1):
            win32api.mouse_event(down, 0, 0)
            win32api.mouse_event(up, 0, 0)
            time.sleep(0.05)
        return True

    def _glide_to(self, x, y):
        start_x, start_y = last = win32api.GetCursorPos()
        steps = max(1, int(self.speed / 0.01))
        for i in range(1, steps + 1):
            now = win32api.GetCursorPos()
            # Someone else moved the pointer: your input wins.
            if self.stopped.is_set() or abs(now[0] - last[0]) > 3 or abs(now[1] - last[1]) > 3:
                return False
            part = i / steps
            part = part * part * (3 - 2 * part)        # ease in and out
            last = (round(start_x + (x - start_x) * part), round(start_y + (y - start_y) * part))
            win32api.SetCursorPos(last)
            time.sleep(0.01)
        return True

    def title(self):
        return win32gui.GetWindowText(self.target) if self.target else ""

    def key(self, combo):
        if not self._focus():
            return False
        keyboard.send(combo)
        time.sleep(0.15)
        self.eyes.page = None

    def type(self, text):
        if not self._focus():
            return False
        for character in text:
            if self.stopped.is_set() or win32gui.GetForegroundWindow() != self.target:
                return False
            if character == "\n":
                keyboard.send("enter")
            else:
                send_character(character)
            time.sleep(0.008)

    def scroll(self, direction):
        if not self._focus():
            return False
        self.eyes.page = None
        left, top, right, bottom = win32gui.GetWindowRect(self.target)
        if self._glide_to((left + right) // 2, (top + bottom) // 2):
            win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL, 0, 0, 480 if direction == "up" else -480)

    def _shortcuts(self):
        found = {}
        for root in (os.environ.get("APPDATA"), os.environ.get("PROGRAMDATA")):
            if root:
                for link in Path(root, "Microsoft/Windows/Start Menu/Programs").rglob("*.lnk"):
                    if "uninstall" not in link.stem.lower():
                        found.setdefault(link.stem.lower(), str(link))
        return found

    def apps(self):
        """Every name open() accepts."""
        return list(dict.fromkeys([*SITES, *ALIASES, *self._shortcuts()]))

    def search(self, where, query):
        url = search_url(where, query)
        if where == "youtube":
            return self._visit("youtube", url)
        return self._new_tab(url, where)                # keeps the page you are reading

    def wait_for(self, what, before="", need=1, patience=7.0):
        """Give a page just asked for the time to arrive: "video" its player, "videos" at least `need` to choose from.
        `before`: the title of the page that was there. False if it did not come."""
        end, since = time.monotonic() + patience, None
        while time.monotonic() < end and not self.stopped.wait(0.25):
            title = self.title()
            if title == before and time.monotonic() < end - patience / 2:
                continue                    # still the old page (or the same one, asked for again)
            self.eyes.page = None
            if what == "videos":
                count = len(self._videos())
                since = (since or time.monotonic()) if count else None
                if count >= need or (since and time.monotonic() - since > 2):       # no more will fit in this window
                    return True
            if what == "video" and any(e["name"].lower().startswith(("full screen", "exit full screen", "theater mode", "theatre mode", "cinema mode")) for e in self.elements()):
                return True
            if what == "page" and title != before:
                return not self.stopped.wait(1.2)       # the title comes before the rest of the page
        return False

    def tab(self, number, close=False):
        """Show (or close) the tab at that place; -1 is the last. Its name, or how many there are."""
        web = browser.browsers([w for w in windows() if usable(w)])
        hwnd = self.target if self.target in web else web[0] if web else None
        if not hwnd:
            return 0
        self.target = hwnd
        top = win32gui.GetWindowRect(hwnd)[1]
        # Tabs of the browser itself are in one row at its top; a page can have "tabs" of its own.
        found = sorted((e for e in self.elements() if e["type"] == "TabItem" and e["box"][1] - top < 60), key=lambda e: e["box"][0])
        if not found or number == 0 or number > len(found):
            return len(found)
        chosen = found[number - 1 if number > 0 else -1]
        tab = auto.Control.CreateControlFromElement(chosen["found"])
        browser.select(tab)
        self.eyes.page = None
        name = re.sub(r" - Memory usage.*$", "", chosen["name"])
        if close:
            for _ in range(10):         # never close a tab unless it is certainly the one in view
                if browser.selected(tab):
                    break
                time.sleep(0.1)
            else:
                return "" if self.stopped.is_set() else None
            if self.key("ctrl+w") is False:
                return None
        return name

    def is_full_screen(self):
        if not self.target:
            return False
        screen = win32api.GetMonitorInfo(win32api.MonitorFromWindow(self.target, win32con.MONITOR_DEFAULTTONEAREST))["Monitor"]
        left, top, right, bottom = win32gui.GetWindowRect(self.target)
        # A maximised window hangs a little over the edges, but leaves the taskbar free.
        return left <= screen[0] and top <= screen[1] and right >= screen[2] and bottom >= screen[3]

    def open_names(self):
        return [win32gui.GetWindowText(w) for w in windows() if usable(w) and win32gui.GetClassName(w) not in ("Progman", "WorkerW")]

    def bring(self, name):
        """Show a window or browser tab that is already open, as large as it was. False if there is none."""
        hwnd = next((w for w in windows() if usable(w) and re.search(rf"\b{re.escape(name)}\b", win32gui.GetWindowText(w), re.I)), None)
        if not hwnd:
            web = browser.browsers([w for w in windows() if usable(w)])
            hwnd = next((w for w in web if name in ("browser", os.path.basename(browser.program(w)).lower().removesuffix(".exe"))), None)
        if not hwnd:
            return self._switch(name)
        for _ in range(5):
            take_foreground(hwnd)
            if win32gui.GetForegroundWindow() == hwnd:
                self.target = hwnd
                return True
            time.sleep(0.1)
        return False

    def writing(self):
        """Is the keyboard in a box where letters would be typed?"""
        if not self._focus():
            return True
        try:
            control = auto.GetFocusedControl()
            return bool(control) and control.ControlTypeName in ("EditControl", "ComboBoxControl")
        except (OSError, _ctypes.COMError):
            return False

    def pressed(self, element):
        try:
            pattern = auto.Control.CreateControlFromElement(element["found"]).GetPattern(auto.PatternId.TogglePattern)
            return bool(pattern) and pattern.ToggleState == 1
        except (OSError, AttributeError, KeyError, _ctypes.COMError):
            return False

    def play(self, what):
        address = self.background.submit(first_video, what)         # looked up while the window is found
        if not self._switch("youtube"):
            return self._new_tab(address.result(), "youtube")
        if not self._focus():
            return False
        if self.press_named(what):          # it is already on your screen: click that one
            return True
        if browser.has_tabs(self.target):
            return self._visit("youtube", address.result(), settle=0.2)
        # An installed YouTube app has no address bar: use the page's own search box.
        box = next((e for e in self.elements() if e["type"] in ("Edit", "ComboBox")
                    and e["name"].lower().startswith("search")), None)
        if not (box and self.click(box)):
            return False                # typing blind could select or change the page
        keyboard.send("ctrl+a")
        if self.type(what) is False:
            return False
        keyboard.send("enter")
        for _ in range(4):              # wait for results that actually match
            time.sleep(1.0)
            if self.press_named(what):
                return True
        return self._press_first_video()

    def _videos(self):
        """The videos or songs on screen, in reading order: left to right, then down."""
        elements = self.elements()
        menus = [e["box"] for e in elements if e["name"] == "More actions"]     # every video card has one

        def is_video(element):
            left, top, right, bottom = element["box"]
            if element["type"] not in ("Hyperlink", "ListItem"):
                return False
            if VIDEO.search(element["name"]) or (len(element["name"]) > 25 and bottom - top >= 60):
                return True
            # A playlist or mix title has no length: it sits just left of its card's menu button.
            return any(abs(top - m[1]) <= 30 and 0 <= m[0] - right <= 500 and right - left > 60 for m in menus)

        found = {}
        for element in filter(is_video, elements):
            found.setdefault(element["box"], element)
        return sorted(found.values(), key=lambda e: (e["box"][1] // 40, e["box"][0]))

    def press_named(self, what):
        """Click the video or song on screen whose title has the words said. False if none has."""
        videos = self._videos()
        scores = [mentions(what, e["name"]) for e in videos]
        if not videos or max(scores) < 0.75:
            return False
        return self.click(videos[scores.index(max(scores))])

    def _press_first_video(self):
        for _ in range(3):
            if self.stopped.is_set():
                break
            videos = self._videos()
            if videos:
                return self.click(videos[0])
            time.sleep(1.0)
        return False

    def _switch(self, word):
        """Bring forward the tab that already shows `word`. False if no browser has one."""
        found = browser.find(windows(), word)
        if not found:
            return False
        hwnd, tab = found
        for _ in range(5):              # Windows can take a moment, or refuse the first time
            take_foreground(hwnd)
            if win32gui.GetForegroundWindow() == hwnd and not win32gui.IsIconic(hwnd):
                break
            time.sleep(0.1)
        else:
            print(f"could not bring the {word} window forward", flush=True)
            return False                # so it is opened afresh, not just said to be
        if tab:
            browser.select(tab)
        self.target = hwnd
        return True

    def _visit(self, word, url, settle=1.0):
        """Load the address in your open tab for that site, else in a new tab of your browser."""
        if not (self._switch(word) and self._focus()):
            return self._new_tab(url, word)
        if not browser.address_bar(self.target):
            return self._new_tab(url, word)         # e.g. Firefox, or an installed web app
        if win32gui.GetForegroundWindow() != self.target or self.stopped.is_set():
            return False
        keyboard.send("ctrl+a")
        keyboard.write(url)
        keyboard.send("delete")         # drops whatever the address bar tried to add
        before = self.eyes.state(self.target)
        keyboard.send("enter")
        time.sleep(settle)
        if not self.eyes.changed(before, self.target, 2.5) and not self.stopped.is_set():
            print("the address did not load; using a new tab", flush=True)
            return self._new_tab(url, word)
        return True

    def _new_tab(self, url, word):
        found = browser.browsers(windows())
        if not found:
            os.startfile(url)           # no browser open yet: Windows picks one
            self._show(word)
            return True
        subprocess.Popen([browser.program(found[0]), url])
        time.sleep(0.8)
        take_foreground(found[0])
        self.target = found[0]
        return True

    def _show(self, title):
        """Bring the browser tab just opened to the front, so the next command reaches it."""
        for attempt in range(20):
            time.sleep(0.15)
            found = [w for w in windows() if usable(w) and title in win32gui.GetWindowText(w).lower()]
            if found and attempt >= 6:
                take_foreground(found[0])
                self.target = found[0]
                return

    def spotify(self, what):
        """Search inside the Spotify you use and press the first result. False if nothing started."""
        if not self._switch("spotify") and self.open("spotify") is False:
            return False
        box = None
        for _ in range(8):              # a freshly opened player takes a moment
            box = next((e for e in self.elements() if e["type"] in ("Edit", "ComboBox")
                        and "want to play" in e["name"].lower()), None)
            if box or self.stopped.is_set():
                break
            time.sleep(1.0)
        if not (box and self.click(box)):
            return False
        keyboard.send("ctrl+a")
        if self.type(what) is False:
            return False
        time.sleep(0.6)
        keyboard.send("enter")
        words = [w for w in what.lower().split() if len(w) > 2]
        for attempt in range(5):        # results take a moment; older buttons are still there meanwhile
            time.sleep(1.0)
            found = [e for e in self.elements() if e["type"] == "Button" and e["name"].lower().startswith("play ")]
            matching = [e for e in found if any(word in e["name"].lower() for word in words)]
            if matching or (found and attempt == 4):    # no title match, e.g. "top hits": take the first
                chosen = (matching or found)[0]
                print(f"spotify pressed: {chosen['name']}".encode("ascii", "replace").decode(), flush=True)
                return self.click(chosen)
        return False

    def close(self, name):
        """Close an app as its X button does, or just the tab if it is a page in your browser."""
        names = [name, name[:-1]] if name.endswith("s") else [name]
        open_windows = [w for w in windows() if usable(w)]
        web = browser.browsers(open_windows)
        for word in names:
            if word in ("chrome", "brave", "edge", "browser"):
                found = [w for w in web if word == "browser" or word in browser.program(w).lower()]
            else:                       # titles look like "Calculator" or "notes - Notepad"
                found = [w for w in open_windows if w not in web
                         and re.search(rf"(^|- ){re.escape(word)}$|^{re.escape(word)}\b", win32gui.GetWindowText(w), re.I)]
            if found:
                win32gui.PostMessage(found[0], win32con.WM_CLOSE, 0, 0)
                return True
            page = browser.find(open_windows, word)
            if page:
                return self._close_page(*page)
        return False

    def _close_page(self, hwnd, tab):
        if not browser.has_tabs(hwnd):          # an installed web app: the window is the app
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            return True
        take_foreground(hwnd)
        if tab:
            browser.select(tab)
        if win32gui.GetForegroundWindow() != hwnd:
            return False
        keyboard.send("ctrl+w")
        return True

    def play_nth(self, where, number):
        """Click the video (or Spotify result) at that place on your screen; -1 is the last.
        True, or else how many there are."""
        if not (self._switch(where) and self._focus()):
            return 0
        if where == "spotify":
            found = [e for e in self.elements() if e["type"] == "Button" and e["name"].lower().startswith("play ")]
        else:
            found = self._videos()
        if not found or number > len(found) or number == 0:
            return len(found)
        return True if self.click(found[number - 1 if number > 0 else -1]) else 0

    def open(self, name):
        self.opened = None
        command = ALIASES.get(name)
        if not command and name in SITES and self._switch(name):
            return True                 # already open: use it
        if not command:
            shortcuts = self._shortcuts()
            if name in shortcuts:           # an installed app wins over its website
                command = shortcuts[name]
            elif name in SITES:
                return self._new_tab(SITES[name], name)
            else:
                names = list(shortcuts)
                found = match(name, names)
                if not found:
                    return False
                command = shortcuts[min((names[i] for i in found), key=len)]
        existing = set(windows())
        os.startfile(command)
        for attempt in range(40):       # wait for the app's window so the next step reaches it
            time.sleep(0.15)
            if attempt % 5 == 4:        # it may have opened behind your window: bring it forward
                fresh = [w for w in windows() if usable(w) and (w not in existing
                         or name in win32gui.GetWindowText(w).lower())]
                fresh.sort(key=lambda w: w in existing)         # a new window comes first
                if fresh:
                    take_foreground(fresh[0])
            now = win32gui.GetForegroundWindow()
            if not usable(now) or (now in existing and name not in win32gui.GetWindowText(now).lower()):
                continue
            time.sleep(0.6)
            if win32gui.GetForegroundWindow() == now:       # not just a flash of focus
                self.target = now
                self.opened = now if now not in existing else None
                return True
        return None                     # started, but no window to send later steps to

    # --- helpers ---
    def close_window(self, hwnd):
        if win32gui.IsWindow(hwnd):
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)

    def volume(self):
        return sound.level()

    def set_volume(self, percent):
        sound.set_level(percent)

    def brightness(self):
        """None on screens Windows cannot dim, such as most desktop monitors."""
        try:
            import win32com.client
            screens = win32com.client.GetObject(r"winmgmts:\\.\root\wmi").InstancesOf("WmiMonitorBrightness")
            return next(iter(screens)).CurrentBrightness
        except Exception:
            return None

    def set_brightness(self, percent):
        import win32com.client
        service = win32com.client.GetObject(r"winmgmts:\\.\root\wmi")
        for screen in service.InstancesOf("WmiMonitorBrightnessMethods"):
            wanted = screen.Methods_("WmiSetBrightness").InParameters.SpawnInstance_()
            wanted.Properties_.Item("Timeout").Value = 1
            wanted.Properties_.Item("Brightness").Value = int(percent)
            screen.ExecMethod_("WmiSetBrightness", wanted)

    def page_text(self, limit=6000):
        """The words of the page or document in your window."""
        if not self._focus():
            return ""
        pieces, deadline = [], time.monotonic() + 4
        try:
            for control, _depth in auto.WalkControl(auto.ControlFromHandle(self.target), maxDepth=30):
                if time.monotonic() > deadline or sum(map(len, pieces)) > limit or self.stopped.is_set():
                    break
                kind = control.ControlTypeName
                if kind == "DocumentControl":
                    pattern = control.GetPattern(auto.PatternId.TextPattern)
                    text = pattern.DocumentRange.GetText(limit) if pattern else ""
                    if len(text.strip()) > 200:
                        return re.sub(r"\s*\n\s*", "\n", text).strip()
                elif kind == "TextControl" and len((control.Name or "").strip()) > 2:
                    pieces.append(control.Name.strip())
        except (OSError, _ctypes.COMError):
            pass
        return " ".join(pieces)[:limit]

    def find_files(self, name):
        """Your files with all these words in the name, newest first. Programs and scripts are left out."""
        words = _normal(name).split()
        if not words or sum(map(len, words)) < 3:
            return []
        from win32com.shell import shell, shellcon
        roots = [shell.SHGetFolderPath(0, c, None, 0) for c in (shellcon.CSIDL_DESKTOPDIRECTORY, shellcon.CSIDL_PERSONAL)]
        roots.append(str(Path.home() / "Downloads"))
        runnable = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".scr", ".com", ".lnk", ".py", ".pyw", ".reg"}
        found, deadline = [], time.monotonic() + 3
        for root in roots:
            for folder, inside, files in os.walk(root):
                deep = len(Path(folder).relative_to(root).parts)
                inside[:] = [d for d in inside if deep < 3 and not d.startswith((".", "node_modules", "__"))]
                for file in files:
                    path = Path(folder, file)
                    if path.suffix.lower() not in runnable and all(w in _normal(path.stem).split() for w in words):
                        found.append(path)
                if time.monotonic() > deadline:
                    break

        def changed(path):
            try:
                return path.stat().st_mtime
            except OSError:
                return 0
        return sorted(set(found), key=changed, reverse=True)

    # --- reading the picture of the window, for apps that do not name their buttons ---
    def _lines(self):
        """The words in your window, line by line, with their places."""
        return self.words.read(self.target) if self._focus() else []

    def read_words(self, wanted):
        """Places in the window showing exactly these words, as things that can be clicked."""
        said = _normal(wanted).split()
        found = []
        try:
            lines = self._lines()
        except Exception as error:          # no reader for this language, or a window that cannot be pictured
            print(f"could not read the window: {error!r}", flush=True)
            return []
        for line in lines if said else []:
            words = [_normal(w) for w, _ in line]
            for i in range(len(words) - len(said) + 1):
                if words[i:i + len(said)] == said:
                    boxes = [b for _, b in line[i:i + len(said)]]
                    found.append({"name": " ".join(w for w, _ in line[i:i + len(said)]), "type": "Text", "control": None,
                                  "box": (boxes[0][0], min(b[1] for b in boxes), boxes[-1][2], max(b[3] for b in boxes))})
        return found

    def screen_text(self):
        try:
            return ". ".join(" ".join(w for w, _ in line) for line in self._lines())
        except Exception as error:
            print(f"could not read the window: {error!r}", flush=True)
            return ""

    # --- the text you selected ---
    def selection(self):
        """Without touching your clipboard if the app tells; else by copying, and putting your clipboard back."""
        if not self._focus():
            return ""
        try:
            control = auto.GetFocusedControl()
            pattern = control and control.GetPattern(auto.PatternId.TextPattern)
            text = "".join(r.GetText(-1) for r in pattern.GetSelection()) if pattern else ""
            if text.strip():
                return text.strip()
        except (OSError, AttributeError, TypeError, _ctypes.COMError):
            pass
        # In a command window Ctrl+C would stop what is running.
        if win32gui.GetClassName(self.target) in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"):
            return ""
        before = clipboard()
        if before is None:
            return ""                       # a picture or files are in it: leave them alone
        count = ctypes.windll.user32.GetClipboardSequenceNumber()
        keyboard.send("ctrl+c")
        for _ in range(10):
            time.sleep(0.05)
            if ctypes.windll.user32.GetClipboardSequenceNumber() != count:
                time.sleep(0.05)
                text = clipboard() or ""
                set_clipboard(before)
                return text.strip()
        return ""

    def paste(self, text):
        """Put text over the selection. False if the window would not take it."""
        if not self._focus():
            return False
        before = clipboard()
        if before is None:
            return self.type(" ".join(text.split())) is not False
        set_clipboard(text)
        keyboard.send("ctrl+v")
        time.sleep(0.5)                     # the app reads it a moment later
        set_clipboard(before)
        return True

    # --- side by side ---
    def arrange(self, name, side):
        """Put that window on the left or right half of its screen. '' if done, else what went wrong."""
        if name.lower() in ("this", "it", "that", "this window"):
            hwnd = self.target
        else:
            name = name.lower()
            hwnd = next((w for w in windows() if usable(w) and name in win32gui.GetWindowText(w).lower()), None)
            if not hwnd or browser.has_tabs(hwnd):
                if self._switch(name) or self.open(name):
                    hwnd = self.target
        if not (hwnd and win32gui.IsWindow(hwnd)):
            return f"I can't find {name}."
        last, when, where = self.placed
        if hwnd == last and where != side and time.monotonic() - when < 10:
            return "Both are tabs in the same browser window, so I can't put them side by side."
        take_foreground(hwnd)
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        area = win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST))["Work"]
        half = (area[2] - area[0]) // 2
        left = area[0] + (half if side == "right" else 0)
        time.sleep(0.2)
        # Windows draws an invisible edge round a window: allow for it, or there is a gap.
        seen = ctypes.wintypes.RECT()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(seen), ctypes.sizeof(seen))
        real = win32gui.GetWindowRect(hwnd)
        edge = [seen.left - real[0], seen.top - real[1], real[2] - seen.right, real[3] - seen.bottom]
        edge = [e if 0 <= e <= 20 else 0 for e in edge]
        try:
            win32gui.SetWindowPos(hwnd, 0, left - edge[0], area[1] - edge[1], half + edge[0] + edge[2],
                                  area[3] - area[1] + edge[1] + edge[3], win32con.SWP_NOZORDER)
        except win32gui.error:
            return f"Windows did not let me move {name}."
        self.placed, self.target = (hwnd, time.monotonic(), side), hwnd
        return ""

    def open_path(self, path):
        os.startfile(path)

    def show_file(self, path, app):
        """Open a file Glide wrote in that editor and bring it forward. True once it is in front."""
        writer.show(path, app)
        for _ in range(60):
            time.sleep(0.2)
            if self.stopped.is_set():
                return False
            hwnd = next((w for w in windows() if usable(w) and path.name.lower() in win32gui.GetWindowText(w).lower()), None)
            if hwnd:
                take_foreground(hwnd)
                self.target, self.eyes.page = hwnd, None
                return True
        return False

    def _box(self, begins, tries=6):
        for _ in range(tries):
            found = next((e for e in self.elements() if e["type"] in ("Edit", "ComboBox")
                          and e["name"].lower().startswith(begins)), None)
            if found or self.stopped.is_set():
                return found
            time.sleep(1.0)
        return None

    def whatsapp_draft(self, name, text):
        """Open the one chat with that name and type the message, without sending. True, or why not."""
        if self.open("whatsapp") is not True:
            return "I could not open WhatsApp."
        search = self._box("search", tries=12)
        if not (search and self.click(search)):
            return "I could not find the search box in WhatsApp. Is it signed in?"
        keyboard.send("ctrl+a")
        if self.type(name) is False:
            return "I could not type in WhatsApp."
        time.sleep(1.5)
        wanted = _normal(name)
        chats = [e for e in self.elements() if e["type"] == "ListItem"
                 and re.match(rf"{re.escape(wanted)}\b", _normal(e["name"]))]
        if len(chats) != 1:
            return (f"I found no chat called {name}." if not chats
                    else f"More than one chat starts with {name}. Say the full name.")
        if not self.click(chats[0]):
            return "I could not open that chat."
        time.sleep(1.0)
        box = self._box("type")
        if not (box and self.click(box)):
            return "I could not find the message box."
        if self.type(text) is False:            # added after anything you had already written there
            return "I could not type the message."
        return True
