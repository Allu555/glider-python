"""The looks you can choose between. One material for all: soft glass lit from inside, with a bright rim.

The glass is worked out pixel by pixel (with numpy), so its light is really soft; Qt draws the rest."""
import math
from collections import namedtuple

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

# colours: (rim, body, depth) of the glass for each thing Glide can be doing.
# ink: the arrow, top and bottom. surface, text, quiet: the bar and the captions.
Theme = namedtuple("Theme", "name accent ink surface text quiet colours")


def _colours(idle, listening, working, speaking):
    return {"starting": idle, "idle": idle, "listening": listening, "working": working, "thinking": working, "speaking": speaking}


DARK = ("#f0131417", "#f5f6f8", "#9a9ea8")
LIGHT = ("#f5fbfbfd", "#15171c", "#6c727e")
THEMES = {theme.name: theme for theme in (
    Theme("Sky", "#1f7bff", ("#0b5f78", "#1a0fae"), *DARK, _colours(
        ("#f3fcff", "#6fd8ff", "#2f7dff"), ("#ffffff", "#4fd4ff", "#0f5fff"),
        ("#f4f6ff", "#86b6ff", "#3a49f2"), ("#f2fffd", "#62e2ea", "#1482f0"))),
    Theme("Midnight", "#5b9dff", ("#ffffff", "#a9c8ff"), *DARK, _colours(
        ("#8fbcff", "#1c3a6e", "#070d20"), ("#b5d5ff", "#1f58b4", "#07122e"),
        ("#b3b1ff", "#39358f", "#0c0a28"), ("#a2e4ff", "#1a5f86", "#061724"))),
    Theme("Graphite", "#8a909c", ("#ffffff", "#c9ced8"), *DARK, _colours(
        ("#dfe2e8", "#6d727d", "#1f2126"), ("#ffffff", "#8b919d", "#26292f"),
        ("#e6e6ec", "#74757f", "#1c1c21"), ("#f1f4f6", "#828b92", "#23282c"))),
    Theme("Copper", "#c9743f", ("#ffffff", "#ffd9bd"), *DARK, _colours(
        ("#ffd2b0", "#8c4a2a", "#20100a"), ("#ffe6d2", "#b8622f", "#2b140a"),
        ("#f3d0c4", "#7d4038", "#1f0e0d"), ("#ffe2b8", "#a3702f", "#271a08"))),
    Theme("Pearl", "#2b2f38", ("#3a404c", "#0f1116"), *LIGHT, _colours(
        ("#ffffff", "#eaeef4", "#b3bfd0"), ("#ffffff", "#e3ecf7", "#93add0"),
        ("#ffffff", "#e8e6f4", "#a9a6cc"), ("#ffffff", "#e2f1f0", "#98bfc4"))),
)}
DEFAULT = "Sky"
current = THEMES[DEFAULT]
LOBES = 6
STEPS, FINE = 2048, 16       # directions round the shape, and steps in one pixel: finer than the eye
_grids = {}


def use(name):
    """Switch theme; an unknown name (an old setting) gives the first one."""
    global current
    current = THEMES.get(name, THEMES[DEFAULT])
    return current


def _rgb(colour):
    return np.array(QColor(colour).getRgbF()[:3], np.float32)


def _grid(pixels):
    """How far each pixel is from the middle, and in which of STEPS directions: worked out once for each size."""
    if pixels not in _grids:
        _grids.clear()
        line = np.arange(pixels, dtype=np.float32) - (pixels - 1) / 2
        x, y = np.meshgrid(line, line)
        way = (np.arctan2(y, x) * STEPS / math.tau).astype(np.int32) % STEPS
        _grids[pixels] = line, x, y, np.hypot(x, y), way, 1 - _smooth(pixels * 0.42, pixels * 0.5, np.hypot(x, y))
    return _grids[pixels]


def _smooth(low, high, value):
    value = np.clip((value - low) / (high - low), 0, 1)
    return value * value * (3 - 2 * value)


