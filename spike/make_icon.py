"""Make glide.ico, the desktop icon, from the first theme."""
import io
import sys

from PIL import Image
from PySide6.QtCore import QBuffer, QPointF
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication

sys.path.insert(0, ".")
from glide import themes      # noqa: E402

app = QApplication(sys.argv)
theme = themes.THEMES[themes.DEFAULT]
picture = themes.glass(512, 238, theme.colours["listening"], 0.4)
painter = QPainter(picture)
painter.setRenderHint(QPainter.Antialiasing)
themes.draw_pointer(painter, QPointF(178, 174), 176, theme.ink)
painter.end()
buffer = QBuffer()
buffer.open(QBuffer.ReadWrite)
picture.save(buffer, "PNG")
image = Image.open(io.BytesIO(bytes(buffer.data())))
image.save("glide.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
image.save("spike/results/icon.png")
