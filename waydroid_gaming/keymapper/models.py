"""
Keymapper Data Models & Profiles
Defines touch, WASD, aim shooter, and gamepad mappings for gaming profiles.
"""

from typing import Dict, List, Any, Optional


class TouchAction:
    def __init__(self, key: str, x_percent: float, y_percent: float, label: str = ""):
        self.key = key.upper()
        self.x_percent = max(0.0, min(1.0, x_percent))
        self.y_percent = max(0.0, min(1.0, y_percent))
        self.label = label or self.key

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": "tap",
            "key": self.key,
            "x_percent": self.x_percent,
            "y_percent": self.y_percent,
            "label": self.label
        }


class WASDAction:
    def __init__(self, center_x_percent: float, center_y_percent: float, radius_percent: float = 0.12):
        self.center_x_percent = center_x_percent
        self.center_y_percent = center_y_percent
        self.radius_percent = radius_percent

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": "wasd",
            "center_x_percent": self.center_x_percent,
            "center_y_percent": self.center_y_percent,
            "radius_percent": self.radius_percent
        }


class AimShooterAction:
    def __init__(
        self,
        toggle_key: str = "F1",
        sensitivity_x: float = 1.0,
        sensitivity_y: float = 1.0,
        sensitivity_x_percent: float = 50.0,
        sensitivity_y_percent: float = 50.0,
        fire_button: str = "MOUSE_LEFT",
        ads_button: str = "MOUSE_RIGHT",
        fire_enabled: bool = True,
        ads_enabled: bool = True,
        center_x_percent: float = 0.65,
        center_y_percent: float = 0.50,
        box_width_percent: float = 0.18,
        box_height_percent: float = 0.22,
        fire_x_percent: float = 0.84,
        fire_y_percent: float = 0.78,
        ads_x_percent: float = 0.88,
        ads_y_percent: float = 0.55,
    ):
        self.toggle_key = toggle_key.upper()
        self.sensitivity_x = sensitivity_x
        self.sensitivity_y = sensitivity_y
        self.sensitivity_x_percent = round(max(0.0, min(100.0, float(sensitivity_x_percent))), 1)
        self.sensitivity_y_percent = round(max(0.0, min(100.0, float(sensitivity_y_percent))), 1)
        self.fire_button = fire_button
        self.ads_button = ads_button
        self.fire_enabled = bool(fire_enabled)
        self.ads_enabled = bool(ads_enabled)
        self.center_x_percent = max(0.03, min(0.97, center_x_percent))
        self.center_y_percent = max(0.03, min(0.97, center_y_percent))
        self.box_width_percent = max(0.06, min(1.0, float(box_width_percent)))
        self.box_height_percent = max(0.06, min(1.0, float(box_height_percent)))
        self.fire_x_percent = max(0.05, min(0.95, fire_x_percent))
        self.fire_y_percent = max(0.05, min(0.95, fire_y_percent))
        self.ads_x_percent = max(0.05, min(0.95, ads_x_percent))
        self.ads_y_percent = max(0.05, min(0.95, ads_y_percent))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": "aim_shooter",
            "toggle_key": self.toggle_key,
            "sensitivity_x": self.sensitivity_x,
            "sensitivity_y": self.sensitivity_y,
            "sensitivity_x_percent": self.sensitivity_x_percent,
            "sensitivity_y_percent": self.sensitivity_y_percent,
            "fire_button": self.fire_button,
            "ads_button": self.ads_button,
            "fire_enabled": self.fire_enabled,
            "ads_enabled": self.ads_enabled,
            "center_x_percent": self.center_x_percent,
            "center_y_percent": self.center_y_percent,
            "box_width_percent": self.box_width_percent,
            "box_height_percent": self.box_height_percent,
            "fire_x_percent": self.fire_x_percent,
            "fire_y_percent": self.fire_y_percent,
            "ads_x_percent": self.ads_x_percent,
            "ads_y_percent": self.ads_y_percent,
        }


class KeymapperProfile:
    def __init__(self, name: str = "default", package_name: str = ""):
        self.name = name
        self.package_name = package_name
        self.taps: List[TouchAction] = []
        self.wasd: Optional[WASDAction] = None
        self.aim_shooter: Optional[AimShooterAction] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "package_name": self.package_name,
            "taps": [t.to_dict() for t in self.taps],
            "wasd": self.wasd.to_dict() if self.wasd else None,
            "aim_shooter": self.aim_shooter.to_dict() if self.aim_shooter else None
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KeymapperProfile":
        p = cls(name=data.get("name", "default"), package_name=data.get("package_name", ""))
        for t in data.get("taps", []):
            p.taps.append(TouchAction(
                key=t.get("key", ""),
                x_percent=t.get("x_percent", 0.5),
                y_percent=t.get("y_percent", 0.5),
                label=t.get("label", "")
            ))
        if data.get("wasd"):
            w = data["wasd"]
            p.wasd = WASDAction(w.get("center_x_percent", 0.2), w.get("center_y_percent", 0.7), w.get("radius_percent", 0.12))
        if data.get("aim_shooter"):
            s = data["aim_shooter"]
            p.aim_shooter = AimShooterAction(
                toggle_key=s.get("toggle_key", "F1"),
                sensitivity_x=s.get("sensitivity_x", 1.0),
                sensitivity_y=s.get("sensitivity_y", 1.0),
                sensitivity_x_percent=s.get("sensitivity_x_percent", 50.0),
                sensitivity_y_percent=s.get("sensitivity_y_percent", 50.0),
                fire_button=s.get("fire_button", "MOUSE_LEFT"),
                ads_button=s.get("ads_button", "MOUSE_RIGHT"),
                fire_enabled=s.get("fire_enabled", True),
                ads_enabled=s.get("ads_enabled", True),
                center_x_percent=s.get("center_x_percent", 0.65),
                center_y_percent=s.get("center_y_percent", 0.50),
                box_width_percent=s.get("box_width_percent", 0.18),
                box_height_percent=s.get("box_height_percent", 0.22),
                fire_x_percent=s.get("fire_x_percent", 0.84),
                fire_y_percent=s.get("fire_y_percent", 0.78),
                ads_x_percent=s.get("ads_x_percent", 0.88),
                ads_y_percent=s.get("ads_y_percent", 0.55),
            )
        return p
