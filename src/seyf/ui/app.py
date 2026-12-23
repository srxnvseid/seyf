"""Starts the window and the tray icon."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, qInstallMessageHandler
from PySide6.QtGui import QAction, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import native
from .controller import Controller

QML = Path(__file__).parent / "qml"


def _application() -> QApplication:
    # the installed app has no console, so Qt's messages would be lost
    qInstallMessageHandler(lambda kind, where, text: logging.getLogger("seyf.ui").warning("%s", text))
    native.set_app_id()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Seyf")
    app.setOrganizationName("Seyf")
    app.setWindowIcon(QIcon(str(QML / "icons" / "app.svg")))
    return app


def load(controller: Controller) -> QQmlApplicationEngine:
    QQuickStyle.setStyle("FluentWinUI3" if sys.platform == "win32" else "Fusion")
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"seyf": controller})
    engine.load(QUrl.fromLocalFile(str(QML / "Main.qml")))
    if not engine.rootObjects():
        raise RuntimeError("The window could not be created. The log has the details.")
    window = engine.rootObjects()[0]
    window.colorChanged.connect(lambda _: native.paint_title_bar(window))  # light and dark
    window.show()
    native.paint_title_bar(window)
    return engine


def run_app(demo: bool = False) -> int:
    app = _application()
    one = native.OneWindow()
    if not demo and not one.first():
        return 0
    controller = Controller(demo=demo)
    engine = load(controller)
    window = engine.rootObjects()[0]

    def show() -> None:
        window.show()
        window.raise_()
        window.requestActivate()

    one.asked.connect(show)
    if QSystemTrayIcon.isSystemTrayAvailable():
        app.setQuitOnLastWindowClosed(False)
        tray = QSystemTrayIcon(app.windowIcon(), app)
        menu = QMenu()
        for text, action in (("Open Seyf", show), ("Back up now", controller.backUp), ("Quit", app.quit)):
            item = QAction(text, menu)
            item.triggered.connect(action)
            menu.addAction(item)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda why: show() if why == QSystemTrayIcon.ActivationReason.Trigger else None)
        controller.viewChanged.connect(lambda: tray.setToolTip(f"Seyf: {controller.view.get('status', {}).get('title', 'not set up')}"))
        controller.finished.connect(lambda title, text: window.isVisible() or tray.showMessage(title, text, app.windowIcon()))
        tray.show()
    code = app.exec()
    controller.lock()
    del engine
    return code


def notify(title: str, text: str) -> None:
    """A Windows notification from a scheduled run, when the app itself is not open."""
    app = _application()
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return
    tray = QSystemTrayIcon(app.windowIcon(), app)
    tray.show()
    tray.showMessage(title, text, QSystemTrayIcon.MessageIcon.Warning, 15_000)
    QTimer.singleShot(16_000, app.quit)
    app.exec()
