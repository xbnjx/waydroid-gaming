"""
Waydroid Gaming Main Application Bootstrap
"""

import os
import sys
import logging
from typing import Optional

# Ensure QT_QPA_PLATFORMTHEME avoids conflicting with GNOME xsettings on Ubuntu 24.04/26.04
if "QT_QPA_PLATFORMTHEME" not in os.environ:
    os.environ["QT_QPA_PLATFORMTHEME"] = "generic"

from PyQt6 import QtCore, QtGui, QtWidgets, QtQml
from waydroid_gaming.backend.waydroid_service import WaydroidService
from waydroid_gaming.backend.adb_service import AdbService
from waydroid_gaming.backend.resource_manager import ResourceManager
from waydroid_gaming.backend.graphics_manager import GraphicsManager
from waydroid_gaming.backend.resolution_manager import ResolutionManager
from waydroid_gaming.apk.installer import ApkInstaller
from waydroid_gaming.library.manager import LibraryManager
from waydroid_gaming.window.gaming_window import GamingWindowManager
from waydroid_gaming.keymapper.scrcpy_engine import ScrcpyKeymapperEngine
from waydroid_gaming.ui.bridge import AppBridge

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s"
)
logger = logging.getLogger("WaydroidGaming")


class KeymapperEventFilter(QtCore.QObject):
    """Global Qt key event filter to ensure CTRL/F1/WASD/mapped keys always work regardless of focus."""

    def __init__(self, bridge: AppBridge, parent=None):
        super().__init__(parent)
        self._bridge = bridge

    def eventFilter(self, obj, event):
        etype = event.type()
        if etype in (QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.KeyRelease):
            if hasattr(event, "isAutoRepeat") and event.isAutoRepeat():
                return False
            if etype == QtCore.QEvent.Type.KeyPress and event.key() == QtCore.Qt.Key.Key_F11:
                self._bridge.toggleFullscreen()
                return True
            pressed = etype == QtCore.QEvent.Type.KeyPress
            if self._bridge.handle_qt_key_event(event.key(), event.text(), pressed):
                return True
        return super().eventFilter(obj, event)


def create_application(argv: Optional[list] = None) -> int:
    argv = argv or sys.argv
    app = QtWidgets.QApplication(argv)
    # Ensure broad Unicode script fallback (Latin, Cyrillic, Arabic/Urdu, Devanagari, Bengali, CJK)
    ui_font = QtGui.QFont()
    ui_font.setFamilies([
        "Noto Sans",
        "Noto Sans CJK SC",
        "Noto Sans CJK TC",
        "Noto Sans CJK JP",
        "Noto Sans CJK KR",
        "Noto Sans Arabic",
        "Noto Naskh Arabic",
        "Noto Sans Devanagari",
        "Noto Sans Bengali",
        "DejaVu Sans",
        "Sans Serif",
    ])
    ui_font.setStyleStrategy(QtGui.QFont.StyleStrategy.PreferAntialias)
    app.setFont(ui_font)
    app.setApplicationName("Waydroid Gaming")
    app.setOrganizationName("WaydroidGaming")
    app.setApplicationVersion("0.1.0")
    icon_path = os.path.join(os.path.dirname(__file__), "ui", "assets", "waydroid-gaming.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QtGui.QIcon(icon_path))

    # Instantiate Core Services
    waydroid = WaydroidService()
    waydroid.purge_host_desktop_entries()
    adb = AdbService()
    resources = ResourceManager()
    graphics = GraphicsManager()
    resolution = ResolutionManager(waydroid_service=waydroid)
    library = LibraryManager(waydroid_service=waydroid, adb_service=adb)
    window_mgr = GamingWindowManager()
    apk_installer = ApkInstaller(adb_service=adb, waydroid_service=waydroid)
    keymapper = ScrcpyKeymapperEngine(adb_service=adb)

    # Initialize Bridge
    bridge = AppBridge(
        waydroid=waydroid,
        adb=adb,
        resources=resources,
        graphics=graphics,
        resolution=resolution,
        library=library,
        window_mgr=window_mgr,
        apk_installer=apk_installer,
        keymapper=keymapper,
    )

    # Setup QML Engine
    engine = QtQml.QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)

    key_filter = KeymapperEventFilter(bridge=bridge, parent=app)
    app.installEventFilter(key_filter)

    qml_file = os.path.join(os.path.dirname(__file__), "ui", "qml", "Main.qml")
    engine.load(QtCore.QUrl.fromLocalFile(qml_file))

    if not engine.rootObjects():
        logger.error("Failed to load QML interface")
        return -1

    # Start periodic status monitoring (reduced frequency to minimize CPU overhead)
    waydroid.start_polling(interval_seconds=8.0)

    def on_app_state_changed(state):
        if state != QtCore.Qt.ApplicationState.ApplicationActive:
            bridge.exitShooterModeIfActive()

    app.applicationStateChanged.connect(on_app_state_changed)

    def on_cleanup():
        logger.info("Closing Waydroid Gaming...")
        keymapper.stop_listening()
        waydroid.stop_polling()
        waydroid.stop_session_sync(timeout=5)

    app.aboutToQuit.connect(on_cleanup)

    # Run event loop
    return app.exec()


if __name__ == "__main__":
    sys.exit(create_application())
