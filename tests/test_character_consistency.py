import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from lulu_pet.assets import AssetManager
from lulu_pet.controller import PetController
from lulu_pet.models import PetSettings
from lulu_pet.motion import DesktopBounds, MotionEngine, MotionMode
from lulu_pet.pet_window import EXTRA_CHARACTER_GIFS, NORMAL_TICK_MS, PetWindow


class CharacterConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        settings = PetSettings(
            window_size=(220, 180),
            always_on_top=True,
            speech_interval_seconds=45,
            edge_snap=True,
            autostart=False,
        )
        self.window = PetWindow(PetController(AssetManager(None)), settings)
        self.addCleanup(self.window.close)

    def send_mouse(self, kind, x, y):
        point = QPointF(x, y)
        button = Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton
        buttons = Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton
        event = QMouseEvent(kind, point - self.window.pos(), point, button, buttons, Qt.NoModifier)
        QApplication.sendEvent(self.window, event)

    def test_selected_movie_keeps_playing_through_drag_throw_and_landing(self):
        window = self.window
        for name in ["default", "swimming", "pajama", *EXTRA_CHARACTER_GIFS]:
            with self.subTest(character=name):
                if name == "swimming":
                    window.show_swimming_character()
                elif name == "pajama":
                    window.show_pajama_character()
                elif name in EXTRA_CHARACTER_GIFS:
                    window.show_extra_character(name)
                movie = window._movie
                self.assertIsNotNone(movie)
                window.motion = MotionEngine(DesktopBounds(0, 0, 800, 600), (220, 180), x=300)
                window.move(300, 420)
                with patch("time.monotonic", return_value=1.0) as clock:
                    self.send_mouse(QEvent.MouseButtonPress, 400, 500)
                    clock.return_value += 0.035
                    self.send_mouse(QEvent.MouseMove, 510, 300)
                    window._on_tick()
                    self.assertEqual(window.motion.mode, MotionMode.DRAGGED)
                    self.assertIs(window._movie, movie)
                    clock.return_value += 0.03
                    self.send_mouse(QEvent.MouseButtonRelease, 600, 240)
                    self.assertGreater(window.motion.velocity_x, 0)
                    self.assertLess(window.motion.velocity_y, 0)
                    self.assertEqual(window.motion.mode, MotionMode.FALLING)
                    for _ in range(240):
                        clock.return_value += 0.016
                        window._on_tick()
                        self.assertIs(window._movie, movie)
                        if window.motion.mode == MotionMode.IDLE:
                            break
                    self.assertEqual(window.motion.mode, MotionMode.IDLE)
                    self.assertEqual(window.y(), 420)
                    window._on_tick()
                    self.assertEqual(window._tick_timer.interval(), NORMAL_TICK_MS)


if __name__ == "__main__":
    unittest.main()
