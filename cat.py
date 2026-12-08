import argparse
import faulthandler
from pathlib import Path
import random
import sys
import time

from PySide6.QtWidgets import QApplication, QMenu, QWidget
from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QPixmap
from animation_clips import AnimationClip, STRETCH_CLIP, MEOW_CLIP
from turn_animation import TURN_SEQUENCE
from bathroom_animation import BATHROOM_SEQUENCE, BATHROOM_FRAME_COUNT

SPRITE_PATH = Path(__file__).resolve().parent / 'Tuxedo Cat Walk Cycle Sprite Sheet.png'
IDLE_PATH = Path(__file__).resolve().parent / 'Tuxedo Cat Idle Animation Sprite Sheet.png'
TRANSITION_PATH = Path(__file__).resolve().parent / 'Tuxedo Cat Walking to Sitting Sprite Sheet.png'
# Individual crops from the approved, unevenly spaced transition sheet.
TRANSITION_RECTS = ((20, 208, 317, 330), (347, 213, 281, 328), (655, 211, 229, 331), (935, 212, 209, 333), (1185, 208, 182, 335), (1430, 195, 204, 347), (1697, 190, 206, 351), (1943, 189, 204, 354))
TRANSITION_SCALE = (428 / 450) / 349
TRANSITION_DURATION = 0.8
SEATED_SIZE_FACTOR = 0.9
HAPPY_PATH = Path(__file__).resolve().parent / 'assets' / 'animations' / 'happy'
HAPPY_FPS = 8
ANIMATION_PATH = HAPPY_PATH.parent
# The generated gallop has smaller anatomy than the standing reference.
# Enlarge about the shared ground anchor, preserving its airborne body bounce.
RUN_SIZE_FACTOR = 1.15
EAT_TRANSITION_DURATION = 0.75
EAT_DURATION = 3.75
SLEEP_FPS = 7
SLEEP_TRANSITION_DURATION = 8 / SLEEP_FPS
GROOM_SEQUENCE = ((0, .25), (1, .25), (2, .30), (3, .20),
                  (2, .30), (3, .20), (4, .25), (5, .35),
                  (4, .25), (5, .35), (4, .20), (6, .30), (7, .30))
GROOM_DURATION = sum(duration for _, duration in GROOM_SEQUENCE)


