"""Page d'accueil : à la une, reprises, chaînes en ce moment, nouveautés."""
from __future__ import annotations

import time

from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListView, QPushButton, QScrollArea,
                               QStyle, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from eclatv.i18n import comma, tr
from eclatv import APP_NAME
from eclatv.catalog import clean
from eclatv.scenery import paint_scene
from eclatv.theme import CORAL, LINE, MINT, RAISED, SOFT, TEXT, icon
from eclatv.vod_view import CARD_H, ROLE, ListModel, PosterDelegate, length, round_picture

PLAIN = Qt.TextFormat.PlainText


class LiveDelegate(QStyledItemDelegate):
    """Carte d'une chaîne : logo, émission en cours, avancement."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, option, index):
        return QSize(258, 150)

    def paint(self, p, option, index):
        channel, window = index.data(ROLE), self.page.window
        box = option.rect.adjusted(2, 4, -14, -6)
        hover = option.state & (QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_Selected)
        programme = window.now_on(channel)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(MINT), 2) if hover else Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 22 if hover else 13))
        p.drawRoundedRect(box, 16, 16)
        logo = window.logos.get(channel.logo) if channel.logo and window.store.settings["logos"] else None
        spot = QRect(box.left() + 14, box.top() + 14, 46, 46)
        if logo:
            size = logo.deviceIndependentSize().toSize()
            p.drawPixmap(spot.left() + (46 - size.width()) // 2, spot.top() + (46 - size.height()) // 2, logo)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(RAISED))
            p.drawRoundedRect(spot, 13, 13)
            p.setPen(QColor(TEXT))
            p.drawText(spot, Qt.AlignmentFlag.AlignCenter,
                       next((c for c in channel.name if c.isalnum()), "?").upper())
        font = QFont(option.font)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        width = box.width() - 28
        p.setPen(QColor(SOFT))
        p.drawText(QRect(spot.right() + 12, spot.top(), width - 58, 46), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(channel.name, Qt.TextElideMode.ElideRight, width - 58))
        p.setPen(QColor(TEXT))
        p.drawText(QRect(box.left() + 14, box.top() + 74, width, 22), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(programme.title if programme else tr("En direct"),
                                              Qt.TextElideMode.ElideRight, width))
        line = QRect(box.left() + 14, box.bottom() - 18, width, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(LINE))
        p.drawRoundedRect(line, 2, 2)
        if programme:
            done = (time.time() - programme.start) / (programme.stop - programme.start)
            line.setWidth(max(4, int(width * min(1, max(0, done)))))
            p.setBrush(QColor(CORAL))
            p.drawRoundedRect(line, 2, 2)
        p.restore()


class Strip(QListView):
    """Rangée horizontale. La molette verticale fait défiler la page, pas la rangée."""

    def __init__(self, delegate, height, model):
        super().__init__(mouseTracking=True, uniformItemSizes=True)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(False)
        self.setHorizontalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        for policy in (self.setHorizontalScrollBarPolicy, self.setVerticalScrollBarPolicy):
            policy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setModel(model)
        self.setItemDelegate(delegate)
        self.setFixedHeight(height)

    def wheelEvent(self, event):
        if event.angleDelta().x() or event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - (event.angleDelta().x() or event.angleDelta().y()))
        else:
            event.ignore()


class Shelf(QWidget):
    def __init__(self, title, delegate, height, label, action, more=None):
        super().__init__()
        self.model = ListModel(label, self)
        self.strip = Strip(delegate, height, self.model)
        self.strip.setAccessibleName(title)
        self.strip.clicked.connect(lambda i: action(i.data(ROLE)))
        self.strip.activated.connect(lambda i: action(i.data(ROLE)))
        top = QHBoxLayout()
        top.setSpacing(2)
        self.heading = QLabel(title, objectName="heading")
        top.addWidget(self.heading, 1)
        if more:
            every = QPushButton(tr("Tout voir"))
            every.setAccessibleName(tr("Tout voir : {0}").format(title))
            every.clicked.connect(lambda: more())
            top.addWidget(every)
        for name, way, tip in (("left", -1, tr("Reculer la rangée")), ("right", 1, tr("Avancer la rangée"))):
            button = QToolButton(objectName="flat", icon=icon(name, SOFT), toolTip=tip)
            button.setAccessibleName(tip)
            button.clicked.connect(lambda _=False, w=way: self._slide(w))
            top.addWidget(button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addLayout(top)
        layout.addWidget(self.strip)

    def _slide(self, way):
        bar = self.strip.horizontalScrollBar()
        bar.setValue(bar.value() + way * int(self.strip.width() * .8))

    def fill(self, rows):
        if rows != self.model.rows:
            self.model.show(rows)
        self.setVisible(bool(rows))


class Hero(QWidget):
    """Grand bandeau « à la une »."""

    def __init__(self, page):
        super().__init__()
        self.page, self.items, self.place, self.infos = page, [], 0, {}
        self.setFixedHeight(420)
        self.label = QLabel(objectName="soft")
        self.name = QLabel(objectName="huge", wordWrap=True, textFormat=PLAIN)
        self.facts = QLabel(textFormat=PLAIN)
        self.plot = QLabel(wordWrap=True, textFormat=PLAIN)
        self.plot.setMaximumHeight(66)
        self.play = QPushButton(objectName="main")
        self.play.clicked.connect(self._play)
        self.more = QPushButton(tr("Voir la fiche"))
        self.more.clicked.connect(lambda: self.page.window.open_title(self.current))
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addWidget(self.play)
        buttons.addWidget(self.more)
        buttons.addStretch()
        self.dots = QHBoxLayout()
        self.dots.setSpacing(8)
        text = QVBoxLayout()
        text.setSpacing(12)
        text.addStretch()
        for widget in (self.label, self.name, self.facts, self.plot):
            text.addWidget(widget)
        text.addSpacing(4)
        text.addLayout(buttons)
        text.addSpacing(10)
        text.addLayout(self.dots)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(36, 24, 36, 26)
        layout.addLayout(text, 11)
        layout.addStretch(9)
        self.timer = QTimer(self, interval=12_000)
        self.timer.timeout.connect(self._turn)

    @property
    def current(self):
        return self.items[self.place] if self.items else None

    def show_items(self, items, resumed):
        self.resumed = resumed
        if items != self.items:
            self.items, self.place = items, 0
            while self.dots.count():
                gone = self.dots.takeAt(0)
                if gone.widget():
                    gone.widget().deleteLater()
            for i, title in enumerate(items if len(items) > 1 else []):
                dot = QToolButton(checkable=True, toolTip=clean(title.name)[0])
                dot.setAccessibleName(clean(title.name)[0])
                dot.setStyleSheet(f"QToolButton {{ background: rgba(255,255,255,60); border-radius: 3px; padding: 0;"
                                  f" min-width: 26px; max-width: 26px; min-height: 6px; max-height: 6px; }}"
                                  f"QToolButton:checked {{ background: {MINT}; }}")
                dot.clicked.connect(lambda _=False, n=i: self.go(n))
                self.dots.addWidget(dot)
            self.dots.addStretch()
        self.refresh()

    def go(self, place):
        self.place = place
        self.timer.start()
        self.refresh()

    def _turn(self):
        if self.isVisible() and len(self.items) > 1 and not self.underMouse() \
                and not self.page.window.store.settings["calm"]:
            self.go((self.place + 1) % len(self.items))

    def refresh(self):
        window, title = self.page.window, self.current
        for i in range(self.dots.count()):
            if dot := self.dots.itemAt(i).widget():
                dot.setChecked(i == self.place)
        self.more.setVisible(bool(title))
        self.plot.show()
        if not title:
            ready = bool(window.loaded_source)
            self.label.setText("")
            self.name.setText(tr("Bienvenue dans {0}").format(APP_NAME))
            self.facts.setText(tr("Tes chaînes, tes films et tes séries au même endroit."))
            self.plot.setText(window.vod_message() if ready else
                              tr("Ajoute ta liste M3U ou tes codes Xtream pour commencer."))
            self.play.setText(tr("Regarder la TV") if ready else tr("Ajouter une source"))
            self.update()
            return
        info = self.infos.get(window.vod.key(title))
        self.label.setText(tr("Reprendre") if title in self.resumed else
                           tr("Film à la une") if title.kind == "film" else tr("Série à la une"))
        self.name.setText(info.title if info and info.title else clean(title.name)[0])
        facts = [str((info and info.year) or title.year or "")]
        if info and info.minutes:
            facts.append(length(info.minutes * 60))
        facts.append((info and info.genres) or title.group)
        if info and info.imdb_note:
            facts.append(f"IMDb {info.imdb_note.replace('.', comma())}")
        elif info and info.tmdb_note:
            facts.append(f"TMDB {info.tmdb_note:.1f}".replace(".", comma()))
        elif title.rating:
            facts.append(tr("Note {0:.1f}").format(title.rating).replace(".", comma()))
        self.facts.setText("   ·   ".join(f for f in facts if f))
        plot = info.plot if info else ""
        self.plot.setText(plot if len(plot) < 190 else plot[:190].rsplit(" ", 1)[0] + "…")
        self.plot.setVisible(bool(plot))
        if title.kind == "film":
            at = window.store.resume_at(window.vod.key(title))
            self.play.setText(tr("Reprendre à {0}").format(length(at)) if at else tr("Lecture"))
        else:
            self.play.setText(tr("Voir les épisodes"))
        self.more.setVisible(title.kind == "film")
        self.update()

    def _play(self):
        window, title = self.page.window, self.current
        if not title:
            window.show_mode("tv") if window.loaded_source else window.add_source()
        else:
            window.open_title(title, play=title.kind == "film")

    def paintEvent(self, event):
        title = self.current
        if not title:
            return
        window = self.page.window
        info = self.infos.get(window.vod.key(title))
        scene = window.scenes.get(info.backdrop) if info and info.backdrop else None
        poster = window.posters.get(title.poster) if title.poster else None
        p = QPainter(self)
        paint_scene(p, self.rect(), scene, poster)
        if poster and not scene:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            height = self.height() - 76
            width = height * 2 // 3
            box = QRect(self.width() - width - 70, 34, width, height)
            for grow, alpha in ((14, 18), (8, 26), (3, 40)):      # ombre douce
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(0, 0, 0, alpha))
                p.drawRoundedRect(box.adjusted(-grow, -grow + 6, grow, grow + 6), 18 + grow, 18 + grow)
            round_picture(p, box, poster, 18)


class HomePage(QScrollArea):
    def __init__(self, window):
        super().__init__(widgetResizable=True)
        self.window = window
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(objectName="sheet")
        self.setWidget(body)
        self.hero = Hero(self)
        cards = PosterDelegate(window.vod)
        name = lambda t: clean(t.name)[0]
        shelf = lambda title: Shelf(title, cards, CARD_H + 66, name, window.open_title)
        self.resume, self.mine = shelf(tr("Reprendre")), shelf(tr("Ma liste"))
        self.films, self.series = shelf(tr("Nouveaux films")), shelf(tr("Nouvelles séries"))
        self.live = Shelf(tr("En ce moment"), LiveDelegate(self), 154, lambda c: c.name,
                          lambda c: window.open_channel(c))
        rows = QVBoxLayout()
        rows.setContentsMargins(36, 0, 20, 30)
        rows.setSpacing(24)
        for part in (self.resume, self.live, self.mine, self.films, self.series):
            rows.addWidget(part)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)
        layout.addWidget(self.hero)
        layout.addLayout(rows)
        layout.addStretch()
        for pictures in (window.posters, window.scenes, window.logos):
            pictures.ready.connect(self._repaint)

    def _repaint(self):
        if self.isVisible():
            self.hero.update()
            for part in (self.resume, self.live, self.mine, self.films, self.series):
                part.strip.viewport().update()

    def refresh(self):
        window = self.window
        vod, store = window.vod, window.store
        vod.compute_places()
        titles = [t for t in window.titles if window.allowed(t.kind, t.group)]
        resumed = vod.resumed_among(titles)[:20]
        known = {vod.key(t): t for t in titles}
        fresh = lambda kind: sorted((t for t in titles if t.kind == kind and t.added),
                                    key=lambda t: -t.added)[:24] or [t for t in titles if t.kind == kind][:24]
        films, series = fresh("film"), fresh("serie")
        self.resume.fill(resumed)
        self.mine.fill([known[k] for k in store.my_list if k in known])
        self.films.fill(films)
        self.series.fill(series)
        self.live.fill(self.channels())
        # À la une : ce qu'on a commencé, puis les nouveautés les mieux notées.
        best = sorted((t for t in films[:16] + series[:12] if t.poster and t not in resumed),
                      key=lambda t: -t.rating)
        items = (resumed[:2] + best)[:5]
        self.hero.show_items(items, resumed)
        window.ask_heroes(items)

    def channels(self):
        window = self.window
        known = {window.key(c): c for c in window.channels}
        keys = list(dict.fromkeys(window.store.favorites + window.store.recents))
        chosen = [known[k] for k in keys if k in known]
        return (chosen + [c for c in window.channels[:40] if c not in chosen])[:18]

    def new_minute(self):
        self.live.strip.viewport().update()
