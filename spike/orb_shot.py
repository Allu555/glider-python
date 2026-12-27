"""Draw the orb in each state on a light and a dark background, without capturing the screen."""
import sys

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

sys.path.insert(0, ".")
from glide.ui import HEIGHT, WIDTH, Orb      # noqa: E402

app = QApplication(sys.argv)


class Worker:
    speed, speak_replies, desktop = 0.25, True, None

    def submit(self, text):
        pass


orb = Orb(Worker())
states = [("idle", "ready", False, 0.0), ("listening", "listening", True, 0.5),
          ("thinking", "working", True, 0.0), ("speaking", "speaking", True, 0.0)]
sheet = QImage(WIDTH * 4, HEIGHT * 2 + 110, QImage.Format_ARGB32)
sheet.fill(QColor("#1b1d22"))
painter = QPainter(sheet)
painter.fillRect(0, 0, WIDTH * 4, HEIGHT, QColor("#f4f5f7"))
for column, (_, state, talking, level) in enumerate(states):
    orb.talking, orb.state, orb.level, orb.shown_level = talking, state, level, level
    orb.thinking = column == 2
    picture = orb.grab()
    for row in range(2):
        painter.drawPixmap(column * WIDTH, row * HEIGHT, picture)
orb.captions.heard("open YouTube")
orb.captions.answer("Opening youtube.")
painter.drawPixmap(WIDTH * 2 - 176, HEIGHT * 2 + 8, orb.captions.grab())
painter.end()
sheet.save("spike/results/orb.png")
