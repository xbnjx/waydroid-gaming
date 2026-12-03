"""
Scrcpy-backed Keymapper Engine aligned with waydroid_helper's proven protocol.
Streams touch events directly to Android via scrcpy-server over an ADB reverse tunnel.
"""

import glob
import json
import logging
import os
import re
import secrets
import socket
import struct
import subprocess
import threading
import time
from typing import Callable, Dict, List, Optional, Set, Tuple

from waydroid_gaming.backend.adb_service import AdbService
from waydroid_gaming.keymapper.engine_contract import IKeymapperEngine
from waydroid_gaming.keymapper.models import (
    AimShooterAction,
    KeymapperProfile,
    TouchAction,
    WASDAction,
)

logger = logging.getLogger("WaydroidGaming.ScrcpyKeymapper")

SCRCPY_SERVER_PATH_ON_DEVICE = "/data/local/tmp/scrcpy-server.jar"
SCRCPY_VERSION = "3.3.1"
CONTROL_MSG_INJECT_TOUCH_EVENT = 2

AMOTION_EVENT_ACTION_DOWN = 0
AMOTION_EVENT_ACTION_UP = 1
AMOTION_EVENT_ACTION_MOVE = 2

AMOTION_EVENT_BUTTON_PRIMARY = 1
POINTER_ID_MOUSE = (1 << 64) - 1  # Waydroid/scrcpy mouse pointer ID

KEYMAPS_ROOT = os.path.expanduser("~/.config/waydroid-gaming/keymaps")
KB_MOUSE_DIR = os.path.join(KEYMAPS_ROOT, "kb_mouse")


def _default_scrcpy_server_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "third_party", "scrcpy-server")


def _sanitize_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", name.strip())
    return cleaned.strip("_") or "default"


class PointerIdManager:
    """Allocates scrcpy touch pointer IDs in 1..10 (matching waydroid_helper)."""

    def __init__(self) -> None:
        self._available_ids: Set[int] = set(range(1, 11))
        self._allocated: Dict[str, int] = {}

    def allocate(self, tag: str, exclude_id: Optional[int] = None) -> Optional[int]:
        if tag in self._allocated:
            return self._allocated[tag]
        candidates = [pid for pid in self._available_ids if pid != exclude_id]
        if not candidates:
            candidates = list(self._available_ids)
        if not candidates:
            return None
        pid = min(candidates)
        self._available_ids.remove(pid)
        self._allocated[tag] = pid
        return pid

    def get(self, tag: str) -> Optional[int]:
        return self._allocated.get(tag)

    def release(self, tag: str) -> Optional[int]:
        pid = self._allocated.pop(tag, None)
        if pid is not None:
            self._available_ids.add(pid)
        return pid

    def clear(self) -> None:
        self._available_ids = set(range(1, 11))
        self._allocated.clear()


