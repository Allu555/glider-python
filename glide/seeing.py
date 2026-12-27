"""The live map: what can be clicked in your window, kept ready while you talk.

Windows says when something changes, and only then is the window read again. Nothing here takes the focus or clicks."""
import _ctypes
import ctypes
import ctypes.wintypes
import os
import queue
import threading
import time

import uiautomation as auto
import win32con
import win32gui
import win32process
from uiautomation import uiautomation as core

CLICKABLE = {"ButtonControl", "CheckBoxControl", "ComboBoxControl", "RadioButtonControl",
             "MenuItemControl", "TabItemControl", "HyperlinkControl", "ListItemControl",
             "TreeItemControl", "EditControl", "SplitButtonControl"}
MOST = 300
FRESH = 2.5             # some programs do not report their changes: never trust the map for longer
WAIT = 3.0              # a frozen program must not freeze Glide
NAME, KIND, BOX, HIDDEN = 30005, 30003, 30001, 30022
# Menus and windows coming forward; things appearing, moving, renamed, selected, switched.
EVENTS = ((0x0003, 0x0007), (0x8000, 0x8013))
CURSOR, CARET = -9, -8


def _process(hwnd):
    return win32process.GetWindowThreadProcessId(hwnd)[1] if hwnd else 0


class Changes(threading.Thread):
    """Counts what Windows reports as changed, for each program."""

    def __init__(self):
        super().__init__(daemon=True)
        self.count, self.when = {}, {}
        self.front = 0                  # how often another window came forward
        self.start()

    def run(self):
        user = ctypes.windll.user32
        kind = ctypes.WINFUNCTYPE(None, ctypes.wintypes.HANDLE, ctypes.wintypes.DWORD, ctypes.wintypes.HWND, ctypes.c_long,
                                  ctypes.c_long, ctypes.wintypes.DWORD, ctypes.wintypes.DWORD)

        def happened(_hook, event, hwnd, thing, _child, _thread, _time):
            if thing in (CURSOR, CARET) or not hwnd:
                return
            program = _process(hwnd)
            if program == os.getpid():
                return
            if event == 3:
                self.front += 1
            self.count[program] = self.count.get(program, 0) + 1
            self.when[program] = time.monotonic()
        self.keep = kind(happened)              # or Python would throw it away
        user.SetWinEventHook.argtypes = [ctypes.wintypes.DWORD, ctypes.wintypes.DWORD, ctypes.wintypes.HMODULE, kind,
                                         ctypes.wintypes.DWORD, ctypes.wintypes.DWORD, ctypes.wintypes.DWORD]
        for first, last in EVENTS:
            user.SetWinEventHook(first, last, None, self.keep, 0, 0, 2)      # 2: not Glide's own
        message = ctypes.wintypes.MSG()
        while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user.DispatchMessageW(ctypes.byref(message))

    def moment(self, hwnd):
        return self.count.get(_process(hwnd), 0), self.front, win32gui.GetWindowText(hwnd) if hwnd else ""


class Page:
    """One reading of a window."""

    def __init__(self, hwnd, moment, elements):
        self.hwnd, self.moment, self.elements = hwnd, moment, elements
        self.when = time.monotonic()


class Reader(threading.Thread):
    """Reads windows on its own thread, so one that hangs can be given up on."""

    def __init__(self, changes):
        super().__init__(daemon=True)
        self.changes, self.jobs = changes, queue.Queue()
        self.start()

    def run(self):
        with auto.UIAutomationInitializerInThread():
            client = core._AutomationClient.instance().IUIAutomation
            kinds = [getattr(auto.ControlType, k) for k in sorted(CLICKABLE)]
            wanted = client.CreatePropertyCondition(KIND, kinds[0])
            for kind in kinds[1:]:
                wanted = client.CreateOrCondition(wanted, client.CreatePropertyCondition(KIND, kind))
            ask = client.CreateCacheRequest()
            for part in (NAME, KIND, BOX, HIDDEN):
                ask.AddProperty(part)
            while True:
                hwnd, done = self.jobs.get()
                if hwnd is None:
                    return
                moment, start = self.changes.moment(hwnd), time.monotonic()
                try:
                    page = Page(hwnd, moment, self._read(client, hwnd, wanted, ask))
                except (OSError, ValueError, _ctypes.COMError) as error:
                    if error.args[0] != -2147220991:        # it was just closing or changing: nothing is wrong
                        print(f"could not read the window: {error!r}", flush=True)
                    page = Page(hwnd, moment, [])
                page.took = time.monotonic() - start
                done.put(page)

    @staticmethod
    def _read(client, hwnd, wanted, ask):
        """Everything clickable in one question to the program: one by one took ten times as long."""
        found, out = client.ElementFromHandle(hwnd).FindAllBuildCache(4, wanted, ask), []
        for i in range(found.Length):
            element = found.GetElement(i)
            name, r = (element.CachedName or "").strip(), element.CachedBoundingRectangle
            if name and not element.CachedIsOffscreen and r.right > r.left and r.bottom > r.top:
                kind = auto.ControlTypeNames[element.CachedControlType]
                out.append({"name": name[:80], "type": kind.replace("Control", ""), "found": element,
                            "box": (r.left, r.top, r.right, r.bottom)})
                if len(out) >= MOST:
                    break
        return out


