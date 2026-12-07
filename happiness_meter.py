"""A theme-aware, partially filled paw rating for the context menu."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette
from PySide6.QtWidgets import QWidget, QWidgetAction, QSizePolicy


class HappinessMeter(QWidget):
    def __init__(self, needs, parent=None):
        super().__init__(parent)
        self.needs = needs
        self.setMinimumWidth(180)
        self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName('Happiness')
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(250)
        self.refresh()

    def refresh(self):
        self.setToolTip(f'Happiness: {self.needs.happiness:.1f}%')
        self.setAccessibleDescription(f'{self.needs.happiness / 20:.1f} out of five paws')
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        painter.drawText(QRectF(0, 5, self.width(), 22), Qt.AlignmentFlag.AlignCenter, 'Happiness')
        happiness = max(0, min(100, self.needs.happiness))
        # Keep low happiness in warning colors; yellow starts at 70%.
        stops = ((0, '#d83b36'), (50, '#e96925'),
                 (70, '#d8b526'), (100, '#36ae48'))
        color = QColor(stops[-1][1])
        for (lo, start), (hi, end) in zip(stops, stops[1:]):
            if happiness <= hi:
                a, b = QColor(start), QColor(end)
                t = (happiness - lo) / (hi - lo)
                color = QColor(*(round(x + (y - x) * t) for x, y in
                                 zip(a.getRgb()[:3], b.getRgb()[:3])))
                break
        for index in range(5):
            painter.save()
            painter.translate((self.width() - (4 * 19 + 35 * .48)) / 2 + index * 19, 31)
            painter.scale(.48, .48)
            path = QPainterPath()
            path.addEllipse(QRectF(7, 14, 20, 15))
            for x, y, w, h in ((0, 8, 8, 10), (7, 0, 9, 12),
                               (18, 0, 9, 12), (27, 8, 8, 10)):
                path.addEllipse(QRectF(x, y, w, h))
            empty = QColor(color)
            empty.setAlpha(65)
            painter.fillPath(path, empty)
            fraction = max(0, min(1, self.needs.happiness / 20 - index))
            painter.setClipRect(QRectF(0, 0, 35 * fraction, 30))
            painter.fillPath(path, color)
            painter.restore()


def add_happiness_meter(menu, needs):
    action = QWidgetAction(menu)
    action.setDefaultWidget(HappinessMeter(needs, menu))
    menu.addAction(action)
    return action
