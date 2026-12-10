from pathlib import Path
import tempfile
import unittest

from PySide6.QtWidgets import QApplication
from behaviour import SaveStore
from gameplay import GameCat


class LeftoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.cat = GameCat()
        self.cat.timer.stop()
        self.cat.needs.fullness = 100
        self.cat.needs.attention = 100
        self.cat.needs.advance = lambda dt: None

    def tearDown(self):
        self.cat.close()

    def until(self, condition):
        for _ in range(5000):
            self.cat.advance(.02)
            if condition():
                return
        self.fail(f'Timed out in {self.cat.state}')

    def finish_portion(self):
        self.until(lambda: self.cat.state == 'eat')
        self.until(lambda: self.cat.state == 'raise_head')
        self.until(lambda: self.cat.state != 'raise_head')

    def test_full_cat_leaves_two_thirds_and_stays_happy(self):
        p = self.cat
        p.drop_food(500)
        self.finish_portion()
        self.assertAlmostEqual(p.needs.fullness, 100 + 25 / 3)
        self.assertAlmostEqual(p.needs.happiness, 100)
        self.assertTrue(p.post_meal_groom)
        self.assertTrue(p.food.isVisible())
        self.assertAlmostEqual(p.food.amount, 2 / 3)
        self.assertFalse(p.food_available())
        for _ in range(1000):
            p.advance(.02)
            self.assertNotEqual(p.state, 'eat')
        self.assertAlmostEqual(p.food.amount, 2 / 3)

    def test_single_meal_cannot_overshoot_comfort_from_below_100(self):
        p = self.cat
        for before, after in ((70, 95), (85, 110), (90, 110), (99, 110), (100, 100 + 25 / 3)):
            with self.subTest(fullness=before):
                p.remove_food()
                p.pending_action = None
                p.activity = None
                p.enter_state('idle', 50)
                p.needs.fullness = before
                p.drop_food(500)
                self.finish_portion()
                self.assertAlmostEqual(p.needs.fullness, after)
                self.assertAlmostEqual(p.food.amount, 1 - (after - before) / 25)
                if before > 85:
                    self.assertTrue(p.food_waiting)
                    self.assertFalse(p.food_available())

    def test_leftovers_return_only_below_100_and_empty_on_third_visit(self):
        p = self.cat
        p.drop_food(500)
        self.finish_portion()
        p.needs.fullness = 100
        self.assertFalse(p.food_available())
        p.needs.fullness = 99
        self.assertTrue(p.food_available())
        self.finish_portion()
        self.assertAlmostEqual(p.needs.fullness, 99 + 25 / 3)
        self.assertAlmostEqual(p.food.amount, 1 / 3)
        p.needs.fullness = 99
        self.finish_portion()
        self.assertAlmostEqual(p.needs.fullness, 99 + 25 / 3)
        self.assertAlmostEqual(p.food.amount, 0)
        self.assertFalse(p.food.isVisible())
        self.assertIsNone(p.food_x)

    def test_four_new_bowls_can_still_trigger_vomiting(self):
        p = self.cat
        for expected in (100 + 25 / 3, 100 + 50 / 3, 125, 100 + 100 / 3):
            p.drop_food(500)
            self.finish_portion()
            self.assertAlmostEqual(p.needs.fullness, expected)
            self.assertFalse(p.vomit_pending)
        self.until(lambda: bool(p.puddles))
        self.assertAlmostEqual(p.needs.fullness, 100 + 100 / 3 - 15)

    def test_leftover_wait_and_mid_meal_budget_survive_restart(self):
        p = self.cat
        with tempfile.TemporaryDirectory() as directory:
            p.store = SaveStore(Path(directory) / 'state.json')
            p.drop_food(500)
            self.until(lambda: p.state == 'eat')
            p.advance(.2)
            for waiting in (False, True):
                if waiting:
                    self.until(lambda: p.food_waiting)
                p.save_game()
                restored = GameCat(save_path=p.store.path)
                restored.timer.stop()
                try:
                    self.assertIsNone(restored.save_error)
                    self.assertEqual(restored.food_waiting, waiting)
                    self.assertAlmostEqual(restored.meal_end_amount, 2 / 3)
                    self.assertAlmostEqual(restored.food.amount, p.food.amount)
                    self.assertEqual(restored.food_available(), not waiting)
                finally:
                    restored.close()
            p.remove_food()
            self.assertEqual(p.store.load()['meal_end_amount'], 0)
            p.store = None