class Eyes:
    def __init__(self):
        self.changes = Changes()
        self.reader = Reader(self.changes)
        self.page = None
        self.looking = threading.Event()        # set: a conversation is on, keep the map fresh
        self.window = lambda: None              # which window to watch
        self.used = 0
        threading.Thread(target=self._watch, daemon=True).start()

    def read(self, hwnd):
        """A new reading, or an empty one if the program does not answer in time."""
        reader, done = self.reader, queue.Queue()
        reader.jobs.put((hwnd, done))
        try:
            page = done.get(timeout=WAIT)
        except queue.Empty:
            print("the window did not answer in time", flush=True)
            if self.reader is reader:           # leave it behind; it ends once the program answers
                reader.jobs.put((None, None))
                self.reader = Reader(self.changes)
            return []
        self.page = page
        return page.elements

    def glance(self, hwnd):
        """The map if nothing has changed since it was made, else a new reading."""
        page = self.page
        if (page and page.hwnd == hwnd and page.elements and time.monotonic() - page.when < FRESH
                and page.moment == self.changes.moment(hwnd)):
            self.used += 1
            return page.elements
        return self.read(hwnd)

    def _watch(self):
        rest = 0.0
        while True:
            self.looking.wait()
            time.sleep(0.2)
            hwnd = self.window()
            try:
                if not hwnd or not win32gui.IsWindow(hwnd) or win32gui.IsIconic(hwnd) or time.monotonic() < rest:
                    continue
                page, now = self.page, self.changes.moment(hwnd)
                if page and page.hwnd == hwnd and page.moment == now and time.monotonic() - page.when < FRESH * 0.6:
                    continue
                self.read(hwnd)
                # A page that never stands still must not keep the processor busy.
                rest = time.monotonic() + max(0.6, 6 * getattr(self.page, "took", 0.5))
            except Exception as error:          # the window closed meanwhile
                print(f"live map: {error!r}", flush=True)
                rest = time.monotonic() + 2

    def state(self, hwnd):
        """How a window is now, to compare with later: what Windows reported, and what it looks like."""
        return self.changes.moment(hwnd), self._picture(hwnd)

    @staticmethod
    def _picture(hwnd):
        try:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            return hash(Words._shot(hwnd, right - left, bottom - top))
        except Exception:                       # closed, or it will not be pictured
            return None

    def changed(self, before, hwnd, wait=1.0):
        """Did anything happen in that window (or did another come forward) since `before`? Only "no" when neither
        Windows nor the picture shows a change: many programs do not report theirs."""
        end = time.monotonic() + wait
        moment, picture = before
        while True:
            if not win32gui.IsWindow(hwnd) or self.changes.moment(hwnd) != moment:
                return True
            if picture is None or self._picture(hwnd) != picture:
                return True
            if time.monotonic() > end:
                return False
            time.sleep(0.03)


class Words:
    """The words in the picture of a window. Only the part that changed is read again."""

    def __init__(self):
        self.hwnd = self.picture = self.where = None
        self.lines = []

    def read(self, hwnd):
        """[[(word, box), ...], ...] in screen pixels. Only that window is looked at, not what lies over it."""
        import numpy as np
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        new = np.frombuffer(self._shot(hwnd, right - left, bottom - top), np.uint8).reshape(bottom - top, right - left, 4)
        first, last, kept = 0, len(new), []
        if hwnd == self.hwnd and self.picture is not None and self.picture.shape == new.shape:
            rows = np.flatnonzero((new[:, :, :3] != self.picture[:, :, :3]).any(axis=(1, 2)))
            if not len(rows):
                first = last = 0
                kept = self.lines
            else:
                first, last = max(0, int(rows[0]) - 30), min(len(new), int(rows[-1]) + 31)
                for _ in range(3):              # a line of text must not be cut in two
                    for line in self.lines:
                        high, low = min(b[1] for _, b in line), max(b[3] for _, b in line)
                        if low > first and high < last:
                            first, last = min(first, high), max(last, low)
                kept = [ln for ln in self.lines if max(b[3] for _, b in ln) <= first or min(b[1] for _, b in ln) >= last]
        fresh = self._recognise(new[first:last], first) if last - first > 0 else []
        self.hwnd, self.picture = hwnd, new
        self.lines = sorted([*kept, *fresh], key=lambda ln: ln[0][1][1])
        return [[(w, (x1 + left, y1 + top, x2 + left, y2 + top)) for w, (x1, y1, x2, y2) in line] for line in self.lines]

    @staticmethod
    def _shot(hwnd, width, height):
        import win32ui
        screen = win32gui.GetWindowDC(hwnd)
        source = win32ui.CreateDCFromHandle(screen)
        memory, picture = source.CreateCompatibleDC(), win32ui.CreateBitmap()
        try:
            picture.CreateCompatibleBitmap(source, width, height)
            memory.SelectObject(picture)
            ctypes.windll.user32.PrintWindow(hwnd, memory.GetSafeHdc(), 2)       # 2: also what the graphics card drew
            return picture.GetBitmapBits(True)
        finally:
            memory.DeleteDC()
            source.DeleteDC()
            win32gui.ReleaseDC(hwnd, screen)
            win32gui.DeleteObject(picture.GetHandle())

    @staticmethod
    def _recognise(part, down):
        import asyncio

        import numpy as np
        from winsdk.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winsdk.windows.media.ocr import OcrEngine
        from winsdk.windows.storage.streams import DataWriter
        reader = OcrEngine.try_create_from_user_profile_languages()
        if not reader:
            return []
        if len(part) < 60:                      # the reader refuses very thin pictures
            part = np.vstack([part, np.zeros((60 - len(part), *part.shape[1:]), np.uint8)])
        writer = DataWriter()
        writer.write_bytes(part.tobytes())
        image = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, part.shape[1], part.shape[0])

        async def read():
            return await reader.recognize_async(image)
        return [[(w.text, (int(w.bounding_rect.x), int(down + w.bounding_rect.y), int(w.bounding_rect.x + w.bounding_rect.width),
                           int(down + w.bounding_rect.y + w.bounding_rect.height))) for w in line.words]
                for line in asyncio.run(read()).lines]
