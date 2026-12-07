import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPixmap, QColor
from sickness_color import green_white_fur


class SicknessColorTests(unittest.TestCase):
    def test_only_light_neutral_fur_changes_and_alpha_is_preserved(self):
        app = QApplication.instance() or QApplication([])
        source = QImage(4, 1, QImage.Format.Format_RGBA8888)
        colors = ((245, 240, 235, 255), (45, 40, 35, 255),
                  (240, 150, 160, 255), (245, 240, 235, 80))
        for x, color in enumerate(colors):
            source.setPixelColor(x, 0, QColor(*color))
        result = green_white_fur(QPixmap.fromImage(source)).toImage()
        self.assertEqual(result.size(), source.size())
        for x, color in enumerate(colors):
            self.assertEqual(result.pixelColor(x, 0).alpha(), color[3])
        white = result.pixelColor(0, 0)
        self.assertGreater(white.green(), white.red())
        self.assertGreater(white.green() - white.blue(), 50)
        for x in (1, 2):
            self.assertEqual(result.pixelColor(x, 0), source.pixelColor(x, 0))
