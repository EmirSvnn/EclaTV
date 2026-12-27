"""Fenêtre principale."""
from __future__ import annotations

import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime
from heapq import nlargest
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import (QAbstractListModel, QEvent, QKeyCombination, QModelIndex, QObject, QPoint, QRect,
                            QRunnable, QSize, Qt, QStandardPaths, QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QColor, QCursor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter,
                           QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QFileDialog,
                               QFormLayout, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton,
                               QSlider, QSplitter, QStackedWidget, QStyle, QStyledItemDelegate,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

from eclatv.i18n import colon, comma, tr
from eclatv import share
from eclatv.categories_view import Categories, arrange, country
from eclatv.moves import ClickSlider, Mover
from eclatv.names import clean_channel, clean_group
from eclatv.news import News, since
from eclatv.share import Share
from eclatv.tracks_view import text_place, wide
from eclatv import APP_NAME, VERSION, catalog, mix, discover, formats, jellyfin, passages, replay, sources, stalker, subtitles
from eclatv.discover import Rows
from eclatv.epg import Guide, backup_country
from eclatv.guide_view import GuidePanel, ProgrammeCard, clock
from eclatv.meta import Info, Meta
from eclatv.models import Channel, Source, fold
from eclatv.multi_view import MOST, MultiPage
from eclatv.phone import PhoneDialog
from eclatv.player import Blend, Player
from eclatv.profiles import Manage, ask_code, badge, choose_at_start
from eclatv.qualities import (QUALITIES, SEPARATOR, QualityDialog, base_name, choose, families, labels, quality,
                              raw)
from eclatv.scores import Scores, followed
from eclatv.settings import Settings
from eclatv.sport_view import SportPage
from eclatv.subtitle_view import SearchDialog, SyncDialog
from eclatv.store import Store
from eclatv import theme
from eclatv.health import Health
from eclatv.home_view import HomePage
from eclatv.pictures import Pictures as Logos
from eclatv.scenery import Backdrop
from eclatv import extras, motion, pictures, update
from eclatv.timeshift import LATE, Relay
from eclatv.theme import LINE, MINT, ON, RAISED, SOFT, STYLE, TEXT, icon, two_tone
from eclatv.transfers import (ACTIVE, DONE, SCHEDULED, WAITING, Item, Transfers, ending)
from eclatv.videos_view import PlanDialog, VideosPage, when, weight
from eclatv.vod_view import VodPage

# --- Tâches de fond -------------------------------------------------------

class _Signals(QObject):
    done = Signal(object, object, object)     # tâche, résultat, erreur


class Task(QRunnable):
    def __init__(self, work):
        super().__init__()
        self.work, self.signals = work, _Signals()
        self.setAutoDelete(False)

    def run(self):
        try:
            result, error = self.work(), None
        except sources.SourceError as caught:
            result, error = None, caught
        except Exception as caught:   # le détail peut contenir une adresse : on ne montre que le type
            result, error = None, sources.SourceError(tr("Erreur imprévue ({0}).").format(type(caught).__name__))
        try:
            self.signals.done.emit(self, result, error)
        except RuntimeError:          # la fenêtre vient d'être fermée
            pass


# --- Liste des chaînes ----------------------------------------------------

class ChannelModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list[Channel] = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        channel = self.rows[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            return channel.name
        if role == Qt.ItemDataRole.UserRole:
            return channel
        return None

    def flags(self, index):
        return super().flags(index) | (Qt.ItemFlag.ItemIsDragEnabled if index.isValid() else Qt.ItemFlag.ItemIsDropEnabled)

    def supportedDropActions(self):
        return Qt.DropAction.CopyAction

    def show(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()


class ChannelDelegate(QStyledItemDelegate):
    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def sizeHint(self, option, index):
        return QSize(200, 68)

    def star_rect(self, rect):
        return QRect(rect.right() - 42, rect.top() + 18, 32, 32)

    def paint(self, p, option, index):
        channel: Channel = index.data(Qt.ItemDataRole.UserRole)
        playing = self.window.is_playing(channel)
        selected = option.state & QStyle.StateFlag.State_Selected
        hover = option.state & QStyle.StateFlag.State_MouseOver
        box = option.rect.adjusted(6, 2, -6, -2)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if selected or hover or playing:
            p.setPen(QPen(QColor(MINT)) if selected and option.state & QStyle.StateFlag.State_HasFocus
                     else Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 30 if playing else 20))
            p.drawRoundedRect(box, 14, 14)
        if playing:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(MINT))
            p.drawRoundedRect(box.left(), box.top() + 16, 4, box.height() - 32, 2, 2)
        logo_box = QRect(box.left() + 12, box.top() + 10, 44, 44)
        logo = self.window.logo_of(channel)
        if logo:
            size = logo.deviceIndependentSize().toSize()
            p.drawPixmap(logo_box.center().x() - size.width() // 2 + 1,
                         logo_box.center().y() - size.height() // 2 + 1, logo)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(RAISED))
            p.drawRoundedRect(logo_box, 12, 12)
            p.setPen(QColor(SOFT))
            p.drawText(logo_box, Qt.AlignmentFlag.AlignCenter,
                       next((c for c in channel.name if c.isalnum()), "?").upper())
        left, width = logo_box.right() + 13, box.width() - 118
        font = QFont(option.font)
        font.setWeight(QFont.Weight.DemiBold if playing else QFont.Weight.Medium)
        p.setFont(font)
        p.setPen(QColor(MINT if playing else TEXT))
        p.drawText(QRect(left, box.top() + 10, width, 22), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(
                       f"{channel.number}   {channel.name}" if channel.number
                       and self.window.store.settings["numbers"] else channel.name, Qt.TextElideMode.ElideRight, width))
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.Normal)
        p.setFont(font)
        p.setPen(QColor(SOFT))
        programme = self.window.now_on(channel)
        under = programme.title if programme else tr("En lecture") if playing else channel.group
        p.drawText(QRect(left, box.top() + 31, width, 18), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(under, Qt.TextElideMode.ElideRight, width))
        if programme:
            line = QRect(left, box.top() + 54, width, 3)
            p.fillRect(line, QColor(LINE))
            done = (time.time() - programme.start) / (programme.stop - programme.start)
            line.setWidth(int(width * min(1, max(0, done))))
            p.fillRect(line, QColor(MINT))
        favorite = self.window.is_favorite(channel)
        if favorite or hover or selected:
            self.window.stars[favorite].paint(p, self.star_rect(option.rect).adjusted(6, 6, -6, -6))
        p.restore()

    def editorEvent(self, event, model, option, index):
        if event.type() == QEvent.Type.MouseButtonRelease \
                and event.button() == Qt.MouseButton.LeftButton \
                and self.star_rect(option.rect).contains(event.position().toPoint()):
            self.window.toggle_favorite(index.data(Qt.ItemDataRole.UserRole))
            return True
        return False


# --- Ajouter une source ---------------------------------------------------

KINDS = ("xtream", "m3u", "stalker", "jellyfin")      # dans l'ordre des onglets


class AddSource(QDialog):
    def __init__(self, parent, source: Source | None = None):
        super().__init__(parent)
        self.edited = source
        self.result_value = None
        self.setWindowTitle(tr("Modifier la source") if source else tr("Ajouter une source"))
        self.setMinimumWidth(500)
        self.tabs = QTabWidget()
        self.name = QLineEdit(placeholderText=tr("Facultatif, par exemple : Maison"))
        self.server = QLineEdit(placeholderText=tr("http://serveur:port"))
        self.user = QLineEdit()
        self.password = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        show = QCheckBox(tr("Afficher le mot de passe"))
        show.toggled.connect(lambda on: self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        self.link = QLineEdit(placeholderText=tr("https://… ou un fichier .m3u"))
        browse = QPushButton(tr("Choisir un fichier…"), autoDefault=False)
        browse.clicked.connect(self._browse)

        xtream, form = QWidget(), QFormLayout()
        xtream.setLayout(form)
        form.addRow(tr("Serveur"), self.server)
        form.addRow(tr("Identifiant"), self.user)
        form.addRow(tr("Mot de passe"), self.password)
        form.addRow("", show)
        m3u, form2 = QWidget(), QFormLayout()
        m3u.setLayout(form2)
        form2.addRow(tr("Lien M3U"), self.link)
        form2.addRow("", browse)
        portal, form3 = QWidget(), QFormLayout()
        portal.setLayout(form3)
        self.portal = QLineEdit(placeholderText=tr("http://serveur:port/c/"))
        self.mac = QLineEdit(placeholderText="00:1A:79:…")
        form3.addRow(tr("Adresse du portail"), self.portal)
        form3.addRow(tr("Adresse MAC"), self.mac)
        home, form4 = QWidget(), QFormLayout()
        home.setLayout(form4)
        self.home = QLineEdit(placeholderText=tr("http://192.168.1.20:8096"))
        self.home_user = QLineEdit()
        self.home_password = QLineEdit(echoMode=QLineEdit.EchoMode.Password, placeholderText=tr("Vide si tu n'en as pas mis"))
        self.found = QLabel(objectName="soft", wordWrap=True, textFormat=Qt.TextFormat.PlainText)
        form4.addRow(tr("Adresse de Jellyfin"), self.home)
        form4.addRow(tr("Identifiant"), self.home_user)
        form4.addRow(tr("Mot de passe"), self.home_password)
        form4.addRow("", self.found)
        for f in (form, form2, form3, form4):
            f.setContentsMargins(2, 16, 2, 4)
            f.setVerticalSpacing(11)
            f.setHorizontalSpacing(14)
        for f, box in ((form, self.server), (form, self.user), (form, self.password),
                       (form2, self.link), (form3, self.portal), (form3, self.mac),
                       (form4, self.home), (form4, self.home_user), (form4, self.home_password)):
            f.labelForField(box).setMinimumHeight(38)
        self.tabs.addTab(xtream, tr("Codes Xtream"))
        self.tabs.addTab(m3u, tr("Liste M3U"))
        self.tabs.addTab(portal, tr("Portail Stalker"))
        self.tabs.addTab(home, "Jellyfin")
        self.tabs.currentChanged.connect(self._look_home)

        intro = QLabel(tr("{0} ne fournit aucune chaîne. Entre les codes ou le lien donnés par ton fournisseur.").format(APP_NAME), objectName="soft", wordWrap=True)
        self.message = QLabel(objectName="error", wordWrap=True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.hide()
        self.ok = QPushButton(tr("Enregistrer", "settings") if source else tr("Ajouter"), objectName="main", default=True)
        self.ok.clicked.connect(lambda: self._submit())
        cancel = QPushButton(tr("Annuler"), autoDefault=False)
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        phone = QPushButton(tr("Depuis mon téléphone…"), autoDefault=False)
        phone.clicked.connect(self._phone)
        phone.setVisible(not source)
        buttons.addWidget(phone)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(self.ok)
        name_row = QFormLayout()
        name_row.setHorizontalSpacing(14)
        name_row.addRow(tr("Nom"), self.name)
        name_row.labelForField(self.name).setMinimumHeight(38)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        for item in (intro, self.tabs):
            layout.addWidget(item)
        layout.addLayout(name_row)
        layout.addWidget(self.message)
        layout.addLayout(buttons)
        if source:
            self.name.setText(source.name)
            place = KINDS.index(source.kind)
            self.tabs.setCurrentIndex(place)
            for i in range(len(KINDS)):
                self.tabs.setTabEnabled(i, i == place)
            (self.server, self.link, self.portal, self.home)[place].setText(source.url)
            (self.user, self.user, self.mac, self.home_user)[place].setText(source.username)
            (self.home_password if source.kind == "jellyfin" else self.password).setText(source.password)

    looking = None

    def _look_home(self):
        """Cherche Jellyfin sur le réseau de la maison, la première fois que son onglet s'ouvre."""
        if KINDS[self.tabs.currentIndex()] != "jellyfin" or self.looking or self.home.text():
            return
        self.found.setText(tr("Recherche de Jellyfin chez toi…"))
        self.looking = Task(jellyfin.discover)
        self.looking.signals.done.connect(self._home_found)
        QThreadPool.globalInstance().start(self.looking)

    def _home_found(self, _task, servers, _error):
        if not servers:
            return self.found.setText(tr("Aucun Jellyfin trouvé tout seul. Tape l'adresse affichée dans Jellyfin, et vérifie qu'il est lancé."))
        name, address = servers[0]
        if not self.home.text().strip():
            self.home.setText(address)
            self.name.setPlaceholderText(name)
        self.found.setText(tr("Trouvé : {0}").format(", ".join(f"{n} ({a})" for n, a in servers)))

    def _phone(self):
        dialog = PhoneDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.values:
            return
        given = dialog.values
        self.tabs.setCurrentIndex(KINDS.index(given["kind"]))
        for box, name in ((self.name, "name"), (self.server, "server"), (self.user, "user"), (self.password, "password"),
                          (self.link, "link"), (self.portal, "portal"), (self.mac, "mac"), (self.home, "jserver"),
                          (self.home_user, "juser"), (self.home_password, "jpassword")):
            box.setText(given[name])
        if given["kind"] == "m3u" and "://" not in given["link"]:      # jamais un fichier de ce PC demandé à distance
            return self._fail(tr("Le lien doit commencer par http:// ou https://."))
        self._submit()

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Choisir une liste"), "",
                                              tr("Listes M3U (*.m3u *.m3u8 *.gz);;Tous les fichiers (*)"))
        if path:
            self.link.setText(path)

    def _fail(self, text):
        self.message.setText(text)
        self.message.show()
        self.ok.setEnabled(True)
        self.ok.setText(tr("Réessayer"))

    def _submit(self, allow_bad=False):
        kind = KINDS[self.tabs.currentIndex()]
        xtream = kind == "xtream"
        own = kind == "jellyfin"
        address = {"xtream": self.server, "m3u": self.link, "stalker": self.portal, "jellyfin": self.home}[kind].text().strip()
        if not address or (own and not self.home_user.text().strip()) or (kind == "stalker" and not self.mac.text().strip()) or (xtream and not (self.user.text().strip() and self.password.text())):
            return self._fail(tr("Remplis tous les champs."))
        try:
            if own:
                address = jellyfin.normalize(address)
            default = sources.normalize_server(address).split("//")[1] if xtream else "Jellyfin" if own else \
                tr("Portail Stalker") if kind == "stalker" else tr("Liste M3U")
        except sources.SourceError as error:
            return self._fail(str(error))
        source = Source(self.name.text().strip() or default, kind, address,
                        self.user.text().strip() if xtream else self.home_user.text().strip() if own else self.mac.text().strip() if kind == "stalker" else "",
                        self.password.text() if xtream else self.home_password.text() if own else "", allow_bad)
        if self.edited:
            source.id, source.allowed = self.edited.id, self.edited.allowed
            source.guide_url = self.edited.guide_url
        self.message.hide()
        self.ok.setEnabled(False)
        self.ok.setText(tr("Vérification…"))
        self.task = Task(lambda: (source, *sources.load(source)))
        self.task.signals.done.connect(self._loaded)
        QThreadPool.globalInstance().start(self.task)

    def _loaded(self, _task, result, error):
        if not self.isVisible():
            return
        if isinstance(error, sources.BadCertificate):
            if ask_certificate(self, error):
                return self._submit(allow_bad=True)
            return self._fail(str(error))
        if error:
            return self._fail(str(error))
        self.result_value = result
        self.accept()


def ask_certificate(parent, error) -> bool:
    box = QMessageBox(QMessageBox.Icon.Warning, tr("Connexion non sûre"),
                      tr("{0}\n\nQuelqu'un sur le réseau pourrait lire tes identifiants. Ne continue que si tu fais confiance à ce serveur et à ce réseau.").format(error),
                      parent=parent)
    go = box.addButton(tr("Continuer quand même"), QMessageBox.ButtonRole.AcceptRole)
    back = box.addButton(tr("Annuler"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(back)
    box.exec()
    return box.clickedButton() is go


# --- Fenêtre --------------------------------------------------------------

class Timeline(QWidget):
    """La barre de lecture prévient quand elle apparaît ou disparaît."""

    def __init__(self, changed):
        super().__init__()
        self.changed = changed

    def showEvent(self, event):
        super().showEvent(event)
        self.changed()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.changed()


class Video(QWidget):
    double = Signal()

    def __init__(self):
        super().__init__(objectName="video")
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

    def mouseDoubleClickEvent(self, event):
        self.double.emit()


@dataclass
class Film:
    """Le film ou l'épisode en cours de lecture."""
    source_id: str
    key: str
    title: catalog.Title
    name: str
    episode: catalog.Episode | None = None
    episodes: list = field(default_factory=list)
    place: float = 0.0
    length: float = 0.0
    tries: int = 0
    over: bool = False
    video: Item | None = None      # lu depuis « Mes vidéos »
    search_name: str = ""          # pour chercher des sous-titres
    year: int = 0
    tmdb: int = 0
    intro: float | None = None     # où « Passer l'intro » vient d'être demandé
    intro_at: float = 0.0
    intro_done: bool = False
    tvdb: int = 0
    passages: list | None = None   # d'après TheIntroDB ; None : pas encore demandé
    skipped: set = field(default_factory=set)
    blend: Blend | None = None     # composé de plusieurs versions
    pairs: dict = field(default_factory=dict)      # « audio », « sous-titres » → clé du décalage à retenir

    @property
    def label(self):
        if self.video:
            return self.video.detail
        e = self.episode
        return tr("S{0}:É{1}").format(e.season, e.number) + (f"  ·  {e.name}" if e.name else "") if e else ""

    def following(self):
        if not self.episode:
            return None
        ids = [e.id for e in self.episodes]
        place = ids.index(self.episode.id) + 1 if self.episode.id in ids else len(ids)
        return self.episodes[place] if place < len(ids) else None


class Window(QMainWindow):
    ALL, FAVORITES, RECENTS = "\0toutes", "\0favoris", "\0recentes"

    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icon("app"))
        self.resize(1360, 800)
        self.setMinimumSize(980, 600)
        self.channels: list[Channel] = []        # ce que ce profil peut voir
        self.all_channels: list[Channel] = []
        self.parts: dict[str, list[Channel]] = {}     # source active → ses propres chaînes
        self.vod_parts, self.silent = {}, {}
        self.unlocked = False                    # code tapé : catégories verrouillées visibles
        self.search_keys: dict[str, str] = {}
        self.loaded_source = ""
        self.view = self.ALL
        self.jobs: dict[Task, tuple[str, object]] = {}     # tâche → (nom, suite)
        self.guide = Guide(store.folder / "guide.db")
        self.air: dict = {}
        self.show_replay: tuple | None = None              # (chaîne, émission) en replay
        self.replay_from = 0.0
        self.replay_tries = 0
        self.playing: tuple[str, Channel] | None = None
        pictures.FOLDER = store.folder / "images"
        pictures.workers().start(pictures.tidy)
        self.logos = Logos(self)
        self.stars = {True: icon("star-on", MINT), False: icon("star", SOFT)}
        self.posters = Logos(self, (300, 450), 260, 1)
        self.scenes = Logos(self, (1280, 720), 8, 1)
        self.faces = Logos(self, (185, 278), 120, 1)
        self.signs = Logos(self, (500, 220), 120, 1)       # titres dessinés
        sources.plain = stalker.resolver(store.source)
        self.player = Player(self, store.settings)
        self.player.relay = Relay()
        self.subtitles: dict[str, list] = {}      # film → [fichier, décalage], gardés après une reprise
        self.transfers = Transfers(store, self.video_folder)
        self.meta = Meta(store.folder / "fiches.db")
        self.share = Share(store)
        pool = QThreadPool.globalInstance()          # une demande qui attend son tour ne bloque pas les autres
        pool.setMaxThreadCount(max(10, pool.maxThreadCount()))
        self.scores = Scores(self.meta, lambda: store.football_key)
        self.crests = Logos(self, (56, 56), 500, 1)
        self.mode = "tv"                          # « tv », « film » ou « serie »
        self.titles: list[catalog.Title] = []
        self.titles_of = ""                       # source dont viennent ces titres
        self.vod_error = ""
        self.film: Film | None = None
        self.film_saved = 0.0
        self.countdown = 0
        self.old_tracks: set[int] = set()
        self.shift_timer = QTimer(self, singleShot=True, interval=350)
        self.shift_timer.timeout.connect(self._put_subtitles)
        self.next_timer = QTimer(self, interval=1000)
        self.next_timer.timeout.connect(self._count_down)

        self._build()
        self.player.attach(int(self.video.winId()))
        self.player.state.connect(self._player_state)
        self.health = Health(self)
        self.skip_bubble = motion.SkipBubble(self, tr("Passer l'intro"), self.skip_intro)
        self.match_bubble = motion.MatchBubble(self, self._watch_match, lambda: self.match_bubble.hide())
        self.match_bubble.close_button.setText(tr("Plus tard"))
        self.match_bubble.watch.setText(tr("Regarder"))
        self.number_bubble = motion.NumberBubble(self)
        self.number_timer = QTimer(self, singleShot=True, interval=1700)
        self.number_timer.timeout.connect(self._open_number)
        self.tap_timer = QTimer(self, singleShot=True)
        self.tap_timer.timeout.connect(self._land)
        self.player.stalled.connect(self.health.cut)
        self.player.unblended.connect(self._unblended)
        self.player.set_volume(store.volume)
        self._apply_settings()
        self.logos.ready.connect(self.list.viewport().update)
        self._shortcuts()
        self.mouse_place = QCursor.pos()
        self.mouse_time = time.monotonic()
        self.fullscreen_timer = QTimer(self, interval=150)
        self.fullscreen_timer.timeout.connect(self._watch_mouse)

        self.minute = QTimer(self, interval=30_000)
        self.minute.timeout.connect(self._new_minute)
        self.minute.start()
        self.clock = QTimer(self, interval=500)
        self.clock.timeout.connect(self._tick)
        self.transfer_timer = QTimer(self, interval=1000)
        self.transfer_timer.timeout.connect(self._transfer_tick)
        self.transfer_timer.start()
        self.refreshed: set[str] = set()
        self.told: set[str] = set()              # matchs déjà annoncés
        self.guide_tried: set[str] = set()

        self._show_source(store.current_source or (store.sources[0].id if store.sources else ""))
        QTimer.singleShot(0, self._first_messages)
        self.sync_timer = QTimer(self, interval=150_000)
        self.sync_timer.timeout.connect(self.sync)
        self.sync_timer.start()
        QTimer.singleShot(4000, self.sync)
        QTimer.singleShot(1500, self, self._show_news)
        if store.settings["updates"] and update.possible():
            QTimer.singleShot(8000, lambda: self.look_update())

    # --- Mises à jour ---
    def _show_news(self):
        """Une seule fois par version, et jamais par-dessus une vidéo ou une autre fenêtre."""
        seen = self.store.settings["seen"]
        if seen == VERSION:
            return
        if self.store.sources and (self.playing or self.multi.on or QApplication.activeModalWidget() or not self.isVisible()):
            QTimer.singleShot(3000, self, self._show_news)
            return
        self.store.settings["seen"] = VERSION
        self.save()
        if self.store.sources and (found := since(seen)):        # à la première installation, rien n'est nouveau
            News(self, found).open()

    fresh = None             # version trouvée, pas encore proposée

    def look_update(self, say=None):
        """« say » : demandé depuis les Réglages, la réponse s'affiche toujours."""
        def done(found, error):
            if say:
                try:
                    say(str(error) if error else tr("La version {0} est disponible.").format(found.version) if found else
                        tr("Tu as la dernière version ({0}).").format(VERSION.removesuffix(".0")))
                except RuntimeError:         # la fenêtre des Réglages est fermée
                    return
            if found and (say or found.version != self.store.settings["skipped"]):
                self.fresh = found
                self._offer_update(bool(say))
        self._run("mise à jour", update.look, done)

    def _offer_update(self, asked=False):
        """Jamais pendant une vidéo : la proposition attend qu'elle soit finie."""
        if not self.fresh or not asked and (self.playing or self.multi.on or QApplication.activeModalWidget() or not self.isVisible()):
            return
        found, self.fresh = self.fresh, None
        dialog = update.UpdateDialog(self, found)
        dialog.exec()
        if dialog.answer == "skip":
            self.store.settings["skipped"] = found.version
            self.save()
        elif isinstance(dialog.answer, Path):
            while modal := QApplication.activeModalWidget():      # les Réglages, d'où vient la demande
                modal.reject()
            QTimer.singleShot(0, lambda: self._install_update(dialog.answer))

    def _install_update(self, path):
        if not self.close():             # un enregistrement est prévu ou en cours, et l'on a choisi de rester
            return
        update.install(path)
        QApplication.quit()

    # --- Construction ---
    def _button(self, name, tip, action):
        button = QToolButton(objectName="flat", toolTip=tip, icon=icon(name))
        button.setAccessibleName(tip)
        button.setIconSize(QSize(22, 22))
        button.clicked.connect(action)
        return button

    def _tab(self, label, name=""):
        """Un onglet de la barre du haut ; avec « name », une icône."""
        button = QToolButton(objectName="tab", checkable=True, toolTip=label if name else "")
        button.setAccessibleName(label)
        if name:
            button.setIcon(two_tone(name))
            button.setIconSize(QSize(21, 21))
        else:
            button.setText(label)
        return button

    def _build(self):
        self.rail = QWidget(objectName="side")
        self.rail.setFixedHeight(66)
        bar = QGridLayout(self.rail)
        bar.setContentsMargins(20, 10, 20, 4)
        mark = QLabel(toolTip=f"{APP_NAME} {VERSION.removesuffix('.0')}")
        mark.setPixmap(theme.mark(34))
        brand = QHBoxLayout()
        brand.setSpacing(10)
        brand.addWidget(mark)
        brand.addWidget(QLabel(theme.wordmark(), objectName="brand"))
        brand.addStretch()
        tabs, tools = QFrame(objectName="pill"), QFrame(objectName="pill")
        middle, right = QHBoxLayout(tabs), QHBoxLayout(tools)
        for row in (middle, right):
            row.setContentsMargins(5, 4, 5, 4)
            row.setSpacing(2)
        self.mode_buttons = {}
        for mode, label in (("home", tr("Accueil")), ("tv", "TV"), ("guide", tr("Guide")), ("film", tr("Films")),
                            ("serie", tr("Séries")), ("sport", tr("Sport"))):
            button = self._tab(label)
            if mode == "guide":
                self.guide_button = button
                button.clicked.connect(self.toggle_guide)
            else:
                self.mode_buttons[mode] = button
                button.clicked.connect(lambda _=False, m=mode: self.show_mode(m))
            middle.addWidget(button)
        videos = self.mode_buttons["videos"] = self._tab(tr("Mes vidéos"), "videos")
        videos.clicked.connect(lambda: self.show_mode("videos"))
        right.addWidget(videos)
        settings = self._tab(tr("Réglages"), "settings")
        settings.setCheckable(False)
        settings.clicked.connect(lambda: self.open_settings())
        right.addWidget(settings)
        self.profile_button = QToolButton(objectName="tab", toolTip=tr("Changer de profil"),
                                          popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        self.profile_button.setStyleSheet("padding: 3px;")
        self.profile_button.setIconSize(QSize(30, 30))
        self.profile_menu = QMenu(self)
        self.profile_menu.aboutToShow.connect(self._fill_profile_menu)
        self.profile_button.setMenu(self.profile_menu)
        right.addWidget(self.profile_button)
        end = QHBoxLayout()
        end.addStretch()
        end.addWidget(tools)
        bar.addLayout(brand, 0, 0)
        bar.addWidget(tabs, 0, 1)
        bar.addLayout(end, 0, 2)
        bar.setColumnStretch(0, 1)
        bar.setColumnStretch(2, 1)
        self._show_profile()

        self.side = QWidget(objectName="side")
        side = QVBoxLayout(self.side)
        side.setContentsMargins(12, 22, 6, 16)
        side.setSpacing(12)
        self.heading = QLabel("TV", objectName="brand")
        self.heading.setContentsMargins(10, 0, 0, 0)
        side.addWidget(self.heading)
        self.source_button = QToolButton(popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        self.source_button.setSizePolicy(self.source_button.sizePolicy().horizontalPolicy().Expanding,
                                         self.source_button.sizePolicy().verticalPolicy())
        self.source_menu = QMenu(self)
        self.source_menu.aboutToShow.connect(self._fill_source_menu)
        self.source_button.setMenu(self.source_menu)
        side.addWidget(self.source_button)
        self.categories = QListWidget()
        self.categories.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.categories.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.categories.currentItemChanged.connect(self._category_changed)
        self.categories.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.categories.customContextMenuRequested.connect(self._category_menu)
        self.category_mover = Mover(self.categories, self._own_category, self._move_category)
        side.addWidget(self.categories, 1)
        self.info = QLabel(objectName="soft", wordWrap=True)
        side.addWidget(self.info)

        self.panel = QWidget(objectName="list")
        panel = QVBoxLayout(self.panel)
        panel.setContentsMargins(8, 22, 8, 8)
        panel.setSpacing(10)
        self.search = QLineEdit(placeholderText=tr("Rechercher une chaîne"), clearButtonEnabled=True)
        self.search_timer = QTimer(self, singleShot=True, interval=120)
        self.search_timer.timeout.connect(self.refresh_list)
        self.search.textChanged.connect(lambda: self.search_timer.start())
        self.search.returnPressed.connect(self._play_first)
        search_row = QHBoxLayout()
        search_row.setContentsMargins(6, 0, 10, 0)
        search_row.addWidget(self.search)
        panel.addLayout(search_row)
        self.count = QLabel(objectName="soft")
        self.count.setContentsMargins(8, 0, 0, 0)
        panel.addWidget(self.count)
        self.model = ChannelModel(self)
        self.list = QListView(uniformItemSizes=True, mouseTracking=True)
        self.list.setModel(self.model)
        self.list.setItemDelegate(ChannelDelegate(self))
        self.channel_mover = Mover(self.list, lambda row: bool(self._sortable()), self._move_channel)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.doubleClicked.connect(lambda i: self.open_channel(i.data(Qt.ItemDataRole.UserRole)))
        self.list.clicked.connect(self._clicked)
        self.list.installEventFilter(self)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._channel_menu)
        self.empty = QLabel(objectName="soft", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.empty.setMargin(24)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.list)
        self.pages.addWidget(self.empty)
        panel.addWidget(self.pages, 1)

        self.stage = QWidget(objectName="stage")
        stage = QVBoxLayout(self.stage)
        stage.setContentsMargins(0, 0, 0, 0)
        stage.setSpacing(0)
        self.video = Video()
        self.video.double.connect(self.toggle_fullscreen)
        self.status = QWidget(objectName="status")
        status = QVBoxLayout(self.status)
        status.addStretch()
        self.status_title = QLabel(objectName="title", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.status_text = QLabel(objectName="soft", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.status_button = QPushButton(objectName="main")
        self.status_button.clicked.connect(self._status_action)
        status.addWidget(self.status_title)
        status.addWidget(self.status_text)
        status.addSpacing(8)
        status.addWidget(self.status_button, 0, Qt.AlignmentFlag.AlignCenter)
        status.addStretch()
        self.screen_stack = QStackedWidget()
        self.screen_stack.addWidget(self.status)
        self.screen_stack.addWidget(self.video)
        self.multi = MultiPage(self.store.settings, Video)
        self.multi.tune(self._tune)
        self.multi.changed.connect(self._multi_changed)
        self.multi.alone.connect(self._multi_alone)
        self.multi.emptied.connect(lambda: self._leave_multi(True))
        self.screen_stack.addWidget(self.multi)
        self.guide_panel = GuidePanel(self)
        self.guide_panel.hide()
        self.guide_panel.grid.chosen.connect(self._programme)
        self.guide_panel.search.textChanged.connect(self.search.setText)
        self.search.textChanged.connect(self.guide_panel.search.setText)
        self.halves = QSplitter(Qt.Orientation.Vertical, childrenCollapsible=False)
        self.halves.addWidget(self.screen_stack)
        self.halves.addWidget(self.guide_panel)
        self.screen_stack.setMinimumHeight(170)
        stage.addWidget(self.halves, 1)
        stage.addWidget(self._build_bar())

        self.vod_search_timer = QTimer(self, singleShot=True, interval=150)
        self.vod = VodPage(self, self.posters, self.faces)
        self.vod_search_timer.timeout.connect(self.vod.refresh)
        self.vod.hide()
        self.videos = VideosPage(self)
        self.videos.hide()
        self.sport = SportPage(self)
        self.sport.hide()
        self.home = HomePage(self)
        self.home.hide()
        self.splitter = QSplitter()
        for widget in (self.side, self.panel, self.stage, self.vod, self.videos, self.sport, self.home):
            self.splitter.addWidget(widget)
        self.splitter.setSizes([214, 330, 760, 1120, 1120, 1120, 1260])
        self.splitter.setStretchFactor(6, 1)
        self.splitter.setStretchFactor(5, 1)
        self.splitter.setStretchFactor(4, 1)
        self.splitter.setStretchFactor(3, 1)
        self.splitter.setStretchFactor(2, 1)
        self.splitter.setChildrenCollapsible(False)
        self.side.setMinimumWidth(190)
        self.panel.setMinimumWidth(260)
        self.stage.setMinimumWidth(480)
        backdrop = Backdrop()
        across = QVBoxLayout(backdrop)
        across.setContentsMargins(0, 0, 0, 0)
        across.setSpacing(0)
        across.addWidget(self.rail)
        across.addWidget(self.splitter, 1)
        self.setCentralWidget(backdrop)

    def _build_bar(self):
        self.bar = QWidget(objectName="bar")
        column = QVBoxLayout(self.bar)
        column.setContentsMargins(18, 9, 18, 13)
        column.setSpacing(2)
        self.timeline = Timeline(self._arrows)
        line = QHBoxLayout(self.timeline)
        line.setContentsMargins(4, 4, 4, 0)
        self.time_now, self.time_end = QLabel(objectName="soft"), QLabel(objectName="soft")
        self.seek = ClickSlider(Qt.Orientation.Horizontal, accessibleName=tr("Position dans la vidéo"))
        self.seek.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.seek.sliderMoved.connect(lambda v: self.time_now.setText(self._length(v)))
        self.seek.sliderReleased.connect(lambda: self._seek(self.seek.value()))
        live = self.live_button = QPushButton(tr("Revenir au direct"))
        live.clicked.connect(self._leave_video)
        line.addWidget(self._button("back", tr("Reculer (←)"), lambda: self._tap(-1)))
        line.addWidget(self._button("ahead", tr("Avancer (→)"), lambda: self._tap(1)))
        for widget in (self.time_now, self.seek, self.time_end, live):
            line.addWidget(widget, 1 if widget is self.seek else 0)
        self.timeline.hide()
        column.addWidget(self.timeline)
        row = QHBoxLayout()
        column.addLayout(row)
        row.setSpacing(1)
        self.play_button = self._button("play", tr("Lecture ou pause (Espace)"), self._play_pause)
        self.play_button.setObjectName("bigplay")
        self.play_button.setFixedSize(46, 46)
        self.play_button.setIcon(icon("play", ON))
        self.stop_button = self._button("stop", tr("Arrêter"), self._stop)
        up = self._button("up", tr("Chaîne précédente (Page haut)"), lambda: self.zap(-1))
        down = self._button("down", tr("Chaîne suivante (Page bas)"), lambda: self.zap(1))
        self.now = QLabel(objectName="title")
        self.now.setTextFormat(Qt.TextFormat.PlainText)
        self.now.setSizePolicy(self.now.sizePolicy().horizontalPolicy().Ignored,
                               self.now.sizePolicy().verticalPolicy())
        self.star_button = self._button("star", tr("Ajouter aux favoris (F2)"), self._star_playing)
        self.tracks_button = self._button("tracks", tr("Audio et sous-titres"), self._tracks_menu)
        self.mute_button = self._button("sound", tr("Couper le son (M)"), self.toggle_mute)
        self.volume = ClickSlider(Qt.Orientation.Horizontal, maximum=max(100, self.store.settings["volume_max"]),
                              value=self.store.volume)
        self.volume.setFixedWidth(72)
        self.volume.setAccessibleName(tr("Volume"))
        self.volume.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.volume.valueChanged.connect(self._volume_changed)
        self.full_button = self._button("full", tr("Plein écran (F)"), self.toggle_fullscreen)
        for widget in (self.play_button, self.stop_button, up, down):
            row.addWidget(widget)
        row.addSpacing(8)
        self.now_text = QLabel(objectName="soft", textFormat=Qt.TextFormat.PlainText)
        self.now_text.setSizePolicy(self.now.sizePolicy())
        self.now_text.hide()
        titles = QHBoxLayout()
        titles.setContentsMargins(4, 2, 4, 4)
        titles.setSpacing(14)
        titles.addWidget(self.now, 4)
        titles.addWidget(self.now_text, 5)
        self.format_label = QLabel(objectName="format", textFormat=Qt.TextFormat.PlainText)
        self.format_label.setToolTip(tr("Le vrai format, lu dans la vidéo"))
        self.format_label.hide()
        titles.addWidget(self.format_label)
        column.insertLayout(0, titles)
        row.addStretch(1)
        self.restart_button = self._button("restart", tr("Revoir l'émission depuis le début"), self._restart)
        self.restart_button.hide()
        row.addWidget(self.restart_button)
        self.skip_button = QPushButton(tr("Passer l'intro"), toolTip=tr("Avance d'une durée fixe, à choisir dans les Réglages"))
        self.skip_button.clicked.connect(
            self.skip_intro)
        self.next_button = QPushButton(tr("Épisode suivant"))
        self.next_button.clicked.connect(lambda: self._episode_step(1))
        for button in (self.skip_button, self.next_button):
            button.hide()
            row.addWidget(button)
        self.record_button = self._button("record", tr("Enregistrer (R)"), self._record_menu)
        row.addWidget(self.record_button)
        self.multi_button = self._button("multi", tr("Multi-écran (X)"), self.toggle_multi)
        row.addWidget(self.multi_button)
        self.voice_button = QPushButton(self._voices_name(self.store.settings["voices"]), checkable=True, checked=bool(self.store.settings["voices"]),
                                        toolTip=tr("Monte les voix et baisse la musique (V)"))
        self.voice_button.setStyleSheet("padding: 8px 9px;")
        self.voice_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.voice_button.clicked.connect(lambda on: self.set_voices(1 if on else 0))
        row.addWidget(self.voice_button)
        self.quality_button = QPushButton(toolTip=tr("Changer de qualité"))
        self.quality_button.setStyleSheet("padding: 8px 9px;")
        self.quality_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.quality_button.clicked.connect(self._quality_menu)
        self.quality_button.hide()
        row.addWidget(self.quality_button)
        for widget in (self.star_button, self.tracks_button, self.mute_button, self.volume,
                       self.full_button):
            row.addWidget(widget)
        self.volume_timer = QTimer(self, singleShot=True, interval=800)
        self.volume_timer.timeout.connect(self.save)
        self.muted = False
        return self.bar

    def _shortcuts(self):
        def on(keys, action, while_typing=False):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(action)
            if not while_typing:
                self.letter_shortcuts.append(shortcut)
        self.letter_shortcuts: list[QShortcut] = []
        self.arrow_shortcuts: list[QShortcut] = []
        for key, way in ((Qt.Key.Key_Left, -1), (Qt.Key.Key_Right, 1)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda w=way: self._tap(w))
            self.arrow_shortcuts.append(shortcut)
        self._arrows()
        on("Space", self._play_pause)
        on("F", self.toggle_fullscreen)
        on("M", self.toggle_mute)
        on("+", lambda: self.volume.setValue(self.volume.value() + 5))
        on("-", lambda: self.volume.setValue(self.volume.value() - 5))
        on("G", self.toggle_guide)
        on("R", self._record_menu)
        on("X", self.toggle_multi)
        on("Ctrl+Left", lambda: self._jump(-1), True)
        on("Ctrl+Right", lambda: self._jump(1), True)
        on("Ctrl+Shift+Left", lambda: self._jump(-1, "jump_long"), True)
        on("Ctrl+Shift+Right", lambda: self._jump(1, "jump_long"), True)
        on("T", self.toggle_mini)
        on("I", self._show_facts)
        on("C", self.health.toggle)
        on("V", lambda: self.set_voices(0 if self.store.settings["voices"] else 1))
        on("F11", self.toggle_fullscreen, True)
        on("F2", self._star_playing, True)
        on("PgDown", lambda: self.zap(1), True)
        on("PgUp", lambda: self.zap(-1), True)
        on("Ctrl+F", self._focus_search, True)
        on("Escape", self._escape, True)
        on("Backspace", self.previous_channel)
        for digit in range(10):
            on(str(digit), lambda d=digit: self._digit(d))
            on(QKeyCombination(Qt.KeyboardModifier.KeypadModifier, Qt.Key(Qt.Key.Key_0 + digit)), lambda d=digit: self._digit(d))
        # Dans la recherche, ces touches doivent écrire, pas commander le lecteur.
        QApplication.instance().focusChanged.connect(self._typing)

    def _typing(self, _old, new):
        for shortcut in self.letter_shortcuts:
            shortcut.setEnabled(not isinstance(new, QLineEdit))
        self._arrows(new)

    def _first_messages(self):
        if self.store.warning:
            QMessageBox.warning(self, APP_NAME, self.store.warning)
        self._idle_status()
        if self.store.settings["resume"] and self.store.recents:
            known = self._known()
            if self.store.recents[0] in known:
                self.play(self.usual(known[self.store.recents[0]]))
        if self.mode == "tv" and not self.playing:
            self.show_mode(self.store.settings["start_page"] if self.store.sources else "home")

    # --- Affichage ---
    def _layout(self):
        """Montre les zones utiles, selon l'onglet, le guide, la vidéo et le plein écran."""
        full, guide = self.isFullScreen() or self.entering or self.mini, self.guide_panel.isVisibleTo(self.stage)
        browsing = self.mode != "tv" and not self.film
        self.rail.setVisible(not full)
        self.side.setVisible(not full and not self.film and self.mode != "home")
        self.home.setVisible(browsing and not full and self.mode == "home")
        self.vod.setVisible(browsing and not full and self.mode in ("film", "serie"))
        self.videos.setVisible(browsing and not full and self.mode == "videos")
        self.sport.setVisible(browsing and not full and self.mode == "sport")
        self.stage.setVisible(not browsing or full)
        self.panel.setVisible(self.mode == "tv" and not full and not guide)
        self.guide_button.setChecked(guide)
        for mode, button in self.mode_buttons.items():
            button.setChecked(mode == self.mode and not guide)
        self.heading.setText({"tv": tr("Guide TV") if guide else "TV", "film": tr("Films"), "serie": tr("Séries"),
                              "sport": tr("Sport")}.get(
            self.mode, tr("Mes vidéos")))

    entering = False

    def show_mode(self, mode):
        if self.film or (mode != "tv" and (self.playing or self.multi.on)):
            self._stop()
        if mode != "tv" and self.guide_panel.isVisibleTo(self.stage):
            self.guide_panel.hide()
        self.mode = mode
        self._layout()
        if mode == "tv":
            self._fill_categories()
            self._idle_status()
        elif mode == "videos":
            self._fill_categories()
            self.videos.refresh()
        elif mode == "sport":
            self._fill_categories()
            self.sport.open()
        else:
            self._open_catalog()

    # --- Accueil ---
    def open_title(self, title, play=False):
        """Depuis l'accueil : ouvre la fiche, et lance le film si demandé."""
        self.show_mode(title.kind)
        self.vod.open(title)
        if play:
            self.vod.sheet._play(False)

    def ask_heroes(self, titles, hero=None, brief=False):
        """Cherche l'image, le résumé et la note des titres à la une, ou d'un titre survolé (« brief ») :
        OMDb limite ses demandes par jour, il attend alors l'ouverture de la fiche."""
        source_id = self.loaded_source
        keys = self.store.tmdb_key, "" if brief else self.store.omdb_key
        hero, source = hero or self.home.hero, self.store.source(source_id)
        if not source:
            return
        copy = Source(**source.to_dict())
        for title in titles:
            place = self.vod.key(title)
            if place in hero.infos and (hero.infos[place].tmdb or not keys[0]):
                continue
            fix = self.store.fixes.get(place)
            name, year = catalog.clean(fix or title.name)
            year, tmdb = (year, 0) if fix else (year or title.year, title.tmdb)

            def done(info, error, place=place):
                if info and self.loaded_source == source_id:
                    hero.infos[place] = info
                    hero.refresh()

            def work(title=title, name=name, year=year, tmdb=tmdb):
                info = self.meta.lookup(title.kind, name, year, tmdb, *keys)
                if not info.tmdb and self.source_of(title).kind == "xtream":      # sans clé : ce que dit la source
                    own = mix.details(copy, title)
                    info = Info(year=own.year, plot=own.plot, genres=own.genres, backdrop=own.backdrop,
                                minutes=own.seconds // 60)
                return info
            self._run(f"à la une {id(hero)} {place}", work, done)

    # --- Accueil des films et des séries ---
    shelves: dict = {}        # sorte → (titres, bibliothèque, rangées, clé, heure)

    def _open_shelves(self):
        """Calcule les rangées : d'abord avec l'abonnement, puis avec TMDB si une clé est donnée."""
        kind, titles, key = self.vod.kind, self.vod.titles, self.store.tmdb_key
        known = self.shelves.get(kind)
        if known and known[0] == [t.id for t in titles] and known[3] == key and time.time() - known[4] < 6 * 3600:
            self.vod.rows = known[2]
            return
        self.vod.rows = known[2] if known and known[0] == [t.id for t in titles] else Rows()
        if not titles:
            return
        stamp = self._stamp = object()

        def first():
            library = discover.Library(titles)
            return library, discover.local(library, kind)

        def ready(result, error):
            if not result or self._stamp is not stamp:
                return
            library, rows = result
            self.shelves = {**self.shelves, kind: ([t.id for t in titles], library, rows, key, time.time())}
            self.vod.show_rows(rows)
            self._fill_categories()
            if key:
                self._run(f"tendances {id(stamp)}", lambda: discover.online(library, self.meta, kind, key), more)

        def more(rows, error):
            if self._stamp is not stamp or kind not in self.shelves:
                return
            ids, library, own, _, _ = self.shelves[kind]
            if error:           # réessaiera à la prochaine ouverture
                self.shelves = {k: v for k, v in self.shelves.items() if k != kind}
                self.vod.showcase.tell(str(error))
                return
            rows.fresh, rows.genres = own.fresh, own.genres
            for name in ("best", "year"):       # trop peu reconnus : on complète avec l'abonnement
                found = getattr(rows, name)
                if len(found) < 12:
                    marks = {t.id for t in found}
                    setattr(rows, name, found + [t for t in getattr(own, name) if t.id not in marks])
            self.shelves = {**self.shelves, kind: (ids, library, rows, key, time.time())}
            self.vod.showcase.tell("")
            self.vod.show_rows(rows)
            self._fill_categories()

            def themed(found, _error):
                if found and self._stamp is stamp and kind in self.shelves:
                    self.shelves[kind][2].daily = found
                    self.vod.show_rows(self.shelves[kind][2])
            self._run(f"thèmes {id(stamp)}", lambda: extras.daily(library, self.meta, kind, key), themed)
        self._run(f"rangées {id(stamp)}", first, ready)

    def ask_genre(self, number):
        kind, key, known = self.vod.kind, self.store.tmdb_key, self.shelves.get(self.vod.kind)
        if not key or not known:
            return

        def done(titles, error):
            if titles and self.vod.kind == kind and self.shelves.get(kind, (0, 0))[1] is known[1]:
                self.vod.fill_genre(number, titles)
        if isinstance(number, str) and number.startswith("t:"):
            self._run(f"thème {kind} {number}", lambda: extras.theme_titles(known[1], self.meta, kind, key, number[2:]), done)
        elif isinstance(number, int):
            self._run(f"genre {kind} {number}", lambda: discover.genre(known[1], self.meta, kind, key, number), done)

    def ask_sagas(self):
        """Une fois par ouverture : une quarantaine de petites demandes, gardées un mois."""
        key, known = self.store.tmdb_key, self.shelves.get("film")
        if not key or not known or known[2].sagas is not None:
            return

        def done(found, error):
            if self.shelves.get("film", (0, 0))[1] is known[1]:
                self.shelves["film"][2].sagas = found or []
                self.vod.show_rows(self.shelves["film"][2]) if self.vod.kind == "film" else None
        self._run("sagas", lambda: extras.sagas(known[1], self.meta, key), done)

    def ask_saga(self, title, number):
        """Les autres films de la même saga, présents dans la source."""
        source_id, key, known = self.loaded_source, self.store.tmdb_key, self.shelves.get("film")
        mine = [t for t in self.titles if t.kind == "film" and self.allowed(t.kind, t.group)]

        def done(found, _error):
            if found and self._same_sheet(title, source_id):
                self.vod.sheet.show_saga(found)
        self._run(f"saga {title.id} {time.monotonic()}",
                  lambda: extras.saga(known[1] if known else discover.Library(mine), self.meta, key, number), done)

    tops = ("", 0.0, None)       # source, heure, (films, séries)

    def ask_tops(self):
        """Le Top 10 de l'accueil. Les titres de la dernière fois s'affichent en attendant."""
        source_id, key, titles = self.loaded_source, self.store.tmdb_key, self.titles
        if not key or not titles or self.tops[0] == source_id and time.time() - self.tops[1] < 6 * 3600:
            return
        self.tops = (source_id, time.time(), self.tops[2] if self.tops[0] == source_id else None)
        libraries = {k: v[1] for k, v in self.shelves.items()}

        def work():
            mine = self.permitted()
            found = []
            for kind, what in (("film", "movie"), ("serie", "tv")):
                wanted = self.meta.ranking(f"/trending/{what}/week", key, 5, .5)
                library = libraries.get(kind) or discover.Library(discover.likely([t for t in mine if t.kind == kind], wanted))
                found.append(library.matched(wanted)[:10])
            return found

        def done(found, _error):
            if self.loaded_source == source_id:
                self.tops = (source_id, time.time() if found else 0.0, found)
                if self.mode == "home":
                    self.home.refresh()
        self._run(f"top {source_id}", work, done)

    # --- Titres proches, « Pour toi » et nouveaux épisodes ---
    def _library(self, kind):
        """Une fonction à appeler hors de l'interface : le rangement des titres de cette sorte."""
        if known := self.shelves.get(kind):
            return lambda: known[1]
        mine = self.permitted(kind)
        return lambda: discover.Library(mine)

    def ask_close(self, title, number):
        source_id, key, library = self.loaded_source, self.store.tmdb_key, self._library(title.kind)

        def done(found, _error):
            if found and self._same_sheet(title, source_id):
                self.vod.sheet.show_close([t for t in found if self.allowed(t.kind, t.group)])
        self._run(f"proches {title.id} {time.monotonic()}", lambda: discover.similar(library(), self.meta, key, title, number), done)

    chosen: dict = {}        # (source, profil, sorte) → (signe, titres)

    def picks(self) -> dict:
        return {k: rows for (source, who, k), (_, rows) in self.chosen.items() if (source, who) == (self.loaded_source, self.store.profile.id)}

    def ask_picks(self, kind):
        """« Pour toi », recalculé quand ce que tu regardes change."""
        store, key, known = self.store, self.store.tmdb_key, self.known_titles()
        if not key or not self.titles or self.titles_of != self.loaded_source:
            return
        latest = {}
        for name, saved in store.progress.items():
            if not saved.get("hide") and (saved.get("s") or saved["seen"] or saved["p"] > 600):
                owner = saved.get("s") or name
                latest[owner] = max(latest.get(owner, 0), saved["t"])
        watched = [known[k] for k in sorted(latest, key=lambda k: -latest[k]) if k in known and known[k].kind == kind]
        liked = [known[k] for k in store.my_list if k in known and known[k].kind == kind]
        place, sign = (self.loaded_source, store.profile.id, kind), ([t.id for t in watched[:7]], [t.id for t in liked[:5]], len(self.titles))
        before = self.chosen.get(place, (None, []))
        if before[0] == sign:
            return
        self.chosen = {**self.chosen, place: (sign, before[1] if watched or liked else [])}
        if not watched and not liked:
            return
        library = self._library(kind)

        def done(found, error):
            now = self.chosen.get(place, (None, []))
            if now[0] != sign:
                return
            if error:                      # réessaiera à la prochaine ouverture
                self.chosen = {k: v for k, v in self.chosen.items() if k != place}
                return
            self.chosen[place] = sign, found
            if found != now[1] and place[:2] == (self.loaded_source, self.store.profile.id):
                self._refresh_rows()
        self._run(f"pour toi {place} {time.monotonic()}", lambda: discover.for_you(library(), self.meta, key, kind, watched[:60], liked), done)

    def _refresh_rows(self):
        if self.mode == "home":
            self.home.refresh()
        elif self.mode in ("film", "serie") and self.vod.view == self.vod.HOME and not self.vod.stack.currentIndex():
            self.vod.refresh()

    def new_episodes(self, title) -> int:
        return self.store.followed.get(f"{self.loaded_source}:serie:{title.id}", {}).get("new", 0) if title.kind == "serie" else 0

    def followed(self) -> list:
        """Les séries de « Ma liste » et celles que tu regardes."""
        known = self.known_titles()
        mine = [known[k] for k in self.store.my_list if k in known] + self.vod.resumed_among(known)
        return list({t.id: t for t in mine if t.kind == "serie"}.values())[:60]

    def titles_with_news(self) -> list:
        return [t for t in self.followed() if self.new_episodes(t)]

    def know_episodes(self, title, episodes):
        """La fiche est ouverte : tout ce qui s'y trouve est connu."""
        table, key = self.store.followed, f"{self.loaded_source}:serie:{title.id}"
        now = {"n": len(episodes), "at": title.added, "new": 0}
        if episodes and table.get(key) != now:
            table.pop(key, None)
            table[key] = now
            for old in list(table)[:-400]:
                del table[old]
            self.save_library()

    looked: dict = {}        # source et profil → dernière recherche

    def ask_news(self):
        source, profile = self.store.source(self.loaded_source), self.store.profile
        if not source or self.titles_of != source.id:
            return
        rows, table = [t for t in self.followed() if self.source_of(t).kind != "m3u"], self.store.followed      # une liste M3U devrait être relue en entier
        place = source.id, profile.id, tuple(sorted(t.id for t in rows))
        if not rows or time.time() - self.looked.get(place, 0) < 3600:
            return
        self.looked = {place: time.time()}
        dated = lambda t: self.source_of(t).kind == "xtream"
        due = [t for t in rows if not (old := table.get(f"{source.id}:serie:{t.id}")) or not dated(t) or t.added > old.get("at", 0)][:12]
        copy = Source(**source.to_dict())

        def work():
            found = {}
            for title in due:
                try:
                    found[title.id] = title.added, len(mix.details(copy, title).episodes)
                except sources.SourceError:
                    continue
            return found

        def done(found, _error):
            if not found or self.store.profile is not profile:
                return
            for number, (at, many) in found.items():
                key = f"{source.id}:serie:{number}"
                old = self.store.followed.get(key)
                self.store.followed[key] = {"n": old["n"] if old else many, "at": at, "new": max(0, many - old["n"]) if old else 0}
            self.save_library()
            if self.loaded_source == source.id:
                self._refresh_rows()
        if due:
            self._run(f"nouveaux épisodes {place[:2]}", work, done)

    def resume_menu(self, title, at):
        """Clic droit dans « Reprendre »."""
        menu, key = QMenu(self), self.vod.key(title)
        menu.addAction(tr("Voir la fiche"), lambda: self.open_title(title))
        menu.addAction(tr("Retirer de « Reprendre »"), lambda: self.forget_resume(key))
        mine = key in self.store.my_list
        menu.addAction(tr("Retirer de ma liste") if mine else tr("Ajouter à ma liste"), lambda: self._list_title(key))
        menu.exec(at)

    def forget_resume(self, key):
        self.store.unmark(key)
        self.save_library()
        self._refresh_rows()

    def _list_title(self, key):
        mine = self.store.my_list
        mine.remove(key) if key in mine else mine.insert(0, key)
        self.save_library()
        self._refresh_rows()

    # --- Synchronisation ---
    syncing = False

    def sync(self, say=None):
        """Va voir chaque télé reliée, l'une après l'autre."""
        peers = dict(self.share.peers)
        if not peers or self.syncing:
            if say:
                say(tr("Aucune télé reliée.") if not peers else tr("Synchronisation déjà en cours."))
            return
        self.syncing = True
        self.share.collect()
        self.share.save()
        packet, me = self.share.packet(), self.share.me

        def work():
            found, last = {}, None
            for ident, peer in peers.items():
                try:
                    found[ident] = share.exchange(me, ident, peer, packet)
                except sources.SourceError as error:
                    last = error
            return found, last

        def done(result, error):
            self.syncing = False
            found, last = result or ({}, error)
            changed = looks = 0
            if found:
                self.share.collect()                  # ce que tu as fait pendant l'échange
                for ident, (state, address) in found.items():
                    self.share.merge(state)
                    if ident in self.share.peers:
                        self.share.peers[ident].update(ip=address, quand=round(time.time() * 1000))
                try:
                    changed, looks = self.share.apply()
                except OSError:
                    self.info.setText(tr("Reprises non enregistrées : disque plein ou protégé ?"))
            if changed:
                self._shared(looks)
            if say:
                say(tr("C'est à jour.") if found and not last else str(last or error))
        self._run("synchronisation", work, done)

    def _shared(self, looks):
        self._fav_size = -1
        if self.film:
            return
        if looks:
            self._refilter()
        elif self.mode == "tv":
            self.refresh_list()
        else:
            self._refresh_rows()
        if self.vod.sheet.title and self.vod.stack.currentIndex() == 1:
            self.vod.sheet.refresh()

    def restored(self):
        """Une sauvegarde vient d'être reprise."""
        self._apply_settings()
        self._show_profile()
        self.shelves, self.chosen = {}, {}
        self._show_source(self.store.current_source)
        source = self.store.source(self.loaded_source)
        if source and not source.updated_at:
            self.update_source(quiet=True)
        self.show_mode("home")

    def pick_category(self, view):
        """Choisit une ligne de la colonne de gauche, comme un clic."""
        for row in range(self.categories.count()):
            if self.categories.item(row).data(Qt.ItemDataRole.UserRole) == view:
                self.categories.setCurrentRow(row)
                return

    # --- Films et séries ---
    def _open_catalog(self):
        source = self.store.source(self.loaded_source)
        sign = tuple(s.id for s in self.active_sources())
        if self._titles_stale():
            self.titles, self.vod_parts = [], {}
            self.titles_of, self.titles_mix = self.loaded_source, sign
            self.vod_error = ""
            ready = [s.id for s in self.active_sources() if s.vod_at]
            if source and ready:

                def work():
                    return {i: self._mixed(i, catalog.unpack(self.store.load_titles(i))) for i in ready}

                def done(result, error):
                    if self.titles_mix == sign:
                        self.vod_parts = {**(result or {}), **self.vod_parts}
                        self._join_titles()
                        self._show_catalog()
                        self._refresh_catalog()
                self._run(f"ouverture films {sign}", work, done)
                self._show_catalog()
                return
        self._show_catalog()
        self._refresh_catalog()

    titles_mix: tuple = ()
    vod_parts: dict = {}         # source → ses films et séries

    def _titles_stale(self):
        sign = tuple(s.id for s in self.active_sources())
        return self.titles_of != self.loaded_source or self.titles_mix != sign and (len(sign) > 1 or bool(self.titles_mix))

    def _mixed(self, source_id, rows):
        return rows if source_id == self.loaded_source else mix.wrap(source_id, rows)

    def _join_titles(self):
        self.titles = [t for s in self.active_sources() for t in self.vod_parts.get(s.id, [])]
        self.doubles = set()
        if self.store.mixed:                 # une seule affiche ; l'autre version reste proposée sur la fiche
            named = lambda t: (t.kind, *(lambda c: (fold(c[0]), c[1] or t.year))(catalog.clean(t.name)))
            mine = self.vod_parts.get(self.loaded_source, [])
            known, numbers = set(map(named, mine)), {(t.kind, t.tmdb) for t in mine if t.tmdb}
            self.doubles = {(t.kind, t.id) for i in self.store.mixed for t in self.vod_parts.get(i, [])
                            if t.tmdb and (t.kind, t.tmdb) in numbers or named(t) in known}

    doubles: set = set()

    def _show_catalog(self):
        if self.mode == "home":
            self.home.refresh()
        elif self.mode in ("film", "serie"):
            titles = self.permitted(self.mode)
            self.vod.show_kind(self.mode, titles, self._open_shelves)
            self._fill_categories()

    def _refresh_catalog(self):
        if self.vod_error:
            return
        manual = self.store.settings["refresh"] == "jamais"
        for source in self.active_sources():
            if not source.vod_at or not self.titles or (not manual and time.time() - source.vod_at > 86400):
                self.update_catalog(quiet=True, source=source)

    def update_catalog(self, quiet=False, source=None):
        """Sans « source » : toutes celles qui sont actives."""
        if source is None:
            for one in self.active_sources():
                self.update_catalog(quiet, one)
            return
        copy = Source(**source.to_dict())

        def work():
            titles = catalog.load(copy)
            self.store.save_titles(copy.id, catalog.pack(titles))
            return titles

        def done(result, error):
            current = self.store.source(source.id)
            if not current:
                (self.store.folder / f"films-{source.id}.bin").unlink(missing_ok=True)
                return
            if not error:
                current.vod_at = time.time()
                self.save()
            if source.id in self.titles_mix or self.titles_of == source.id:
                self.vod_error = str(error) if error and not self.titles else ""
                browsing = self.vod.stack.currentIndex() == 0
                if result is not None:
                    self.vod_parts[source.id] = self._mixed(source.id, result)
                    self._join_titles()
                if browsing or not result:
                    self._show_catalog()       # une fiche ouverte n'est pas fermée sous les yeux
                if error and not quiet:
                    QMessageBox.warning(self, tr("Mise à jour impossible"), f"{current.name}\n\n{error}" if self.store.mixed else str(error))
        if self._run(f"films {source.id}", work, done):
            self.vod_error = ""
            if not self.titles:
                self._show_catalog()

    def vod_message(self):
        if not self.loaded_source:
            return tr("Ajoute d'abord une source, avec le bouton en haut à gauche.")
        if self.vod_error:
            return tr("{0}\nMenu de la source › Mettre à jour les films et séries.").format(self.vod_error)
        if any("films" in name for name, _ in self.jobs.values()):
            return tr("Chargement des films et séries…")
        return tr("Cette source ne contient pas de films.") if self.mode == "film" \
            else tr("Cette source ne contient pas de séries.")

    def _same_sheet(self, title, source_id):
        return self.loaded_source == source_id and self.vod.sheet.title is title

    def ask_details(self, title):
        source = self.store.source(self.loaded_source)
        if not source:
            return
        copy = Source(**source.to_dict())
        self._stop_probe()
        self.ask_versions(title)
        if title.kind == "film":
            self.ask_format(title, title.url)

        def done(result, error):
            if self._same_sheet(title, copy.id):
                if not self.store.tmdb_key:
                    self.ask_close(title, 0)
                self.vod.sheet.fill(details=result or catalog.Details(
                    plot=tr("La source n'a pas donné la fiche : {0}").format(error) if error else ""))
                self.ask_info(title, result)
                episode = self.vod.sheet.next_up() if title.kind == "serie" else None
                if episode:
                    self.ask_format(title, episode.url)
        # Les fiches se suivent vite : le nom unique évite d'en ignorer une.
        self._run(f"détails {title.id} {time.monotonic()}", lambda: mix.details(copy, title), done)

    def ask_info(self, title, details):
        source_id = self.loaded_source
        fix = self.store.fixes.get(self.vod.key(title))
        name, year = catalog.clean(fix or title.name)
        tmdb = 0
        if not fix:
            year = year or title.year or (details.year if details else 0)
            tmdb = title.tmdb or (details.tmdb if details else 0)
        keys = self.store.tmdb_key, self.store.omdb_key

        def done(info, error):
            if self._same_sheet(title, source_id):
                sheet = self.vod.sheet
                sheet.fill(info=info)
                if not sheet.close_titles.model.rows:
                    self.ask_close(title, info.tmdb if info else 0)
                if title.kind == "serie" and sheet.episodes:
                    sheet._season_changed()
        self._run(f"fiche {title.id} {time.monotonic()}",
                  lambda: self.meta.lookup(title.kind, name, year, tmdb, *keys), done)

    def ask_person(self, who):
        key, source_id = self.store.tmdb_key, self.loaded_source
        mine = [t for t in self.titles if self.allowed(t.kind, t.group)]

        def work():
            person = self.meta.person(who[3], key)
            shelves = {k: discover.Library([t for t in mine if t.kind == k]) for k in ("film", "serie")}
            found, seen = [], set()
            for kind, row in person.roles:
                title = shelves[kind].find(row)
                if title and (kind, title.id) not in seen:
                    seen.add((kind, title.id))
                    found.append(title)
            return person, found

        def done(result, error):
            if self.loaded_source == source_id and self.vod.person.who is who:
                self.vod.person.fill(*(result or (None, [])), error)
        self._run(f"acteur {who[3]}", work, done)

    probes: dict[str, formats.Format] = {}      # adresse → ce que contient la vidéo
    probing = None                              # connexion ouverte pour lire une fiche

    def ask_versions(self, title):
        """Les autres versions du même titre, puis les langues de celle-ci."""
        source_id, titles = self.loaded_source, self.titles
        mine = [t for t in titles if t.kind == title.kind]

        def work():
            if self._shelf[0] is not titles or self._shelf[1] != title.kind:
                self._shelf = titles, title.kind, discover.Library(mine)
            return self._shelf[2].versions(title)

        def done(found, _error):
            if found and self._same_sheet(title, source_id):
                self.vod.sheet.every = [t for t in found if self.allowed(t.kind, t.group)]
                self.vod.sheet.show_versions([t for t in found if self.allowed(t.kind, t.group)][:12])
        self._run(f"versions {title.id} {time.monotonic()}", work, done)

    _shelf = (None, "", None)

    def ask_format(self, title, url):
        """Lit le début de la vidéo, si l'abonnement a une connexion libre."""
        source, source_id = self.source_of(title), self.loaded_source
        if url in self.probes:
            return self.vod.sheet.show_format(self.probes[url])
        if not self.store.settings["probe"] or not source or not url.startswith(("http://", "https://", "stalker://", "jellyfin://")):
            return
        turn = self._probe_turn = self._probe_turn + 1

        def free():
            return turn == self._probe_turn and not self.line_busy(source.id)

        def work():
            time.sleep(0.6)                     # on ne lit rien si la fiche n'est que survolée
            return formats.probe(sources.plain(url), source.allow_bad_certificate, opened=opened) if free() else None

        def opened(response):
            self.probing = response
            if turn != self._probe_turn:
                raise sources.SourceError("")

        def done(found, _error):
            if turn == self._probe_turn:
                self.probing = None
            if found and (found.video or found.sounds or found.size):
                self.probes[url] = found
                if self._same_sheet(title, source_id):
                    self.vod.sheet.show_format(found)
        self._run(f"format {url}", work, done)

    _probe_turn = 0

    def line_busy(self, source_id):
        """Toutes les connexions de l'abonnement servent-elles déjà ?"""
        busy = len(self.transfers.recording_now(source_id)) + sum(
            i.state == ACTIVE and not i.recording and i.source_id == source_id for i in self.transfers.items) + (self.playing_source() == source_id)
        return busy >= self.transfers.limit(source_id)

    # --- Sources mélangées ---
    def active_sources(self) -> list:
        """La principale, puis celles qui s'y ajoutent."""
        first = self.store.source(self.loaded_source)
        return [first, *(s for i in self.store.mixed if (s := self.store.source(i)))] if first else []

    def source_of(self, item):
        """La source d'une chaîne ou d'un titre."""
        return self.store.source(mix.of(item.id) or self.loaded_source)

    def playing_source(self) -> str:
        return (mix.of(self.playing[1].id) or self.playing[0]) if self.playing else ""

    def play_tracks(self, one, kind, code, name, at):
        """Lance cette version avec la piste choisie ; sans piste, cherche ses sous-titres en ligne."""
        key = f"{self.loaded_source}:ep:{one.episode.id}" if one.episode else self.vod.key(one.title)
        self.wanted[key] = (kind, wide(code)) if code else ("", "")
        if one.episode:
            self.wanted[one.title.id] = self.wanted[key]
        self.play_film(one.title, one.episode, one.episodes, name, at=self.store.resume_at(key) or at or 0)
        film = self.film
        if not kind and film and film.key == key:
            QTimer.singleShot(2500, self, lambda: self.film is film and self._search_subtitles())

    wanted: dict[str, tuple] = {}

    def _stop_probe(self):
        """La lecture passe avant : la connexion lui est rendue tout de suite."""
        self._probe_turn += 1
        response, self.probing = self.probing, None
        if response is not None:
            try:
                response.fp.raw._sock.shutdown(2)
            except (AttributeError, OSError):
                pass

    def ask_season(self, title, tmdb, number):
        key, source_id = self.store.tmdb_key, self.loaded_source

        def done(result, error):
            if result and self._same_sheet(title, source_id):
                self.vod.sheet.fill_season(number, result)
        self._run(f"saison {title.id} {number}", lambda: self.meta.season(tmdb, number, key), done)

    # --- Lecture d'un film ou d'un épisode ---
    def play_blend(self, one, blend, pairs, name, at):
        """Un film composé : l'image de « one », le son et les sous-titres d'ailleurs."""
        for key in (one.title.id if one.episode else "", f"{self.loaded_source}:ep:{one.episode.id}" if one.episode else self.vod.key(one.title)):
            self.wanted.pop(key, None)
        self.play_film(one.title, one.episode, one.episodes, name, at=at, blend=blend, pairs=pairs)

    def _unblended(self):
        if self.film and self.film.blend:
            self._toast(tr("Le son ou les sous-titres de l'autre version ne répondent pas. Il faut peut-être une connexion de plus."))

    def play_film(self, title, episode, episodes, name, restart=False, at=None, blend=None, pairs=None):
        if not self.player.available:
            QMessageBox.warning(self, APP_NAME, tr("VLC 64 bits est nécessaire pour lire les vidéos."))
            return
        key = f"{self.loaded_source}:ep:{episode.id}" if episode else self.vod.key(title)
        self._stop_probe()
        kept = self.transfers.find(key)
        local = kept and kept.state == DONE and Path(kept.path).exists()
        url = kept.path if local else episode.url if episode else title.url
        if not local and (not catalog.allowed(url) or not self._room_to_play(self.source_of(title).id)):
            return
        key = f"{self.loaded_source}:ep:{episode.id}" if episode else self.vod.key(title)
        start = at if at is not None else 0 if restart else self.store.resume_at(key)
        again = self.film if self.film and self.film.key == key else None
        tries = again.tries if again else 0
        if again and not blend:
            blend, pairs = again.blend, again.pairs
        self._leave_replay()
        self.film = Film(self.loaded_source, key, title, name, episode, episodes, start, tries=tries, blend=blend, pairs=pairs or {})
        self._know_film(self.film)
        self._start_film(url, start, tr("Retour à la fiche"))

    def _know_film(self, film):
        """Ce qu'il faut pour chercher ses sous-titres."""
        sheet = self.vod.sheet
        info = sheet.info if sheet.title and sheet.title.id == film.title.id and sheet.title.kind == film.title.kind else None
        name, year = catalog.clean(self.store.fixes.get(self.vod.key(film.title)) or film.title.name)
        film.search_name = (info and info.title) or name
        film.year = (info and info.year) or year or film.title.year
        film.tmdb = (info and info.tmdb) or film.title.tmdb
        film.tvdb = (info and info.tvdb) or 0

    def play_video(self, item, at=None):
        """Lit une vidéo de « Mes vidéos », même pendant qu'elle s'enregistre."""
        if not self.player.available:
            QMessageBox.warning(self, APP_NAME, tr("VLC 64 bits est nécessaire pour lire les vidéos."))
            return
        if not item.file.exists():
            QMessageBox.warning(self, APP_NAME, tr("Le fichier n'est plus là. Il a peut-être été déplacé, "
                                "ou son disque est débranché."))
            return
        key = item.ref if not item.recording and item.ref else f"video:{item.id}"
        start = at if at is not None else self.store.resume_at(key)
        tries = self.film.tries if self.film and self.film.key == key else 0
        self._leave_replay()
        title = catalog.Title(item.id, "video", item.title)
        self.film = Film("", key, title, item.title, place=start, tries=tries, video=item)
        self._start_film(str(item.file), start, tr("Retour à mes vidéos"))

    def _start_film(self, url, start, back):
        name, key = self.film.name, self.film.key
        self.playing = (self.film.source_id, Channel(key, name, url))
        self.now.setText(name)
        self.setWindowTitle(f"{name} – {APP_NAME}")
        self.live_button.setText(back)
        self.seek.setRange(0, 0)
        self.time_now.setText(self._length(start))
        self.time_end.setText("")
        self.timeline.show()
        self.next_button.setVisible(bool(self.film.following()))
        self._layout()
        self.clock.start()
        self.player.wanted = self.wanted.get(key) or self.wanted.get(self.film.title.id if self.film.episode else "", ("", ""))      # et pour l'épisode suivant
        if self.player.wanted[0] == "texts":
            self.player.wanted_text = text_place(self.store.tracks.get(key), self.player.wanted[1])
        self.player.blend = self.film.blend
        self.player.play(self.playing[1], film=True, start=start)
        self._update_star()
        self._now_line()

    def _film_tick(self):
        film = self.film
        film.place = self.player.position() or film.place
        film.length = self.player.length() or film.length
        if film.length and self.seek.maximum() != int(film.length):
            self.seek.setRange(0, int(film.length))
            self.time_end.setText(self._length(film.length))
        if not self.seek.isSliderDown():
            self.seek.setValue(int(film.place))
            self.time_now.setText(self._length(film.place))
        if film.place > self.player.start + 30:
            film.tries = 0
        self.skip_button.setVisible(bool(film.episode) and film.place < 600
                                   and bool(self.store.settings["intro_skip"]))
        if time.monotonic() - self.film_saved > 15:
            self._save_film()

        self._watch_intro(film)

    # --- « Passer l'intro » : retenu pour chaque série ---
    def _intro_key(self, film):
        return f"{film.source_id}:serie:{film.title.id}"

    def skip_intro(self):
        film = self.film
        if film and (found := self._passage(film)):
            return found[2]()
        if not film or not film.episode:
            return
        here = self.player.position() or film.place
        known = self.store.intros.get(self._intro_key(film))
        film.intro, film.intro_at, film.intro_done = here, time.monotonic(), True
        self.skip_bubble.hide()
        self._seek(here + (known[1] if known else self.store.settings["intro_skip"] or 85))

    def _learn_intro(self, film, place):
        """Un saut dans les secondes qui suivent corrige la durée retenue."""
        if film.intro is None or not film.episode:
            return
        if time.monotonic() - film.intro_at > 25:
            film.intro = None
            return
        film.intro_at, length = time.monotonic(), place - film.intro
        if 5 <= length <= 300:
            self.store.intros[self._intro_key(film)] = [round(film.intro), round(length)]
            self.save()

    # --- Ce que TheIntroDB sait de cette vidéo ---
    def _ask_passages(self, film):
        film.passages, settings = [], self.store.settings
        episode = film.episode
        if film.video or settings["intro_mode"] == settings["credits_mode"] == "non" or episode and not (episode.season and episode.number):
            return

        def done(found, error):
            if self.film is film and found:
                film.passages = found
        season, number, length = (episode.season, episode.number, film.length) if episode else (0, 0, film.length)
        self._run(f"passages {film.key}", lambda: passages.ask(self.meta, film.tmdb, film.tvdb, season, number, length), done)

    def _passage(self, film):
        """(passage, bouton, action, message, suite) de l'endroit où l'on est, ou None."""
        found = next((p for p in film.passages or [] if self.store.settings[passages.RULE[p.kind]] != "non" and p.start - 1 <= film.place < p.stop - 3), None)
        if not found:
            return None

        def leap():
            film.skipped.add(found)
            self.skip_bubble.hide()
            self._seek(found.stop)

        def onward():
            film.skipped.add(found)
            self.skip_bubble.hide()
            film.place = film.length
            self._save_film(finished=True)
            self._episode_step(1)
        if found.kind == "intro":
            return found, tr("Passer l'intro"), leap, tr("Intro passée"), False
        if found.kind == "recap":
            return found, tr("Passer le résumé"), leap, tr("Résumé passé"), False
        if film.length and found.stop > film.length - 45:
            return (found, tr("Épisode suivant"), onward, tr("Épisode suivant"), True) if film.following() else None
        return found, tr("Passer le générique"), leap, tr("Générique passé"), False

    def _watch_intro(self, film):
        if film.passages is None and film.length:
            self._ask_passages(film)
        here = self._passage(film) if self.last_state == "lecture" else None
        if here and self.store.settings[passages.RULE[here[0].kind]] == "auto" and here[0] not in film.skipped and not self.seek.isSliderDown() \
                and not self.tap_timer.isActive() and (not here[4] or self.store.settings["next_episode"]):
            self.number_bubble.number.setText(here[3])
            self.number_bubble.name.setText("")
            self.number_bubble.settle(self.stage, 1.8)
            return here[2]()
        if here:
            self.skip_bubble.button.setText(here[1])
            if not self.mini and not self.isMinimized():
                if not self.skip_bubble.isVisible():
                    self.skip_bubble.settle(self.video)
            return
        self.skip_bubble.button.setText(tr("Passer l'intro"))
        if any(p.kind == "intro" for p in film.passages or []):
            return self.skip_bubble.hide()
        known = self.store.intros.get(self._intro_key(film)) if film.episode and not film.intro_done and self.store.settings["intro_skip"] else None
        due = bool(known) and self.last_state == "lecture" and known[0] - 12 <= film.place < known[0] + known[1] - 4
        if due and not self.mini and not self.isMinimized():
            if not self.skip_bubble.isVisible():
                self.skip_bubble.settle(self.video)
        elif self.skip_bubble.isVisible():
            self.skip_bubble.hide()

    # --- Un match d'une équipe suivie va commencer ---
    match = None

    def _look_matches(self):
        if not self.store.settings["match_alert"] or not self.store.teams or not self.loaded_source:
            return
        self.sport.look()
        now = time.time()
        for event in self.sport.events:
            mark = f"{event.start // 1800}:{event.title}"
            if event.start and not event.again and event.shows and -60 <= event.start - now <= 600 and mark not in self.told \
                    and followed(self.store.teams, event.sport, event.sides):
                self.told.add(mark)
                self.match = event
                return self._announce(event.start, event.title, event.shows[0][0])

    def _announce(self, start, title, channel):
        minutes = max(0, round((start - time.time()) / 60))
        bubble = self.match_bubble
        bubble.when.setText(tr("Dans {0} min").format(minutes) if minutes else tr("Maintenant"))
        bubble.name.setText(title)
        bubble.where.setText(channel.name)
        bubble.settle(self, 30)
        QApplication.alert(self)

    # --- « Me prévenir » ---
    def reminder_of(self, channel, programme):
        return next((r for r in self.store.reminders if r["source"] == self.loaded_source and r["start"] == programme.start
                     and self.alias.get(r["id"], r["id"]) == self.alias.get(channel.id, channel.id)), None)

    def toggle_reminder(self, channel, programme):
        found = self.reminder_of(channel, programme)
        if found:
            self.store.reminders.remove(found)
        else:
            self.store.reminders.append({"source": self.loaded_source, "id": channel.id, "title": programme.title, "start": programme.start, "stop": programme.stop})
            minutes = self.store.settings["remind"]
            self._toast(tr("EclaTV te préviendra {0} min avant, s'il est ouvert.").format(minutes) if minutes else tr("EclaTV te préviendra au début, s'il est ouvert."))
        self.save_library()
        self.guide_panel.grid.viewport().update()

    def _look_reminders(self):
        if not self.store.reminders or self.match_bubble.isVisible():
            return
        now = time.time()
        self.store.reminders = [r for r in self.store.reminders if r.get("stop", 0) > now]
        due = next((r for r in self.store.reminders if r["source"] == self.loaded_source and r["start"] - self.store.settings["remind"] * 60 <= now), None)
        channel = due and next((c for c in self.channels if c.id == self.alias.get(due["id"], due["id"])), None)
        if channel:
            self.store.reminders.remove(due)
            self.save_library()
            self.match = SimpleNamespace(shows=[(channel,)])
            self._announce(due["start"], due["title"], channel)

    def _toast(self, text):
        self.number_bubble.number.setText("")
        self.number_bubble.name.setText(text)
        self.number_bubble.settle(self, 4)

    # --- Enregistrer à chaque diffusion ---
    def rule_of(self, channel, programme):
        return next((r for r in self.store.rules if r["source"] == self.loaded_source and fold(r["title"]) == fold(programme.title)
                     and self.alias.get(r["id"], r["id"]) == self.alias.get(channel.id, channel.id)), None)

    def toggle_rule(self, channel, programme):
        found = self.rule_of(channel, programme)
        if found:
            self.drop_rule(found)
            self._toast(tr("Cette émission n'est plus enregistrée à chaque fois."))
        else:
            self.store.rules.append({"source": self.loaded_source, "id": channel.id, "title": programme.title, "done": []})
            count = self._apply_rules()
            self._toast(tr("{0} diffusions programmées. EclaTV doit être ouvert à ces heures-là.").format(count) if count > 1
                        else tr("1 diffusion programmée. EclaTV doit être ouvert à cette heure-là.") if count
                        else tr("Noté. Les prochaines diffusions seront programmées."))
        self.save_library()
        self._transfer_tick()

    def drop_rule(self, rule):
        """Oublie l'émission, et ce qui était déjà programmé pour elle."""
        self.store.rules = [r for r in self.store.rules if r != rule]
        for item in [i for i in self.transfers.items if i.state == SCHEDULED and i.source_id == rule["source"] and fold(i.title) == fold(rule["title"])
                     and self.alias.get(i.channel, i.channel) == self.alias.get(rule["id"], rule["id"]) and i.start > time.time()]:
            self.transfers.remove(item)

    rules_at = 0.0

    def _apply_rules(self) -> int:
        """Programme les diffusions que le guide vient d'apprendre."""
        self.rules_at, now, count = time.monotonic(), time.time(), 0
        for rule in self.store.rules:
            channel = next((c for c in self.channels if c.id == self.alias.get(rule["id"], rule["id"])), None)
            if rule["source"] != self.loaded_source or not channel:
                continue
            rule["done"] = [t for t in rule.get("done", []) if t > now - 86400]
            shift, wanted = self.guide_shift, fold(rule["title"])
            for show in self.shifted(self.guide.between(self.guide.ident(channel), now - shift, now + 8 * 86400 - shift)):
                if fold(show.title) != wanted or show.start < now - 120 or any(abs(t - show.start) < 600 for t in rule["done"]):
                    continue
                target = replace(self.usual(channel), name=channel.name)
                if not any(self.transfers.find(self._ref(self.loaded_source, c, show.start)) for c in (channel, target, *self.family(channel))):
                    if not self.record_programme(target, show, quiet=True):
                        continue                   # plus de connexion à cette heure-là
                    count += 1
                rule["done"].append(show.start)
        if count:
            self.save_library()
        return count

    def _watch_match(self):
        self.match_bubble.hide()
        if self.match:
            self.open_channel(self.match.shows[0][0])

    # --- Images choisies ou manquantes ---
    def logo_of(self, channel):
        """Le logo de la source ; s'il manque ou ne marche pas, celui de la base publique."""
        if not self.store.settings["logos"]:
            return None
        if channel.logo and not self.logos.failed(channel.logo):
            return self.logos.get(channel.logo)
        spare = extras.spare_logo(channel.name, channel.group)
        return self.logos.get(spare) if spare else None

    def poster_of(self, title) -> str:
        return self.store.covers.get(f"{self.loaded_source}:{title.kind}:{title.id}") or title.poster

    def _save_film(self, finished=False):
        film = self.film
        self.film_saved = time.monotonic()
        if not film or film.over or (film.place < 30 and not finished):
            return
        seen = finished or bool(film.length and film.place > film.length * self.store.settings["seen_at"] / 100)
        series = f"{film.source_id}:serie:{film.title.id}" if film.episode else ""
        self.store.mark(film.key, film.place, film.length, seen, series)
        film.over = finished
        self.save_library()

    def save_library(self):
        try:
            self.store.save_library()
        except OSError:
            self.info.setText(tr("Reprises non enregistrées : disque plein ou protégé ?"))

    def _film_over(self):
        film = self.film
        film.place = self.player.position() or film.place
        if film.video and film.video.state == ACTIVE:
            self._save_film()
            self._status(tr("Tu as rattrapé l'enregistrement"), tr("La lecture reprend dans quelques secondes."))
            QTimer.singleShot(6000, lambda: self._catch_up(film))
            return
        missing = film.length - film.place
        if film.length and missing > max(60, film.length * (1 - self.store.settings["seen_at"] / 100)):
            self._save_film()
            film.tries += 1
            if film.tries <= self.player.retries:
                self._replay_film(film.place)
            else:
                film.tries = 0
                self._status(tr("La vidéo s'est arrêtée"), tr("Ta source n'envoie pas la suite."),
                             tr("Reprendre"), lambda: self._replay_film(film.place))
            return
        self._save_film(finished=True)
        following = film.following()
        if following and self.store.settings["next_episode"]:
            self.countdown = self.store.settings["countdown"]
            self._count_down()
            self.next_timer.start()
        elif following:
            self._status(tr("Épisode terminé"), film.name, tr("Épisode suivant"), lambda: self._episode_step(1))
        else:
            self._status(tr("C'est terminé"), film.name, self.live_button.text(), self._leave_video)

    def _catch_up(self, film):
        if self.film is film and self.last_state == "fini":
            self._replay_film(max(0, film.place - 1))

    def _replay_film(self, at):
        film = self.film
        if film.video:
            return self.play_video(film.video, at)
        self.play_film(film.title, film.episode, film.episodes, film.name, at=at)

    def _count_down(self):
        following = self.film.following() if self.film else None
        if not following or self.countdown <= 0:
            self.next_timer.stop()
            if following:
                self._episode_step(1)
            return
        self._status(tr("Épisode suivant dans {0} s").format(self.countdown),
                     tr("{0}  ·  S{1}:É{2}").format(self.film.name, following.season, following.number),
                     tr("Lancer maintenant"), lambda: self._episode_step(1))
        self.countdown -= 1

    def _episode_step(self, step):
        film = self.film
        if not film or not film.episode:
            return
        ids = [e.id for e in film.episodes]
        place = ids.index(film.episode.id) + step if film.episode.id in ids else -1
        if 0 <= place < len(ids):
            self.play_film(film.title, film.episodes[place], film.episodes, film.name)

    def _leave_video(self):
        if self.film:
            if self.isFullScreen():
                self.toggle_fullscreen()
            self._stop()
        elif self._live():
            self.player.go_back(0)
        else:
            self._back_to_live()

    # --- Enregistrements et téléchargements ---
    def video_folder(self) -> Path:
        chosen = self.store.settings["video_folder"]
        if chosen:
            return Path(chosen)
        movies = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
        return Path(movies or Path.home() / "Videos") / APP_NAME

    def open_video_folder(self):
        folder = self.video_folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            QMessageBox.warning(self, APP_NAME, tr("Dossier introuvable : {0}").format(folder))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def free_space(self) -> str:
        folder = self.video_folder()
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        try:
            return tr("{0} libres").format(weight(shutil.disk_usage(folder).free))
        except OSError:
            return ""

    @staticmethod
    def _ref(source_id, channel, start):
        return mix.real(f"{source_id}:direct:{channel.id}:{int(start)}")

    def recording_of(self, channel, programme):
        """L'enregistrement prévu ou en cours de cette émission."""
        if programme.stop <= time.time():
            return None
        item = self.transfers.find(self._ref(self.loaded_source, channel, programme.start))
        return item if item and item.state in (SCHEDULED, ACTIVE) else None

    def record(self, channel, title, start, stop, ref="", first=0, last=0, quiet=False):
        """Programme un enregistrement ; il part tout de suite si « start » est passé."""
        source = self.source_of(channel)
        if not source or not self.player.available and channel.url.endswith(".m3u8"):
            return None
        first, last = first or start, last or stop
        start, stop = self.transfers.fit(source.id, start, stop, first, last)
        other = self.transfers.conflict(source.id, start, stop)
        if other and quiet:
            return None
        if other:
            QMessageBox.information(self, tr("Enregistrement impossible"),
                                    tr("« {0} » occupe déjà ton abonnement à ce moment-là ({1}).").format(other.title, when(other)))
            return None
        name = f"{title} - {channel.name} - {datetime.fromtimestamp(max(start, 0)):%Y-%m-%d %Hh%M}"
        item = Item("enregistrement", title, channel.name, channel.url,
                    self.transfers.place(name, ".ts"), source.id, ref, channel.id, SCHEDULED,
                    start, stop, first, last, agent=channel.user_agent, referrer=channel.referrer,
                    allow_bad=source.allow_bad_certificate, group=self.store.group_key(source.id, "tv", channel.group))
        self.transfers.add(item)
        if not quiet:
            self._transfer_tick()
        return item

    def record_programme(self, channel, programme, quiet=False):
        settings = self.store.settings
        start = max(programme.start - settings["margin_before"] * 60, int(time.time()))
        return self.record(channel, programme.title, start, programme.stop + settings["margin_after"] * 60,
                           self._ref(self.loaded_source, channel, programme.start),
                           max(programme.start, int(time.time())), programme.stop, quiet)

    def plan_recording(self, channel=None):
        if not self.channels:
            QMessageBox.information(self, APP_NAME, tr("Ajoute d'abord une source avec des chaînes."))
            return
        dialog = PlanDialog(self, channel, self.channels)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            channel, start, stop = dialog.result_value
            self.record(channel, tr("Enregistrement"), start, stop, self._ref(self.loaded_source, channel, start))

    def _recording_playing(self):
        """L'enregistrement en cours de la chaîne regardée."""
        if not self.playing or self.film or self.show_replay:
            return None
        return next((i for i in self.transfers.recording_now(self.playing_source())
                     if mix.bare(i.channel) == mix.bare(self.playing[1].id)), None)

    def _record_menu(self):
        if not self.playing or self.film or self.show_replay or self.playing[0] != self.loaded_source:
            return
        channel, now, menu = self.playing[1], int(time.time()), QMenu(self)
        running = self._recording_playing()
        if running:
            menu.addAction(tr("Arrêter l'enregistrement"), lambda: self.transfers.halt(running))
        else:
            programme = self.now_on(channel)
            if programme:
                menu.addAction(tr("Jusqu'à la fin de l'émission ({0})").format(clock(programme.stop)),
                               lambda: self.record_programme(channel, programme))
            title = programme.title if programme else tr("Enregistrement")
            for minutes, label in ((30, tr("30 minutes")), (60, tr("1 heure")), (120, tr("2 heures")), (180, tr("3 heures"))):
                menu.addAction(tr("Pendant {0}").format(label), lambda m=minutes: self.record(
                    channel, title, now, now + m * 60, self._ref(self.loaded_source, channel, now)))
        size = menu.sizeHint()
        menu.exec(self.record_button.mapToGlobal(QPoint(0, -size.height() - 4)))

    def download_title(self, title, episode, name, quiet=False):
        source = self.source_of(title)
        url = episode.url if episode else title.url
        if not source or not catalog.allowed(url):
            return
        key = mix.real(f"{self.loaded_source}:ep:{episode.id}" if episode else self.vod.key(title))
        for old in [i for i in self.transfers.items if i.ref == key and i.error]:
            self.transfers.remove(old)          # un échec laisse la place au nouvel essai
        if episode:
            code = f"S{episode.season:02}E{episode.number:02}"
            path = self.transfers.place(f"{code} - {episode.name}" if episode.name else code, ending(url), name)
            item = Item("telechargement", name, tr("S{0}:É{1}").format(episode.season, episode.number)
                        + (f"  ·  {episode.name}" if episode.name else ""), url, path, source.id, key)
        else:
            year = title.year or catalog.clean(title.name)[1]
            label = f"{name} ({year})" if year else name
            item = Item("telechargement", label, tr("Film"), url, self.transfers.place(label, ending(url)),
                        source.id, key)
        item.allow_bad = source.allow_bad_certificate
        item.group = self.store.group_key(source.id, title.kind, title.group)
        self.transfers.add(item)
        if not quiet:
            self._transfer_tick()

    def download_replay(self, channel, programme):
        source = self.source_of(channel)
        gap = self.guide_shift
        try:
            url = replay.address(source, channel, programme.start - gap, programme.stop - gap)
        except (IndexError, ValueError):
            QMessageBox.warning(self, APP_NAME, tr("L'adresse du replay de cette chaîne n'est pas reconnue."))
            return
        when_ = f"{datetime.fromtimestamp(programme.start):%Y-%m-%d %Hh%M}"
        self.transfers.add(Item(
            "telechargement", programme.title, tr("Replay  ·  {0}  ·  {1}").format(channel.name, when_), url,
            self.transfers.place(f"{programme.title} - {channel.name} - {when_}", ".ts"), source.id,
            self._ref(source.id, channel, programme.start), agent=channel.user_agent,
            referrer=channel.referrer, allow_bad=source.allow_bad_certificate,
            group=self.store.group_key(source.id, "tv", channel.group)))
        self._transfer_tick()

    def visible_videos(self):
        return [i for i in list(self.transfers.items) if not i.group or self._allowed_key(i.group)]

    def remove_video(self, item):
        if not self.guard():
            return
        if self.film and self.film.video is item:
            self._stop()
            self.player.settle()
        if not self.transfers.remove(item):
            QMessageBox.warning(self, APP_NAME, tr("Le fichier est utilisé par un autre programme. "
                                "Ferme-le, puis réessaie."))
        self.store.progress.pop(f"video:{item.id}", None)
        self._transfer_tick()

    def _transfer_tick(self):
        busy = self.playing and self.last_state not in ("arret", "erreur", "fini") \
            and not str(self.playing[1].url).startswith(("/", "\\")) and self.playing[1].url[1:2] != ":"
        self.transfers.watched = self.multi.streams() if self.multi.on else \
            {self.playing_source(): 1} if busy else {}
        now = time.time()
        if self.sleep_at and now >= self.sleep_at:
            self.sleep_at = 0.0
            self._stop()
        self._look_reminders()
        if self.store.rules and time.monotonic() - self.rules_at > 1200:
            self._apply_rules()
        for item in self.transfers.items:
            # Les codes ont pu changer depuis la programmation : on prend l'adresse du moment.
            if item.state == SCHEDULED and item.start <= now + 2 and item.source_id in self.parts:
                channel = next((c for c in self.parts[item.source_id] if c.id == mix.bare(item.channel)), None)
                if channel:
                    item.url = channel.url
        for item in self.transfers.tick(now):
            self._make_room(item)
        if self.transfers.changed:
            self.transfers.changed = False
            self._videos_changed()
        if self.videos.isVisible():
            self.videos.refresh()
        elif self.vod.isVisible() and self.vod.stack.currentIndex() == 1:
            self.vod.sheet.refresh_downloads()
        running = self._recording_playing()
        self.record_button.setIcon(icon("record-on" if running else "record"))
        self.record_button.setToolTip(tr("Arrêter l'enregistrement (R)") if running else tr("Enregistrer (R)"))
        self.record_button.setVisible(bool(self.playing) and not self.film and not self.show_replay)
        self.multi_button.setVisible(self.mode == "tv" and not self.film and not self.show_replay)
        self._keep_awake()

    def _videos_changed(self):
        count = sum(i.state in (ACTIVE, WAITING) for i in self.transfers.items)
        videos = self.mode_buttons["videos"]
        videos.setText(str(count) if count else "")
        videos.setAccessibleName(tr("Vidéos  {0}").format(count) if count else tr("Mes vidéos"))
        videos.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if count else Qt.ToolButtonStyle.ToolButtonIconOnly)
        if self.mode == "videos":
            self._fill_categories()
        if self.guide_panel.isVisible():
            self.guide_panel.grid.viewport().update()

    def _make_room(self, item):
        """Avec une seule connexion, l'enregistrement passe avant ce que l'on regarde."""
        source_id = item.source_id
        room = self.transfers.limit(source_id) - len(self.transfers.recording_now(source_id))
        while self.multi.on and self.multi.streams().get(source_id, 0) > room:
            tiles = [t for t in self.multi.used if (mix.of(t.channel.id) or t.source_id) == source_id]
            self.multi.remove(next((t for t in reversed(tiles) if t is not self.multi.active), tiles[0]))
        if self.multi.on or room > 0 or not self.playing or self.playing_source() != source_id \
                or source_id not in self.transfers.watched:
            return
        same = not self.film and not self.show_replay and mix.bare(self.playing[1].id) == mix.bare(item.channel)
        self._stop()
        self.transfers.watched = {}
        self._status(tr("Enregistrement en cours"),
                     tr("« {0} » utilise la seule connexion de ton abonnement. ").format(item.title)
                     + (tr("Tu peux regarder l'enregistrement pendant qu'il se fait.")
                        if same else tr("La lecture s'est arrêtée pour lui laisser la place.")),
                     tr("Regarder l'enregistrement"), lambda: self._watch_recording(item))
        if self.mode in ("film", "serie"):
            QMessageBox.information(self, tr("Enregistrement en cours"), self.status_text.text())

    def _watch_recording(self, item):
        if item.file.exists() and item.done > 1_000_000:
            self.play_video(item)
        else:
            self.status_title.setText(tr("Encore quelques secondes"))

    def _room_to_play(self, source_id) -> bool:
        """Avant d'ouvrir un flux : un enregistrement occupe-t-il déjà l'abonnement ?"""
        busy = self.transfers.recording_now(source_id)
        if len(busy) < self.transfers.limit(source_id):
            return True
        item = busy[0]
        box = QMessageBox(QMessageBox.Icon.Question, tr("Un enregistrement est en cours"),
                          tr("« {0} » s'enregistre jusqu'à {1} et utilise la seule connexion de ton abonnement.").format(item.title, clock(item.stop)), parent=self)
        box.addButton(tr("Continuer l'enregistrement"), QMessageBox.ButtonRole.RejectRole)
        stop = box.addButton(tr("Arrêter l'enregistrement"), QMessageBox.ButtonRole.DestructiveRole)
        see = box.addButton(tr("Regarder l'enregistrement"), QMessageBox.ButtonRole.AcceptRole)
        box.exec()
        if box.clickedButton() is see:
            self._watch_recording(item)
        if box.clickedButton() is not stop:
            return False
        self.transfers.halt(item)
        return True

    # --- Profils et code parental ---
    def guard(self) -> bool:
        """Un profil enfant doit donner le code pour ce qui change EclaTV."""
        return not self.store.profile.child or ask_code(self, self.store, tr("Demande à un adulte de taper le code."))

    def _allowed_key(self, key):
        return self.unlocked or not self.store.is_locked(key)

    _index = (None, {})
    _fresh = (None, {})

    def permitted(self, kind=None) -> list:
        """Les titres que ce profil peut voir. La question n'est posée qu'une fois par catégorie."""
        answers = {}
        found = []
        for t in self.titles:
            if kind is None or t.kind == kind:
                mark = t.kind, t.group
                if mark not in answers:
                    answers[mark] = self.allowed(*mark)
                if answers[mark] and (not self.doubles or (t.kind, t.id) not in self.doubles):
                    found.append(t)
        return found

    def known_titles(self) -> dict:
        """Clé → titre, pour retrouver les reprises et « Ma liste » sans tout relire."""
        if self._index[0] is not self.titles:
            start = f"{self.titles_of}:"
            self._index = self.titles, {f"{start}{t.kind}:{t.id}": t for t in self.titles}
        return self._index[1]

    def newest(self, kind) -> list:
        """Les derniers ajouts, du plus récent au plus ancien."""
        if self._fresh[0] is not self.titles:
            self._fresh = self.titles, {}
        if kind not in self._fresh[1]:
            own = [t for t in self.titles if t.kind == kind and (t.kind, t.id) not in self.doubles]
            self._fresh[1][kind] = nlargest(400, (t for t in own if t.added), key=lambda t: t.added) or own[:400]
        return self._fresh[1][kind]

    def allowed(self, kind, group):
        """Ce profil voit-il cette catégorie ?"""
        key = self.store.group_key(self.loaded_source, kind, group)
        if key not in self.allowed_groups:
            self.allowed_groups[key] = key not in self.store.profile.hidden and self._allowed_key(key)
        return self.allowed_groups[key]

    allowed_groups: dict = {}

    def _filter_channels(self):
        """Refait la liste visible : catégories permises, chaînes masquées et noms choisis."""
        self.allowed_groups = {}
        hidden, names = set(self.store.profile.hidden), self.store.names
        self.channels = []
        for channel in self.all_channels:
            key = self.key(channel)
            if self.allowed("tv", channel.group) and key not in hidden:
                name = names.get(key) or (clean_channel(channel.name) if self.store.settings["clean_names"] else "")
                name = "" if name == channel.name else name
                if self.store.settings["hide_separators"] and SEPARATOR.match(channel.name):
                    continue
                self.channels.append(replace(channel, name=name, source_name=channel.name) if name else channel)
        self._group_qualities()
        order = self.store.settings["channel_order"]
        if order == "source" and (chosen := self.store.order("tv")):
            ranks = {name: i for i, name in enumerate(arrange(dict.fromkeys(c.group for c in self.channels), chosen))}
            self.channels.sort(key=lambda c: ranks[c.group])
        if order == "source" and any(k.startswith(f"{self.loaded_source}:c:") and not k.endswith(":*favoris") for k in self.store.orders):
            groups = {}
            for channel in self.channels:
                groups.setdefault(channel.group, []).append(channel)
            self.channels = [c for group, rows in groups.items() for c in self._in_order(rows, group)]
        if order == "nom":
            self.channels.sort(key=lambda c: fold(c.name))
        elif order == "numero":
            self.channels.sort(key=lambda c: c.number or 10 ** 9)
        self.search_keys = {c.id: fold(" ".join((c.name, *self.groups_of(c)))) for c in self.channels}

    def _group_qualities(self):
        """« Une HD », « Une FHD »… sur une seule ligne, si le réglage le demande."""
        self.versions, self.alias, self.groups = {}, {}, {}
        if not self.store.settings["merge_quality"]:
            return
        wanted, kept = self.store.settings["quality"], []
        for family in self._across(families(self.channels)):
            best = choose(self._mine(family), wanted)
            if len(family) > 1:
                self.versions[best.id] = sorted(family, key=lambda c: (bool(mix.of(c.id)), -quality(raw(c))))
                self.alias.update({c.id: best.id for c in family})
                self.groups[best.id] = {c.group for c in family}
                renamed = next((n for c in family if (n := self.store.names.get(self.key(c)))), "")
                best = replace(best, name=renamed or base_name(best.name), source_name=raw(best),
                               epg_id=best.epg_id or next((c.epg_id for c in family if c.epg_id), ""),
                               logo=best.logo or next((c.logo for c in family if c.logo), ""))
            kept.append(best)
        self.channels = kept

    @staticmethod
    def _mine(family):
        """Ce que l'on propose d'abord : la source principale."""
        return [c for c in family if not mix.of(c.id)] or list(family)

    def _across(self, found):
        """La même chaîne dans les deux sources, même si leurs catégories ont d'autres noms."""
        if not self.store.mixed:
            return found
        name = lambda c: fold(clean_channel(base_name(raw(c))))
        land = lambda c: country(raw(c)) or country(c.group)
        mine, kept = {}, []
        for family in found:
            if not mix.of(family[0].id):
                mine.setdefault(name(family[0]), []).append(family)
                kept.append(family)
        for family in found:
            if mix.of(family[0].id):
                here = land(family[0])
                same = next((f for f in mine.get(name(family[0]), ()) if not here or not (there := land(f[0])) or here == there), None)
                same.extend(family) if same else kept.append(family)
        return kept

    def groups_of(self, channel):
        """Une chaîne réunie reste visible dans chaque catégorie où la source range une de ses qualités."""
        return self.groups.get(channel.id) or {channel.group}

    def family(self, channel):
        return self.versions.get(self.alias.get(channel.id, channel.id), ())

    def _line(self, channel):
        """La ligne de la liste qui représente cette chaîne."""
        best = self.alias.get(channel.id, channel.id)
        return next((c for c in self.channels if c.id == best), channel)

    def _version(self, version):
        """Une qualité précise, sous le nom de la chaîne et avec son guide."""
        line = self._line(version)
        return replace(version, name=line.name, source_name=raw(version), epg_id=version.epg_id or line.epg_id)

    def usual(self, channel):
        """La qualité à lancer sans rien demander : celle retenue pour la chaîne, sinon la préférée."""
        family = self.family(channel)
        if not family:
            return channel
        kept = self.store.choices.get(f"{self.loaded_source}:{fold(base_name(raw(channel)))}")
        found = next((v for v in family if v.id == kept), None)
        return self._version(found or choose(self._mine(family), self.store.settings["quality"]))

    def _keep_choice(self, channel, version):
        name = f"{self.loaded_source}:{fold(base_name(raw(channel)))}"
        if version:
            self.store.choices[name] = version.id
        else:
            self.store.choices.pop(name, None)
        self.save()

    def open_channel(self, channel):
        """Lance une chaîne choisie à la main, en demandant la qualité si les réglages le veulent."""
        family = self._mine(self.family(channel))
        kept = self.store.choices.get(f"{self.loaded_source}:{fold(base_name(raw(channel)))}")
        if len(family) < 2 or not self.store.settings["ask_quality"] or self.multi.on or not self.player.available \
                or any(v.id == kept for v in family):
            return self.play(self.usual(channel))
        if getattr(self, "_asking", False):       # le second clic d'un double-clic
            return
        self._asking = True
        try:
            dialog = QualityDialog(self, self._line(channel).name, family,
                                   choose(family, self.store.settings["quality"]))
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            self._asking = False
        if accepted:
            if dialog.keep.isChecked():
                self._keep_choice(channel, dialog.chosen)
            self.play(self._version(dialog.chosen))

    def _change_quality(self, version):
        """Depuis le lecteur. Une qualité retenue pour la chaîne suit le nouveau choix."""
        name = f"{self.loaded_source}:{fold(base_name(raw(version)))}"
        if name in self.store.choices:
            self._keep_choice(version, version)
        self.play(self._version(version))

    def _quality_menu(self):
        channel = self.playing and self.playing[1]
        if not channel:
            return
        menu = QMenu(self)
        self._fill_quality(menu, channel)
        menu.exec(self.quality_button.mapToGlobal(QPoint(0, -menu.sizeHint().height() - 4)))

    def _fill_quality(self, menu, channel):
        family = self.family(channel)
        mixed = len({mix.of(v.id) for v in family}) > 1       # la même chaîne dans plusieurs sources
        for version, text in zip(family, labels(family)):
            action = menu.addAction((f"{text}  ·  {self.source_of(version).name}" if mixed else text).replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(version.id == channel.id)
            action.triggered.connect(lambda _=False, v=version: self._change_quality(v))
        menu.addSeparator()
        name = f"{self.loaded_source}:{fold(base_name(raw(channel)))}"
        keep = menu.addAction(tr("Toujours cette qualité pour cette chaîne"))
        keep.setCheckable(True)
        keep.setChecked(self.store.choices.get(name) == channel.id)
        keep.triggered.connect(lambda on: self._keep_choice(channel, channel if on else None))

    def _update_quality(self):
        """Bouton « Full HD » du lecteur : présent seulement si la chaîne a plusieurs qualités."""
        channel = self.playing[1] if self.playing and self.playing[0] == self.loaded_source else None
        shown = bool(channel and not self.film and not self.show_replay and not self.multi.on
                     and self.family(channel))
        self.quality_button.setVisible(shown)
        if shown:
            self.quality_button.setText(QUALITIES[quality(raw(channel))])
            self.quality_button.setMinimumWidth(self.quality_button.sizeHint().width())

    groups: dict = {}
    versions: dict = {}
    alias: dict = {}

    def _known(self):
        """Clé → chaîne visible, y compris par une autre qualité de la même chaîne."""
        known = {self.key(c): c for c in self.channels}
        for ident, best in self.alias.items():
            known.setdefault(f"{self.loaded_source}:{ident}", known.get(f"{self.loaded_source}:{best}"))
        return known

    def _refilter(self):
        self._filter_channels()
        self._fav_size = -1
        if self.mode == "tv":
            self._fill_categories()
        elif self.mode == "videos":
            self._fill_categories()
            self.videos.refresh()
        elif self.mode == "sport":
            self._fill_categories()
            self.sport.open()
        else:
            title = self.vod.sheet.title if self.vod.stack.currentIndex() else None
            self._show_catalog()
            if title and self.allowed(title.kind, title.group):
                self.vod.stack.setCurrentIndex(1)     # la fiche ouverte reste ouverte

    def _show_profile(self):
        self.profile_button.setIcon(badge(self.store.profile, 38))
        self.profile_button.setAccessibleName(tr("Profil : {0}").format(self.store.profile.name))

    def _fill_profile_menu(self):
        menu = self.profile_menu
        menu.clear()
        for profile in self.store.profiles:
            action = menu.addAction(badge(profile, 22), profile.name.replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(profile is self.store.profile)
            action.triggered.connect(lambda _=False, p=profile: self.change_profile(p))
        menu.addSeparator()
        menu.addAction(tr("Gérer les profils…"), self._manage_profiles)

    def _manage_profiles(self):
        if self.guard():
            Manage(self, self.store).exec()
            self._show_profile()
            self._refilter()

    def change_profile(self, profile):
        if profile is self.store.profile:
            return
        # Sortir d'un profil enfant, ou ouvrir un profil protégé : une seule demande.
        if (self.store.profile.child or profile.locked) and not ask_code(
                self, self.store, tr("Code pour ouvrir « {0} ».").format(profile.name)):
            return
        self._stop()
        self.store.switch(profile)
        self.unlocked = False
        self._show_profile()
        self.view, self.vod.view = self.ALL, VodPage.HOME
        self.shelves = {}
        self.search.clear()
        self._refilter()
        self.show_mode("home")

    def _toggle_locked(self):
        if self.unlocked or ask_code(self, self.store):
            self.unlocked = not self.unlocked
            if not self.unlocked:
                self._stop()
            self._refilter()

    def group_name(self, kind, group):
        """Le nom choisi pour cette catégorie, ou celui de la source, nettoyé si on l'a demandé."""
        return self.store.names.get(f"{self.loaded_source}:g:{kind}:{group}") or (clean_group(group) if self.store.settings["clean_names"] else tr(group))

    def _rename_group(self, kind, group):
        text, ok = QInputDialog.getText(self, tr("Renommer la catégorie"), tr("Nouveau nom, ou vide pour revenir à « {0} » :").format(group), text=self.group_name(kind, group))
        if ok:
            key, text = f"{self.loaded_source}:g:{kind}:{group}", text.strip()
            if text and text != group:
                self.store.names[key] = text
            else:
                self.store.names.pop(key, None)
            self.save()
            self._refilter()

    def _category_menu(self, place):
        item = self.categories.itemAt(place)
        group = (item and item.data(Qt.ItemDataRole.UserRole)) or "\0"
        if self.mode in ("videos", "sport") or group.startswith("\0"):
            return
        key = self.store.group_key(self.loaded_source, self.mode, group)
        locked = self.store.is_locked(key)
        menu = QMenu(self)
        menu.addAction(tr("Masquer cette catégorie"), lambda: self._hide(key))
        menu.addAction(tr("Mettre en premier"), lambda: self._put_first(group))
        menu.addAction(tr("Renommer…"), lambda: self._rename_group(self.mode, group))
        menu.addAction(tr("Choisir et ranger les catégories…"), self.open_categories)
        if self.store.code:
            menu.addAction(tr("Ne plus verrouiller") if locked else tr("Verrouiller par le code"),
                           lambda: self._lock(key, not locked))
        menu.exec(self.categories.viewport().mapToGlobal(place))

    # --- Ranger à la souris ---
    def _own_category(self, row):
        """Seules les catégories de la source se déplacent, pas « Favoris » ni « À découvrir »."""
        item = self.categories.item(row)
        group = item and item.data(Qt.ItemDataRole.UserRole)
        return bool(group) and self.mode in ("tv", "film", "serie") and not group.startswith("\0") and not self.store.profile.child

    def _move_category(self, row, to):
        shown = [self.categories.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.categories.count())]
        group, after = shown[row], next((g for i, g in enumerate(shown) if i >= to and self._own_category(i)), None)
        kind = self.mode
        rows = dict.fromkeys(c.group for c in self.all_channels) if kind == "tv" else dict.fromkeys(t.group for t in self.titles if t.kind == kind)
        names = [n for n in arrange(rows, self.store.order(kind)) if n != group]        # avec celles que ce profil ne voit pas
        names.insert(names.index(after) if after in names else len(names), group)
        self.store.set_order(kind, names)
        self.save_library()
        place = self.categories.verticalScrollBar().value()
        self._refilter()
        self.categories.verticalScrollBar().setValue(place)

    def _sortable(self):
        """La catégorie dont les chaînes peuvent être rangées ici, ou rien."""
        if self.search.text().strip() or self.store.profile.child:
            return ""
        if self.view == self.FAVORITES:
            return "*favoris"
        return "" if self.view.startswith("\0") or self.store.settings["channel_order"] != "source" else self.view

    def _move_channel(self, row, to):
        group, rows = self._sortable(), list(self.model.rows)
        if not group or row >= len(rows):
            return
        rows.insert(to - (to > row), rows.pop(row))
        self.store.set_order(f"c:{group}", [c.id for c in rows])
        self.save_library()
        place = self.list.verticalScrollBar().value()
        self._filter_channels()
        self.refresh_list()
        self.list.verticalScrollBar().setValue(place)

    def _in_order(self, rows, group):
        """Les chaînes de cette catégorie, dans l'ordre choisi. Une qualité suffit à reconnaître sa ligne."""
        order = self.store.lines(group)
        if not order:
            return rows
        known = set(order)
        return arrange(rows, order, lambda c: c.id if c.id in known else next((v.id for v in self.family(c) if v.id in known), c.id))

    def _put_first(self, group):
        kind = self.mode
        rows = dict.fromkeys(c.group for c in self.all_channels) if kind == "tv" else dict.fromkeys(t.group for t in self.titles if t.kind == kind)
        names = arrange(rows, self.store.order(kind))
        self.store.set_order(kind, [group] + [n for n in names if n != group])
        self.save_library()
        self._refilter()

    def open_categories(self, parent=None):
        if not self.loaded_source or not self.guard():
            return
        if Categories(parent or self, self).exec() == QDialog.DialogCode.Accepted:
            self._refilter()

    def _hide(self, key):
        if self.guard():
            self.store.profile.hidden.append(key)
            self.save()
            self._refilter()
            self.info.setText(tr("Masqué. Pour tout réafficher : Réglages › Profils et code."))

    def _lock(self, key, on):
        if ask_code(self, self.store):
            self.store.locks[key] = on
            self.save()
            self._refilter()

    def _rename_channel(self, channel):
        original = channel.source_name or channel.name
        text, ok = QInputDialog.getText(self, tr("Renommer la chaîne"),
                                        tr("Nouveau nom, ou vide pour revenir à « {0} » :").format(original), text=channel.name)
        if ok:
            key, text = self.key(channel), text.strip()
            if text and text != original:
                self.store.names[key] = text
            else:
                self.store.names.pop(key, None)
            self.save()
            self._refilter()

    # --- Multi-écran ---
    def _tune(self, player):
        settings = self.store.settings
        player.caching, player.hardware = settings["buffer"], settings["hardware"]
        player.retries = 3 if settings["reconnect"] else 0

    def toggle_multi(self):
        if self.multi.on:
            return self._leave_multi(True)
        if self.mode != "tv" or self.film or self.show_replay or not self.player.available:
            return
        most = sum(self.transfers.limit(s.id) for s in self.active_sources())
        room = most - sum(len(self.transfers.recording_now(s.id)) for s in self.active_sources())
        if room < 2:
            QMessageBox.information(self, tr("Multi-écran"), (
                tr("Ton abonnement permet une seule connexion à la fois, et le multi-écran en ouvre une par chaîne.")
                if most < 2 else
                tr("Un enregistrement utilise déjà une connexion de ton abonnement : il n'en reste pas assez.")))
            return
        current = self.playing
        if self.guide_panel.isVisible():
            self.toggle_guide()
        if current:
            self._stop()
        self.multi.volume, self.multi.muted = self.store.volume, self.muted
        self.multi.on = True
        self.screen_stack.setCurrentWidget(self.multi)
        self.multi.arrange()
        if current:
            self.multi.add(*current)

    def _multi_add(self, source_id, channel):
        real = mix.of(channel.id) or source_id
        used = self.multi.streams().get(real, 0)
        room = self.transfers.limit(real) - len(self.transfers.recording_now(real))
        if used >= room and len(self.multi.used) < MOST and not any(
                t.channel.id == channel.id and t.source_id == source_id for t in self.multi.used):
            QMessageBox.information(self, tr("Multi-écran"), tr("Ton abonnement permet {0} connexion{1} en ce moment. Retire d'abord une chaîne.").format(room, 's' if room > 1 else ''))
            return
        self.multi.add(source_id, channel)

    def _multi_changed(self):
        if not self.multi.on:
            return
        active, count = self.multi.active, len(self.multi.used)
        self.now.setText(tr("Multi-écran  ·  {0} chaîne{1}").format(count, 's' if count > 1 else ''))
        self.now_text.setText(tr("Le son : {0}").format(active.channel.name) if active and active.channel else "")
        self.now_text.setVisible(bool(active))
        self.restart_button.hide()
        self.multi_button.setIcon(icon("multi", MINT))
        self.list.viewport().update()
        self._bar_buttons()
        self._keep_awake()

    def _multi_alone(self, source_id, channel):
        self._leave_multi(False)
        self.play(channel, source_id)

    def _leave_multi(self, keep):
        """Quitte le multi-écran. « keep » : continue avec la chaîne dont on entend le son."""
        if not self.multi.on:
            return
        active = self.multi.active
        last = (active.source_id, active.channel) if active and active.channel else None
        self.multi.clear()
        self.multi_button.setIcon(icon("multi"))
        self.now.clear()
        self.now_text.hide()
        self._bar_buttons()
        self._idle_status()
        self.list.viewport().update()
        if keep and last:
            self.play(last[1], last[0])

    def _bar_buttons(self):
        self._update_quality()
        for button in (self.play_button, self.star_button, self.tracks_button):
            button.setVisible(not self.multi.on)
        self.multi_button.setVisible(self.mode == "tv" and not self.film and not self.show_replay)

    def _keep_awake(self):
        soon = time.time() + 4 * 3600
        work = any(i.state == ACTIVE or (i.state == SCHEDULED and i.start < soon) for i in self.transfers.items)
        keep_awake(self.last_state == "lecture" or self.multi.on, work)

    # --- Tâches de fond ---
    def _run(self, name, work, then):
        """Lance « work » hors de l'interface, puis « then(résultat, erreur) » dans l'interface."""
        if any(n == name for n, _ in self.jobs.values()):
            return False
        task = Task(work)
        self.jobs[task] = (name, then)
        task.signals.done.connect(self._finished)
        QThreadPool.globalInstance().start(task)
        return True

    def _finished(self, task, result, error):
        _, then = self.jobs.pop(task)
        then(result, error)

    # --- Sources ---
    def _dot(self, source):
        """Vert : active. Rouge : désactivée. Orange : active, mais elle ne répond pas."""
        picture = QPixmap(32, 32)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e5484d" if not source.active else "#f5a524" if source.id in self.silent else "#30a46c"))
        painter.drawEllipse(7, 7, 18, 18)
        painter.end()
        return QIcon(picture)

    silent: dict = {}            # source active qui n'a pas répondu → message

    def _fill_source_menu(self):
        menu = self.source_menu
        menu.clear()
        several = len(self.store.sources) > 1
        for source in self.store.sources:
            state = tr("Désactivée") if not source.active else tr("Ne répond pas") if source.id in self.silent else tr("Active") if not self.store.mixed else \
                tr("Principale") if source.id == self.loaded_source else tr("En complément")
            action = QAction(self._dot(source), source.name.replace("&", "&&") + f"   ·   {state}", menu)
            action.setToolTip(self.silent.get(source.id, ""))
            action.triggered.connect(lambda _=False, i=source.id: self.toggle_source(i))
            action.setEnabled(several)
            menu.addAction(action)
        if several:
            note = menu.addAction(tr("Clique pour activer ou désactiver. Deux au maximum.") if self.store.settings["mix_sources"] else tr("Clique sur celle que tu veux regarder."))
            note.setEnabled(False)
            both = menu.addAction(tr("Mélanger deux sources"))
            both.setCheckable(True)
            both.setChecked(self.store.settings["mix_sources"])
            both.triggered.connect(self.toggle_mixing)
        if self.store.sources:
            menu.addSeparator()
        if self.store.code and not self.store.profile.child:
            menu.addAction(tr("Verrouiller à nouveau") if self.unlocked else tr("Afficher les catégories verrouillées…"),
                           self._toggle_locked)
            menu.addSeparator()
        menu.addAction(tr("Ajouter une source…"), self.add_source)
        if self.loaded_source:
            menu.addAction(tr("Mettre à jour les chaînes"), lambda: self.update_source())
            menu.addAction(tr("Mettre à jour le guide"), lambda: self.update_guide())
            menu.addAction(tr("Mettre à jour les films et séries"), lambda: self.update_catalog())
        for source in self.store.sources:        # une seule : tout est dans le menu ; plusieurs : un sous-menu chacune
            inside = menu.addMenu(tr("Gérer « {0} »").format(source.name.replace("&", "&&"))) if several else menu
            if source.active and source.id != self.loaded_source:
                inside.addAction(tr("En faire la principale"), lambda s=source: self.make_main(s.id))
            if source.kind in ("xtream", "stalker"):
                inside.addAction(tr("Infos de l'abonnement…"), lambda s=source: self.show_account(s))
            if source.kind in ("xtream", "stalker"):
                part = inside.addMenu(tr("Connexions permises"))
                for count in range(6):
                    action = part.addAction(str(count) if count else tr("Ce que la source annonce ({0})").format(source.max_connections or "?"))
                    action.setCheckable(True)
                    action.setChecked(count == source.allowed)
                    action.triggered.connect(lambda _=False, s=source, n=count: self.allow_connections(s, n))
            inside.addAction(tr("Renommer cette source…"), lambda s=source: self.rename_source(s))
            inside.addAction(tr("Modifier cette source…"), lambda s=source: self.add_source(s))
            inside.addAction(tr("Supprimer cette source…"), lambda s=source: self.delete_source(s))

    def allow_connections(self, source, count):
        """Certaines sources annoncent 1 et en acceptent plus au même endroit."""
        if self.guard():
            source.allowed = count
            self.save()

    def toggle_source(self, source_id):
        """Une source à la fois ; deux au plus avec « Mélanger deux sources »."""
        source, mixing = self.store.source(source_id), self.store.settings["mix_sources"]
        if not source or not self.guard():
            return
        on = [s for s in self.store.sources if s.active]
        if source.active and len(on) < 2:
            return QMessageBox.information(self, APP_NAME, tr("C'est ta source active. Pour en changer, active une autre.")) and None
        if not source.active and mixing and len(on) >= 2:
            return QMessageBox.information(self, APP_NAME, tr("Deux sources au maximum. Désactive d'abord l'une des deux.")) and None
        base = self.store.source(self.loaded_source)
        gone = [source] if source.active else [] if mixing else on
        if self.playing_source() in [s.id for s in gone]:
            self._stop()
        source.active = not source.active
        self.silent.pop(source_id, None)
        if source.active and not mixing:
            for one in gone:
                one.active = False
            base = source
        elif source.active:
            self.store.adopt(source_id)
        if not base or not base.active:
            base = next(s for s in self.store.sources if s.active)
        self._show_source(base.id)

    def make_main(self, source_id):
        self.store.adopt(self.loaded_source)
        self._show_source(source_id)

    def toggle_mixing(self, on):
        """Le réglage coupé, seule la principale reste."""
        self.store.settings["mix_sources"] = on
        if not on and self.store.mixed:
            if self.playing_source() in self.store.mixed:
                self._stop()
            for one in self.store.mixed:
                self.store.source(one).active = False
            return self._show_source(self.loaded_source)
        self.save()

    def add_source(self, edit=False):
        if not self.guard():
            return
        dialog = AddSource(self, edit if isinstance(edit, Source) else self.store.source(self.loaded_source) if edit is True else None)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result_value:
            self._keep(*dialog.result_value)

    def rename_source(self, source=None):
        source = source or self.store.source(self.loaded_source)
        if not source or not self.guard():
            return
        name, ok = QInputDialog.getText(self, tr("Renommer la source"), tr("Nom de cette source, par exemple Maison :"), text=source.name)
        if ok and name.strip():
            source.name = name.strip()[:40]
            self._show_source(self.loaded_source, same=True)

    def _keep(self, source, channels, skipped, written=False):
        source.updated_at = time.time()
        places = [s.id for s in self.store.sources]
        if source.id in places:
            source.active = self.store.sources[places.index(source.id)].active
            self.store.sources[places.index(source.id)] = source
        else:
            on = [s for s in self.store.sources if s.active]
            source.active = True
            if not self.store.settings["mix_sources"] or len(on) > 1:       # sinon, elle complète celle qui est ouverte
                for one in on:
                    one.active = False
            self.store.sources.append(source)
        self.silent.pop(source.id, None)
        try:
            if not written:
                self.store.save_channels(source.id, channels)
        except OSError:
            QMessageBox.warning(self, APP_NAME, tr("Les chaînes n'ont pas pu être enregistrées sur le "
                                "disque. Elles restent utilisables jusqu'à la fermeture."))
        same = written and channels == self.parts.get(source.id)
        self.parts[source.id] = channels
        base = self.store.source(self.loaded_source)
        self._show_source(base.id if base and base.active else source.id, same=same)
        if source.kind == "jellyfin":       # il n'y a pas de chaînes
            self.show_mode("film")

    def update_source(self, quiet=False, source=None):
        """Sans « source » : toutes celles qui sont actives."""
        if source is None:
            for one in self.active_sources():
                self.update_source(quiet, one)
            return
        fresh = Source(**source.to_dict())

        def done(result, error):
            current = self.store.source(source.id)
            if not current:                  # supprimée pendant la mise à jour
                (self.store.folder / f"chaines-{source.id}.bin").unlink(missing_ok=True)
                return
            if error:
                self.silent = {**self.silent, source.id: str(error)}
                self._show_info()
                if quiet:
                    self.info.setText(self.info.text() + tr("\nLa mise à jour des chaînes a échoué."))
                else:
                    QMessageBox.warning(self, tr("Mise à jour impossible"), tr("{0}\n\nTes chaînes déjà enregistrées restent disponibles.").format(error))
                return
            updated = result[0]
            updated.guide_url, updated.guide_at = current.guide_url, current.guide_at
            updated.vod_at, updated.active = current.vod_at, current.active
            if source.id in self.parts:
                self._keep(*result)
            else:
                updated.updated_at = time.time()
                self.store.sources[self.store.sources.index(current)] = updated
                if not result[3]:
                    self.store.save_channels(source.id, result[1])

        def work():
            channels, skipped = sources.load(fresh)
            try:                             # la fenêtre reste libre pendant l'écriture
                self.store.save_channels(fresh.id, channels)
            except OSError:
                return fresh, channels, skipped, False
            return fresh, channels, skipped, True
        if self._run(f"liste {source.id}", work, done):
            self.info.setText(tr("Mise à jour des chaînes…"))

    def show_account(self, source=None):
        source = source or self.store.source(self.loaded_source)
        copy = Source(**source.to_dict())
        if source.kind == "stalker":
            end = f"{datetime.fromtimestamp(source.expires_at):%d/%m/%Y}" if source.expires_at else tr("non précisée")
            QMessageBox.information(self, tr("Abonnement"), tr("Adresse MAC : {0}").format(source.username) + "\n" + tr("Fin : {0}").format(end))
            return

        def done(answer, error):
            user = answer.get("user_info") if isinstance(answer, dict) else None
            if error or not isinstance(user, dict):
                QMessageBox.warning(self, tr("Abonnement"), str(error or tr("Le serveur n'a pas répondu.")))
                return
            day = lambda v: f"{datetime.fromtimestamp(float(v)):%d/%m/%Y}" if str(v or "").isdigit() else tr("non précisée")
            states = {"active": tr("actif"), "expired": tr("expiré"), "banned": tr("bloqué"), "disabled": tr("désactivé")}
            state = str(user.get("status") or "")
            used, most = user.get("active_cons") or 0, user.get("max_connections") or "?"
            full = str(most).isdigit() and str(used).isdigit() and int(used) >= int(most) > 0
            QMessageBox.information(self, tr("Abonnement"), "\n".join((
                tr("État : {0}").format(states.get(state.lower(), state or tr('inconnu'))),
                tr("Fin : {0}").format(day(user.get('exp_date'))), tr("Créé le : {0}").format(day(user.get('created_at'))),
                tr("Connexions utilisées : {0} sur {1}").format(used, most) + (tr("  (plein)") if full else ""))))
        self._run("abonnement", lambda: sources._xtream_call(copy), done)

    guide_queue: list = []       # les guides se chargent l'un après l'autre

    def update_guide(self, quiet=False, source=None):
        """Sans « source » : toutes celles qui sont actives."""
        if source is None:
            self.guide_queue = [(quiet, s.id) for s in self.active_sources() if self.parts.get(s.id)]
            return self._next_guide()
        if not self.parts.get(source.id):
            return
        if any(name == "guide" for name, _ in self.jobs.values()):
            if all(i != source.id for _, i in self.guide_queue):
                self.guide_queue = [*self.guide_queue, (quiet, source.id)]
            return
        copy, channels = Source(**source.to_dict()), self.parts[source.id]
        backup = backup_country(self.store.settings["guide_backup"])

        def done(result, error):
            current = self.store.source(source.id)
            QTimer.singleShot(0, self, self._next_guide)
            if not current:
                self._forget_guide(source.id)
                return
            if not error:
                current.guide_at = time.time()
                self.save()
            if source.id in self.parts:
                self.guide.use(self.loaded_source, self.store.mixed)
                self._new_minute()
                self.guide_panel.grid.refresh()
                self.rules_at = -1e9                      # de nouvelles diffusions à programmer, peut-être
                self.guide_error = str(error) if error else ""
                self.sport.stamp = None
                if self.mode == "sport":
                    self.sport.open()
                self._guide_note()
                if error and not quiet:
                    QMessageBox.warning(self, tr("Guide indisponible"), str(error))
        if self._run("guide", lambda: self.guide.update(copy, channels, backup), done):
            self.guide_error = ""
            self._guide_note()

    def _next_guide(self):
        while self.guide_queue and not any(name == "guide" for name, _ in self.jobs.values()):
            (quiet, ident), *self.guide_queue = self.guide_queue
            if source := self.store.source(ident):
                self.update_guide(quiet, source)

    guide_error = ""

    def _guide_note(self):
        source = self.store.source(self.loaded_source)
        if any(name == "guide" for name, _ in self.jobs.values()):
            text = tr("Chargement du guide… Cela peut prendre une minute.")
        elif self.guide_error:
            text = self.guide_error
        elif source and not source.guide_at:
            text = tr("Le guide n'est pas encore chargé. Menu de la source › Mettre à jour le guide.")
        else:
            text = ""
        self.guide_panel.tell(text)

    def _forget_guide(self, source_id):
        try:
            self.guide.forget(source_id)
        except sqlite3.OperationalError:
            pass          # guide en cours d'écriture : effacé à la fin de cette mise à jour

    def _refresh_if_old(self, source):
        """Mises à jour automatiques, selon le réglage choisi."""
        mode = self.store.settings["refresh"]

        def old(moment, first):
            age = time.time() - moment
            return (mode != "jamais" and age > 86400) or (mode == "lancement" and first and age > 300)
        first = source.id not in self.refreshed
        self.refreshed.add(source.id)
        if first and (old(source.updated_at, True) or source.schema < 3):
            self.update_source(quiet=True, source=source)        # le guide suit, une fois la liste arrivée
        elif source.id not in self.guide_tried and (not source.guide_at or old(source.guide_at, True)):
            self.guide_tried.add(source.id)
            self.update_guide(quiet=True, source=source)

    def delete_source(self, source=None):
        source = source or self.store.source(self.loaded_source)
        if not source or not self.guard():
            return
        box = QMessageBox(QMessageBox.Icon.Question, tr("Supprimer la source"),
                          tr("Supprimer « {0} », ses favoris et ses codes de cet ordinateur ?").format(source.name),
                          parent=self)
        yes = box.addButton(tr("Supprimer"), QMessageBox.ButtonRole.DestructiveRole)
        no = box.addButton(tr("Annuler"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)
        box.exec()
        if box.clickedButton() is yes:
            if self.playing_source() == source.id:
                self._stop()
            self.parts.pop(source.id, None)
            self.store.remove_source(source.id)
            self._forget_guide(source.id)
            self._show_source(self.store.current_source)

    def _show_source(self, source_id, channels=None, same=False):
        source = self.store.source(source_id)
        self.loaded_source = source.id if source else ""
        if source and not source.active:
            source.active = True
        if channels is not None:
            self.parts[self.loaded_source] = channels
        others = [s.id for s in self.store.sources if s.active and s is not source] if source else []
        self.store.set_mix(self.loaded_source, others)
        self.parts = {i: self.parts[i] if i in self.parts else self.store.load_channels(i) for i in ([source.id, *others] if source else [])}
        self.all_channels = self.parts[source.id] if source else []
        if others:
            self.all_channels = self.all_channels + [c for i in others for c in mix.wrap(i, self.parts[i])]
        self._fav_size = -1
        if not same:                         # la mise à jour n'a rien changé : la liste affichée est déjà la bonne
            self._filter_channels()
        self.store.current_source = self.loaded_source
        self.save()
        name = tr("{0} sources actives").format(len(others) + 1) if others else source.name if source else tr("Aucune source")
        self.source_button.setText(self.fontMetrics().elidedText(
            name, Qt.TextElideMode.ElideRight, 165).replace("&", "&&") + "  ▾")
        self.guide.use(self.loaded_source, others)
        self.guide_error = ""
        self._show_info()
        self._new_minute()
        self._fill_categories()
        self._idle_status()
        for one in self.active_sources():
            self._refresh_if_old(one)
        self._guide_note()
        if self.mode in ("home", "film", "serie") and self._titles_stale():
            if self.film:
                self._stop()
            self.vod.view, self.vod.genre = VodPage.HOME, None
            self._open_catalog()

    def _show_info(self):
        source = self.store.source(self.loaded_source)
        parts = []
        if source and source.updated_at:
            parts.append(tr("Mise à jour le {0:%d/%m à %H:%M}").format(datetime.fromtimestamp(source.updated_at)))
        if source and source.expires_at:
            try:
                parts.append(tr("Abonnement jusqu'au {0:%d/%m/%Y}").format(datetime.fromtimestamp(source.expires_at)))
            except (OverflowError, OSError, ValueError):
                pass
        self.info.setText("\n".join(parts))

    # --- Guide ---
    @property
    def guide_shift(self):
        return self.store.settings["guide_shift"] * 60

    def shifted(self, programmes):
        gap = self.guide_shift
        return [replace(p, start=p.start + gap, stop=p.stop + gap) for p in programmes] \
            if gap else programmes

    def now_on(self, channel):
        return self.air.get(self.guide.ident(channel)) if self.air else None

    def _new_minute(self):
        self._offer_update()
        self._look_matches()
        now = time.time()
        if self.loaded_source:
            found = self.guide.on_air(now - self.guide_shift)
            self.air = dict(zip(found, self.shifted(list(found.values()))))
        else:
            self.air = {}
        self.list.viewport().update()
        if self.guide_panel.isVisible():
            self.guide_panel.grid.viewport().update()
        if self.home.isVisible():
            self.home.new_minute()
        if self.sport.isVisible():
            self.sport.new_minute()
        self._now_line()

    def _now_line(self):
        """Titre de l'émission sous le nom de la chaîne, dans la barre."""
        text, again = "", False
        if self.film:
            text = self.film.label
        elif self.show_replay:
            programme = self.show_replay[1]
            text = tr("Replay  ·  {0}  ·  {1:%d/%m à %H:%M}").format(programme.title, datetime.fromtimestamp(programme.start))
        elif self.playing and self.playing[0] == self.loaded_source:
            programme = self.now_on(self.playing[1])
            if programme:
                text = f"{programme.title}  ·  {clock(programme.start)} – {clock(programme.stop)}"
                again = replay.available(self.playing[1], programme.start)
        self.now_text.setText(text)
        self.now_text.setVisible(bool(text))
        self.restart_button.setVisible(again)

    def toggle_guide(self):
        if self.film or self.mode != "tv":
            self.show_mode("tv")
        if self.multi.on:
            self._leave_multi(True)
        self._leave_multi(True)
        opening = not self.guide_panel.isVisible()
        if opening and self.isFullScreen():
            self.toggle_fullscreen()
        self.guide_panel.setVisible(opening)
        self._layout()
        if opening:
            total = self.halves.height()
            self.halves.setSizes([int(total * .38), int(total * .62)])
            self.guide_panel.grid.show_rows(self.model.rows)
            self.guide_panel.go_evening() if self.store.settings["guide_at"] == "soir" else self.guide_panel.go_now()
            if self.playing:
                self.guide_panel.grid.show_channel(self.playing[1])
            self.guide_panel.grid.setFocus()
            self._guide_note()
        else:
            self.list.setFocus()

    def _programme(self, channel, programme):
        planned = self.recording_of(channel, programme)
        copied = self.transfers.find(self._ref(self.loaded_source, channel, programme.start))
        card = ProgrammeCard(self, channel, programme, planned, bool(copied), bool(self.reminder_of(channel, programme)), bool(self.rule_of(channel, programme)))
        card.exec()
        if card.action == "direct":
            self.play(channel)
        elif card.action == "rappel":
            self.toggle_reminder(channel, programme)
        elif card.action == "regle":
            self.toggle_rule(channel, programme)
        elif card.action == "enregistrer":
            self.record_programme(channel, programme)
        elif card.action == "annuler" and planned:
            self.transfers.halt(planned) if planned.state == ACTIVE else self.remove_video(planned)
        elif card.action == "copier":
            self.download_replay(channel, programme)
        elif card.action == "replay":
            self.play_replay(self.loaded_source, channel, programme)

    # --- Replay ---
    def play_replay(self, source_id, channel, programme, offset=0.0):
        source = self.store.source(mix.of(channel.id) or source_id)
        if not source or not self.player.available or not self._room_to_play(source.id):
            return
        offset = max(0.0, min(offset, programme.stop - programme.start - 1))
        # Le serveur connaît les heures d'origine, pas le décalage choisi pour le guide.
        start = programme.start - self.guide_shift + offset
        if channel.catchup in ("xtream", "xc"):
            begun = start
            start = start // 60 * 60             # ces serveurs ne comptent qu'en minutes
            offset -= begun - start
        try:
            url = replay.address(source, channel, start, programme.stop - self.guide_shift)
        except (IndexError, ValueError):
            return self._status(tr("Replay impossible"), tr("L'adresse de cette chaîne n'est pas reconnue."))
        self.playing = (source_id, channel)
        self.show_replay, self.replay_from = (channel, programme), offset
        self.now.setText(channel.name)
        self.setWindowTitle(f"{programme.title} – {APP_NAME}")
        self.seek.setRange(0, int(programme.stop - programme.start))
        self.seek.setValue(int(offset))
        self.time_now.setText(self._length(offset))
        self.time_end.setText(self._length(programme.stop - programme.start))
        self.live_button.setText(tr("Revenir au direct"))
        self.timeline.show()
        self.clock.start()
        self.player.play(replace(channel, url=url), replay=True)
        self._update_star()
        self._now_line()
        self.list.viewport().update()

    @staticmethod
    def _length(seconds):
        seconds = max(0, int(seconds))
        return f"{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}"

    def _replay_place(self):
        return self.replay_from + self.player.position()

    def _live_tick(self):
        """Le direct gardé sur le disque : où en est-on ?"""
        span = self.player.relay.span()
        if not span or self.last_state not in ("lecture", "pause"):
            if self.timeline.isVisible() and not span:
                self.timeline.hide()
            return
        begun, latest = span
        place = max(begun, min(self.player.live_place(), latest))
        behind = latest - place
        late = behind > self._live_margin()
        self.timeline.setVisible(True)
        self.live_button.setText(tr("Revenir au direct"))
        self.live_button.setVisible(late)
        self.time_end.setText(tr("Direct"))
        if not self.seek.isSliderDown():
            self.seek.setRange(0, max(1, int(latest - begun)))
            self.seek.setValue(int(place - begun) if late else self.seek.maximum())
            self.time_now.setText(f"− {self._length(behind)}" if late else self._length(latest - begun))

    def _live_margin(self):
        """En dessous de ce retard, on est au direct : VLC garde toujours quelques secondes d'avance."""
        return LATE + 3 + self.player.caching / 1000

    def _live(self):
        """Le direct en cours peut-il être rembobiné ?"""
        return self.playing and not self.film and not self.show_replay and not self.multi.on and self.player.relay.span()

    def _tick(self):
        if self.playing and not self.film and not self.show_replay:
            return self._live_tick()
        if self.film:
            if self.last_state in ("lecture", "pause"):
                self._film_tick()
        elif self.show_replay and self.last_state in ("lecture", "pause") and not self.seek.isSliderDown():
            place = self._replay_place()
            self.seek.setValue(int(place))
            self.time_now.setText(self._length(place))
            if self.player.position() > 20:
                self.replay_tries = 0

    def _seek(self, place):
        if self.film:
            place = max(0, min(place, self.film.length - 5 if self.film.length else place))
            self._learn_intro(self.film, place)
            if self.last_state in ("lecture", "pause"):
                self.film.place = place
                self.seek.setValue(int(place))
                self.time_now.setText(self._length(place))
                self.player.seek(place)
            else:
                self._replay_film(place)
        elif span := self._live():
            self.player.go_back(span[0] + place if place < span[1] - span[0] - 5 else 0)
        elif self.show_replay:
            channel, programme = self.show_replay
            latest = time.time() - programme.start - 30      # une émission en cours n'a pas de suite
            self.play_replay(self.playing[0], channel, programme, min(place, max(0, latest)))

    # --- Flèches : un appui, deux appuis ---
    taps = (0, 0, 0.0, 0.0)         # sens, nombre d'appuis, place de départ, heure du dernier

    def _tap(self, way):
        """Un appui : 10 s. Deux : 30 s en tout. Chaque appui de plus en ajoute 30."""
        base = self.film.place if self.film else None
        if base is None and (span := self._live()):
            base = min(self.player.live_place(), span[1]) - span[0]
            if way > 0 and span[1] - span[0] - base <= self._live_margin():
                return                       # déjà au direct
        elif base is None and self.show_replay:
            base = self.seek.value() if self.last_state == "ouverture" else self._replay_place()
        if base is None:
            return
        side, count, start, at = self.taps
        now = time.monotonic()
        count, start = (count + 1, start) if side == way and now - at < .6 else (1, base)
        self.taps = way, count, start, now
        settings = self.store.settings
        step = settings["tap"] if count == 1 else max(settings["tap"], settings["taps"]) * (count - 1)
        self.tap_place = max(0, start + way * step)
        self.number_bubble.number.setText(("+ " if way > 0 else "− ") + (f"{step} s" if step < 60 else f"{step // 60} min {step % 60 or ''}".strip()))
        self.number_bubble.name.setText(self._length(self.tap_place))
        self.number_bubble.settle(self.stage, .9)
        self.tap_timer.start(200 if self.film else 650)      # la vidéo ne bouge qu'à la fin

    tap_place = 0.0

    def _land(self):
        self._seek(self.tap_place)

    def _arrows(self, focus=None):
        """← et → servent à la vidéo seulement quand elle a une barre de lecture, et que rien d'autre ne les attend."""
        focus = focus or QApplication.focusWidget()
        busy = isinstance(focus, (QLineEdit, QSlider)) or self.guide_panel.isAncestorOf(focus) if focus else False
        for shortcut in self.arrow_shortcuts:
            shortcut.setEnabled(self.timeline.isVisibleTo(self) and not busy)

    def _jump(self, way, name="jump"):
        if self.film:
            self._seek(self.film.place + way * self.store.settings[name])
        elif span := self._live():
            place = min(self.player.live_place(), span[1])
            if way < 0 or span[1] - place > self._live_margin():
                self._seek(max(0, place + way * self.store.settings[name] - span[0]))
        elif self.show_replay:
            base = self.seek.value() if self.last_state == "ouverture" else self._replay_place()
            step = self.store.settings[name]
            if self.show_replay[0].catchup in ("xtream", "xc"):
                step = max(60, step)         # sous la minute, ces serveurs renverraient au même point
            self._seek(base + way * step)

    def _restart(self):
        if self.playing and self.playing[0] == self.loaded_source:
            programme = self.now_on(self.playing[1])
            if programme:
                self.play_replay(self.playing[0], self.playing[1], programme)

    def _back_to_live(self):
        if self.playing:
            source_id, channel = self.playing
            self.play(channel, source_id)

    def _leave_replay(self):
        self._leave_multi(False)
        if self.film:
            self._save_film()
            self.film = None
            self.next_timer.stop()
            self.skip_button.hide()
            self.next_button.hide()
        self.show_replay = None
        self.replay_tries = 0
        self.clock.stop()
        self.timeline.hide()
        self.live_button.show()

    def _replay_over(self):
        channel, programme = self.show_replay
        place = self._replay_place()
        self.replay_from = place
        missing = min(programme.stop, time.time() - 60) - programme.start - place
        if missing > 90 and self.replay_tries < self.player.retries:
            self.replay_tries += 1            # coupé trop tôt : on reprend au même endroit
            self.play_replay(self.playing[0], channel, programme, place)
        elif missing > 90:
            self._status(tr("Le replay s'est arrêté"), tr("Ton fournisseur n'envoie pas la suite."),
                         tr("Reprendre"), lambda: self.play_replay(self.playing[0], channel, programme, place))
        else:
            self._status(tr("Replay terminé"), programme.title, tr("Revenir au direct"), self._back_to_live)

    # --- Réglages ---
    def open_settings(self, page=""):
        if not self.guard():
            return
        before = dict(self.store.settings)
        dialog = Settings(self, page)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self._show_profile()             # profils, code et masquages s'appliquent sans « Enregistrer »
        self._refilter()
        if not accepted:
            return
        self.save()
        self._apply_settings()
        if before["mix_sources"] != self.store.settings["mix_sources"]:
            self.toggle_mixing(self.store.settings["mix_sources"])
        self._refilter()
        if before["guide_shift"] != self.store.settings["guide_shift"]:
            self._new_minute()
            self.guide_panel.grid.refresh()
        if dialog.guide_changed:
            self.update_guide()
        sheet = self.vod.sheet
        self.videos.shown = None
        if sheet.title and self.vod.isVisible():
            if dialog.keys_changed:
                sheet.info = None
                self.ask_info(sheet.title, sheet.details)
            sheet.refresh()
        self.list.viewport().update()

    def _apply_settings(self):
        settings = self.store.settings
        motion.CALM = settings["calm"]
        self.player.caching = settings["buffer"]
        self.player.relay.seconds = settings["timeshift"] * 60
        self.player.hardware = settings["hardware"]
        self.player.picture = settings["picture"]
        self.volume.setMaximum(max(100, settings["volume_max"])) if hasattr(self, "volume") else None
        self.multi.tune(self._tune)
        self.player.audio_language = settings["audio_language"]
        self.player.subtitle_language = settings["subtitle_language"]
        self.player.retries = 3 if settings["reconnect"] else 0

    # --- Listes ---
    def key(self, channel):
        return f"{self.loaded_source}:{channel.id}"

    def is_favorite(self, channel):
        return self.key(channel) in self.favorite_set or any(
            self.key(c) in self.favorite_set for c in self.family(channel))

    @property
    def favorite_set(self):
        # Recalculé seulement quand la liste change de taille : la peinture l'appelle à chaque ligne.
        if getattr(self, "_fav_size", -1) != (len(self.store.favorites), self.loaded_source):
            self._fav_size = (len(self.store.favorites), self.loaded_source)
            self._fav = set(self.store.favorites)
        return self._fav

    def is_playing(self, channel):
        if self.multi.on:
            return any(self.alias.get(t.channel.id, t.channel.id) == channel.id and t.source_id == self.loaded_source
                       for t in self.multi.used)
        return bool(self.playing and self.playing[0] == self.loaded_source
                    and self.alias.get(self.playing[1].id, self.playing[1].id) == channel.id)

    def _fill_categories(self):
        wanted = self.view
        self.categories.blockSignals(True)
        self.categories.clear()
        counts = Counter(g for c in self.channels for g in self.groups_of(c))
        own = [k for k in self.store.favorites if k.startswith(self.loaded_source + ":")]
        entries = [(tr("Toutes les chaînes"), self.ALL, len(self.channels)),
                   (tr("Favoris"), self.FAVORITES, len(own)), (tr("Récentes"), self.RECENTS, None)]
        entries += [(self.group_name("tv", name), name, counts[name]) for name in arrange(counts, self.store.order("tv"))]
        content = self.channels
        if self.mode == "home":
            self.categories.blockSignals(False)
            self.home.refresh()
            return
        if self.mode == "videos":
            page, counts = self.videos, self.videos.counts()
            wanted, content = page.view, [1]
            entries = [(tr("Tout"), page.ALL, counts[page.ALL]), (tr("En cours"), page.RUNNING, counts[page.RUNNING]),
                       (tr("Prévus"), page.PLANNED, counts[page.PLANNED]),
                       (tr("Enregistrements"), page.RECORDED, counts[page.RECORDED]),
                       (tr("Téléchargements"), page.LOADED, counts[page.LOADED])]
        elif self.mode == "sport":
            wanted, content, entries = self.sport.view, [1], self.sport.entries()
        elif self.mode != "tv":
            page, content = self.vod, self.vod.titles
            wanted = page.view
            film, rows = self.mode == "film", page.rows
            entries = [(tr("À découvrir"), page.HOME, None)]
            own_key = self.store.tmdb_key
            if rows.trending:
                entries.append((tr("En tendance"), page.TRENDS, len(rows.trending)))
            entries += [(tr("Les mieux notés"), page.BEST, len(rows.best) or None),
                        (tr("Sortis cette année") if film else tr("Nouvelles cette année"), page.YEAR, len(rows.year) or None),
                        (tr("Genres"), page.GENRES, None), *([(tr("Thèmes"), page.THEMES, None)] if own_key else []),
                        *([(tr("Sagas"), page.SAGAS, None)] if own_key and film else []), (tr("Récemment ajoutés"), page.NEW, None),
                        (tr("Reprendre"), page.RESUME, None), (tr("Ma liste"), page.MINE, None),
                        (tr("Tous les films") if film else tr("Toutes les séries"), page.ALL, len(content)),
                        (tr("Catégories de ta source"), None, None)]
            groups = Counter(t.group for t in content)
            entries += [(self.group_name(self.mode, n), n, groups[n]) for n in arrange(groups, self.store.order(self.mode))]
        for label, view, number in entries if content else []:
            item = QListWidgetItem(label if number is None else f"{label}  ·  {number}")
            item.setData(Qt.ItemDataRole.UserRole, view)
            item.setToolTip(label)
            self.categories.addItem(item)
            if view is None:            # un titre, pas une catégorie
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                item.setSizeHint(QSize(100, 52))
                item.setTextAlignment(Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft)
                small = self.categories.font()
                small.setPixelSize(12)
                small.setBold(True)
                item.setFont(small)
                continue
            if view == wanted:
                self.categories.setCurrentItem(item)
        if self.categories.currentItem() is None and self.categories.count():
            self.categories.setCurrentRow(0)
            if self.mode == "tv":
                self.view = self.ALL
            elif self.mode == "sport":
                self.sport.choose(self.sport.SOON)
            elif self.mode != "videos":
                self.vod.view = self.vod.HOME
                self.vod.refresh()
        self.categories.blockSignals(False)
        if self.mode == "tv":
            self.refresh_list()

    def _category_changed(self, item, _old=None):
        if item and self.mode != "tv":
            if self.film:
                self._stop()
            if self.mode == "videos":
                self.videos.view = item.data(Qt.ItemDataRole.UserRole)
                self.videos.refresh()
                return
            if (view := item.data(Qt.ItemDataRole.UserRole)) is None:
                return
            if self.mode == "sport":
                return self.sport.choose(view)
            if view not in self.vod.GRIDS or view != self.vod.view:
                self.vod.genre = None
            self.vod.view = view
            self.vod.stack.setCurrentIndex(0)
            if view == self.vod.SAGAS:
                self.ask_sagas()
            self.vod.refresh()
        elif item:
            self.view = item.data(Qt.ItemDataRole.UserRole)
            self.refresh_list()
            self.list.scrollToTop()

    def refresh_list(self):
        if self.view in (self.FAVORITES, self.RECENTS):
            known = self._known()
            keys = self.store.favorites if self.view == self.FAVORITES else self.store.recents
            rows = list({id(known[k]): known[k] for k in keys if k in known}.values())
            if self.view == self.FAVORITES:
                rows = self._in_order(rows, "*favoris")
        elif self.view == self.ALL:
            rows = self.channels
        else:
            rows = [c for c in self.channels if self.view in self.groups_of(c)]
            if self.store.settings["channel_order"] == "source":
                rows = self._in_order(rows, self.view)
        words = fold(self.search.text()).split()
        if words:
            rows = [c for c in rows if all(w in self.search_keys[c.id] for w in words)]
        selected = self._selected()
        self.model.show(rows)
        if selected in rows:
            self.list.setCurrentIndex(self.model.index(rows.index(selected)))
        if self.guide_panel.isVisible():
            self.guide_panel.grid.show_rows(rows)
        self.count.setText(tr("{0} chaîne{1}").format(len(rows), 's' if len(rows) > 1 else '') if self.channels else "")
        if rows:
            self.pages.setCurrentWidget(self.list)
            return
        if not self.channels:
            text = tr("Tes chaînes s'afficheront ici.")
        elif words:
            text = tr("Aucune chaîne à ce nom dans cette catégorie.")
        elif self.view == self.FAVORITES:
            text = tr("Pas encore de favori. Clique sur l'étoile d'une chaîne pour l'ajouter.")
        else:
            text = tr("Les chaînes que tu regardes s'afficheront ici.")
        self.empty.setText(text)
        self.pages.setCurrentWidget(self.empty)

    def _selected(self):
        index = self.list.currentIndex()
        return index.data(Qt.ItemDataRole.UserRole) if index.isValid() else None

    def toggle_favorite(self, channel, source_id=None):
        key = f"{source_id or self.loaded_source}:{channel.id}"
        if (source_id or self.loaded_source) == self.loaded_source:
            kept = [self.key(c) for c in self.family(channel) if self.key(c) in self.store.favorites]
            key = kept[0] if kept else key
        self.store.toggle_favorite(key)
        self._fav_size = -1
        self._update_star()
        # Seul le compteur change : on garde la liste et sa position.
        own = sum(k.startswith(self.loaded_source + ":") for k in self.store.favorites)
        if self.mode == "tv" and self.categories.count() > 1:
            self.categories.item(1).setText(tr("Favoris  ·  {0}").format(own))
        if self.view == self.FAVORITES:
            place = self.list.verticalScrollBar().value()
            self.refresh_list()
            self.list.verticalScrollBar().setValue(place)
        self.list.viewport().update()

    def _channel_menu(self, place: QPoint):
        index = self.list.indexAt(place)
        if not index.isValid():
            return
        channel = index.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        menu.addAction(tr("Regarder"), lambda: self.open_channel(channel))
        menu.addAction(tr("Retirer des favoris") if self.is_favorite(channel) else tr("Ajouter aux favoris"),
                       lambda: self.toggle_favorite(channel))
        menu.addAction(tr("Programmer un enregistrement…"), lambda: self.plan_recording(channel))
        menu.addSeparator()
        if self.family(channel):
            now = self.playing[1] if self.playing and self.is_playing(channel) else self.usual(channel)
            self._fill_quality(menu.addMenu(tr("Qualité")), now)
        menu.addAction(tr("Ouvrir dans un autre lecteur"), lambda: self.open_outside(channel.url, channel.name))
        menu.addAction(tr("Renommer…"), lambda: self._rename_channel(channel))
        if self.before:
            menu.addAction(tr("Revenir à {0}").format(self.before[1].name.replace("&", "&&")) + "\t" + tr("Retour arrière"), self.previous_channel)
        menu.addAction(tr("Masquer cette chaîne"), lambda: self._hide(self.key(channel)))
        menu.exec(self.list.viewport().mapToGlobal(place))

    def eventFilter(self, watched, event):
        if watched is self.list and event.type() == QEvent.Type.KeyPress \
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._selected():
            self.open_channel(self._selected())
            return True
        return super().eventFilter(watched, event)

    def _clicked(self, index):
        channel = index.data(Qt.ItemDataRole.UserRole)
        rect = self.list.itemDelegate().star_rect(self.list.visualRect(index))
        if not rect.contains(self.list.viewport().mapFromGlobal(QCursor.pos())) \
                and not self.is_playing(channel) and self.store.settings["one_click"]:
            self.open_channel(channel)

    # --- Chaîne d'avant, et numéros au clavier ---
    before = None            # (source, chaîne) regardée juste avant
    last = None
    typed = ""

    def previous_channel(self):
        if self.before and self.before[0] == self.loaded_source and self.mode == "tv" and not self.film and not self.multi.on:
            self.play(self.before[1])

    def by_number(self, number):
        """Le numéro donné par la source ; sinon, la place dans la liste."""
        rows = self.channels
        if any(c.number for c in rows):
            return next((c for c in rows if c.number == number or any(v.number == number for v in self.family(c))), None)
        return rows[number - 1] if 0 < number <= len(rows) else None

    def _digit(self, digit):
        if self.mode != "tv" or self.film or self.multi.on or not self.channels:
            return
        self.typed = (self.typed + str(digit))[-5:]
        found = self.by_number(int(self.typed))
        self.number_bubble.number.setText(self.typed)
        self.number_bubble.name.setText(found.name if found else tr("Aucune chaîne à ce numéro"))
        self.number_bubble.settle(self.stage, 2.6)
        self.number_timer.start()

    def _open_number(self):
        number, self.typed = int(self.typed or 0), ""
        if channel := self.by_number(number):
            self.number_bubble.hide()
            self.play(self.usual(channel))

    # --- Lecture ---
    def play(self, channel, source_id=None):
        if not self.player.available:
            return self._idle_status()
        if self.mode != "tv" or self.film:
            self.show_mode("tv")
        if self.multi.on:
            return self._multi_add(source_id or self.loaded_source, channel)
        if not self._room_to_play(mix.of(channel.id) or source_id or self.loaded_source):
            return
        self._leave_replay()
        self._tried = set()
        self.playing = (source_id or self.loaded_source, channel)
        if self.last and self._line(self.last[1]).id != self._line(channel).id:
            self.before = self.last
        self.last = self.playing
        self.now.setText(channel.name)
        self.setWindowTitle(f"{channel.name} – {APP_NAME}")
        source = self.store.source(self.playing_source())
        self.player.relay.allow_bad = bool(source and source.allow_bad_certificate)
        self.player.play(channel)
        self.clock.start()
        self._update_star()
        self._now_line()
        self.list.viewport().update()
        self.guide_panel.grid.viewport().update()

    def _play_first(self):
        self.search_timer.stop()
        self.refresh_list()
        if self.model.rows:
            self.list.setCurrentIndex(self.model.index(0))
            self.list.setFocus()
            self.open_channel(self.model.rows[0])

    def zap(self, step):
        if self.multi.on:
            rows, active = self.model.rows, self.multi.active
            if rows and active:
                line = self.alias.get(active.channel.id, active.channel.id)
                place = next((i for i, c in enumerate(rows) if c.id == line), -1)
                self.multi.replace(self.loaded_source, self.usual(rows[(place + step) % len(rows)]))
            return
        if self.film:
            return self._episode_step(step)
        if self.mode != "tv":
            return
        rows = self.model.rows
        if not rows:
            return
        place = next((i for i, c in enumerate(rows) if self.is_playing(c)), -1 if step > 0 else 0)
        row = (place + step) % len(rows)
        self.list.setCurrentIndex(self.model.index(row))
        self.play(self.usual(rows[row]))

    def _play_pause(self):
        if self.multi.on:
            return
        if self.playing and self.last_state in ("erreur", "fini"):
            self.play_again()
        elif self.playing:
            self.player.toggle_pause()
        elif self.mode == "tv" and self._selected():
            self.open_channel(self._selected())

    @staticmethod
    def _voices_name(level):
        return tr("Voix claires") + ("" if not level else colon() + (tr("Normal") if level == 1 else tr("Fort")))

    def set_voices(self, level):
        """La vidéo reprend au même endroit, après une courte coupure."""
        self.store.settings["voices"] = level
        self.save()
        self.voice_button.setChecked(bool(level))
        self.voice_button.setText(self._voices_name(level))
        if level == self.player.voices:
            return
        self.player.set_voices(level)
        if self.playing and not self.multi.on and self.last_state in ("lecture", "pause", "ouverture"):
            if self._live():
                self.player.go_back(self.player.live_place())
            elif self.show_replay:
                self.play_replay(self.playing[0], *self.show_replay, self._replay_place())
            else:
                self.play_again()

    def play_again(self):
        if self.film:
            self._replay_film(self.film.place)
        elif self.show_replay:
            self.play_replay(self.playing[0], *self.show_replay, self.seek.value())
        else:
            self.player.play(self.playing[1])

    def _stop(self):
        if self.mini:
            self.toggle_mini()
        was_film = bool(self.film)
        self.skip_bubble.hide()
        self._leave_replay()
        self.playing = None
        self.player.stop()
        if was_film:
            QTimer.singleShot(1500, self.sync)
            self._layout()
            self.vod.sheet.refresh()
            self.vod.compute_places()
            if self.mode == "videos":
                self.videos.refresh()

    last_state = "arret"
    closing_agreed = False

    def _player_state(self, state):
        self.last_state = state
        {"ouverture": self.health.opened, "lecture": self.health.started, "reconnexion": self.health.cut,
         "arret": self.health.hide}.get(state, int)()
        self.play_button.setIcon(icon("pause" if state == "lecture" else "play", ON))
        if state not in ("lecture", "pause"):
            self.format_label.hide()
        self._keep_awake()
        if state == "lecture":
            self._new_picture()
            self._look_format()
            self._subtitles_again()
        if state in ("lecture", "pause"):
            self.screen_stack.setCurrentWidget(self.video)
            if state == "lecture" and self.playing and not self.film:
                key = f"{self.playing[0]}:{self.playing[1].id}"
                if self.store.recents[:1] != [key]:
                    self.store.add_recent(key)
        elif state == "ouverture":
            self._status(tr("Ouverture…"), self.playing[1].name if self.playing else "")
        elif state == "reconnexion":
            self._status(tr("Reconnexion…"), tr("La vidéo tarde à répondre.") if self.film else tr("Le flux s'est coupé ou tarde à répondre."))
        elif state == "erreur" and self.film:
            self._status(tr("Cette vidéo ne répond pas"),
                         tr("Elle n'est peut-être plus chez ta source, ou ton abonnement est déjà utilisé."),
                         tr("Réessayer"), self.play_again)
        elif state == "erreur" and not self.show_replay and (other := self._spare()):
            self._tried = {*self._tried, self.playing_source()}
            old, new = self.store.source(self.playing_source()).name, self.source_of(other).name
            tried = self._tried
            self.play(self._version(other))
            self._tried = tried
            self._status(tr("Ouverture…"), tr("{0} ne répond pas. Essai avec {1}.").format(old, new))
        elif state == "erreur":
            self._status(tr("Ce replay ne répond pas") if self.show_replay else tr("Cette chaîne ne répond pas"),
                         tr("Ton fournisseur ne l'a peut-être pas gardé.") if self.show_replay else
                         tr("Elle est peut-être coupée, ou ton abonnement est déjà utilisé ailleurs."),
                         tr("Réessayer"), self.play_again)
        elif state == "fini" and self.film:
            self._film_over()
        elif state == "fini" and self.show_replay:
            self._replay_over()
        elif state == "arret":
            self.now.clear()
            self._now_line()
            self.setWindowTitle(APP_NAME)
            self._update_star()
            self.list.viewport().update()
            self._idle_status()

    _tried: set = set()          # sources déjà essayées pour cette chaîne

    def _spare(self):
        """La même chaîne chez l'autre source."""
        if not self.playing or not self.store.mixed:
            return None
        tried = {*self._tried, self.playing_source()}
        others = [v for v in self.family(self.playing[1]) if (mix.of(v.id) or self.loaded_source) not in tried]
        return choose(others, self.store.settings["quality"]) if others else None

    # --- Vrai format de la vidéo ---
    seen_format = None           # formats.Format de la vidéo en cours, si ses données ont pu être lues
    _format_turn = -1

    def _look_format(self):
        """Au début de chaque vidéo : VLC donne la taille et le son, ses premiers octets disent le reste."""
        turn = self.player._turn
        for delay in (400, 2000, 5000):          # VLC apprend ces détails peu à peu
            QTimer.singleShot(delay, lambda: turn == self.player._turn and self._show_format())
        if turn == self._format_turn or not self.playing:
            return
        source, address = self.store.source(self.playing_source()), self.playing[1].url
        self._format_turn, self.seen_format = turn, self.probes.get(address)
        if self.seen_format:                     # déjà lu en ouvrant la fiche
            return
        tape = self.player.relay.tape if not self.film and not self.show_replay else None
        agent = self.playing[1].user_agent
        if tape:                                 # le direct est déjà sur le disque
            def work():
                time.sleep(3)
                data, place = bytearray(), tape.first
                while len(data) < formats.ENOUGH and not tape.closed and place < tape.size:
                    place, block = tape.read(place, 1)
                    data += block
                return formats.examine(bytes(data))
        elif self.film and "://" not in address:
            def work():
                with open(address, "rb") as file:
                    return formats.examine(file.read(formats.ENOUGH))
        elif source and (source.allowed or source.max_connections) >= 2 and not self.show_replay and address.startswith(("http://", "https://")):
            # Une lecture de plus : seulement si l'abonnement accepte deux connexions.
            def work():
                time.sleep(3)
                if turn != self.player._turn:
                    return None
                headers = {"Range": f"bytes=0-{formats.ENOUGH - 1}"} | ({"User-Agent": agent} if agent else {})
                with sources.connect(address, source.allow_bad_certificate, headers) as response:
                    data = bytearray()
                    end = time.monotonic() + 12
                    while len(data) < formats.ENOUGH and time.monotonic() < end and (block := response.read(1 << 16)):
                        data += block
                    return formats.examine(bytes(data))
        else:
            return

        def done(found, _error):
            if found and turn == self.player._turn:
                self.seen_format = found
                self._show_format()
        self._run(f"format {turn}", work, done)

    def format_texts(self) -> list[str]:
        width, height, sound = self.player.format()
        seen, texts = self.seen_format, []
        if width:
            texts.append("4K" if width > 3000 or height > 1600 else "Full HD" if width > 1700 or height > 1000 else
                         "HD" if width > 1100 or height > 700 else "SD")
        if seen and seen.hdr:
            texts.append(seen.hdr)
        name = {"a52": "Dolby Digital", "ac-3": "Dolby Digital", "eac3": "Dolby Digital Plus", "ec-3": "Dolby Digital Plus",
                "trhd": "Dolby TrueHD", "mlp": "Dolby TrueHD", "dts": "DTS", "dtsh": "DTS"}.get(sound.lower(), "")
        if name:
            texts.append("Dolby Atmos" if seen and seen.atmos and "Plus" in name else name)
        return texts

    def _show_format(self):
        texts = self.format_texts() if self.last_state in ("lecture", "pause") and not self.multi.on else []
        self.format_label.setText("  ·  ".join(texts))
        self.format_label.setVisible(bool(texts))

    def _new_picture(self):
        """Format de l'image et volume propre à la chaîne, à chaque nouvelle vidéo."""
        size = self.video.size() * self.video.devicePixelRatioF()
        self.player.set_picture(self.player.picture, size.width(), size.height())
        if self.store.settings["channel_volume"] and self.playing:
            key = f"{self.playing[0]}:{self.playing[1].id}"
            wanted = self.store.volume if self.film or self.show_replay else self.store.volumes.get(key, self.store.volume)
            if wanted != self.volume.value():
                self.volume.blockSignals(True)
                self.volume.setValue(wanted)
                self.volume.blockSignals(False)
            self.player.set_volume(wanted)

    def _status(self, title, text="", button="", action=None):
        self.status_title.setText(title)
        self.status_text.setText(text)
        self.status_button.setText(button)
        self.status_button.setVisible(bool(button))
        self._action = action
        self.screen_stack.setCurrentWidget(self.status)

    def _status_action(self):
        if self._action:
            self._action()

    def _idle_status(self):
        if self.multi.on:
            return
        if self.playing and self.player.available:
            return
        if not self.player.available:
            self._status(tr("VLC est nécessaire pour lire les chaînes"),
                         tr("Installe VLC en version 64 bits depuis videolan.org, puis relance {0}.").format(APP_NAME))
        elif not self.store.sources:
            self._status(tr("Bienvenue dans {0}").format(APP_NAME),
                         tr("Ajoute ta liste M3U ou tes codes Xtream pour voir tes chaînes."),
                         tr("Ajouter une source"), self.add_source)
        else:
            self._status(tr("Choisis une chaîne"), tr("Un clic dans la liste lance la lecture."))

    def _star_playing(self):
        if self.film and self.film.video:
            return
        if self.film:
            key = f"{self.film.source_id}:{self.film.title.kind}:{self.film.title.id}"
            mine = self.store.my_list
            mine.remove(key) if key in mine else mine.insert(0, key)
            self.save_library()
            self._update_star()
        elif self.playing:
            self.toggle_favorite(self.playing[1], self.playing[0])
        elif self.mode == "tv" and self._selected():
            self.toggle_favorite(self._selected())

    def _update_star(self):
        on = bool(self.playing and f"{self.playing[0]}:{self.playing[1].id}" in self.store.favorites)
        if self.playing and self.playing[0] == self.loaded_source:
            on = self.is_favorite(self.playing[1])
        self._update_quality()
        if self.film:
            on = f"{self.film.source_id}:{self.film.title.kind}:{self.film.title.id}" in self.store.my_list
        self.star_button.setVisible(not (self.film and self.film.video))
        self.star_button.setIcon(icon("star-on", MINT) if on else icon("star"))
        place = (tr("de ma liste"), tr("à ma liste")) if self.film else (tr("des favoris"), tr("aux favoris"))
        self.star_button.setToolTip(tr("Retirer {0} (F2)").format(place[0]) if on else tr("Ajouter {0} (F2)").format(place[1]))

    def _tracks_menu(self):
        menu = QMenu(self)
        for kind, title in (("audio", tr("Audio")), ("sous-titres", tr("Sous-titres"))):
            found, active = self.player.tracks(kind)
            menu.addAction(title).setEnabled(False)
            if kind == "sous-titres" and self.film and self.film.key in self.subtitles:
                found = [t for t in found if t[0] == active or t[0] not in self.old_tracks]
            if kind == "sous-titres" and found:
                found = [(-1, tr("Aucun"))] + found
            for ident, name in found:
                action = menu.addAction(name.replace("&", "&&"))
                action.setCheckable(True)
                action.setChecked(ident == active)
                action.triggered.connect(lambda _=False, k=kind, i=ident: self.player.set_track(k, i))
            if not found:
                menu.addAction(tr("Rien à choisir")).setEnabled(False)
            if kind == "audio":
                part = menu.addMenu(tr("Voix claires"))
                for level, name in enumerate((tr("Désactivé"), tr("Normal"), tr("Fort"))):
                    action = part.addAction(name)
                    action.setCheckable(True)
                    action.setChecked(level == self.store.settings["voices"])
                    action.triggered.connect(lambda _=False, v=level: self.set_voices(v))
        if self.player.channel:
            menu.addSeparator()
            for kind, title in (("audio", tr("Décalage du son")), ("sous-titres", tr("Décalage des sous-titres"))):
                now = self.player.shifts[kind]
                if kind == "sous-titres" and self.film and self.film.key in self.subtitles:
                    now = self.subtitles[self.film.key][1]
                part = menu.addMenu(title + (f" ({now:+} ms)" if now else ""))
                for step in (-500, -100, 100, 500):
                    part.addAction(f"{tr('Avancer') if step < 0 else tr('Retarder')} de {abs(step)} ms",
                                   lambda k=kind, v=now + step: self._shift_track(k, v))
                part.addAction(tr("Remettre à zéro"), lambda k=kind: self._shift_track(k, 0))
                if kind == "sous-titres" and self.film and self.film.key in self.subtitles:
                    part.addSeparator()
                    part.addAction(tr("Caler sur une phrase…"), self._sync_subtitles)
        if self.film:
            if not self.film.video:
                menu.addAction(tr("Chercher des sous-titres en ligne…"), self._search_subtitles)
            menu.addAction(tr("Charger un fichier de sous-titres…"), self._load_subtitles)
        if self.film or self.show_replay:
            part = menu.addMenu(tr("Vitesse ({0:g}×)").format(self.player.rate).replace(".", comma()))
            for rate in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
                action = part.addAction(f"{rate:g}×".replace(".", comma()))
                action.setCheckable(True)
                action.setChecked(rate == self.player.rate)
                action.triggered.connect(lambda _=False, v=rate: self.player.set_rate(v))
        if self.player.channel:
            part = menu.addMenu(tr("Image"))
            for label, value in ((tr("Adaptée"), ""), ("16:9", "16:9"), ("4:3", "4:3"), (tr("Étirée"), "etire"),
                                 (tr("Remplie, sans bandes noires"), "rempli")):
                action = part.addAction(label)
                action.setCheckable(True)
                action.setChecked(value == self.player.picture)
                action.triggered.connect(lambda _=False, v=value: self._set_picture(v))
            family = self.family(self.player.channel)
            if family and not self.film and not self.show_replay:
                self._fill_quality(menu.addMenu(tr("Qualité")), self.player.channel)
            part = menu.addMenu(tr("Arrêt automatique") + (f" (à {clock(self.sleep_at)})" if self.sleep_at else ""))
            for minutes in (0, 30, 60, 90, 120):
                part.addAction(tr("Dans {0} minutes").format(minutes) if minutes else tr("Désactivé"),
                               lambda m=minutes: self._sleep_in(m))
            menu.addAction(tr("Infos du flux (I)"), self._show_facts)
            menu.addAction(tr("Voyant de connexion (C)"), self.health.toggle)
            menu.addAction(tr("Mini-lecteur (T)"), self.toggle_mini)
            menu.addAction(tr("Ouvrir dans un autre lecteur"),
                           lambda: self.open_outside(self.player.channel.url, self.player.channel.name))
        size = menu.sizeHint()
        menu.exec(self.tracks_button.mapToGlobal(QPoint(0, -size.height() - 4)))

    sleep_at = 0.0
    mini = False

    def _set_picture(self, value):
        self.player.picture = value
        self._new_picture()

    def _sleep_in(self, minutes):
        self.sleep_at = time.time() + minutes * 60 if minutes else 0.0

    def _show_facts(self):
        found = self.player.facts()
        if found:
            if self.seen_format and self.seen_format.video:
                found.insert(1, tr("Couleurs : {0}").format(self.seen_format.hdr or tr("normales (SDR)")))
            elif not self.seen_format:
                found.insert(1, tr("HDR et Atmos : non vérifiés, il faudrait une deuxième connexion à ta source."))
            QMessageBox.information(self, tr("Infos du flux"), "\n".join(found))

    def open_outside(self, url, name=""):
        """Donne l'adresse à un autre lecteur installé sur le PC."""
        if url.startswith((f"{stalker.SCHEME}://", f"{jellyfin.SCHEME}://")):       # l'adresse d'un portail se demande au dernier moment
            def done(found, error):
                if found:
                    self.open_outside(found, name)
                else:
                    QMessageBox.warning(self, APP_NAME, str(error))
            return self._run("autre lecteur", lambda: sources.plain(url), done)
        chosen = self.store.settings["outside_player"]
        program = Path(chosen) if chosen else self._find_vlc()
        if not program or not program.is_file():
            QMessageBox.information(self, APP_NAME, tr("Choisis d'abord un lecteur dans Réglages › Lecture."))
            return
        if not catalog.allowed(url):
            return
        if self.playing:                 # libère la connexion de l'abonnement
            self._stop()
        try:
            subprocess.Popen([str(program), url])
        except OSError:
            QMessageBox.warning(self, APP_NAME, tr("Ce lecteur ne s'est pas ouvert."))

    @staticmethod
    def _find_vlc():
        from eclatv.player import vlc
        folder = getattr(vlc, "plugin_path", None)
        found = Path(folder) / "vlc.exe" if folder else None
        return found if found and found.is_file() else Path(p) if (p := shutil.which("vlc")) else None

    def toggle_mini(self):
        """Petite fenêtre toujours visible, dans le coin de l'écran."""
        if not self.mini and (not self.playing or self.multi.on):
            return
        if self.isFullScreen():
            self.toggle_fullscreen()
        self.mini = not self.mini
        if self.mini:
            self.guide_panel.hide()
            self.normal_place = self.saveGeometry()
            self._layout()
            self.bar.hide()
            self.showNormal()
            self.setMinimumSize(320, 180)
            area = self.screen().availableGeometry()
            self.resize(480, 270)
            self.move(area.right() - 500, area.bottom() - 320)
            self.fullscreen_timer.start()
        else:
            self.fullscreen_timer.stop()
            self.bar.show()
            self.setMinimumSize(980, 600)
            self.restoreGeometry(self.normal_place)
            self._layout()
        if sys.platform == "win32":      # sans recréer la fenêtre, ce qui couperait la vidéo
            import ctypes
            ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(int(self.winId())),
                                              ctypes.c_void_p(-1 if self.mini else -2), 0, 0, 0, 0, 0x13)

    def _load_subtitles(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Choisir des sous-titres"), "",
                                              tr("Sous-titres (*.srt *.ass *.ssa *.vtt *.sub)"))
        if path:
            self._use_subtitles(path)

    def _use_subtitles(self, path):
        if self.film:
            self.subtitles[self.film.key] = [path, 0]
            self._subtitles_turn = -1
            self._subtitles_again()

    _subtitles_turn = -1

    def _subtitles_again(self):
        """Remet les sous-titres choisis à chaque ouverture du film."""
        kept = self.subtitles.get(self.film.key) if self.film else None
        if not kept or self._subtitles_turn == self.player._turn or not Path(kept[0]).exists():
            return
        self._subtitles_turn = self.player._turn
        self.old_tracks = set()
        self._put_subtitles()

    def _put_subtitles(self):
        if not self.film or self.film.key not in self.subtitles:
            return
        path, milliseconds = self.subtitles[self.film.key]
        if milliseconds:
            language = self.store.settings["subtitle_language"].split(",")[-1]
            try:
                path = subtitles.shifted(path, milliseconds / 1000, self.store.folder / "sous-titres", language) or path
            except OSError:
                pass
        self.player.add_subtitles(QUrl.fromLocalFile(str(path)).toString(QUrl.ComponentFormattingOption.FullyEncoded))

    def _shift_track(self, kind, milliseconds):
        if kind == "sous-titres" and self.film and self.film.key in self.subtitles:
            self.subtitles[self.film.key][1] = milliseconds
            self.old_tracks.add(self.player.tracks(kind)[1])     # VLC ne sait pas retirer l'ancienne version
            self.shift_timer.start()                             # plusieurs clics de suite : un seul fichier
        else:
            if self.film and self.film.blend:                        # réglé à la main : gardé pour la prochaine fois
                milliseconds = milliseconds or self.film.blend.auto.setdefault(kind, self.film.blend.shifts.get(kind, 0))
                self.film.blend.auto.setdefault(kind, self.film.blend.shifts.get(kind, 0))
                self.film.blend.shifts[kind] = milliseconds
                if pair := self.film.pairs.get(kind):
                    self.store.aligned[pair] = -milliseconds
                    self.save()
            self.player.shift(kind, milliseconds)

    def shift_subtitles(self, milliseconds):
        self._shift_track("sous-titres", milliseconds)

    def _search_subtitles(self):
        if not self.store.subtitles_key:
            box = QMessageBox(QMessageBox.Icon.Information, tr("Sous-titres en ligne"),
                              tr("Il faut une clé OpenSubtitles, gratuite. Elle se crée sur opensubtitles.com et se colle "
                                 "dans Réglages › Sous-titres."), parent=self)
            go = box.addButton(tr("Ouvrir les réglages"), QMessageBox.ButtonRole.AcceptRole)
            box.addButton(tr("Plus tard"), QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is go:
                self.open_settings(tr("Sous-titres"))
            return
        film = self.film
        dialog = SearchDialog(self, film)
        if dialog.exec() == QDialog.DialogCode.Accepted and self.film and self.film.key == film.key:
            self._use_subtitles(dialog.path)

    def _sync_subtitles(self):
        if self.film and self.film.key in self.subtitles:
            self._sync = SyncDialog(self, self.subtitles[self.film.key][0])
            self._sync.show()

    def _volume_changed(self, value):
        if self.store.settings["channel_volume"] and self.playing and not self.film and not self.show_replay:
            self.store.volumes[f"{self.playing[0]}:{self.playing[1].id}"] = value
        else:
            self.store.volume = value
        if self.muted and value:
            self.toggle_mute()
        self.player.set_volume(value)
        self.multi.set_volume(value)
        self.volume_timer.start()

    def toggle_mute(self):
        self.muted = not self.muted
        self.player.set_muted(self.muted)
        self.multi.set_muted(self.muted)
        self.mute_button.setIcon(icon("mute" if self.muted else "sound"))
        self.mute_button.setToolTip(tr("Remettre le son (M)") if self.muted else tr("Couper le son (M)"))

    # --- Plein écran ---
    def toggle_fullscreen(self):
        if self.mini:
            self.toggle_mini()
        entering = not self.isFullScreen()
        if entering and not self.stage.isVisible():
            return                       # rien à agrandir dans le mur d'affiches
        self.entering = entering
        if entering:
            self.was_maximized = self.isMaximized()
            self.guide_panel.hide()
            self._layout()
            self.showFullScreen()
            self.mouse_time = time.monotonic()
            self.fullscreen_timer.start()
        else:
            self.fullscreen_timer.stop()
            self.showMaximized() if self.was_maximized else self.showNormal()
            self.bar.show()
            self.multi.top.show()
            self.stage.unsetCursor()
            self._layout()
        self.entering = False

    def _watch_mouse(self):
        # VLC peut garder les mouvements de souris pour lui : on lit la position directement.
        place = QCursor.pos()
        if place != self.mouse_place:
            self.mouse_place, self.mouse_time = place, time.monotonic()
        over = self.bar.isVisible() and self.bar.rect().contains(self.bar.mapFromGlobal(place))
        busy = over or QApplication.activePopupWidget() or (self.last_state != "lecture" and not self.multi.on)
        show = bool(busy) or time.monotonic() - self.mouse_time < 2.5
        if show != self.bar.isVisible():
            self.bar.setVisible(show)
            self.multi.top.setVisible(show)
            self.stage.unsetCursor() if show else self.stage.setCursor(Qt.CursorShape.BlankCursor)

    def _escape(self):
        if self.mini:
            return self.toggle_mini()
        if self.isFullScreen():
            self.toggle_fullscreen()
        elif self.film:
            self._leave_video()
        elif self.multi.on:
            self._leave_multi(True)
        elif self.mode == "sport" and self.sport.search.text():
            self.sport.search.clear()
        elif self.mode in ("videos", "sport"):
            self.show_mode("home")
        elif self.mode == "home":
            return
        elif self.mode != "tv":
            if self.vod.stack.currentIndex() == 2:
                self.vod.leave_person()
            elif self.vod.stack.currentIndex():
                self.vod.close_sheet()
            elif self.vod.genre and not self.vod.search.text():
                self.vod.leave_genre()
            else:
                self.vod.search.clear()
        elif self.search.text():
            self.search.clear()
        elif self.guide_panel.isVisible():
            self.toggle_guide()

    def _focus_search(self):
        if self.isFullScreen():
            self.toggle_fullscreen()
        if self.film:
            self._leave_video()
        if self.mode in ("videos", "home"):
            self.show_mode("tv")
        if self.mode != "tv":
            self.vod.stack.setCurrentIndex(0)
        if self.mode == "sport":
            return self.sport.search.setFocus()
        box = self.vod.search if self.mode != "tv" else self.guide_panel.search if self.guide_panel.isVisible() else self.search
        box.setFocus()
        box.selectAll()

    def save(self):
        try:
            self.store.save()
        except OSError:
            self.info.setText(tr("Réglages non enregistrés : disque plein ou protégé ?"))

    def closeEvent(self, event):
        waiting = [i for i in self.transfers.items if i.recording and i.state in (ACTIVE, SCHEDULED)]
        if waiting and not self.closing_agreed:
            running = any(i.state == ACTIVE for i in waiting)
            box = QMessageBox(QMessageBox.Icon.Question, tr("Fermer EclaTV ?"),
                              (tr("Un enregistrement est en cours : il s'arrêtera.") if running else
                               tr("« {0} » est prévu ({1}). Il ne se fera pas si EclaTV est fermé à cette heure-là.").format(waiting[-1].title, when(waiting[-1]))), parent=self)
            close = box.addButton(tr("Fermer quand même"), QMessageBox.ButtonRole.DestructiveRole)
            reduce = box.addButton(tr("Réduire la fenêtre"), QMessageBox.ButtonRole.AcceptRole)
            box.setDefaultButton(reduce)
            box.exec()
            if box.clickedButton() is not close:
                if box.clickedButton() is reduce:
                    self.showMinimized()
                event.ignore()
                return
            self.closing_agreed = True
        self.transfer_timer.stop()
        self.health.timer.stop()
        self.health.hide()
        self._save_film()
        self.next_timer.stop()
        self.save()
        self.hide()
        self.player.close()
        self.multi.close_players()
        self.transfers.close()
        keep_awake(False)
        self.guide.close()
        event.accept()


def keep_awake(screen: bool, work: bool = False) -> None:
    """Empêche la mise en veille : écran et PC pendant la lecture, PC seul pendant un enregistrement."""
    if sys.platform == "win32":
        import ctypes
        flags = 0x80000000 | (0x3 if screen else 0x1 if work else 0)
        ctypes.windll.kernel32.SetThreadExecutionState(flags)


def main(store: Store) -> int:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{APP_NAME}.App")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(icon("app"))
    app.setStyle("Fusion")
    theme.fonts()
    app.setStyleSheet(STYLE)
    if "--retirer-code" in sys.argv:
        store.set_code("")
    if not choose_at_start(store):
        return 0
    window = Window(store)
    window.show()
    return app.exec()
