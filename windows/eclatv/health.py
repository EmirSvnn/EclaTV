"""Petit voyant posé sur la vidéo : réseau, Internet, serveur de la source et flux."""
from __future__ import annotations

import socket
import time
from collections import deque
from dataclasses import dataclass
from urllib.parse import urlsplit

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtNetwork import QNetworkInformation
from PySide6.QtWidgets import QWidget

from eclatv.i18n import comma, tr
from eclatv.theme import SOFT, TEXT

GOOD, FAIR, BAD, WAIT = "#3ddc75", "#ffc14d", "#ff6b5e", "#8a8f98"
EVERY = 15                    # secondes entre deux mesures du réseau
SHOWN = 9                     # secondes d'affichage quand tout va bien
SLOW = 180                    # millisecondes


@dataclass
class Line:
    name: str
    text: str
    color: str = GOOD


def reach(host: str, port: int, wait: float = 3) -> int:
    """Durée d'une simple connexion, en millisecondes. -1 : pas de réponse. Rien n'est demandé ni envoyé."""
    begun = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=wait):
            return max(1, round((time.perf_counter() - begun) * 1000))
    except (OSError, UnicodeError):
        return -1


def measure(address: str) -> tuple[int, int | None]:
    """(Internet, serveur). Le serveur vaut None pour un fichier du PC."""
    internet = reach("1.1.1.1", 443)
    if internet < 0:
        internet = reach("8.8.8.8", 443)
    parts = urlsplit(address)
    if parts.scheme not in ("http", "https", "rtmp", "rtsp") or not parts.hostname:
        return internet, None
    try:
        port = parts.port
    except ValueError:
        port = None
    return internet, reach(parts.hostname, port or {"https": 443, "rtmp": 1935, "rtsp": 554}.get(parts.scheme, 80))


def link() -> str:
    """« cable », « wifi », « mobile », « autre » ou « coupe »."""
    if not QNetworkInformation.instance():
        QNetworkInformation.loadDefaultBackend()
    known = QNetworkInformation.instance()
    if not known:
        return "autre"
    if known.supports(QNetworkInformation.Feature.Reachability) \
            and known.reachability() == QNetworkInformation.Reachability.Disconnected:
        return "coupe"
    medium = known.transportMedium() if known.supports(QNetworkInformation.Feature.TransportMedium) else None
    kinds = QNetworkInformation.TransportMedium
    return {kinds.Ethernet: "cable", kinds.WiFi: "wifi", kinds.Cellular: "mobile"}.get(medium, "autre")


def judge(network: str, internet: int, server: int | None, need: float, cuts: int, lost: float,
          playing: bool) -> tuple[list[Line], str, str]:
    """Les lignes du voyant, puis le verdict et sa couleur. « need » en Mbit/s, « lost » de 0 à 1."""
    number = lambda value: f"{value:.1f}".replace(".", comma())
    answers = lambda ms: Line("", tr("Répond en {0} ms").format(ms), GOOD if ms < SLOW else FAIR) if ms >= 0 else \
        Line("", tr("Ne répond pas"), BAD)
    name, text = {"cable": (tr("Câble"), tr("Connexion filaire")), "wifi": (tr("Wi-Fi"), tr("Connexion sans fil")),
                  "mobile": (tr("Mobile"), tr("Partage de connexion")), "coupe": (tr("Réseau"), tr("Déconnecté"))}.get(
                      network, (tr("Réseau"), tr("Connecté")))
    # Si Internet ou la source répond, le réseau n'est pas coupé, quoi qu'en dise Windows.
    offline = network == "coupe" and internet < 0 and (server is None or server < 0)
    lines = [Line(name, tr("Déconnecté") if offline else text if network != "coupe" else tr("Connecté"), BAD if offline else GOOD)]
    web = answers(internet)
    if internet < 0 and playing and server is not None and server >= 0:
        web = Line("", tr("Non mesuré"), WAIT)       # certains réseaux bloquent ces adresses
    lines.append(Line(tr("Internet"), web.text, web.color))
    if server is not None:
        own = answers(server)
        if server < 0 and playing and not cuts:  # la vidéo passe : le serveur va bien
            own = Line("", tr("Répond"), GOOD)
        lines.append(Line(tr("Serveur"), own.text, own.color))
    if playing:
        text = tr("besoin {0} Mb/s").format(number(need)) if need > 0 else tr("en lecture")
        color = BAD if cuts >= 3 else FAIR if cuts or lost > .05 else GOOD
        if cuts:
            text = tr("{0} coupure{1} en 2 min").format(cuts, 's' if cuts > 1 else '')
        elif lost > .05:
            text = tr("images perdues")
        lines.append(Line(tr("Flux"), text, color))
    if offline:
        return lines, tr("Pas de réseau"), BAD
    if web.color == BAD:
        return lines, tr("Internet ne répond pas"), BAD
    if server is not None and lines[2].color == BAD:
        return lines, tr("Le serveur de ta source ne répond pas"), BAD
    if cuts:
        slow = internet >= SLOW
        text = tr("Ta connexion est lente") if slow else \
            tr("Wi-Fi ou serveur instable") if network == "wifi" else tr("Le serveur de ta source est instable")
        return lines, text, BAD if cuts >= 3 else FAIR
    if lost > .05:
        return lines, tr("Le PC a du mal à suivre"), FAIR
    if any(line.color == FAIR for line in lines):
        return lines, tr("Un peu lent, mais ça passe"), FAIR
    return lines, tr("Tout va bien"), GOOD


