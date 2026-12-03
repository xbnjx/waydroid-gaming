"""
Resolution & DPI Manager
Manages Android screen dimensions, DPI density, and presets via Waydroid properties.
"""

import logging
import re
from typing import Dict, Any, List, Optional
from waydroid_gaming.backend.waydroid_service import WaydroidService

logger = logging.getLogger("WaydroidGaming.ResolutionManager")


class ResolutionPreset:
    def __init__(self, name: str, width: int, height: int, dpi: int):
        self.name = name
        self.width = width
        self.height = height
        self.dpi = dpi

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "dpi": self.dpi,
            "label": f"{self.name} ({self.width}x{self.height} @ {self.dpi} DPI)"
        }


PRESETS = [
    ResolutionPreset("540p (qHD)", 960, 540, 160),
    ResolutionPreset("720p (HD)", 1280, 720, 240),
    ResolutionPreset("900p (HD+)", 1600, 900, 280),
    ResolutionPreset("1080p (Full HD - Recomendado)", 1920, 1080, 320),
    ResolutionPreset("1440p (2K QHD)", 2560, 1440, 480)
]


class ResolutionManager:
    def __init__(self, waydroid_service: Optional[WaydroidService] = None):
        self._waydroid = waydroid_service or WaydroidService()
        self._current_width = 1280
        self._current_height = 720
        self._current_dpi = 240
        self.read_current_config()

    @property
    def presets(self) -> List[Dict[str, Any]]:
        return [p.to_dict() for p in PRESETS]

    def read_current_config(self, adb_service=None) -> Dict[str, int]:
        """Read active properties from Waydroid, falling back to live ADB wm size/density."""
        found_wh = False
        try:
            w_str = self._waydroid.get_prop("persist.waydroid.width")
            h_str = self._waydroid.get_prop("persist.waydroid.height")
            dpi_str = self._waydroid.get_prop("ro.sf.lcd_density")

            if w_str and w_str.isdigit() and h_str and h_str.isdigit():
                self._current_width = int(w_str)
                self._current_height = int(h_str)
                found_wh = True
            if dpi_str and dpi_str.isdigit():
                self._current_dpi = int(dpi_str)
        except Exception as e:
            logger.debug(f"Error reading props: {e}")

        if adb_service is not None and adb_service.is_available and adb_service.is_connected():
            try:
                code, out, _ = adb_service.run_shell(["wm", "size"], timeout=3)
                if code == 0 and out:
                    m = re.search(r"Override size:\s*(\d+)x(\d+)", out) or re.search(r"Physical size:\s*(\d+)x(\d+)", out)
                    if m and not found_wh:
                        self._current_width = int(m.group(1))
                        self._current_height = int(m.group(2))
                code_d, out_d, _ = adb_service.run_shell(["wm", "density"], timeout=3)
                if code_d == 0 and out_d:
                    md = re.search(r"(?:Override|Physical) density:\s*(\d+)", out_d)
                    if md:
                        self._current_dpi = int(md.group(1))
            except Exception as e:
                logger.debug(f"Error reading ADB wm size/density: {e}")

        return {
            "width": self._current_width,
            "height": self._current_height,
            "dpi": self._current_dpi
        }

    def apply_resolution(self, width: int, height: int, dpi: int, adb_service=None) -> bool:
        """Apply width, height, and density properties to Waydroid."""
        if width <= 0 or height <= 0 or dpi <= 0:
            logger.error("Invalid resolution parameters")
            return False

        width = max(320, int(width) & ~1)
        height = max(240, int(height) & ~1)

        success_w = self._waydroid.set_prop("persist.waydroid.width", str(width))
        success_h = self._waydroid.set_prop("persist.waydroid.height", str(height))
        success_dpi = self._waydroid.set_prop("ro.sf.lcd_density", str(dpi))

        self._current_width = width
        self._current_height = height
        self._current_dpi = dpi

        logger.info(f"Resolution configured to {width}x{height} @ {dpi} DPI")
        return success_w and success_h and success_dpi

    def apply_dynamic_resolution(self, width: int, height: int, adb_service=None) -> bool:
        """Automatically adapt Android container resolution & DPI to match the viewport size."""
        width = max(320, int(width) & ~1)
        height = max(240, int(height) & ~1)

        if width == self._current_width and height == self._current_height:
            return True

        min_dim = min(width, height)
        if min_dim <= 600:
            dpi = 160
        elif min_dim <= 800:
            dpi = 240
        elif min_dim <= 1100:
            dpi = 320
        else:
            dpi = 420

        self._waydroid.set_prop("persist.waydroid.width", str(width))
        self._waydroid.set_prop("persist.waydroid.height", str(height))
        self._waydroid.set_prop("ro.sf.lcd_density", str(dpi))

        if adb_service is not None and adb_service.is_available:
            if not adb_service.is_connected():
                adb_service.connect_ip("192.168.240.112", 5555)
            adb_service.run_shell(["wm", "size", f"{width}x{height}"], timeout=5)
            adb_service.run_shell(["wm", "density", str(dpi)], timeout=5)

        self._current_width = width
        self._current_height = height
        self._current_dpi = dpi

        logger.info(f"Dynamic resolution synced to {width}x{height} @ {dpi} DPI")
        return True
