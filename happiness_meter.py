"""A theme-aware, partially filled paw rating for the context menu."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QWidget, QWidgetAction, QSizePolicy
from care_icons import care_icon


class AttentionMeter(QWidget):
    def __init__(self, needs, parent=None):
        super().__init__(parent)
        self.needs = needs
        self.setMinimumWidth(180)
        self.setFixedHeight(56)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName('Attention')
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(250)
        self.refresh()

    def refresh(self):
        self.setToolTip(f'Attention: {self.needs.attention:.1f}%')
        self.setAccessibleDescription(f'{self.needs.attention / 20:.1f} out of five paws')
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        painter.drawText(QRectF(0, 5, self.width(), 22), Qt.AlignmentFlag.AlignCenter, 'Attention')
        attention = max(0, min(100, self.needs.attention))
        # Keep low attention in warning colors; yellow starts at 70%.
        stops = ((0, '#d83b36'), (50, '#e96925'),
                 (70, '#d8b526'), (100, '#36ae48'))
        color = QColor(stops[-1][1])
        for (lo, start), (hi, end) in zip(stops, stops[1:]):
            if attention <= hi:
                a, b = QColor(start), QColor(end)
                t = (attention - lo) / (hi - lo)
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
            fraction = max(0, min(1, self.needs.attention / 20 - index))
            painter.setClipRect(QRectF(0, 0, 35 * fraction, 30))
            painter.fillPath(path, color)
            painter.restore()


def add_attention_meter(menu, needs):
    action = QWidgetAction(menu)
    action.setDefaultWidget(AttentionMeter(needs, menu))
    menu.addAction(action)
    return action


class FullnessMeter(QWidget):
    """Food level on a 0–150% scale with a marked comfortable range."""

    def __init__(self, needs, parent=None):
        super().__init__(parent)
        self.needs = needs
        self.bowl = care_icon('feed')
        self.setMinimumWidth(180)
        self.setFixedHeight(82)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName('Fullness')
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(250)
        self.refresh()

    def refresh(self):
        description = f'{self.needs.fullness:.1f}%'
        self.setToolTip(description)
        self.setAccessibleDescription(description)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        text = self.palette().color(QPalette.ColorRole.WindowText)
        painter.setPen(text)
        painter.drawText(QRectF(0, 0, self.width(), 22), Qt.AlignmentFlag.AlignCenter, 'Fullness')
        ring = QRectF(self.width() / 2 - 23, 28, 46, 46)
        # Qt angles run counterclockwise; a negative sweep fills clockwise.
        start, sweep = 235, -290
        empty = QColor(text)
        empty.setAlpha(35)
        painter.setPen(QPen(empty, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(ring, start * 16, sweep * 16)
        fullness = max(0, self.needs.fullness)
        color = QColor('#d83b36' if fullness > 120 or fullness < 30 else
                       '#de902d' if fullness > 110 or fullness < 60 else
                       '#36ae48' if fullness >= 90 else '#429ba9')
        painter.setPen(QPen(color, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if fullness > 0:
            painter.drawArc(ring, start * 16, round(sweep * 16 * min(fullness, 150) / 150))
        # A slim outer arc marks the comfortable band independently of the fill.
        painter.setPen(QPen(QColor('#36ae48'), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(ring.adjusted(-5, -5, 5, 5),
                        round((start + sweep * 70 / 150) * 16),
                        round(sweep * 40 / 150 * 16))
        self.bowl.paint(painter, round(self.width() / 2 - 16), 33, 32, 32)


def add_fullness_meter(menu, needs):
    action = QWidgetAction(menu)
    action.setDefaultWidget(FullnessMeter(needs, menu))
    menu.addAction(action)
    return action


class AgeDisplay(QWidget):
    """A quiet, single-line age display beneath the attention paws."""

    def __init__(self, days, parent=None):
        super().__init__(parent)
        self.days = days
        self.value = f'{days} {"day" if days == 1 else "days"}'
        self.setMinimumWidth(180)
        self.setFixedHeight(26)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName('Age')
        self.setAccessibleDescription(self.value + ' old, counting active calendar days')
        self.setToolTip('Counts days with active play. Days spent closed or entirely paused do not count.')

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        painter.setPen(palette.color(QPalette.ColorRole.WindowText))
        label = f'Age: {self.value}'
        text_width = painter.fontMetrics().horizontalAdvance(label)
        left = (self.width() - text_width - 21) / 2
        accent = palette.color(QPalette.ColorRole.WindowText)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(accent, 1.3))
        x, y = left, 7
        painter.drawRoundedRect(QRectF(x, y, 13, 12), 2, 2)
        painter.drawLine(QRectF(x, y + 4, 13, 0).topLeft(), QRectF(x, y + 4, 13, 0).topRight())
        for offset in (3, 10):
            painter.drawLine(round(x + offset), round(y - 2), round(x + offset), round(y + 2))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawRoundedRect(QRectF(x + 4.5, y + 6.5, 3, 3), .7, .7)
        painter.setPen(accent)
        painter.drawText(QRectF(left + 21, 0, text_width, self.height()),
                         Qt.AlignmentFlag.AlignCenter, label)


def add_age_display(menu, days):
    action = QWidgetAction(menu)
    action.setText(f'Age: {days} {"day" if days == 1 else "days"}')
    action.setDefaultWidget(AgeDisplay(days, menu))
    menu.addAction(action)
    return action
