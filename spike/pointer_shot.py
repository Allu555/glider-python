"""Draw the pointer and orb without capturing the screen."""
import sys
import time

from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

sys.path.insert(0, ".")
from glide.ui import Orb, Pointer      # noqa: E402

app = QApplication(sys.argv)


class Worker:
    speed, speak_replies, desktop = 0.25, True, None

    def submit(self, text):
        pass


orb, pointer = Orb(Worker()), Pointer()
orb.state, orb.talking = "listening", True
pointer.label, pointer.clicked_at = "Clicking Subscribe", time.monotonic() - 0.2
sheet = QPixmap(560, 150)
sheet.fill(QColor("#e9ebef"))
painter = QPainter(sheet)
painter.drawPixmap(0, 0, orb.grab())
painter.drawPixmap(260, 10, pointer.grab())
painter.end()
sheet.save("spike/results/pointer.png")
