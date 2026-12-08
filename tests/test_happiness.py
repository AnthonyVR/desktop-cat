import json
from pathlib import Path
import tempfile
import unittest
from PySide6.QtWidgets import QApplication, QMenu
from behaviour import Needs, food_comfort
from gameplay import GameCat
from happiness_meter import add_happiness_meter


class HappinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_examples_and_comfort_curve(self):
        for food, attention, expected in ((50,50,50), (100,0,0), (0,0,0),
                                          (70,50,58.333333), (95,50,65.517241),
                                          (70,75,72.413793), (100,5,9.523810)):
            self.assertAlmostEqual(Needs(food, attention=attention).happiness, expected, places=5)
        for fullness, comfort in ((100,100),(105,94),(100+25/3,90),(110,100/3),(120,25),
                                   (130,20),(140,17.5),(150,15),(175,15)):
            self.assertAlmostEqual(food_comfort(fullness), comfort)
        n = Needs(70, attention=50)
        before = n.happiness
        n.feed(1)
        self.assertGreater(n.happiness, before)
        before = n.happiness
        n.give_attention(10)
        self.assertGreater(n.happiness, before)
        n.advance(60)
        self.assertLess(n.happiness, 2*95*60/155)

    def test_sickness_always_means_less_than_half_happiness(self):
        self.assertAlmostEqual(Needs(110, attention=100).happiness, 50)
        self.assertGreater(Needs(175, attention=50).happiness, 0)
        self.assertGreater(Needs(175, attention=100).happiness,
                           Needs(175, attention=50).happiness)
        self.assertEqual(Needs(175, attention=0).happiness, 0)
        previous = 100
        for step in range(1000, 1751):
            value = Needs(step / 10, attention=100).happiness
            self.assertLessEqual(value, previous)
            if step > 1100:
                self.assertLess(value, 50)
            previous = value
        for boundary in (100, 100+25/3, 110, 120, 130, 150):
            self.assertAlmostEqual(food_comfort(boundary - 1e-7),
                                   food_comfort(boundary + 1e-7), places=5)

    def test_old_placeholder_is_ignored_and_new_saves_recompute(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'state.json'
            p = GameCat(save_path=path)
            p.timer.stop()
            p.needs.fullness = 70
            p.needs.attention = 50
            p.close()
            data = json.loads(path.read_text())
            self.assertNotIn('happiness', data['needs'])
            data['needs']['happiness'] = 5
            path.write_text(json.dumps(data))
            p = GameCat(save_path=path)
            p.timer.stop()
            self.assertAlmostEqual(p.needs.happiness, 2*70*50/120)
            p.close()
            p = GameCat(save_path=path)
            p.timer.stop()
            self.assertAlmostEqual(p.needs.happiness, 2*70*50/120)
            p.close()

    def test_meter_renders_partial_paws_and_updates(self):
        menu = QMenu()
        needs = Needs(50, attention=50)
        meter = add_happiness_meter(menu, needs).defaultWidget()
        half = meter.grab().toImage()
        self.assertIn('2.5', meter.accessibleDescription())
        needs.attention = 0
        meter.refresh()
        empty = meter.grab().toImage()
        self.assertNotEqual(half, empty)
        needs.fullness = needs.attention = 100
        meter.refresh()
        self.assertNotEqual(half, meter.grab().toImage())
        menu.close()

if __name__ == '__main__':
    unittest.main()
