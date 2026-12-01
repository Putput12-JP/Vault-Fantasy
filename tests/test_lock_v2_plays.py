"""Window helper for the short NBA T-15 lock. run: python3 -m unittest tests.test_lock_v2_plays"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nba", "scripts"))
from lock_v2_plays import tips_soon, WINDOW_MIN

NOW = 1_800_000_000

class TipsSoon(unittest.TestCase):
    def test_window_is_25_minutes(self):
        self.assertEqual(WINDOW_MIN, 25)

    def test_a_tip_inside_the_window_is_soon(self):
        self.assertTrue(tips_soon({"games": [{"tip": NOW + 20 * 60}]}, NOW))
        self.assertTrue(tips_soon({"games": [{"tip": NOW + 25 * 60}]}, NOW))

    def test_a_tip_outside_the_window_or_already_started_is_not(self):
        self.assertFalse(tips_soon({"games": [{"tip": NOW + 26 * 60}]}, NOW))
        self.assertFalse(tips_soon({"games": [{"tip": NOW}]}, NOW))
        self.assertFalse(tips_soon({"games": []}, NOW))
        self.assertFalse(tips_soon({}, NOW))

if __name__ == "__main__":
    unittest.main()