class Panel(QWidget):
    """Fenêtre sans cadre : la vidéo de VLC recouvrirait un simple élément posé dessus."""

    def __init__(self, parent):
        flags = Qt.WindowType
        super().__init__(parent, flags.Tool | flags.FramelessWindowHint | flags.WindowTransparentForInput
                         | flags.WindowDoesNotAcceptFocus | flags.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.lines, self.verdict, self.color = [], "", GOOD

    def tell(self, lines, verdict, color):
        self.lines, self.verdict, self.color = lines, verdict, color
        metrics = self.fontMetrics()
        self.name_width = max([metrics.horizontalAdvance(line.name) for line in lines] + [50]) + 52
        width = max([self.name_width + metrics.horizontalAdvance(line.text) for line in lines]
                    + [metrics.horizontalAdvance(verdict) + 40]) + 30
        self.setFixedSize(max(230, width), len(lines) * 23 + 52)
        self.setAccessibleName(verdict)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 34), 1))
        p.setBrush(QColor(14, 10, 16, 215))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)
        bold = QFont(self.font())
        bold.setWeight(QFont.Weight.Bold)

        def dot(y, color):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(QPoint(18, y), 4, 4)
        left = Qt.AlignmentFlag.AlignVCenter
        for i, line in enumerate(self.lines):
            y = 10 + i * 23
            dot(y + 11, line.color)
            p.setFont(bold)
            p.setPen(QColor(TEXT))
            p.drawText(QRect(32, y, self.name_width, 22), left, line.name)
            p.setFont(self.font())
            p.setPen(QColor(SOFT if line.color == GOOD else TEXT))
            p.drawText(QRect(self.name_width, y, self.width(), 22), left, line.text)
        y = 10 + len(self.lines) * 23 + 4
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.drawLine(14, y, self.width() - 14, y)
        dot(y + 18, self.color)
        p.setFont(bold)
        p.setPen(QColor(self.color))
        p.drawText(QRect(32, y + 7, self.width(), 22), left, self.verdict)


class Health:
    """Mesure de temps en temps, et montre le voyant quand il est utile."""

    def __init__(self, window):
        self.window = window
        self.panel = Panel(window)
        self.net: tuple = ()             # dernière mesure
        self.asked = 0.0
        self.until = 0.0
        self.pinned = False              # touche C
        self.cuts: deque = deque(maxlen=20)
        self.last_pictures = (0, 0)
        self.lost = 0.0
        self.timer = QTimer(window, interval=1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    @property
    def mode(self):
        return self.window.store.settings["health"]

    def opened(self):
        """Une vidéo s'ouvre."""
        self.net, self.asked, self.until = (), 0.0, 0.0
        self.cuts.clear()
        self.last_pictures, self.lost = (0, 0), 0.0

    def started(self):
        self.until = max(self.until, time.time() + SHOWN)

    def cut(self):
        self.cuts.append(time.time())
        self.until = time.time() + SHOWN * 2
        self.asked = min(self.asked, time.time() - EVERY + 2)     # une nouvelle mesure, vite

    def toggle(self):
        self.pinned = not self.pinned
        self.tick()

    def hide(self):
        self.panel.hide()

    def tick(self):
        window, now = self.window, time.time()
        busy = window.playing or window.film
        place = window.video if window.last_state in ("lecture", "pause") else window.status
        if not busy or window.multi.on or window.mini or window.isMinimized() or not place.isVisible() \
                or self.mode == "jamais" and not self.pinned:
            return self.panel.hide()
        channel = window.player.channel
        address = str(channel.url) if channel else ""
        if now - self.asked >= EVERY:
            self.asked = now

            def done(result, error, address=address):
                if result and window.player.channel and str(window.player.channel.url) == address:
                    self.net = result
            window._run("voyant", lambda: measure(address), done)
        if not self.net:
            return self.panel.hide()
        while self.cuts and now - self.cuts[0] > 120:
            self.cuts.popleft()
        need, shown, lost = window.player.flow()
        new, gone = shown + lost - sum(self.last_pictures), lost - self.last_pictures[1]
        if new >= 100:
            self.lost, self.last_pictures = max(0.0, gone / new), (shown, lost)
        elif new < 0:
            self.last_pictures = (shown, lost)
        playing = window.last_state in ("lecture", "pause")
        lines, verdict, color = judge(link(), *self.net, need, len(self.cuts), self.lost, playing)
        if color == BAD:
            self.until = now + 3
        if not (self.pinned or self.mode == "toujours" or now < self.until):
            return self.panel.hide()
        self.panel.tell(lines, verdict, color)
        corner = place.mapToGlobal(QPoint(place.width() - self.panel.width() - 14, 14))
        self.panel.move(corner)
        if not self.panel.isVisible():
            self.panel.show()
