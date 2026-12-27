"""Onglet Sport : les rencontres du guide, et les chaînes qui les diffusent."""
from __future__ import annotations

import time
from collections import Counter
from datetime import datetime, timedelta

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QPushButton, QScrollArea,
                               QSizePolicy, QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from eclatv.calendar_view import CalendarPage, FollowDialog, TablePage
from eclatv.i18n import tr
from eclatv import sport
from eclatv.epg import DAY
from eclatv.guide_view import clock, day_name
from eclatv.models import fold
from eclatv.scores import followed
from eclatv.theme import CORAL, MINT, TEXT
from eclatv.vod_view import ROLE, ListModel

PLAIN = Qt.TextFormat.PlainText
HUES = {"foot": 145, "combat": 2, "basket": 24, "rugby": 205, "tennis": 72, "moteur": 350, "velo": 48, "hand": 280,
        "volley": 220, "hockey": 195, "us": 260, "autre": 310}


def initials(name: str) -> str:
    words = [w for w in name.replace("-", " ").split() if w[0].isalnum()] or [name]
    return (words[0][:3] if len(words) == 1 else "".join(w[0] for w in words[:3])).upper()


def moment(event) -> str:
    if event.general:
        return tr("Leur nom ne dit pas ce qui passe")
    if not event.start:
        return tr("Annoncé : {0}").format(event.said) if event.said else tr("Horaire non donné")
    return f"{day_name(datetime.fromtimestamp(event.start))}, {clock(event.start)}"


class EventDelegate(QStyledItemDelegate):
    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, option, index):
        return QSize(336, 196)

    def paint(self, p, option, index):
        event, now = index.data(ROLE), time.time()
        box = option.rect.adjusted(4, 4, -12, -12)
        active = option.state & (QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_Selected)
        live, hue = event.live(now) and not event.again, HUES.get(event.sport, 310)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        back = QLinearGradient(box.topLeft(), box.bottomRight())
        strong, weak = QColor.fromHsv(hue, 170, 120), QColor.fromHsv(hue, 150, 45)
        strong.setAlpha(210 if active else 165)
        weak.setAlpha(150)
        back.setColorAt(0, strong)
        back.setColorAt(1, weak)
        p.setPen(QPen(QColor(MINT), 2) if active else Qt.PenStyle.NoPen)
        p.setBrush(back)
        p.drawRoundedRect(box, 18, 18)
        inner = box.adjusted(16, 14, -16, -14)
        bold = QFont(option.font)
        bold.setWeight(QFont.Weight.Bold)
        small = QFont(option.font)
        small.setPixelSize(13)
        # heure ou « En direct »
        p.setFont(bold if live else small)
        text = tr("En direct") if live else (tr("Rediffusion  ·  ") if event.again else "") + moment(event)
        if live:
            width = p.fontMetrics().horizontalAdvance(text) + 20
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(CORAL))
            p.drawRoundedRect(QRect(inner.left(), inner.top(), width, 24), 9, 9)
            p.setPen(QColor("#2b0710"))
            p.drawText(QRect(inner.left(), inner.top(), width, 24), Qt.AlignmentFlag.AlignCenter, text)
        else:
            p.setPen(QColor(TEXT))
            p.drawText(QRect(inner.left(), inner.top(), inner.width(), 24), Qt.AlignmentFlag.AlignVCenter, text)
        # équipes, ou nom de la soirée
        middle = QRect(inner.left(), inner.top() + 32, inner.width(), 72)
        if event.sides:
            for i, side in enumerate(event.sides):
                y = middle.top() + i * 37
                disc = QRect(middle.left(), y, 32, 32)
                shade = sum(map(ord, fold(side))) * 37 % 360
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor.fromHsv(shade, 110, 225))
                p.drawEllipse(disc)
                p.setPen(QColor("#16060f"))
                tiny = QFont(bold)
                tiny.setPixelSize(11)
                p.setFont(tiny)
                p.drawText(disc, Qt.AlignmentFlag.AlignCenter, initials(side))
                big = QFont(bold)
                big.setPixelSize(17)
                p.setFont(big)
                p.setPen(QColor("#ffffff"))
                width = middle.width() - 44
                p.drawText(QRect(middle.left() + 44, y, width, 32), Qt.AlignmentFlag.AlignVCenter,
                           p.fontMetrics().elidedText(side, Qt.TextElideMode.ElideRight, width))
        else:
            big = QFont(bold)
            big.setPixelSize(17)
            p.setFont(big)
            p.setPen(QColor("#ffffff"))
            p.drawText(middle, Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, event.title)
        # compétition et nombre de chaînes
        p.setFont(small)
        foot = QRect(inner.left(), inner.bottom() - 24, inner.width(), 24)
        count = tr("{0} chaîne{1}").format(len(event.shows), 's' if len(event.shows) > 1 else '')
        width = p.fontMetrics().horizontalAdvance(count) + 18
        pill = QRect(foot.right() - width, foot.top(), width, 24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawRoundedRect(pill, 9, 9)
        p.setPen(QColor(TEXT))
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, count)
        p.setPen(QColor(255, 255, 255, 190))
        left = foot.width() - width - 10
        p.drawText(QRect(foot.left(), foot.top(), left, 24), Qt.AlignmentFlag.AlignVCenter, p.fontMetrics().elidedText(
            event.competition or sport.NAMES.get(event.sport, ""), Qt.TextElideMode.ElideRight, left))
        if live:
            line = QRect(inner.left(), box.bottom() - 8, inner.width(), 3)
            p.fillRect(line, QColor(255, 255, 255, 50))
            line.setWidth(int(line.width() * min(1, (now - event.start) / max(1, event.stop - event.start))))
            p.fillRect(line, QColor(CORAL))
        p.restore()


