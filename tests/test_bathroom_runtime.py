import unittest
from PySide6.QtWidgets import QApplication
from cat import Cat
from bathroom_animation import BATHROOM_FRAME_COUNT


class BathroomRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = Cat()
        self.pet.timer.stop()
        self.pet.sleep_in = self.pet.groom_in = 10000

    def tearDown(self):
        self.pet.close()

    def until(self, state):
        for _ in range(5000):
            self.pet.advance(.02)
            if self.pet.state == state:
                return
        self.fail(f'Expected {state}, got {self.pet.state}')

    def test_seated_request_stands_then_finishes_before_food(self):
        p = self.pet
        p.enter_state('idle', 5)
        p.request_action('bathroom')
        p.advance(.01)
        self.assertEqual(p.state, 'stand_up')
        self.until('bathroom')
        x = p.position_x
        p.drop_food(500)
        seen = set()
        while p.state == 'bathroom':
            seen.add(p.frame_index)
            p.advance(.02)
            self.assertEqual(p.position_x, x)
        self.assertEqual(seen, set(range(BATHROOM_FRAME_COUNT)))
        self.until('eat')

    def test_request_after_sleep_uses_wake_and_stretch_first(self):
        p = self.pet
        p.enter_state('sleep', 30)
        p.request_action('bathroom')
        self.assertEqual(p.state, 'wake_up')
        self.until('stretch')
        self.until('bathroom')
        self.until('walk')
        self.assertIsNone(p.pending_action)

    def test_all_frames_render_both_directions_sizes(self):
        p = self.pet
        for size in (60, 120, 400):
            p.resize(round(size * 1.5), size)
            for direction in (-1, 1):
                p.direction = direction
                p.start_action('bathroom')
                for i in range(BATHROOM_FRAME_COUNT):
                    p.frame_index = i
                    self.assertFalse(p.grab().isNull())


if __name__ == '__main__':
    unittest.main()
