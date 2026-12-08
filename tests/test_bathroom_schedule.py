import json
from pathlib import Path
import tempfile
import unittest
from PySide6.QtWidgets import QApplication
from gameplay import GameCat


class BathroomScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_timer_persists_pauses_and_migrates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            cat = GameCat(save_path=path)
            cat.timer.stop()
            self.assertTrue(7200 <= cat.bathroom_remaining <= 14400)
            cat.bathroom_remaining = 100
            cat.advance(10)
            self.assertEqual(cat.bathroom_remaining, 90)
            cat.activity_clock.paused = True
            cat.advance(50)
            self.assertEqual(cat.bathroom_remaining, 90)
            cat.close()
            cat = GameCat(save_path=path)
            cat.timer.stop()
            self.assertEqual(cat.bathroom_remaining, 90)
            cat.close()
            data = json.loads(path.read_text())
            del data['bathroom_remaining']
            path.write_text(json.dumps(data))
            cat = GameCat(save_path=path)
            cat.timer.stop()
            self.assertIsNone(cat.save_error)
            self.assertTrue(7200 <= cat.bathroom_remaining <= 14400)
            cat.close()

    def test_due_visit_waits_then_plays_once_and_resumes(self):
        cat = GameCat()
        cat.timer.stop()
        try:
            cat.needs.fullness = cat.needs.attention = 100
            cat.bathroom_remaining = 0
            cat.activity = 'sleep'
            cat.activity_remaining = 900
            cat.enter_state('sleep', 900)
            cat.advance(.1)
            self.assertEqual(cat.state, 'sleep')
            self.assertIsNone(cat.pending_action)
            for state in ('groom', 'eat', 'pet_loop', 'paw'):
                cat.enter_state(state, 10)
                cat.advance(.01)
                self.assertNotEqual(cat.pending_action, 'bathroom')
            cat.pet_held = cat.playing = False
            cat.activity = 'walk'
            cat.activity_remaining = 60
            cat.enter_state('walk', 60)
            for _ in range(100):
                cat.advance(.02)
                if cat.state == 'bathroom':
                    break
            self.assertEqual(cat.state, 'bathroom')
            self.assertTrue(7200 <= cat.bathroom_remaining <= 14400)
            for _ in range(400):
                cat.advance(.02)
            self.assertNotEqual(cat.state, 'bathroom')
            self.assertIsNone(cat.pending_action)
            self.assertEqual(cat.activity, 'walk')
        finally:
            cat.close()
