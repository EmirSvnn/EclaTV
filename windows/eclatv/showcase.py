"""Accueil des films et des séries : grande image, rangées et genres."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListView, QPushButton, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

from eclatv.i18n import tr
from eclatv import extras
from eclatv.discover import GENRES
from eclatv.home_view import Hero, Shelf, settle, under
from eclatv.scenery import blurred
from eclatv.theme import MINT
from eclatv.vod_view import CARD_H, ROLE, ListModel, PosterDelegate, TopDelegate, clean, round_picture


class GenreDelegate(QStyledItemDelegate):
    """Carte d'un genre, aux couleurs de l'affiche d'un de ses titres."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, option, index):
        return QSize(232, 124)

    def paint(self, p, option, index):
        name, titles = index.data(ROLE)[1:3]
        if len(index.data(ROLE)) > 3:                       # une saga
            name = f"{name}\n" + tr("{0} films").format(len(titles))
        box = option.rect.adjusted(2, 4, -14, -8)
        active = option.state & (QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_Selected)
        poster = next((q for t in titles[:6] if t.poster and (q := self.page.window.posters.get(t.poster))), None)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if poster:
            round_picture(p, box, blurred(poster), 16)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            tint = QLinearGradient(box.topLeft(), box.bottomRight())
            hue = index.row() * 47 % 360
            tint.setColorAt(0, QColor.fromHsv(hue, 150, 170))
            tint.setColorAt(1, QColor.fromHsv((hue + 35) % 360, 170, 90))
            p.setBrush(tint)
            p.drawRoundedRect(box, 16, 16)
        shade = QLinearGradient(box.topLeft(), box.bottomLeft())
        shade.setColorAt(0, QColor(0, 0, 0, 30))
        shade.setColorAt(1, QColor(0, 0, 0, 165))
        p.setPen(QPen(QColor(MINT), 2) if active else Qt.PenStyle.NoPen)
        p.setBrush(shade)
        p.drawRoundedRect(box, 16, 16)
        font = QFont(option.font)
        font.setPixelSize(17)
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        p.drawText(box.adjusted(16, 0, -12, -14),
                   Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, name)
        p.restore()


class GenreGrid(QListView):
    def __init__(self, vod):
        super().__init__(uniformItemSizes=True, mouseTracking=True)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setModel(ListModel(lambda g: g[1], self))
        self.setItemDelegate(GenreDelegate(vod))
        self.setAccessibleName(tr("Genres"))
        for signal in (self.clicked, self.activated):
            signal.connect(lambda i: vod.open_genre(i.data(ROLE)))


def genre_cards(vod) -> list:
    """Sans TMDB, seuls les genres reconnus dans les catégories de l'abonnement sont proposés."""
    rows = vod.rows
    return [(number, name, rows.genres.get(number, [])) for number, name, _ in GENRES[vod.kind]
            if rows.genres.get(number) or vod.window.store.tmdb_key]


def theme_cards(vod) -> list:
    known = {number: titles for number, _, titles in vod.rows.daily}
    return [(f"t:{t['id']}", tr(t["nom"]), known.get(f"t:{t['id']}", [])) for t in extras.themes(vod.kind)] if vod.window.store.tmdb_key else []


def grid_cards(vod) -> list:
    return {vod.THEMES: theme_cards, vod.SAGAS: lambda v: v.rows.sagas or []}.get(vod.view, genre_cards)(vod)