class ScrcpyKeymapperEngine(IKeymapperEngine):
    """Native keymapper engine using scrcpy-server control protocol."""

    def __init__(
        self,
        adb_service: Optional[AdbService] = None,
        host: str = "127.0.0.1",
        port: int = 10721,
    ):
        self._adb = adb_service or AdbService()
        self._host = host
        self._port = port

        os.makedirs(KB_MOUSE_DIR, exist_ok=True)

        self._active = False
        self._shooter_mode = False
        self._device_width = 1280
        self._device_height = 720

        self._server_sock: Optional[socket.socket] = None
        self._client_conn: Optional[socket.socket] = None
        self._accept_thread: Optional[threading.Thread] = None
        self._scrcpy_proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()

        self._pointer_mgr = PointerIdManager()
        self._pressed_taps: Dict[str, Tuple[int, int, int]] = {}
        self._pressed_wasd: Set[str] = set()
        self._wasd_active = False

        self._aim_active = False
        self._aim_x = 0.0
        self._aim_y = 0.0
        self._aim_lock = threading.Lock()
        self._pending_dx = 0.0
        self._pending_dy = 0.0
        self._last_aim_input_ts = 0.0
        self._last_aim_move_send_ts = 0.0
        self._aim_flush_evt = threading.Event()
        self._aim_last_pid: Optional[int] = None
        self._aim_last_sent_x: int = -1
        self._aim_last_sent_y: int = -1
        self._aim_pump_stop = threading.Event()
        self._aim_pump_thread: Optional[threading.Thread] = None
        self._fire_active = False
        self._ads_active = False
        self._evdev_active = False
        self._evdev_stop = threading.Event()
        self._evdev_thread: Optional[threading.Thread] = None
        self._x11_active = False
        self._x11_stop = threading.Event()
        self._x11_thread: Optional[threading.Thread] = None
        self._aim_anchor_x: Optional[int] = None
        self._aim_anchor_y: Optional[int] = None
        self._aim_box_half_w_px: int = 24
        self._aim_box_half_h_px: int = 24

        self._active_profile_name = "default"
        self._profile = self._load_kb_mouse_profile("default")
        self._on_connection_changed: Optional[Callable[[bool], None]] = None
        self._on_toggle_shooter: Optional[Callable[[], None]] = None

    def set_connection_callback(self, cb: Optional[Callable[[bool], None]]) -> None:
        self._on_connection_changed = cb

    def set_toggle_shooter_callback(self, cb: Optional[Callable[[], None]]) -> None:
        self._on_toggle_shooter = cb

    def is_connected(self) -> bool:
        return self._client_conn is not None

    @property
    def profile(self) -> KeymapperProfile:
        return self._profile

    @property
    def active_profile_name(self) -> str:
        return self._active_profile_name

    @property
    def shooter_mode_active(self) -> bool:
        return self._shooter_mode

    @property
    def evdev_mouse_active(self) -> bool:
        return self._evdev_active

    @property
    def raw_mouse_active(self) -> bool:
        return self._evdev_active or self._x11_active

    def set_aim_screen_anchor(
        self,
        global_x: int,
        global_y: int,
        box_half_w: int = 24,
        box_half_h: int = 24,
    ) -> None:
        self._aim_anchor_x = int(global_x)
        self._aim_anchor_y = int(global_y)
        self._aim_box_half_w_px = max(10, int(box_half_w))
        self._aim_box_half_h_px = max(10, int(box_half_h))

    def _profile_path(self, name: str) -> str:
        return os.path.join(KB_MOUSE_DIR, f"{_sanitize_name(name)}.json")

    def _create_default_profile(self, name: str) -> KeymapperProfile:
        profile = KeymapperProfile(name=name)
        profile.wasd = WASDAction(center_x_percent=0.18, center_y_percent=0.72, radius_percent=0.11)
        profile.aim_shooter = AimShooterAction(
            toggle_key="F1",
            sensitivity_x_percent=50.0,
            sensitivity_y_percent=50.0,
            center_x_percent=0.65,
            center_y_percent=0.50,
            box_width_percent=0.18,
            box_height_percent=0.22,
            fire_x_percent=0.84,
            fire_y_percent=0.78,
            ads_x_percent=0.88,
            ads_y_percent=0.55,
        )
        profile.taps = [
            TouchAction("SPACE", 0.90, 0.80, "SPACE"),
            TouchAction("E", 0.78, 0.62, "E"),
            TouchAction("R", 0.72, 0.84, "R"),
        ]
        return profile

    def _load_profile_from_path(self, path: str, fallback_name: str) -> KeymapperProfile:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return KeymapperProfile.from_dict(data)
            except Exception as e:
                logger.warning(f"Failed to load profile {path}: {e}")
        profile = self._create_default_profile(fallback_name)
        self._save_profile_to_path(profile, path)
        return profile

    def _save_profile_to_path(self, profile: KeymapperProfile, path: str) -> None:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(profile.to_dict(), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save keymapper profile {path}: {e}")

    def _load_kb_mouse_profile(self, name: str) -> KeymapperProfile:
        return self._load_profile_from_path(self._profile_path(name), name)

    def save_profile(self, profile: Optional[KeymapperProfile] = None) -> None:
        target = profile or self._profile
        path = self._profile_path(self._active_profile_name)
        self._save_profile_to_path(target, path)

    def load_profile(self, profile: KeymapperProfile) -> bool:
        self._profile = profile
        self.save_profile(profile)
        return True

    def list_profiles(self) -> List[str]:
        files = sorted(glob.glob(os.path.join(KB_MOUSE_DIR, "*.json")))
        names = [os.path.splitext(os.path.basename(p))[0] for p in files]
        if not names:
            names.append("default")
        return names

    def select_profile(self, name: str) -> bool:
        clean = _sanitize_name(name)
        self._active_profile_name = clean
        self._profile = self._load_kb_mouse_profile(clean)
        return True

    def create_profile(self, name: str) -> bool:
        clean = _sanitize_name(name)
        self._active_profile_name = clean
        self._profile = self._create_default_profile(clean)
        self.save_profile(self._profile)
        return True

    def delete_profile(self, name: str) -> bool:
        clean = _sanitize_name(name)
        profiles = self.list_profiles()
        if len(profiles) <= 1 or clean not in profiles:
            return False
        path = self._profile_path(clean)
        if os.path.exists(path):
            os.remove(path)
        if self._active_profile_name == clean:
            remaining = [p for p in self.list_profiles() if p != clean]
            self.select_profile(remaining[0] if remaining else "default")
        return True

    def rename_profile(self, old_name: str, new_name: str) -> Tuple[bool, str]:
        if not new_name or not new_name.strip():
            return False, ""
        old_clean = _sanitize_name(old_name)
        new_clean = _sanitize_name(new_name)
        if new_clean == old_clean:
            return True, new_clean
        new_path = self._profile_path(new_clean)
        if os.path.exists(new_path):
            return False, ""
        old_path = self._profile_path(old_clean)
        if old_clean == self._active_profile_name:
            profile = self._profile
        else:
            profile = self._load_profile_from_path(old_path, old_clean)
        profile.name = new_clean
        self._save_profile_to_path(profile, new_path)
        if os.path.exists(old_path) and old_path != new_path:
            os.remove(old_path)
        if self._active_profile_name == old_clean:
            self._active_profile_name = new_clean
            self._profile = profile
        return True, new_clean

    def set_device_resolution(self, width: int, height: int) -> None:
        if width > 0 and height > 0:
            self._device_width = int(width)
            self._device_height = int(height)

    def is_active(self) -> bool:
        return self._active

    def is_key_mapped(self, key_name: str) -> bool:
        key = key_name.strip().upper()
        if not key:
            return False
        if self._profile.wasd and key in ("W", "A", "S", "D"):
            return True
        if self._profile.aim_shooter and key == self._profile.aim_shooter.toggle_key.upper():
            return True
        return any(t.key.upper() == key for t in self._profile.taps)

    def set_shooter_mode(self, enabled: bool) -> bool:
        self._shooter_mode = enabled
        if enabled:
            self._start_evdev_mouse()
            if not self._evdev_active:
                self._start_x11_mouse()
        else:
            self._stop_evdev_mouse()
            self._stop_x11_mouse()
            self.release_all_touches()
        return True

    def _start_evdev_mouse(self) -> None:
        self._stop_evdev_mouse()
        try:
            import evdev
            import selectors

            mice = []
            for path in evdev.list_devices():
                try:
                    dev = evdev.InputDevice(path)
                    caps = dev.capabilities()
                    if evdev.ecodes.EV_REL in caps:
                        rel_codes = caps[evdev.ecodes.EV_REL]
                        if evdev.ecodes.REL_X in rel_codes and evdev.ecodes.REL_Y in rel_codes:
                            mice.append(dev)
                        else:
                            dev.close()
                    else:
                        dev.close()
                except Exception:
                    pass

            if not mice:
                self._evdev_active = False
                return

            self._evdev_stop.clear()
            self._evdev_active = True

            def _loop():
                sel = selectors.DefaultSelector()
                for m in mice:
                    sel.register(m, selectors.EVENT_READ)
                dx_acc = 0.0
                dy_acc = 0.0
                try:
                    while not self._evdev_stop.is_set() and self._active and self._shooter_mode:
                        events = sel.select(timeout=0.02)
                        for key, _ in events:
                            dev = key.fileobj
                            for ev in dev.read():
                                if ev.type == evdev.ecodes.EV_REL:
                                    if ev.code == evdev.ecodes.REL_X:
                                        dx_acc += ev.value
                                    elif ev.code == evdev.ecodes.REL_Y:
                                        dy_acc += ev.value
                                elif ev.type == evdev.ecodes.EV_SYN and (dx_acc != 0 or dy_acc != 0):
                                    self.handle_mouse_delta(dx_acc, dy_acc)
                                    dx_acc = 0.0
                                    dy_acc = 0.0
                except Exception as e:
                    logger.debug(f"evdev mouse loop stopped: {e}")
                finally:
                    sel.close()
                    for m in mice:
                        try:
                            m.close()
                        except Exception:
                            pass
                    self._evdev_active = False

            self._evdev_thread = threading.Thread(target=_loop, daemon=True)
            self._evdev_thread.start()
            logger.info(f"Raw evdev mouse capture started ({len(mice)} device(s))")
        except Exception as e:
            logger.debug(f"evdev mouse unavailable, using QML fallback: {e}")
            self._evdev_active = False

    def _stop_evdev_mouse(self) -> None:
        self._evdev_stop.set()
        self._evdev_active = False
        self._evdev_thread = None

    def _start_x11_mouse(self) -> None:
        self._stop_x11_mouse()
        if self._aim_anchor_x is None or self._aim_anchor_y is None:
            return
        try:
            import ctypes
            import select

            class XSetWindowAttributes(ctypes.Structure):
                _fields_ = [
                    ("background_pixmap", ctypes.c_ulong),
                    ("background_pixel", ctypes.c_ulong),
                    ("border_pixmap", ctypes.c_ulong),
                    ("border_pixel", ctypes.c_ulong),
                    ("bit_gravity", ctypes.c_int),
                    ("win_gravity", ctypes.c_int),
                    ("backing_store", ctypes.c_int),
                    ("backing_planes", ctypes.c_ulong),
                    ("backing_pixel", ctypes.c_ulong),
                    ("save_under", ctypes.c_int),
                    ("event_mask", ctypes.c_long),
                    ("do_not_propagate_mask", ctypes.c_long),
                    ("override_redirect", ctypes.c_int),
                    ("colormap", ctypes.c_ulong),
                    ("cursor", ctypes.c_ulong),
                ]

            class XColor(ctypes.Structure):
                _fields_ = [
                    ("pixel", ctypes.c_ulong),
                    ("red", ctypes.c_ushort),
                    ("green", ctypes.c_ushort),
                    ("blue", ctypes.c_ushort),
                    ("flags", ctypes.c_byte),
                    ("pad", ctypes.c_byte),
                ]

            class XButtonEvent(ctypes.Structure):
                _fields_ = [
                    ("type", ctypes.c_int),
                    ("serial", ctypes.c_ulong),
                    ("send_event", ctypes.c_int),
                    ("display", ctypes.c_void_p),
                    ("window", ctypes.c_ulong),
                    ("root", ctypes.c_ulong),
                    ("subwindow", ctypes.c_ulong),
                    ("time", ctypes.c_ulong),
                    ("x", ctypes.c_int),
                    ("y", ctypes.c_int),
                    ("x_root", ctypes.c_int),
                    ("y_root", ctypes.c_int),
                    ("state", ctypes.c_uint),
                    ("button", ctypes.c_uint),
                    ("same_screen", ctypes.c_int),
                ]

            class XMotionEvent(ctypes.Structure):
                _fields_ = [
                    ("type", ctypes.c_int),
                    ("serial", ctypes.c_ulong),
                    ("send_event", ctypes.c_int),
                    ("display", ctypes.c_void_p),
                    ("window", ctypes.c_ulong),
                    ("root", ctypes.c_ulong),
                    ("subwindow", ctypes.c_ulong),
                    ("time", ctypes.c_ulong),
                    ("x", ctypes.c_int),
                    ("y", ctypes.c_int),
                    ("x_root", ctypes.c_int),
                    ("y_root", ctypes.c_int),
                    ("state", ctypes.c_uint),
                    ("is_hint", ctypes.c_char),
                    ("same_screen", ctypes.c_int),
                ]

            class XEvent(ctypes.Union):
                _fields_ = [
                    ("type", ctypes.c_int),
                    ("xbutton", XButtonEvent),
                    ("xmotion", XMotionEvent),
                    ("pad", ctypes.c_long * 24),
                ]

            x11 = ctypes.CDLL("libX11.so.6")
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            x11.XDefaultRootWindow.restype = ctypes.c_ulong
            x11.XConnectionNumber.argtypes = [ctypes.c_void_p]
            x11.XConnectionNumber.restype = ctypes.c_int
            x11.XPending.argtypes = [ctypes.c_void_p]
            x11.XPending.restype = ctypes.c_int
            x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.POINTER(XEvent)]
            x11.XNextEvent.restype = ctypes.c_int
            x11.XQueryPointer.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_uint),
            ]
            x11.XQueryPointer.restype = ctypes.c_int
            x11.XWarpPointer.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.c_int,
                ctypes.c_int,
            ]
            x11.XCreateWindow.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.POINTER(XSetWindowAttributes),
            ]
            x11.XCreateWindow.restype = ctypes.c_ulong
            x11.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x11.XMoveResizeWindow.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.c_uint,
            ]
            x11.XDestroyWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x11.XGrabPointer.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.c_ulong,
            ]
            x11.XGrabPointer.restype = ctypes.c_int
            x11.XUngrabPointer.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x11.XCreateBitmapFromData.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_char_p,
                ctypes.c_uint,
                ctypes.c_uint,
            ]
            x11.XCreateBitmapFromData.restype = ctypes.c_ulong
            x11.XCreatePixmapCursor.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.POINTER(XColor),
                ctypes.POINTER(XColor),
                ctypes.c_uint,
                ctypes.c_uint,
            ]
            x11.XCreatePixmapCursor.restype = ctypes.c_ulong
            x11.XFreePixmap.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x11.XFreeCursor.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x11.XFlush.argtypes = [ctypes.c_void_p]
            x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]

            disp = x11.XOpenDisplay(None)
            if not disp:
                return

            root_win = x11.XDefaultRootWindow(disp)
            ax = self._aim_anchor_x or 0
            ay = self._aim_anchor_y or 0
            bhw = max(20, int(self._aim_box_half_w_px))
            bhh = max(20, int(self._aim_box_half_h_px))
            bx = max(0, ax - bhw)
            by = max(0, ay - bhh)
            bw = max(40, bhw * 2)
            bh = max(40, bhh * 2)

            blank_cursor = 0
            pm = x11.XCreateBitmapFromData(disp, root_win, b"\x00", 1, 1)
            if pm:
                col = XColor()
                blank_cursor = x11.XCreatePixmapCursor(disp, pm, pm, ctypes.byref(col), ctypes.byref(col), 0, 0)
                x11.XFreePixmap(disp, pm)

            attrs = XSetWindowAttributes()
            attrs.override_redirect = 1
            attrs.event_mask = 76
            attrs.cursor = blank_cursor
            valuemask = 512 | 2048 | (16384 if blank_cursor else 0)
            confine_win = x11.XCreateWindow(
                disp, root_win, bx, by, bw, bh, 0, 0, 2, None, valuemask, ctypes.byref(attrs)
            )
            pointer_grabbed = False
            if confine_win:
                x11.XMapWindow(disp, confine_win)
                x11.XSync(disp, 0)
                x11.XWarpPointer(disp, 0, root_win, 0, 0, 0, 0, ax, ay)
                x11.XSync(disp, 0)
                for _ in range(15):
                    grab_rc = x11.XGrabPointer(
                        disp, confine_win, 0, 76, 1, 1, confine_win, blank_cursor, 0
                    )
                    if grab_rc == 0:
                        pointer_grabbed = True
                        break
                    if grab_rc != 1 or self._x11_stop.is_set():
                        break
                    time.sleep(0.01)
                if not pointer_grabbed:
                    # Never leave an ungrabbed override-redirect window blocking input or exposing cursor
                    x11.XDestroyWindow(disp, confine_win)
                    confine_win = 0
                    x11.XSync(disp, 0)

            self._x11_stop.clear()
            self._x11_active = True

            def _loop():
                x11_fd = x11.XConnectionNumber(disp)
                ev = XEvent()
                root_ret = ctypes.c_ulong()
                child_ret = ctypes.c_ulong()
                rx = ctypes.c_int()
                ry = ctypes.c_int()
                wx = ctypes.c_int()
                wy = ctypes.c_int()
                mask = ctypes.c_uint()
                cur_ax = ax
                cur_ay = ay
                cur_bhw = bhw
                cur_bhh = bhh
                cur_bx = bx
                cur_by = by
                cur_bw = bw
                cur_bh = bh
                exit_shooter_requested = False
                try:
                    # Drain any initial warp/enter events before tracking deltas
                    while x11.XPending(disp) > 0:
                        x11.XNextEvent(disp, ctypes.byref(ev))

                    last_x = cur_ax
                    last_y = cur_ay
                    warp_pending = False
                    last_query = time.monotonic()

                    while not self._x11_stop.is_set() and self._active and self._shooter_mode:
                        if x11.XPending(disp) <= 0:
                            select.select([x11_fd], [], [], 0.004)

                        batch_dx = 0
                        batch_dy = 0
                        while x11.XPending(disp) > 0:
                            x11.XNextEvent(disp, ctypes.byref(ev))
                            if ev.type == 6:
                                mx = ev.xmotion.x_root
                                my = ev.xmotion.y_root
                                if warp_pending and mx == cur_ax and my == cur_ay:
                                    warp_pending = False
                                    last_x = cur_ax
                                    last_y = cur_ay
                                    continue
                                batch_dx += mx - last_x
                                batch_dy += my - last_y
                                last_x = mx
                                last_y = my
                            elif pointer_grabbed and ev.type in (4, 5):
                                pressed = ev.type == 4
                                btn = ev.xbutton.button
                                bname = {1: "MOUSE_LEFT", 2: "MOUSE_MIDDLE", 3: "MOUSE_RIGHT", 8: "MOUSE_4", 9: "MOUSE_5"}.get(btn, "")
                                aim = self._profile.aim_shooter
                                if aim is not None and bname and bname == aim.toggle_key.upper():
                                    if not pressed:
                                        exit_shooter_requested = True
                                        break
                                elif btn == 1:
                                    self.handle_mouse_button("MOUSE_LEFT", pressed)
                                elif btn == 3:
                                    self.handle_mouse_button("MOUSE_RIGHT", pressed)
                                elif btn in (2, 8, 9):
                                    self.handle_key_event(bname, pressed)

                        if exit_shooter_requested:
                            break

                        if batch_dx != 0 or batch_dy != 0:
                            self.handle_mouse_delta(float(batch_dx), float(batch_dy))

                        new_ax = self._aim_anchor_x if self._aim_anchor_x is not None else cur_ax
                        new_ay = self._aim_anchor_y if self._aim_anchor_y is not None else cur_ay
                        new_bhw = max(20, int(self._aim_box_half_w_px))
                        new_bhh = max(20, int(self._aim_box_half_h_px))
                        if (
                            confine_win
                            and (new_ax != cur_ax or new_ay != cur_ay or new_bhw != cur_bhw or new_bhh != cur_bhh)
                        ):
                            cur_ax = new_ax
                            cur_ay = new_ay
                            cur_bhw = new_bhw
                            cur_bhh = new_bhh
                            cur_bx = max(0, cur_ax - cur_bhw)
                            cur_by = max(0, cur_ay - cur_bhh)
                            cur_bw = max(40, cur_bhw * 2)
                            cur_bh = max(40, cur_bhh * 2)
                            x11.XMoveResizeWindow(disp, confine_win, cur_bx, cur_by, cur_bw, cur_bh)
                            warp_pending = True
                            x11.XWarpPointer(disp, 0, root_win, 0, 0, 0, 0, cur_ax, cur_ay)
                            x11.XFlush(disp)
                            last_x = cur_ax
                            last_y = cur_ay

                        lim_x = max(12, min(40, int(cur_bhw * 0.55)))
                        lim_y = max(12, min(40, int(cur_bhh * 0.55)))
                        if pointer_grabbed:
                            if not warp_pending and (abs(last_x - cur_ax) > lim_x or abs(last_y - cur_ay) > lim_y):
                                warp_pending = True
                                x11.XWarpPointer(disp, 0, root_win, 0, 0, 0, 0, cur_ax, cur_ay)
                                x11.XFlush(disp)
                        else:
                            now = time.monotonic()
                            if now - last_query >= 0.004:
                                last_query = now
                                ok = x11.XQueryPointer(
                                    disp,
                                    root_win,
                                    ctypes.byref(root_ret),
                                    ctypes.byref(child_ret),
                                    ctypes.byref(rx),
                                    ctypes.byref(ry),
                                    ctypes.byref(wx),
                                    ctypes.byref(wy),
                                    ctypes.byref(mask),
                                )
                                if ok:
                                    fdx = rx.value - last_x
                                    fdy = ry.value - last_y
                                    last_x = rx.value
                                    last_y = ry.value
                                    if fdx != 0 or fdy != 0:
                                        self.handle_mouse_delta(float(fdx), float(fdy))
                                    if abs(rx.value - cur_ax) > lim_x or abs(ry.value - cur_ay) > lim_y:
                                        x11.XWarpPointer(disp, 0, root_win, 0, 0, 0, 0, cur_ax, cur_ay)
                                        x11.XSync(disp, 0)
                                        last_x = cur_ax
                                        last_y = cur_ay
                except Exception as e:
                    logger.debug(f"X11 mouse loop stopped: {e}")
                finally:
                    try:
                        if pointer_grabbed:
                            x11.XUngrabPointer(disp, 0)
                        if confine_win:
                            x11.XDestroyWindow(disp, confine_win)
                        if blank_cursor:
                            x11.XFreeCursor(disp, blank_cursor)
                        fx = self._aim_anchor_x if self._aim_anchor_x is not None else cur_ax
                        fy = self._aim_anchor_y if self._aim_anchor_y is not None else cur_ay
                        x11.XWarpPointer(disp, 0, root_win, 0, 0, 0, 0, fx, fy)
                        x11.XSync(disp, 0)
                    except Exception:
                        pass
                    x11.XCloseDisplay(disp)
                    self._x11_active = False
                    if exit_shooter_requested and self._on_toggle_shooter is not None:
                        self._on_toggle_shooter()

            self._x11_thread = threading.Thread(target=_loop, daemon=True)
            self._x11_thread.start()
            if pointer_grabbed:
                logger.info("X11 MotionNotify + AIM-box confined grab mouse capture started")
            else:
                logger.info("Fallback X11 pointer capture started")
        except Exception as e:
            logger.debug(f"X11 mouse capture unavailable: {e}")
            self._x11_active = False

    def _stop_x11_mouse(self) -> None:
        self._x11_stop.set()
        if (
            self._x11_thread is not None
            and self._x11_thread is not threading.current_thread()
            and self._x11_thread.is_alive()
        ):
            self._x11_thread.join(timeout=0.5)
        self._x11_active = False
        self._x11_thread = None

    def _release_aim_touch(self) -> None:
        with self._aim_lock:
            self._pending_dx = 0.0
            self._pending_dy = 0.0
            self._last_aim_move_send_ts = 0.0
            self._aim_last_sent_x = -1
            self._aim_last_sent_y = -1
            if self._aim_active:
                self._aim_active = False
                pid = self._pointer_mgr.release("aim")
                if pid is not None:
                    self._aim_last_pid = pid
                    self._send_touch(
                        AMOTION_EVENT_ACTION_UP,
                        pid,
                        int(self._aim_x),
                        int(self._aim_y),
                        pressure=0.0,
                        action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                        buttons=0,
                    )

    def _release_mouse_buttons(self) -> None:
        aim = self._profile.aim_shooter
        if aim is None:
            self._fire_active = False
            self._ads_active = False
            self._pointer_mgr.release("fire")
            self._pointer_mgr.release("ads")
            return
        if self._fire_active:
            self._fire_active = False
            pid = self._pointer_mgr.release("fire")
            if pid is not None:
                fx = int(aim.fire_x_percent * self._device_width)
                fy = int(aim.fire_y_percent * self._device_height)
                self._send_touch(
                    AMOTION_EVENT_ACTION_UP,
                    pid,
                    fx,
                    fy,
                    pressure=0.0,
                    action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                    buttons=0,
                )
        if self._ads_active:
            self._ads_active = False
            pid = self._pointer_mgr.release("ads")
            if pid is not None:
                ax = int(aim.ads_x_percent * self._device_width)
                ay = int(aim.ads_y_percent * self._device_height)
                self._send_touch(
                    AMOTION_EVENT_ACTION_UP,
                    pid,
                    ax,
                    ay,
                    pressure=0.0,
                    action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                    buttons=0,
                )

    def release_all_touches(self) -> None:
        """Release every active virtual touch pointer cleanly."""
        self._release_aim_touch()
        self._release_mouse_buttons()

        for key, (pointer_id, x_px, y_px) in list(self._pressed_taps.items()):
            self._send_touch(
                AMOTION_EVENT_ACTION_UP,
                pointer_id,
                x_px,
                y_px,
                pressure=0.0,
                action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                buttons=0,
            )
            self._pointer_mgr.release(f"tap:{key}")
        self._pressed_taps.clear()

        if self._wasd_active and self._profile.wasd is not None:
            pid = self._pointer_mgr.release("wasd")
            if pid is not None:
                cx = int(self._profile.wasd.center_x_percent * self._device_width)
                cy = int(self._profile.wasd.center_y_percent * self._device_height)
                self._send_touch(
                    AMOTION_EVENT_ACTION_UP,
                    pid,
                    cx,
                    cy,
                    pressure=0.0,
                    action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                    buttons=0,
                )
        self._pressed_wasd.clear()
        self._wasd_active = False

    def start_listening(self) -> bool:
        if self._active:
            return True

        server_bin = _default_scrcpy_server_path()
        if not os.path.exists(server_bin):
            logger.error(f"scrcpy-server binary missing at {server_bin}")
            return False

        if not self._adb.is_available:
            logger.error("ADB binary not available for keymapper")
            return False

        try:
            self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server_sock.bind((self._host, 0))
            self._port = self._server_sock.getsockname()[1]
            self._server_sock.listen(1)
            self._server_sock.settimeout(1.0)
        except Exception as e:
            logger.error(f"Failed to start keymapper TCP server on {self._host}: {e}")
            self._cleanup_sockets()
            return False

        self._active = True
        self._pointer_mgr.clear()
        self._aim_pump_stop.clear()
        self._aim_pump_thread = threading.Thread(target=self._aim_pump_loop, daemon=True)
        self._aim_pump_thread.start()
        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._accept_thread.start()

        threading.Thread(target=self._setup_scrcpy_session, args=(server_bin,), daemon=True).start()
        return True

    def _accept_loop(self) -> None:
        while self._active and self._server_sock is not None:
            try:
                conn, addr = self._server_sock.accept()
                logger.info(f"scrcpy-server connected from {addr}")
                try:
                    conn.recv(64)
                except Exception:
                    pass
                with self._lock:
                    if self._client_conn is not None:
                        try:
                            self._client_conn.close()
                        except Exception:
                            pass
                    try:
                        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    except Exception:
                        pass
                    self._client_conn = conn
                if self._on_connection_changed:
                    try:
                        self._on_connection_changed(True)
                    except Exception:
                        pass
            except socket.timeout:
                continue
            except OSError:
                break

    def _setup_scrcpy_session(self, server_bin: str) -> None:
        adb_bin = self._adb._adb_bin
        for attempt in range(6):
            if not self._active or self._client_conn is not None:
                return
            serial = "192.168.240.112:5555"
            try:
                if not self._adb.is_connected():
                    self._adb.connect_ip("192.168.240.112", 5555)

                devices = self._adb.get_devices()
                connected = [d for d in devices if d.get("state") == "device"]
                if not connected:
                    time.sleep(2.5)
                    continue
                serial = connected[0]["serial"]

                # Query actual Android screen resolution (matching waydroid_helper adb_helper)
                res_disp = subprocess.run(
                    [adb_bin, "-s", serial, "shell", "dumpsys", "window", "displays"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=5,
                )
                match = re.search(r"cur=(\d+)x(\d+)", res_disp.stdout or "")
                if match:
                    self.set_device_resolution(int(match.group(1)), int(match.group(2)))
                    logger.info(f"Keymapper target resolution synced: {self._device_width}x{self._device_height}")

                # Disable soft keyboard popup when physical keyboard is active
                subprocess.run(
                    [adb_bin, "-s", serial, "shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "0"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )

                subprocess.run(
                    [adb_bin, "-s", serial, "push", server_bin, SCRCPY_SERVER_PATH_ON_DEVICE],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=15,
                )

                scid = f"{secrets.randbelow(0x7FFFFFFF):x}"
                socket_name = f"scrcpy_{scid}"
                subprocess.run(
                    [adb_bin, "-s", serial, "reverse", "--remove-all"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=5,
                )
                subprocess.run(
                    [adb_bin, "-s", serial, "reverse", f"localabstract:{socket_name}", f"tcp:{self._port}"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=5,
                )

                cmd = [
                    adb_bin,
                    "-s",
                    serial,
                    "shell",
                    f"CLASSPATH={SCRCPY_SERVER_PATH_ON_DEVICE}",
                    "app_process",
                    "/",
                    "com.genymobile.scrcpy.Server",
                    SCRCPY_VERSION,
                    f"scid={scid}",
                    "log_level=info",
                    "video=false",
                    "audio=false",
                    "control=true",
                ]
                self._scrcpy_proc = subprocess.Popen(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                logger.info(f"scrcpy-server started on {serial} (scid={scid}, port={self._port})")

                # Wait briefly for socket connection before deciding whether to retry
                for _ in range(12):
                    if not self._active or self._client_conn is not None:
                        return
                    time.sleep(0.25)
            except Exception as e:
                logger.warning(f"scrcpy-server setup attempt {attempt + 1} failed: {e}")
            time.sleep(2.0)

    def stop_listening(self) -> bool:
        self._aim_pump_stop.set()
        self.release_all_touches()
        self._shooter_mode = False
        self._active = False
        self._pointer_mgr.clear()

        if self._scrcpy_proc is not None:
            try:
                self._scrcpy_proc.terminate()
                self._scrcpy_proc.wait(timeout=2)
            except Exception:
                try:
                    self._scrcpy_proc.kill()
                except Exception:
                    pass
            self._scrcpy_proc = None

        if self._adb.is_available:
            try:
                subprocess.run(
                    [self._adb._adb_bin, "reverse", "--remove-all"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
            except Exception:
                pass

        self._cleanup_sockets()
        return True

    def _cleanup_sockets(self) -> None:
        with self._lock:
            if self._client_conn is not None:
                try:
                    self._client_conn.close()
                except Exception:
                    pass
                self._client_conn = None
            if self._server_sock is not None:
                try:
                    self._server_sock.close()
                except Exception:
                    pass
                self._server_sock = None

    def _send_touch(
        self,
        action: int,
        pointer_id: int,
        x_px: int,
        y_px: int,
        pressure: float = 1.0,
        action_button: int = AMOTION_EVENT_BUTTON_PRIMARY,
        buttons: int = AMOTION_EVENT_BUTTON_PRIMARY,
    ) -> None:
        with self._lock:
            conn = self._client_conn
            if conn is None:
                return
            w = max(1, self._device_width)
            h = max(1, self._device_height)
            x_clamped = max(0, min(w - 1, int(x_px)))
            y_clamped = max(0, min(h - 1, int(y_px)))
            pressure_fixed = int(max(0.0, min(1.0, pressure)) * 0xFFFF)
            payload = struct.pack(
                ">BBQIIHHHII",
                CONTROL_MSG_INJECT_TOUCH_EVENT,
                action,
                pointer_id,
                x_clamped,
                y_clamped,
                w,
                h,
                pressure_fixed,
                action_button,
                buttons,
            )
            try:
                conn.sendall(payload)
            except Exception as e:
                logger.warning(f"Failed sending touch event: {e}")
                try:
                    conn.close()
                except Exception:
                    pass
                self._client_conn = None

    def handle_passthrough_mouse(self, action_name: str, x_percent: float, y_percent: float) -> None:
        """Forward normal mouse clicks/drags via scrcpy PointerId.MOUSE when Shooter Mode is OFF."""
        if not self._active or self._shooter_mode:
            return
        px = int(max(0.0, min(1.0, x_percent)) * self._device_width)
        py = int(max(0.0, min(1.0, y_percent)) * self._device_height)
        act = action_name.lower()
        if act == "down":
            self._send_touch(
                AMOTION_EVENT_ACTION_DOWN,
                POINTER_ID_MOUSE,
                px,
                py,
                pressure=1.0,
                action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                buttons=AMOTION_EVENT_BUTTON_PRIMARY,
            )
        elif act == "move":
            self._send_touch(
                AMOTION_EVENT_ACTION_MOVE,
                POINTER_ID_MOUSE,
                px,
                py,
                pressure=1.0,
                action_button=0,
                buttons=AMOTION_EVENT_BUTTON_PRIMARY,
            )
        elif act == "up":
            self._send_touch(
                AMOTION_EVENT_ACTION_UP,
                POINTER_ID_MOUSE,
                px,
                py,
                pressure=0.0,
                action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                buttons=0,
            )

    def _apply_aim_delta_locked(self, dx: float, dy: float, now: float) -> None:
        aim = self._profile.aim_shooter
        if aim is None:
            return
        cx = aim.center_x_percent * self._device_width
        cy = aim.center_y_percent * self._device_height
        half_w = (aim.box_width_percent * self._device_width) / 2.0
        half_h = (aim.box_height_percent * self._device_height) / 2.0
        min_x = max(4.0, cx - half_w)
        max_x = min(self._device_width - 4.0, cx + half_w)
        min_y = max(4.0, cy - half_h)
        max_y = min(self._device_height - 4.0, cy + half_h)

        mult_x = 0.02 + (aim.sensitivity_x_percent / 100.0) * 2.02
        mult_y = 0.02 + (aim.sensitivity_y_percent / 100.0) * 2.02

        if not self._aim_active:
            pid = self._pointer_mgr.allocate("aim", exclude_id=self._aim_last_pid)
            if pid is None:
                return
            self._aim_active = True
            self._aim_x = max(min_x, min(max_x, cx))
            self._aim_y = max(min_y, min(max_y, cy))
            cx_i = int(self._aim_x)
            cy_i = int(self._aim_y)
            self._aim_last_sent_x = cx_i
            self._aim_last_sent_y = cy_i
            self._send_touch(
                AMOTION_EVENT_ACTION_DOWN,
                pid,
                cx_i,
                cy_i,
                pressure=1.0,
                action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                buttons=AMOTION_EVENT_BUTTON_PRIMARY,
            )

        pid = self._pointer_mgr.get("aim")
        if pid is None:
            self._aim_active = False
            return

        nx = self._aim_x + dx * mult_x
        ny = self._aim_y + dy * mult_y
        self._last_aim_move_send_ts = now

        if nx < min_x or nx > max_x or ny < min_y or ny > max_y:
            edge_x = max(min_x, min(max_x, nx))
            edge_y = max(min_y, min(max_y, ny))
            ex_i = int(edge_x)
            ey_i = int(edge_y)
            if ex_i != self._aim_last_sent_x or ey_i != self._aim_last_sent_y:
                self._send_touch(
                    AMOTION_EVENT_ACTION_MOVE,
                    pid,
                    ex_i,
                    ey_i,
                    pressure=1.0,
                    action_button=0,
                    buttons=AMOTION_EVENT_BUTTON_PRIMARY,
                )
            self._send_touch(
                AMOTION_EVENT_ACTION_UP,
                pid,
                ex_i,
                ey_i,
                pressure=0.0,
                action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                buttons=0,
            )
            self._aim_last_pid = pid
            self._pointer_mgr.release("aim")

            new_pid = self._pointer_mgr.allocate("aim", exclude_id=self._aim_last_pid)
            if new_pid is None:
                self._aim_active = False
                self._aim_last_sent_x = -1
                self._aim_last_sent_y = -1
                return

            pad_x = max(4.0, (max_x - min_x) * 0.10)
            pad_y = max(4.0, (max_y - min_y) * 0.10)
            if nx > max_x:
                start_x = min_x + pad_x
            elif nx < min_x:
                start_x = max_x - pad_x
            else:
                start_x = edge_x
            if ny > max_y:
                start_y = min_y + pad_y
            elif ny < min_y:
                start_y = max_y - pad_y
            else:
                start_y = edge_y

            self._aim_x = start_x
            self._aim_y = start_y
            sx_i = int(start_x)
            sy_i = int(start_y)
            self._aim_last_sent_x = sx_i
            self._aim_last_sent_y = sy_i
            self._send_touch(
                AMOTION_EVENT_ACTION_DOWN,
                new_pid,
                sx_i,
                sy_i,
                pressure=1.0,
                action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                buttons=AMOTION_EVENT_BUTTON_PRIMARY,
            )
        else:
            self._aim_x = nx
            self._aim_y = ny
            nx_i = int(nx)
            ny_i = int(ny)
            if nx_i != self._aim_last_sent_x or ny_i != self._aim_last_sent_y:
                self._aim_last_sent_x = nx_i
                self._aim_last_sent_y = ny_i
                self._send_touch(
                    AMOTION_EVENT_ACTION_MOVE,
                    pid,
                    nx_i,
                    ny_i,
                    pressure=1.0,
                    action_button=0,
                    buttons=AMOTION_EVENT_BUTTON_PRIMARY,
                )

    def handle_mouse_delta(self, dx: float, dy: float) -> None:
        """Direct event-driven 1-400 FPS aim injection with <=2ms burst coalescing."""
        if (
            not self._active
            or not self._shooter_mode
            or self._profile.aim_shooter is None
            or self._client_conn is None
        ):
            return
        if dx == 0.0 and dy == 0.0:
            return

        with self._aim_lock:
            now = time.monotonic()
            self._last_aim_input_ts = now
            self._pending_dx += dx
            self._pending_dy += dy
            if (now - self._last_aim_move_send_ts) >= 0.002:
                total_dx = self._pending_dx
                total_dy = self._pending_dy
                self._pending_dx = 0.0
                self._pending_dy = 0.0
                self._apply_aim_delta_locked(total_dx, total_dy, now)
            else:
                self._aim_flush_evt.set()

    def _aim_pump_loop(self) -> None:
        """Flushes <=2ms mouse bursts cleanly and auto-releases after 2.0s inactivity."""
        while not self._aim_pump_stop.is_set() and self._active:
            has_pending = self._pending_dx != 0.0 or self._pending_dy != 0.0
            self._aim_flush_evt.wait(timeout=0.002 if has_pending else 0.25)
            self._aim_flush_evt.clear()
            if not self._shooter_mode or self._client_conn is None or self._profile.aim_shooter is None:
                continue
            with self._aim_lock:
                now = time.monotonic()
                if (self._pending_dx != 0.0 or self._pending_dy != 0.0) and (
                    now - self._last_aim_move_send_ts
                ) >= 0.002:
                    total_dx = self._pending_dx
                    total_dy = self._pending_dy
                    self._pending_dx = 0.0
                    self._pending_dy = 0.0
                    self._apply_aim_delta_locked(total_dx, total_dy, now)
                elif self._aim_active and (now - self._last_aim_input_ts) > 2.0:
                    self._aim_active = False
                    pid = self._pointer_mgr.release("aim")
                    if pid is not None:
                        self._aim_last_pid = pid
                        self._send_touch(
                            AMOTION_EVENT_ACTION_UP,
                            pid,
                            int(self._aim_x),
                            int(self._aim_y),
                            pressure=0.0,
                            action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                            buttons=0,
                        )
                    self._aim_last_sent_x = -1
                    self._aim_last_sent_y = -1

    def handle_mouse_button(self, button: str, pressed: bool) -> None:
        """Map left/right mouse buttons in Shooter Mode to Fire and ADS touch coordinates."""
        if not self._active or not self._shooter_mode or self._profile.aim_shooter is None:
            return

        aim = self._profile.aim_shooter
        btn = button.upper()
        if btn == aim.fire_button and aim.fire_enabled:
            px = int(aim.fire_x_percent * self._device_width)
            py = int(aim.fire_y_percent * self._device_height)
            if pressed and not self._fire_active:
                pid = self._pointer_mgr.allocate("fire")
                if pid is not None:
                    self._fire_active = True
                    self._send_touch(
                        AMOTION_EVENT_ACTION_DOWN,
                        pid,
                        px,
                        py,
                        pressure=1.0,
                        action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                        buttons=AMOTION_EVENT_BUTTON_PRIMARY,
                    )
            elif not pressed and self._fire_active:
                self._fire_active = False
                pid = self._pointer_mgr.release("fire")
                if pid is not None:
                    self._send_touch(
                        AMOTION_EVENT_ACTION_UP,
                        pid,
                        px,
                        py,
                        pressure=0.0,
                        action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                        buttons=0,
                    )
        elif btn == aim.ads_button and aim.ads_enabled:
            px = int(aim.ads_x_percent * self._device_width)
            py = int(aim.ads_y_percent * self._device_height)
            if pressed and not self._ads_active:
                pid = self._pointer_mgr.allocate("ads")
                if pid is not None:
                    self._ads_active = True
                    self._send_touch(
                        AMOTION_EVENT_ACTION_DOWN,
                        pid,
                        px,
                        py,
                        pressure=1.0,
                        action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                        buttons=AMOTION_EVENT_BUTTON_PRIMARY,
                    )
            elif not pressed and self._ads_active:
                self._ads_active = False
                pid = self._pointer_mgr.release("ads")
                if pid is not None:
                    self._send_touch(
                        AMOTION_EVENT_ACTION_UP,
                        pid,
                        px,
                        py,
                        pressure=0.0,
                        action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                        buttons=0,
                    )

    def handle_key_event(self, key_name: str, pressed: bool) -> None:
        if not self._active:
            return

        key = key_name.strip().upper()
        if not key:
            return

        if self._profile.wasd and key in ("W", "A", "S", "D"):
            self._handle_wasd(key, pressed)
            return

        for tap in self._profile.taps:
            if tap.key.upper() == key:
                x_px = int(tap.x_percent * self._device_width)
                y_px = int(tap.y_percent * self._device_height)
                if pressed and key not in self._pressed_taps:
                    pid = self._pointer_mgr.allocate(f"tap:{key}")
                    if pid is not None:
                        self._pressed_taps[key] = (pid, x_px, y_px)
                        self._send_touch(
                            AMOTION_EVENT_ACTION_DOWN,
                            pid,
                            x_px,
                            y_px,
                            pressure=1.0,
                            action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                            buttons=AMOTION_EVENT_BUTTON_PRIMARY,
                        )
                elif not pressed and key in self._pressed_taps:
                    pid, old_x, old_y = self._pressed_taps.pop(key)
                    self._pointer_mgr.release(f"tap:{key}")
                    self._send_touch(
                        AMOTION_EVENT_ACTION_UP,
                        pid,
                        old_x,
                        old_y,
                        pressure=0.0,
                        action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                        buttons=0,
                    )

    def _handle_wasd(self, key: str, pressed: bool) -> None:
        wasd = self._profile.wasd
        if wasd is None:
            return

        if pressed:
            self._pressed_wasd.add(key)
        else:
            self._pressed_wasd.discard(key)

        cx = int(wasd.center_x_percent * self._device_width)
        cy = int(wasd.center_y_percent * self._device_height)
        rx = int(wasd.radius_percent * self._device_width)
        ry = int(wasd.radius_percent * self._device_height)

        dx = (1 if "D" in self._pressed_wasd else 0) - (1 if "A" in self._pressed_wasd else 0)
        dy = (1 if "S" in self._pressed_wasd else 0) - (1 if "W" in self._pressed_wasd else 0)

        if dx == 0 and dy == 0:
            if self._wasd_active:
                self._wasd_active = False
                pid = self._pointer_mgr.release("wasd")
                if pid is not None:
                    self._send_touch(
                        AMOTION_EVENT_ACTION_UP,
                        pid,
                        cx,
                        cy,
                        pressure=0.0,
                        action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                        buttons=0,
                    )
            return

        scale = 0.7071 if (dx != 0 and dy != 0) else 1.0
        tx = int(cx + dx * rx * scale)
        ty = int(cy + dy * ry * scale)

        if not self._wasd_active:
            pid = self._pointer_mgr.allocate("wasd")
            if pid is None:
                return
            self._wasd_active = True
            self._send_touch(
                AMOTION_EVENT_ACTION_DOWN,
                pid,
                cx,
                cy,
                pressure=1.0,
                action_button=AMOTION_EVENT_BUTTON_PRIMARY,
                buttons=AMOTION_EVENT_BUTTON_PRIMARY,
            )
            time.sleep(0.005)
        else:
            pid = self._pointer_mgr.get("wasd")
            if pid is None:
                return

        self._send_touch(
            AMOTION_EVENT_ACTION_MOVE,
            pid,
            tx,
            ty,
            pressure=1.0,
            action_button=0,
            buttons=AMOTION_EVENT_BUTTON_PRIMARY,
        )
