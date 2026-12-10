import json
from pathlib import Path
import tempfile
import unittest
from PySide6.QtWidgets import QApplication, QMenu
from behaviour import Needs, food_comfort
from gameplay import GameCat
from happiness_meter import add_attention_meter


class HappinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_examples_and_comfort_curve(self):
        for food, attention, expected in ((50,50,52.631579), (100,0,0), (0,0,0),
                                          (70,50,60.869565), (95,50,66.666667),
                                          (70,75,76.363636), (100,5,9.523810)):
            self.assertAlmostEqual(Needs(food, attention=attention).happiness, expected, places=5)
        for fullness, comfort in ((90,100),(100,100),(105,100),(100+25/3,100),(110,100),(120,25),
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
        self.assertLess(n.happiness, 2*100*60/160)

    def test_comfort_plateau_and_gradual_overfeeding_penalty(self):
        self.assertAlmostEqual(Needs(110, attention=100).happiness, 100)
        self.assertGreater(Needs(175, attention=50).happiness, 0)
        self.assertGreater(Needs(175, attention=100).happiness,
                           Needs(175, attention=50).happiness)
        self.assertEqual(Needs(175, attention=0).happiness, 0)
        for fullness in (90, 95, 100, 105, 110):
            self.assertEqual(Needs(fullness, attention=100).happiness, 100)
            self.assertLess(Needs(fullness, attention=50).happiness, 100)
        previous = 100
        for step in range(1000, 1751):
            value = Needs(step / 10, attention=100).happiness
            self.assertLessEqual(value, previous)
            if step >= 1200:
                self.assertLess(value, 50)
            previous = value
        for boundary in (90, 110, 120, 130, 150):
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
            self.assertAlmostEqual(p.needs.happiness, 2*(70/90*100)*50/(70/90*100+50))
            p.close()
            p = GameCat(save_path=path)
            p.timer.stop()
            self.assertAlmostEqual(p.needs.happiness, 2*(70/90*100)*50/(70/90*100+50))
            p.close()

    def test_meter_renders_partial_paws_and_updates(self):
        menu = QMenu()
        needs = Needs(45, attention=50)
        meter = add_attention_meter(menu, needs).defaultWidget()
        half = meter.grab().toImage()
        self.assertIn('2.5', meter.accessibleDescription())
        self.assertEqual(meter.accessibleName(), 'Attention')
        self.assertEqual(meter.toolTip(), 'Attention: 50.0%')
        needs.fullness = 0
        meter.refresh()
        self.assertEqual(half, meter.grab().toImage())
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
