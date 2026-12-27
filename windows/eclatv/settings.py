"""Page Réglages. Chaque option agit réellement sur l'application."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QLocale, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton,
                               QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from eclatv.i18n import comma, tr
from eclatv.news import News, since
from eclatv.plans_view import Plans
from eclatv import APP_NAME, VERSION, catalog, i18n, sources, theme
from eclatv import pictures as shop
from eclatv.guide_view import clock, day_name
from eclatv.models import fold
from eclatv.profiles import Manage, ask_code, new_code
from eclatv.share_view import SharePage
from eclatv.store import DEFAULTS
from eclatv.theme import LOOKS, MINT


# Guides publics tenus par des tiers ; EclaTV ne les contrôle pas.
PUBLIC = "https://epgshare01.online/epgshare01/epg_ripper_{}.xml.gz"
COUNTRIES = ((tr("France"), "FR1"), (tr("Allemagne"), "DE1"), (tr("Australie"), "AU1"), (tr("Canada"), "CA2"), (tr("Espagne"), "ES1"),
             (tr("États-Unis"), "US2"), (tr("Irlande"), "IE1"), (tr("Italie"), "IT1"), (tr("Royaume-Uni"), "UK1"), (tr("Pays-Bas"), "NL1"), (tr("Pologne"), "PL1"),
             (tr("Portugal"), "PT1"), (tr("Roumanie"), "RO1"), (tr("Turquie"), "TR1"))
BACKUPS = ((tr("France"), "FR"), (tr("Turquie"), "TR"), (tr("Royaume-Uni"), "GB"), (tr("Allemagne"), "DE"), (tr("Belgique"), "BE"),
           (tr("Canada"), "CA"), (tr("Espagne"), "ES"), (tr("États-Unis"), "US"), (tr("Italie"), "IT"), (tr("Pays-Bas"), "NL"),
           (tr("Pologne"), "PL"), (tr("Portugal"), "PT"), (tr("Roumanie"), "RO"), (tr("Suisse"), "CH"))


class Pages(QWidget):
    """Rubriques à gauche, réglages à droite, et une recherche qui mène au bon réglage."""

    def __init__(self):
        super().__init__()
        self.words: list[list[tuple[str, QWidget]]] = []
        self.search = QLineEdit(placeholderText=tr("Chercher un réglage"), clearButtonEnabled=True)
        self.search.textChanged.connect(self._look)
        self.names = QListWidget()
        self.names.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        self.names.currentRowChanged.connect(self.stack.setCurrentIndex)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(self.search)
        left.addWidget(self.names, 1)
        box = QWidget()
        box.setFixedWidth(230)
        box.setLayout(left)
        left.setContentsMargins(0, 0, 0, 0)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(22)
        layout.addWidget(box)
        layout.addWidget(self.stack, 1)

    def add(self, title):
        body = QWidget(objectName="sheet")
        column = QVBoxLayout(body)
        column.setContentsMargins(4, 2, 16, 12)
        column.setSpacing(16)
        column.addWidget(QLabel(title, objectName="brand"))
        form = QFormLayout()
        form.setVerticalSpacing(13)
        form.setHorizontalSpacing(20)
        column.addLayout(form)
        column.addStretch()
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(body)
        self.stack.addWidget(area)
        self.names.addItem(title)
        self.words.append([])
        if self.names.count() == 1:
            self.names.setCurrentRow(0)
        return form

    def know(self, text, widget):
        """Rend ce réglage trouvable par la recherche."""
        self.words[-1].append((fold(text), widget))

    def go(self, title):
        for i in range(self.names.count()):
            if self.names.item(i).text() == title:
                self.names.setCurrentRow(i)

    def _look(self, text):
        wanted, first = fold(text).split(), None
        for place, page in enumerate(self.words):
            title = fold(self.names.item(place).text())
            found = [w for words, w in page if all(x in f"{title} {words}" for x in wanted)]
            self.names.item(place).setHidden(bool(wanted) and not found)
            for _, widget in page:
                hit = bool(wanted) and widget in found
                if widget.property("found") != hit:
                    widget.setProperty("found", hit)
                    widget.style().unpolish(widget)
                    widget.style().polish(widget)
            if wanted and found and first is None:
                first = place, found[0]
        if first:
            self.names.setCurrentRow(first[0])
            self.stack.widget(first[0]).ensureWidgetVisible(first[1])


def number(value: int) -> str:
    return f"{value:,}".replace(",", {"en": ",", "tr": "."}.get(i18n.language, "\u202f"))


def long_day(stamp: float) -> str:
    day = time.localtime(stamp)
    return f"{day.tm_mday} {month_names()[day.tm_mon - 1]} {day.tm_year}"


def month_names():
    locale = QLocale({"en": "en_GB", "tr": "tr_TR"}.get(i18n.language, "fr_FR"))
    return [locale.monthName(m) for m in range(1, 13)]


def moment(stamp: float) -> str:
    day = datetime.fromtimestamp(stamp)
    return tr("{0} à {1}").format(day_name(day), clock(stamp))


class Settings(QDialog):
    def __init__(self, window, page_name=""):
        super().__init__(window)
        self.window, self.store = window, window.store
        self.values = dict(self.store.settings)
        self.source = self.store.source(window.loaded_source)
        self.guide_changed = False
        self.setWindowTitle(tr("Réglages"))
        self.setMinimumSize(960, 640)
        self.keys_changed = False
        tabs = self.pages = Pages()

        page = self._page(tabs, tr("Sources"))
        self._account(page)
        self._check(page, "mix_sources", tr("Mélanger deux sources"),
                    tr("Pour deux sources qui se complètent. La principale passe d'abord ; l'autre ajoute ce qui manque et sert de secours."))

        page = self._page(tabs, tr("Apparence"))
        self._choice(page, "language", tr("Langue de l'application"),
                     ((tr("Même langue que Windows"), "auto"), ("Français  (French)", "fr"), ("English  (Anglais)", "en"),
                      ("Türkçe  (Turc)", "tr")), tr("Au prochain démarrage."))
        self._choice(page, "look", tr("Ambiance"), [(tr(value[0]), key) for key, value in LOOKS.items()])
        self._choice(page, "zoom", tr("Taille de l'interface"),
                     ((tr("Petite"), 90), (tr("Normale"), 100), (tr("Grande"), 115), (tr("Très grande"), 135)))
        self._choice(page, "poster_size", tr("Taille des affiches"),
                     ((tr("Petites"), 130), (tr("Normales"), 162), (tr("Grandes"), 200)))
        self._check(page, "solid", tr("Réduire la transparence"),
                    tr("Fonds unis, sans lueur ni image d'ambiance : plus lisible, et plus léger pour le PC."))
        page.addRow("", self._note(tr("Ces quatre réglages changent au prochain démarrage de EclaTV.")))
        self._check(page, "calm", tr("Réduire les animations"),
                    tr("Ni fondus ni glissements, et le titre à la une ne change plus tout seul."))

        page = self._page(tabs, tr("Catégories"))
        sort = QPushButton(tr("Choisir et ranger les catégories…"), autoDefault=False, enabled=bool(self.source))
        sort.clicked.connect(lambda: window.open_categories(self))
        page.addRow(sort)
        page.addRow(self._note(tr("Coche ce que tu veux voir, déplace les lignes, mets un pays en premier. Chaque profil a son choix. "
                                  "Aussi avec un clic droit sur une catégorie.")))
        tabs.know(tr("catégories masquer ordre pays rangées accueil organiser"), sort)

        page = self._page(tabs, tr("Démarrage et mises à jour"))
        self._choice(page, "start_page", tr("Ouvrir EclaTV sur"),
                     ((tr("Accueil"), "home"), ("TV", "tv"), (tr("Films"), "film"), (tr("Séries"), "serie"),
                      (tr("Sport"), "sport"), (tr("Mes vidéos"), "videos")))
        self._check(page, "resume", tr("Relancer la dernière chaîne au démarrage"))
        self._check(page, "ask_profile", tr("Demander « Qui regarde ? », dès deux profils"))
        self._choice(page, "refresh", tr("Mettre à jour les chaînes et le guide"),
                     ((tr("À chaque démarrage"), "lancement"), (tr("Une fois par jour"), "jour"),
                      (tr("Seulement à la main"), "jamais")))
        self._check(page, "updates", tr("Prévenir quand une nouvelle version d'EclaTV est disponible"),
                    tr("EclaTV demande à GitHub, une fois par démarrage, quelle est la dernière version."))
        self.check_update = QPushButton(tr("Chercher une mise à jour maintenant"), autoDefault=False)
        self.check_update.clicked.connect(self._look_update)
        page.addRow(self.check_update)
        tabs.know(tr("mise à jour version nouvelle"), self.check_update)
        news = QPushButton(tr("Voir les nouveautés"), autoDefault=False, enabled=bool(since("")))
        news.clicked.connect(lambda: News(self, since("")).open())
        page.addRow(news)
        tabs.know(tr("Nouveautés"), news)
        self.update_words = self._note(tr("Version installée : {0}").format(VERSION.removesuffix(".0")))
        page.addRow(self.update_words)

        page = self._page(tabs, tr("Chaînes"))
        self._choice(page, "channel_order", tr("Ordre des chaînes"),
                     ((tr("Celui de la source"), "source"), (tr("De A à Z"), "nom"), (tr("Par numéro"), "numero")))
        self._check(page, "numbers", tr("Afficher les numéros des chaînes"), tr("Si ta source les donne."))
        self._check(page, "logos", tr("Afficher les logos des chaînes"),
                    tr("Les logos sont téléchargés depuis les sites indiqués par ta liste."))
        self._check(page, "one_click", tr("Un seul clic lance la chaîne"), tr("Sinon, il faut un double-clic."))
        self._check(page, "merge_quality", tr("Regrouper les qualités des chaînes"),
                    tr("« Une HD », « Une Full HD » et « Une 4K » sur une seule ligne."))
        self._choice(page, "ask_quality", tr("À l'ouverture d'une chaîne"),
                     ((tr("Demander la qualité"), True), (tr("Lancer directement ma préférence"), False)),
                     tr("Page haut et Page bas ne demandent jamais. Pendant la lecture, le bouton « Full HD » du "
                     "lecteur change de qualité."))
        self._choice(page, "quality", tr("Qualité préférée"),
                     ((tr("La meilleure possible"), 3), (tr("Full HD"), 2), ("HD", 1), (tr("SD : connexion lente"), 0)))
        self._check(page, "hide_separators", tr("Cacher les lignes décoratives"), tr("Comme « ##### SPORT ##### »."))
        self._check(page, "clean_names", tr("Nettoyer les noms"), tr("« |FR| ★ TF1 HD ★ » devient « TF1 HD ». Un clic droit sur une chaîne ou une catégorie permet aussi de la renommer."))
        self._check(page, "channel_volume", tr("Retenir le volume de chaque chaîne"),
                    tr("Une chaîne trop forte ou trop faible garde son réglage."))

        page = self._page(tabs, tr("Lecture", "settings"))
        self._choice(page, "buffer", tr("Réserve d'images"),
                     ((tr("Courte : zapping plus rapide"), 800), (tr("Normale"), 1500),
                      (tr("Grande : connexion instable"), 5000), (tr("Très grande"), 10000)),
                     tr("S'applique à la prochaine vidéo ouverte."))
        self._check(page, "hardware", tr("Décoder avec la carte graphique"),
                    tr("À décocher si l'image est verte, noire ou abîmée."))
        self._check(page, "reconnect", tr("Se reconnecter seul après une coupure"))
        self._choice(page, "timeshift", tr("Pause et retour dans le direct"),
                     ((tr("Désactivé"), 0), (tr("Jusqu'à 15 minutes"), 15), (tr("Jusqu'à 30 minutes"), 30), (tr("Jusqu'à 1 heure"), 60),
                      (tr("Jusqu'à 2 heures"), 120)),
                     tr("La chaîne regardée est gardée sur le disque, environ 4 Go par heure et 8 Go au plus, puis effacée "
                     "dès que tu la quittes. S'applique à la prochaine chaîne."))
        self._choice(page, "health", tr("Voyant de connexion"),
                     ((tr("Au lancement et en cas de souci"), "utile"), (tr("Toujours visible"), "toujours"), (tr("Jamais"), "jamais")),
                     tr("En haut de la vidéo : réseau, Internet, serveur et flux. Touche C pour l'afficher ou l'enlever. "
                     "Il ouvre une simple connexion vers 1.1.1.1 et vers ta source, sans rien leur envoyer."))
        self._choice(page, "tap", tr("Un appui sur ← ou →"),
                     tuple((tr("{0} secondes").format(s), s) for s in (5, 10, 15, 20, 30)))
        self._choice(page, "taps", tr("Deux appuis sur ← ou →"),
                     ((tr("{0} secondes").format(20), 20), (tr("{0} secondes").format(30), 30), (tr("1 minute"), 60), (tr("{0} secondes").format(90), 90), (tr("2 minutes"), 120)),
                     tr("Pendant un film, une série ou un replay. Chaque appui de plus ajoute la même durée. Les boutons « et » font pareil."))
        self._choice(page, "jump", tr("Saut court (Ctrl + flèches)"),
                     ((tr("10 secondes"), 10), (tr("15 secondes"), 15), (tr("30 secondes"), 30), (tr("1 minute"), 60)))
        self._choice(page, "jump_long", tr("Saut long (Ctrl + Maj + flèches)"),
                     ((tr("1 minute"), 60), (tr("2 minutes"), 120), (tr("5 minutes"), 300), (tr("10 minutes"), 600)),
                     tr("Dans un replay Xtream, un saut est d'au moins une minute."))
        self._choice(page, "picture", tr("Format de l'image"),
                     ((tr("Adapté"), ""), ("16:9", "16:9"), ("4:3", "4:3"), (tr("Étiré"), "etire"),
                      (tr("Rempli, sans bandes noires"), "rempli")))
        self._choice(page, "deinterlace", tr("Désentrelacement"),
                     ((tr("Automatique"), "auto"), (tr("Toujours"), "oui"), (tr("Jamais"), "non")),
                     tr("Pour les traits horizontaux sur les images qui bougent. Au prochain démarrage."))
        self.outside = QLineEdit(self.values["outside_player"], readOnly=True,
                                 placeholderText=tr("VLC, s'il est installé"))
        pick = QPushButton(tr("Choisir…"), autoDefault=False)
        pick.clicked.connect(self._pick_player)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.outside)
        row.addWidget(pick)
        page.addRow(tr("Autre lecteur"), row)
        tabs.know(tr("autre lecteur externe vlc mpv"), self.outside)
        page.addRow("", self._note(tr("Pour « Ouvrir dans un autre lecteur ». L'adresse de la vidéo, avec tes codes, "
                                   "est donnée à ce programme.")))

        languages = ((tr("Automatique"), ""), (tr("Français"), "fre,fra,fr"), (tr("Anglais"), "eng,en"),
                     (tr("Turc"), "tur,tr"), (tr("Arabe"), "ara,ar"), (tr("Espagnol"), "spa,es"),
                     (tr("Allemand"), "ger,deu,de"), (tr("Italien"), "ita,it"), (tr("Portugais"), "por,pt"))
        page = self._page(tabs, tr("Son"))
        self._choice(page, "audio_language", tr("Langue du son préférée"), languages)
        self._choice(page, "voices", tr("Voix claires"), ((tr("Désactivé"), 0), (tr("Normal"), 1), (tr("Fort"), 2)),
                     tr("Quand la musique est trop forte et les voix trop faibles. Se règle aussi pendant la lecture, avec le "
                     "bouton « Voix claires ». Sans effet avec le son d'origine vers l'ampli."))
        self._choice(page, "passthrough", tr("Son d'origine vers l'ampli"),
                     ((tr("Désactivé"), 0), (tr("Dolby Digital et DTS : prise optique ou ARC"), 1),
                      (tr("Tous, avec Dolby Digital Plus et TrueHD : HDMI ou eARC"), 2)),
                     tr("Nécessaire pour l'Atmos. Seulement avec un ampli ou une barre de son branchés au PC et compatibles : "
                     "sinon, il n'y a plus de son. Le volume se règle alors sur l'ampli. Au prochain démarrage."))
        self._choice(page, "volume_max", tr("Volume maximal"), (("100 %", 100), ("125 %", 125), ("150 %", 150)),
                     tr("Au-delà de 100 %, le son peut se déformer."))

        page = self._page(tabs, tr("Sous-titres"))
        self._choice(page, "subtitle_language", tr("Langue préférée"), languages)
        self._choice(page, "subtitle_size", tr("Taille"),
                     ((tr("Petite"), 20), (tr("Normale"), 16), (tr("Grande"), 12), (tr("Très grande"), 9)))
        self._choice(page, "subtitle_color", tr("Couleur"),
                     ((tr("Blanc"), 0xFFFFFF), (tr("Crème"), 0xFFF3D6), (tr("Jaune"), 0xFFE34D), (tr("Cyan"), 0x7DEBFF),
                      (tr("Gris clair"), 0xD0D0D0)))
        self._check(page, "subtitle_bold", tr("Texte en gras"))
        self._choice(page, "subtitle_outline", tr("Contour noir"), ((tr("Aucun"), 0), (tr("Fin", "settings"), 2), (tr("Normal"), 4), (tr("Épais"), 6)))
        self._choice(page, "subtitle_back", tr("Fond"), ((tr("Aucun"), 0), (tr("Léger"), 110), (tr("Noir"), 255)))
        self._choice(page, "subtitle_margin", tr("Hauteur"),
                     ((tr("Tout en bas"), 0), (tr("Un peu plus haut"), 40), (tr("Plus haut"), 90)),
                     tr("L'apparence change au prochain démarrage. La langue, à la prochaine vidéo."))
        self.subtitles = QLineEdit(self.values["subtitles_key"], echoMode=QLineEdit.EchoMode.Password,
                                   placeholderText=tr("Déjà fournie avec l'application"))
        page.addRow(tr("Clé OpenSubtitles"), self.subtitles)
        page.addRow("", self._link(tr("Pour chercher des sous-titres en ligne. Clé gratuite :"),
                                   "https://www.opensubtitles.com/consumers"))
        tabs.know(tr("clé opensubtitles sous-titres en ligne"), self.subtitles)

        page = self._page(tabs, tr("Films et séries"))
        self.tmdb, self.omdb = (QLineEdit(self.values[n], echoMode=QLineEdit.EchoMode.Password)
                                for n in ("tmdb_key", "omdb_key"))
        if self.store.shared_key:
            self.tmdb.setPlaceholderText(tr("Déjà fournie avec l'application"))
        page.addRow(tr("Clé TMDB"), self.tmdb)
        page.addRow("", self._link(tr("Fiches, affiches et acteurs. Clé gratuite :"),
                                   "https://www.themoviedb.org/settings/api"))
        self.omdb.setPlaceholderText(tr("Déjà fournie avec l'application"))
        page.addRow(tr("Clé OMDb"), self.omdb)
        page.addRow("", self._link(tr("Notes IMDb. Clé gratuite, à activer par e-mail :"),
                                   "https://www.omdbapi.com/apikey.aspx"))
        test = QPushButton(tr("Tester mes clés"), autoDefault=False)
        test.clicked.connect(self._test)
        self.test_text = QLabel(objectName="soft", wordWrap=True)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(test)
        row.addWidget(self.test_text, 1)
        page.addRow("", row)
        tabs.know(tr("clé tmdb affiches acteurs"), self.tmdb)
        tabs.know(tr("clé omdb notes imdb"), self.omdb)
        self._check(page, "ratings", tr("Afficher les notes sur les affiches"))
        self._check(page, "badges", tr("Pastille 4K et HDR sur les affiches"), tr("D'après ce qu'annonce ta source."))
        self._check(page, "probe", tr("Lire les langues et le format des films"),
                    tr("En ouvrant une fiche, EclaTV lit le début de la vidéo, 3 Mo environ. Jamais pendant une lecture si ton "
                    "abonnement n'a qu'une connexion."))
        self._choice(page, "poster_from", tr("Affiche des fiches"),
                     ((tr("Celle de TMDB"), "tmdb"), (tr("Celle de ma source"), "source")))
        self._check(page, "hide_seen", tr("Cacher les films déjà vus"), tr("Ils restent dans Reprendre et Ma liste."))
        self._choice(page, "seen_at", tr("Compter comme vu à partir de"),
                     (("85 %", 85), ("90 %", 90), ("92 %", 92), ("95 %", 95)))
        self._check(page, "next_episode", tr("Enchaîner les épisodes"))
        self._choice(page, "countdown", tr("Attente avant l'épisode suivant"),
                     ((tr("Aucune"), 0), (tr("5 secondes"), 5), (tr("8 secondes"), 8), (tr("15 secondes"), 15)))
        ways = ((tr("Passer tout seul"), "auto"), (tr("Proposer un bouton"), "bouton"), (tr("Ne rien faire"), "non"))
        self._choice(page, "intro_mode", tr("Intro et résumé"), ways,
                     tr("Les moments viennent de TheIntroDB, une base gratuite. EclaTV lui envoie seulement le numéro du titre et de l'épisode."))
        self._choice(page, "credits_mode", tr("Générique de fin"), ways, tr("Il passe à l'épisode suivant, ou à la scène cachée après le générique."))
        self._choice(page, "intro_skip", tr("Bouton « Passer l'intro »"),
                     ((tr("Caché"), 0), (tr("Avance de 30 s"), 30), (tr("Avance de 60 s"), 60), (tr("Avance de 85 s"), 85),
                      (tr("Avance de 90 s"), 90), (tr("Avance de 2 min"), 120)),
                     tr("Corrige le saut une fois : EclaTV s'en souvient pour toute la série, et propose le bouton au bon moment."))
        self._check(page, "no_spoil", tr("Anti-spoil : cacher titre et résumé des épisodes pas encore vus"))
        page.addRow(self._note("This product uses the TMDB API but is not endorsed or certified by TMDB."))
        page.addRow(self._note(tr("Les intros et génériques viennent de theintrodb.org, remplie par ses utilisateurs.")))

        page = self._page(tabs, tr("Enregistrements"))
        self.folder = QLineEdit(self.values["video_folder"] or str(window.video_folder()), readOnly=True)
        choose = QPushButton(tr("Changer…"), autoDefault=False)
        choose.clicked.connect(self._choose_folder)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.folder)
        row.addWidget(choose)
        page.addRow(tr("Dossier"), row)
        tabs.know(tr("dossier vidéos emplacement"), self.folder)
        page.addRow("", self._note(tr("Pour les prochains enregistrements et téléchargements. Les vidéos déjà là "
                                   "ne sont pas déplacées.")))
        minutes = lambda *values: [(tr("Aucune") if not v else f"{v} min", v) for v in values]
        self._choice(page, "margin_before", tr("Marge avant l'émission"), minutes(0, 1, 2, 5, 10))
        self._choice(page, "margin_after", tr("Marge après l'émission"), minutes(0, 2, 5, 10, 15, 30),
                     tr("Les chaînes sont rarement à l'heure exacte."))
        self._choice(page, "parallel", tr("Téléchargements en même temps"), ((tr("Un"), 1), (tr("Deux"), 2), (tr("Trois"), 3)),
                     tr("Chacun prend une connexion de ton abonnement."))
        self._choice(page, "speed_limit", tr("Vitesse des téléchargements"),
                     ((tr("Sans limite"), 0), (tr("1 Mo/s"), 1), (tr("2 Mo/s"), 2), (tr("5 Mo/s"), 5), (tr("10 Mo/s"), 10)))

        page = self._page(tabs, tr("Sport"))
        self._check(page, "hide_scores", tr("Cacher les scores"), tr("Le résultat n'apparaît qu'en cliquant sur la rencontre."))
        self.football = QLineEdit(self.values["football_key"], echoMode=QLineEdit.EchoMode.Password,
                                  placeholderText=tr("Déjà fournie avec l'application"))
        page.addRow(tr("Clé football-data.org"), self.football)
        page.addRow("", self._link(tr("Calendrier, scores et classements du football. Clé gratuite :"),
                                   "https://www.football-data.org/client/register"))
        tabs.know(tr("clé football scores classement"), self.football)
        self._check(page, "match_alert", tr("Prévenir avant un match suivi"), tr("Dix minutes avant, quand EclaTV est ouvert."))

        page = self._page(tabs, tr("Guide TV"))
        self.guide = QLineEdit(self.source.guide_url if self.source else "",
                               placeholderText=tr("Automatique : celui de ta source"))
        self.guide.setEnabled(bool(self.source))
        browse = QPushButton(tr("Fichier…"), autoDefault=False, enabled=bool(self.source))
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.guide)
        row.addWidget(browse)
        page.addRow(tr("Guide de « {0} »").format(self.source.name[:24]) if self.source else tr("Guide"), row)
        tabs.know(tr("guide xmltv lien fichier"), self.guide)
        country = QComboBox(accessibleName=tr("Guide public"))
        country.addItem(tr("Choisir un pays…"), "")
        for name, code in COUNTRIES:
            country.addItem(name, PUBLIC.format(code))
        country.setEnabled(bool(self.source))
        country.activated.connect(lambda: country.currentData() and self.guide.setText(country.currentData()))
        page.addRow(tr("Guide public"), country)
        tabs.know(tr("guide public pays gratuit"), country)
        page.addRow("", self._note(tr("Si ta source n'a pas de guide. Ces guides viennent d'un site tiers, "
                                   "epgshare01.online, et leurs noms de chaînes peuvent différer des tiens.")))
        page.addRow("", self._note(tr("Laisse vide, ou donne le lien d'un guide XMLTV (.xml ou .xml.gz).")))
        self._choice(page, "guide_backup", tr("Guides de secours"),
                     ((tr("Selon la langue de l'application"), "auto"), (tr("Désactivé"), ""), *BACKUPS),
                     tr("Les chaînes sans programme sont cherchées par leur nom dans des guides publics : epgshare01.online, "
                     "epg.pw et iptv-epg.org."))
        self._choice(page, "remind", tr("Me prévenir"), ((tr("Au début"), 0), *((tr("{0} min avant").format(m), m) for m in (2, 5, 10))), tr("Dans le guide, ouvre une émission à venir puis « Me prévenir ». EclaTV doit être ouvert."))
        plans = QPushButton(tr("Rappels et enregistrements réguliers…"), autoDefault=False)
        plans.clicked.connect(lambda: Plans(self, window).exec())
        page.addRow("", plans)
        tabs.know(tr("rappels enregistrer chaque diffusion"), plans)
        self._choice(page, "guide_at", tr("Le guide s'ouvre sur"), ((tr("Maintenant"), "maintenant"), (tr("Ce soir"), "soir")))
        self._choice(page, "guide_shift", tr("Décaler les heures"),
                     [(f"{m / 60:+g} h".replace(".", comma()) if m else tr("Aucun décalage"), m)
                      for m in range(-720, 721, 30)],
                     tr("À utiliser si les programmes ont une heure d'avance ou de retard."))

        page = self._page(tabs, tr("Profils et code"))
        manage = QPushButton(tr("Gérer les profils…"), autoDefault=False)
        manage.clicked.connect(self._manage)
        page.addRow(manage)
        tabs.know(tr("profils enfant code parental"), manage)
        self.code_button = QPushButton(autoDefault=False)
        self.code_button.clicked.connect(self._code)
        self.no_code = QPushButton(tr("Retirer le code"), autoDefault=False)
        self.no_code.clicked.connect(self._remove_code)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.code_button)
        row.addWidget(self.no_code)
        row.addStretch()
        page.addRow(row)
        self._check(page, "lock_adult", tr("Verrouiller les catégories pour adultes, reconnues à leur nom"),
                    tr("Avec un code, elles disparaissent jusqu'à ce qu'on le tape (menu de la source). Pour verrouiller "
                    "une autre catégorie, ou en libérer une : clic droit dessus."))
        hidden = len(self.store.profile.hidden)
        self.shown = QPushButton(tr("Réafficher ce que « {0} » a masqué ({1})").format(self.store.profile.name, hidden),
                                 autoDefault=False, enabled=bool(hidden))
        self.shown.clicked.connect(self._show_all)
        page.addRow(self.shown)
        self._code_buttons()

        page = self._page(tabs, tr("Sauvegarde et synchro"))
        self.sharing = SharePage(self, window)
        page.addRow(self.sharing)
        tabs.know(tr("sauvegarde synchronisation télé téléphone transférer relier fichier mot de passe"), self.sharing)

        page = self._page(tabs, tr("Données et entretien"))
        where = QPushButton(tr("Ouvrir le dossier des données"), autoDefault=False)
        where.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.folder))))
        page.addRow(where)
        page.addRow(self._note(tr("Tes codes, chaînes et favoris y sont chiffrés par ta session Windows. "
                               "Le guide ne l'est pas : il ne contient que des programmes.")))
        self.forget = QPushButton(tr("Effacer les chaînes récentes"), autoDefault=False)
        self.forget.clicked.connect(self._forget)
        page.addRow(self.forget)
        for label, words, action in (
                (tr("Vider le guide TV"), tr("vider guide"), self._clear_guide),
                (tr("Vider les fiches TMDB et IMDb"), tr("vider fiches cache"), self._clear_sheets),
                (tr("Vider les images en mémoire"), tr("vider images affiches mémoire"), self._clear_pictures),
                (tr("Oublier le volume de chaque chaîne"), tr("volume chaîne"), self._clear_volumes),
                (tr("Remettre les réglages d'origine"), tr("réinitialiser défaut origine"), self._defaults)):
            button = QPushButton(label, autoDefault=False)
            button.clicked.connect(lambda _=False, b=button, a=action: a(b))
            page.addRow(button)
            tabs.know(words, button)
        page.addRow(self._note(tr("{0} {1}. Aucune statistique n'est envoyée.").format(APP_NAME, VERSION.removesuffix(".0"))))

        ok = QPushButton(tr("Enregistrer", "settings"), objectName="main", default=True)
        cancel = QPushButton(tr("Annuler"), autoDefault=False)
        ok.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.addWidget(tabs, 1)
        tabs.go(page_name)
        layout.addLayout(buttons)

    def _look_update(self):
        self.check_update.setEnabled(False)
        self.update_words.setText(tr("Recherche…"))

        def said(text):
            self.check_update.setEnabled(True)
            self.update_words.setText(text)
        self.window.look_update(said)

    # --- La fiche de l'abonnement ---
    def _account(self, page):
        card = QFrame(objectName="account")
        card.setStyleSheet(f"#account {{ background: {theme.RAISED}; border: 1px solid {theme.LINE}; border-radius: 18px; }}")
        grid = QGridLayout(card)
        grid.setContentsMargins(26, 22, 26, 22)
        grid.setHorizontalSpacing(26)
        grid.setVerticalSpacing(11)
        grid.setColumnMinimumWidth(0, 140)
        grid.setColumnStretch(1, 1)
        self.facts = {}

        def head(text, name):
            grid.addWidget(QLabel(text, objectName=name), grid.rowCount(), 0, 1, 2)

        def line(name, text, value="…"):
            row = grid.rowCount()
            grid.addWidget(QLabel(text, objectName="soft"), row, 0, Qt.AlignmentFlag.AlignTop)
            self.facts[name] = QLabel(value, wordWrap=True, textFormat=Qt.TextFormat.PlainText)
            self.facts[name].setStyleSheet("font-weight: 600;")
            grid.addWidget(self.facts[name], row, 1)
        source, window = self.source, self.window
        head(tr("Ton serveur") if source and source.kind == "jellyfin" else tr("Abonnement"), "heading")
        if source:
            line("name", tr("Source"), source.name)
            line("kind", tr("Type"), {"xtream": tr("Compte Xtream"), "stalker": tr("Portail Stalker"), "jellyfin": tr("Serveur Jellyfin")}.get(source.kind, tr("Liste M3U")))
            if source.kind in ("xtream", "stalker"):
                line("state", tr("Statut"))
                line("end", tr("Expire le"), long_day(source.expires_at) if source.expires_at else tr("Non précisé"))
                line("used", tr("Connexions"), str(source.max_connections or tr("Non précisé")))
            head(tr("Contenu"), "title")
            if source.kind != "jellyfin":
                line("tv", tr("Chaînes TV"), number(len(window.all_channels)))
            line("film", tr("Films"))
            line("serie", tr("Séries"))
            newest = max(source.updated_at, source.vod_at)
            line("when", tr("Mise à jour"), moment(newest) if newest else tr("Jamais"))
            note = self._note(tr("Fiche TMDB : ta source donne le numéro exact du titre. Les autres sont cherchés par leur nom."))
            grid.addWidget(note, grid.rowCount(), 0, 1, 2)
            self._count_titles()
            self._ask_account()
        else:
            head(tr("Aucune source. Ajoute-en une pour commencer."), "soft")
        page.addRow(card)
        row = QHBoxLayout()
        row.setSpacing(8)
        for text, action in ((tr("Ajouter une source"), window.add_source), (tr("Mettre à jour les listes"), self._refresh_lists)):
            button = QPushButton(text, autoDefault=False)
            button.clicked.connect(lambda _=False, a=action: a())
            button.setEnabled(bool(source) or action == window.add_source)
            row.addWidget(button)
        row.addStretch()
        page.addRow(row)
        page.addRow(self._note(tr("Ajoute autant de sources que tu veux et donne-leur un nom. Pour passer de l'une à l'autre : clic sur son nom, en haut à gauche.")))
        self.pages.know(tr("abonnement source connexions expire films séries chaînes compte"), card)

    def _refresh_lists(self):
        self.window.update_source()
        self.window.update_catalog(quiet=True)
        self.facts["when"].setText(tr("Mise à jour en cours…"))

    def _count_titles(self):
        window, source = self.window, self.source

        def work():
            titles = window.titles if window.titles_of == source.id and window.titles else \
                catalog.unpack(window.store.load_titles(source.id)) if source.vod_at else []
            return {k: (sum(t.kind == k for t in titles), sum(t.kind == k and t.tmdb > 0 for t in titles)) for k in ("film", "serie")}

        def done(found, _error):
            for kind, (many, known) in (found or {}).items() if self.alive else ():
                part = "  ·  " + tr("{0} % avec fiche TMDB").format(round(100 * known / many)) if known else ""
                self.facts[kind].setText(number(many) + part)
        window._run(f"compte des titres {id(self)}", work, done)

    alive = True

    def done(self, result):
        self.alive = False
        super().done(result)

    def _ask_account(self):
        source = self.source
        if source.kind == "stalker":
            return self.facts["state"].setText(tr("Expiré") if 0 < source.expires_at < time.time() else tr("Actif"))
        if source.kind != "xtream":
            return
        copy = type(source)(**source.to_dict())

        def done(answer, error):
            if not self.alive:
                return
            user = answer.get("user_info") if isinstance(answer, dict) else None
            if error or not isinstance(user, dict):
                return self.facts["state"].setText(str(error or tr("Le serveur n'a pas répondu.")))
            state = str(user.get("status") or "").lower()
            self.facts["state"].setText({"active": tr("Actif"), "trial": tr("Essai"), "expired": tr("Expiré"), "banned": tr("Bloqué"),
                                         "disabled": tr("Désactivé")}.get(state, state or tr("Non précisé")))
            end = str(user.get("exp_date") or "")
            if end.isdigit():
                self.facts["end"].setText(long_day(int(end)))
                if int(end) - time.time() < 15 * 86400:
                    self.facts["end"].setStyleSheet("font-weight: 600; color: #ff9d6b;")
            self.facts["used"].setText(f"{user.get('active_cons') or 0} / {user.get('max_connections') or '?'}")
        self.window._run(f"compte {id(self)}", lambda: sources._xtream_call(copy), done)

    def _page(self, tabs, title):
        return tabs.add(title)

    def _clear_guide(self, button):
        self.window.guide.forget(self.window.loaded_source)
        if self.source:
            self.source.guide_at = 0.0
        self.window.guide_tried.discard(self.window.loaded_source)
        self.window._new_minute()
        self._done(button, tr("Guide vidé"))

    def _clear_sheets(self, button):
        self.window.meta.clear()
        self.window.home.hero.infos.clear()
        self._done(button, tr("Fiches vidées"))

    def _clear_pictures(self, button):
        for pictures in (self.window.logos, self.window.posters, self.window.faces, self.window.scenes,
                         self.window.crests):
            pictures.images.clear()
        shop.clear()
        self._done(button, tr("Images vidées"))

    def _clear_volumes(self, button):
        self.store.volumes.clear()
        self.store.save()
        self._done(button, tr("Volumes oubliés"))

    @staticmethod
    def _done(button, text):
        button.setText(text)
        button.setEnabled(False)

    def _defaults(self, button):
        box = QMessageBox(QMessageBox.Icon.Question, tr("Réglages d'origine"), tr("Remettre tous les réglages d'origine ? "
                          "Tes sources, favoris, clés, profils et code ne changent pas."), parent=self)
        yes = box.addButton(tr("Remettre"), QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(tr("Annuler"), QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is yes:
            kept = {n: self.store.settings[n] for n in ("tmdb_key", "omdb_key", "football_key", "subtitles_key", "video_folder")}
            self.store.settings.update({**DEFAULTS, **kept})
            self.accept()

    def _pick_player(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Choisir un lecteur"), "", tr("Programmes (*.exe);;Tous les fichiers (*)"))
        if path:
            self.outside.setText(path)
            self.values["outside_player"] = str(Path(path))

    @staticmethod
    def _note(text):
        return QLabel(text, objectName="soft", wordWrap=True)

    def _check(self, form, name, label, note=""):
        box = QCheckBox(label, checked=self.values[name])
        box.toggled.connect(lambda on: self.values.update({name: on}))
        form.addRow(box)
        self.pages.know(f"{label} {note}", box)
        if note:
            text = self._note(note)
            text.setContentsMargins(30, 0, 0, 0)
            form.addRow(text)

    def _choice(self, form, name, label, options, note=""):
        box = QComboBox(maxVisibleItems=14)
        box.wheelEvent = lambda event: event.ignore()     # la molette fait défiler la page, pas le choix
        for text, value in options:
            box.addItem(text, value)
        box.setCurrentIndex(max(0, box.findData(self.values[name])))
        box.currentIndexChanged.connect(lambda: self.values.update({name: box.currentData()}))
        box.setAccessibleName(label)
        form.addRow(label, box)
        form.labelForField(box).setMinimumHeight(38)
        self.pages.know(f"{label} {note} {' '.join(t for t, _ in options[:12])}", box)
        if note:
            form.addRow("", self._note(note))

    def _manage(self):
        Manage(self, self.store).exec()
        self._code_buttons()

    def _code_buttons(self):
        self.code_button.setText(tr("Changer le code parental") if self.store.code else tr("Créer un code parental"))
        self.no_code.setVisible(bool(self.store.code))

    def _code(self):
        if not self.store.code or ask_code(self, self.store, tr("Tape le code actuel.")):
            new_code(self, self.store)
        self._code_buttons()

    def _remove_code(self):
        if ask_code(self, self.store, tr("Tape le code pour le retirer. Les profils enfants redeviendront normaux.")):
            self.store.set_code("")
        self._code_buttons()

    def _show_all(self):
        self.store.profile.hidden.clear()
        self.store.save()
        self.shown.setEnabled(False)
        self.shown.setText(tr("Tout est réaffiché"))

    def _choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Choisir le dossier des vidéos"), self.folder.text())
        if path:
            path = str(Path(path))
            self.folder.setText(path)
            self.values["video_folder"] = path

    @staticmethod
    def _link(text, address):
        label = QLabel(f'{text} <a style="color:{MINT}" href="{address}">{address.split("//")[1]}</a>',
                       objectName="soft", wordWrap=True)
        label.setOpenExternalLinks(True)
        return label

    def _test(self):
        tmdb, omdb = self.tmdb.text().strip(), self.omdb.text().strip()
        meta = self.window.meta

        def done(result, error):
            if self.isVisible():
                self.test_text.setText(result or str(error))
        if self.window._run("test des clés", lambda: meta.check(tmdb or self.store.shared_key, omdb or self.store.omdb_key), done):
            self.test_text.setText(tr("Test en cours…"))

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Choisir un guide"), "",
                                              tr("Guides XMLTV (*.xml *.xmltv *.gz);;Tous les fichiers (*)"))
        if path:
            self.guide.setText(path)

    def _forget(self):
        self.store.recents.clear()
        self.forget.setText(tr("Chaînes récentes effacées"))
        self.forget.setEnabled(False)
        self.window.save()
        self.window.refresh_list()

    def _save(self):
        self.values.update(subtitles_key=self.subtitles.text().strip(), football_key=self.football.text().strip(), tmdb_key=self.tmdb.text().strip(), omdb_key=self.omdb.text().strip())
        self.keys_changed = any(self.values[n] != self.store.settings[n] for n in ("tmdb_key", "omdb_key"))
        if self.values["guide_backup"] != self.store.settings["guide_backup"]:
            self.guide_changed = True
        self.store.settings.update(self.values)
        if self.source and self.guide.text().strip() != self.source.guide_url:
            self.source.guide_url = self.guide.text().strip()
            self.guide_changed = True
        self.accept()