class Showcase(QWidget):
    def __init__(self, vod):
        super().__init__(objectName="sheet")
        self.vod, self.window = vod, vod.window
        self.hero = Hero(self)
        cards, name = PosterDelegate(vod), lambda t: clean(t.name)[0]

        def shelf(title, view):
            return Shelf(title, cards, CARD_H + 66, name, vod.open, lambda: vod.window.pick_category(view), self.hero.point)
        self.resume = Shelf(tr("Reprendre"), cards, CARD_H + 66, name, vod.open, lambda: vod.window.pick_category(vod.RESUME), self.hero.point,
                            vod.window.resume_menu)
        self.you = Shelf(tr("Pour toi"), cards, CARD_H + 66, name, vod.open, None, self.hero.point)
        self.top = Shelf(tr("Top 10 cette semaine"), TopDelegate(vod), CARD_H + 66, name, vod.open, None, self.hero.point)
        self.themes = Shelf(tr("Thèmes"), GenreDelegate(vod), 128, lambda g: g[1], vod.open_genre, lambda: vod.window.pick_category(vod.THEMES))
        self.daily = [Shelf("", cards, CARD_H + 66, name, vod.open, None, self.hero.point) for _ in range(3)]
        self.trending = shelf(tr("En tendance cette semaine"), vod.TRENDS)
        self.best, self.year = shelf(tr("Les mieux notés"), vod.BEST), shelf(tr("Sortis cette année"), vod.YEAR)
        self.genres = Shelf(tr("Genres"), GenreDelegate(vod), 128, lambda g: g[1], vod.open_genre,
                            lambda: vod.window.pick_category(vod.GENRES))
        self.fresh, self.mine = shelf(tr("Récemment ajoutés"), vod.NEW), shelf(tr("Ma liste"), vod.MINE)
        self.offer = QFrame(objectName="row")
        self.words, self.button, self.problem = QLabel(wordWrap=True, textFormat=Qt.TextFormat.PlainText), QPushButton(), ""
        self.button.clicked.connect(lambda: self.window.open_settings(tr("Films et séries")))
        line = QHBoxLayout(self.offer)
        line.setContentsMargins(20, 14, 14, 14)
        line.setSpacing(18)
        line.addWidget(self.words, 1)
        line.addWidget(self.button)
        self.source = QLabel(tr("Classements : TMDB. This product uses the TMDB API but is not endorsed or certified "
                             "by TMDB."), objectName="soft", wordWrap=True)
        self.named = {"Reprendre": [self.resume], "Pour toi": [self.you], "Top 10 cette semaine": [self.top], "En tendance cette semaine": [self.trending],
                      "Les mieux notés": [self.best], "Sortis cette année": [self.year], "Genres": [self.genres], "Thèmes": [self.themes, *self.daily],
                      "Récemment ajoutés": [self.fresh], "Ma liste": [self.mine]}
        self.parts = [p for parts in self.named.values() for p in parts]
        rows = self.column = QVBoxLayout()
        rows.setContentsMargins(36, 0, 20, 30)
        rows.setSpacing(24)
        for part in self.parts:
            rows.addWidget(part)
        rows.addWidget(self.offer)
        rows.addWidget(self.source)
        self.area = under(self, self.hero, rows)
        self.window.signs.ready.connect(self.hero.refresh)
        for pictures in (self.window.posters, self.window.scenes):
            pictures.ready.connect(self._repaint)

    def _repaint(self):
        if self.isVisible():
            self.hero.update()
            for part in self.parts:
                part.strip.viewport().update()

    def tell(self, problem):
        """Dit pourquoi les tendances manquent."""
        self.problem = problem
        self._offer()

    def _offer(self):
        key = self.window.store.tmdb_key
        self.words.setText(self.problem if key else tr("Pour voir ici les tendances de la semaine, il faut une clé "
                           "TMDB. Elle est gratuite et se met une seule fois."))
        self.button.setText(tr("Ouvrir les réglages") if key else tr("Ajouter ma clé"))
        self.offer.setVisible(bool(self.vod.titles) and (not key or bool(self.problem)))

    def refresh(self):
        vod, rows = self.vod, self.vod.rows
        film = vod.kind == "film"
        settle(self.column, self.named, self.window, vod.kind)
        keep = vod.unseen
        self.you.fill([t for t in keep(self.window.picks().get(vod.kind, [])) if self.window.allowed(t.kind, t.group)])
        self.window.ask_picks(vod.kind)
        resumed = vod.resumed()[:20]
        self.year.heading.setText(tr("Sortis cette année") if film else tr("Nouvelles cette année"))
        self.resume.fill(resumed)
        self.top.fill(rows.trending[:10])
        self.trending.fill(keep(rows.trending[10:])[:40])
        self.themes.fill(theme_cards(vod))
        for place, part in enumerate(self.daily):
            known = rows.daily[place] if place < len(rows.daily) else None
            if known:
                part.heading.setText(tr(known[1]))
                part.strip.setAccessibleName(tr(known[1]))
            part.fill(keep(known[2]) if known else [])
        self.best.fill(keep(rows.best)[:40])
        self.year.fill(keep(rows.year)[:40])
        self.fresh.fill(keep(rows.fresh)[:40])
        self.genres.fill(genre_cards(vod))
        known = self.window.known_titles()
        self.mine.fill([t for k in self.window.store.my_list if (t := known.get(k)) and t.kind == vod.kind and self.window.allowed(t.kind, t.group)])
        self._offer()
        self.source.setVisible(rows.online)
        pool = keep(rows.trending) or sorted(keep(rows.year)[:20], key=lambda t: -t.rating) or keep(rows.best)
        items = [t for t in pool if t.poster][:6]
        self.hero.show_items(items, [])
        self.window.ask_heroes(items, self.hero)
