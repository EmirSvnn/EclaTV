"""Onglet Sport : calendrier du mois, classements et équipes suivies."""
from __future__ import annotations

import time
from calendar import monthrange
from datetime import date, timedelta

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                               QPushButton, QStyle, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from eclatv import i18n, sport
from eclatv.guide_view import DAYS, clock
from eclatv.i18n import tr
from eclatv.models import fold
from eclatv.scores import COMPETITIONS, PLAIN_NAME, chunks, day_of, followed, join
from eclatv.theme import CORAL, MINT, ON, SOFT, TEXT, icon
from eclatv.vod_view import ROLE, ListModel

PLAIN = Qt.TextFormat.PlainText
MONTHS = (tr("Janvier"), tr("Février"), tr("Mars"), tr("Avril"), tr("Mai"), tr("Juin"), tr("Juillet"), tr("Août"),
          tr("Septembre"), tr("Octobre"), tr("Novembre"), tr("Décembre"))
MIDDLE = Qt.AlignmentFlag.AlignVCenter


def sized(font, pixels, bold=False):
    font = QFont(font)
    font.setPixelSize(pixels)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    return font


def crest(p, window, box: QRect, address: str, name: str) -> None:
    """Écusson sur une pastille claire : beaucoup sont sombres. À défaut, l'initiale."""
    picture = window.crests.get(address) if address and window.store.settings["logos"] else None
    p.setPen(Qt.PenStyle.NoPen)
    if picture:
        p.setBrush(QColor(255, 255, 255, 228))
        p.drawEllipse(box)
        inner = box.adjusted(4, 4, -4, -4)
        size = picture.size().scaled(inner.size(), Qt.AspectRatioMode.KeepAspectRatio)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(QRect(inner.left() + (inner.width() - size.width()) // 2,
                           inner.top() + (inner.height() - size.height()) // 2, size.width(), size.height()), picture)
        return
    p.setBrush(QColor(255, 255, 255, 30))
    p.drawEllipse(box)
    p.setPen(QColor(TEXT))
    p.setFont(sized(p.font(), 11, True))
    p.drawText(box, Qt.AlignmentFlag.AlignCenter, next((c for c in name if c.isalnum()), "?").upper())


class MonthGrid(QWidget):
    """Les jours du mois. Des points disent combien de rencontres il y a, une étoile si une équipe suivie joue."""
    picked = Signal(object)

    def __init__(self):
        super().__init__(mouseTracking=True)
        self.first, self.day, self.over = date.today().replace(day=1), date.today(), None
        self.counts: dict[date, int] = {}
        self.stars: set[date] = set()
        self.setMinimumSize(390, 430)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(tr("Calendrier"))

    def cell(self, day: date) -> QRect:
        place = self.first.weekday() + day.day - 1
        width, height = self.width() / 7, min(72, (self.height() - 34) / 6)
        return QRect(round(place % 7 * width) + 3, round(34 + place // 7 * height) + 2, round(width) - 6, round(height) - 4)

    def _at(self, point):
        for number in range(1, monthrange(self.first.year, self.first.month)[1] + 1):
            if self.cell(day := self.first.replace(day=number)).contains(point):
                return day
        return None

    def mousePressEvent(self, event):
        if day := self._at(event.position().toPoint()):
            self.picked.emit(day)

    def mouseMoveEvent(self, event):
        over = self._at(event.position().toPoint())
        if over != self.over:
            self.over = over
            self.update()

    def leaveEvent(self, event):
        self.over = None
        self.update()

    def keyPressEvent(self, event):
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -7, Qt.Key.Key_Down: 7}.get(event.key())
        if step:
            self.picked.emit(self.day + timedelta(days=step))
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(SOFT))
        p.setFont(sized(self.font(), 13))
        for i, name in enumerate(DAYS):
            p.drawText(QRect(round(i * self.width() / 7), 0, round(self.width() / 7), 26), Qt.AlignmentFlag.AlignCenter,
                       name[:3].capitalize())
        today = date.today()
        for number in range(1, monthrange(self.first.year, self.first.month)[1] + 1):
            day = self.first.replace(day=number)
            box, chosen = self.cell(day), day == self.day
            if chosen or day == self.over:
                p.setPen(QPen(QColor(MINT), 2) if chosen and self.hasFocus() else Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 34 if chosen else 15))
                p.drawRoundedRect(box, 14, 14)
            disc = QRect(box.center().x() - 16, box.top() + 7, 32, 30)
            if day == today:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(MINT))
                p.drawRoundedRect(disc, 12, 12)
            p.setFont(sized(self.font(), 17, chosen or day == today))
            p.setPen(QColor(ON if day == today else SOFT if day < today else TEXT))
            p.drawText(disc, Qt.AlignmentFlag.AlignCenter, str(number))
            count = self.counts.get(day, 0)
            if day in self.stars:
                p.setPen(QColor(MINT))
                p.setFont(sized(self.font(), 13, True))
                p.drawText(QRect(box.left(), disc.bottom() + 3, box.width(), 16), Qt.AlignmentFlag.AlignCenter, "★")
            elif count:
                dots = 1 if count < 4 else 2 if count < 10 else 3
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(SOFT))
                for i in range(dots):
                    p.drawEllipse(box.center().x() - (dots * 8 - 4) // 2 + i * 8, disc.bottom() + 8, 4, 4)


class DayDelegate(QStyledItemDelegate):
    """Une compétition, ou une rencontre : heure, équipes, score, chaînes."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, option, index):
        return QSize(300, 42 if index.data(ROLE)[0] == "titre" else 50)

    def paint(self, p, option, index):
        row, window = index.data(ROLE), self.page.window
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = option.rect.adjusted(0, 2, -8, -2)
        if row[0] == "titre":
            _, name, emblem = row
            left = box.left() + 4
            if emblem:
                crest(p, window, QRect(left, box.top() + 10, 24, 24), emblem, name)
                left += 32
            p.setPen(QColor(MINT))
            p.setFont(sized(option.font, 14, True))
            p.drawText(QRect(left, box.top() + 6, box.width(), 32), MIDDLE, name)
            return p.restore()
        _, fixture, event = row
        active = option.state & (QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_Selected)
        now, mine = time.time(), self.page.is_mine(fixture, event)
        p.setPen(QPen(QColor(MINT)) if option.state & QStyle.StateFlag.State_Selected
                 and option.state & QStyle.StateFlag.State_HasFocus else Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 30 if active else 13))
        p.drawRoundedRect(box, 13, 13)
        live = event.live(now) if event and (not fixture or fixture.plain) else bool(fixture and fixture.live)
        late = fixture and fixture.state == "reporte"
        p.setFont(sized(option.font, 13, live))
        p.setPen(QColor(CORAL if live else SOFT))
        when = tr("Mi-temps") if fixture and fixture.state == "pause" else tr("En direct") if live else \
            tr("Reporté") if late else tr("Week-end") if fixture and fixture.tbd and day_of(fixture.start).weekday() > 4 else \
            tr("À fixer") if fixture and fixture.tbd else clock(fixture.start if fixture else event.start)
        p.drawText(QRect(box.left() + 14, box.top(), 78, box.height()), MIDDLE, when)
        right = box.right() - 12
        shows = len(event.shows) if event else 0
        upcoming = not fixture or fixture.state not in ("fini", "reporte")
        if shows and upcoming:
            text = tr("{0} chaîne{1}").format(shows, "s" if shows > 1 else "")
            p.setFont(sized(option.font, 12))
            width = p.fontMetrics().horizontalAdvance(text) + 16
            pill = QRect(right - width, box.center().y() - 11, width, 23)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 110))
            p.drawRoundedRect(pill, 9, 9)
            p.setPen(QColor(TEXT))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
            right -= width + 10
        if fixture and fixture.score:
            hidden = window.store.settings["hide_scores"]
            p.setFont(sized(option.font, 16, True))
            p.setPen(QColor(SOFT if hidden else TEXT))
            text = "?  –  ?" if hidden else f"{fixture.score[0]}  –  {fixture.score[1]}"
            width = p.fontMetrics().horizontalAdvance(text)
            p.drawText(QRect(right - width, box.top(), width + 2, box.height()), MIDDLE, text)
            right -= width + 14
        left = box.left() + 96
        if mine:
            p.setPen(QColor(MINT))
            p.setFont(sized(option.font, 14, True))
            p.drawText(QRect(left - 18, box.top(), 18, box.height()), MIDDLE, "★")
        p.setFont(sized(option.font, 15, True))
        p.setPen(QColor(TEXT))
        if fixture:
            half = max(60, (right - left - 14) // 2)
            for i, team in enumerate((fixture.home, fixture.away)):
                x = left + i * (half + 14)
                crest(p, window, QRect(x, box.center().y() - 12, 25, 25), team.crest, team.name)
                p.setFont(sized(option.font, 15, True))
                p.setPen(QColor(TEXT))
                p.drawText(QRect(x + 33, box.top(), half - 35, box.height()), MIDDLE,
                           p.fontMetrics().elidedText(team.name, Qt.TextElideMode.ElideRight, half - 35))
        else:
            p.drawText(QRect(left, box.top(), right - left, box.height()), MIDDLE,
                       p.fontMetrics().elidedText(event.title, Qt.TextElideMode.ElideRight, right - left))
        p.restore()


class CalendarPage(QWidget):
    def __init__(self, sport_page):
        super().__init__(objectName="sheet")
        self.sport, self.window = sport_page, sport_page.window
        self.fixtures: dict[int, object] = {}
        self.loaded: dict[tuple, float] = {}         # morceaux de mois déjà reçus
        self.problem, self.plain_problem = "", ""
        self.month = QLabel(objectName="logo", textFormat=PLAIN)
        before, after = (QToolButton(objectName="flat", icon=icon(n, SOFT), toolTip=t) for n, t in (
            ("left", tr("Mois précédent")), ("right", tr("Mois suivant"))))
        before.clicked.connect(lambda: self._turn(-1))
        after.clicked.connect(lambda: self._turn(1))
        today = QPushButton(tr("Aujourd'hui"))
        today.clicked.connect(lambda: self.pick(date.today()))
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(self.month, 1)
        for button in (before, after, today):
            head.addWidget(button)
        follow = QPushButton(tr("★  Suivre une équipe"))
        follow.clicked.connect(self.sport.follow)
        self.hide_scores = QPushButton(tr("Cacher les scores"), checkable=True,
                                       checked=self.window.store.settings["hide_scores"])
        self.hide_scores.clicked.connect(self._hide)
        tools = QHBoxLayout()
        tools.setSpacing(8)
        tools.addWidget(follow)
        tools.addWidget(self.hide_scores)
        tools.addStretch()
        self.grid = MonthGrid()
        self.grid.picked.connect(self.pick)
        self.note = QLabel(objectName="soft", wordWrap=True, textFormat=PLAIN)
        left = QVBoxLayout()
        left.setSpacing(14)
        left.addLayout(head)
        left.addLayout(tools)
        left.addWidget(self.grid, 1)
        left.addWidget(self.note)
        self.title = QLabel(objectName="heading", textFormat=PLAIN)
        self.sub = QLabel(objectName="soft", textFormat=PLAIN)
        self.model = ListModel(self._label, self)
        self.list = QListView(mouseTracking=True)
        self.list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.list.setModel(self.model)
        self.list.setItemDelegate(DayDelegate(self))
        self.list.clicked.connect(lambda i: self._open(i.data(ROLE)))
        self.list.activated.connect(lambda i: self._open(i.data(ROLE)))
        right = QVBoxLayout()
        right.setSpacing(4)
        right.addSpacing(8)
        right.addWidget(self.title)
        right.addWidget(self.sub)
        right.addSpacing(8)
        right.addWidget(self.list, 1)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(28)
        layout.addLayout(left, 5)
        layout.addLayout(right, 7)
        self.window.crests.ready.connect(self.list.viewport().update)
        self.timer = QTimer(self, interval=90_000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    @staticmethod
    def _label(row):
        if row[0] == "titre":
            return row[1]
        _, fixture, event = row
        return f"{fixture.home.name} – {fixture.away.name}" if fixture else event.title

    def is_mine(self, fixture, event):
        teams = self.window.store.teams
        if fixture:
            return followed(teams, "foot", (fixture.home.name, fixture.home.full, fixture.away.name, fixture.away.full))
        return followed(teams, event.sport, event.sides)

    # --- Navigation ---
    def _turn(self, way):
        first = self.grid.first
        year, month = divmod(first.year * 12 + first.month - 1 + way, 12)
        first = date(year, month + 1, 1)
        self.pick(date.today() if first == date.today().replace(day=1) else first)

    def pick(self, day):
        self.grid.day, self.grid.first = day, day.replace(day=1)
        self.load()
        self.refresh()
        self.list.scrollToTop()

    def _hide(self, on):
        self.window.store.settings["hide_scores"] = on
        self.window.save()
        self.list.viewport().update()

    # --- Données ---
    def load(self, fresh=False):
        first, now = self.grid.first, time.time()
        year = first.year - (first.month < 7)
        if now - self.loaded.get(("tr", year), 0) > 43200:
            def came(found, error):
                self.plain_problem = tr("Süper Lig : le calendrier ne répond pas.") if error else ""
                if error:
                    self.loaded.pop(("tr", year), None)
                else:
                    self.fixtures.update((f.id, f) for f in found)
                if self.isVisible():
                    self.refresh()
            if self.window._run(f"calendrier turc {year}", lambda: self.window.scores.plain(year), came):
                self.loaded["tr", year] = now
        for part in chunks(first.year, first.month):
            near = part[0] <= date.today() + timedelta(days=1) and part[1] >= date.today() - timedelta(days=1)
            age = 80 if fresh and near else 600 if near else 43200
            if now - self.loaded.get(part, 0) < age:
                continue

            def done(found, error, part=part):
                if error:
                    self.loaded.pop(part, None)
                    self.problem = str(error)
                else:
                    self.problem = ""
                    self.fixtures.update((f.id, f) for f in found)
                if self.isVisible():
                    self.refresh()
            if self.window._run(f"matchs {part[0]}", lambda part=part: self.window.scores.between(*part, fresh=fresh), done):
                self.loaded[part] = now

    def _tick(self):
        """Pendant un match, le score est redemandé de temps en temps."""
        now = time.time()
        if self.isVisible() and any(not f.plain and f.start - 300 < now < f.start + 3 * 3600 and f.state != "fini"
                                    for f in self.fixtures.values()):
            self.load(fresh=True)

    def refresh(self):
        first, day = self.grid.first, self.grid.day
        self.month.setText(f"{MONTHS[first.month - 1]} {first.year}")
        near = [f for f in self.fixtures.values() if (d := day_of(f.start)).year == first.year and d.month == first.month]
        rows = join(sorted(near, key=lambda f: f.start), [e for e in self.sport.events if e.start and (
            d := day_of(e.start)).year == first.year and d.month == first.month])
        when = lambda r: day_of(r[0].start if r[0] else r[1].start)
        counts, stars = {}, set()
        for row in rows:
            counts[when(row)] = counts.get(when(row), 0) + 1
            if self.is_mine(*row):
                stars.add(when(row))
        self.grid.counts, self.grid.stars = counts, stars
        self.grid.update()
        month = MONTHS[day.month - 1]
        month = month.lower() if i18n.language == "fr" else month
        self.title.setText(f"{DAYS[day.weekday()].capitalize()} {day.day} {month}")
        gap = (day - date.today()).days
        count = counts.get(day, 0)
        self.sub.setText("  ·  ".join(t for t in (
            {0: tr("Aujourd'hui"), 1: tr("Demain"), -1: tr("Hier")}.get(gap, ""),
            tr("{0} rencontre{1}").format(count, "s" if count > 1 else "") if count else
            (tr("Le service limite les demandes. Encore une minute au plus…")
             if self.window.scores.full else tr("Chargement…")) if self._waiting() else tr("Aucune rencontre connue ce jour-là")) if t))
        groups: dict[tuple, list] = {}
        for row in (r for r in rows if when(r) == day):
            fixture, event = row
            key = (tr("{0}  ·  calendrier seulement").format(PLAIN_NAME), "") if fixture and fixture.plain else \
                (fixture.competition, fixture.emblem) if fixture else (sport.NAMES.get(event.sport, ""), "")
            groups.setdefault(key, []).append(row)
        order = {tr(name): i for i, (_, name, _) in enumerate(COMPETITIONS)}
        shown = []
        for (name, emblem), own in sorted(groups.items(), key=lambda g: (
                not any(self.is_mine(*r) for r in g[1]), order.get(g[0][0], 50), g[0][0])):
            shown.append(("titre", name, emblem))
            own.sort(key=lambda r: (not self.is_mine(*r), r[0].start if r[0] else r[1].start))
            shown += [("match", *r) for r in own]
        if shown != self.model.rows:
            place = self.list.verticalScrollBar().value()
            self.model.show(shown)
            self.list.verticalScrollBar().setValue(place)
        self.note.setText("\n".join(t for t in (self.problem, self.plain_problem) if t) or tr(
            "Football : football-data.org, scores en différé. Süper Lig : openfootball, sans score. Autres sports : ton guide TV, "
            "pour les 7 jours à venir."))

    def _waiting(self):
        return any(name.startswith("matchs ") for name, _ in self.window.jobs.values())

    def _open(self, row):
        if row[0] == "match":
            self.sport.show_match(row[1], row[2])


class TableDelegate(QStyledItemDelegate):
    WIDTH = 58

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, option, index):
        return QSize(400, 42)

    def paint(self, p, option, index):
        row = index.data(ROLE)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = option.rect.adjusted(0, 1, -8, -1)
        columns = self.page.columns
        if "titre" in row:
            p.setFont(sized(option.font, 13, True))
            p.setPen(QColor(MINT))
            p.drawText(box.adjusted(16, 0, 0, 0), MIDDLE, row["titre"])
            p.setPen(QColor(SOFT))
            for i, (_, short, _) in enumerate(columns):
                x = box.right() - 12 - (len(columns) - i) * self.WIDTH
                p.drawText(QRect(x, box.top(), self.WIDTH, box.height()), Qt.AlignmentFlag.AlignCenter, short)
            return p.restore()
        mine = followed(self.page.window.store.teams, "foot", (row["team"].name, row["team"].full))
        over = option.state & QStyle.StateFlag.State_MouseOver
        if mine or over or index.row() % 2:
            p.setPen(Qt.PenStyle.NoPen)
            tint = QColor(MINT) if mine else QColor(255, 255, 255)
            tint.setAlpha(46 if mine else 22 if over else 9)
            p.setBrush(tint)
            p.drawRoundedRect(box, 11, 11)
        p.setFont(sized(option.font, 14, True))
        p.setPen(QColor(SOFT))
        p.drawText(QRect(box.left() + 8, box.top(), 34, box.height()), Qt.AlignmentFlag.AlignCenter, str(row["place"] or ""))
        crest(p, self.page.window, QRect(box.left() + 50, box.center().y() - 13, 27, 27), row["team"].crest, row["team"].name)
        width = box.width() - 100 - len(columns) * self.WIDTH
        p.setFont(sized(option.font, 15, True))
        p.setPen(QColor(TEXT))
        name = f"{row['player']}" if "player" in row else row["team"].name
        room = QRect(box.left() + 88, box.top(), width, box.height())
        text = p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, width)
        p.drawText(room, MIDDLE, text)
        if "player" in row:
            used = p.fontMetrics().horizontalAdvance(text) + 12
            p.setFont(sized(option.font, 13))
            p.setPen(QColor(SOFT))
            p.drawText(room.adjusted(used, 0, 0, 0), MIDDLE, p.fontMetrics().elidedText(
                row["team"].name, Qt.TextElideMode.ElideRight, max(0, width - used)))
        for i, (key, _, _) in enumerate(columns):
            value, last = row.get(key), i == len(columns) - 1
            text = "–" if value is None else f"{value:+d}" if key == "gap" and value else str(value)
            p.setFont(sized(option.font, 15, last))
            p.setPen(QColor(TEXT if last else SOFT))
            x = box.right() - 12 - (len(columns) - i) * self.WIDTH
            p.drawText(QRect(x, box.top(), self.WIDTH, box.height()), Qt.AlignmentFlag.AlignCenter, text)
        p.restore()


class TablePage(QWidget):
    """Classement ou buteurs d'une compétition."""

    def __init__(self, sport_page):
        super().__init__(objectName="sheet")
        self.sport, self.window = sport_page, sport_page.window
        self.teams = (("played", tr("J"), tr("Joués")), ("won", tr("G"), tr("Gagnés")), ("draw", tr("N"), tr("Nuls")),
                      ("lost", tr("P"), tr("Perdus")), ("gap", tr("Diff"), tr("Différence de buts")), ("points", tr("Pts"), tr("Points")))
        self.people = (("played", tr("J"), tr("Joués")), ("assists", tr("Passes"), tr("Passes décisives")),
                       ("goals", tr("Buts"), tr("Buts")))
        self.columns, self.asked = self.teams, None
        self.name = QLabel(objectName="logo", textFormat=PLAIN)
        self.country = QLabel(objectName="soft", textFormat=PLAIN)
        self.choice = QComboBox(accessibleName=tr("Compétition"))
        self.choice.setMinimumWidth(230)
        for code, name, country in COMPETITIONS:
            self.choice.addItem(f"{tr(name)}  ·  {tr(country)}", code)
        self.choice.setCurrentIndex(max(0, self.choice.findData(self.window.store.settings["competition"])))
        self.choice.currentIndexChanged.connect(self._changed)
        self.ranks = QPushButton(tr("Classement"), checkable=True, checked=True)
        self.goals = QPushButton(tr("Buteurs"), checkable=True)
        self.ranks.clicked.connect(lambda: self._mode(False))
        self.goals.clicked.connect(lambda: self._mode(True))
        tools = QHBoxLayout()
        tools.setSpacing(8)
        for widget in (self.choice, self.ranks, self.goals):
            tools.addWidget(widget)
        tools.addStretch()
        self.model = ListModel(lambda r: r.get("titre") or r.get("player") or r["team"].name, self)
        self.list = QListView(mouseTracking=True)
        self.list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.list.setModel(self.model)
        self.list.setItemDelegate(TableDelegate(self))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.note = QLabel(objectName="soft", wordWrap=True, textFormat=PLAIN)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(8)
        for widget in (self.name, self.country):
            layout.addWidget(widget)
        layout.addSpacing(4)
        layout.addLayout(tools)
        layout.addSpacing(4)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.note)
        self.window.crests.ready.connect(self.list.viewport().update)

    def _changed(self):
        self.window.store.settings["competition"] = self.choice.currentData()
        self.window.save()
        self.open()

    def _mode(self, people):
        self.ranks.setChecked(not people)
        self.goals.setChecked(people)
        self.open()

    def open(self):
        code, people, scores = self.choice.currentData(), self.goals.isChecked(), self.window.scores
        _, name, country = next(c for c in COMPETITIONS if c[0] == code)
        self.name.setText(tr(name))
        self.country.setText(tr(country))
        same = self.asked == (code, people)
        self.asked = wanted = (code, people)
        if not same:
            self.columns = self.people if people else self.teams
            self.model.show([])
            self.note.setText(tr("Le service limite les demandes. Encore une minute au plus…") if scores.full else tr("Chargement…"))

        def done(found, error):
            if self.asked != wanted:
                return
            if error:
                self.asked = None
                self.note.setText(str(error))
                return
            if people:
                rows = [{"titre": tr("Joueur")}, *found] if found else []
            else:
                rows = [r for group, own in found for r in ({"titre": group or tr("Équipe")}, *own)]
            if rows != self.model.rows:
                self.model.show(rows)
            self.note.setText(tr("Source : football-data.org. Clic droit sur une équipe pour la suivre.") if rows else
                              tr("Pas de classement pour cette compétition en ce moment."))
        self.window._run(f"classement {wanted}", lambda: scores.scorers(code) if people else scores.table(code), done)

    def _menu(self, place):
        index = self.list.indexAt(place)
        row = index.data(ROLE) if index.isValid() else None
        if not row or "titre" in row:
            return
        from PySide6.QtWidgets import QMenu
        team, menu = row["team"], QMenu(self)
        mine = followed(self.window.store.teams, "foot", (team.name, team.full))
        menu.addAction((tr("Ne plus suivre {0}") if mine else tr("Suivre {0}")).format(team.name).replace("&", "&&"),
                       lambda: self.sport.toggle_team(team.name, team.full, "foot"))
        menu.exec(self.list.viewport().mapToGlobal(place))


