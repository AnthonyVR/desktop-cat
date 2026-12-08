"""Gameplay rules independent of Qt; times are unpaused seconds."""
from dataclasses import dataclass
from datetime import date
import json
import math
import random
from pathlib import Path
import os
import time

# Lower-inclusive ranges; 60 itself remains in the first vocal range.
MEOW_RATES = ((50, .5), (40, 1), (30, 3), (20, 15), (10, 60), (5, 180))
ATTENTION_MEOW_RATES = ((70, 0), (60, 1), (50, 3), (40, 6),
                        (30, 12), (20, 24), (10, 36), (5, 60))
# Percentages are time budgets, never per-choice probabilities.
SLEEP_SHARES = ((80, .65), (60, .60), (40, .60), (30, .40), (20, .20), (5, 0), (0, 0))
NAP_RANGES = ((80, 1200, 2400), (60, 600, 1500), (40, 300, 900),
              (30, 180, 480), (20, 60, 300))
DURATIONS = {'sleep': (60, 2400), 'walk': (10, 30), 'idle': (10, 90),
             'groom': (10, 20)}
HUNGER_PER_SECOND = 10 / 3600
ATTENTION_PER_SECOND = 5 / 1800
BOWL_POINTS = 25


def food_comfort(fullness):
    """Comfort rises to a full stomach, then falls with overfeeding."""
    points = ((0, 0), (100, 100), (100 + 25 / 3, 90), (110, 100 / 3),
              (120, 25), (130, 20), (150, 15))
    fullness = max(0, fullness)
    for (lo, a), (hi, b) in zip(points, points[1:]):
        if fullness <= hi:
            return a + (b - a) * (fullness - lo) / (hi - lo)
    return 15.0


def hunger_band(fullness):
    return next(lower for lower, _ in SLEEP_SHARES if fullness >= lower)


def nap_duration(fullness, rng=None):
    if fullness > 110:
        return None
    for lower, shortest, longest in NAP_RANGES:
        if fullness >= lower:
            return (rng or random).uniform(shortest, longest)
    return None


def activity_shares(fullness, attention=100):
    sleep = 0 if fullness > 110 else next(
        share for lower, share in SLEEP_SHARES if fullness >= lower)
    groom = .10 if 40 <= fullness <= 110 and attention >= 50 else 0
    # Preserve the previous walk:sit ratio in the remaining awake time.
    walk_fraction = .4 if fullness >= 40 else 5 / 6 if fullness >= 20 else .9
    rest = 1 - sleep - groom
    return {'sleep': sleep, 'walk': rest * walk_fraction,
            'groom': groom, 'idle': rest * (1 - walk_fraction)}


def meow_rate(fullness):
    if fullness > 130:
        return 60
    if fullness > 120:
        return 30
    if fullness > 110:
        return 12
    if fullness > 60:
        return 0
    for lower, rate in MEOW_RATES:
        if fullness >= lower:
            return rate
    return None  # Continuous animation, not an infinite numerical rate.


def attention_meow_rate(attention):
    for lower, rate in ATTENTION_MEOW_RATES:
        if attention >= lower:
            return rate
    return None


def time_to_lower_band(value, boundaries, decay):
    if value <= 1e-9:
        return float('inf')
    lower = max((x for x in boundaries if x < value - 1e-9), default=0)
    return (value - lower) / decay