class ShowRow(QFrame):
    """Une chaîne qui diffuse la rencontre."""

    def __init__(self, card, channel, programme, direct):
        super().__init__(objectName="row")
        window, now = card.window, time.time()
        self.logo = QLabel()
        self.logo.setFixedSize(40, 40)
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picture = window.logo_of(channel)
        if picture:
            self.logo.setPixmap(picture.scaled(QSize(40, 40) * picture.devicePixelRatio(),
                                               Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
        else:
            self.logo.setText(next((c for c in channel.name if c.isalnum()), "?").upper())
        words = QVBoxLayout()
        words.setSpacing(1)
        words.addWidget(QLabel(channel.name, textFormat=PLAIN))
        count = len(window.family(channel))
        facts = [f"{clock(programme.start)} – {clock(programme.stop)}" if programme else tr("Chaîne dédiée"),
                 tr("annoncé en direct") if direct else "", tr("{0} qualités").format(count) if count else "", channel.group]
        words.addWidget(QLabel("  ·  ".join(f for f in facts if f), objectName="soft", textFormat=PLAIN))
        for place in range(words.count()):          # un nom trop long est coupé, il ne pousse pas les boutons
            words.itemAt(place).widget().setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if programme:
            self.setToolTip(programme.title)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 10, 8)
        layout.setSpacing(12)
        layout.addWidget(self.logo)
        layout.addLayout(words, 1)
        on_air = not programme or programme.start <= now < programme.stop
        if programme and programme.stop > now:
            planned = window.recording_of(channel, programme)
            record = QPushButton(tr("Prévu") if planned else tr("Enregistrer"), autoDefault=False)
            record.setEnabled(not planned)
            record.clicked.connect(lambda: (window.record_programme(channel, programme),
                                            record.setEnabled(not window.recording_of(channel, programme)),
                                            record.setText(tr("Prévu") if window.recording_of(channel, programme)
                                                           else tr("Enregistrer"))))
            layout.addWidget(record)
        if on_air:
            watch = QPushButton(tr("Regarder"), objectName="main", autoDefault=False)
            watch.clicked.connect(lambda: card.watch(channel))
            layout.addWidget(watch)


class EventCard(QDialog):
    """Une rencontre et toutes ses chaînes."""

    def __init__(self, window, event, fixture=None):
        super().__init__(window)
        self.window, self.chosen = window, None
        self.setWindowTitle(event.title)
        self.setMinimumSize(700, 300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(10)
        layout.addWidget(QLabel(event.title, objectName="logo", wordWrap=True, textFormat=PLAIN))
        now = time.time()
        over = bool(fixture and fixture.state in ("fini", "reporte")) or bool(event.start and event.stop < now)
        plain = bool(fixture and fixture.plain)
        live = event.live(now) if plain or not fixture else fixture.live
        waiting = plain and fixture.tbd
        if waiting:
            over = over and fixture.start + 2 * DAY < now
        day = time.localtime(event.start)
        if fixture and fixture.score:
            hidden = window.store.settings["hide_scores"]
            score = QPushButton(tr("Voir le score")) if hidden else QLabel(objectName="logo")
            show = lambda: score.setText(f"{fixture.score[0]}  –  {fixture.score[1]}")
            score.clicked.connect(show) if hidden else show()
            layout.addWidget(score, 0, Qt.AlignmentFlag.AlignLeft)
        facts = (tr("En direct") if live and not event.again else "", (
            (tr("Week-end du {0}, jour et heure à confirmer") if day.tm_wday > 4 else tr("Le {0}, à confirmer")).format(
                time.strftime("%d/%m/%Y", day)) if waiting else moment(event)), event.competition,
                 fixture.detail if fixture else "", tr("Calendrier seulement : pas de score pour ce championnat") if plain else "", tr("Reporté") if fixture and fixture.state == "reporte" else "",
                 sport.NAMES.get(event.sport, ""), tr("sans doute une rediffusion") if event.again else "")
        layout.addWidget(QLabel("  ·  ".join(f for f in facts if f), objectName="soft", wordWrap=True, textFormat=PLAIN))
        count = len(event.shows)
        layout.addSpacing(4)
        if event.sides:
            row = QHBoxLayout()
            row.setSpacing(8)
            teams = ((fixture.home, fixture.away) if fixture else None)
            for i, side in enumerate(event.sides):
                full = teams[i].full if teams else ""
                button = QPushButton(autoDefault=False)

                def label(b=button, names=(side, full)):
                    mine = followed(window.store.teams, event.sport, names)
                    b.setText((tr("★  {0}") if mine else tr("☆  Suivre {0}")).format(names[0]).replace("&", "&&"))
                button.clicked.connect(lambda _=False, s=side, f=full, again=label: (
                    window.sport.toggle_team(s, f, event.sport), again()))
                label()
                row.addWidget(button)
            row.addStretch()
            layout.addLayout(row)
        if not count or over:
            layout.addWidget(QLabel(
                tr("La date de cette rencontre est passée.") if over and plain and fixture.state != "reporte" else
                tr("Cette rencontre est terminée.") if over and not (fixture and fixture.state == "reporte") else
                tr("Cette rencontre est reportée.") if over else
                tr("Ton guide TV ne va pas encore jusqu'à ce jour. Reviens quelques jours avant.") if event.start > now + 6 * DAY else
                tr("Aucune chaîne de ton guide n'annonce cette rencontre. Son titre ne dit peut-être pas qui joue."),
                wordWrap=True))
            layout.addStretch()
            self._closing(layout)
            return
        layout.addWidget(QLabel(tr("Une chaîne le diffuse") if count == 1 else tr("{0} chaînes le diffusent").format(count),
                                objectName="heading"))
        body = QWidget(objectName="sheet")
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 8, 0)
        column.setSpacing(6)
        favorite = window.is_favorite
        shows = sorted(event.shows, key=lambda s: (not favorite(s[0]), not s[2], s[1] is not None
                                                   and abs(s[1].start - event.start) > 1800))
        for show in shows[:80]:
            column.addWidget(ShowRow(self, *show))
        column.addStretch()
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(body)
        area.setMinimumHeight(min(count, 6) * 66 + 6)
        layout.addWidget(area, 1)
        self._closing(layout)

    def _closing(self, layout):
        close = QPushButton(tr("Fermer"), autoDefault=False)
        close.clicked.connect(self.reject)
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)

    def watch(self, channel):
        self.chosen = channel
        self.accept()


