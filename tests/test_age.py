from datetime import date
import json
from pathlib import Path
import tempfile
import unittest

from PySide6.QtWidgets import QApplication
from gameplay import GameCat


class AgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'state.json'
        self.day = date(2026, 12, 8)
        self.cat = self.open_cat()

    def open_cat(self):
        cat = GameCat(save_path=self.path, today=lambda: self.day)
        cat.timer.stop()
        return cat

    def tearDown(self):
        self.cat.close()
        self.directory.cleanup()

    def test_restarts_count_dates_not_elapsed_days(self):
        self.assertEqual(self.cat.age_days, 1)
        self.cat.close()
        self.cat = self.open_cat()
        self.assertEqual(self.cat.age_days, 1)
        self.cat.close()
        self.day = date(2026, 12, 16)
        self.cat = self.open_cat()
        self.assertEqual(self.cat.age_days, 2)
        self.day = date(2026, 12, 8)
        self.cat.advance(.02)
        self.assertEqual(self.cat.age_days, 2)
        self.assertEqual(self.cat.store.load()['active_dates'], ['2026-12-08', '2026-12-16'])

    def test_midnight_waits_for_activity_hidden_counts_and_death_stops_age(self):
        p = self.cat
        p.activity_clock.paused = True
        self.day = date(2026, 12, 9)
        p.advance(60)
        self.assertEqual(p.age_days, 1)
        p.activity_clock.paused = False
        p.advance(0)
        self.assertEqual(p.age_days, 1)
        p.hide_phase = 'hidden'
        p.advance(.02)
        self.assertEqual(p.age_days, 2)
        self.assertEqual(len(p.store.load()['active_dates']), 2)
        menu = p.build_context_menu()
        self.assertIn('Age: 2 days', [a.text() for a in menu.actions()])
        menu.close()
        p.die(animate=False)
        self.day = date(2026, 12, 10)
        p.advance(60)
        self.assertEqual(p.age_days, 2)
        p.close()
        self.cat = self.open_cat()
        self.assertTrue(self.cat.dead)
        self.assertEqual(self.cat.age_days, 2)

    def test_old_saves_start_at_one_without_changing_needs(self):
        self.cat.needs.fullness = 73
        self.cat.needs.attention = 82
        self.cat.close()
        data = json.loads(self.path.read_text())
        del data['active_dates']
        self.path.write_text(json.dumps(data))
        self.cat = self.open_cat()
        self.assertIsNone(self.cat.save_error)
        self.assertEqual(self.cat.age_days, 1)
        self.assertEqual(self.cat.needs.fullness, 73)
        self.assertEqual(self.cat.needs.attention, 82)
        menu = self.cat.build_context_menu()
        self.assertIn('Age: 1 day', [a.text() for a in menu.actions()])
        menu.close()
