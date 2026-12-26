"""Choisir et ranger les catégories de la source et les rangées d'EclaTV."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QTabBar, QVBoxLayout, QWidget)

from eclatv.i18n import tr
from eclatv.models import fold, plain

# Les noms servent aussi de clés, communes à la télé et au PC : ils ne se traduisent qu'à l'affichage.
ROWS = {"accueil": ("Reprendre", "Nouveaux épisodes", "Chaînes favorites", "Pour toi", "Top 10 des films cette semaine",
                    "Top 10 des séries cette semaine", "Ma liste", "Films ajoutés récemment", "Séries ajoutées récemment"),
        "film": ("Reprendre", "Pour toi", "Top 10 cette semaine", "En tendance cette semaine", "Les mieux notés", "Sortis cette année",
                 "Genres", "Thèmes", "Récemment ajoutés", "Ma liste")}
ROWS["serie"] = ROWS["film"]
LABELS = {"Chaînes favorites": tr("En ce moment"), "Films ajoutés récemment": tr("Nouveaux films"), "Séries ajoutées récemment": tr("Nouvelles séries"),
          "Nouveaux épisodes": tr("Nouveaux épisodes"), "Pour toi": tr("Pour toi")}
COUNTRIES = (
    ("FR", tr("France"), r"FR|VF|VFF|VFQ|FRA", r"franc(e|ais)|french|truefrench"), ("TR", tr("Turquie"), r"TR|TUR|TURK", r"\bturk|\bturq|\bturc|turkiye|yerli"),
    ("DE", tr("Allemagne"), r"DE|GER|DEU", r"german|allemagne|allemand|deutsch|almanya"), ("GB", tr("Royaume-Uni"), r"UK|GB", r"\bunited kingdom|\bbritish|royaume"),
    ("US", tr("États-Unis"), r"US|USA", r"\busa\b|\bamerican|etats.unis"), ("EN", tr("Anglais"), r"EN|ENG", r"\benglish|\banglais"),
    ("BE", tr("Belgique"), r"BE|BEL", r"belg"), ("CH", tr("Suisse"), r"CH|SUI", r"\bsuisse|\bswiss|switzerland"), ("CA", tr("Canada"), r"CA|CAN|QC", r"canad|quebec"),
    ("ES", tr("Espagne"), r"ES|ESP|SPA", r"\bspain|spanish|espagn|espan"), ("IT", tr("Italie"), r"IT|ITA", r"\bital"), ("PT", tr("Portugal"), r"PT|POR", r"portug"),
    ("BR", tr("Brésil"), r"BR|BRA", r"\bbrazil|\bbrasil|\bbresil"), ("NL", tr("Pays-Bas"), r"NL|HOL", r"netherland|\bdutch|pays.bas|hollan"),
    ("AR", tr("Pays arabes"), r"AR|ARA|ARB|MENA", r"\barab"), ("MA", tr("Maroc"), r"MA|MAR", r"\bmaroc|morocc"), ("DZ", tr("Algérie"), r"DZ|ALG", r"\balger"),
    ("TN", tr("Tunisie"), r"TN|TUN", r"\btunis"), ("PL", tr("Pologne"), r"PL|POL", r"\bpolog|\bpoland|\bpolish|polska"), ("RO", tr("Roumanie"), r"RO|ROM", r"\broman|\broumani"),
    ("AZ", tr("Azerbaïdjan"), r"AZ|AZE", r"\bazer"), ("AL", tr("Albanie"), r"AL|ALB", r"\balban|shqip"), ("RU", tr("Russie"), r"RU|RUS", r"\brussi"),
    ("GR", tr("Grèce"), r"GR|GRE", r"\bgreek|\bgreece|\bgrece"))


def country(name: str) -> str:
    """« FR | Sport », « TR : Ulusal », « Films français » : le pays d'une catégorie, d'après son nom."""
    text = plain(name)
    head = re.match(r"^\W*([A-Za-z]{2,4})\s*(?:[^\w\sÀ-ÿ]|$)", text) or re.search(r"[|\[(]\s*([A-Z]{2,4})\s*[|\])]", text)
    head, words = head.group(1).upper() if head else "", fold(text)
    return next((c[0] for c in COUNTRIES if re.fullmatch(c[2], head)), "") or next((c[0] for c in COUNTRIES if re.search(c[3], words)), "")


def arrange(rows, order, key=lambda x: x) -> list:
    """Range selon l'ordre choisi. Ce qui est nouveau se glisse après son voisin d'origine."""
    rows = list(rows)
    if not order:
        return rows
    known = {key(r): r for r in rows}
    done = [k for k in dict.fromkeys(order) if k in known]
    names = [key(r) for r in rows]
    for i, name in enumerate(names):
        if name not in done:
            before = next((done.index(n) for n in reversed(names[:i]) if n in done), -1)
            done.insert(before + 1, name)
    return [known[k] for k in done]


class Ranks(QListWidget):
    """Des cases à cocher que l'on déplace à la souris."""

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    def fill(self, rows, hidden):
        self.clear()
        for name in rows:
            item = QListWidgetItem((LABELS.get(name) or tr(name)) if self.property("own") else name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled)
            item.setCheckState(Qt.CheckState.Unchecked if name in hidden else Qt.CheckState.Checked)
            self.addItem(item)

    def names(self):
        return [self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())]

    def hidden(self):
        return {self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count()) if self.item(i).checkState() == Qt.CheckState.Unchecked}

    def step(self, way):
        """Déplace les lignes choisies. « way » : -1, 1, ou 0 pour tout en haut."""
        picked = sorted(self.row(i) for i in self.selectedItems())
        if not picked or way < 0 and picked[0] == 0 or way > 0 and picked[-1] == self.count() - 1:
            return
        items = [self.takeItem(r) for r in reversed(picked)][::-1]
        for n, item in enumerate(items):
            self.insertItem(n if not way else picked[n] + way, item)
            item.setSelected(True)
        self.setCurrentItem(items[0], self.selectionModel().SelectionFlag.NoUpdate)
        self.scrollToItem(items[0])


