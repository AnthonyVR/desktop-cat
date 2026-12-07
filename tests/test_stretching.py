import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap
from cat import Cat
from animation_clips import STRETCH_CLIP


class StretchingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = Cat()
        self.pet.timer.stop()

    def tearDown(self):
        self.pet.close()

    def until(self, state):
        for _ in range(4000):
            self.pet.advance(.02)
            if self.pet.state == state:
                return
        self.fail(f'Expected {state}, got {self.pet.state}')

    def test_wake_stands_then_stretches_before_walking_both_directions(self):
        p = self.pet
        for direction in (-1, 1):
            p.direction = direction
            p.groom_in = 100
            p.enter_state('sleep', 30)
            p.request_wake()
            states = [p.state]
            x = p.position_x
            for _ in range(500):
                p.advance(.02)
                self.assertEqual(p.position_x, x)
                if states[-1] != p.state:
                    states.append(p.state)
                if p.state == 'walk':
                    break
            self.assertEqual(states, ['wake_up', 'idle', 'stand_up', 'stretch', 'walk'])
            self.assertEqual(p.direction, direction)
            self.assertFalse(p.stretch_after_wake)

    def test_stretch_is_stationary_and_completes_before_food(self):
        p = self.pet
        p.request_action('stretch')
        self.until('stretch')
        x = p.position_x
        p.drop_food(500)
        frames = []
        while p.state == 'stretch':
            if not frames or frames[-1] != p.frame_index:
                frames.append(p.frame_index)
            p.advance(.02)
            self.assertEqual(p.position_x, x)
        self.assertEqual(frames, list(range(8)))
        self.until('eat')

    def test_assets_and_render_at_multiple_sizes(self):
        p = self.pet
        reference = QPixmap('assets/reference/standing-right.png').toImage()
        self.assertEqual(p.action_frames['stretch'][0].toImage(), reference)
        self.assertEqual(p.action_frames['stretch'][-1].toImage(), reference)
        for size in (60, 120, 400):
            p.resize(round(size * 1.5), size)
            for direction in (-1, 1):
                p.direction = direction
                p.start_action('stretch')
                for i in range(8):
                    p.frame_index = i
                    self.assertFalse(p.grab().isNull())
        self.assertEqual(STRETCH_CLIP.frame_at(100), 7)


if __name__ == '__main__':
    unittest.main()
