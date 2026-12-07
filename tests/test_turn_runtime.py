"""Check real movement handoffs into and out of the turnaround clip."""
import unittest

from PySide6.QtWidgets import QApplication
from cat import Cat


class TurnRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = Cat()
        self.pet.timer.stop()
        self.pet.sleep_in = self.pet.groom_in = 10000

    def tearDown(self):
        self.pet.close()

    def test_turn_is_stationary_and_commits_direction_after_last_frame(self):
        pet = self.pet
        for size in (60, 120, 400):
            pet.resize(round(size * 1.5), size)
            for direction in (-1, 1):
                with self.subTest(size=size, direction=direction):
                    pet.direction = direction
                    pet.position_x = 100.0
                    pet.position_on_desktop()
                    pet.face_and_resume(-direction, 'walk', 5)
                    frames = set()
                    for _ in range(100):
                        if pet.state != 'turn':
                            break
                        self.assertEqual(pet.direction, direction)
                        self.assertEqual(pet.position_x, 100.0)
                        frames.add(pet.frame_index)
                        self.assertFalse(pet.grab().isNull())
                        pet.advance(.01)
                    self.assertEqual(frames, set(range(8)))
                    self.assertEqual(pet.direction, -direction)
                    self.assertEqual(pet.state, 'walk')
                    self.assertEqual(pet.position_x, 100.0)

    def test_edges_finish_current_gait_before_turning(self):
        pet = self.pet
        area = self.app.primaryScreen().availableGeometry()
        for direction in (-1, 1):
            with self.subTest(direction=direction):
                pet.direction = direction
                edge = area.left() if direction < 0 else area.right() + 1 - pet.width()
                pet.position_x = edge - direction * .1
                pet.enter_state('walk', 10)
                pet.animation_time = .2
                pet.frame_index = 2
                pet.advance(.01)
                self.assertEqual(pet.direction, direction)
                self.assertEqual(pet.state, 'walk')
                self.assertEqual(pet.position_x, edge)
                for _ in range(100):
                    pet.advance(.01)
                    if pet.state == 'turn':
                        break
                    self.assertEqual(pet.direction, direction)
                self.assertEqual(pet.state, 'turn')
                self.assertEqual(pet.direction, direction)
                self.assertEqual(pet.frame_index, 0)

    def test_turn_requested_while_seated_stands_up_first(self):
        pet = self.pet
        pet.enter_state('idle', 5)
        pet.request_action('turn')
        pet.advance(.01)
        self.assertEqual(pet.state, 'stand_up')
        for _ in range(100):
            pet.advance(.01)
            if pet.state == 'turn':
                break
        self.assertEqual(pet.state, 'turn')
        self.assertEqual(pet.direction, 1)

    def test_replacing_food_mid_turn_never_eats_at_stale_target(self):
        pet = self.pet
        pet.position_x = 300
        pet.direction = 1
        pet.drop_food(160)
        pet.start_food_walk()
        self.assertEqual(pet.state, 'turn')
        pet.advance(.3)
        pet.drop_food(650)
        for _ in range(1800):
            pet.advance(.01)
            if pet.state == 'eat':
                break
        self.assertEqual(pet.state, 'eat')
        self.assertAlmostEqual(pet.position_x + pet.mouth_offset(pet.direction), pet.food_x, places=5)


if __name__ == '__main__':
    unittest.main()
