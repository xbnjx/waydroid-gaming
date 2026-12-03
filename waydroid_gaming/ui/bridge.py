"""
Qt6 Bridge between Python Backend and QML Interface
"""

import json
import os
import time
import logging
from typing import Dict, Any, List
from PyQt6 import QtCore, QtGui, QtWidgets
from waydroid_gaming.backend.waydroid_service import WaydroidService, WaydroidStatus
from waydroid_gaming.backend.adb_service import AdbService
from waydroid_gaming.backend.resource_manager import ResourceManager, ResourceProfile
from waydroid_gaming.backend.graphics_manager import GraphicsManager
from waydroid_gaming.backend.resolution_manager import ResolutionManager
from waydroid_gaming.apk.installer import ApkInstaller
from waydroid_gaming.library.manager import LibraryManager
from waydroid_gaming.window.gaming_window import GamingWindowManager
from waydroid_gaming.keymapper.models import AimShooterAction, TouchAction, WASDAction
from waydroid_gaming.keymapper.scrcpy_engine import ScrcpyKeymapperEngine
from waydroid_gaming.ui.i18n import LANGUAGE_OPTIONS, SUPPORTED_LANGUAGES, TRANSLATIONS


def detect_system_language() -> str:
    """Detect the OS interface language, falling back to English ('en')."""
    raw = QtCore.QLocale.system().name() or os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
    norm = raw.strip().replace("-", "_").lower()
    if norm.startswith(("zh_tw", "zh_hk", "zh_mo", "zh_hant")):
        return "zh-hant"
    if norm.startswith(("zh_cn", "zh_sg", "zh_hans", "zh")):
        return "zh-hans"
    base = norm.split("_", 1)[0]
    if base in SUPPORTED_LANGUAGES:
        return base
    return "en"

logger = logging.getLogger("WaydroidGaming.Bridge")


