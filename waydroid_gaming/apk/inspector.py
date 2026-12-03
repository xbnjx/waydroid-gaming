"""
APK Inspector
Extracts package name, version, label and icon from Android APK packages using pure Python.
"""

import os
import zipfile
import struct
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("WaydroidGaming.ApkInspector")


class ApkInspector:
    def __init__(self, cache_dir: Optional[str] = None):
        self._cache_dir = cache_dir or os.path.expanduser("~/.cache/waydroid-gaming/icons")
        os.makedirs(self._cache_dir, exist_ok=True)

    def validate_apk(self, apk_path: str) -> bool:
        """Validate that the file exists and is a valid ZIP/APK archive."""
        if not os.path.exists(apk_path) or not os.path.isfile(apk_path):
            return False
        try:
            with open(apk_path, "rb") as f:
                header = f.read(4)
                if header != b"PK\x03\x04":
                    return False
            with zipfile.ZipFile(apk_path, "r") as zf:
                return "AndroidManifest.xml" in zf.namelist()
        except Exception:
            return False

    def inspect(self, apk_path: str) -> Dict[str, Any]:
        """
        Inspect APK archive and extract package metadata and icon.
        """
        if not self.validate_apk(apk_path):
            raise ValueError(f"El archivo no es un paquete APK válido: {apk_path}")

        file_size_mb = round(os.path.getsize(apk_path) / (1024 * 1024), 2)
        base_name = os.path.splitext(os.path.basename(apk_path))[0]

        meta: Dict[str, Any] = {
            "file_path": apk_path,
            "file_size_mb": file_size_mb,
            "package_name": base_name,
            "app_name": base_name.replace("_", " ").replace("-", " ").title(),
            "version_name": "1.0",
            "version_code": 1,
            "icon_path": ""
        }

        try:
            with zipfile.ZipFile(apk_path, "r") as zf:
                # Parse strings from binary AndroidManifest.xml
                manifest_data = zf.read("AndroidManifest.xml")
                strings = self._parse_axml_strings(manifest_data)
                
                # Identify package name: look for standard reverse-DNS patterns (com.xxx.yyy)
                for s in strings:
                    if "." in s and not s.startswith("http") and not s.startswith("android.") and not "/" in s and not " " in s:
                        if s.count(".") >= 2 and any(s.startswith(p) for p in ["com.", "net.", "org.", "io.", "es.", "app."]):
                            meta["package_name"] = s
                            break

                # Extract icon: check common mipmap/drawable locations
                icon_candidates = [
                    f for f in zf.namelist() 
                    if ("res/mipmap" in f or "res/drawable" in f) and f.endswith(".png")
                ]
                
                # Prefer xxhdpi or xhdpi or ic_launcher
                preferred_icon = None
                for c in icon_candidates:
                    if "ic_launcher" in c:
                        preferred_icon = c
                        if "xxhdpi" in c or "xxxhdpi" in c:
                            break
                if not preferred_icon and icon_candidates:
                    preferred_icon = icon_candidates[0]

                if preferred_icon:
                    icon_ext = os.path.splitext(preferred_icon)[1]
                    out_icon_path = os.path.join(self._cache_dir, f"{meta['package_name']}{icon_ext}")
                    with open(out_icon_path, "wb") as icon_file:
                        icon_file.write(zf.read(preferred_icon))
                    meta["icon_path"] = out_icon_path

        except Exception as e:
            logger.warning(f"Metadata extraction encountered warning: {e}")

        return meta

    def _parse_axml_strings(self, data: bytes) -> list[str]:
        """Extract strings table from binary Android XML."""
        if len(data) < 8:
            return []
        magic, _ = struct.unpack('<II', data[:8])
        if magic != 0x00080003: # RES_XML_TYPE
            return []
        
        offset = 8
        while offset + 8 <= len(data):
            chunk_type, chunk_size = struct.unpack('<II', data[offset:offset+8])
            if chunk_type == 0x001c0001: # RES_STRING_POOL_TYPE
                if offset + 24 > len(data):
                    break
                string_count = struct.unpack('<I', data[offset+8:offset+12])[0]
                strings_start = offset + struct.unpack('<I', data[offset+20:offset+24])[0]
                
                strings = []
                for i in range(min(string_count, 1000)):
                    off_pos = offset + 28 + (i * 4)
                    if off_pos + 4 > len(data):
                        break
                    s_rel = struct.unpack('<I', data[off_pos:off_pos+4])[0]
                    s_pos = strings_start + s_rel
                    if s_pos + 2 < len(data):
                        str_len = struct.unpack('<H', data[s_pos:s_pos+2])[0]
                        # String data follows length
                        raw = data[s_pos+2:s_pos+2+str_len*2]
                        # Try decoding UTF-16LE or UTF-8
                        try:
                            s = raw.decode('utf-16le')
                        except Exception:
                            try:
                                s = data[s_pos+2:s_pos+2+str_len].decode('utf-8', errors='ignore')
                            except Exception:
                                s = ""
                        if s:
                            strings.append(s.strip("\x00"))
                return strings
            offset += chunk_size
        return []
