import unittest

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest

from gameplay import GameCat


class HidingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.cat = GameCat()
        self.cat.timer.stop()
        self.cat.position_x = 200
        self.cat.position_on_desktop()

    def tearDown(self):
        self.cat.close()

    def until(self, condition):
        for _ in range(5000):
            self.cat.advance(.02)
            self.cat.position_on_desktop()
            if condition():
                return
        self.fail(f'Timed out in {self.cat.hide_phase}/{self.cat.state}')

    def hide(self):
        self.cat.request_hide()
        self.until(lambda: self.cat.hide_phase == 'hidden')

    def test_runs_out_then_visible_cat_click_brings_him_back(self):
        p = self.cat
        p.direction = -1
        menu = p.build_context_menu()
        next(a for a in menu.actions() if a.text() == 'Hide').trigger()
        menu.close()
        self.until(lambda: p.state == 'run')
        self.assertEqual(p.direction, 1)
        self.until(lambda: p.hide_phase == 'hidden')
        area = QApplication.primaryScreen().availableGeometry()
        self.assertEqual(p.geometry().right(), area.right())
        self.assertEqual(p.position_x, area.right() + 1)
        self.assertTrue(p.mask().contains(p.peek_bounds().center()))
        self.assertFalse(p.mask().contains(QPoint(0, p.height() - 1)))
        p.show()
        self.app.processEvents()
        self.assertFalse(p.grab().isNull())
        QTest.mouseClick(p, Qt.MouseButton.LeftButton, pos=p.peek_bounds().center())
        self.assertEqual(p.hide_phase, 'returning')
        self.assertEqual(p.direction, -1)
        self.until(lambda: p.hide_phase is None)
        self.assertTrue(p.mask().isEmpty())
        self.assertTrue(area.contains(p.geometry()))
        p.advance(.02)
        self.assertIsNotNone(p.activity)

    def test_needs_continue_but_inactivity_still_pauses_them(self):
        p = self.cat
        self.hide()
        fullness, attention = p.needs.fullness, p.needs.attention
        p.advance(60)
        self.assertAlmostEqual(p.needs.fullness, fullness - 1 / 6)
        self.assertAlmostEqual(p.needs.attention, attention - 1 / 6)
        p.activity_clock.paused = True
        fullness, attention = p.needs.fullness, p.needs.attention
        p.advance(60)
        self.assertEqual(p.needs.fullness, fullness)
        self.assertEqual(p.needs.attention, attention)
        self.assertEqual(p.hide_phase, 'hidden')

    def test_food_is_preserved_and_shown_again_on_return(self):
        p = self.cat
        p.drop_food(400)
        p.food.amount = .6
        p.meal_end_amount = .3
        p.enter_state('eat', 1)
        self.hide()
        self.assertEqual(p.food.amount, .6)
        self.assertEqual(p.food_x, 400)
        self.assertFalse(p.food.isVisible())
        menu = p.build_context_menu()
        self.assertEqual([a.text() for a in menu.actions() if not a.isSeparator()], ['Age: 1 day', 'Show cat', 'Exit'])
        next(a for a in menu.actions() if a.text() == 'Show cat').trigger()
        menu.close()
        self.until(lambda: p.hide_phase is None)
        self.assertTrue(p.food.isVisible())
        self.assertEqual(p.food.amount, .6)

    def test_sleeping_and_grooming_can_transition_to_hiding(self):
        p = self.cat
        for state in ('sleep', 'groom', 'pet_loop', 'paw'):
            p.hide_phase = None
            p.clearMask()
            p.position_x = 300
            p.enter_state(state, 1)
            self.hide()
            self.assertEqual(p.hide_phase, 'hidden')

    def test_death_while_hidden_reappears_on_screen(self):
        p = self.cat
        self.hide()
        p.needs.fullness = .001
        p.advance(1)
        self.assertTrue(p.dead)
        self.assertIsNone(p.hide_phase)
        self.assertTrue(p.mask().isEmpty())
        self.assertTrue(QApplication.primaryScreen().availableGeometry().contains(p.geometry()))

    def test_hide_cancels_ball_and_bowl_previews(self):
        p = self.cat
        p.toggle_play()
        p.begin_feeding()
        self.hide()
        self.assertEqual(p.play_toy.phase, 'hidden')
        self.assertEqual(p.food_preview.phase, 'hidden')

    def test_turning_toward_food_does_not_eat_during_hide_transition(self):
        p = self.cat
        p.drop_food(400)
        p.direction = -1
        p.face_and_resume(1, 'lower_head', .75)
        amount = p.food.amount
        self.hide()
        self.assertEqual(p.food.amount, amount)
