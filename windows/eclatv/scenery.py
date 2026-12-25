"""Fonds : le dégradé de la fenêtre et les ambiances tirées des affiches."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from eclatv import theme
from eclatv.theme import DEEP, GLOW, INK

_blurs: dict[int, QPixmap] = {}


def _tint(color: str, alpha: int) -> QColor:
    result = QColor(color)
    result.setAlpha(alpha)
    return result


class Backdrop(QWidget):
    """Ciel de nuit et lueur à l'horizon, dessinés une fois par taille de fenêtre."""

    def __init__(self):
        super().__init__()
        self.cache = QPixmap()

    def paintEvent(self, event):
        if self.cache.size() != self.size():
            self.cache = QPixmap(self.size())
            p = QPainter(self.cache)
            sky = QLinearGradient(0, 0, 0, self.height())
            sky.setColorAt(0, QColor(INK))
            sky.setColorAt(1, QColor(INK if theme.SOLID else DEEP))
            p.fillRect(self.rect(), sky)
            light = QRadialGradient(QPointF(self.width() * .78, self.height() * 1.12), self.width() * .7)
            light.setColorAt(0, _tint(GLOW, 95))
            light.setColorAt(.5, _tint(GLOW, 28))
            light.setColorAt(1, _tint(GLOW, 0))
            if not theme.SOLID:
                p.fillRect(self.rect(), light)
            p.end()
        QPainter(self).drawPixmap(event.rect(), self.cache, event.rect())


def blurred(picture: QPixmap) -> QPixmap:
    """Flou très large, obtenu en réduisant puis en agrandissant par étapes."""
    key = picture.cacheKey()
    if key not in _blurs:
        smooth = Qt.TransformationMode.SmoothTransformation
        ignore = Qt.AspectRatioMode.IgnoreAspectRatio
        image = picture.toImage().scaled(9, 6, ignore, smooth)
        for width, height in ((36, 24), (144, 96), (480, 320)):
            image = image.scaled(width, height, ignore, smooth)
        if len(_blurs) > 40:
            _blurs.pop(next(iter(_blurs)))
        _blurs[key] = QPixmap.fromImage(image)
    return _blurs[key]


def paint_scene(p: QPainter, box: QRect, scene: QPixmap | None, poster: QPixmap | None) -> None:
    """Image large si on l'a, sinon les couleurs de l'affiche ; fondue vers la gauche et vers le bas."""
    if theme.SOLID:
        return
    source = scene or (blurred(poster) if poster else None)
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    layer = QPixmap(box.size())
    layer.fill(Qt.GlobalColor.transparent)
    q = QPainter(layer)
    q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    area = QRectF(0, 0, box.width(), box.height())
    if source:
        target = QRectF(box.width() * .28, 0, box.width() * .72, box.height()) if scene else area
        scale = max(target.width() / source.width(), target.height() / source.height())
        w, h = target.width() / scale, target.height() / scale
        q.setOpacity(1 if scene else .62)
        q.drawPixmap(target, source, QRectF((source.width() - w) / 2, (source.height() - h) * .25, w, h))
        q.setOpacity(1)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        down = QLinearGradient(0, 0, 0, box.height())
        down.setColorAt(0, QColor(0, 0, 0, 255))
        down.setColorAt(.45, QColor(0, 0, 0, 215))
        down.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(area, down)
        if scene:
            across = QLinearGradient(target.left(), 0, box.width() * .75, 0)
            across.setColorAt(0, QColor(0, 0, 0, 0))
            across.setColorAt(1, QColor(0, 0, 0, 255))
            q.fillRect(area, across)
    q.end()
    p.drawPixmap(box.topLeft(), layer)
    if source:       # assombrit sous le texte, pour qu'il reste lisible
        shade = QLinearGradient(box.left(), 0, box.left() + box.width() * .8, 0)
        shade.setColorAt(0, _tint(INK, 175))
        shade.setColorAt(1, _tint(INK, 30))
        fade = QPixmap(box.size())
        fade.fill(Qt.GlobalColor.transparent)
        f = QPainter(fade)
        f.fillRect(area, QBrush(shade))
        f.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        end = QLinearGradient(0, box.height() * .5, 0, box.height())
        end.setColorAt(0, QColor(0, 0, 0, 255))
        end.setColorAt(1, QColor(0, 0, 0, 0))
        f.fillRect(area, end)
        f.end()
        p.drawPixmap(box.topLeft(), fade)
    p.restore()
