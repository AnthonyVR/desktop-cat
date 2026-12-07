import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap
from cat import Cat, GROOM_DURATION
from animation_clips import MEOW_CLIP


class MeowingTests(unittest.TestCase):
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
        states = [self.pet.state]
        for _ in range(5000):
            self.pet.advance(.02)
            if self.pet.state != states[-1]:
                states.append(self.pet.state)
            if self.pet.state == state:
                return states
        self.fail(f'Expected {state}, got {states}')

    def test_requests_route_through_correct_pose(self):
        p = self.pet
        for initial in ('walk', 'groom', 'sleep', 'stretch'):
            with self.subTest(initial=initial):
                p.stretch_after_wake = False
                if initial == 'stretch':
                    p.start_action(initial)
                else:
                    p.enter_state(initial, GROOM_DURATION if initial == 'groom' else 30)
                p.request_action('meow')
                states = self.until('meow')
                self.assertEqual(states[-2:], ['idle', 'meow'])
                if initial in ('walk', 'stretch'):
                    self.assertIn('sit_down', states)
                if initial == 'sleep':
                    self.assertIn('wake_up', states)
                self.assertIsNone(p.pending_action)

    def test_finishes_all_frames_before_food_and_standing(self):
        p = self.pet
        for direction in (-1, 1):
            p.food_x = None
            p.food.hide()
            p.direction = direction
            p.enter_state('idle', 5)
            p.request_action('meow')
            self.until('meow')
            x = p.position_x
            p.drop_food(500)
            frames = []
            while p.state == 'meow':
                if not frames or frames[-1] != p.frame_index:
                    frames.append(p.frame_index)
                p.advance(.02)
                self.assertEqual(p.position_x, x)
            self.assertEqual(frames, list(range(8)))
            self.assertEqual(p.state, 'idle')
            self.assertEqual(p.direction, direction)
            states = self.until('eat')
            self.assertIn('stand_up', states)

    def test_nap_and_other_actions_wait_for_closed_mouth(self):
        p = self.pet
        p.enter_state('idle', 5)
        p.request_action('meow')
        self.until('meow')
        p.advance(.3)
        p.request_action('meow')
        self.assertIsNone(p.pending_action)
        p.request_sleep()
        self.assertEqual(p.state, 'meow')
        self.assertEqual(self.until('lie_down'), ['meow', 'idle', 'lie_down'])
        p.enter_state('idle', 5)
        p.sleep_in = 10000
        p.request_action('meow')
        self.until('meow')
        p.request_action('stretch')
        self.assertEqual(self.until('stretch'), ['meow', 'idle', 'stand_up', 'stretch'])

    def test_no_automatic_meows(self):
        p = self.pet
        for _ in range(4000):
            p.advance(.05)
            self.assertNotEqual(p.state, 'meow')

    def test_exact_seated_endpoints_and_rendering(self):
        p = self.pet
        reference = QPixmap('assets/reference/seated-neutral.png').toImage()
        self.assertEqual(p.action_frames['meow'][0].toImage(), reference)
        self.assertEqual(p.action_frames['meow'][-1].toImage(), reference)
        self.assertEqual(MEOW_CLIP.entry_pose, 'seated')
        self.assertEqual(MEOW_CLIP.exit_pose, 'seated')
        for size in (60, 120, 400):
            p.resize(round(size * 1.5), size)
            for direction in (-1, 1):
                p.direction = direction
                p.start_action('meow')
                for frame in range(8):
                    p.frame_index = frame
                    self.assertFalse(p.grab().isNull())


if __name__ == '__main__':
    unittest.main()