class SportPage(QWidget):
    LIVE, SOON, TODAY, TOMORROW, WEEK = "\0direct", "\0bientot", "\0jour", "\0demain", "\0semaine"
    CALENDAR, TABLES, TEAMS = "\0calendrier", "\0classement", "\0equipes"

    def __init__(self, window):
        super().__init__(objectName="vod")
        self.window, self.view, self.events, self.stamp = window, self.SOON, [], None
        self.search = QLineEdit(placeholderText=tr("Équipe, combattant, compétition ou chaîne"), clearButtonEnabled=True)
        self.search.setMaximumWidth(420)
        self.search.textChanged.connect(self.refresh)
        self.count = QLabel(objectName="soft")
        self.again = QPushButton(tr("Rediffusions"), checkable=True, toolTip=tr("Montre aussi les rediffusions probables"))
        self.again.toggled.connect(self.refresh)
        self.tools = QWidget()
        top = QHBoxLayout(self.tools)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        top.addWidget(self.search, 1)
        top.addWidget(self.again)
        top.addWidget(self.count)
        top.addStretch()
        self.model = ListModel(lambda e: f"{e.title}, {moment(e)}", self)
        self.wall = QListView(uniformItemSizes=True, mouseTracking=True)
        self.wall.setViewMode(QListView.ViewMode.IconMode)
        self.wall.setMovement(QListView.Movement.Static)
        self.wall.setResizeMode(QListView.ResizeMode.Adjust)
        self.wall.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.wall.setModel(self.model)
        self.wall.setItemDelegate(EventDelegate(self))
        self.wall.setAccessibleName(tr("Rencontres"))
        self.wall.clicked.connect(lambda i: self.show_event(i.data(ROLE)))
        self.wall.activated.connect(lambda i: self.show_event(i.data(ROLE)))
        self.empty = QLabel(objectName="soft", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.fix = QPushButton(tr("Choisir un guide TV"))
        self.fix.clicked.connect(self._fix)
        nothing = QWidget()
        middle = QVBoxLayout(nothing)
        middle.addStretch()
        middle.addWidget(self.empty)
        middle.addSpacing(10)
        middle.addWidget(self.fix, 0, Qt.AlignmentFlag.AlignCenter)
        middle.addStretch()
        self.pages = QStackedWidget()
        self.pages.addWidget(self.wall)
        self.pages.addWidget(nothing)
        self.calendar, self.tables = CalendarPage(self), TablePage(self)
        self.pages.addWidget(self.calendar)
        self.pages.addWidget(self.tables)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 20, 12)
        layout.setSpacing(12)
        layout.addWidget(self.tools)
        layout.addWidget(self.pages, 1)
        self.asking = False

    # --- Recherche dans le guide ---
    def _now(self):
        window = self.window
        return window.loaded_source, id(window.channels), window.guide_shift, int(time.time() // 21600)

    def look(self):
        """Pour les alertes : cherche les rencontres sans toucher à l'écran si rien n'a changé."""
        if self._now() != self.stamp:
            self.open()

    def open(self):
        """Cherche les rencontres, si le guide ou les chaînes ont changé."""
        window = self.window
        stamp = self._now()
        if stamp == self.stamp:
            return self.refresh()
        self.stamp = stamp
        source, lines, guide = window.loaded_source, window.channels, window.guide
        if not source:
            self.events = []
            return self.refresh()
        by_guide: dict[str, list] = {}
        for channel in lines:
            idents = {guide.ident(channel)} | {guide.ident(v) for v in window.family(channel)}
            for ident in idents - {""}:
                by_guide.setdefault(ident, []).append(channel)
        others = guide.others
        path, shift, now = guide.path, window.guide_shift, time.time()
        self.asking = True

        def work():
            rows = list(sport.read(path, source, now - 36 * 3600, now + 7 * DAY))
            for other in others:
                rows += [(f"{other}~{row[0]}", *row[1:]) for row in sport.read(path, other, now - 36 * 3600, now + 7 * DAY)]
            return sport.find(rows, by_guide, lines, shift)

        def done(events, error):
            if self.stamp is not stamp:
                return
            self.asking = False
            if error:
                self.stamp = None
            self.events = events or []
            if window.mode == "sport":
                window._fill_categories()
                self.refresh()
        window._run(f"sport {id(stamp)}", work, done)
        self.refresh()

    # --- Ce qui est montré ---
    def current(self):
        """À venir ou en cours. Les chaînes sans horaire viennent à la fin."""
        now = time.time()
        return sorted((e for e in self.events if (not e.start or e.stop > now) and (self.again.isChecked() or not e.again)),
                      key=lambda e: (e.general, not e.start, not e.said, e.day, not e.live(now), not self.mine(e) if e.live(now) else False, e.start,
                                     not self.mine(e), -len(e.shows)))

    def mine(self, event):
        return followed(self.window.store.teams, event.sport, event.sides)

    def fits(self, event, view):
        now = time.time()
        if view in sport.NAMES:
            return event.sport == view
        if view == self.WEEK:
            return True
        if view == self.TEAMS:
            return self.mine(event)
        if view == self.LIVE:
            return event.live(now)
        if event.general:
            return False
        midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        # Un combat à 4 h du matin appartient à la soirée de la veille.
        second, third = (int((midnight + timedelta(days=n)).timestamp()) + 5 * 3600 for n in (1, 2))
        if not event.start and event.day:                 # le nom donne le jour, pas une heure sûre
            days = round((event.day - midnight.timestamp()) / DAY)
            return days == {self.TODAY: 0, self.TOMORROW: 1}[view] if view != self.SOON else days in (0, 1)
        if view == self.SOON:
            return event.start < now + DAY if event.start else event.sport == "combat"      # une chaîne prend souvent ce nom peu avant
        return 0 < event.start < second if view == self.TODAY else second <= event.start < third

    def entries(self):
        events = self.current()
        count = lambda view: sum(self.fits(e, view) for e in events) or None
        rows = [(tr("En direct"), self.LIVE, count(self.LIVE)), (tr("Direct et 24 h à venir"), self.SOON, count(self.SOON)),
                (tr("Aujourd'hui"), self.TODAY, count(self.TODAY)), (tr("Demain"), self.TOMORROW, count(self.TOMORROW)),
                (tr("Toute la semaine"), self.WEEK, count(self.WEEK))]
        found = Counter(e.sport for e in events)
        if found:
            rows.append((tr("Par sport"), None, None))
            order = ["foot", "combat"] + [k for k in sport.NAMES if k not in ("foot", "combat")]
            rows += [(sport.NAMES[k], k, found[k]) for k in order if found[k]]
        rows += [(tr("Suivi et classements"), None, None), (tr("Mes équipes"), self.TEAMS, count(self.TEAMS)),
                 (tr("Calendrier"), self.CALENDAR, None), (tr("Classements"), self.TABLES, None)]
        return rows

    def choose(self, view):
        self.view = view
        self.refresh()
        self.wall.scrollToTop()

    def _fix(self):
        if self.view == self.TEAMS:
            self.follow()
        else:
            self.window.open_settings(tr("Guide TV"))

    # --- Équipes suivies ---
    def known_teams(self):
        """Noms vus dans le calendrier et dans le guide."""
        found = {}
        for f in self.calendar.fixtures.values():
            for team in (f.home, f.away):
                found.setdefault((sport.tokens(team.name), "foot"), (team.name, team.full, "foot"))
        for event in self.events:
            for side in event.sides:
                found.setdefault((sport.tokens(side), event.sport), (side, "", event.sport))
        return sorted(found.values(), key=lambda k: fold(k[0]))

    def toggle_team(self, name, full="", kind=""):
        store = self.window.store
        gone = [t for t in store.teams if followed([t], kind or t.get("sport", ""), (name, full))]
        store.teams = [t for t in store.teams if t not in gone]
        if not gone:
            store.teams.append({"name": name, "full": full, "sport": kind})
        self.window.save_library()
        self.window._fill_categories()
        self.refresh()
        self.tables.list.viewport().update()

    def follow(self):
        self.calendar.load()
        FollowDialog(self).exec()

    def show_match(self, fixture, event):
        """Depuis le calendrier : la rencontre du guide, ou ce qu'on en sait."""
        if not event:
            state = fixture.start + 2 * 3600
            event = sport.Event("foot", f"{fixture.home.name} – {fixture.away.name}", (fixture.home.name, fixture.away.name),
                                fixture.competition, fixture.start, state)
        self.show_event(event, fixture)

    def refresh(self):
        special = {self.CALENDAR: self.calendar, self.TABLES: self.tables}.get(self.view)
        self.tools.setVisible(not special)
        if special:
            self.pages.setCurrentWidget(special)
            if special is self.calendar:
                self.calendar.load()
                self.calendar.refresh()
            else:
                self.tables.open()
            return
        self.fix.setText(tr("★  Suivre une équipe") if self.view == self.TEAMS else tr("Choisir un guide TV"))
        events = [e for e in self.current() if self.fits(e, self.view)]
        if self.view != self.WEEK:   # le foot, puis les combats, puis le reste ; dans chaque sport, les rediffusions après
            events.sort(key=lambda e: ({"foot": 0, "combat": 1}.get(e.sport, 2), e.general, e.again))
        words = fold(self.search.text()).split()
        if words:                    # la recherche porte sur toute la semaine
            text = lambda e: fold(" ".join((e.title, e.competition, sport.NAMES.get(e.sport, ""),
                                            *(c.name for c, _, _ in e.shows))))
            events = [e for e in self.current() if all(w in text(e) for w in words)]
        if [id(e) for e in events] != [id(e) for e in self.model.rows]:
            self.model.show(events)
        self.wall.viewport().update()
        self.count.setText(tr("{0} rencontre{1}").format(len(events), 's' if len(events) > 1 else '') if events else "")
        self.pages.setCurrentIndex(0 if events else 1)
        if events:
            return
        known = bool(self.window.guide.ids)
        self.fix.setVisible(bool(self.window.loaded_source) and not known and not self.asking)
        if self.view == self.TEAMS and not words:
            self.fix.setVisible(True)
            text = tr("Aucun match de tes équipes dans ton guide pour les 7 jours à venir.") if self.window.store.teams else \
                tr("Suis une équipe ou un combattant : ses rencontres et leurs chaînes seront ici.")
        elif not self.window.loaded_source:
            text = tr("Ajoute d'abord une source, avec le bouton en haut à gauche.")
        elif self.asking:
            text = tr("Recherche des matchs et des combats dans ton guide…")
        elif not known:
            text = tr("L'onglet Sport lit ton guide TV, mais cette source n'en a pas encore. Tu peux en choisir un gratuit.")
        elif words:
            text = tr("Rien à ce nom cette semaine.")
        elif self.view == self.LIVE:
            text = tr("Aucune rencontre reconnue en direct. Regarde « Direct et 24 h à venir ».")
        else:
            text = tr("Aucune rencontre reconnue ici dans ton guide.")
        self.empty.setText(text)

    def new_minute(self):
        self.open()

    def show_event(self, event, fixture=None):
        if not fixture and event.sport == "foot":
            fixture = next((f for f in self.calendar.fixtures.values() if f.is_event(event)), None)
        card = EventCard(self.window, event, fixture)
        if card.exec() == QDialog.DialogCode.Accepted and card.chosen:
            self.window.open_channel(card.chosen)
