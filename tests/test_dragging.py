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
        self.assertEqual(self.cat.drop_rest_remaining, 0)

    def test_drop_sits_for_three_minutes_then_resumes(self):
        attention = self.cat.needs.attention
        self.drag_and_drop()
        self.assertFalse(self.cat.pet_reward_active)
        self.assertLessEqual(self.cat.needs.attention, attention)
        ground = QApplication.primaryScreen().availableGeometry().bottom() + 1
        self.assertEqual(self.cat.y() + self.cat.height(), ground)
        location = self.cat.pos()
        for _ in range(179):
            self.cat.advance(1)
        self.assertEqual(self.cat.state, 'idle')
        self.assertEqual(self.cat.pos(), location)
        self.assertAlmostEqual(self.cat.drop_rest_remaining, 1)
        self.cat.advance(1)
        self.cat.advance(.02)
        self.assertEqual(self.cat.drop_rest_remaining, 0)
        self.assertIsNotNone(self.cat.activity)

    def test_pause_does_not_spend_seated_time(self):
        self.drag_and_drop()
        self.cat.activity_clock.paused = True
        self.cat.advance(20)
        self.assertEqual(self.cat.drop_rest_remaining, 180)
        self.cat.activity_clock.paused = False
        self.cat.advance(1)
        self.assertEqual(self.cat.state, 'idle')
        self.assertEqual(self.cat.drop_rest_remaining, 179)

    def test_new_play_request_ends_seated_wait(self):
        self.drag_and_drop()
        self.cat.toggle_play()
        self.assertEqual(self.cat.drop_rest_remaining, 0)
