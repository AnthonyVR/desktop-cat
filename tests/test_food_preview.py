import unittest

from PySide6.QtWidgets import QApplication
from gameplay import GameCat


class FoodPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.cat = GameCat()
        self.cat.timer.stop()
        self.cursor = (300, 100)
        self.cat.cursor_position = lambda: self.cursor

    def tearDown(self):
        self.cat.close()

    def test_feed_menu_previews_then_drops_at_release_position(self):
        p = self.cat
        menu = p.build_context_menu()
        next(a for a in menu.actions() if a.text() == 'Feed').trigger()
        menu.close()
        self.assertEqual(p.food_preview.phase, 'aiming')
        self.assertTrue(p.food_preview.isVisible())
        self.assertFalse(p.food_preview.grab().isNull())
        self.assertAlmostEqual(p.food_preview.bowl_rect.center().x(), p.food_preview.width() / 2)
        self.assertAlmostEqual(p.food_preview.bowl_rect.center().y(), p.food_preview.height() / 2)
        self.assertIsNone(p.food_x)
        p.update_food_preview(2)
        self.cursor = (400, 100)
        p.update_food_preview(.9)
        self.assertEqual(p.food_preview.center_x, 400)
        self.assertIsNone(p.food_x)
        p.update_food_preview(.1)
        self.assertEqual(p.food_preview.phase, 'falling')
        self.cursor = (600, 100)
        p.update_food_preview(2)
        self.assertEqual(p.food_preview.phase, 'hidden')
        self.assertEqual(p.food_x, 400)
        self.assertTrue(p.food.isVisible())
        ground = QApplication.primaryScreen().availableGeometry().bottom() + 1
        self.assertAlmostEqual(p.food_preview.center_y + p.food_preview.bowl_height / 2, ground)
        self.assertEqual(p.food.amount, 1)

    def test_pause_freezes_preview_and_death_cancels_it(self):
        p = self.cat
        p.begin_feeding()
        p.update_food_preview(1)
        p.activity_clock.paused = True
        p.update_food_preview(30)
        self.assertEqual(p.food_preview.remaining, 2)
        self.assertIsNone(p.food_x)
        p.activity_clock.paused = False
        p.die(animate=False)
        self.assertEqual(p.food_preview.phase, 'hidden')
        p.begin_feeding()
        self.assertEqual(p.food_preview.phase, 'hidden')

    def test_existing_leftovers_stay_until_new_bowl_lands(self):
        p = self.cat
        p.drop_food(500)
        p.food.amount = .5
        p.begin_feeding()
        p.update_food_preview(2)
        self.assertEqual(p.food_x, 500)
        self.assertEqual(p.food.amount, .5)
        p.update_food_preview(3)
        self.assertEqual(p.food_x, 300)
        self.assertEqual(p.food.amount, 1)
