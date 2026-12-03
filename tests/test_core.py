"""
Unit and Integration Tests for Waydroid Gaming
"""

import os
import unittest
import tempfile
import zipfile

from waydroid_gaming.backend.resource_manager import ResourceManager, ResourceProfile
from waydroid_gaming.backend.graphics_manager import GraphicsManager
from waydroid_gaming.backend.resolution_manager import ResolutionManager
from waydroid_gaming.apk.inspector import ApkInspector
from waydroid_gaming.library.models import GameItem
from waydroid_gaming.library.manager import LibraryManager
from waydroid_gaming.keymapper.models import KeymapperProfile, TouchAction, WASDAction, AimShooterAction
from waydroid_gaming.window.gaming_window import GamingWindowManager


class TestResourceManager(unittest.TestCase):
    def setUp(self):
        self.rm = ResourceManager()

    def test_cpu_detection(self):
        info = self.rm.host_cpu_info
        self.assertGreater(info["logical_cores"], 0)
        self.assertGreater(info["physical_cores"], 0)

    def test_safe_options(self):
        cpus = self.rm.get_safe_cpu_options()
        self.assertIn(1, cpus)
        # Should never offer all cores or exceed host capacity
        self.assertLessEqual(max(cpus), self.rm.host_cpu_info["logical_cores"])

        rams = self.rm.get_safe_ram_options()
        self.assertTrue(len(rams) > 0)
        self.assertLess(max(rams), self.rm.host_ram_info["total_gb"])

    def test_cgroups_spec(self):
        spec = self.rm.generate_cgroups_v2_spec(cpu_cores=4, ram_gb=6)
        self.assertEqual(spec["cpu_max"], "400000 100000")
        self.assertEqual(spec["memory_max"], str(6 * 1024**3))


class TestGraphicsManager(unittest.TestCase):
    def test_detection(self):
        gm = GraphicsManager()
        info = gm.gpu_info
        self.assertIn("render_node", info)
        self.assertIn("vendor", info)
        self.assertIn("mesa_version", info)
        backends = gm.get_supported_backends()
        self.assertEqual(len(backends), 3)


class TestResolutionManager(unittest.TestCase):
    def test_presets(self):
        rm = ResolutionManager()
        presets = rm.presets
        self.assertEqual(len(presets), 5)
        self.assertEqual(presets[3]["width"], 1920)
        self.assertEqual(presets[3]["height"], 1080)


class TestLibraryManager(unittest.TestCase):
    def setUp(self):
        self.temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".json")
        self.temp_file.close()
        self.lib = LibraryManager(config_path=self.temp_file.name)

    def tearDown(self):
        if os.path.exists(self.temp_file.name):
            os.remove(self.temp_file.name)

    def test_add_and_favorite(self):
        item = GameItem(package_name="com.test.game", display_name="Test Game")
        self.lib.add_or_update_game(item)
        self.assertIsNotNone(self.lib.get_game("com.test.game"))

        fav = self.lib.toggle_favorite("com.test.game")
        self.assertTrue(fav)

        self.lib.remove_game("com.test.game")
        self.assertIsNone(self.lib.get_game("com.test.game"))


class TestKeymapperModels(unittest.TestCase):
    def test_profile_serialization(self):
        p = KeymapperProfile(name="fps_profile", package_name="com.game.fps")
        p.taps.append(TouchAction(key="SPACE", x_percent=0.85, y_percent=0.80, label="Jump"))
        p.wasd = WASDAction(center_x_percent=0.2, center_y_percent=0.7)
        p.aim_shooter = AimShooterAction(toggle_key="F1", sensitivity_x=1.5, sensitivity_y=1.2)

        d = p.to_dict()
        p2 = KeymapperProfile.from_dict(d)
        self.assertEqual(p2.name, "fps_profile")
        self.assertEqual(len(p2.taps), 1)
        self.assertEqual(p2.taps[0].key, "SPACE")
        self.assertIsNotNone(p2.wasd)
        self.assertIsNotNone(p2.aim_shooter)
        self.assertEqual(p2.aim_shooter.toggle_key, "F1")


class TestGamingWindowManager(unittest.TestCase):
    def test_fullscreen_toggle(self):
        wm = GamingWindowManager()
        self.assertFalse(wm.is_fullscreen)
        self.assertTrue(wm.is_maximized)

        wm.toggle_fullscreen()
        self.assertTrue(wm.is_fullscreen)
        self.assertFalse(wm.is_maximized)

        wm.toggle_fullscreen()
        self.assertFalse(wm.is_fullscreen)
        self.assertTrue(wm.is_maximized)


class TestApkInspector(unittest.TestCase):
    def test_invalid_file(self):
        inspector = ApkInspector()
        self.assertFalse(inspector.validate_apk("/nonexistent/file.apk"))


if __name__ == "__main__":
    unittest.main()
