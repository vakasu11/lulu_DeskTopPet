import unittest
from unittest.mock import patch

from lulu_pet.interaction import DragIntentTracker


class DragIntentTrackerTests(unittest.TestCase):
    @patch("lulu_pet.interaction.time.monotonic", side_effect=[0, 0.04, 0.06, 0.07])
    def test_flick_uses_recent_direction_and_limits_speed(self, clock):
        tracker = DragIntentTracker()
        tracker.press(300, 300)
        tracker.move(100, 200)
        tracker.move(-100, 100)
        vx, vy = tracker.throw_velocity(-100, 100)
        self.assertLess(vx, 0)
        self.assertAlmostEqual(vx, 2 * vy)
        self.assertAlmostEqual(vx**2 + vy**2, 2400**2)

    def test_slow_or_paused_drag_does_not_throw(self):
        for distance, release_time in [(10, 0.08), (150, 0.20)]:
            with patch("lulu_pet.interaction.time.monotonic", side_effect=[0, 0.05, release_time]):
                tracker = DragIntentTracker()
                tracker.press(0, 0)
                tracker.move(distance, 0)
                self.assertEqual(tracker.throw_velocity(distance, 0), (0, 0))

    def test_press_release_without_motion_is_click(self):
        tracker = DragIntentTracker(threshold=6)
        tracker.press(100, 100)

        self.assertFalse(tracker.move(103, 104))
        self.assertEqual(tracker.release(), "click")

    def test_motion_past_threshold_starts_drag(self):
        tracker = DragIntentTracker(threshold=6)
        tracker.press(100, 100)

        self.assertTrue(tracker.move(120, 100))
        self.assertEqual(tracker.release(), "drag")


if __name__ == "__main__":
    unittest.main()