class FollowDialog(QDialog):
    """Les équipes suivies, et de quoi en ajouter."""

    def __init__(self, sport_page):
        super().__init__(sport_page.window)
        self.sport, self.store = sport_page, sport_page.window.store
        self.setWindowTitle(tr("Équipes suivies"))
        self.setMinimumSize(520, 520)
        self.known = sport_page.known_teams()
        self.search = QLineEdit(placeholderText=tr("Nom d'une équipe ou d'un combattant"), clearButtonEnabled=True, maxLength=40)
        self.search.textChanged.connect(self._fill)
        self.search.returnPressed.connect(self._first)
        self.list = QListWidget()
        self.list.itemClicked.connect(self._toggle)
        self.list.itemActivated.connect(self._toggle)
        close = QPushButton(tr("Fermer"), autoDefault=False)
        close.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(10)
        layout.addWidget(QLabel(tr("Équipes suivies"), objectName="heading"))
        layout.addWidget(QLabel(tr("Leurs matchs passent en tête et sont marqués d'une étoile dans le calendrier."),
                                objectName="soft", wordWrap=True))
        layout.addWidget(self.search)
        layout.addWidget(self.list, 1)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self._fill()

    def _fill(self):
        words = self.search.text().strip()
        wanted = fold(words)
        rows = [(t["name"], t.get("full", ""), t.get("sport", "")) for t in self.store.teams
                if wanted in fold(f"{t['name']} {t.get('full', '')}")]
        rows += [k for k in self.known if wanted and wanted in fold(f"{k[0]} {k[1]}")
                 and not followed(self.store.teams, k[2], k[:2])][:40]
        if words and not any(fold(r[0]) == wanted for r in rows):
            rows.append((words, "", ""))
        self.list.clear()
        for name, full, kind in rows:
            mine = followed(self.store.teams, kind, (name, full))
            item = QListWidgetItem(("★  " if mine else "☆  ") + name
                                   + (f"   ·   {sport.NAMES[kind]}" if kind in sport.NAMES else ""))
            item.setData(Qt.ItemDataRole.UserRole, (name, full, kind))
            self.list.addItem(item)
        if not rows:
            item = QListWidgetItem(tr("Aucune équipe suivie. Tape un nom pour chercher."))
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)

    def _toggle(self, item):
        if data := item.data(Qt.ItemDataRole.UserRole):
            self.sport.toggle_team(*data)
            self._fill()

    def _first(self):
        if item := self.list.item(0):
            self._toggle(item)

