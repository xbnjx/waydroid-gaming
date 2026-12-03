"""
Library Data Models
"""

import time
from typing import Dict, Any, Optional


class GameItem:
    def __init__(
        self,
        package_name: str,
        display_name: str,
        icon_path: str = "",
        is_favorite: bool = False,
        custom_width: int = 0,
        custom_height: int = 0,
        custom_dpi: int = 0,
        keymapper_profile: str = "default",
        installed_at: Optional[float] = None
    ):
        self.package_name = package_name
        self.display_name = display_name or package_name
        self.icon_path = icon_path
        self.is_favorite = is_favorite
        self.custom_width = custom_width
        self.custom_height = custom_height
        self.custom_dpi = custom_dpi
        self.keymapper_profile = keymapper_profile
        self.installed_at = installed_at or time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "package_name": self.package_name,
            "display_name": self.display_name,
            "icon_path": self.icon_path,
            "is_favorite": self.is_favorite,
            "custom_width": self.custom_width,
            "custom_height": self.custom_height,
            "custom_dpi": self.custom_dpi,
            "keymapper_profile": self.keymapper_profile,
            "installed_at": self.installed_at
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GameItem":
        return cls(
            package_name=data.get("package_name", ""),
            display_name=data.get("display_name", ""),
            icon_path=data.get("icon_path", ""),
            is_favorite=data.get("is_favorite", False),
            custom_width=data.get("custom_width", 0),
            custom_height=data.get("custom_height", 0),
            custom_dpi=data.get("custom_dpi", 0),
            keymapper_profile=data.get("keymapper_profile", "default"),
            installed_at=data.get("installed_at")
        )
