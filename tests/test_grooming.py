import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from cat import Cat, GROOM_SEQUENCE


class GroomingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = Cat()
        self.pet.timer.stop()

    def tearDown(self):
        self.pet.close()

    def until(self, state):
        for _ in range(5000):
            self.pet.advance(.02)
            if self.pet.state == state:
                return
        self.fail(f'Expected {state}, stuck in {self.pet.state}')

    def test_auto_groom_finishes_once_with_no_movement(self):
        p = self.pet
        for direction in (-1, 1):
            p.direction = direction
            p.enter_state('idle', 4)
            p.sleep_in = 100
            p.groom_in = 0
            self.until('groom')
            frames = []
            x = p.position_x
            while p.state == 'groom':
                if not frames or frames[-1] != p.frame_index:
                    frames.append(p.frame_index)
                p.advance(.02)
                self.assertEqual(p.position_x, x)
            self.assertEqual(frames, [frame for frame, _ in GROOM_SEQUENCE])
            self.assertEqual(p.state, 'idle')
            self.assertEqual(p.direction, direction)
            self.assertGreater(p.groom_in, 0)
            self.assertEqual(p.groom_frames[0].toImage(), p.groom_frames[7].toImage())
            self.assertEqual(p.groom_frames[0].toImage(), p.sleep_frames[0].toImage())

    def test_manual_groom_routes_from_walking_and_sleep(self):
        p = self.pet
        for state in ('walk', 'sleep'):
            p.enter_state(state, 30)
            p.request_groom()
            self.until('idle')
            self.until('groom')
            self.assertFalse(p.groom_requested)

    def test_food_and_click_do_not_cut_off_raised_paw(self):
        p = self.pet
        p.enter_state('idle', 5)
        p.request_groom()
        self.until('groom')
        p.advance(.5)
        frame = p.frame_index
        QTest.mouseClick(p, Qt.MouseButton.LeftButton)
        p.drop_food(500)
        p.request_groom()  # Repeated requests do not make a perpetual loop.
        self.assertEqual(p.state, 'groom')
        self.assertEqual(p.frame_index, frame)
        self.assertIsNone(p.happy_time)
        self.until('idle')
        self.until('stand_up')
        self.until('eat')

    def test_nap_waits_for_grooming_to_finish(self):
        p = self.pet
        p.enter_state('idle', 5)
        p.request_groom()
        self.until('groom')
        p.request_sleep()
        self.assertEqual(p.state, 'groom')
        self.until('idle')
        self.until('lie_down')

    def test_render_groom_all_sizes_and_directions(self):
        p = self.pet
        p.state = 'groom'
        for size in (60, 120, 400):
            p.resize(round(size * 1.5), size)
            for direction in (-1, 1):
                p.direction = direction
                for i in range(8):
                    p.frame_index = i
                    self.assertFalse(p.grab().isNull())


if __name__ == '__main__':
    unittest.main()