@dataclass
class Needs:
    fullness: float = 50.0
    meow_progress: float = 0.0
    sickness_meow_factor: float = 1.0
    attention: float = 60.0

    @property
    def happiness(self):
        """Derived percentage; never saved as an independent need."""
        comfort = food_comfort(self.fullness)
        attention = max(0, min(100, self.attention))
        total = comfort + attention
        return 2 * comfort * attention / total if total else 0.0

    def vocal_rate(self, fullness=None, attention=None):
        f = self.fullness if fullness is None else fullness
        a = self.attention if attention is None else attention
        food_rate, attention_rate = meow_rate(f), attention_meow_rate(a)
        if food_rate is None or attention_rate is None:
            return None
        # Pick the strongest cause, never add rates. Only sickness uses jitter.
        if f > 110 and food_rate > attention_rate:
            return max(attention_rate, food_rate / self.sickness_meow_factor)
        return max(food_rate, attention_rate)

    def advance(self, seconds):
        # Integrate across thresholds, so the result does not depend on tick size.
        seconds = max(0, seconds)
        while seconds > 1e-8:
            f = self.fullness
            a = self.attention
            rate = self.vocal_rate(max(0, f - 1e-9), max(0, a - 1e-9))
            span = min(seconds,
                       time_to_lower_band(f, (0, 5, 10, 20, 30, 40, 50, 60, 110, 120, 130), HUNGER_PER_SECOND),
                       time_to_lower_band(a, (0, 5, 10, 20, 30, 40, 50, 60, 70), ATTENTION_PER_SECOND))
            if rate == 0:
                self.meow_progress = 0
            elif rate is not None:
                self.meow_progress = min(1, self.meow_progress + rate * span / 3600)
            self.fullness = max(0, f - HUNGER_PER_SECOND * span)
            self.attention = max(0, a - ATTENTION_PER_SECOND * span)
            seconds -= span

    def feed(self, fraction):
        self.fullness += BOWL_POINTS * max(0, fraction)
        if self.vocal_rate() == 0:
            self.meow_progress = 0

    def give_attention(self, points):
        self.attention = min(100, max(0, self.attention + points))
        if self.vocal_rate() == 0:
            self.meow_progress = 0

    @property
    def meow_due(self):
        rate = self.vocal_rate()
        return rate is None or (rate > 0 and self.meow_progress >= 1)

    def acknowledge_meow(self, rng=None):
        self.meow_progress = 0
        if self.fullness > 110:
            self.sickness_meow_factor = (rng or random).uniform(.8, 1.2)


class ActivitySchedule:
    """Measured time budgets: positive balance means an activity is owed time.

    Nap lengths are sampled from fullness-dependent ranges. Ordinary activity time
    accrues each target share, and performing an activity spends its balance.
    Constraints may delay a session, but its time debt survives the delay.
    """
    def __init__(self, data=None):
        data = data or {}
        self.balance = dict(data.get('balance', {name: 0.0 for name in DURATIONS}))
        self.groom_cooldown = data.get('groom_cooldown', 0.0)
        self.groom_streak = data.get('groom_streak', 0)

    def snapshot(self):
        return {'balance': dict(self.balance), 'groom_cooldown': self.groom_cooldown,
                'groom_streak': self.groom_streak}

    def advance(self, seconds):
        self.groom_cooldown = max(0, self.groom_cooldown - seconds)

    def record(self, name, seconds, fullness, attention=100):
        for activity, share in activity_shares(fullness, attention).items():
            self.balance[activity] += share * seconds
        self.balance[name] -= seconds

    def finish_groom(self):
        self.groom_streak += 1
        if self.groom_streak >= 2:
            self.groom_streak = 0
            self.groom_cooldown = 60.0

    def break_groom_streak(self):
        if self.groom_streak:
            self.groom_streak = 0
            self.groom_cooldown = 60.0

    def choose(self, fullness, rng=None, attention=100):
        shares = activity_shares(fullness, attention)
        if shares['sleep'] and self.balance['sleep'] >= -1e-6:
            name = 'sleep'
        else:
            eligible = ['walk', 'idle']
            if shares['groom'] and self.groom_cooldown <= 0:
                eligible.append('groom')
            if 'groom' in eligible and self.groom_streak and self.balance['groom'] > 0:
                name = 'groom'
            else:
                name = max(eligible, key=lambda n: self.balance[n])
        if name != 'groom':
            self.break_groom_streak()
        if name == 'sleep':
            return name, nap_duration(fullness, rng)
        lo, hi = DURATIONS[name]
        # Spend the currently owed time, allowing for time earned during the
        # activity itself. Session limits keep changes gradual and bounded.
        owed = self.balance[name] / max(.01, 1 - shares[name])
        return name, min(hi, max(lo, owed))


