import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, Qt                  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter      # noqa: E402
from PySide6.QtWidgets import QApplication              # noqa: E402

from glide import themes                                # noqa: E402

app = QApplication.instance() or QApplication([])


def light(colour):
    parts = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in QColor(colour).getRgbF()[:3]]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class EveryTheme(unittest.TestCase):
    def tearDown(self):
        themes.use(themes.DEFAULT)

    def test_draws_orb_and_arrow_without_touching_the_border(self):
        for name in themes.THEMES:
            themes.use(name)
            for state, colours in themes.current.colours.items():
                image = QImage(150, 150, QImage.Format_ARGB32)
                image.fill(Qt.transparent)
                painter = QPainter(image)
                themes.draw_orb(painter, QPointF(75, 75), 41, colours, 1.0, 1.0, 1.0)      # as loud as it gets
                themes.draw_icon(painter, QPointF(75, 75), 28)
                painter.end()
                self.assertEqual(image.pixelColor(75, 75).alpha(), 255, (name, state))
                edge = [image.pixelColor(x, y).alpha() for x in range(150) for y in (22, 127)]
                self.assertLess(max(edge), 12, (name, state))

    def test_words_are_readable(self):
        for theme in themes.THEMES.values():
            self.assertGreater(contrast(theme.surface, theme.text), 7, theme.name)
            self.assertGreater(contrast(theme.surface, theme.quiet), 4.5, theme.name)

    def test_unknown_saved_name_gives_the_first(self):
        for old in ("Galaxy", "Glide", "Deleted theme"):
            self.assertEqual(themes.use(old).name, themes.DEFAULT)