def glass(pixels, radius, colours, t, voice=0.0, energy=0.0):
    """The glass shape as a picture, `pixels` across. `radius` is in pixels too.

    Everything that depends only on the distance from the rim is worked out along one line and then looked up."""
    line, x, y, far, way, fade = _grid(pixels)
    rim, body, depth = (_rgb(c) for c in colours)

    # Round lobes that meet in soft folds, turning slowly; your voice makes them a little deeper.
    angle = np.arange(STEPS, dtype=np.float32) * (math.tau / STEPS)
    fold = np.sqrt(np.cos(LOBES * (angle - t * 0.16) / 2) ** 2 + 0.035)
    wave = np.sin(2 * angle + t * 1.8) * (0.006 + 0.012 * energy) + np.sin(3 * angle - t * 1.5) * (0.004 + 0.012 * voice)
    edge = (radius * (0.85 + (0.13 + 0.03 * voice) * fold + wave)).astype(np.float32)[way]
    inside = edge - far                                     # pixels from the rim, inwards

    # Along the line from far outside to the middle: the lit rim, a fine edge that shows on white, and the glow outside.
    reach = pixels
    d = np.arange(-reach * FINE, reach * FINE + 1, dtype=np.float32) / FINE
    size = np.clip(d, 0, None) / radius
    light = np.clip((0.96 * np.exp(-size / 0.085) + 0.22 * np.exp(-size / 0.26)) * (1 + 0.2 * voice), 0, 1)
    edge_line = 0.34 * np.exp(-(((d - pixels * 0.004) / (pixels * 0.0065)) ** 2))
    cover = np.clip(d + 0.5, 0, 1)
    halo = (0.06 + 0.34 * voice + 0.14 * energy) * np.exp(-np.clip(-d, 0, None) / (radius * 0.16)) * (1 - cover)
    shadow = 0.20 * np.exp(-np.clip(-d, 0, None) / (radius * 0.10))
    glow = body * 0.5 + depth * 0.5
    keep = ((1 - light) * (1 - edge_line) * cover).astype(np.float32)
    add = (((rim * light[:, None]) * (1 - edge_line[:, None]) + depth * edge_line[:, None]) * cover[:, None]).astype(np.float32)
    at = ((inside + reach) * FINE).astype(np.int32).clip(0, len(d) - 1)
    below = ((edge - np.hypot(x, y - radius * 0.08) + reach) * FINE).astype(np.int32).clip(0, len(d) - 1)

    # The body: deep colour gathers low in the middle and drifts; light comes in from above.
    dx, dy = math.sin(t * 0.7) * 0.12, 0.24 + math.cos(t * 0.9) * 0.07
    u = line / radius

    def pool(cx, cy, spread):
        return np.outer(np.exp(-((u - cy) ** 2) / spread), np.exp(-((u - cx) ** 2) / spread))
    mix = np.clip(pool(dx, dy, 0.16) * (0.95 + 0.15 * energy), 0, 1)
    lift = pool(-dx * 1.6, -0.42, 0.22) * 0.30
    high = body * 0.4 + rim * 0.6
    solid, out_glow = cover.astype(np.float32)[at], halo.astype(np.float32)[at] * fade
    alpha = np.clip(solid + out_glow + shadow.astype(np.float32)[below] * (1 - solid) * fade, 0, 1)
    kept = keep[at]
    out = np.empty((pixels, pixels, 4), np.uint8)
    for channel in range(3):                                # premultiplied, blue first: as Qt wants it
        c = 2 - channel
        colour = body[c] + (depth[c] - body[c]) * mix
        colour += (high[c] - colour) * lift
        out[..., channel] = np.clip(colour * kept + add[:, c][at] + glow[c] * out_glow, 0, alpha) * 255
    out[..., 3] = alpha * 255
    return QImage(out.data, pixels, pixels, pixels * 4, QImage.Format_ARGB32_Premultiplied).copy()


def draw_orb(painter, centre, radius, colours, t, voice, energy):
    """The glass, around `centre`. As sharp as the screen allows."""
    scale = painter.device().devicePixelRatioF()
    half = 53
    picture = glass(round(half * 2 * scale), radius * scale, colours, t, voice, energy)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawImage(QRectF(centre.x() - half, centre.y() - half, half * 2, half * 2), picture)


def _arrow(tip, size):
    path = QPainterPath(tip)
    for x, y in ((0.98, 0.40), (0.52, 0.56), (0.36, 1.0)):
        path.lineTo(tip + QPointF(x * size, y * size))
    path.closeSubpath()
    return path


def draw_pointer(painter, tip, size, ink, outline=None):
    """Glide's rounded arrow with its point at `tip`; `ink` is its colour at the top and at the bottom."""
    shade = QLinearGradient(tip, tip + QPointF(size * 0.45, size))
    shade.setColorAt(0.1, QColor(ink[0]))
    shade.setColorAt(0.9, QColor(ink[1]))
    path = _arrow(tip, size)
    layers = [(shade, size * 0.22)]
    if outline:
        layers.insert(0, (QColor(outline), size * 0.22 + 3.2))
    for paint, width in layers:                             # wide round joins make the corners soft
        painter.setPen(QPen(paint, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(paint)
        painter.drawPath(path)


def draw_icon(painter, centre, size):
    """The arrow in the middle of the glass."""
    draw_pointer(painter, centre - QPointF(size * 0.44, size * 0.46), size, current.ink)


def badge(theme):
    """A small picture of the theme, for menus and the tray."""
    picture = QPixmap(64, 64)
    picture.fill(Qt.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.drawImage(0, 0, glass(64, 30, theme.colours["listening"], 0.4))
    draw_pointer(painter, QPointF(21, 20), 25, theme.ink)
    painter.end()
    return QIcon(picture)
