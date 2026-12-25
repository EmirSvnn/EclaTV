"""Recevoir une source depuis un téléphone : une page ouverte sur le réseau de la maison, le temps d'un envoi."""
from __future__ import annotations

import html
import http.server
import secrets
import socket
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from eclatv import APP_NAME, i18n, qrcodegen
from eclatv.i18n import tr

MOST = 16 * 1024
FIELDS = ("kind", "name", "server", "user", "password", "link", "portal", "mac", "jserver", "juser", "jpassword")
STYLE = """*{box-sizing:border-box}body{margin:0;background:#0f0d14;color:#f4f1f8;font:17px system-ui,sans-serif;padding:26px 20px}
main{max-width:460px;margin:auto}h1{font-size:24px;margin:0 0 6px}p{color:#aaa3b8;margin:0 0 22px;line-height:1.45}
label{display:block;margin:0 0 16px}input,select,button{display:block;width:100%;font:inherit;border-radius:12px;padding:14px;margin-top:6px}
input,select{background:#1d1926;color:inherit;border:1px solid #3a3348}button{border:0;background:#ff4f9a;color:#20000f;font-weight:700;margin-top:8px}
fieldset{border:0;padding:0;margin:0}fieldset[hidden]{display:none}
#remplir{background:#1d1926;border-radius:16px;padding:14px;margin:0 0 22px}textarea{display:block;width:100%;font:inherit;border-radius:12px;padding:14px;background:#0f0d14;color:inherit;border:1px solid #3a3348}
small{display:block;color:#aaa3b8;margin:8px 2px 12px;line-height:1.4}.bouton{border:1px solid #ff4f9a;border-radius:12px;padding:13px;text-align:center;font-weight:700;margin:0}.bouton input{display:none}
#remplir div:not(:empty){margin-top:12px;line-height:1.4}.oui{color:#7be3b0}.non{color:#ffb357}#remplir img{display:block;max-width:100%;max-height:60vh;margin:12px auto 0;border-radius:10px}#remplir img[hidden]{display:none}.plein{border-color:#7be3b0}.doute{border:2px solid #ffb357}"""
FILES = {"remplir.js": "remplir.js", "tesseract.js": "tesseract.js", "worker.js": "worker.js", "core.js": "core.js",
         "eng.traineddata.gz": "eng.bin"}      # lecture des captures d'écran, faite par le téléphone lui-même


def local_address() -> str:
    """L'adresse de ce PC sur le réseau de la maison. Rien n'est envoyé : l'ouverture suffit à la connaître."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        except OSError:
            return ""


def page(body: str) -> bytes:
    return (f'<!doctype html><html lang="{i18n.language}"><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{APP_NAME}</title><style>{STYLE}</style>'
            f"<main>{body}</main></html>").encode()


def form(code: str) -> bytes:
    box = lambda label, name, kind="text", hint="": (
        f'<label>{html.escape(label)}<input name="{name}" type="{kind}" placeholder="{html.escape(hint)}" '
        'autocapitalize="off" autocorrect="off" autocomplete="off" spellcheck="false"></label>')
    return page(f"""<h1>{html.escape(tr("Ajouter une source"))}</h1><p>{html.escape(tr("Ce que tu tapes ici part directement vers ton PC, sans passer par Internet."))}</p>
