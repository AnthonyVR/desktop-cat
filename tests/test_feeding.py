import unittest

from PySide6.QtWidgets import QApplication
from cat import Cat


class FeedingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = Cat()
        self.pet.timer.stop()

    def tearDown(self):
        self.pet.close()

    def advance_until(self, predicate, limit=5000):
        for _ in range(limit):
            self.pet.advance(.02)
            self.pet.position_on_desktop()
            if predicate():
                return
        self.fail(f'Timed out in {self.pet.state}')

    def test_feed_from_both_sides_and_finish_at_standing_pose(self):
        p = self.pet
        for x, target, direction in ((50, 600, 1), (600, 200, -1)):
            p.position_x = x
            p.enter_state('walk', 5)
            p.drop_food(target)
            self.advance_until(lambda: p.state == 'lower_head')
            self.assertEqual(p.direction, direction)
            self.assertAlmostEqual(p.position_x + p.mouth_offset(direction), p.food_x)
            position = p.position_x
            self.advance_until(lambda: p.state == 'eat')
            self.assertEqual(p.position_x, position)
            p.advance(1)
            self.assertLess(p.food.amount, 1)
            self.advance_until(lambda: p.state == 'raise_head')
            self.assertFalse(p.food.isVisible())
            self.assertEqual(p.frame_index, 5)
            self.advance_until(lambda: p.state == 'walk')
            self.assertIsNone(p.food_x)
            self.assertEqual(p.position_x, position)
            self.assertEqual(p.frame_index, 0)

    def test_seated_cat_stands_before_approaching(self):
        p = self.pet
        p.enter_state('sit_down', .8)
        p.advance(.2)
        p.drop_food(500)
        self.assertEqual(p.state, 'sit_down')
        self.advance_until(lambda: p.state == 'idle')
        p.advance(.02)
        self.assertEqual(p.state, 'stand_up')
        self.advance_until(lambda: p.state == 'walk_to_food')

    def test_click_removes_bowl_during_approach_and_meal(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        p = self.pet
        self.assertFalse(p.food.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        for state in ('walk_to_food', 'lower_head', 'eat'):
            p.drop_food(500)
            self.advance_until(lambda: p.state == state)
            QTest.mouseClick(p.food, Qt.MouseButton.LeftButton)
            self.assertIsNone(p.food_x)
            self.assertIsNone(p.pending_food_x)
            self.assertFalse(p.food.isVisible())
            for _ in range(100):
                p.advance(.02)
            self.assertNotEqual(p.state, 'eat')

    def test_fill_levels_and_cat_pixels_are_in_front_of_bowl(self):
        p = self.pet
        for direction in (-1, 1):
            p.direction = direction
            p.enter_state('eat', 3.75)
            p.frame_index = 0
            p.position_x = 300
            p.position_on_desktop()
            p.food.place_at(p.position_x + p.mouth_offset(direction))
            p.food.show()
            for amount, index in ((1, 0), (.7, 1), (.4, 2), (.1, 3)):
                p.food.amount = amount
                self.assertEqual(p.food.fill_index, index)
            cat_image = p.grab().toImage()
            overlay = p.food.grab().toImage()
            matches = 0
            for y in range(overlay.height()):
                for x in range(overlay.width()):
                    cx = x + p.food.x() - p.x()
                    cy = y + p.food.y() - p.y()
                    if not (0 <= cx < cat_image.width() and 0 <= cy < cat_image.height()):
                        continue
                    cat_pixel = cat_image.pixelColor(cx, cy)
                    if cat_pixel.alpha() >= 245:
                        actual = overlay.pixelColor(x, y)
                        for expected_channel, actual_channel in zip(cat_pixel.getRgb()[:3], actual.getRgb()[:3]):
                            self.assertLessEqual(abs(expected_channel - actual_channel), 12)
                        matches += 1
            self.assertGreater(matches, 10)

    def test_food_is_independent_visible_and_stays_on_ground(self):
        p = self.pet
        p.show()
        p.drop_food(500)
        self.app.processEvents()
        food = p.food
        self.assertIsNone(food.parentWidget())
        self.assertTrue(food.isWindow())
        self.assertTrue(food.isVisible())
        area = self.app.primaryScreen().availableGeometry()
        self.assertEqual(food.geometry().bottom(), area.bottom())
        position = food.pos()
        p.position_x += 20
        p.position_on_desktop()
        self.app.processEvents()
        self.assertEqual(food.pos(), position)
        rendered = food.grab().toImage()
        self.assertGreater(rendered.pixelColor(food.width() // 2, food.height() - 2).alpha(), 128)

    def test_another_drop_is_queued_until_head_is_raised(self):
        p = self.pet
        p.drop_food(400)
        self.advance_until(lambda: p.state == 'eat')
        old = p.food_x
        p.drop_food(250)
        p.drop_food(550)
        self.assertEqual(p.food_x, old)
        self.assertEqual(p.pending_food_x, 550)
        self.advance_until(lambda: p.state == 'walk')
        self.assertIsNone(p.pending_food_x)
        self.assertEqual(p.food_x, 550)
        self.advance_until(lambda: p.state == 'eat')

    def test_extreme_and_nearby_targets_remain_reachable(self):
        p = self.pet
        for size in (60, 120, 400):
            p.resize(round(size * 1.5), size)
            for target in (-10000, 10000, p.position_x + p.width() / 2):
                p.enter_state('walk', 5)
                p.position_on_desktop()
                p.drop_food(target)
                self.advance_until(lambda: p.state == 'eat')
                self.assertAlmostEqual(p.position_x + p.mouth_offset(p.direction), p.food_x)
                p.food_x = None

    def test_all_new_frames_render_and_closing_cancels_drop(self):
        p = self.pet
        for size in (60, 120, 400):
            p.resize(round(size * 1.5), size)
            for direction in (-1, 1):
                p.direction = direction
                for state in ('lower_head', 'eat', 'raise_head'):
                    p.state = state
                    for i in range(6):
                        p.frame_index = i
                        self.assertFalse(p.grab().isNull())
        p.food_timer.start(3000)
        p.close()
        self.assertFalse(p.food_timer.isActive())
        self.assertFalse(p.food.isVisible())


if __name__ == '__main__':
    unittest.main()
