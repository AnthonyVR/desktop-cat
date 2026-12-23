import json
from pathlib import Path
import tempfile
import unittest

from PySide6.QtWidgets import QApplication
from behaviour import Needs, SaveStore, attention_meow_rate, activity_shares, ActivitySchedule
from gameplay import GameCat


class AttentionRulesTests(unittest.TestCase):
    def test_attention_decay_bounds_and_highest_meow_rate(self):
        n = Needs(100)
        self.assertEqual(n.attention, 60)
        n.advance(1800)
        self.assertAlmostEqual(n.attention, 55)
        n.give_attention(100)
        self.assertEqual(n.attention, 100)
        n.advance(72000)
        self.assertEqual(n.attention, 0)
        for attention, rate in ((100, 0), (70, 0), (69.9, 1), (60, 1),
                                (59.9, 3), (50, 3), (40, 6), (30, 12),
                                (20, 24), (10, 36), (5, 60), (4.9, None), (0, None)):
            self.assertEqual(attention_meow_rate(attention), rate)
        for fullness, attention, expected in ((25, 25, 24), (15, 25, 60),
                                               (115, 25, 24), (135, 25, 30), (145, 25, 60),
                                               (100, 4, None), (4, 100, None)):
            self.assertEqual(Needs(fullness, attention=attention).vocal_rate(), expected)

    def test_threshold_crossing_is_independent_of_tick_size(self):
        a, b = Needs(40.4, attention=30.2), Needs(40.4, attention=30.2)
        a.advance(120)
        for _ in range(1200):
            b.advance(.1)
        self.assertAlmostEqual(a.attention, b.attention)
        self.assertAlmostEqual(a.meow_progress, b.meow_progress)
        self.assertAlmostEqual(a.meow_progress, (72 * 12 + 48 * 24) / 3600)

    def test_care_for_one_need_does_not_silence_the_other(self):
        n = Needs(2, attention=2)
        n.feed(3)
        self.assertTrue(n.meow_due)
        n.give_attention(70)
        self.assertFalse(n.meow_due)
        n.fullness = 2
        n.give_attention(10)
        self.assertTrue(n.meow_due)


class AttentionGameplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = GameCat()
        self.pet.timer.stop()
        self.pet.needs.fullness = 100

    def tearDown(self):
        self.pet.close()

    def until(self, condition):
        for _ in range(5000):
            self.pet.advance(.02)
            if condition():
                return
        self.fail(f'Timed out in {self.pet.state}')

    def test_menu_pets_reward_only_completed_animation_and_can_repeat(self):
        p = self.pet
        p.needs.advance = lambda dt: None
        for expected in (80, 100):
            p.request_action('pet_once')
            self.until(lambda: p.state == 'pet_once')
            self.assertEqual(p.needs.attention, expected - 20)
            self.until(lambda: p.state == 'idle')
            self.assertEqual(p.needs.attention, expected)
        p.request_action('pet_once')
        self.until(lambda: p.state == 'pet_once')
        p.activity_clock.paused = True
        for _ in range(200):
            p.advance(.02)
        self.assertEqual(p.needs.attention, 100)

    def test_six_seconds_of_actual_petting_earns_twenty_five_after_finish(self):
        p = self.pet
        p.needs.advance = lambda dt: None
        p.begin_petting()
        self.until(lambda: p.state == 'pet_start')
        for _ in range(300):
            p.advance(.02)
        self.assertEqual(p.needs.attention, 60)
        p.pet_held = False
        self.until(lambda: p.state == 'idle')
        self.assertEqual(p.needs.attention, 85)
        p.advance(1)
        self.assertEqual(p.needs.attention, 85)

    def test_completed_play_rewards_forty_but_cancellation_does_not(self):
        p = self.pet
        p.needs.advance = lambda dt: None
        p.cursor_position = lambda: (400, 100)
        p.toggle_play()
        self.until(lambda: p.state == 'paw')
        self.assertEqual(p.needs.attention, 60)
        self.until(lambda: not p.playing)
        self.assertEqual(p.needs.attention, 100)
        p.toggle_play()
        self.until(lambda: p.state == 'paw')
        p.toggle_play()
        self.until(lambda: p.state != 'paw')
        self.assertEqual(p.needs.attention, 100)

    def test_attention_pauses_persists_and_old_saves_start_at_sixty(self):
        p = self.pet
        p.needs.attention = 42
        p.activity_clock.paused = True
        p.advance(60)
        self.assertEqual(p.needs.attention, 42)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            p.store = SaveStore(path)
            p.save_game()
            restored = GameCat(save_path=path)
            restored.timer.stop()
            self.assertEqual(restored.needs.attention, 42)
            restored.close()
            data = json.loads(path.read_text())
            del data['needs']['attention']
            path.write_text(json.dumps(data))
            restored = GameCat(save_path=path)
            restored.timer.stop()
            self.assertEqual(restored.needs.attention, 60)
            restored.close()
            data = json.loads(path.read_text())
            data['needs']['attention'] = 101
            path.write_text(json.dumps(data))
            self.assertIsNone(SaveStore(path).load())
            p.store = None

    def test_unhappy_cat_cannot_groom_even_after_a_meal(self):
        p = self.pet
        p.needs.advance = lambda dt: None
        self.assertEqual(activity_shares(100, 50)['groom'], .1)
        self.assertEqual(activity_shares(100, 49)['groom'], 0)
        schedule = ActivitySchedule()
        schedule.balance['groom'] = 1000
        self.assertNotEqual(schedule.choose(100, attention=49)[0], 'groom')
        p.needs.attention = 50
        p.request_groom()
        self.until(lambda: p.state == 'groom')
        p.needs.attention = 49
        self.until(lambda: p.state != 'groom')
        self.assertNotEqual(p.activity, 'groom')
        p.request_groom()
        self.assertNotEqual(p.activity, 'groom')
        p.needs.fullness = 60
        p.drop_food(500)
        self.until(lambda: p.state == 'eat')
        self.until(lambda: p.state == 'raise_head')
        self.assertFalse(p.post_meal_groom)
        self.assertNotEqual(p.activity, 'groom')

    def test_loneliness_uses_droopy_poses_without_sickness_or_play_refusal(self):
        p = self.pet
        p.enter_state('idle', 50)
        p.needs.attention = 50
        normal = p.grab().toImage()
        p.needs.attention = 40
        self.assertGreater(p.needs.happiness, 50)
        self.assertEqual(normal, p.grab().toImage())
        p.needs.attention = 30
        self.assertLess(p.needs.happiness, 50)
        lonely = p.grab().toImage()
        self.assertNotEqual(normal, lonely)
        p.needs.fullness = 121
        sick = p.grab().toImage()
        self.assertNotEqual(lonely, sick)
        p.needs.fullness = 100
        p.needs.attention = 2
        self.until(lambda: p.state == 'meow')
        self.assertFalse(p.vomit_pending)
        p.toggle_play()
        self.assertTrue(p.playing)


if __name__ == '__main__':
    unittest.main()
