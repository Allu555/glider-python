"""Every theme in every state, on a light and a dark background, with the pointer. Pictures only, nothing on screen."""
import sys
import time

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

sys.path.insert(0, ".")
from glide import themes                              # noqa: E402
from glide.ui import HEIGHT, WIDTH, Orb, Pointer      # noqa: E402

app = QApplication(sys.argv)
SCALE = 1.5


class Worker:
    speed, speak_replies, desktop = 0.25, True, None

    def submit(self, text):
        pass


orb, pointer = Orb(Worker()), Pointer()
orb.timer.stop()
sheet = QImage(int((WIDTH * 4 + 740) * SCALE), int(HEIGHT * len(themes.THEMES) * SCALE), QImage.Format_ARGB32)
sheet.setDevicePixelRatio(SCALE)
painter = QPainter(sheet)


def put(widget, x, y):
    picture = QImage(widget.size() * SCALE, QImage.Format_ARGB32_Premultiplied)
    picture.setDevicePixelRatio(SCALE)
    picture.fill(0)
    widget.render(picture, QPoint(0, 0), renderFlags=QWidget.RenderFlag(0))
    painter.drawImage(x, y, picture)


for row, name in enumerate(themes.THEMES):
    themes.use(name)
    top = row * HEIGHT
    painter.fillRect(0, top, WIDTH * 2, HEIGHT, QColor("#f4f5f7"))
    painter.fillRect(WIDTH * 2, top, WIDTH * 2, HEIGHT, QColor("#22252b"))
    painter.fillRect(WIDTH * 4, top, 740, HEIGHT, QColor("#dfe6ee"))
    for column, (state, talking, level) in enumerate([("ready", False, 0), ("listening", True, 0.7), ("working", True, 0), ("speaking", True, 0)]):
        orb.state, orb.talking, orb.shown_level, orb.shades = state, talking, level, None
        orb.energy, orb.clock, orb.worker.bilingual = float(column > 1), column * 2.3, column == 3
        put(orb, column * WIDTH, top)
    pointer.label, pointer.clicked_at = "Clicking Subscribe", time.monotonic() - 0.12
    put(pointer, WIDTH * 4, top)
    orb.captions.you, orb.captions.reply = "open YouTube", "Opening YouTube."
    orb.captions.resize(352, 72)
    put(orb.captions, WIDTH * 4 + 370, top + 40)
painter.end()
sheet.save("spike/results/themes.png")
began = time.perf_counter()
for n in range(100):
    themes.glass(round(106 * 1.25), 36 * 1.25, themes.current.colours["idle"], n / 10, 0.4, 0.5)
print("one picture of the glass takes", round((time.perf_counter() - began) * 10, 2), "ms")
