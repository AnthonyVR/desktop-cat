"""Overfeeding reaction and independently positioned, saved cleanup props."""
import json
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPixmap, QPainter
from cat import ANIMATION_PATH, Cat, TRANSITION_DURATION, EAT_TRANSITION_DURATION
from animation_clips import AnimationClip

VOMIT_DELAY_SECONDS = 10.0
VOMIT_RECOVERY_WALK_SECONDS = 8.0


class VomitPuddle(QWidget):
    def __init__(self, owner, x):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        if QApplication.platformName() == 'xcb':
            self.setWindowFlag(Qt.WindowType.X11BypassWindowManagerHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setToolTip('Click to clean up')
        self.setWindowTitle('Desktop Cat — clean up')
        self.owner = owner
        self.ground_x = x
        sprite = QPixmap(str(ANIMATION_PATH.parent / 'props/vomit.png'))
        if sprite.isNull():
            raise RuntimeError('Cannot load vomit puddle sprite')
        self.sprite = sprite.scaledToWidth(max(24, round(owner.height()*.34)), Qt.TransformationMode.SmoothTransformation)
        self.resize(self.sprite.size())
        self.setMask(self.sprite.mask())
        area = QApplication.primaryScreen().availableGeometry()
        self.move(max(area.left(), min(area.right()+1-self.width(), round(x-self.width()/2))), area.bottom()+1-self.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self.sprite)
        if self.owner.geometry().intersects(self.geometry()):
            painter.translate(self.owner.x()-self.x(), self.owner.y()-self.y())
            self.owner.paint_sprite(painter)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.owner.clean_puddle(self)


class SicknessMixin:
    def init_sickness(self, data):
        timing = json.loads((ANIMATION_PATH/'vomit/timing.json').read_text())
        durations = [ms/1000 for ms in timing['durations_ms']]
        self.action_frames['vomit'] = self.load_animation('vomit', len(durations))
        self.action_clips['vomit'] = AnimationClip(tuple(enumerate(durations)))
        self.vomit_emit_time = sum(durations[:timing['expulsion_frame']])
        self.vomit_mouth_x = timing['ground_position'][0]
        health = (data or {}).get('sickness', {})
        self.vomit_pending = health.get('pending', False)
        self.vomit_emitted = health.get('emitted', False)
        self.vomit_delay_elapsed = health.get('delay_elapsed', 0.0)
        self.vomit_recovery_remaining = health.get('recovery_remaining', 0.0)
        self.puddles = [VomitPuddle(self, x) for x in (data or {}).get('puddles', [])]
        for puddle in self.puddles:
            puddle.show()

    def clean_puddle(self, puddle):
        if puddle in self.puddles:
            self.puddles.remove(puddle)
            puddle.close()
            puddle.deleteLater()
            self.save_game()

    def advance_sickness(self, dt, active_dt):
        if self.paused:
            return self.vomit_pending or self.vomit_recovery_remaining > 0
        if self.vomit_recovery_remaining > 0:
            # Walk between episodes; bowls and routine choices wait until done.
            food_x, pending_food = self.food_x, self.pending_food_x
            self.food_x = self.pending_food_x = None
            try:
                self.pending_action = None
                self.stretch_after_wake = False
                if self.state not in ('walk', 'turn'):
                    self.enter_state('walk', float('inf'))
                if self.state == 'walk':
                    self.state_remaining = float('inf')
                    self.vomit_recovery_remaining = max(0, self.vomit_recovery_remaining-active_dt)
                Cat.advance(self, dt)
            finally:
                self.food_x, self.pending_food_x = food_x, pending_food
            return True
        if not self.vomit_pending:
            if self.needs.fullness <= 120 or self.state in ('lower_head', 'eat', 'raise_head'):
                self.vomit_delay_elapsed = 0.0
            else:
                self.vomit_delay_elapsed = min(VOMIT_DELAY_SECONDS, self.vomit_delay_elapsed + active_dt)
        if not self.vomit_pending and self.vomit_delay_elapsed >= VOMIT_DELAY_SECONDS:
            self.vomit_delay_elapsed = 0.0
            self.vomit_pending, self.vomit_emitted = True, False
            self.stop_interacting(keep_toy=True)
            self.activity = None
            self.post_meal_groom = False
            self.pending_action = None
            self.auto_meow_pending = False
            self.happy_time = None
            self.save_game()
        if not self.vomit_pending:
            return False
        self.stretch_after_wake = False
        if self.state == 'vomit':
            self.animation_time += dt
            clip = self.action_clips['vomit']
            self.frame_index = clip.frame_at(self.animation_time)
            if not self.vomit_emitted and self.animation_time >= self.vomit_emit_time:
                self.vomit_emitted = True
                self.needs.fullness = max(0, self.needs.fullness - 15.0)
                # Sickness meows wait for recovery rather than being erased by it.
                if self.needs.vocal_rate() == 0:
                    self.needs.meow_progress = 0
                offset = (self.vomit_mouth_x-256)*self.height()/440
                x = self.position_x + self.width()/2 + self.direction*offset
                puddle = VomitPuddle(self, x)
                self.puddles.append(puddle)
                puddle.show()
                self.save_game()
            if self.animation_time >= clip.duration:
                self.vomit_pending = self.vomit_emitted = False
                self.vomit_recovery_remaining = VOMIT_RECOVERY_WALK_SECONDS
                self.enter_state('walk', float('inf'))
                self.save_game()
            return True
        # Route through existing poses while temporarily suspending the bowl.
        food_x, pending_food = self.food_x, self.pending_food_x
        self.food_x = self.pending_food_x = None
        try:
            self.pending_action = 'vomit'
            if self.state in ('eat', 'lower_head'):
                self.enter_state('raise_head', EAT_TRANSITION_DURATION)
            elif self.state in ('run', 'wait_ball', 'paw', 'walk_to_food'):
                self.enter_state('walk', float('inf'))
            elif self.state.startswith('pet_'):
                self.enter_state('idle', float('inf'))
            if self.state in ('sleep', 'lie_down'):
                self.request_wake()
            elif self.state == 'idle':
                self.enter_state('stand_up', TRANSITION_DURATION)
            elif self.state == 'walk':
                self.state_remaining = 0
            Cat.advance(self, dt)
        finally:
            self.food_x, self.pending_food_x = food_x, pending_food
        return True
