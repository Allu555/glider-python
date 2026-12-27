"""The icon by the clock: what Glide is doing now, and a right-click menu to stop or close it."""
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import skills, themes

STATES = {"starting": "Loading", "ready": "Waiting for you", "listening": "Listening", "working": "Working",
          "speaking": "Speaking"}


def short(text, size=60):
    return text if len(text) <= size else text[:size - 1] + "\u2026"


class Tray(QSystemTrayIcon):
    def __init__(self, worker, orb):
        super().__init__(themes.badge(themes.current))
        self.worker, self.orb = worker, orb
        self.state, self.task, self.command = "starting", "", ""
        menu = QMenu()
        self.doing, self.heard = menu.addAction(""), menu.addAction("")
        self.doing.setEnabled(False)            # these two lines are only for reading
        self.heard.setEnabled(False)
        menu.addSeparator()
        self.stopping = menu.addAction("Stop what it is doing\tEsc Esc", worker.stop)
        self.talking = menu.addAction("", lambda: worker.toggle_talk("the tray"))
        self.showing = menu.addAction("", self.show_or_hide)
        self.themes = menu.addMenu("Theme")
        for name in themes.THEMES:
            action = self.themes.addAction(themes.badge(themes.THEMES[name]), name, lambda n=name: orb.set_theme(n))
            action.setCheckable(True)
        menu.addSeparator()
        if hasattr(orb, "show_panel"):
            menu.addAction("What can I say?", lambda: orb.show_panel("What you can say", skills.HELP))
            menu.addAction("History", lambda: orb.show_panel("history", ""))
            menu.addAction("Settings", lambda: orb.show_panel("settings", ""))
            menu.addSeparator()
        menu.addAction("Close Glide", QApplication.quit)
        menu.aboutToShow.connect(self.refresh)
        self.menu = menu                        # Qt does not keep it alive by itself
        self.setContextMenu(menu)
        self.activated.connect(self._clicked)
        self.refresh()

    # --- what Glide reports ---
    def set_state(self, name):
        self.state = name
        if name in ("ready", "listening"):
            self.task = ""                      # the last task is over
        self.refresh()

    def set_task(self, label):
        self.task = label
        self.refresh()

    def add_line(self, who, text):
        if who == "You":
            self.command = text
            self.refresh()

    # --- the menu ---
    def now(self):
        return self.task or STATES.get(self.state, self.state)

    def refresh(self):
        self.doing.setText(short(f"Now: {self.now()}"))
        self.heard.setText(short(f"You said: {self.command}" if self.command else "You said: nothing yet"))
        self.talking.setText("End conversation" if self.worker.conversation.is_set() else "Start talking")
        self.showing.setText("Hide the orb" if self.orb.isVisible() else "Show the orb")
        self.setToolTip(short(f"Glide: {self.now()}", 120))
        for action in self.themes.actions():
            action.setChecked(action.text() == themes.current.name)

    def new_theme(self):
        self.setIcon(themes.badge(themes.current))
        self.refresh()

    def show_or_hide(self):
        self.orb.setVisible(not self.orb.isVisible())
        self.refresh()

    def _clicked(self, reason):
        if reason == QSystemTrayIcon.Trigger:   # a left click: bring the orb back
            getattr(self.orb, "wake_up", self.orb.show)()
            self.orb.raise_()
            self.refresh()
