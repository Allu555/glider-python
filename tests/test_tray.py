import os
import threading
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QWidget   # noqa: E402

from glide.tray import Tray                           # noqa: E402

app = QApplication.instance() or QApplication([])


class Worker:
    def __init__(self):
        self.conversation, self.stops = threading.Event(), 0

    def stop(self):
        self.stops += 1

    def toggle_talk(self, source):
        self.conversation.set()


class Menu(unittest.TestCase):
    def setUp(self):
        self.worker, self.orb = Worker(), QWidget()
        self.tray = Tray(self.worker, self.orb)

    def test_shows_what_it_is_doing_until_it_is_done(self):
        self.tray.add_line("You", "open youtube")
        self.tray.set_state("working")
        self.tray.set_task("Opening youtube")
        self.assertEqual(self.tray.doing.text(), "Now: Opening youtube")
        self.assertEqual(self.tray.heard.text(), "You said: open youtube")
        self.tray.set_state("ready")
        self.assertEqual(self.tray.doing.text(), "Now: Waiting for you")

    def test_stop_and_hide(self):
        self.tray.stopping.trigger()
        self.assertEqual(self.worker.stops, 1)
        self.orb.show()
        self.tray.showing.trigger()
        self.assertFalse(self.orb.isVisible())
        self.assertEqual(self.tray.showing.text(), "Show the orb")

    def test_long_commands_are_shortened(self):
        self.tray.add_line("You", "word " * 50)
        self.assertLessEqual(len(self.tray.heard.text()), 60)
