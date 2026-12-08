import random
import unittest

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

from gameplay import GameCat


class DraggingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.cat = GameCat(rng=random.Random(4))
        self.cat.timer.stop()
        self.cat.needs.fullness = 90
        self.origin = QPointF(self.cat.pos()) + QPointF(30, 30)

    def tearDown(self):
        self.cat.close()

    def mouse(self, kind, delta=QPointF()):
        global_pos = self.origin + delta
        button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
        buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
        event = QMouseEvent(kind, global_pos - QPointF(self.cat.pos()), global_pos,
                            button, buttons, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(self.cat, event)

    def drag_and_drop(self):
        movement = QPointF(0, -2 * max(self.cat.width(), self.cat.height()))
        self.mouse(QEvent.Type.MouseButtonPress)
        self.mouse(QEvent.Type.MouseMove, movement)
        self.assertTrue(self.cat.dragging)
        elevated_y = self.cat.y()
        self.cat.advance(.1)
        self.cat.position_on_desktop()
        self.assertEqual(self.cat.y(), elevated_y)
        self.mouse(QEvent.Type.MouseButtonRelease, movement)

    def test_small_movements_remain_petting(self):
        self.mouse(QEvent.Type.MouseButtonPress)
        self.mouse(QEvent.Type.MouseMove, QPointF(3, 3))
        self.assertFalse(self.cat.dragging)
        self.assertTrue(self.cat.pet_held)
        self.mouse(QEvent.Type.MouseMove, QPointF(60, 30))
        self.assertFalse(self.cat.dragging)
        self.assertTrue(self.cat.pet_held)
        self.mouse(QEvent.Type.MouseButtonRelease, QPointF(3, 3))
        self.assertIsNone(self.cat.drag_resume)

    def test_drop_preserves_sleep_and_remaining_nap(self):
        self.cat.set_activity('sleep', 900)
        self.cat.enter_state('sleep', 900)
        attention = self.cat.needs.attention
        self.drag_and_drop()
        self.assertFalse(self.cat.pet_reward_active)
        self.assertLessEqual(self.cat.needs.attention, attention)
        ground = QApplication.primaryScreen().availableGeometry().bottom() + 1
        self.assertEqual(self.cat.y() + self.cat.height(), ground)
        self.assertEqual(self.cat.state, 'sleep')
        self.assertEqual(self.cat.activity, 'sleep')
        self.assertAlmostEqual(self.cat.activity_remaining, 900)
        self.cat.advance(1)
        self.assertEqual(self.cat.state, 'sleep')
        self.assertAlmostEqual(self.cat.activity_remaining, 899)

    def test_slow_drag_restores_sleep_after_initial_pet_wake(self):
        p = self.cat
        p.set_activity('sleep', 900)
        p.enter_state('sleep', 900)
        self.mouse(QEvent.Type.MouseButtonPress)
        p.advance(.3)
        self.assertNotEqual(p.state, 'sleep')
        self.mouse(QEvent.Type.MouseMove, QPointF(100, -100))
        self.assertEqual(p.state, 'sleep')
        self.assertEqual(p.activity_remaining, 900)
        self.mouse(QEvent.Type.MouseButtonRelease, QPointF(100, -100))
        p.advance(.02)
        self.assertEqual(p.state, 'sleep')

    def test_walk_and_groom_keep_their_session(self):
        p = self.cat
        for state in ('walk', 'groom'):
            p.set_activity(state, 15)
            p.enter_state(state, 15)
            p.animation_time = .2
            p.frame_index = 2
            self.drag_and_drop()
            self.assertEqual(p.state, state)
            self.assertEqual(p.activity, state)
            self.assertEqual(p.activity_remaining, 15)
            self.assertEqual(p.animation_time, .2)
            self.assertEqual(p.frame_index, 2)
            p.advance(.1)
            self.assertEqual(p.state, state)

    def test_dragging_does_not_eat_away_from_the_bowl(self):
        p = self.cat
        p.drop_food(300)
        p.enter_state('eat', 3)
        amount = p.food.amount
        self.drag_and_drop()
        self.assertIn(p.state, ('walk_to_food', 'turn'))
        self.assertEqual(p.food.amount, amount)