<div id="remplir"></div><form method="post"><label>{html.escape(tr("Type de source"))}<select name="kind" id="k"><option value="xtream">{html.escape(tr("Codes Xtream"))}</option>
<option value="m3u">{html.escape(tr("Liste M3U"))}</option><option value="stalker">{html.escape(tr("Portail Stalker"))}</option><option value="jellyfin">Jellyfin</option></select></label>
<fieldset id="xtream">{box(tr("Serveur"), "server", "text", "http://…")}{box(tr("Identifiant"), "user")}{box(tr("Mot de passe"), "password")}</fieldset>
<fieldset id="m3u" hidden>{box(tr("Lien M3U"), "link", "text", "https://…")}</fieldset>
<fieldset id="stalker" hidden>{box(tr("Adresse du portail"), "portal", "text", "http://…/c/")}{box(tr("Adresse MAC"), "mac", "text", "00:1A:79:…")}</fieldset>
<fieldset id="jellyfin" hidden>{box(tr("Adresse de Jellyfin"), "jserver", "text", "http://192.168.1.20:8096")}{box(tr("Identifiant"), "juser")}{box(tr("Mot de passe"), "jpassword")}</fieldset>
{box(tr("Nom (facultatif)"), "name")}<button>{html.escape(tr("Envoyer au PC"))}</button></form>
<script>k.onchange=()=>{{for(const f of document.querySelectorAll("fieldset"))f.hidden=f.id!=k.value}}</script>
<script src="/{code}/remplir.js"></script><script>Remplir.branche({{kind:"kind",server:"server",user:"user",password:"password",link:"link",portal:"portal",mac:"mac"}})</script>""")


class Post(QObject):
    """Le serveur de cette page. Il se ferme après un envoi, ou après dix mauvais codes."""
    received = Signal(dict)

    def __init__(self, parent=None, host: str = "0.0.0.0"):
        super().__init__(parent)
        post = self
        self.code = secrets.token_urlsafe(9)
        self.wrong, self.done = 0, False

        class Answer(http.server.BaseHTTPRequestHandler):
            timeout = 20

            def _reply(self, body, status=200, kind="text/html; charset=utf-8"):
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(body)

            def _known(self):
                given = urlsplit(self.path).path.strip("/").split("/")[0]
                if not post.done and post.wrong < 10 and secrets.compare_digest(given.encode(), post.code.encode()):
                    return True
                if given != "favicon.ico":
                    post.wrong += 1
                self._reply(page(f"<h1>{APP_NAME}</h1><p>{html.escape(tr('Ce lien ne sert plus. Affiche un nouveau code sur le PC.'))}</p>"), 404)
                return False

            def do_GET(self):
                if not self._known():
                    return
                name = urlsplit(self.path).path.strip("/").partition("/")[2]
                if not name:
                    return self._reply(form(post.code))
                if name not in FILES:
                    return self._reply(b"", 404)
                self._reply((Path(__file__).parent / "telephone" / FILES[name]).read_bytes(),
                            kind="text/javascript; charset=utf-8" if name.endswith(".js") else "application/octet-stream")

            def do_POST(self):
                size = self.headers.get("Content-Length") or ""
                if not self._known():
                    return
                if not size.isdigit() or int(size) > MOST:
                    return self._reply(page(tr("Envoi refusé")), 413)
                given = parse_qs(self.rfile.read(int(size)).decode("utf-8", "replace"))
                values = {n: given.get(n, [""])[0].strip() for n in FIELDS}
                if values["kind"] not in ("xtream", "m3u", "stalker", "jellyfin"):
                    return self._reply(page(tr("Envoi refusé")), 400)
                post.done = True
                self._reply(page(f"<h1>{html.escape(tr('C’est envoyé'))}</h1><p>{html.escape(tr('La suite se passe sur ton PC. Tu peux fermer cette page.'))}</p>"))
                post.received.emit(values)

            def log_message(self, *_):
                pass
        self.server = http.server.ThreadingHTTPServer((host, 0), Answer)
        self.server.daemon_threads = True
        self.server.handle_error = lambda *_: None
        threading.Thread(target=self.server.serve_forever, daemon=True, name="telephone").start()

    def address(self) -> str:
        return f"http://{local_address()}:{self.server.server_port}/{self.code}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def draw(text: str, size: int = 260) -> QPixmap:
    code = qrcodegen.QrCode.encode_text(text, qrcodegen.QrCode.Ecc.MEDIUM)
    side = code.get_size() + 8                     # quatre cases blanches autour, exigées par la norme
    image = QImage(side, side, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    for y in range(code.get_size()):
        for x in range(code.get_size()):
            if code.get_module(x, y):
                image.setPixelColor(x + 4, y + 4, QColor("black"))
    return QPixmap.fromImage(image.scaled(size // side * side, size // side * side))


class PhoneDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.values: dict | None = None
        self.setWindowTitle(tr("Depuis mon téléphone"))
        self.post = Post(self)
        self.post.received.connect(self._got, Qt.ConnectionType.QueuedConnection)
        address = self.post.address()
        code = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        code.setPixmap(draw(address))
        code.setAccessibleName(address)
        text = QLabel(tr("1. Connecte ton téléphone au même Wi-Fi que ce PC.\n2. Vise ce code avec l'appareil photo.\n"
                         "3. Colle le message reçu ou mets une capture d'écran, vérifie, puis envoie."), wordWrap=True)
        link = QLabel(address, objectName="soft", wordWrap=True, textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse)
        note = QLabel(tr("Si Windows demande une autorisation pour Python, accepte pour les réseaux privés. "
                         "La page se ferme avec cette fenêtre, et ce code ne sert qu'une fois."), objectName="soft", wordWrap=True)
        cancel = QPushButton(tr("Annuler"), autoDefault=False)
        cancel.clicked.connect(self.reject)
        side = QVBoxLayout()
        side.setSpacing(14)
        for widget in (text, link, note):
            side.addWidget(widget)
        side.addStretch()
        side.addWidget(cancel, 0, Qt.AlignmentFlag.AlignRight)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)
        layout.addWidget(code)
        layout.addLayout(side, 1)
        self.setMinimumWidth(620)
        if not local_address():
            text.setText(tr("Ce PC n'est relié à aucun réseau."))

    def _got(self, values):
        self.values = values
        self.accept()

    def done(self, result):
        self.post.close()
        super().done(result)
