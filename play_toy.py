"""A click-through ball: aim for three seconds, then drop to the cat's ground."""
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QRadialGradient


class PlayToy(QWidget):
    RELEASE_DELAY = 3.0
    GRAVITY = 1100.0

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.WindowTransparentForInput)
        if QApplication.platformName() == 'xcb':
            self.setWindowFlag(Qt.WindowType.X11BypassWindowManagerHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle('Desktop Cat — play ball')
        self.resize(28, 28)
        self.sprite = self.draw_toy()
        self.phase = 'hidden'
        self.remaining = 0.0
        self.center_x = self.center_y = self.velocity_y = 0.0

    @staticmethod
    def draw_toy():
        sprite = QPixmap(56, 56)
        sprite.setDevicePixelRatio(2)
        sprite.fill(Qt.GlobalColor.transparent)
        painter = QPainter(sprite)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shade = QRadialGradient(9, 8, 24)
        shade.setColorAt(0, QColor('#b5fff1'))
        shade.setColorAt(.5, QColor('#59cdbf'))
        shade.setColorAt(1, QColor('#258e99'))
        painter.setPen(QPen(QColor('#346778'), 1.4))
        painter.setBrush(shade)
        painter.drawEllipse(QRectF(3, 3, 22, 22))
        painter.setPen(QPen(QColor('#ffe3a3'), 2.8))
        painter.drawArc(QRectF(7, 3, 12, 22), -85 * 16, 170 * 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 200))
        painter.drawEllipse(QRectF(7, 6, 5, 3))
        painter.end()
        return sprite

    def launch(self, position):
        self.phase = 'aiming'
        self.remaining = self.RELEASE_DELAY
        self.velocity_y = 0.0
        self.advance(0, position)

    def cancel(self):
        self.phase = 'hidden'
        self.hide()

    def advance(self, dt, position):
        if self.phase == 'hidden':
            return
        # Match the cat's current primary-screen/taskbar positioning.
        area = QApplication.primaryScreen().availableGeometry()
        radius = self.width() / 2
        ground = area.bottom() + 1 - radius
        dt = max(0.0, dt)
        if self.phase == 'aiming':
            self.center_x = max(area.left() + radius,
                                min(area.right() + 1 - radius, position[0]))
            self.center_y = max(area.top() + radius, min(ground, position[1]))
            elapsed = min(dt, self.remaining)
            self.remaining -= elapsed
            dt -= elapsed
            if self.remaining <= 1e-8:
                self.phase = 'falling'
        if self.phase == 'falling':
            self.center_y += self.velocity_y * dt + .5 * self.GRAVITY * dt * dt
            self.velocity_y += self.GRAVITY * dt
            if self.center_y >= ground:
                self.center_y = ground
                self.velocity_y = 0.0
                self.phase = 'landed'
        if not self.isVisible():
            self.show()
        self.move(round(self.center_x - radius), round(self.center_y - radius))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawPixmap(0, 0, self.sprite)
        if self.phase == 'aiming':
            painter.setPen(QPen(QColor('#f6c15f'), 1.5))
            painter.drawArc(QRectF(1, 1, 26, 26), 90 * 16,
                            round(-360 * 16 * self.remaining / self.RELEASE_DELAY))
