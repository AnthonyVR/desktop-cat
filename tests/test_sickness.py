from pathlib import Path
import tempfile
import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from gameplay import GameCat
from behaviour import SaveStore


class SicknessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = GameCat()
        self.pet.timer.stop()
        self.pet.needs.advance = lambda dt: None

    def tearDown(self):
        self.pet.close()

    def until(self, condition):
        for _ in range(5000):
            self.pet.advance(.02)
            if condition():
                return
        self.fail(f'Timed out: {self.pet.state}')

    def test_strict_threshold_subtracts_fifteen_and_stops_below_threshold(self):
        p = self.pet
        p.needs.fullness = 130
        p.advance(11)
        self.assertFalse(p.vomit_pending)
        p.needs.fullness = 130.01
        self.until(lambda: p.state == 'vomit')
        self.assertEqual(len(p.puddles), 0)
        self.until(lambda: bool(p.puddles))
        self.assertAlmostEqual(p.needs.fullness, 115.01)
        self.until(lambda: not p.vomit_pending)
        for _ in range(1000):
            p.advance(.02)
        self.assertEqual(len(p.puddles), 1)

    def test_vomiting_waits_until_after_the_meal_and_a_delay(self):
        p = self.pet
        p.needs.fullness = 129
        p.drop_food(500)
        self.until(lambda: p.state == 'eat')
        while p.state in ('eat', 'raise_head'):
            p.advance(.02)
            self.assertFalse(p.vomit_pending)
        for _ in range(450):
            p.advance(.02)
            self.assertFalse(p.vomit_pending)
        self.assertAlmostEqual(p.needs.fullness, 129 + 25 / 3)
        self.until(lambda: p.state == 'vomit')
        self.assertAlmostEqual(p.food.amount, 2 / 3)
        self.until(lambda: not p.vomit_pending)
        self.assertIsNotNone(p.food_x)
        self.assertTrue(p.food.isVisible())
        self.assertAlmostEqual(p.needs.fullness, 129 + 25 / 3 - 15)

    def test_delay_pauses_persists_and_resets_below_threshold(self):
        p = self.pet
        p.needs.fullness = 140
        p.advance(4)
        self.assertEqual(p.vomit_delay_elapsed, 4)
        p.activity_clock.paused = True
        p.advance(30)
        self.assertEqual(p.vomit_delay_elapsed, 4)
        with tempfile.TemporaryDirectory() as directory:
            p.store = SaveStore(Path(directory)/'state.json')
            p.save_game()
            restored = GameCat(save_path=p.store.path)
            restored.timer.stop()
            try:
                self.assertEqual(restored.vomit_delay_elapsed, 4)
                self.assertFalse(restored.vomit_pending)
            finally:
                restored.close()
        p.activity_clock.paused = False
        p.needs.fullness = 130
        p.advance(.1)
        self.assertEqual(p.vomit_delay_elapsed, 0)

    def test_pause_freezes_vomiting_and_interactions_cannot_override_it(self):
        p = self.pet
        p.needs.fullness = 140
        self.until(lambda: p.state == 'vomit')
        p.begin_petting()
        p.toggle_play()
        p.request_action('meow')
        self.assertFalse(p.pet_held)
        self.assertFalse(p.playing)
        p.activity_clock.paused = True
        elapsed = p.animation_time
        p.advance(30)
        self.assertEqual(p.animation_time, elapsed)
        self.assertFalse(p.puddles)
        p.activity_clock.paused = False
        self.until(lambda: bool(p.puddles))

    def test_puddle_survives_reload_and_click_cleanup_is_saved(self):
        p = self.pet
        with tempfile.TemporaryDirectory() as directory:
            p.store = SaveStore(Path(directory)/'state.json')
            p.needs.fullness = 140
            self.until(lambda: bool(p.puddles))
            restored = GameCat(save_path=p.store.path)
            restored.timer.stop()
            try:
                self.assertEqual(len(restored.puddles), 1)
                self.assertEqual(restored.needs.fullness, 125)
                for _ in range(500):
                    restored.advance(.02)
                self.assertEqual(len(restored.puddles), 1)
                QTest.mouseClick(restored.puddles[0], Qt.MouseButton.LeftButton)
                self.assertFalse(restored.puddles)
                self.assertEqual(restored.store.load()['puddles'], [])
            finally:
                restored.close()

    def test_sick_sitting_and_walking_only_above_120(self):
        p = self.pet
        p.needs.fullness = 120
        original = p.grab().toImage()
        p.needs.fullness = 121
        self.assertNotEqual(p.grab().toImage(), original)
        p.needs.fullness = 120
        self.assertEqual(p.grab().toImage(), original)
        p.enter_state('walk', 100)
        walking = p.grab().toImage()
        p.needs.fullness = 125
        self.assertNotEqual(p.grab().toImage(), walking)
        for state in ('walk', 'walk_to_food', 'stop'):
            p.enter_state(state, 100)
            for direction in (-1, 1):
                p.direction = direction
                for frame in range(8):
                    p.frame_index = frame
                    self.assertFalse(p.grab().isNull())
        p.needs.fullness = 120
        p.direction = 1
        p.enter_state('walk', 100)
        self.assertEqual(p.grab().toImage(), walking)

    def test_repeat_vomiting_has_a_saved_paused_walk_between_episodes(self):
        p = self.pet
        p.needs.fullness = 165
        self.until(lambda: bool(p.puddles))
        self.assertEqual(p.needs.fullness, 150)
        self.until(lambda: p.vomit_recovery_remaining > 0)
        p.position_x = 200
        p.direction = 1
        p.advance(1)
        self.assertGreater(p.position_x, 200)
        self.assertEqual(len(p.puddles), 1)
        remaining = p.vomit_recovery_remaining
        p.activity_clock.paused = True
        p.advance(30)
        self.assertEqual(p.vomit_recovery_remaining, remaining)
        p.activity_clock.paused = False
        with tempfile.TemporaryDirectory() as directory:
            p.store = SaveStore(Path(directory)/'state.json')
            p.save_game()
            restored = GameCat(save_path=p.store.path)
            restored.timer.stop()
            try:
                self.assertEqual(restored.vomit_recovery_remaining, remaining)
            finally:
                restored.close()
        self.until(lambda: p.vomit_recovery_remaining == 0)
        self.assertFalse(p.vomit_pending)
        self.assertEqual(p.vomit_delay_elapsed, 0)
        self.until(lambda: len(p.puddles) == 2)
        self.assertEqual(p.needs.fullness, 135)
        self.until(lambda: len(p.puddles) == 3)
        self.assertEqual(p.needs.fullness, 120)