class Order(QDialog):
    """Le 1er pays, le 2e, le 3e…"""

    def __init__(self, parent, found, chosen):
        super().__init__(parent)
        self.setWindowTitle(tr("Ordre des pays"))
        self.setMinimumSize(420, 460)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        names = {c[0]: c[1] for c in COUNTRIES}
        rest = sorted((c for c in found if c not in chosen), key=lambda c: -len(found[c]))
        for code in [c for c in chosen if c in found] + rest:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, (code, f"{names[code]}  ·  {len(found[code])}"))
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled)
            item.setCheckState(Qt.CheckState.Checked if code in chosen else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        words = QLabel(tr("Coche les pays dans l'ordre voulu : le 1er, puis le 2e, le 3e… Tu peux aussi les glisser à la souris. Le reste suit.") if found else
                       tr("Aucun pays reconnu dans ces noms"), objectName="soft", wordWrap=True)
        ok, cancel = QPushButton(tr("Ranger"), objectName="main", default=True, enabled=bool(found)), QPushButton(tr("Annuler"), autoDefault=False)
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        ends = QHBoxLayout()
        ends.addStretch()
        ends.addWidget(cancel)
        ends.addWidget(ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        layout.addWidget(words)
        layout.addWidget(self.list, 1)
        layout.addLayout(ends)
        self._name()
        self.list.itemChanged.connect(self._ticked)
        self.list.model().rowsMoved.connect(self._name)
        self.list.model().rowsInserted.connect(lambda: QTimer.singleShot(0, self._name))

    def codes(self):
        return [i.data(Qt.ItemDataRole.UserRole)[0] for i in map(self.list.item, range(self.list.count())) if i.checkState() == Qt.CheckState.Checked]

    def _ticked(self, item):
        """Un pays coché prend la place suivante ; décoché, il redescend."""
        on = item.checkState() == Qt.CheckState.Checked
        many = len(self.codes())
        self.list.blockSignals(True)
        row = self.list.row(item)
        self.list.insertItem(many - 1 if on else many, self.list.takeItem(row))
        self.list.blockSignals(False)
        self.list.setCurrentItem(item)
        self._name()

    def _name(self, *_):
        self.list.blockSignals(True)
        place = 0
        for i in range(self.list.count()):
            item = self.list.item(i)
            on = item.checkState() == Qt.CheckState.Checked
            place += on
            item.setText((f"{place}.  " if on else "") + item.data(Qt.ItemDataRole.UserRole)[1])
        self.list.blockSignals(False)


class Categories(QDialog):
    PAGES = (("accueil", tr("Accueil")), ("tv", "TV"), ("film", tr("Films")), ("serie", tr("Séries")))

    def __init__(self, parent, window):
        super().__init__(parent)
        self.window, self.store = window, window.store
        self.setWindowTitle(tr("Catégories affichées"))
        self.resize(860, 640)
        self.tabs = QTabBar(drawBase=False, expanding=False)
        for _, name in self.PAGES:
            self.tabs.addTab(name)
        self.count = QLabel(objectName="soft")
        self.rows, self.groups = Ranks(), Ranks()
        self.rows.setProperty("own", True)
        self.rows.setAccessibleName(tr("Rangées d'EclaTV"))
        self.groups.setAccessibleName(tr("Catégories de ta source"))
        for ranks in (self.rows, self.groups):
            ranks.itemChanged.connect(self._tell)
            ranks.itemSelectionChanged.connect(lambda r=ranks: self._picked(r))
        top = QHBoxLayout()
        top.addWidget(self.tabs)
        top.addStretch()
        top.addWidget(self.count)
        sides = QHBoxLayout()
        sides.setSpacing(18)
        self.boxes = []
        for title, ranks in ((tr("Rangées d'EclaTV"), self.rows), (tr("Catégories de ta source"), self.groups)):
            box = QWidget()
            column = QVBoxLayout(box)
            column.setContentsMargins(0, 0, 0, 0)
            column.addWidget(QLabel(title, objectName="title"))
            column.addWidget(ranks, 1)
            sides.addWidget(box, 1)
            self.boxes.append(box)
        tools = QHBoxLayout()
        tools.setSpacing(8)

        def button(text, action, tip=""):
            made = QPushButton(text, autoDefault=False, toolTip=tip)
            made.clicked.connect(lambda: action())
            tools.addWidget(made)
            return made
        button(tr("Tout afficher"), lambda: self._check(True))
        button(tr("Tout masquer"), lambda: self._check(False))
        self.first = button(tr("Ordre des pays…"), self._country)
        button(tr("Ordre d'origine"), self._origin)
        tools.addStretch()
        button("↑", lambda: self.active.step(-1), tr("Monter"))
        button("↓", lambda: self.active.step(1), tr("Descendre"))
        button(tr("Tout en haut"), lambda: self.active.step(0))
        ok, cancel = QPushButton(tr("Enregistrer", "settings"), objectName="main", default=True), QPushButton(tr("Annuler"), autoDefault=False)
        ok.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        ends = QHBoxLayout()
        ends.addWidget(QLabel(tr("Glisse une ligne avec la souris pour la déplacer."), objectName="soft"), 1)
        ends.addWidget(cancel)
        ends.addWidget(ok)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        for part in (top, tools):
            layout.addLayout(part)
        layout.addLayout(sides, 1)
        layout.addLayout(ends)
        self.chosen: dict[str, list] = {}
        self.active, self.kept, self.page, self._origins = self.groups, {}, "", set()
        self.tabs.currentChanged.connect(lambda i: self.show_page(self.PAGES[i][0]))
        mode = {"home": "accueil", "film": "film", "serie": "serie"}.get(window.mode, "tv")
        self.tabs.setCurrentIndex([p for p, _ in self.PAGES].index(mode))
        self.show_page(mode)

    def _key(self, page, name, own):
        return f"{self.window.loaded_source}:r:{page}:{name}" if own else self.store.group_key(self.window.loaded_source, page, name)

    def _source_groups(self, page):
        """Les catégories verrouillées par le code ne sont pas nommées ici."""
        window = self.window
        found = [] if page == "accueil" else dict.fromkeys(c.group for c in window.all_channels) if page == "tv" else \
            dict.fromkeys(t.group for t in window.titles if t.kind == page)
        return [g for g in found if window._allowed_key(self.store.group_key(window.loaded_source, page, g))]

    def show_page(self, page):
        self._keep()
        self.page = page
        if page not in self.kept:
            gone = set(self.store.profile.hidden)
            self.kept[page] = [
                (arrange(rows, self.store.order(place)), {n for n in rows if self._key(page, n, own) in gone})
                for rows, place, own in ((ROWS.get(page, ()), f"r:{page}", True), (self._source_groups(page), page, False))]
        for ranks, box, (rows, hidden) in zip((self.rows, self.groups), self.boxes, self.kept[page]):
            ranks.blockSignals(True)
            ranks.fill(rows, hidden)
            ranks.blockSignals(False)
            box.setVisible(bool(rows) or ranks is self.groups and page != "accueil")
        self.active = self.rows if page == "accueil" else self.groups
        self.first.setEnabled(page != "accueil")
        self._tell()

    def _keep(self):
        if self.page:
            self.kept[self.page] = [(r.names(), r.hidden()) for r in (self.rows, self.groups)]

    def _picked(self, ranks):
        if ranks.selectedItems():
            self.active = ranks
            other = self.groups if ranks is self.rows else self.rows
            other.blockSignals(True)
            other.clearSelection()
            other.blockSignals(False)

    def _tell(self):
        many = self.rows.count() + self.groups.count()
        self.count.setText(tr("{0} / {1} affichées").format(many - len(self.rows.hidden()) - len(self.groups.hidden()), many))

    def _check(self, on):
        for i in range(self.active.count()):
            self.active.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def _origin(self):
        rows = ROWS.get(self.page, ()) if self.active is self.rows else self._source_groups(self.page)
        self.active.fill(rows, self.active.hidden())
        self._origins.add(f"r:{self.page}" if self.active is self.rows else self.page)

    def countries(self):
        found = {}
        for name in self.groups.names():
            if code := country(name):
                found.setdefault(code, []).append(name)
        return found

    def _country(self):
        dialog = Order(self, self.countries(), self.chosen.get(self.page, []))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.chosen[self.page] = dialog.codes()
            self.put_first(*dialog.codes())

    def put_first(self, *codes):
        """Les catégories du premier pays, puis du deuxième… Le reste suit, dans son ordre."""
        names, found = self.groups.names(), self.countries()
        first = [n for code in codes for n in found.get(code, [])]
        self.groups.fill(first + [n for n in names if n not in first], self.groups.hidden())
        self.groups.scrollToTop()

    def _save(self):
        self._keep()
        hidden = self.store.profile.hidden
        for page, sides in self.kept.items():
            for (names, gone), own in zip(sides, (True, False)):
                origin = list(ROWS.get(page, ())) if own else self._source_groups(page)
                for name in names:
                    key = self._key(page, name, own)
                    if (key in hidden) != (name in gone):
                        hidden.append(key) if name in gone else hidden.remove(key)
                place = f"r:{page}" if own else page
                before = self.store.order(place)
                if names != arrange(origin, before) or place in self._origins:
                    self.store.set_order(place, [] if names == origin else names)
        self.store.save()
        self.window.save_library()
        self.accept()
