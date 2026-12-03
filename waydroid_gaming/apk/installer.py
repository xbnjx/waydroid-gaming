"""
APK Installer
Validates, checks device availability, and installs packages via ADB or Waydroid CLI.
"""

import os
import logging
from typing import Dict, Any, Tuple, Optional
from waydroid_gaming.backend.adb_service import AdbService
from waydroid_gaming.backend.waydroid_service import WaydroidService
from waydroid_gaming.apk.inspector import ApkInspector

logger = logging.getLogger("WaydroidGaming.ApkInstaller")


class ApkInstaller:
    def __init__(self, adb_service: Optional[AdbService] = None, waydroid_service: Optional[WaydroidService] = None):
        self._adb = adb_service or AdbService()
        self._waydroid = waydroid_service or WaydroidService()
        self._inspector = ApkInspector()

    def inspect_file(self, apk_path: str) -> Dict[str, Any]:
        """Validate and inspect APK prior to installation."""
        return self._inspector.inspect(apk_path)

    def install(self, apk_path: str) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Execute full installation pipeline:
        1. Validate APK
        2. Inspect metadata
        3. Check container/ADB readiness
        4. Perform installation
        5. Return result and app metadata
        """
        if not self._inspector.validate_apk(apk_path):
            return False, f"El archivo seleccionado no es un APK válido o está corrupto: {apk_path}", {}

        try:
            meta = self._inspector.inspect(apk_path)
        except Exception as e:
            return False, f"Error al analizar el paquete APK: {e}", {}

        # First attempt via ADB if device is connected
        if self._adb.is_available and self._adb.is_connected():
            logger.info(f"Instalando {meta['package_name']} vía ADB...")
            ok, msg = self._adb.install_apk(apk_path)
            if ok:
                self._waydroid.purge_host_desktop_entries()
                return True, f"'{meta['app_name']}' se instaló correctamente mediante ADB.", meta
            else:
                logger.warning(f"ADB install falló ({msg}), intentando con CLI de Waydroid...")

        # Fallback to Waydroid CLI if available
        if self._waydroid.is_installed:
            logger.info(f"Instalando {meta['package_name']} vía Waydroid CLI...")
            try:
                cmd = [self._waydroid._waydroid_bin or "waydroid", "app", "install", apk_path]
                import subprocess
                res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=90)
                if res.returncode == 0:
                    self._waydroid.purge_host_desktop_entries()
                    return True, f"'{meta['app_name']}' se instaló correctamente en Waydroid.", meta
                else:
                    err = res.stderr.strip() or res.stdout.strip()
                    return False, f"Error al instalar mediante Waydroid: {err}", meta
            except Exception as e:
                return False, f"Fallo al ejecutar la instalación en Waydroid: {e}", meta

        return False, "No se pudo conectar con el contenedor de Android ni con el puente ADB. Asegúrate de que Waydroid esté iniciado.", meta