class AppBridge(QtCore.QObject):
    # Signals
    statusChanged = QtCore.pyqtSignal()
    hardwareChanged = QtCore.pyqtSignal()
    libraryChanged = QtCore.pyqtSignal()
    windowStateChanged = QtCore.pyqtSignal()
    resolutionChanged = QtCore.pyqtSignal()
    keymapperChanged = QtCore.pyqtSignal()
    systemInfoChanged = QtCore.pyqtSignal()
    settingsChanged = QtCore.pyqtSignal()
    apkInstallStatus = QtCore.pyqtSignal(bool, str, str) # success, message, package_name
    notifyMessage = QtCore.pyqtSignal(bool, str) # success, message

    def __init__(
        self,
        waydroid: WaydroidService,
        adb: AdbService,
        resources: ResourceManager,
        graphics: GraphicsManager,
        resolution: ResolutionManager,
        library: LibraryManager,
        window_mgr: GamingWindowManager,
        apk_installer: ApkInstaller,
        keymapper: ScrcpyKeymapperEngine = None,
        parent=None
    ):
        super().__init__(parent)
        self._waydroid = waydroid
        self._adb = adb
        self._resources = resources
        self._graphics = graphics
        self._resolution = resolution
        self._library = library
        self._window_mgr = window_mgr
        self._apk_installer = apk_installer
        self._keymapper = keymapper or ScrcpyKeymapperEngine(adb_service=adb)
        self._keymapper.set_connection_callback(
            lambda _: QtCore.QMetaObject.invokeMethod(
                self, "_emitKeymapperChanged", QtCore.Qt.ConnectionType.QueuedConnection
            )
        )
        self._keymapper.set_toggle_shooter_callback(
            lambda: QtCore.QMetaObject.invokeMethod(
                self, "exitShooterModeIfActive", QtCore.Qt.ConnectionType.QueuedConnection
            )
        )
        self._last_shooter_toggle_ts = 0.0
        self._keymapper_edit_mode = False
        self._keymapper_auto_restored = False
        self._settings_path = os.path.expanduser("~/.config/waydroid-gaming/settings.json")
        self._settings = self._load_settings()
        saved_profile = self._settings.get("active_keymapper_profile", "default")
        if saved_profile:
            self._keymapper.select_profile(saved_profile)
        self._system_info = self._collect_system_info()

        # Connect listeners
        self._waydroid.add_listener(self._on_waydroid_status)
        self._library.add_listener(self._on_library_changed)
        self._window_mgr.set_fullscreen_callback(lambda fs: self.windowStateChanged.emit())
        self._window_mgr.set_mouse_capture_callback(lambda mc: self.windowStateChanged.emit())

        # Timer for live hardware metrics polling
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    def _on_tick(self):
        self.hardwareChanged.emit()

    def _on_waydroid_status(self, status: str, info: Dict[str, Any]):
        self.statusChanged.emit()
        if status == WaydroidStatus.RUNNING:
            self.refreshResolution()
            if not self._keymapper_auto_restored and self._settings.get("keymapper_enabled", False):
                self._keymapper_auto_restored = True
                QtCore.QMetaObject.invokeMethod(
                    self, "_autoRestoreKeymapper", QtCore.Qt.ConnectionType.QueuedConnection
                )

    @QtCore.pyqtSlot()
    def _autoRestoreKeymapper(self):
        QtCore.QTimer.singleShot(3500, lambda: self.setKeymapperEnabled(True))

    @QtCore.pyqtSlot()
    def _emitKeymapperChanged(self):
        self.keymapperChanged.emit()

    def _on_library_changed(self):
        self.libraryChanged.emit()

    # --- Properties ---

    @QtCore.pyqtProperty(str, notify=statusChanged)
    def waydroidStatus(self) -> str:
        return self._waydroid.status

    @QtCore.pyqtProperty(bool, notify=statusChanged)
    def waydroidInstalled(self) -> bool:
        return self._waydroid.is_installed

    @QtCore.pyqtProperty(bool, notify=statusChanged)
    def isContainerInstalled(self) -> bool:
        return self._waydroid.is_container_installed

    @QtCore.pyqtProperty(dict, notify=statusChanged)
    def sessionInfo(self) -> dict:
        return self._waydroid.session_info

    @QtCore.pyqtProperty(bool, notify=statusChanged)
    def adbConnected(self) -> bool:
        return self._adb.is_connected()

    @QtCore.pyqtProperty(bool, notify=statusChanged)
    def adbAvailable(self) -> bool:
        return self._adb.is_available

    @QtCore.pyqtProperty(bool, notify=windowStateChanged)
    def isFullscreen(self) -> bool:
        return self._window_mgr.is_fullscreen

    @QtCore.pyqtProperty(bool, notify=windowStateChanged)
    def isMaximized(self) -> bool:
        return self._window_mgr.is_maximized

    @QtCore.pyqtProperty(bool, notify=windowStateChanged)
    def mouseCaptured(self) -> bool:
        return self._window_mgr.mouse_captured

    @QtCore.pyqtProperty(float, notify=hardwareChanged)
    def cpuPercent(self) -> float:
        return float(self._resources.host_cpu_info["percent_current"])

    @QtCore.pyqtProperty(float, notify=hardwareChanged)
    def ramPercent(self) -> float:
        return float(self._resources.host_ram_info["percent_current"])

    @QtCore.pyqtProperty(float, notify=hardwareChanged)
    def ramUsedGb(self) -> float:
        return float(self._resources.host_ram_info["used_gb"])

    @QtCore.pyqtProperty(float, notify=hardwareChanged)
    def ramTotalGb(self) -> float:
        return float(self._resources.host_ram_info["total_gb"])

    @QtCore.pyqtProperty(int, notify=hardwareChanged)
    def cpuLogicalCores(self) -> int:
        return int(self._resources.host_cpu_info["logical_cores"])

    @QtCore.pyqtProperty(str, constant=True)
    def gpuRenderer(self) -> str:
        return self._graphics.gpu_info.get("renderer", "Desconocido")

    @QtCore.pyqtProperty(str, constant=True)
    def mesaVersion(self) -> str:
        return self._graphics.gpu_info.get("mesa_version", "N/A")

    @QtCore.pyqtProperty(str, constant=True)
    def vulkanVersion(self) -> str:
        return self._graphics.gpu_info.get("vulkan_version", "N/A")

    @QtCore.pyqtProperty(bool, constant=True)
    def vulkanSupported(self) -> bool:
        return bool(self._graphics.gpu_info.get("vulkan_supported", False))

    @QtCore.pyqtProperty(int, notify=resolutionChanged)
    def currentWidth(self) -> int:
        return self._resolution._current_width

    @QtCore.pyqtProperty(int, notify=resolutionChanged)
    def currentHeight(self) -> int:
        return self._resolution._current_height

    @QtCore.pyqtProperty(int, notify=resolutionChanged)
    def currentDpi(self) -> int:
        return self._resolution._current_dpi

    @QtCore.pyqtProperty("QVariantList", constant=True)
    def resolutionPresets(self) -> list:
        return self._resolution.presets

    @QtCore.pyqtProperty("QVariantList", constant=True)
    def cpuOptions(self) -> list:
        return self._resources.get_safe_cpu_options()

    @QtCore.pyqtProperty("QVariantList", constant=True)
    def ramOptions(self) -> list:
        return self._resources.get_safe_ram_options()

    @QtCore.pyqtProperty("QVariantList", notify=libraryChanged)
    def gamesList(self) -> list:
        return [g.to_dict() for g in self._library.get_all()]

    @QtCore.pyqtProperty(bool, notify=keymapperChanged)
    def keymapperActive(self) -> bool:
        return self._keymapper.is_active()

    @QtCore.pyqtProperty(bool, notify=keymapperChanged)
    def keymapperEditMode(self) -> bool:
        return self._keymapper_edit_mode

    @QtCore.pyqtProperty("QVariantMap", notify=keymapperChanged)
    def keymapperProfile(self) -> dict:
        return self._keymapper.profile.to_dict()

    @QtCore.pyqtProperty(bool, notify=keymapperChanged)
    def shooterModeActive(self) -> bool:
        return self._keymapper.shooter_mode_active

    @QtCore.pyqtProperty(bool, notify=keymapperChanged)
    def evdevMouseActive(self) -> bool:
        return self._keymapper.raw_mouse_active

    @QtCore.pyqtProperty(bool, notify=keymapperChanged)
    def rawMouseActive(self) -> bool:
        return self._keymapper.raw_mouse_active

    @QtCore.pyqtProperty(bool, notify=keymapperChanged)
    def keymapperConnected(self) -> bool:
        return self._keymapper.is_connected()

    @QtCore.pyqtProperty("QVariantList", notify=keymapperChanged)
    def keymapperProfilesList(self) -> list:
        return self._keymapper.list_profiles()

    @QtCore.pyqtProperty(str, notify=keymapperChanged)
    def activeKeymapperProfile(self) -> str:
        return self._keymapper.active_profile_name

    @QtCore.pyqtProperty("QVariantMap", notify=systemInfoChanged)
    def systemInfo(self) -> dict:
        return self._system_info

    @QtCore.pyqtProperty(str, notify=systemInfoChanged)
    def armTranslator(self) -> str:
        return str(self._system_info.get("arm_translator", "none"))

    @QtCore.pyqtProperty(str, notify=settingsChanged)
    def language(self) -> str:
        lang = str(self._settings.get("language", detect_system_language())).lower()
        return lang if lang in SUPPORTED_LANGUAGES else "en"

    @QtCore.pyqtProperty("QVariantList", constant=True)
    def languageOptions(self) -> list:
        return LANGUAGE_OPTIONS

    @QtCore.pyqtProperty("QVariantMap", notify=settingsChanged)
    def trMap(self) -> dict:
        return TRANSLATIONS.get(self.language, TRANSLATIONS["en"])

    @QtCore.pyqtProperty(bool, notify=settingsChanged)
    def showKeymapHud(self) -> bool:
        return bool(self._settings.get("show_keymap_hud", True))

    @QtCore.pyqtProperty(bool, notify=settingsChanged)
    def showFps(self) -> bool:
        return bool(self._settings.get("show_fps", False))

    def _load_settings(self) -> dict:
        defaults = {
            "language": detect_system_language(),
            "keymapper_enabled": False,
            "show_keymap_hud": True,
            "show_fps": False,
            "active_keymapper_profile": "default",
        }
        if os.path.exists(self._settings_path):
            try:
                with open(self._settings_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    defaults.update(loaded)
            except Exception as e:
                logger.warning(f"Failed to load settings.json: {e}")
        return defaults

    def _save_settings(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._settings_path), exist_ok=True)
            with open(self._settings_path, "w", encoding="utf-8") as f:
                json.dump(self._settings, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save settings.json: {e}")

    def _collect_system_info(self) -> dict:
        # CPU model + cores
        cpu_model = "Desconocido"
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("model name"):
                        cpu_model = line.split(":", 1)[1].strip()
                        break
        except Exception:
            pass
        cores = os.cpu_count() or 1
        cpu_str = f"{cpu_model} ({cores} hilos)"

        # GPU + Driver
        gpu_info = self._graphics.gpu_info
        gpu_name = gpu_info.get("renderer", "Desconocida")
        mesa = gpu_info.get("mesa_version", "N/A")
        vulkan = gpu_info.get("vulkan_version", "N/A")
        driver_parts = []
        if mesa and mesa != "N/A":
            driver_parts.append(f"Mesa {mesa}" if "Mesa" not in mesa else mesa)
        if vulkan and vulkan != "N/A":
            driver_parts.append(f"Vulkan {vulkan}")
        gpu_driver = " | ".join(driver_parts) if driver_parts else "Driver del sistema"

        # Android Version
        android_ver = "Android (Waydroid)"
        if self._adb.is_available and self._adb.is_connected():
            code, rel, _ = self._adb.run_shell(["getprop", "ro.build.version.release"], timeout=3)
            _, sdk, _ = self._adb.run_shell(["getprop", "ro.build.version.sdk"], timeout=3)
            rel = rel.strip()
            sdk = sdk.strip()
            if code == 0 and rel:
                android_ver = f"Android {rel}" + (f" (API {sdk})" if sdk else "")

        # ARM translator detection (libndk vs libhoudini)
        arm_translator = self._waydroid.detect_arm_translator()
        if arm_translator == "none" and self._adb.is_available and self._adb.is_connected():
            _, adb_bridge, _ = self._adb.run_shell(["getprop", "ro.dalvik.vm.native.bridge"], timeout=3)
            ab = adb_bridge.lower()
            if "libndk" in ab:
                arm_translator = "libndk"
            elif "libhoudini" in ab:
                arm_translator = "libhoudini"

        res_str = f"{self._resolution._current_width}x{self._resolution._current_height} @ {self._resolution._current_dpi} DPI"
        return {
            "android_version": android_ver,
            "resolution": res_str,
            "cpu": cpu_str,
            "gpu": gpu_name,
            "gpu_driver": gpu_driver,
            "arm_translator": arm_translator,
            "arm_installed": arm_translator != "none",
            "houdini_installed": arm_translator == "libhoudini",
        }

    @QtCore.pyqtSlot()
    def refreshSystemInfo(self):
        def _worker():
            self._resolution.read_current_config()
            self._system_info = self._collect_system_info()
            self.systemInfoChanged.emit()

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    # --- Invokable Slots ---

    @QtCore.pyqtSlot(str, str, str, str, result=bool)
    def installWaydroidContainer(self, system_type: str, system_ota: str, vendor_ota: str, arm_translator: str = "libhoudini") -> bool:
        """Start container download and initialization."""
        msg_tpl = self.trMap.get("installingContainerToast", "Iniciando instalación del contenedor Android ({type})...")
        self.notifyMessage.emit(True, msg_tpl.format(type=f"{system_type} + {arm_translator}"))
        ok = self._waydroid.run_container_installer_terminal(
            system_type=system_type,
            system_ota=system_ota,
            vendor_ota=vendor_ota,
            language=self.language,
            arm_translator=arm_translator,
        )
        return ok

    @QtCore.pyqtSlot(str, result=bool)
    def switchArmTranslator(self, target: str) -> bool:
        """Cleanly purge existing ARM translator and install the chosen one (libhoudini or libndk)."""
        import platform
        if platform.machine() not in ("x86_64", "AMD64"):
            self.notifyMessage.emit(False, self.trMap.get("armOnlyX86Error", "La traducción ARM solo aplica a sistemas x86_64."))
            return False
        if not self._waydroid.is_container_installed:
            self.notifyMessage.emit(False, self.trMap.get("armNotInstalledError", "Inicializa primero el contenedor Android."))
            return False

        clean_target = (target or "").lower().strip()
        if clean_target == "native":
            clean_target = "none"
        if clean_target not in ("libhoudini", "libndk", "none"):
            return False

        msg_tpl = self.trMap.get("switchingArmToast", "Cambiando traductor ARM a {arm}...")
        self.notifyMessage.emit(True, msg_tpl.format(arm=clean_target))

        def _after_switch():
            self.refreshSystemInfo()
            if self._waydroid.is_container_installed:
                self._waydroid.start_session(wayland_display="waydroid-wayland")

        return self._waydroid.switch_arm_translator_terminal(
            target_translator=clean_target,
            language=self.language,
            on_complete=_after_switch,
        )

    @QtCore.pyqtSlot(result=bool)
    def uninstallEmulatorKeepKeymaps(self) -> bool:
        """Uninstall Waydroid and Waydroid Gaming completely while preserving Keymapper profiles."""
        self.notifyMessage.emit(True, self.trMap.get("uninstallingToast", "Desinstalando emulador (conservando perfiles de Keymapper)..."))
        # NOTE: Do NOT auto-quit here. pkexec launches an independent privileged terminal;
        # killing the app immediately (even after 400 ms) destroys the pkexec auth dialog
        # before the user can enter their password. The terminal process is fully detached,
        # so the app can safely remain open while the uninstall runs in the background.
        return self._waydroid.uninstall_emulator_keep_keymaps()

    @QtCore.pyqtSlot()
    def startWaydroid(self):
        if not self._waydroid.is_installed:
            self.notifyMessage.emit(False, "Waydroid no está instalado en el sistema host.")
            return
        self.notifyMessage.emit(True, "Iniciando contenedor Android en ventana Gaming...")
        self._waydroid.start_session(wayland_display="waydroid-wayland")

    @QtCore.pyqtSlot()
    def stopWaydroid(self):
        self._waydroid.stop_session()
        self.notifyMessage.emit(True, "Deteniendo sesión de Waydroid...")

    @QtCore.pyqtSlot()
    def restartWaydroid(self):
        if not self._waydroid.is_installed:
            self.notifyMessage.emit(False, "Waydroid no está instalado en el sistema host.")
            return
        self._waydroid.restart_session(wayland_display="waydroid-wayland")
        self.notifyMessage.emit(True, "Reiniciando sesión de Waydroid...")

    @QtCore.pyqtSlot()
    def showFullUI(self):
        self._waydroid.show_full_ui(wayland_display="waydroid-wayland")

    @QtCore.pyqtSlot(str)
    def launchGame(self, package_name: str):
        ok = self._library.launch_game(package_name)
        if not ok:
            self.notifyMessage.emit(False, f"No se pudo iniciar {package_name}. ¿Está el contenedor corriendo?")

    @QtCore.pyqtSlot(str)
    def toggleFavorite(self, package_name: str):
        self._library.toggle_favorite(package_name)

    @QtCore.pyqtSlot()
    def syncApps(self):
        self._library.sync_with_android()
        self.notifyMessage.emit(True, "Biblioteca sincronizada con Android.")

    @QtCore.pyqtSlot()
    def refreshResolution(self):
        def _worker():
            self._resolution.read_current_config(adb_service=self._adb)
            self._keymapper.set_device_resolution(self._resolution._current_width, self._resolution._current_height)
            self.resolutionChanged.emit()

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    @QtCore.pyqtSlot(int, int, int)
    def applyResolution(self, width: int, height: int, dpi: int):
        self._settings["resolution_width"] = width
        self._settings["resolution_height"] = height
        self._settings["resolution_dpi"] = dpi
        self._save_settings()
        def _worker():
            self._resolution.apply_resolution(width, height, dpi)
            self._keymapper.set_device_resolution(self._resolution._current_width, self._resolution._current_height)
            self.resolutionChanged.emit()
            if self._waydroid.status == WaydroidStatus.RUNNING:
                was_active = self._keymapper.is_active()
                if was_active:
                    self._keymapper.stop_listening()
                    self.keymapperChanged.emit()
                self.notifyMessage.emit(True, f"Aplicando {width}x{height} @ {dpi} DPI (reiniciando sesión)...")
                self._waydroid.start_session(wayland_display="waydroid-wayland")
                if was_active:
                    self._keymapper_auto_restored = False
            else:
                self.notifyMessage.emit(True, f"Resolución configurada: {width}x{height} @ {dpi} DPI")

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    @QtCore.pyqtSlot(str)
    def applyResourceProfile(self, profile: str):
        spec = self._resources.get_profile_settings(profile)
        logger.info(f"Perfil de recursos aplicado: {spec}")
        self.hardwareChanged.emit()
        self.notifyMessage.emit(True, f"Perfil '{profile.capitalize()}' activo: {spec['cpu_cores']} hilos de CPU y {spec['ram_gb']} GB de RAM.")

    @QtCore.pyqtSlot()
    def toggleFullscreen(self):
        self._window_mgr.toggle_fullscreen()

    @QtCore.pyqtSlot()
    def toggleMouseCapture(self):
        self._window_mgr.toggle_mouse_capture()

    @QtCore.pyqtSlot(str)
    def sendAndroidNav(self, action: str):
        action = action.lower()
        if action == "home":
            self._adb.send_keyevent(3)
        elif action == "back":
            self._adb.send_keyevent(4)
        elif action == "recents":
            self._adb.send_keyevent(187)
        elif action == "volup":
            self._adb.send_keyevent(24)
        elif action == "voldown":
            self._adb.send_keyevent(25)
        elif action == "mute":
            self._adb.send_keyevent(164)

    @QtCore.pyqtSlot(int)
    def rotateScreen(self, rotation: int):
        self._adb.set_screen_rotation(rotation)

    @QtCore.pyqtSlot(str)
    def installApk(self, file_path: str):
        """Asynchronously install APK and emit signal."""
        clean_path = file_path.replace("file://", "")
        def _worker():
            ok, msg, meta = self._apk_installer.install(clean_path)
            pkg = meta.get("package_name", "")
            if ok and meta:
                # Add to library
                from waydroid_gaming.library.models import GameItem
                item = GameItem(
                    package_name=meta["package_name"],
                    display_name=meta["app_name"],
                    icon_path=meta.get("icon_path", "")
                )
                self._library.add_or_update_game(item)
            self.apkInstallStatus.emit(ok, msg, pkg)

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    @QtCore.pyqtSlot(result=str)
    def openApkFileDialog(self) -> str:
        """Native Linux file picker for APK files."""
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            None,
            "Seleccionar paquete Android APK",
            os.path.expanduser("~"),
            "Paquetes Android (*.apk);;Todos los archivos (*)"
        )
        return file_path or ""

    @QtCore.pyqtSlot(int, int)
    def syncViewportResolution(self, width: int, height: int):
        """Synchronize Android container resolution with the current viewport size."""
        def _worker():
            ok = self._resolution.apply_dynamic_resolution(width, height, adb_service=self._adb)
            self._keymapper.set_device_resolution(self._resolution._current_width, self._resolution._current_height)
            if ok:
                self.resolutionChanged.emit()

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    @QtCore.pyqtSlot()
    def toggleKeymapper(self):
        self.setKeymapperEnabled(not self._keymapper.is_active())

    @QtCore.pyqtSlot()
    def toggleKeymapperEditMode(self):
        self._keymapper_edit_mode = not self._keymapper_edit_mode
        if self._keymapper_edit_mode and self._keymapper.is_active():
            self._keymapper.stop_listening()
        self.keymapperChanged.emit()

    @QtCore.pyqtSlot(str, float, float)
    def addKeymapTap(self, key: str, x_percent: float, y_percent: float):
        clean_key = key.strip().upper()
        if not clean_key:
            return
        self._keymapper.profile.taps.append(TouchAction(clean_key, x_percent, y_percent, clean_key))
        self._keymapper.save_profile()
        self.keymapperChanged.emit()

    @QtCore.pyqtSlot(int, float, float)
    def updateKeymapTap(self, index: int, x_percent: float, y_percent: float):
        taps = self._keymapper.profile.taps
        if 0 <= index < len(taps):
            taps[index].x_percent = max(0.0, min(1.0, x_percent))
            taps[index].y_percent = max(0.0, min(1.0, y_percent))
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(int, str)
    def rebindKeymapTap(self, index: int, new_key: str):
        clean_key = new_key.strip().upper()
        taps = self._keymapper.profile.taps
        if clean_key and 0 <= index < len(taps):
            taps[index].key = clean_key
            taps[index].label = clean_key
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(int)
    def removeKeymapTap(self, index: int):
        taps = self._keymapper.profile.taps
        if 0 <= index < len(taps):
            taps.pop(index)
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot()
    def toggleKeymapWasd(self):
        if self._keymapper.profile.wasd is None:
            self._keymapper.profile.wasd = WASDAction(center_x_percent=0.18, center_y_percent=0.72, radius_percent=0.11)
        else:
            self._keymapper.profile.wasd = None
        self._keymapper.save_profile()
        self.keymapperChanged.emit()

    @QtCore.pyqtSlot(float, float)
    def updateKeymapWasd(self, x_percent: float, y_percent: float):
        if self._keymapper.profile.wasd is not None:
            self._keymapper.profile.wasd.center_x_percent = max(0.05, min(0.95, x_percent))
            self._keymapper.profile.wasd.center_y_percent = max(0.05, min(0.95, y_percent))
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(str, bool)
    def onKeymapperKey(self, key_name: str, pressed: bool):
        self._keymapper.handle_key_event(key_name, pressed)

    @QtCore.pyqtSlot(str, float, float)
    def onKeymapperMousePassthrough(self, action_name: str, x_pct: float, y_pct: float):
        self._keymapper.handle_passthrough_mouse(action_name, x_pct, y_pct)

    def handle_qt_key_event(self, qt_key: int, text: str, pressed: bool) -> bool:
        """Application-level key router when Keymapper is active and not editing."""
        if not self._keymapper.is_active() or self._keymapper_edit_mode:
            return False

        key_map = {
            int(QtCore.Qt.Key.Key_Control): "CTRL",
            int(QtCore.Qt.Key.Key_Alt): "ALT",
            int(QtCore.Qt.Key.Key_Shift): "SHIFT",
            int(QtCore.Qt.Key.Key_Space): "SPACE",
            int(QtCore.Qt.Key.Key_Tab): "TAB",
            int(QtCore.Qt.Key.Key_Return): "ENTER",
            int(QtCore.Qt.Key.Key_Enter): "ENTER",
            int(QtCore.Qt.Key.Key_Escape): "ESC",
            int(QtCore.Qt.Key.Key_F1): "F1",
            int(QtCore.Qt.Key.Key_F2): "F2",
            int(QtCore.Qt.Key.Key_F3): "F3",
            int(QtCore.Qt.Key.Key_F4): "F4",
            int(QtCore.Qt.Key.Key_F5): "F5",
            int(QtCore.Qt.Key.Key_F6): "F6",
            int(QtCore.Qt.Key.Key_F7): "F7",
            int(QtCore.Qt.Key.Key_F8): "F8",
            int(QtCore.Qt.Key.Key_F9): "F9",
            int(QtCore.Qt.Key.Key_F10): "F10",
            int(QtCore.Qt.Key.Key_F12): "F12",
        }
        key_name = key_map.get(int(qt_key))
        if not key_name and text:
            key_name = text.strip().upper()
        if not key_name:
            return False

        aim = self._keymapper.profile.aim_shooter
        if aim is not None and key_name == aim.toggle_key.upper():
            if pressed:
                self.toggleShooterMode()
            return True

        if self._keymapper.is_key_mapped(key_name):
            self._keymapper.handle_key_event(key_name, pressed)
            return True

        return False

    @QtCore.pyqtSlot()
    def releaseAllKeymapperTouches(self):
        self._keymapper.release_all_touches()

    @QtCore.pyqtSlot(float, float)
    def warpCursorTo(self, global_x: float, global_y: float):
        QtGui.QCursor.setPos(int(global_x), int(global_y))

    @QtCore.pyqtSlot(float, float)
    def setAimScreenAnchor(self, global_x: float, global_y: float):
        self._keymapper.set_aim_screen_anchor(int(global_x), int(global_y))

    @QtCore.pyqtSlot(float, float, float, float)
    def setAimScreenRegion(self, global_x: float, global_y: float, box_half_w: float, box_half_h: float):
        self._keymapper.set_aim_screen_anchor(int(global_x), int(global_y), int(box_half_w), int(box_half_h))

    @QtCore.pyqtSlot()
    def toggleShooterMode(self):
        now = time.monotonic()
        if now - self._last_shooter_toggle_ts < 0.15:
            return
        self._last_shooter_toggle_ts = now
        new_state = not self._keymapper.shooter_mode_active
        self._keymapper.set_shooter_mode(new_state)
        if not new_state:
            self._keymapper.release_all_touches()
        self.keymapperChanged.emit()

    @QtCore.pyqtSlot()
    def exitShooterModeIfActive(self):
        if self._keymapper.shooter_mode_active:
            self._last_shooter_toggle_ts = time.monotonic()
            self._keymapper.set_shooter_mode(False)
            self._keymapper.release_all_touches()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot()
    def toggleKeymapShooter(self):
        if self._keymapper.profile.aim_shooter is None:
            self._keymapper.profile.aim_shooter = AimShooterAction()
        else:
            self._keymapper.profile.aim_shooter = None
        self._keymapper.save_profile()
        self.keymapperChanged.emit()

    @QtCore.pyqtSlot(float, float)
    def updateKeymapShooter(self, x_percent: float, y_percent: float):
        if self._keymapper.profile.aim_shooter is not None:
            aim = self._keymapper.profile.aim_shooter
            hw = aim.box_width_percent / 2.0
            hh = aim.box_height_percent / 2.0
            aim.center_x_percent = max(hw, min(1.0 - hw, float(x_percent)))
            aim.center_y_percent = max(hh, min(1.0 - hh, float(y_percent)))
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(float, float)
    def updateKeymapShooterBox(self, w_pct: float, h_pct: float):
        if self._keymapper.profile.aim_shooter is not None:
            aim = self._keymapper.profile.aim_shooter
            w = round(max(0.06, min(1.0, float(w_pct))), 3)
            h = round(max(0.06, min(1.0, float(h_pct))), 3)
            aim.box_width_percent = w
            aim.box_height_percent = h
            aim.center_x_percent = max(w / 2.0, min(1.0 - w / 2.0, aim.center_x_percent))
            aim.center_y_percent = max(h / 2.0, min(1.0 - h / 2.0, aim.center_y_percent))
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(float, float, float, float)
    def updateKeymapShooterRect(self, cx: float, cy: float, w_pct: float, h_pct: float):
        if self._keymapper.profile.aim_shooter is not None:
            aim = self._keymapper.profile.aim_shooter
            w = round(max(0.06, min(1.0, float(w_pct))), 3)
            h = round(max(0.06, min(1.0, float(h_pct))), 3)
            aim.box_width_percent = w
            aim.box_height_percent = h
            aim.center_x_percent = max(w / 2.0, min(1.0 - w / 2.0, float(cx)))
            aim.center_y_percent = max(h / 2.0, min(1.0 - h / 2.0, float(cy)))
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(float, float)
    def updateKeymapShooterFire(self, x_percent: float, y_percent: float):
        if self._keymapper.profile.aim_shooter is not None:
            self._keymapper.profile.aim_shooter.fire_x_percent = max(0.05, min(0.95, x_percent))
            self._keymapper.profile.aim_shooter.fire_y_percent = max(0.05, min(0.95, y_percent))
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(float, float)
    def updateKeymapShooterAds(self, x_percent: float, y_percent: float):
        if self._keymapper.profile.aim_shooter is not None:
            self._keymapper.profile.aim_shooter.ads_x_percent = max(0.05, min(0.95, x_percent))
            self._keymapper.profile.aim_shooter.ads_y_percent = max(0.05, min(0.95, y_percent))
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(str)
    def rebindAimToggleKey(self, key_name: str):
        clean_key = key_name.strip().upper()
        if clean_key and self._keymapper.profile.aim_shooter is not None:
            self._keymapper.profile.aim_shooter.toggle_key = clean_key
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(float, float)
    def setAimSensitivity(self, sens_x_pct: float, sens_y_pct: float):
        if self._keymapper.profile.aim_shooter is not None:
            self._keymapper.profile.aim_shooter.sensitivity_x_percent = round(max(0.0, min(100.0, float(sens_x_pct))), 1)
            self._keymapper.profile.aim_shooter.sensitivity_y_percent = round(max(0.0, min(100.0, float(sens_y_pct))), 1)
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(bool)
    def setShooterFireEnabled(self, enabled: bool):
        if self._keymapper.profile.aim_shooter is not None:
            self._keymapper.profile.aim_shooter.fire_enabled = bool(enabled)
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(bool)
    def setShooterAdsEnabled(self, enabled: bool):
        if self._keymapper.profile.aim_shooter is not None:
            self._keymapper.profile.aim_shooter.ads_enabled = bool(enabled)
            self._keymapper.save_profile()
            self.keymapperChanged.emit()

    @QtCore.pyqtSlot(float, float)
    def onKeymapperMouseDelta(self, dx: float, dy: float):
        self._keymapper.handle_mouse_delta(dx, dy)

    @QtCore.pyqtSlot(str, bool)
    def onKeymapperMouseButton(self, button: str, pressed: bool):
        self._keymapper.handle_mouse_button(button, pressed)

    @QtCore.pyqtSlot(str)
    def selectKeymapperProfile(self, name: str):
        self._keymapper.select_profile(name)
        self._settings["active_keymapper_profile"] = self._keymapper.active_profile_name
        self._save_settings()
        self.keymapperChanged.emit()

    @QtCore.pyqtSlot(str)
    def createKeymapperProfile(self, name: str):
        clean = name.strip() or f"perfil_{len(self._keymapper.list_profiles()) + 1}"
        self._keymapper.create_profile(clean)
        self._settings["active_keymapper_profile"] = self._keymapper.active_profile_name
        self._save_settings()
        self.keymapperChanged.emit()
        self.notifyMessage.emit(True, f"Perfil '{clean}' creado y guardado.")

    @QtCore.pyqtSlot(bool)
    def setShowKeymapHud(self, enabled: bool):
        self._settings["show_keymap_hud"] = bool(enabled)
        self._save_settings()
        self.settingsChanged.emit()

    @QtCore.pyqtSlot(bool)
    def setShowFps(self, enabled: bool):
        self._settings["show_fps"] = bool(enabled)
        self._save_settings()
        self.settingsChanged.emit()

    @QtCore.pyqtSlot(bool)
    def setKeymapperEnabled(self, enabled: bool):
        if enabled:
            self._keymapper.set_device_resolution(self._resolution._current_width, self._resolution._current_height)
            ok = self._keymapper.start_listening()
            if ok:
                self._keymapper_edit_mode = False
                self._settings["keymapper_enabled"] = True
                self._save_settings()
                self.notifyMessage.emit(True, "Keymapper activado.")
            else:
                self.notifyMessage.emit(False, "No se pudo iniciar el Keymapper (verifica ADB).")
        else:
            self._keymapper.stop_listening()
            self._settings["keymapper_enabled"] = False
            self._save_settings()
            self.notifyMessage.emit(True, "Keymapper desactivado.")
        self.keymapperChanged.emit()

    @QtCore.pyqtSlot(str)
    def deleteKeymapperProfile(self, name: str):
        if self._keymapper.delete_profile(name):
            self._settings["active_keymapper_profile"] = self._keymapper.active_profile_name
            self._save_settings()
            self.keymapperChanged.emit()
            self.notifyMessage.emit(True, f"Perfil '{name}' eliminado.")

    @QtCore.pyqtSlot(str, str, result=bool)
    def renameKeymapperProfile(self, old_name: str, new_name: str) -> bool:
        ok, final_name = self._keymapper.rename_profile(old_name, new_name)
        if ok:
            self._settings["active_keymapper_profile"] = self._keymapper.active_profile_name
            self._save_settings()
            self.keymapperChanged.emit()
            msg_tpl = self.trMap.get("profileRenamedToast", "Perfil renombrado a '{name}'.")
            self.notifyMessage.emit(True, msg_tpl.format(name=final_name))
            return True
        err_msg = self.trMap.get("profileRenameErrorToast", "Nombre inválido o ya existe un perfil con ese nombre.")
        self.notifyMessage.emit(False, err_msg)
        return False

    @QtCore.pyqtSlot(str)
    def setLanguage(self, lang: str):
        clean = (lang or "en").strip().lower()
        if clean not in SUPPORTED_LANGUAGES:
            clean = "en"
        self._settings["language"] = clean
        self._save_settings()
        self.settingsChanged.emit()

    @QtCore.pyqtSlot()
    def shutdownEmulator(self):
        logger.info("Full emulator shutdown requested by user.")
        self._keymapper.stop_listening()
        self._waydroid.stop_polling()
        self._waydroid.stop_session_sync(timeout=10)
        self._waydroid.purge_host_desktop_entries()
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.quit()
            self.notifyMessage.emit(True, f"Mapeo cargado para mando: {gamepad_name}")