class ActivityClock:
    """Mouse-only inactivity; large callback gaps (including suspend) never catch up."""
    def __init__(self, now, cursor, timeout=600):
        self.last_tick = now
        self.last_motion = now
        self.cursor = cursor
        self.timeout = timeout
        self.paused = False

    def sample(self, now, cursor):
        elapsed = max(0, now - self.last_tick)
        gap = elapsed > 5
        previous_paused = self.paused
        moved = cursor != self.cursor
        if gap:
            self.paused = True
        if moved:
            self.cursor = cursor
            self.last_motion = now
            self.paused = False
        elif now - self.last_motion >= self.timeout:
            self.paused = True
        active = 0 if previous_paused or gap else min(elapsed, max(0, self.last_motion + self.timeout - self.last_tick))
        self.last_tick = now
        return active, min(elapsed, .1)


def finite_number(value, low=0, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('Expected finite number')
    if value < low or (high is not None and value > high):
        raise ValueError('Number outside save range')
    return float(value)


class SaveStore:
    def __init__(self, path):
        self.path = Path(path)
        self.error = None

    def load(self):
        if not self.path.exists():
            return None
        try:
            data = json.loads(self.path.read_text())
            if data['version'] not in (1, 2):
                raise ValueError('Unsupported save version')
            active_dates = data.get('active_dates', [])
            if not isinstance(active_dates, list):
                raise ValueError('Invalid active dates')
            for day in active_dates:
                if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
                    raise ValueError('Invalid active date')
            needs = data['needs']
            puddles = data.get('puddles', [])
            if not isinstance(puddles, list):
                raise ValueError('Invalid puddles')
            for x in puddles:
                finite_number(x, -1000000, 1000000)
            health = data.get('sickness', {'pending': False, 'emitted': False})
            if not isinstance(health, dict) or any(type(health.get(k)) is not bool for k in ('pending', 'emitted')):
                raise ValueError('Invalid sickness state')
            if health['emitted'] and not health['pending']:
                raise ValueError('Invalid vomiting progress')
            finite_number(health.get('delay_elapsed', 0), 0, 10)
            finite_number(health.get('recovery_remaining', 0), 0, 8)
            if 'dead' in data and not isinstance(data['dead'], bool):
                raise ValueError('Invalid death flag')
            if 'post_meal_groom' in data and not isinstance(data['post_meal_groom'], bool):
                raise ValueError('Invalid post-meal grooming flag')
            finite_number(needs['fullness'])
            # Legacy saves stored a fixed 0–10 placeholder; discard it.
            if 'happiness' in needs:
                finite_number(needs.pop('happiness'), 0, 10)
            finite_number(needs['meow_progress'], 0, 1)
            finite_number(needs.get('sickness_meow_factor', 1), .8, 1.2)
            finite_number(needs.get('attention', 60), 0, 100)
            if data['activity'] not in (*DURATIONS, None):
                raise ValueError('Unknown activity')
            finite_number(data['remaining'])
            finite_number(data.get('bathroom_remaining', 0), 0, 4 * 3600)
            finite_number(data['food_amount'], 0, 1)
            finite_number(data.get('meal_end_amount', 0), 0, data['food_amount'])
            if type(data.get('food_waiting', False)) is not bool:
                raise ValueError('Invalid leftover food flag')
            for key in ('food_x', 'pending_food_x'):
                if data[key] is not None:
                    finite_number(data[key], -1000000, 1000000)
            finite_number(data['settings']['idle_timeout'], 1, 86400)
            finite_number(data['settings']['size'], 60, 400)
            if data['version'] == 2:
                schedule = data['schedule']
                for name in DURATIONS:
                    finite_number(schedule['balance'][name], -1e9, 1e9)
                finite_number(schedule['groom_cooldown'], 0, 60)
                if schedule['groom_streak'] not in (0, 1):
                    raise ValueError('Invalid grooming streak')
                finite_number(data['session_duration'])
                finite_number(data['session_elapsed'])
                if data['session_elapsed'] > data['session_duration']:
                    raise ValueError('Invalid session progress')
            return data
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.error = str(exc)
            # Preserve the bad file instead of overwriting the only evidence.
            backup = self.path.with_name(self.path.name + f'.invalid-{time.time_ns()}')
            try:
                self.path.replace(backup)
            except OSError:
                pass
            return None

    def save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        with temp.open('w') as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, self.path)
