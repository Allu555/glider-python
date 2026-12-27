"""Glide on screen: a floating orb with a status pill, captions, and a typing box. No window."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QApplication, QLineEdit, QMenu, QVBoxLayout, QWidget

from . import panels, skills, store, themes

FLOATING = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
PASSIVE = FLOATING | Qt.WindowDoesNotAcceptFocus        # clicking must not take focus from your app

# what the pill says; the colours come from the theme
LABELS = {"starting": "Loading", "idle": "Click to talk", "listening": "Listening", "working": "Working",
          "thinking": "Thinking", "speaking": "Speaking"}
SPEEDS = {"Slow": 0.6, "Normal": 0.25, "Fast": 0.1, "Fastest": 0.01}

WIDTH, HEIGHT = 280, 150
CENTRE = QPointF(WIDTH / 2, 54)
RADIUS = 36
PILL = QRectF(20, 108, 240, 32)
LANGUAGE_BUTTON = QRectF(PILL.right() - 130, PILL.top() + 6, 34, 20)
KEYS_BUTTON = QRectF(PILL.right() - 92, PILL.top(), 30, 32)
MENU_BUTTON = QRectF(PILL.right() - 62, PILL.top(), 30, 32)
STOP_BUTTON = QRectF(PILL.right() - 32, PILL.top(), 30, 32)


def smooth(painter):
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)


def font(size, weight=QFont.Normal):
    face = QFont("Segoe UI Variable Text", size, weight)
    face.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Nirmala UI"])      # the last one has Malayalam
    return face


def faint(colour, alpha):
    colour = QColor(colour)
    colour.setAlpha(alpha)
    return colour


def panel(painter, box, corner):
    """The plain surface behind the bar, the captions and the labels, with a hairline edge."""
    theme = themes.current
    painter.setPen(QPen(faint(theme.text, 30), 1))
    painter.setBrush(QColor(theme.surface))
    painter.drawRoundedRect(box, corner, corner)


class Pointer(QWidget):
    """Shows where Glide is working: rides on the mouse, ripples on a click. Clicks pass through it."""

    TIP = QPointF(34, 34)

    def __init__(self):
        super().__init__(None, PASSIVE | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(300, 110)
        self.label, self.clicked_at = "", 0.0
        self.trail = []
        self.follow = QTimer(self, interval=16)
        self.follow.timeout.connect(self._follow)
        self.leave = QTimer(self, singleShot=True, interval=1200)
        self.leave.timeout.connect(self.stop)

    def begin(self, label=""):
        self.label = label or self.label
        self.leave.stop()
        self._follow()
        self.follow.start()
        self.show()

    def finish(self):
        if self.isVisible():
            self.leave.start()          # stays a moment so you can see where it ended

    def stop(self):
        self.follow.stop()
        self.label = ""
        self.trail = []
        self.hide()

    def click(self):
        self.clicked_at = time.monotonic()
        self.begin()
        self.finish()

    def _follow(self):
        self.trail = [*self.trail[-9:], QCursor.pos()]
        self.move(QCursor.pos() - self.TIP.toPoint())
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        smooth(painter)
        theme, age = themes.current, time.monotonic() - self.clicked_at
        for n, (a, b) in enumerate(zip(self.trail, self.trail[1:])):        # a thin line where the mouse has just been
            if a != b:
                painter.setPen(QPen(faint(theme.accent, 10 + n * 14), 1 + n * 0.25, Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(self.TIP + QPointF(a - self.trail[-1]), self.TIP + QPointF(b - self.trail[-1]))
        if age < 0.45:                                                      # a click: one ring, opening and fading
            part = 1 - (1 - age / 0.45) ** 3
            painter.setPen(QPen(faint(theme.accent, round(230 * (1 - part))), 2))
            painter.setBrush(faint(theme.accent, round(60 * (1 - part))))
            painter.drawEllipse(self.TIP, 5 + part * 19, 5 + part * 19)
        themes.draw_pointer(painter, self.TIP + QPointF(3, 3), 22, (QColor(theme.accent).lighter(135), theme.accent), "#ffffff")
        if self.label:
            painter.setFont(font(10, QFont.Medium))
            text = QFontMetrics(painter.font()).elidedText(self.label, Qt.ElideRight, 210)
            tag = QRectF(58, 62, QFontMetrics(painter.font()).horizontalAdvance(text) + 26, 28)
            panel(painter, tag, 14)
            painter.setPen(QColor(theme.text))
            painter.drawText(tag, Qt.AlignCenter, text)


class Captions(QWidget):
    """What was heard and what Glide answered, as text on the screen. Clicks pass through it."""

    def __init__(self):
        super().__init__(None, PASSIVE | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.you, self.reply = "", ""
        self.keep = lambda: False       # true while Glide waits for an answer
        self.font_you, self.font_reply = font(10), font(12, QFont.Medium)
        self.fade = QTimer(self, singleShot=True, interval=7000)
        self.fade.timeout.connect(self._expire)
        self.anchor = QPointF(0, 0)

    def heard(self, text):
        self.you, self.reply = text, ""
        self._present()

    def so_far(self, text):
        """The words while you are still talking."""
        self.you, self.reply = f"{text} \u2026", ""
        self._present()

    def answer(self, text):
        self.reply = text
        self._present()

    def _expire(self):
        if self.keep():
            self.fade.start()
        else:
            self.hide()

    def _height(self, face, text):
        if not text:
            return 0
        return QFontMetrics(face).boundingRect(0, 0, 320, 400, Qt.TextWordWrap, text).height()

    def _present(self):
        you, reply = self._height(self.font_you, self.you), self._height(self.font_reply, self.reply)
        self.resize(352, you + reply + (6 if you and reply else 0) + 24)
        self.place(self.anchor)
        self.show()
        self.update()
        self.fade.start()

    def place(self, top_centre):
        self.anchor = top_centre
        area = (QApplication.screenAt(top_centre.toPoint()) or QApplication.primaryScreen()).availableGeometry()
        x = min(max(area.left(), top_centre.x() - self.width() / 2), area.right() - self.width())
        y = top_centre.y()
        if y + self.height() > area.bottom():           # orb near the bottom: captions go above it
            y -= self.height() + HEIGHT
        self.move(round(x), round(y))

    def paintEvent(self, _event):
        painter = QPainter(self)
        smooth(painter)
        panel(painter, QRectF(self.rect()).adjusted(1, 1, -1, -1), 16)
        top = 12
        for face, colour, text in ((self.font_you, themes.current.quiet, self.you),
                                   (self.font_reply, themes.current.text, self.reply)):
            if not text:
                continue
            height = self._height(face, text)
            painter.setFont(face)
            painter.setPen(QColor(colour))
            painter.drawText(QRectF(16, top, 320, height), Qt.TextWordWrap | Qt.AlignHCenter, text)
            top += height + 6


class Typing(QWidget):
    """A small box for typing a command instead of saying it."""

    def __init__(self, submit):
        super().__init__(None, FLOATING)
        self.submit = submit
        self.setWindowTitle("Glide typing box")
        self.entry = QLineEdit(self)
        self.entry.setPlaceholderText("Type a command, then press Enter (Esc closes)")
        self.entry.returnPressed.connect(self.send)
        self.dress()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.entry)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(380)

    def dress(self):
        theme = themes.current
        self.entry.setStyleSheet(f"QLineEdit {{ background: {theme.surface}; color: {theme.text};"
                                 f" border: 1px solid {theme.accent}; border-radius: 21px; padding: 10px 18px;"
                                 " font: 11pt 'Segoe UI'; }")

    def send(self):
        text = self.entry.text().strip()
        self.entry.clear()
        self.hide()
        if text:
            self.submit(text)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()


def add_themes(menu, orb):
    """A "Theme" submenu with a tick on the one in use."""
    choices = menu.addMenu("Theme")
    for name in themes.THEMES:
        action = choices.addAction(themes.badge(themes.THEMES[name]), name, lambda n=name: orb.set_theme(n))
        action.setCheckable(True)
        action.setChecked(name == themes.current.name)


class Orb(QWidget):
    def __init__(self, worker):
        super().__init__(None, PASSIVE)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Glide")
        self.setFixedSize(WIDTH, HEIGHT)
        self.worker = worker
        self.state, self.talking, self.thinking = "starting", False, False
        self.level = self.shown_level = 0.0
        self.clock, self.energy, self.last_tick = 0.0, 0.0, time.monotonic()      # animation
        self.shades, self.shown_look, self.changed_at = None, "starting", 0.0
        self.press = self.press_window = None
        self.captions = Captions()
        self.settings = QSettings("Glide", "Glide")
        themes.use(self.settings.value("theme", themes.DEFAULT))
        self.typing = Typing(worker.submit)
        worker.bilingual = self.settings.value("malayalam", False, type=bool)
        self.holding = QTimer(self, singleShot=True, interval=350)     # press and hold the orb to talk
        self.holding.timeout.connect(self._hold)
        self.held = False
        self.themed = lambda: None          # lets the tray icon follow the theme
        worker.speak_replies = self.settings.value("speak_replies", True, type=bool)
        worker.wake_on = self.settings.value("wake_on", False, type=bool)
        worker.voice_name = self.settings.value("voice_name", "en_US-lessac-medium")
        worker.rate = self.settings.value("rate", 0.8, type=float)
        worker.mic = self.settings.value("mic", "")
        worker.one_shot = self.settings.value("one_shot", False, type=bool)
        worker.barge_in = self.settings.value("barge_in", True, type=bool)
        worker.save_unclear = self.settings.value("save_unclear", True, type=bool)
        worker.lower_sound = self.settings.value("lower_sound", True, type=bool)
        self.autohide = self.settings.value("autohide", False, type=bool)
        self.used_at = time.monotonic()
        self.windows = {}                    # open panels, kept so Qt does not drop them
        self.timer = QTimer(self, interval=16)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    # --- signals from the worker ---
    def show_status(self, text):
        self.thinking = text == "Thinking..."
        if text == "Ready.":
            self.captions.answer("Click the orb and talk. I keep listening until you say "
                                 "\u201cstop listening\u201d.")
        elif text not in ("Thinking...", "Listening... speak now."):
            self.captions.answer(text)
        self.update()

    def add_line(self, who, text):
        if who == "You":
            self.captions.heard(text)
        else:
            self.thinking = False
            self.captions.answer(text)

    def show_words(self, text):
        if self.state == "listening" and self.talking:      # not after the sentence is already done
            self.captions.so_far(text)

    def set_state(self, name):
        self.state = name
        if name != "working":
            self.thinking = False
        if name != "listening":
            self.level = 0.0
        self.update()

    def set_level(self, value):
        self.level = value

    def set_talking(self, on):
        self.talking = on
        if not on:
            self.level = 0.0
        self.update()

    def look(self):
        name = self.state
        if name == "ready":
            name = "listening" if self.talking else "idle"
        elif name == "listening" and not self.talking:
            name = "idle"
        elif name == "working" and self.thinking:
            name = "thinking"
        return name

    # --- placing ---
    def restore_place(self):
        area = QApplication.primaryScreen().availableGeometry()
        default = QPointF(area.center().x() - WIDTH / 2, area.top() + 8).toPoint()
        point = self.settings.value("position", default)
        if not QApplication.screenAt(point + CENTRE.toPoint()):     # that screen is gone
            point = default
        self.move(point)

    def moveEvent(self, _event):
        self.captions.place(QPointF(self.x() + WIDTH / 2, self.y() + HEIGHT))

    def open_typing(self):
        self.typing.adjustSize()
        area = (QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()).availableGeometry()
        x = min(max(area.left(), self.x() + (WIDTH - self.typing.width()) // 2), area.right() - self.typing.width())
        y = self.y() + HEIGHT + 4
        if y + 60 > area.bottom():
            y = self.y() - 56
        self.typing.move(x, y)
        self.typing.show()
        self.typing.raise_()
        self.typing.activateWindow()
        self.typing.entry.setFocus()

    # --- mouse ---
    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.menu(event.globalPosition().toPoint())
            return
        self.press, self.press_window = event.globalPosition(), self.pos()
        if event.position().y() < PILL.top():
            self.holding.start()

    def _hold(self):
        if self.press is not None and self.press_window == self.pos():
            self.held = True
            self.worker.hold(True)

    def set_bilingual(self, on):
        self.worker.bilingual = on
        self.settings.setValue("malayalam", on)
        self.captions.answer("Malayalam + English is on. What you say may be sent to Google to understand it."
                             if on else "English only. Your speech stays on this computer.")
        self.update()

    def mouseDoubleClickEvent(self, _event):
        pass        # a double-click is one click, not start and then stop

    def mouseMoveEvent(self, event):
        if self.press is None or self.held:
            return
        moved = event.globalPosition() - self.press
        if self.press_window != self.pos() or moved.manhattanLength() > 6:
            self.move(self.press_window + moved.toPoint())

    def mouseReleaseEvent(self, event):
        if self.press is None or event.button() != Qt.LeftButton:
            return
        dragged = self.press_window != self.pos()
        self.press = None
        self.holding.stop()
        if self.held:
            self.held = False
            self.worker.hold(False)
            return
        if dragged:
            self.settings.setValue("position", self.pos())
            return
        point = event.position()
        if STOP_BUTTON.contains(point):
            self.worker.stop()
        elif LANGUAGE_BUTTON.contains(point):
            self.set_bilingual(not self.worker.bilingual)
        elif KEYS_BUTTON.contains(point):
            self.open_typing()
        elif MENU_BUTTON.contains(point):
            self.menu(event.globalPosition().toPoint())
        else:
            self.worker.toggle_talk("the orb")

    def menu(self, at):
        menu = QMenu()
        menu.addAction("End conversation" if self.talking else "Start talking",
                       lambda: self.worker.toggle_talk("the menu"))
        menu.addAction("Type a command\tCtrl+Alt+G", self.open_typing)
        aloud = menu.addAction("Speak replies")
        aloud.setCheckable(True)
        aloud.setChecked(self.worker.speak_replies)
        aloud.toggled.connect(lambda on: self.keep("speak_replies", on))
        wake = menu.addAction('Wake word "Hey Glide"')
        wake.setCheckable(True)
        wake.setChecked(self.worker.wake_on)
        wake.toggled.connect(lambda on: self.keep("wake_on", on))
        speeds = menu.addMenu("Mouse speed")
        for name, seconds in SPEEDS.items():
            action = speeds.addAction(name, lambda s=seconds: self.set_speed(s))
            action.setCheckable(True)
            action.setChecked(abs(self.worker.speed - seconds) < 0.001)
        both = menu.addAction("Understand Malayalam too (uses Google)")
        both.setCheckable(True)
        both.setChecked(self.worker.bilingual)
        both.toggled.connect(self.set_bilingual)
        single = menu.addAction("One command per click")
        single.setCheckable(True)
        single.setChecked(self.worker.one_shot)
        single.toggled.connect(lambda on: self.keep("one_shot", on))
        add_themes(menu, self)
        menu.addSeparator()
        menu.addAction("What can I say?", lambda: self.show_panel("What you can say", skills.HELP))
        menu.addAction("History", lambda: self.show_panel("history", ""))
        waiting = sum(not i["meant"] for i in store.unclear())
        menu.addAction(f"Fix my mistakes ({waiting})", lambda: self.show_panel("review", ""))
        menu.addAction("Settings", lambda: self.show_panel("settings", ""))
        menu.addSeparator()
        menu.addAction("Quit Glide", QApplication.quit)
        menu.exec(at)

    def keep(self, key, value):
        """A setting for the worker, remembered for next time."""
        setattr(self.worker, key, value)
        self.settings.setValue(key, value)

    def set_autohide(self, on):
        self.autohide = on
        self.settings.setValue("autohide", on)
        self.wake_up()

    def wake_up(self):
        self.used_at = time.monotonic()
        self.show()

    def _hide_when_idle(self, name, now):
        if not self.autohide:
            return
        if name not in ("idle", "starting") or self.talking or self.underMouse():
            self.used_at = now
            if not self.isVisible():
                self.show()
        elif now - self.used_at > 8 and self.isVisible():
            self.hide()

    def show_panel(self, title, body):
        if title == "settings":
            box = panels.settings_window(self)
        elif title == "review":
            box = panels.review_window()
        elif title == "history":
            box = panels.history_window()
        else:
            box = panels.text_window(title, body)
        self.windows[title] = box
        box.show()
        box.raise_()
        box.activateWindow()

    def set_theme(self, name):
        themes.use(name)
        self.settings.setValue("theme", name)
        self.themed()
        self.typing.dress()
        self.captions.update()
        self.update()

    def set_speed(self, seconds):
        self.worker.speed = seconds
        if self.worker.desktop:
            self.worker.desktop.speed = seconds

    # --- drawing ---
    def _tick(self):
        """Move the animation on: everything eases towards where it should be, so nothing jumps."""
        now = time.monotonic()
        step, self.last_tick = min(0.1, now - self.last_tick), now
        name = self.look()
        self._hide_when_idle(name, now)

        def ease(value, target, rate):
            return value + (target - value) * (1 - math.exp(-rate * step))
        self.shown_level = ease(self.shown_level, self.level, 22 if self.level > self.shown_level else 7)
        self.energy = ease(self.energy, 1.0 if name in ("working", "thinking", "speaking", "starting") else 0.0, 6)
        self.clock += step * (1 + self.energy * 1.1 + self.shown_level * 0.8)
        target = [QColor(c) for c in themes.current.colours[name]]
        if self.shades is None:
            self.shades = target
        self.shades = [QColor.fromRgbF(*(ease(a, b, 9) for a, b in zip(old.getRgbF()[:3], new.getRgbF()[:3])))
                       for old, new in zip(self.shades, target)]
        if name != self.shown_look:
            self.shown_look, self.changed_at = name, now
        # smooth enough to look alive, gentle on the processor while nothing is happening
        wanted = (22 if self.energy > 0.1 or self.shown_level > 0.05 or now - self.changed_at < 0.6
                  else 33 if self.talking else 50 if now - self.changed_at < 20 else 90)
        if self.timer.interval() != wanted:
            self.timer.setInterval(wanted)
        if self.isVisible():
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        smooth(painter)
        name = self.look()
        label, theme = LABELS[name], themes.current
        voice = self.shown_level
        shades = self.shades or [QColor(c) for c in theme.colours[name]]
        radius = RADIUS + voice * 5 + math.sin(self.clock * 1.4) * 0.6
        themes.draw_orb(painter, CENTRE, radius, shades, self.clock, voice, self.energy)
        themes.draw_icon(painter, CENTRE, 25 + voice * 3)

        panel(painter, PILL, 16)
        painter.setFont(font(10, QFont.Medium))
        painter.setPen(QColor(theme.text))
        painter.drawText(QRectF(PILL.left() + 15, PILL.top(), 100, PILL.height()), Qt.AlignVCenter, label)
        painter.setBrush(QColor(theme.accent) if self.worker.bilingual else faint(theme.text, 28))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(LANGUAGE_BUTTON, 10, 10)
        painter.setFont(font(9, QFont.Medium))
        painter.setPen(QColor("white" if self.worker.bilingual else theme.text))
        painter.drawText(LANGUAGE_BUTTON, Qt.AlignCenter, "\u0d2e" if self.worker.bilingual else "EN")
        self._icons(painter)

    def _icons(self, painter):
        grey = QColor(themes.current.quiet)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(grey, 1.4))
        key = KEYS_BUTTON.center()
        painter.drawRoundedRect(QRectF(key.x() - 9, key.y() - 6, 18, 12), 2, 2)
        painter.drawLine(QPointF(key.x() - 4, key.y() + 2.5), QPointF(key.x() + 4, key.y() + 2.5))
        for dx in (-5, 0, 5):
            painter.drawPoint(QPointF(key.x() + dx, key.y() - 2))
        painter.setPen(Qt.NoPen)
        painter.setBrush(grey)
        for dx in (-6, 0, 6):
            painter.drawEllipse(MENU_BUTTON.center() + QPointF(dx, 0), 1.8, 1.8)
        stop = STOP_BUTTON.center()
        active = self.talking or self.state in ("working", "speaking")
        painter.setBrush(QColor("#e5484d") if active else faint(themes.current.text, 40))
        painter.drawEllipse(stop, 10, 10)
        painter.setBrush(QColor("white" if active else themes.current.quiet))
        painter.drawRoundedRect(QRectF(stop.x() - 3.5, stop.y() - 3.5, 7, 7), 1.5, 1.5)
