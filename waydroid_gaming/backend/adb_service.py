"""
ADB Bridge Service
Handles device communication, application management, shell execution and input injection.
"""

import os
import shutil
import subprocess
import logging
from typing import Optional, List, Dict, Tuple

logger = logging.getLogger("WaydroidGaming.AdbService")


class AdbService:
    def __init__(self, adb_path: Optional[str] = None):
        self._adb_bin = adb_path or shutil.which("adb") or "/usr/bin/adb"
        self._device_serial: Optional[str] = None

    @property
    def is_available(self) -> bool:
        return os.path.exists(self._adb_bin) and os.access(self._adb_bin, os.X_OK)

    def _base_cmd(self) -> List[str]:
        cmd = [self._adb_bin]
        if self._device_serial:
            cmd.extend(["-s", self._device_serial])
        return cmd

    def get_devices(self) -> List[Dict[str, str]]:
        """List connected ADB devices."""
        if not self.is_available:
            return []
        devices = []
        try:
            res = subprocess.run([self._adb_bin, "devices", "-l"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            for line in res.stdout.splitlines()[1:]:
                line = line.strip()
                if not line:
                    continue
                parts = line.split()
                if len(parts) >= 2:
                    serial = parts[0]
                    state = parts[1]
                    info = {"serial": serial, "state": state}
                    for extra in parts[2:]:
                        if ":" in extra:
                            k, v = extra.split(":", 1)
                            info[k] = v
                    devices.append(info)
        except Exception as e:
            logger.error(f"Error checking ADB devices: {e}")
        return devices

    def is_connected(self) -> bool:
        devices = self.get_devices()
        return any(d["state"] == "device" for d in devices)

    def connect_ip(self, ip: str, port: int = 5555) -> bool:
        """Disconnect stale offline socket and connect ADB over network to Waydroid IP."""
        if not self.is_available or not ip:
            return False
        try:
            target = f"{ip}:{port}"
            subprocess.run([self._adb_bin, "disconnect", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            res = subprocess.run([self._adb_bin, "connect", target], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            logger.info(f"ADB connect {target}: {res.stdout.strip()}")
            return "connected to" in res.stdout
        except Exception as e:
            logger.error(f"Failed to connect ADB to {ip}:{port}: {e}")
            return False

    def run_shell(self, command: List[str], timeout: int = 10) -> Tuple[int, str, str]:
        """Execute a safe shell command on the Android device without string concatenation."""
        if not self.is_available:
            return -1, "", "ADB not available"
        try:
            full_cmd = self._base_cmd() + ["shell"] + command
            res = subprocess.run(full_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)
            return res.returncode, res.stdout, res.stderr
        except subprocess.TimeoutExpired:
            return -2, "", "ADB command timed out"
        except Exception as e:
            return -1, "", str(e)

    def get_installed_packages(self, third_party_only: bool = True) -> List[str]:
        """Return list of installed package names."""
        args = ["pm", "list", "packages"]
        if third_party_only:
            args.append("-3")
        code, out, _ = self.run_shell(args)
        if code != 0:
            return []
        pkgs = []
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                pkgs.append(line.split("package:", 1)[1].strip())
        return pkgs

    def install_apk(self, apk_path: str, grant_permissions: bool = True) -> Tuple[bool, str]:
        """Install an APK using ADB install."""
        if not os.path.exists(apk_path):
            return False, f"El archivo APK no existe: {apk_path}"
        if not self.is_available:
            return False, "ADB no está instalado en el sistema host"

        cmd = self._base_cmd() + ["install", "-r"]
        if grant_permissions:
            cmd.append("-g")
        cmd.append(apk_path)

        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
            output = res.stdout + res.stderr
            if "Success" in output:
                return True, "Instalación completada exitosamente."
            else:
                return False, f"Error en la instalación: {output.strip()}"
        except subprocess.TimeoutExpired:
            return False, "Tiempo de espera agotado al instalar el APK."
        except Exception as e:
            return False, f"Error inesperado al ejecutar ADB install: {e}"

    def launch_package(self, package_name: str) -> bool:
        """Launch an app using monkey launcher intent."""
        code, _, _ = self.run_shell(["monkey", "-p", package_name, "-c", "android.intent.category.LAUNCHER", "1"])
        return code == 0

    def send_keyevent(self, keycode: int) -> bool:
        """Send an Android keyevent (e.g. 3=HOME, 4=BACK, 187=APP_SWITCH, 24=VOL_UP, 25=VOL_DOWN)."""
        code, _, _ = self.run_shell(["input", "keyevent", str(keycode)])
        return code == 0

    def send_tap(self, x: int, y: int) -> bool:
        """Send tap event."""
        code, _, _ = self.run_shell(["input", "tap", str(x), str(y)])
        return code == 0

    def send_swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 200) -> bool:
        """Send swipe event."""
        code, _, _ = self.run_shell(["input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration_ms)])
        return code == 0

    def set_screen_rotation(self, rotation: int) -> bool:
        """Set screen rotation: 0 (portrait), 1 (landscape 90), 2 (portrait 180), 3 (landscape 270)."""
        # Disable auto-rotate first
        self.run_shell(["settings", "put", "system", "accelerometer_rotation", "0"])
        code, _, _ = self.run_shell(["settings", "put", "system", "user_rotation", str(rotation)])
        return code == 0
