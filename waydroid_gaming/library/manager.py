"""
Game Library Manager
Handles game collection persistence, ADB/Waydroid synchronization, and app launching.
"""

import os
import json
import logging
from typing import Dict, List, Optional, Callable
from waydroid_gaming.library.models import GameItem
from waydroid_gaming.backend.waydroid_service import WaydroidService
from waydroid_gaming.backend.adb_service import AdbService

logger = logging.getLogger("WaydroidGaming.LibraryManager")


class LibraryManager:
    def __init__(
        self,
        waydroid_service: Optional[WaydroidService] = None,
        adb_service: Optional[AdbService] = None,
        config_path: Optional[str] = None
    ):
        self._config_path = config_path or os.path.expanduser("~/.config/waydroid-gaming/library.json")
        os.makedirs(os.path.dirname(self._config_path), exist_ok=True)
        self._waydroid = waydroid_service or WaydroidService()
        self._adb = adb_service or AdbService()
        self._games: Dict[str, GameItem] = {}
        self._listeners: List[Callable[[], None]] = []
        self.load()

    def add_listener(self, listener: Callable[[], None]):
        self._listeners.append(listener)

    def _notify(self):
        for l in self._listeners:
            try:
                l()
            except Exception as e:
                logger.error(f"Error in library listener: {e}")

    def load(self):
        """Load library from JSON storage."""
        if os.path.exists(self._config_path) and os.path.getsize(self._config_path) > 0:
            try:
                with open(self._config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for item_data in data.get("games", []):
                        item = GameItem.from_dict(item_data)
                        self._games[item.package_name] = item
            except Exception as e:
                logger.error(f"Failed to read library JSON: {e}")

    def save(self):
        """Persist library to JSON file."""
        try:
            data = {
                "version": 1,
                "games": [g.to_dict() for g in self._games.values()]
            }
            with open(self._config_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Failed to save library JSON: {e}")

    def get_all(self) -> List[GameItem]:
        """Return all games ordered with favorites first, then by name."""
        return sorted(self._games.values(), key=lambda g: (not g.is_favorite, g.display_name.lower()))

    def get_game(self, package_name: str) -> Optional[GameItem]:
        return self._games.get(package_name)

    def add_or_update_game(self, game: GameItem):
        self._games[game.package_name] = game
        self.save()
        self._notify()

    def remove_game(self, package_name: str):
        if package_name in self._games:
            del self._games[package_name]
            self.save()
            self._notify()

    def toggle_favorite(self, package_name: str) -> bool:
        if package_name in self._games:
            self._games[package_name].is_favorite = not self._games[package_name].is_favorite
            self.save()
            self._notify()
            return self._games[package_name].is_favorite
        return False

    def sync_with_android(self):
        """Sync with installed Android apps via ADB and Waydroid."""
        # Query waydroid apps
        waydroid_apps = self._waydroid.list_apps()
        for app in waydroid_apps:
            pkg = app.get("packageName", "")
            name = app.get("name", pkg)
            if pkg and pkg not in self._games:
                self._games[pkg] = GameItem(package_name=pkg, display_name=name)

        # Query ADB third party packages
        if self._adb.is_available and self._adb.is_connected():
            adb_pkgs = self._adb.get_installed_packages(third_party_only=True)
            for pkg in adb_pkgs:
                if pkg not in self._games:
                    display = pkg.split(".")[-1].capitalize()
                    self._games[pkg] = GameItem(package_name=pkg, display_name=display)

        self.save()
        self._notify()

    def launch_game(self, package_name: str) -> bool:
        """Launch specified game using Waydroid or ADB."""
        logger.info(f"Launching game: {package_name}")
        # Try Waydroid app launch
        if self._waydroid.launch_app(package_name):
            return True
        # Fallback to ADB monkey launch
        if self._adb.is_available and self._adb.is_connected():
            return self._adb.launch_package(package_name)
        return False
