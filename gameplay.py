"""Connect persistent gameplay to the existing, independently testable animations."""
from dataclasses import asdict
import json
import random
import sys
import time

from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QCursor, QPainter
from PySide6.QtWidgets import QApplication, QMenu
from PySide6.QtCore import Qt, QRectF

from cat import Cat, ANIMATION_PATH, TRANSITION_DURATION, SLEEP_TRANSITION_DURATION, GROOM_DURATION, GROOM_SEQUENCE, EAT_DURATION
from behaviour import Needs, ActivityClock, SaveStore, ActivitySchedule, activity_shares, nap_duration
from animation_clips import AnimationClip
from sickness import SicknessMixin
from sickness_color import green_white_fur, neutral_sick_muzzle
from play_toy import PlayToy
from happiness_meter import add_happiness_meter
from care_icons import care_icon


class GameCat(SicknessMixin, Cat):
    def __init__(self, size=120, save_path=None, clock=time.monotonic, rng=None, debug=False):
        self.debug = debug
        self.game_ready = False
        self.dead = False
        self.sick_color_cache = {}
        self.unhappy_color_cache = {}
        self.pet_held = False
        self.pet_reward_active = False
        self.pet_attention_seconds = 0.0
        self.playing = False
        self.drag_origin = None
        self.drag_offset = None
        self.dragging = False
        self.drop_rest_remaining = 0.0
        self.restoring = True
        self.clock = clock
        self.rng = rng or random.Random()
        self.store = SaveStore(save_path) if save_path is not None else None
        data = self.store.load() if self.store else None
        super().__init__(size=size if size is not None else int(data['settings']['size']) if data else 120)
        self.play_toy = PlayToy()
        self.needs = Needs(**data['needs']) if data else Needs()
        if not data or 'sickness_meow_factor' not in data['needs']:
            self.needs.sickness_meow_factor = self.rng.uniform(.8, 1.2)
        self.sick_idle_frame = self.load_animation('sick-idle', 1)[0]
        self.sick_walk_frames = self.load_animation('sick-walk', 8)
        self.death_frames = self.load_animation('death', 32)
        self.death_durations = [ms / 1000 for ms in json.loads(
            (ANIMATION_PATH / 'death' / 'timing.json').read_text())['durations_ms']]
        self.death_elapsed = 0.0
        pet_frames = self.load_animation('pet', 8)
        for name, sequence in {
            'pet_start': ((0, .12), (1, .20), (2, .22)),
            'pet_loop': ((2, .24), (3, .35), (4, .24), (5, .30), (4, .24), (3, .35)),
            'pet_end': ((2, .22), (5, .25), (6, .20), (7, .20)),
        }.items():
            self.action_frames[name] = pet_frames
            self.action_clips[name] = AnimationClip(sequence, 'seated', 'seated')
        self.action_frames['pet_once'] = pet_frames
        self.action_clips['pet_once'] = AnimationClip(
            self.action_clips['pet_start'].sequence + self.action_clips['pet_loop'].sequence,
            'seated', 'seated')
        self.action_frames['run'] = self.load_animation('run', 8)
        self.action_frames['paw'] = self.load_animation('paw', 8)
        paw_cycle = tuple(zip(range(8), (.16,.14,.13,.13,.18,.13,.14,.16)))
        self.action_clips['paw'] = AnimationClip(paw_cycle * 4)
        modern_save = data is not None and data['version'] == 2
        self.schedule = ActivitySchedule(data['schedule'] if modern_save else None)
        self.activity = data['activity'] if modern_save else None
        self.activity_remaining = data['remaining'] if modern_save else 0
        self.session_duration = data['session_duration'] if modern_save else 0
        self.session_elapsed = data['session_elapsed'] if modern_save else 0
        self.post_meal_groom = bool(data and data.get('post_meal_groom', False))
        self.init_sickness(data)
        self.auto_meow_pending = False
        self.save_elapsed = 0
        self.paused_food_delay = None
        self.save_error = self.store.error if self.store else None
        timeout = data['settings']['idle_timeout'] if data else 600
        self.activity_clock = ActivityClock(clock(), self.cursor_position(), timeout)
        self.game_ready = True
        self.sleep_in = self.groom_in = float('inf')
        self.enter_state('idle', float('inf'))
        restore_dead = bool(data and data.get('dead', False)) or self.needs.fullness <= 0
        if data and not restore_dead:
            if self.activity in ('walk', 'sleep'):
                self.enter_state(self.activity, float('inf'))
            if data['food_x'] is not None and data['food_amount'] > 0:
                self.drop_food(data['food_x'])
                self.food.amount = data['food_amount']
            self.pending_food_x = data['pending_food_x']
            if self.food_x is None and self.pending_food_x is not None:
                target, self.pending_food_x = self.pending_food_x, None
                self.drop_food(target)
        self.restoring = False
        if restore_dead:
            self.die(animate=False)
        elif self.vomit_pending:
            self.pending_action = None
            self.start_action('vomit')
        self.save_game()

    @staticmethod
    def cursor_position():
        p = QCursor.pos()
        return p.x(), p.y()

    @property
    def paused(self):
        return self.activity_clock.paused

    def save_game(self):
        if not self.game_ready or self.restoring or self.store is None:
            return
        data = {'version': 2, 'needs': asdict(self.needs), 'dead': self.dead,
                'post_meal_groom': self.post_meal_groom,
                'sickness': {'pending': self.vomit_pending, 'emitted': self.vomit_emitted,
                             'delay_elapsed': self.vomit_delay_elapsed,
                             'recovery_remaining': self.vomit_recovery_remaining},
                'puddles': [p.ground_x for p in self.puddles],
                'schedule': self.schedule.snapshot(),
                'session_duration': self.session_duration, 'session_elapsed': self.session_elapsed,
                'activity': self.activity, 'remaining': max(0, self.activity_remaining),
                'food_x': self.food_x, 'food_amount': self.food.amount,
                'pending_food_x': self.pending_food_x,
                'settings': {'size': self.height(), 'idle_timeout': self.activity_clock.timeout}}
        try:
            self.store.save(data)
        except OSError as exc:
            self.save_error = str(exc)
            print(f'Could not save Desktop Cat: {exc}', file=sys.stderr)

    def closeEvent(self, event):
        self.save_game()
        self.play_toy.close()
        for puddle in self.puddles:
            puddle.close()
        super().closeEvent(event)

    def drop_food(self, x):
        if self.dead:
            return
        super().drop_food(x)
        if self.game_ready:
            self.save_game()

    def food_available(self):
        if self.food_x is None:
            return False
        # An accepted partial meal can finish even after it passes the limit.
        return (not self.game_ready or self.needs.fullness <= 150
                or self.food.amount < 1
                or self.state in ('lower_head', 'eat', 'raise_head'))

    def remove_food(self):
        super().remove_food()
        self.paused_food_delay = None
        if self.game_ready:
            self.save_game()

    def food_approach_running(self):
        return self.game_ready and self.needs.fullness < 50

    def enter_state(self, state, duration):
        if self.dead:
            return
        if self.game_ready:
            if state in ('walk', 'idle', 'sleep'):
                duration = float('inf')
            elif state == 'eat':
                duration = EAT_DURATION * self.food.amount
            elif state == 'groom' and self.session_elapsed > 0:
                # Resume a saved/interrupted session from its neutral pose.
                self.session_duration = max(.01, self.activity_remaining)
                self.session_elapsed = 0
        super().enter_state(state, duration)
        if self.game_ready:
            self.sleep_in = self.groom_in = float('inf')

    def start_action(self, name):
        if self.dead:
            return
        if name in ('pet_start', 'pet_once'):
            self.pet_reward_active = True
            self.pet_attention_seconds = 0.0
        if self.game_ready and name == 'meow' and self.auto_meow_pending:
            self.auto_meow_pending = False
            self.needs.acknowledge_meow(self.rng)
        super().start_action(name)

    def request_action(self, name):
        if self.dead or (self.game_ready and (self.paused or self.vomit_pending)):
            return
        self.drop_rest_remaining = 0.0
        self.stop_interacting(keep_toy=self.auto_meow_pending)
        super().request_action(name)

    def request_sleep(self):
        if self.dead or (self.game_ready and self.vomit_pending):
            return
        self.drop_rest_remaining = 0.0
        self.stop_interacting()
        if self.game_ready:
            if not self.paused:
                duration = nap_duration(self.needs.fullness, self.rng)
                if duration is None:
                    return
                self.activity = 'sleep'
                self.activity_remaining = duration
                self.schedule.break_groom_streak()
        else:
            super().request_sleep()

    def request_groom(self):
        if self.dead or (self.game_ready and (self.vomit_pending or self.needs.fullness > 110 or self.needs.attention < 50)):
            return
        self.stop_interacting()
        if self.game_ready:
            if not self.paused:
                self.set_activity('groom', self.rng.uniform(10, 20))
        else:
            super().request_groom()

    def manual_wake(self):
        if self.dead or self.vomit_pending:
            return
        self.stop_interacting()
        self.activity = None
        self.request_wake()

    def step(self):
        now = self.clock()
        was_paused = self.paused
        active_dt, visual_dt = self.activity_clock.sample(now, self.cursor_position())
        if self.paused and not was_paused:
            self.pending_action = None
            self.auto_meow_pending = False
            self.needs.meow_progress = 0
            if self.food_timer.isActive():
                self.paused_food_delay = max(1, self.food_timer.remainingTime())
                self.food_timer.stop()
            self.save_game()
        elif was_paused and not self.paused:
            if self.paused_food_delay is not None:
                self.food_timer.start(self.paused_food_delay)
                self.paused_food_delay = None
        self.advance_game(active_dt, visual_dt)
        self.position_on_desktop()
        self.update()
        if self.food.isVisible():
            self.food.update()
        for puddle in self.puddles:
            puddle.update()

    def advance(self, dt):
        """Deterministic unpaused entry point for tests and previews."""
        self.advance_game(0 if self.paused else dt, dt)

    def advance_game(self, active_dt, visual_dt):
        if self.dead:
            self.advance_death(visual_dt)
            return
        self.needs.advance(active_dt)
        if self.needs.fullness > 110:
            self.playing = False
        if self.needs.fullness <= 0:
            self.die()
            return
        self.save_elapsed += active_dt
        if self.dragging:
            return
        if self.paused:
            self.stop_interacting()
        self.update_play_toy(active_dt)
        if self.advance_sickness(visual_dt, active_dt):
            pass
        elif self.advance_interaction(visual_dt):
            pass
        elif self.paused:
            self.advance_paused(visual_dt)
        elif self.drop_rest_remaining > 0 and not self.food_available():
            self.drop_rest_remaining = max(0.0, self.drop_rest_remaining - active_dt)
            if self.state != 'idle':
                self.enter_state('idle', float('inf'))
            self.animation_time += visual_dt
            self.idle_animation.advance(visual_dt, True)
            self.schedule.advance(active_dt)
            self.schedule.record('idle', active_dt, self.needs.fullness, self.needs.attention)
        else:
            self.drop_rest_remaining = 0.0
            self.schedule.advance(active_dt)
            if self.post_meal_groom and (self.needs.fullness < 30 - 1e-9
                                        or self.needs.fullness > 110 or self.needs.attention < 50 or self.activity != 'groom'):
                self.post_meal_groom = False
            if (self.activity is not None and activity_shares(self.needs.fullness, self.needs.attention)[self.activity] == 0
                    and not (self.activity == 'groom' and self.post_meal_groom)):
                self.activity = None
            self.advance_active(visual_dt, active_dt)
        if self.save_elapsed >= 60:
            self.save_elapsed = 0
            self.save_game()
        self.update_play_toy()

    def update_play_toy(self, dt=0):
        if not self.dead and not self.paused and not self.food_available():
            self.play_toy.advance(dt, self.cursor_position())
        else:
            self.play_toy.cancel()

    def die(self, animate=True):
        """Death is terminal and saved before playing the one-shot visual."""
        if self.dead:
            return
        self.dead = True
        self.dragging = False
        self.drag_origin = None
        self.drop_rest_remaining = 0.0
        self.vomit_pending = self.vomit_emitted = False
        self.vomit_recovery_remaining = self.vomit_delay_elapsed = 0.0
        self.post_meal_groom = False
        self.stop_interacting()
        self.needs.fullness = 0
        self.needs.meow_progress = 0
        self.activity = None
        self.activity_remaining = self.session_duration = self.session_elapsed = 0
        self.pending_action = None
        self.auto_meow_pending = False
        self.happy_time = None
        self.food_timer.stop()
        self.paused_food_delay = None
        self.food_x = self.pending_food_x = None
        self.food.amount = 0
        self.food.hide()
        self.state = 'dying' if animate else 'dead'
        self.death_elapsed = 0
        self.frame_index = 0 if animate else len(self.death_frames) - 1
        if not animate:
            self.timer.stop()
        self.save_game()
        self.update()

    def advance_death(self, dt):
        if self.state == 'dead':
            return
        self.death_elapsed += max(0, dt)
        end = 0.0
        for index, duration in enumerate(self.death_durations[:-1]):
            end += duration
            if self.death_elapsed < end:
                self.frame_index = index
                return
        self.frame_index = len(self.death_frames) - 1
        self.state = 'dead'
        self.timer.stop()

    def request_wake(self):
        if not self.dead:
            super().request_wake()

    def prepare_sprite(self, frame):
        if not self.game_ready or self.dead or self.needs.fullness <= 110:
            return frame
        key = frame.cacheKey()
        if key not in self.sick_color_cache:
            self.sick_color_cache[key] = green_white_fur(frame)
        return self.sick_color_cache[key]

    def paint_sprite(self, painter):
        if not self.dead:
            frame = None
            if self.game_ready and self.needs.happiness < 50:
                if self.state == 'idle' and self.happy_time is None:
                    frame = self.sick_idle_frame
                elif self.state in ('walk', 'stop') or (self.state == 'walk_to_food' and not self.food_approach_running()):
                    frame = self.sick_walk_frames[self.frame_index]
            if frame is not None:
                if self.needs.fullness <= 110:
                    key = frame.cacheKey()
                    if key not in self.unhappy_color_cache:
                        self.unhappy_color_cache[key] = neutral_sick_muzzle(frame)
                    frame = self.unhappy_color_cache[key]
                frame = self.prepare_sprite(frame)
                scale = self.height()/440
                side = 512*scale
                painter.save()
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                if self.direction < 0:
                    painter.translate(self.width(), 0)
                    painter.scale(-1, 1)
                painter.drawPixmap(QRectF((self.width()-side)/2, self.height()-480*scale, side, side), frame, QRectF(frame.rect()))
                painter.restore()
                return
            return super().paint_sprite(painter)
        frame = self.death_frames[self.frame_index]
        scale = self.height() / 440
        side = 512 * scale
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # Never mirror the gravestone: RIP must remain readable in either direction.
        painter.drawPixmap(QRectF((self.width() - side) / 2,
                                 self.height() - 480 * scale, side, side),
                           frame, QRectF(frame.rect()))

    def advance_paused(self, dt):
        # Finish a visual action, then settle. Food and gameplay remain frozen.
        food_x, amount, pending_food = self.food_x, self.food.amount, self.pending_food_x
        self.food_x = self.pending_food_x = None
        self.pending_action = None
        self.stretch_after_wake = False
        self.happy_time = None
        self.wake_requested = False
        if self.state == 'eat':
            self.enter_state('raise_head', .75)
        elif self.state == 'walk_to_food':
            self.enter_state('walk', float('inf'))
        if self.state == 'walk':
            self.state_remaining = 0
        elif self.state == 'idle':
            self.enter_state('lie_down', SLEEP_TRANSITION_DURATION)
        if self.state != 'sleep':
            Cat.advance(self, dt)
        self.food_x, self.food.amount, self.pending_food_x = food_x, amount, pending_food
        if food_x is not None and amount > 0:
            self.food.show()
        self.sleep_in = self.groom_in = float('inf')

    def advance_active(self, dt, active_dt):
        # Feeding outranks attention requests; never queue a backlog of meows.
        if self.food_available() and self.auto_meow_pending:
            self.pending_action = None
            self.auto_meow_pending = False
        if (not self.food_available() and not self.post_meal_groom and self.needs.meow_due and self.state != 'meow'
                and self.pending_action is None and self.happy_time is None):
            self.auto_meow_pending = True
            self.request_action('meow')
        if self.auto_meow_pending and not self.needs.meow_due:
            self.pending_action = None
            self.auto_meow_pending = False
        # Progress only while actually performing the selected ordinary activity.
        if not self.food_available() and self.pending_action is None:
            if self.state == self.activity:
                consumed_time = min(active_dt, max(0, self.activity_remaining))
                self.schedule.record(self.activity, consumed_time, self.needs.fullness, self.needs.attention)
                self.activity_remaining -= consumed_time
                if self.activity_remaining <= 0 and self.activity != 'groom':
                    self.activity = None
            if self.activity is None and self.state in ('walk', 'idle', 'sleep'):
                self.set_activity(*self.schedule.choose(self.needs.fullness, self.rng, self.needs.attention))
            self.route_activity()
        if self.pending_action is not None:
            if self.state == 'sleep':
                self.request_wake()
            elif self.state == 'idle' and self.action_clips[self.pending_action].entry_pose == 'standing':
                self.enter_state('stand_up', TRANSITION_DURATION)
        # Route walking requests at a gait boundary using the base runner.
        previous_state, amount = self.state, self.food.amount
        if self.state == 'groom':
            self.advance_groom_session(active_dt)
        else:
            Cat.advance(self, dt)
        if previous_state == 'eat':
            consumed = max(0, amount - self.food.amount)
            self.needs.feed(consumed)
            if self.state == 'raise_head' and self.food.amount == 0:
                # Fractional bites can sum to 29.9999999999999 at the boundary.
                self.post_meal_groom = (30 - 1e-9 <= self.needs.fullness <= 110
                                        and self.needs.attention >= 50)
                if self.post_meal_groom:
                    self.pending_action = None
                    self.auto_meow_pending = False
                    self.stretch_after_wake = False
                    self.set_activity('groom', self.rng.uniform(10, 20))
            if int(amount * 4) != int(self.food.amount * 4) or self.state != 'eat':
                self.save_game()
        if previous_state == 'raise_head' and self.state == 'walk' and self.post_meal_groom and not self.food_available():
            self.enter_state('stop', .2)
        self.sleep_in = self.groom_in = float('inf')

    def set_activity(self, name, duration):
        self.drop_rest_remaining = 0.0
        self.activity, self.activity_remaining = name, duration
        if name == 'groom':
            self.session_duration, self.session_elapsed = duration, 0.0

    def advance_groom_session(self, dt):
        # Fit whole animation loops into a 10–20s session. Small playback-rate
        # adjustments let every session finish at the exact seated endpoint.
        duration = max(.01, self.session_duration)
        loops = max(1, round(duration / GROOM_DURATION))
        period = duration / loops
        before = self.session_elapsed
        self.session_elapsed = min(duration, before + dt)
        interrupted = (self.food_available() or self.pending_action is not None
                       or self.activity != 'groom')
        crossed_endpoint = int(self.session_elapsed / period) > int(before / period)
        if self.session_elapsed >= duration or (interrupted and crossed_endpoint):
            self.schedule.finish_groom()
            self.post_meal_groom = False
            if self.activity == 'groom':
                self.activity = None
            self.enter_state('idle', float('inf'))
            return
        elapsed = (self.session_elapsed % period) / period * GROOM_DURATION
        # The base runner can finish this current loop when inactivity pauses.
        self.animation_time = elapsed
        self.state_remaining = GROOM_DURATION - elapsed
        end = 0
        for frame, hold in GROOM_SEQUENCE:
            end += hold
            if elapsed < end:
                self.frame_index = frame
                break

    def route_activity(self):
        if self.state == self.activity or self.activity is None:
            return
        if self.state == 'sleep':
            self.request_wake()
        elif self.state == 'walk':
            self.state_remaining = 0
        elif self.state == 'idle' and self.idle_animation.frame == 0 and self.happy_time is None:
            if self.activity == 'walk' or self.stretch_after_wake:
                self.enter_state('stand_up', TRANSITION_DURATION)
            elif self.activity == 'sleep':
                self.enter_state('lie_down', SLEEP_TRANSITION_DURATION)
            elif self.activity == 'groom':
                self.enter_state('groom', GROOM_DURATION)

    def stop_interacting(self, keep_toy=False):
        self.pet_held = self.playing = False
        self.pet_reward_active = False
        self.pet_attention_seconds = 0.0
        if not keep_toy:
            self.play_toy.cancel()
        if self.pending_action == 'pet_start':
            self.pending_action = None

    def begin_petting(self):
        if self.dead or self.paused or self.vomit_pending:
            return
        self.drop_rest_remaining = 0.0
        self.playing = False
        self.play_toy.cancel()
        self.pet_held = True
        self.activity = None
        self.happy_time = None
        self.pending_action = None
        self.auto_meow_pending = False

    def toggle_play(self):
        if self.dead or self.paused:
            return
        self.drop_rest_remaining = 0.0
        enabled = self.play_toy.phase == 'hidden'
        self.stop_interacting()
        self.playing = enabled and self.needs.fullness <= 110 and not self.vomit_pending
        if enabled:
            self.play_toy.launch(self.cursor_position())
        if self.playing:
            self.activity = None
            self.pending_action = None
            self.auto_meow_pending = False
            self.happy_time = None

        self.update_play_toy()

    def resume_from_standing(self):
        if self.vomit_pending:
            self.pending_action = None
            self.stretch_after_wake = False
            self.start_action('vomit')
            return
        if self.food_available():
            self.stretch_after_wake = False
            if self.pending_action == 'stretch':
                self.pending_action = None
        if self.playing and not self.food_available() and not self.paused:
            self.stretch_after_wake = False
            self.enter_state('run', float('inf'))
        else:
            super().resume_from_standing()

    def advance_interaction(self, dt):
        """Explicit interactions suspend routine selection, but not hunger."""
        if self.food_available():
            self.playing = False
        pet_state = self.state.startswith('pet_')
        if pet_state or self.state == 'paw':
            if (self.pet_reward_active and self.pet_held and not self.paused
                    and self.state in ('pet_start', 'pet_loop')):
                self.pet_attention_seconds += dt
            self.animation_time += dt
            clip = self.action_clips[self.state]
            self.frame_index = clip.frame_at(self.animation_time)
            if self.animation_time >= clip.duration:
                if pet_state:
                    if self.state == 'pet_end':
                        if self.pet_reward_active and not self.paused and not self.food_available():
                            points = 5 + 5 * int((self.pet_attention_seconds + 1e-8) / 5)
                            self.reward_attention(points)
                        self.pet_reward_active = False
                        self.enter_state('idle', float('inf'))
                    else:
                        self.start_action('pet_loop' if self.pet_held and not self.paused and not self.food_available() else 'pet_end')
                else:
                    # End after the complete four-cycle play sequence.
                    # Preserve a petting hold begun while he was pawing.
                    if (self.playing and not self.paused and not self.food_available()
                            and self.play_toy.phase == 'landed'):
                        self.reward_attention(10)
                    self.playing = False
                    self.play_toy.cancel()
                    self.activity = None
                    self.resume_from_standing()
            return True
        if self.state in ('run', 'wait_ball'):
            if not self.playing or self.paused or self.food_available():
                self.enter_state('walk', float('inf'))
                self.state_remaining = 0
                return True
            area = QApplication.primaryScreen().availableGeometry()
            lo, hi = area.left(), max(area.left(), area.right()+1-self.width())
            ball_delta = self.play_toy.center_x - (self.position_x + self.width()/2)
            facing = (1 if ball_delta > 0 else -1) if abs(ball_delta) > 1 else self.direction
            # The extended paw reaches ~150 px beyond the 512px sprite anchor.
            # Leave the ball just beyond that toe, rather than under his body.
            reach = 150 * self.height()/440 + self.play_toy.width()/2 + 2
            target = max(lo, min(hi, self.play_toy.center_x - self.width()/2 - facing * reach))
            delta = target - self.position_x
            if self.direction != facing:
                self.face_and_resume(facing, 'run', float('inf'))
            elif abs(delta) <= 1:
                if self.play_toy.phase == 'landed':
                    self.start_action('paw')
                elif self.state != 'wait_ball':
                    self.enter_state('wait_ball', float('inf'))
            else:
                if self.state == 'wait_ball':
                    self.enter_state('run', float('inf'))
                self.position_x += (1 if delta > 0 else -1) * min(abs(delta), self.height()*1.5*dt)
                self.animation_time += dt
                self.frame_index = int(self.animation_time*12.5) % 8
            return True
        # Eating and food approaches retain priority, including partial meals.
        if self.food_available() or self.post_meal_groom or not (self.pet_held or self.playing):
            return False
        self.stretch_after_wake = False
        if self.state in ('sleep', 'lie_down'):
            self.request_wake()
        elif self.state == 'idle':
            if self.pet_held:
                self.start_action('pet_start')
            else:
                self.enter_state('stand_up', TRANSITION_DURATION)
        elif self.state == 'walk':
            if self.playing:
                self.enter_state('run', float('inf'))
            else:
                self.state_remaining = 0
        if self.state == 'groom':
            self.advance_groom_session(dt)
        elif self.state not in ('run', 'pet_start'):
            Cat.advance(self, dt)
        return True

    def reward_attention(self, points):
        self.needs.give_attention(points)
        self.save_game()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pet_held = False
            self.drag_origin = None
            if self.dragging:
                self.dragging = False
                self.position_on_desktop()
                self.enter_state('idle', float('inf'))
                self.activity = None
                self.drop_rest_remaining = 180.0
                self.update()
        super().mouseReleaseEvent(event)

    def position_on_desktop(self):
        if not self.dragging:
            super().position_on_desktop()

    def mouseMoveEvent(self, event):
        if self.drag_origin is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        if self.dead or self.paused or self.vomit_pending:
            return
        cursor = event.globalPosition().toPoint()
        distance = cursor - self.drag_origin
        # Allow petting movements, with a larger gesture needed to pick him up.
        threshold = 80
        if not self.dragging and distance.x() ** 2 + distance.y() ** 2 < threshold ** 2:
            return
        if not self.dragging:
            self.stop_interacting()
            self.pending_action = None
            self.auto_meow_pending = False
            self.post_meal_groom = False
            self.activity = None
            self.dragging = True
            self.enter_state('idle', float('inf'))
        position = cursor - self.drag_offset
        self.position_x = float(position.x())
        self.move(position)
        self.update()
        event.accept()

    def build_context_menu(self):
        menu = QMenu(self)
        if self.dead:
            menu.addAction('Dead').setEnabled(False)
        else:
            add_happiness_meter(menu, self.needs)
            menu.addSeparator()
            if self.debug:
                menu.addAction(f'Fullness: {self.needs.fullness:.1f}%').setEnabled(False)
                menu.addAction(f'Attention: {self.needs.attention:.1f}%').setEnabled(False)
                if self.needs.fullness > 110:
                    menu.addAction('Feeling sick from overeating').setEnabled(False)
                shares = activity_shares(self.needs.fullness, self.needs.attention)
                menu.addAction(f"Routine targets: {shares['sleep']:.0%} sleep, {shares['groom']:.0%} grooming").setEnabled(False)
            if self.paused or self.debug:
                menu.addAction('Paused — move mouse to resume' if self.paused else 'Gameplay active').setEnabled(False)
            if self.paused or self.debug:
                menu.addSeparator()
            menu.addAction(care_icon('pet'), 'Pet (click and hold)', lambda: self.request_action('pet_once')).setEnabled(
                not self.paused and not self.vomit_pending)
            menu.addAction(care_icon('play'), 'Stop playing' if self.play_toy.phase != 'hidden' else 'Play', self.toggle_play).setEnabled(not self.paused)
            menu.addAction(care_icon('feed'), 'Feed', lambda: self.food_timer.start(3000)).setEnabled(not self.paused)
            if self.debug:
                menu.addSeparator()
                menu.addAction('Groom', self.request_groom).setEnabled(
                    not self.paused and self.needs.fullness <= 110 and self.needs.attention >= 50)
                for name, label in (('meow', 'Meow'), ('stretch', 'Stretch'), ('turn', 'Turn around'), ('bathroom', 'Use litter tray')):
                    menu.addAction(label, lambda checked=False, n=name: self.request_action(n)).setEnabled(not self.paused)
                menu.addAction('Wake up' if self.state == 'sleep' else 'Take a nap',
                               self.manual_wake if self.state == 'sleep' else self.request_sleep).setEnabled(not self.paused)
                menu.addAction('Die (debug)', lambda: self.die())
        if self.save_error:
            menu.addAction(f'Save warning: {self.save_error}').setEnabled(False)
        menu.addSeparator()
        menu.addAction('Exit', QApplication.instance().quit)
        return menu

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            menu = self.build_context_menu()
            menu.exec(event.globalPosition().toPoint())
            menu.deleteLater()
        elif not self.dead and event.button() == Qt.MouseButton.LeftButton:
            self.drag_origin = event.globalPosition().toPoint()
            self.drag_offset = self.drag_origin - self.pos()
            self.begin_petting()


def default_save_path():
    from pathlib import Path
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)) / 'state.json'
