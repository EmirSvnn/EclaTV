"""Démarrage : l'ambiance et la taille se choisissent avant de charger les écrans."""
import gc
import os
import sys
from pathlib import Path


def _own_vlc() -> None:
    """La version installée apporte son VLC."""
    folder = Path(sys.executable).parent / "lecteur"
    if getattr(sys, "frozen", False) and (folder / "libvlc.dll").exists():
        os.environ["PYTHON_VLC_MODULE_PATH"] = str(folder)
        os.environ["PYTHON_VLC_LIB_PATH"] = str(folder / "libvlc.dll")
        os.environ["VLC_PLUGIN_PATH"] = str(folder / "plugins")
        os.add_dll_directory(str(folder))


def _trial(report: Path) -> int:
    """« --essai fichier » : ouvre une fenêtre vide, note ce qui marche, puis se ferme. Sert à contrôler l'installeur."""
    import json
    import tempfile
    from eclatv import VERSION, i18n
    from eclatv.store import Store
    found = {"version": VERSION}
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            store = Store(Path(folder))
            i18n.use("fr")
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QApplication
            from eclatv import app as screens
            app = QApplication(sys.argv[:1])
            screens.theme.fonts()
            app.setStyleSheet(screens.STYLE)
            store.settings["updates"] = False
            window = screens.Window(store)
            window.show()
            own = Path(__file__).parent

            def look():                # avant de fermer : la fenêtre arrête VLC en partant
                try:
                    player = window.player
                    found.update(vlc=player.available, refus=player.refused, modules=len(list((Path(sys.executable).parent / "lecteur" / "plugins").rglob("*.dll"))),
                                 langues=len(list((own / "langues").glob("*.json"))), polices=len(list((own / "polices").glob("*.ttf"))),
                                 telephone=(own / "telephone" / "core.js").exists(), image=not screens.icon("app").isNull(), fini=True)
                finally:
                    window.close()
                    app.quit()

            QTimer.singleShot(3000, look)
            app.exec()
    except Exception as error:
        found["erreur"] = f"{type(error).__name__}: {error}"
    report.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
    return 0 if found.get("fini") and found.get("vlc") else 1


def start() -> int:
    gc.set_threshold(50_000, 20, 100)       # des dizaines de milliers de titres : le ménage de la mémoire passait trop souvent
    _own_vlc()
    if "--essai" in sys.argv[:-1]:
        return _trial(Path(sys.argv[sys.argv.index("--essai") + 1]))
    from eclatv import i18n, theme
    from eclatv.store import Store
    store = Store()
    settings = store.settings
    i18n.use(settings["language"])
    if settings["zoom"] != 100:
        os.environ["QT_SCALE_FACTOR"] = str(settings["zoom"] / 100)
    theme.POSTER, theme.SOLID = settings["poster_size"], settings["solid"]
    theme.use(settings["look"])
    from eclatv.app import main
    return main(store)


if __name__ == "__main__":
    raise SystemExit(start())
