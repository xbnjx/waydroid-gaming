"""
Gaming Window Manager
Controls window presentation, initial maximization, F11 fullscreen toggle, and mouse grab management.
"""

import logging
from typing import Optional, Callable

logger = logging.getLogger("WaydroidGaming.GamingWindowManager")


class GamingWindowManager:
    def __init__(self):
        self._is_fullscreen = False
        self._is_maximized = True
        self._mouse_captured = False
        self._on_fullscreen_changed: Optional[Callable[[bool], None]] = None
        self._on_mouse_capture_changed: Optional[Callable[[bool], None]] = None

    @property
    def is_fullscreen(self) -> bool:
        return self._is_fullscreen

    @property
    def is_maximized(self) -> bool:
        return self._is_maximized

    @property
    def mouse_captured(self) -> bool:
        return self._mouse_captured

    def set_fullscreen_callback(self, cb: Callable[[bool], None]):
        self._on_fullscreen_changed = cb

    def set_mouse_capture_callback(self, cb: Callable[[bool], None]):
        self._on_mouse_capture_changed = cb

    def toggle_fullscreen(self) -> bool:
        """
        F11 handler:
        Switches between Maximized (desktop panel visible) and true exclusive Fullscreen.
        """
        self._is_fullscreen = not self._is_fullscreen
        self._is_maximized = not self._is_fullscreen
        logger.info(f"Fullscreen toggled: {self._is_fullscreen}")
        if self._on_fullscreen_changed:
            self._on_fullscreen_changed(self._is_fullscreen)
        return self._is_fullscreen

    def toggle_mouse_capture(self) -> bool:
        """
        Captures or releases the host mouse cursor (for shooter mode or free cursor).
        """
        self._mouse_captured = not self._mouse_captured
        logger.info(f"Mouse capture toggled: {self._mouse_captured}")
        if self._on_mouse_capture_changed:
            self._on_mouse_capture_changed(self._mouse_captured)
        return self._mouse_captured

    def release_mouse(self):
        """Immediately release cursor back to Linux desktop."""
        if self._mouse_captured:
            self._mouse_captured = False
            if self._on_mouse_capture_changed:
                self._on_mouse_capture_changed(False)
