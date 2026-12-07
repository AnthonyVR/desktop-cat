import unittest

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from cat import Cat


class TransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = Cat()
        self.pet.timer.stop()

    def tearDown(self):
        self.pet.close()

    def test_complete_cycle_both_directions(self):
        for direction in (-1, 1):
            with self.subTest(direction=direction):
                pet = self.pet
                pet.direction = direction
                pet.enter_state('walk', 0.1)
                states = ['walk']
                frames = {'sit_down': [], 'stand_up': []}
                for _ in range(1600):
                    state, x = pet.state, pet.position_x
                    pet.advance(0.01)
                    if state != 'walk':
                        self.assertEqual(pet.position_x, x)
                    if pet.state != states[-1]:
                        states.append(pet.state)
                    if pet.state in frames:
                        sequence = frames[pet.state]
                        if not sequence or sequence[-1] != pet.frame_index:
                            sequence.append(pet.frame_index)
                    if len(states) > 1 and pet.state == 'walk':
                        break
                self.assertEqual(states, ['walk', 'stop', 'sit_down', 'idle', 'stand_up', 'walk'])
                self.assertEqual(frames['sit_down'], list(range(8)))
                self.assertEqual(frames['stand_up'], list(reversed(range(8))))
                self.assertEqual(pet.direction, direction)

    def test_click_preserves_transition(self):
        pet = self.pet
        pet.enter_state('sit_down', .8)
        pet.advance(.25)
        state, frame, remaining = pet.state, pet.frame_index, pet.state_remaining
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
        self.assertEqual((pet.state, pet.frame_index, pet.state_remaining), (state, frame, remaining))
        self.assertIsNone(pet.happy_time)

    def test_seated_click_finishes_happy_reaction_before_leaving(self):
        pet = self.pet
        pet.enter_state('idle', .01)
        x = pet.position_x
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton)
        self.assertEqual(pet.happy_time, 0)
        for i in range(6):
            pet.happy_time = i / 8
            for direction in (-1, 1):
                pet.direction = direction
                self.assertFalse(pet.grab().isNull())
        pet.advance(.125)
        self.assertIsNone(pet.happy_time)
        self.assertEqual(pet.state, 'idle')
        self.assertEqual(pet.position_x, x)
        pet.advance(.6)
        self.assertEqual(pet.state, 'stand_up')

    def test_idle_gestures_do_not_play_during_transitions(self):
        pet = self.pet
        pet.idle_animation.tilt_in = 0
        pet.enter_state('sit_down', .8)
        pet.advance(.2)
        self.assertEqual(pet.idle_animation.frame, 0)
        self.assertFalse(pet.idle_animation.sequence)
        pet.enter_state('idle', 3)
        pet.advance(.2)
        self.assertEqual(pet.idle_animation.frame, 5)

    def test_render_all_states_sizes_and_directions(self):
        pet = self.pet
        for size in (60, 120, 400):
            pet.resize(round(size * 1.5), size)
            for direction in (-1, 1):
                pet.direction = direction
                for state in ('walk', 'stop', 'sit_down', 'idle', 'stand_up'):
                    pet.state = state
                    for index in range(8):
                        pet.frame_index = index
                        pet.idle_animation.frame = index
                        self.assertFalse(pet.grab().isNull())


if __name__ == '__main__':
    unittest.main()
