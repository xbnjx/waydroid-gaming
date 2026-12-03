"""
Keymapper Engine Contract
Abstract interface establishing the protocol for synthetic event injection,
allowing Phase 3 C++/Rust/uinput modules to plug in without rewriting the UI or core.
"""

from abc import ABC, abstractmethod
from typing import Optional
from waydroid_gaming.keymapper.models import KeymapperProfile


class IKeymapperEngine(ABC):
    @abstractmethod
    def load_profile(self, profile: KeymapperProfile) -> bool:
        """Load and activate keymapper configuration."""
        pass

    @abstractmethod
    def start_listening(self) -> bool:
        """Start capturing keyboard and mouse input."""
        pass

    @abstractmethod
    def stop_listening(self) -> bool:
        """Release input capture."""
        pass

    @abstractmethod
    def set_shooter_mode(self, enabled: bool) -> bool:
        """Toggle mouse lock and relative movement injection for FPS/TPS."""
        pass

    @abstractmethod
    def is_active(self) -> bool:
        """Check if engine is currently injecting events."""
        pass


class NullKeymapperEngine(IKeymapperEngine):
    """Fallback engine for Phase 1 / early testing."""
    def __init__(self):
        self._active = False
        self._shooter_mode = False
        self._profile: Optional[KeymapperProfile] = None

    def load_profile(self, profile: KeymapperProfile) -> bool:
        self._profile = profile
        return True

    def start_listening(self) -> bool:
        self._active = True
        return True

    def stop_listening(self) -> bool:
        self._active = False
        self._shooter_mode = False
        return True

    def set_shooter_mode(self, enabled: bool) -> bool:
        self._shooter_mode = enabled
        return True

    def is_active(self) -> bool:
        return self._active