class Food(QWidget):
    def __init__(self, owner):
        # Keep this independent of the moving cat. A parented Tool becomes a
        # transient window, which desktop window managers may move with its owner.
        # Cat retains the Python reference and closes this window explicitly.
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        if QApplication.platformName() == 'xcb':
            # KWin hides inactive utility windows, even when Qt says visible.
            # This passive X11 overlay needs no window-manager placement or
            # activation. Override-redirect keeps it mapped while the cat roams.
            self.setWindowFlag(Qt.WindowType.X11BypassWindowManagerHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle('Desktop Cat Food')
        self.setToolTip('Click to remove food')
        self.cat = owner
        self.sprites = [QPixmap(str(ANIMATION_PATH / f'food-{i}.png')) for i in range(4)]
        if any(sprite.isNull() for sprite in self.sprites):
            raise RuntimeError('Cannot load food fill levels')
        self.sprite = self.sprites[0]
        self.amount = 1.0
        width = max(18, round(owner.height() * .30))
        self.resize(width, round(width * self.sprite.height() / self.sprite.width()) + 1)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.cat.remove_food()
            event.accept()
        else:
            super().mousePressEvent(event)

    @property
    def fill_index(self):
        return min(3, max(0, int((1 - self.amount) * 4)))

    def place_at(self, x):
        area = QApplication.primaryScreen().availableGeometry()
        self.move(round(x - self.width() / 2), area.bottom() + 1 - self.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # A ceramic bowl keeps its size throughout the meal, then is cleared.
        sprite = self.sprites[self.fill_index]
        width = self.width()
        height = width * sprite.height() / sprite.width()
        painter.drawPixmap(QRectF((self.width() - width) / 2, self.height() - height,
                                  width, height), sprite, QRectF(sprite.rect()))
        # X11 unmanaged overlays stay above managed windows. Composite the
        # intersecting cat pixels last, so its muzzle is always in front.
        if self.cat.geometry().intersects(self.geometry()):
            painter.save()
            painter.translate(self.cat.x() - self.x(), self.cat.y() - self.y())
            self.cat.paint_sprite(painter)
            painter.restore()
        painter.end()

# Crops and head/shoulder corrections from the approved new walking preview.
# Retain a common anatomical scale rather than fitting each frame separately.
WALK_RECTS = ((17, 223, 265, 264), (288, 219, 263, 266), (561, 220, 261, 264), (834, 220, 259, 265), (1106, 218, 257, 267), (1377, 219, 255, 267), (1642, 219, 256, 268), (1912, 219, 252, 266))
WALK_X_CORRECTION = (0, 0, 0, 1, 1, 2, 1, 1)
WALK_SCALE = (110 / 120) / 261


class IdleAnimation:
    """Play short gestures between long neutral holds; never loop the tilt."""
    BLINK = ((2, 0.10), (3, 0.12), (2, 0.10), (0, 0.15))
    TILT = ((6, 0.15), (5, 0.35), (6, 0.15), (0, 0.15))

    def __init__(self):
        self.blink_in = random.uniform(3, 7)
        self.tilt_in = random.uniform(60, 120)
        self.sequence = ()
        self.elapsed = 0.0
        self.frame = 0

    def advance(self, dt, active):
        self.tilt_in = max(0.0, self.tilt_in - dt)
        if not active:
            self.sequence = ()
            self.elapsed = 0.0
            self.frame = 0
            return
        self.blink_in -= dt
        if not self.sequence:
            if self.tilt_in <= 0:
                self.sequence = self.TILT
                self.tilt_in = random.uniform(60, 120)
            elif self.blink_in <= 0:
                self.sequence = self.BLINK
            else:
                self.frame = 0
                return
            self.elapsed = 0.0
            self.blink_in = random.uniform(3, 7)
        self.elapsed += dt
        end = 0.0
        for frame, duration in self.sequence:
            end += duration
            if self.elapsed < end:
                self.frame = frame
                return
        self.sequence = ()
        self.frame = 0


class Cat(QWidget):
    def __init__(self, size=120):
        super().__init__()
        sheet = QPixmap(str(SPRITE_PATH))
        if sheet.isNull():
            raise RuntimeError(f'Cannot load sprite sheet: {SPRITE_PATH}')
        if sheet.width() != 2172 or sheet.height() != 724:
            raise RuntimeError('Expected the approved 2172 x 724 walking sheet.')
        self.frames = [sheet.copy(*rect) for rect in WALK_RECTS]
        idle_sheet = QPixmap(str(IDLE_PATH))
        if idle_sheet.isNull():
            raise RuntimeError(f'Cannot load idle sprite sheet: {IDLE_PATH}')
        if idle_sheet.width() != 2172 or idle_sheet.height() != 724:
            raise RuntimeError('Expected the approved 2172 x 724 idle sheet.')
        # Eight columns, with rounded boundaries because 2172 / 8 is 271.5.
        self.idle_frames = []
        for i in range(8):
            left = round(i * idle_sheet.width() / 8)
            right = round((i + 1) * idle_sheet.width() / 8)
            self.idle_frames.append(idle_sheet.copy(left, 120, right - left, 450))
        transition_sheet = QPixmap(str(TRANSITION_PATH))
        if transition_sheet.isNull():
            raise RuntimeError(f'Cannot load transition sprite sheet: {TRANSITION_PATH}')
        if transition_sheet.width() != 2172 or transition_sheet.height() != 724:
            raise RuntimeError('Expected the approved 2172 x 724 transition sheet.')
        self.transition_frames = [transition_sheet.copy(*rect) for rect in TRANSITION_RECTS]
        self.happy_frames = [QPixmap(str(HAPPY_PATH / f'frame-{i:02}.png')) for i in range(6)]
        if any(frame.isNull() or frame.width() != 512 or frame.height() != 512
               for frame in self.happy_frames):
            raise RuntimeError(f'Cannot load the six 512 x 512 happy frames from {HAPPY_PATH}')
        self.idle_animation = IdleAnimation()
        self.eat_frames = self.load_animation('eat')
        self.eat_transition_frames = self.load_animation('eat-transition')
        self.sleep_frames = self.load_animation('sleep-transition', 8)
        self.groom_frames = self.load_animation('groom', 8)
        self.action_clips = {'stretch': STRETCH_CLIP,
                             'meow': MEOW_CLIP,
                             'turn': AnimationClip(TURN_SEQUENCE),
                             'bathroom': AnimationClip(BATHROOM_SEQUENCE)}
        self.action_frames = {name: self.load_animation(name, BATHROOM_FRAME_COUNT if name == 'bathroom' else 8)
                              for name in self.action_clips}
        self.pending_action = None
        self.stretch_after_wake = False
        self.turn_resume = ('walk', 5.0)
        self.food_needs_replan = False
        self.groom_in = random.uniform(25, 50)
        self.groom_requested = False
        self.sleep_in = random.uniform(45, 90)
        self.wake_requested = False
        self.setWindowTitle('Desktop Cat')
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool
                            | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.resize(round(size * 1.5), size)
        self.food = Food(self)
        self.food_x = None
        self.pending_food_x = None
        self.food_target_x = None
        self.food_timer = QTimer(self)
        self.food_timer.setSingleShot(True)
        self.food_timer.timeout.connect(lambda: self.drop_food(QCursor.pos().x()))
        self.position_x = float(QApplication.primaryScreen().availableGeometry().left() + 100)
        self.direction = 1
        self.state = 'walk'
        self.state_remaining = random.uniform(5, 12)
        self.animation_time = 0.0
        self.frame_index = 0
        self.happy_time = None
        self.last_tick = time.monotonic()
        self.position_on_desktop()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.timer.start(16)

    @staticmethod
    def load_animation(name, count=6):
        frames = [QPixmap(str(ANIMATION_PATH / name / f'frame-{i:02}.png')) for i in range(count)]
        if any(f.isNull() or f.size().width() != 512 or f.size().height() != 512 for f in frames):
            raise RuntimeError(f'Cannot load {count} 512 x 512 frames for {name}')
        return frames

    def request_sleep(self):
        if self.state in ('lie_down', 'sleep', 'wake_up'):
            return
        self.sleep_in = 0
        if self.state in ('walk', 'idle'):
            self.state_remaining = 0

    def request_action(self, name):
        """Queue a clip through its entry pose; callable by a future behaviour engine."""
        if name not in self.action_clips:
            raise ValueError(f'Unknown action: {name}')
        if self.state == name:
            return
        self.pending_action = name
        self.request_wake()
        if self.state in ('walk', 'idle'):
            self.state_remaining = 0

    def start_action(self, name):
        self.enter_state(name, self.action_clips[name].duration)

    def face_and_resume(self, direction, state, duration):
        """Called at the standing anchor; never flip midway through a sprite."""
        if direction != self.direction:
            self.turn_resume = (state, duration)
            self.start_action('turn')
        else:
            self.enter_state(state, duration)

    def resume_from_standing(self):
        if self.stretch_after_wake:
            self.stretch_after_wake = False
            if self.pending_action == 'stretch':
                self.pending_action = None
            self.start_action('stretch')
        elif self.food_available():
            self.start_food_walk()
        elif self.pending_action is not None:
            if self.action_clips[self.pending_action].entry_pose == 'seated':
                self.enter_state('stop', .2)
                return
            action, self.pending_action = self.pending_action, None
            if action == 'turn':
                self.turn_resume = ('walk', random.uniform(5, 12))
            self.start_action(action)
        else:
            self.enter_state('walk', random.uniform(5, 12))

    def request_groom(self):
        if self.state == 'groom':
            return
        self.groom_requested = True
        self.request_wake()
        if self.state == 'walk':
            self.state_remaining = 0

    def request_wake(self):
        if self.state == 'lie_down':
            self.wake_requested = True
        elif self.state == 'sleep':
            self.enter_state('wake_up', SLEEP_TRANSITION_DURATION)

    def mouth_offset(self, direction):
        # Muzzle contact point measured on the shared 512px eating canvas.
        right = self.width() / 2 + (440 - 256) * self.height() / 440
        return right if direction > 0 else self.width() - right

    def drop_food(self, x):
        if self.state in ('lower_head', 'eat', 'raise_head'):
            # Finish the current bite before moving/replacing the pile.
            self.pending_food_x = x
            return
        area = QApplication.primaryScreen().availableGeometry()
        margin = self.mouth_offset(1)
        left, right = area.left() + margin, area.right() + 1 - margin
        self.food_x = max(left, min(right, x)) if left <= right else area.center().x()
        self.food.amount = 1.0
        self.meal_end_amount = 0.0
        self.food.show()
        # Position after mapping, so initial window-manager placement cannot
        # replace our ground coordinates. Raising does not activate the window.
        self.food.place_at(self.food_x)
        self.food.raise_()
        self.food.update()
        if self.state == 'walk_to_food' or (self.state == 'turn' and self.turn_resume[0] in ('walk_to_food', 'lower_head')):
            self.food_needs_replan = True

    def food_available(self):
        return self.food_x is not None

    def remove_food(self):
        self.food_timer.stop()
        self.food_x = self.pending_food_x = None
        self.food.amount = 0
        self.food.hide()
        self.food_needs_replan = False
        if self.state in ('lower_head', 'eat'):
            self.enter_state('raise_head', EAT_TRANSITION_DURATION)
        elif self.state == 'walk_to_food':
            self.enter_state('walk', 5)
        elif self.state == 'turn' and self.turn_resume[0] in ('walk_to_food', 'lower_head'):
            self.turn_resume = ('walk', 5)

    def start_food_walk(self):
        self.food_needs_replan = False
        self.food_direction = 1 if self.food_x >= self.position_x + self.width() / 2 else -1
        area = QApplication.primaryScreen().availableGeometry()
        self.food_target_x = max(area.left(), min(max(area.left(), area.right() + 1 - self.width()),
                                self.food_x - self.mouth_offset(self.food_direction)))
        self.food_x = self.food_target_x + self.mouth_offset(self.food_direction)
        self.food.place_at(self.food_x)
        # A nearby pile can be inside the cat's footprint: step away first,
        # then face the pile at the standing anchor instead of walking backward.
        delta = self.food_target_x - self.position_x
        travel_direction = (1 if delta > 0 else -1) if abs(delta) > .01 else self.food_direction
        self.face_and_resume(travel_direction, 'walk_to_food', float('inf'))

    def food_approach_running(self):
        return False

    def closeEvent(self, event):
        self.timer.stop()
        self.food_timer.stop()
        self.food.close()
        super().closeEvent(event)

    def position_on_desktop(self):
        area = QApplication.primaryScreen().availableGeometry()
        lo = area.left()
        hi = max(lo, area.right() - self.width() + 1)
        if self.position_x < lo:
            self.position_x = float(lo)
        elif self.position_x > hi:
            self.position_x = float(hi)
        self.move(round(self.position_x), area.bottom() - self.height() + 1)

    def step(self):
        now = time.monotonic()
        dt = min(now - self.last_tick, 0.1)
        self.last_tick = now
        self.advance(dt)
        self.position_on_desktop()
        self.update()
        if self.food.isVisible():
            self.food.update()

    def enter_state(self, state, duration):
        self.happy_time = None
        self.state = state
        self.state_remaining = duration
        self.animation_time = 0.0
        self.frame_index = 7 if state in ('stand_up', 'sleep', 'wake_up') else 0
        if state == 'lie_down':
            self.wake_requested = False
        elif state == 'wake_up':
            self.wake_requested = False
            self.sleep_in = random.uniform(60, 120)
            self.stretch_after_wake = True

    def advance(self, dt):
        if self.state not in ('lie_down', 'sleep', 'wake_up'):
            self.sleep_in = max(0, self.sleep_in - dt)
            if self.state != 'groom':
                self.groom_in = max(0, self.groom_in - dt)
        if self.happy_time is not None:
            self.happy_time += dt
            self.idle_animation.advance(dt, False)
            if self.happy_time >= len(self.happy_frames) / HAPPY_FPS:
                self.happy_time = None
                self.state_remaining = max(self.state_remaining, 0.5)
                self.idle_animation.blink_in = random.uniform(3, 7)
            return
        if self.food_available():
            self.request_wake()
            if self.state == 'idle':
                self.enter_state('stand_up', TRANSITION_DURATION)
            elif self.state == 'stop' or (self.state == 'walk' and self.frame_index == 0):
                self.start_food_walk()
        if (self.groom_requested or self.pending_action is not None) and self.state == 'walk':
            self.state_remaining = 0
        if (self.state == 'idle' and not self.food_available()
                and self.pending_action is not None
                and self.action_clips[self.pending_action].entry_pose == 'seated'
                and self.idle_animation.frame == 0):
            action, self.pending_action = self.pending_action, None
            self.start_action(action)
        if (self.state == 'idle' and not self.food_available()
                and not self.stretch_after_wake and self.pending_action is None
                and self.idle_animation.frame == 0
                and (self.groom_requested or (self.groom_in <= 0 and self.sleep_in > 0))):
            self.groom_requested = False
            self.enter_state('groom', GROOM_DURATION)
        self.state_remaining -= dt
        self.animation_time += dt
        if self.state in self.action_clips:
            self.frame_index = self.action_clips[self.state].frame_at(self.animation_time)
            if self.state_remaining <= 0:
                if self.state == 'turn':
                    self.direction *= -1
                    state, duration = self.turn_resume
                    if self.food_needs_replan and self.food_available():
                        self.start_food_walk()
                    else:
                        self.enter_state(state, duration)
                elif self.action_clips[self.state].exit_pose == 'seated':
                    self.enter_state('idle', .3)
                else:
                    self.resume_from_standing()
        elif self.state == 'groom':
            elapsed = 0
            self.frame_index = 7
            for frame, duration in GROOM_SEQUENCE:
                elapsed += duration
                if self.animation_time < elapsed:
                    self.frame_index = frame
                    break
            if self.state_remaining <= 0:
                self.groom_in = random.uniform(45, 90)
                self.enter_state('idle', random.uniform(1, 3))
        elif self.state in ('lie_down', 'wake_up'):
            index = min(7, int(self.animation_time * SLEEP_FPS))
            self.frame_index = index if self.state == 'lie_down' else 7 - index
            if self.state_remaining <= 0:
                if self.state == 'lie_down':
                    if self.wake_requested or self.food_available():
                        self.enter_state('wake_up', SLEEP_TRANSITION_DURATION)
                    else:
                        self.enter_state('sleep', random.uniform(20, 45))
                else:
                    self.enter_state('idle', .2)
        elif self.state == 'sleep':
            if self.state_remaining <= 0:
                self.request_wake()
        elif self.state == 'walk_to_food':
            running = self.food_approach_running()
            self.frame_index = int(self.animation_time * (12.5 if running else 12)) % (8 if running else len(self.frames))
            if self.food_needs_replan and self.frame_index == 0:
                self.start_food_walk()
                return
            distance = self.food_target_x - self.position_x
            step = (self.height() * 1.5 if running else 48) * dt
            if abs(distance) <= step:
                self.position_x = self.food_target_x
                if self.frame_index == 0:
                    self.face_and_resume(self.food_direction, 'lower_head', EAT_TRANSITION_DURATION)
            else:
                self.position_x += step if distance > 0 else -step
        elif self.state in ('lower_head', 'raise_head'):
            index = min(5, int(self.animation_time * 8))
            self.frame_index = index if self.state == 'lower_head' else 5 - index
            if self.state_remaining <= 0:
                if self.state == 'lower_head':
                    self.enter_state('eat', EAT_DURATION)
                else:
                    if self.food.amount <= 0:
                        self.food_x = None
                    self.enter_state('walk', random.uniform(5, 12))
                    if self.pending_food_x is not None:
                        target, self.pending_food_x = self.pending_food_x, None
                        self.drop_food(target)
        elif self.state == 'eat':
            self.frame_index = int(self.animation_time * 8) % len(self.eat_frames)
            self.food.amount = max(0, getattr(self, 'meal_end_amount', 0) + max(0, self.state_remaining) / EAT_DURATION)
            self.food.update()
            if self.state_remaining <= 0:
                if self.food.amount <= 0:
                    self.food.hide()
                self.enter_state('raise_head', EAT_TRANSITION_DURATION)
                self.frame_index = 5
        elif self.state == 'walk':
            self.frame_index = int(self.animation_time * 12) % len(self.frames)
            # Finish the gait at the standing anchor instead of cutting mid-step.
            if self.state_remaining <= 0 and self.frame_index == 0:
                if self.pending_action is not None:
                    self.resume_from_standing()
                else:
                    self.enter_state('stop', 0.2)
            else:
                area = QApplication.primaryScreen().availableGeometry()
                lo, hi = area.left(), max(area.left(), area.right() + 1 - self.width())
                next_x = self.position_x + self.direction * 48 * dt
                self.position_x = max(lo, min(hi, next_x))
                if not lo <= next_x <= hi and self.frame_index == 0:
                    self.face_and_resume(-self.direction, 'walk', max(1, self.state_remaining))
        elif self.state == 'stop':
            if self.state_remaining <= 0:
                self.enter_state('sit_down', TRANSITION_DURATION)
        elif self.state in ('sit_down', 'stand_up'):
            index = min(7, int(self.animation_time * 10))
            self.frame_index = index if self.state == 'sit_down' else 7 - index
            if self.state_remaining <= 0:
                if self.state == 'sit_down':
                    self.enter_state('idle', random.uniform(3, 7))
                else:
                    self.resume_from_standing()
        elif self.state == 'idle' and self.state_remaining <= 0:
            if self.idle_animation.frame == 0:
                if (self.sleep_in <= 0 and not self.food_available()
                        and not self.stretch_after_wake and self.pending_action is None):
                    self.enter_state('lie_down', SLEEP_TRANSITION_DURATION)
                else:
                    self.enter_state('stand_up', TRANSITION_DURATION)
        self.idle_animation.advance(dt, self.state == 'idle')

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            menu.addAction('Drop food in 3 seconds', lambda: self.food_timer.start(3000))
            menu.addAction('Groom', self.request_groom)
            menu.addAction('Meow', lambda: self.request_action('meow'))
            menu.addAction('Stretch', lambda: self.request_action('stretch'))
            menu.addAction('Turn around', lambda: self.request_action('turn'))
            menu.addAction('Use litter tray', lambda: self.request_action('bathroom'))
            if self.state in ('lie_down', 'sleep', 'wake_up'):
                menu.addAction('Wake up', self.request_wake)
            else:
                menu.addAction('Take a nap', self.request_sleep)
            menu.addSeparator()
            menu.addAction('Exit', QApplication.instance().quit)
            menu.exec(event.globalPosition().toPoint())
            menu.deleteLater()
        elif event.button() == Qt.MouseButton.LeftButton:
            self.request_wake()
            # Only react from the compatible seated pose; finish gestures once.
            if self.state == 'idle' and self.happy_time is None:
                self.happy_time = 0.0
                self.idle_animation.advance(0, False)
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        self.paint_sprite(painter)
        painter.end()

    def prepare_sprite(self, frame):
        return frame

    def paint_sprite(self, painter):
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.save()
        # Keep fractional desktop movement inside the integer-positioned window.
        painter.translate(self.position_x - self.x(), 0)
        # Mirror the complete sequence, including seated art, to preserve joins.
        if self.direction < 0:
            painter.translate(self.width(), 0)
            painter.scale(-1, 1)
        food_running = self.state == 'walk_to_food' and self.food_approach_running()
        if self.state in self.action_frames or food_running:
            animation = 'run' if food_running else self.state
            frame = self.prepare_sprite(self.action_frames[animation][self.frame_index])
            scale = self.height() / 440 * (RUN_SIZE_FACTOR if animation == 'run' else 1)
            side = 512 * scale
            painter.drawPixmap(QRectF((self.width() - side) / 2,
                                      self.height() - 480 * scale, side, side),
                               frame, QRectF(frame.rect()))
        elif self.state in ('lie_down', 'sleep', 'wake_up', 'groom'):
            frames = self.groom_frames if self.state == 'groom' else self.sleep_frames
            frame = self.prepare_sprite(frames[self.frame_index])
            scale = self.height() / 440
            side = 512 * scale
            painter.drawPixmap(QRectF((self.width() - side) / 2,
                                      self.height() - 480 * scale, side, side),
                               frame, QRectF(frame.rect()))
        elif self.state in ('lower_head', 'eat', 'raise_head'):
            frames = self.eat_frames if self.state == 'eat' else self.eat_transition_frames
            frame = self.prepare_sprite(frames[self.frame_index])
            scale = self.height() / 440
            side = 512 * scale
            painter.drawPixmap(QRectF((self.width() - side) / 2,
                                      self.height() - 480 * scale, side, side),
                               frame, QRectF(frame.rect()))
        elif self.state in ('walk', 'stop', 'walk_to_food', 'wait_ball'):
            frame = self.prepare_sprite(self.frames[self.frame_index])
            scale = self.height() * WALK_SCALE
            width, height = frame.width() * scale, frame.height() * scale
            correction = WALK_X_CORRECTION[self.frame_index] * self.height() / 120
            painter.drawPixmap(QRectF((self.width() - width) / 2 + correction,
                                      self.height() - height, width, height),
                               frame, QRectF(frame.rect()))
        elif self.state in ('sit_down', 'stand_up'):
            frame = self.prepare_sprite(self.transition_frames[self.frame_index])
            # Keep the standing endpoint unchanged and ease toward the seated
            # size. Frame index also makes standing up retrace the same sizes.
            progress = self.frame_index / (len(self.transition_frames) - 1)
            ease = progress * progress * (3 - 2 * progress)
            size_factor = 1 + (SEATED_SIZE_FACTOR - 1) * ease
            scale = self.height() * TRANSITION_SCALE * size_factor
            width, height = frame.width() * scale, frame.height() * scale
            painter.drawPixmap(QRectF((self.width() - width) / 2,
                                      self.height() - height, width, height),
                               frame, QRectF(frame.rect()))
        else:
            happy_index = int(self.happy_time * HAPPY_FPS) if self.happy_time is not None else None
            if happy_index is not None and 0 < happy_index < len(self.happy_frames) - 1:
                frame = self.prepare_sprite(self.happy_frames[happy_index])
                # Reference pack was exported at app height 440, on a 512px
                # canvas with ground at y=480. Map back without changing size.
                scale = self.height() / 440
                width, height = frame.width() * scale, frame.height() * scale
                painter.drawPixmap(QRectF((self.width() - width) / 2,
                                          self.height() - 480 * scale, width, height),
                                   frame, QRectF(frame.rect()))
            else:
                index = 0 if happy_index is not None else self.idle_animation.frame
                frame = self.prepare_sprite(self.idle_frames[index])
                # Match the new walking artwork and keep paws ground-aligned.
                height = self.height() * SEATED_SIZE_FACTOR
                width = height * frame.width() / frame.height()
                painter.drawPixmap(QRectF((self.width() - width) / 2,
                                          self.height() - height, width, height),
                                   frame, QRectF(frame.rect()))
        painter.restore()

        # Speech is a timed animation layer, independent of sprite mirroring.
        # Begin as the mouth opens; drift and fade before the neutral endpoint.
        if self.state == 'meow' and .22 < self.animation_time < 1.02:
            elapsed = self.animation_time - .22
            fade_in = min(1.0, elapsed / .14)
            fade_out = min(1.0, (1.02 - self.animation_time) / .20)
            opacity = min(fade_in, fade_out)
            opacity = opacity * opacity * (3 - 2 * opacity)
            painter.save()
            painter.setOpacity(opacity)
            font = painter.font()
            font.setPixelSize(max(9, round(self.height() * .15)))
            font.setItalic(True)
            font.setBold(True)
            lettering = QPainterPath()
            lettering.addText(0, 0, font, 'meow')
            bounds = lettering.boundingRect()
            # Keep the lettering clear of his face and inside the window.
            left = min(self.width() / 2 + self.height() * .21,
                       self.width() - bounds.width() - 3)
            top = self.height() * (.23 - .045 * elapsed / .80)
            painter.translate(left - bounds.left(), top - bounds.top())
            # Bright lettering with a dark outline reads on light and dark desktops.
            painter.setPen(QPen(QColor('#302b16'), max(2.0, self.height() * .020),
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(QColor('#eeff00'))
            painter.drawPath(lettering)
            painter.fillPath(lettering, QColor('#eeff00'))
            painter.restore()


def main():
    # Windowed Windows executables have no stderr stream.
    if sys.stderr is not None:
        faulthandler.enable()
    parser = argparse.ArgumentParser(description='A small desktop cat companion.')
    parser.add_argument('--debug', action='store_true', help='Show debug stats, animation controls and startup diagnostics.')
    parser.add_argument('--size', type=int, default=None, help='Sprite height in pixels (60–400; default: 120).')
    parser.add_argument('--smoke-test-report', metavar='FILE', help=argparse.SUPPRESS)
    args, qt_args = parser.parse_known_args()
    if args.size is not None and not 60 <= args.size <= 400:
        parser.error('--size must be between 60 and 400')

    def debug(message):
        if args.debug and sys.stdout is not None:
            print(message, flush=True)

    debug(f'Python: {sys.executable}')
    debug('Initialising Qt')
    app = QApplication([sys.argv[0], *qt_args])
    app.setOrganizationName('DesktopCat')
    app.setApplicationName('DesktopCat')
    if args.smoke_test_report:
        from runtime_smoke import run_smoke
        return run_smoke(app, args.smoke_test_report)
    debug(f'Qt platform: {app.platformName()}')
    debug('Creating cat')
    try:
        from gameplay import GameCat, default_save_path
        cat = GameCat(size=args.size, save_path=default_save_path(), debug=args.debug)
        app.aboutToQuit.connect(cat.save_game)
    except RuntimeError as error:
        if sys.stderr is not None:
            print(error, file=sys.stderr)
        else:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.critical(None, 'Desktop Cat could not start', str(error))
        return 1
    debug('Showing cat')
    cat.show()
    debug('Starting event loop')
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
