import unittest
from PySide6.QtWidgets import QApplication, QWidgetAction
from gameplay import GameCat


class DebugMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_normal_and_debug_menus(self):
        for debug in (False, True):
            p = GameCat(debug=debug)
            p.timer.stop()
            menu = p.build_context_menu()
            labels = [a.text() for a in menu.actions()]
            self.assertTrue(any(isinstance(a, QWidgetAction) for a in menu.actions()))
            for label in ('Pet (click and hold)', 'Play', 'Feed', 'Exit'):
                self.assertIn(label, labels)
            for label in ('Groom', 'Meow', 'Stretch', 'Turn around', 'Use litter tray', 'Take a nap', 'Die (debug)'):
                self.assertEqual(label in labels, debug)
            for prefix in ('Fullness:', 'Attention:', 'Routine targets:'):
                self.assertEqual(any(t.startswith(prefix) for t in labels), debug)
            menu.deleteLater()
            p.dead = True
            menu = p.build_context_menu()
            labels = [a.text() for a in menu.actions() if not a.isSeparator()]
            self.assertEqual(labels, ['Dead', 'Age: 1 day', 'Exit'])
            menu.deleteLater()
            p.close()

    def test_default_is_normal_and_notices_remain_visible(self):
        p = GameCat()
        p.timer.stop()
        self.assertFalse(p.debug)
        p.activity_clock.paused = True
        p.save_error = 'Test warning'
        menu = p.build_context_menu()
        labels = [a.text() for a in menu.actions()]
        self.assertIn('Paused — move mouse to resume', labels)
        self.assertIn('Save warning: Test warning', labels)
        self.assertFalse(next(a for a in menu.actions() if a.text() == 'Play').isEnabled())
        menu.deleteLater()
        p.close()

if __name__ == '__main__':
    unittest.main()
