import json
import random
from pathlib import Path
import tempfile
import unittest
from behaviour import Needs, ActivityClock, SaveStore, ActivitySchedule, meow_rate, activity_shares, nap_duration


class BehaviourTests(unittest.TestCase):
    def test_rate_and_activity_boundaries(self):
        for fullness, rate in ((61, 0), (60, .5), (50, .5), (49.99, 1), (40, 1),
                               (39.99, 3), (30, 3), (29.99, 15), (20, 15), (19.99, 60),
                               (10, 60), (9.99, 180), (5, 180), (4.99, None), (0, None)):
            self.assertEqual(meow_rate(fullness), rate)
        for fullness, sleeping in ((130,0),(120.01,0),(120,.65),(100,.65),(80,.65),(79.99,.6),(60,.6),
                                   (59.99,.6),(40,.6),(39.99,.4),(30,.4),
                                   (29.99,.2),(20,.2),(19.99,0),(5,0)):
            shares = activity_shares(fullness)
            self.assertEqual(shares['sleep'], sleeping)
            self.assertEqual(shares['groom'], .1 if 40 <= fullness <= 120 else 0)
            self.assertAlmostEqual(sum(shares.values()), 1)

    def test_hunger_and_meow_progress_independent_of_tick_size(self):
        a, b = Needs(65, attention=100), Needs(65, attention=100)
        a.advance(7200)
        for _ in range(7200):
            b.advance(1)
        self.assertAlmostEqual(a.fullness, 45)
        self.assertAlmostEqual(a.fullness, b.fullness, places=7)
        self.assertAlmostEqual(a.meow_progress, b.meow_progress, places=7)
        a.feed(1)
        self.assertEqual(a.fullness, 70)
        self.assertEqual(a.meow_progress, 0)
        a.feed(2)
        self.assertEqual(a.fullness, 120)
        a.advance(100000)
        self.assertEqual(a.fullness, 0)
        self.assertTrue(a.meow_due)

    def test_sickness_meows_thresholds_jitter_and_tick_independence(self):
        for fullness, rate in ((120, 0), (120.01, 12), (130, 12),
                               (130.01, 30), (140, 30), (140.01, 60)):
            self.assertEqual(meow_rate(fullness), rate)
        for factor in (.8, 1.2):
            n = Needs(125, sickness_meow_factor=factor)
            n.advance(300 * factor - 1)
            self.assertFalse(n.meow_due)
            n.advance(1.01)
            self.assertTrue(n.meow_due)
            n.acknowledge_meow(random.Random(4))
            self.assertEqual(n.meow_progress, 0)
            self.assertTrue(.8 <= n.sickness_meow_factor <= 1.2)
        a, b = Needs(131), Needs(131)
        a.advance(8000)
        for _ in range(8000):
            b.advance(1)
        self.assertAlmostEqual(a.fullness, b.fullness)
        self.assertEqual(a.meow_progress, b.meow_progress)

    def test_clock_pause_resume_and_suspend(self):
        clock = ActivityClock(0, (0, 0))
        total = 0
        for second in range(1, 702):
            dt, _ = clock.sample(second, (0, 0))
            total += dt
        self.assertEqual(total, 600)
        self.assertTrue(clock.paused)
        self.assertEqual(clock.sample(702, (1, 0))[0], 0)
        self.assertFalse(clock.paused)
        self.assertEqual(clock.sample(703, (1, 0))[0], 1)
        self.assertEqual(clock.sample(10000, (1, 0))[0], 0)
        self.assertTrue(clock.paused)
        self.assertEqual(clock.sample(10001, (2, 0))[0], 0)

    def test_actual_time_budgets_and_grooming_limits(self):
        for fullness in (120, 100, 80, 60, 40, 30, 20, 10):
            schedule = ActivitySchedule()
            rng = random.Random(12)
            totals = {n: 0 for n in ('sleep', 'walk', 'groom', 'idle')}
            streak = 0
            for _ in range(5000):
                cooldown = schedule.groom_cooldown
                name, duration = schedule.choose(fullness, rng)
                if name == 'groom':
                    self.assertEqual(cooldown, 0)
                    self.assertGreaterEqual(duration, 10)
                    self.assertLessEqual(duration, 20)
                    streak += 1
                    self.assertLessEqual(streak, 2)
                else:
                    streak = 0
                schedule.record(name, duration, fullness)
                schedule.advance(duration)
                if name == 'groom':
                    schedule.finish_groom()
                totals[name] += duration
            total = sum(totals.values())
            for name, target in activity_shares(fullness).items():
                self.assertAlmostEqual(totals[name] / total, target, delta=.005)


    def test_random_nap_ranges_at_each_boundary(self):
        for fullness, low, high in ((110,1200,2400),(80,1200,2400),
                                   (79.99,600,1500),(60,600,1500),
                                   (59.99,300,900),(40,300,900),
                                   (39.99,180,480),(30,180,480),
                                   (29.99,60,300),(20,60,300)):
            rng = random.Random(12)
            naps = [nap_duration(fullness, rng) for _ in range(50)]
            self.assertTrue(all(low <= value <= high for value in naps))
            self.assertGreater(len(set(naps)), 1)
            replay = random.Random(12)
            self.assertEqual(naps, [nap_duration(fullness, replay) for _ in naps])
            name, duration = ActivitySchedule().choose(fullness, random.Random(12))
            self.assertEqual(name, 'sleep')
            self.assertEqual(duration, naps[0])
        for fullness in (150, 120.01, 19.99, 10, 5, 0):
            self.assertIsNone(nap_duration(fullness))
            self.assertNotEqual(ActivitySchedule().choose(fullness)[0], 'sleep')

    def test_cooldown_and_balances_survive_snapshot(self):
        s = ActivitySchedule()
        s.record('groom', 20, 80)
        s.finish_groom()
        s.finish_groom()
        restored = ActivitySchedule(s.snapshot())
        self.assertEqual(restored.snapshot(), s.snapshot())
        self.assertEqual(restored.groom_cooldown, 60)
        restored.advance(59)
        self.assertNotEqual(restored.choose(80)[0], 'groom')
        restored.advance(1)
        self.assertEqual(restored.groom_cooldown, 0)

    def test_invalid_save_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            path.write_text('{broken')
            store = SaveStore(path)
            self.assertIsNone(store.load())
            self.assertEqual(len(list(Path(directory).glob('*.invalid-*'))), 1)
            self.assertIsNotNone(store.error)


if __name__ == '__main__':
    unittest.main()
