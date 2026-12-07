import unittest
from PySide6.QtWidgets import QApplication
from play_toy import PlayToy


class BallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_release_samples_cursor_then_falls_and_stays_on_ground(self):
        ball = PlayToy()
        try:
            ball.launch((100, 100))
            ball.advance(2.9, (200, 100))
            self.assertEqual(ball.phase, 'aiming')
            ball.advance(.1, (300, 100))
            self.assertEqual(ball.phase, 'falling')
            self.assertEqual(ball.center_x, 300)
            start_y = ball.center_y
            ball.advance(.1, (500, 300))
            self.assertEqual(ball.center_x, 300)
            self.assertGreater(ball.center_y, start_y)
            ball.advance(10, (500, 300))
            self.assertEqual(ball.phase, 'landed')
            self.assertEqual(ball.geometry().bottom(), self.app.primaryScreen().availableGeometry().bottom())
            landed = ball.pos()
            ball.advance(10, (100, 100))
            self.assertEqual(ball.pos(), landed)
            ball.cancel()
            ball.advance(10, (100, 100))
            self.assertFalse(ball.isVisible())
        finally:
            ball.close()
