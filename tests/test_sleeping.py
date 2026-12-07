import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from cat import Cat, SLEEP_TRANSITION_DURATION


class SleepingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = Cat()
        self.pet.timer.stop()

    def tearDown(self):
        self.pet.close()

    def until(self, target, limit=5000):
        for _ in range(limit):
            self.pet.advance(.02)
            if self.pet.state == target:
                return
        self.fail(f'Expected {target}, stuck in {self.pet.state}')

    def test_natural_nap_and_wake_use_all_frames_without_moving(self):
        p = self.pet
        for direction in (-1, 1):
            p.direction = direction
            p.stretch_after_wake = False
            p.enter_state('idle', .01)
            p.sleep_in = 0
            self.until('lie_down')
            x = p.position_x
            forward, backward = [], []
            for _ in range(3000):
                if p.state in ('lie_down', 'wake_up'):
                    frames = forward if p.state == 'lie_down' else backward
                    if not frames or frames[-1] != p.frame_index:
                        frames.append(p.frame_index)
                p.advance(.02)
                self.assertEqual(p.position_x, x)
                if p.state == 'idle':
                    break
            self.assertEqual(p.state, 'idle')
            self.assertEqual(forward, list(range(8)))
            self.assertEqual(backward, list(range(7, -1, -1)))
            self.assertEqual(p.direction, direction)
            self.assertGreater(p.sleep_in, 0)

    def test_click_during_settling_waits_for_matching_endpoint(self):
        p = self.pet
        p.enter_state('lie_down', SLEEP_TRANSITION_DURATION)
        p.advance(.4)
        frame = p.frame_index
        QTest.mouseClick(p, Qt.MouseButton.LeftButton)
        self.assertEqual(p.state, 'lie_down')
        self.assertEqual(p.frame_index, frame)
        self.until('wake_up')
        self.assertEqual(p.frame_index, 7)
        self.until('idle')
        p.enter_state('sleep', 30)
        QTest.mouseClick(p, Qt.MouseButton.LeftButton)
        self.assertEqual(p.state, 'wake_up')
        self.assertIsNone(p.happy_time)

    def test_food_wakes_through_sitting_and_standing_before_walking(self):
        p = self.pet
        for start in ('lie_down', 'sleep'):
            p.food_x = None
            p.enter_state(start, SLEEP_TRANSITION_DURATION if start == 'lie_down' else 30)
            p.drop_food(600)
            states = [p.state]
            for _ in range(3000):
                p.advance(.02)
                if p.state != states[-1]:
                    states.append(p.state)
                if p.state == 'eat':
                    break
            self.assertEqual(states[:5],
                             [start, 'wake_up', 'idle', 'stand_up', 'stretch'])
            self.assertIn('walk_to_food', states[5:])
            self.assertEqual(p.state, 'eat')

    def test_menu_nap_routes_from_walking_and_renders_all_sizes(self):
        p = self.pet
        p.request_sleep()
        self.until('sleep')
        for size in (60, 120, 400):
            p.resize(round(size * 1.5), size)
            for direction in (-1, 1):
                p.direction = direction
                for state in ('lie_down', 'sleep', 'wake_up'):
                    p.state = state
                    for frame in range(8):
                        p.frame_index = frame
                        self.assertFalse(p.grab().isNull())


if __name__ == '__main__':
    unittest.main()
