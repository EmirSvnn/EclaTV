import socket
import sys

import pytest


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    """Rien ne sort sur Internet pendant un essai, et ses fenêtres se taisent ensuite."""
    real = socket.create_connection

    def local(address, *args, **kwargs):
        if address[0] not in ("127.0.0.1", "localhost", "::1"):
            raise OSError("pas d'Internet pendant les essais")
        return real(address, *args, **kwargs)
    monkeypatch.setattr(socket, "create_connection", local)
    yield
    widgets = sys.modules.get("PySide6.QtWidgets")
    app = widgets and widgets.QApplication.instance()
    if app:
        from PySide6.QtCore import QAbstractAnimation, QTimer
        for window in app.topLevelWidgets():
            for timer in window.findChildren(QTimer):
                timer.stop()
            for move in window.findChildren(QAbstractAnimation):
                move.stop()
            window.hide()
