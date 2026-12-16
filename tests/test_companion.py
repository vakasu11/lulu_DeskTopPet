import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lulu_pet.assets import AssetManager
from lulu_pet.controller import PetController
from lulu_pet.mood import Mood, MoodState
from lulu_pet.motion import DesktopBounds, MotionEngine, MotionMode
from lulu_pet.pet_window import PetWindow
from lulu_pet.settings import SettingsStore
from lulu_pet.tray import TrayController


class MoodTests(unittest.TestCase):
    def test_throw_sequence_recovers_and_can_be_soothed(self):
        mood = MoodState()
        now = time.monotonic()
        self.assertEqual(mood.current(now), Mood.CALM)
        mood.toss(now)
        self.assertEqual(mood.current(now), Mood.HURT)
        mood.toss(now + 2)
        mood.toss(now + 4)
        self.assertEqual(mood.current(now + 5), Mood.ANGRY)
        self.assertEqual(mood.current(now + 20), Mood.HURT)
        self.assertEqual(mood.current(now + 35), Mood.CALM)
        self.assertEqual(mood.current(now + 190), Mood.SLEEPY)
        mood.touch(now + 192, treat=True)
        self.assertEqual(mood.current(now + 250), Mood.HAPPY)
        mood.toss(now + 251)
        mood.touch(now + 252)
        self.assertEqual(mood.current(now + 253), Mood.HAPPY)
        mood.toss(now + 254)
        self.assertEqual(mood.throws, 1)


class RoamingTests(unittest.TestCase):
    def test_roam_stays_in_work_area_walks_on_valid_ledge_and_lands(self):
        for ledge in [None, (-720, 260, -100), (-900, 50, -200), (-250, 300, -170)]:
            with self.subTest(ledge=ledge):
                engine = MotionEngine(DesktopBounds(-800, 40, 800, 600), (180, 150))
                engine.explore(ledge)
                positions = []
                for _ in range(600):
                    frame = engine.tick(0.016)
                    self.assertTrue(-800 <= frame.x <= -180 and 40 <= frame.y <= 490)
                    positions.append((frame.x, frame.y))
                    if frame.mode == MotionMode.IDLE:
                        break
                self.assertEqual(frame.mode, MotionMode.IDLE)
                self.assertEqual(frame.y, 490)
                self.assertLess(min(y for x, y in positions), 480)
                if ledge and ledge[1] == 260:
                    self.assertGreater(len({x for x, y in positions if y == 110}), 60)

    def test_drag_interrupts_roaming(self):
        engine = MotionEngine(DesktopBounds(0, 0, 800, 600), (180, 150))
        engine.explore()
        engine.tick()
        engine.start_drag()
        engine.drag_to(180, 250)
        self.assertIsNone(engine.excursion)
        self.assertEqual((engine.tick().x, engine.tick().y), (180, 250))


class CompanionWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = SettingsStore(Path(directory.name) / "settings.json")
        self.window = PetWindow(PetController(AssetManager(None)), self.store.load(), self.store)
        self.addCleanup(self.window.close)
        self.window.show()

    def test_menu_feedback_and_persistent_toggle(self):
        window = self.window
        tray = TrayController(window)
        self.addCleanup(tray.hide)
        for menu in (window.context_menu(), tray.tray.contextMenu()):
            actions = {action.text(): action.menu() for action in menu.actions()}
            care = actions["心情 · 平静"]
            for action in care.actions():
                window.mood.toss(time.monotonic())
                action.trigger()
                self.assertEqual(window.current_mood(), Mood.HAPPY)
                self.assertTrue(window._mood_badge.isVisible())
            toggle, go = actions["桌面漫游"].actions()
            self.assertTrue(toggle.isChecked())
            go.trigger()
            self.assertEqual(window.motion.mode, MotionMode.ROAM)
            toggle.trigger()
            self.assertFalse(self.store.load().desktop_roaming)
            self.assertIsNone(window.motion.excursion)
            window.motion.start(MotionMode.IDLE)
            toggle.trigger()
            self.assertTrue(self.store.load().desktop_roaming)

    @patch("lulu_pet.pet_window.window_ledge")
    def test_disappearing_ledge_resumes_gravity(self, ledge):
        window = self.window
        window.motion = MotionEngine(DesktopBounds(0, 0, 800, 600), (184, 151))
        ledge.return_value = (100, 240, 650)
        window._next_roam = 0
        window._on_tick()
        self.assertEqual(window.motion.mode, MotionMode.ROAM)
        window.motion.tick(0.1)
        ledge.return_value = None
        window._check_ledge_at = 0
        window._on_tick()
        self.assertEqual(window.motion.mode, MotionMode.FALLING)

    def test_pause_rest_and_focus_suppress_exploration(self):
        window = self.window
        window._next_roam = 0
        window.set_motion_paused(True)
        window._on_tick()
        self.assertIsNone(window.motion.excursion)
        window.set_motion_paused(False)
        window.trigger_rest()
        window._on_tick()
        self.assertEqual(window.current_mood(), Mood.SLEEPY)
        self.assertIsNone(window.motion.excursion)
        window.trigger_focus_mode()
        window._on_tick()
        self.assertIsNone(window.motion.excursion)
