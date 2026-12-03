"""
Graphics Backend Manager
Inspects GPU hardware, Mesa version, OpenGL ES, and Vulkan driver capabilities.
"""

import os
import subprocess
import logging
from typing import Dict, Any, List

logger = logging.getLogger("WaydroidGaming.GraphicsManager")


class GraphicsManager:
    def __init__(self):
        self._gpu_info = self._detect_gpu()

    @property
    def gpu_info(self) -> Dict[str, Any]:
        return self._gpu_info

    def _detect_gpu(self) -> Dict[str, Any]:
        info: Dict[str, Any] = {
            "vendor": "Desconocido",
            "renderer": "Desconocido",
            "mesa_version": "N/A",
            "opengl_es": "N/A",
            "vulkan_supported": False,
            "vulkan_version": "N/A",
            "render_node": "/dev/dri/renderD128",
            "hardware_accel": True
        }

        # Check render nodes
        if os.path.exists("/dev/dri/renderD128"):
            info["render_node"] = "/dev/dri/renderD128"
        elif os.path.exists("/dev/dri"):
            nodes = [os.path.join("/dev/dri", f) for f in os.listdir("/dev/dri") if f.startswith("renderD")]
            if nodes:
                info["render_node"] = nodes[0]

        # Query glxinfo for OpenGL / Mesa details
        try:
            res = subprocess.run(["glxinfo", "-B"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=3)
            for line in res.stdout.splitlines():
                line = line.strip()
                if line.startswith("Vendor:"):
                    info["vendor"] = line.split(":", 1)[1].strip()
                elif line.startswith("Device:"):
                    info["renderer"] = line.split(":", 1)[1].strip()
                elif line.startswith("Version:") and "Mesa" in line:
                    info["mesa_version"] = line.split(":", 1)[1].strip()
                elif "Max GLES[23] profile version:" in line:
                    info["opengl_es"] = "GLES " + line.split(":", 1)[1].strip()
                elif line.startswith("Accelerated:"):
                    info["hardware_accel"] = "yes" in line.lower()
        except Exception as e:
            logger.debug(f"glxinfo detection error: {e}")

        # Query vulkaninfo for Vulkan support
        try:
            res = subprocess.run(["vulkaninfo", "--summary"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=3)
            if res.returncode == 0:
                info["vulkan_supported"] = True
                for line in res.stdout.splitlines():
                    if "Vulkan Instance Version:" in line:
                        info["vulkan_version"] = line.split(":", 1)[1].strip()
                        break
        except Exception as e:
            logger.debug(f"vulkaninfo detection error: {e}")

        return info

    def get_supported_backends(self) -> List[Dict[str, str]]:
        """Return real available graphics backends."""
        backends = [
            {
                "id": "auto",
                "name": "Automático (Recomendado)",
                "description": "Permite a Waydroid seleccionar la aceleración óptima del sistema host.",
                "available": True
            },
            {
                "id": "gles",
                "name": f"OpenGL ES ({self._gpu_info.get('opengl_es', '3.2')})",
                "description": "Renderizado nativo acelerado por hardware a través del driver Mesa del host.",
                "available": True
            },
            {
                "id": "vulkan",
                "name": f"Vulkan ({self._gpu_info.get('vulkan_version', '1.3+')})",
                "description": "Backend experimental Vulkan para juegos compatibles.",
                "available": self._gpu_info.get("vulkan_supported", False)
            }
        ]
        return backends
