from pathlib import Path
import random
import tempfile
import unittest
from PySide6.QtWidgets import QApplication
from gameplay import GameCat
from cat import EAT_DURATION


class GameplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pet = GameCat(rng=random.Random(4))
        self.pet.timer.stop()

    def tearDown(self):
        self.pet.close()

    def until(self, condition, limit=5000):
        for _ in range(limit):
            self.pet.advance(.02)
            if condition():
                return
        self.fail(f'Timed out in {self.pet.state}, target {self.pet.activity}')

    def test_meal_and_overfeeding(self):
        p = self.pet
        p.needs.fullness = 95
        p.drop_food(p.position_x + p.mouth_offset(1))
        elapsed = 0
        while not p.food_waiting and elapsed < 50:
            p.advance(.02)
            elapsed += .02
        self.assertTrue(p.food_waiting)
        self.assertAlmostEqual(p.food.amount, .4)
        self.assertAlmostEqual(p.needs.fullness, 110 - elapsed * 10 / 3600, places=6)

    def test_waiting_food_skips_wake_stretch(self):
        p = self.pet
        p.enter_state('sleep', 500)
        p.drop_food(500)
        for _ in range(5000):
            p.advance(.02)
            self.assertNotEqual(p.state, 'stretch')
            if p.state == 'eat':
                break
        else:
            self.fail('Did not reach food')

    def test_overfull_refuses_new_food_but_finishes_accepted_bowl(self):
        p = self.pet
        p.needs.fullness = 150.01
        p.drop_food(500)
        self.assertIsNotNone(p.food_x)
        self.assertTrue(p.food.isVisible())
        self.assertFalse(p.food_available())
        self.assertIsNone(p.pending_food_x)
        p.needs.fullness = 150
        p.drop_food(500)
        self.assertIsNotNone(p.food_x)
        self.until(lambda: p.state == 'eat')
        self.until(lambda: p.needs.fullness > 150)
        p.drop_food(600)
        self.assertEqual(p.pending_food_x, 600)
        with tempfile.TemporaryDirectory() as directory:
            from behaviour import SaveStore
            p.store = SaveStore(Path(directory) / 'state.json')
            p.save_game()
            restored = GameCat(save_path=p.store.path)
            restored.timer.stop()
            try:
                self.assertEqual(restored.food_x, p.food_x)
                self.assertAlmostEqual(restored.food.amount, p.food.amount)
                self.assertEqual(restored.needs.sickness_meow_factor,
                                 p.needs.sickness_meow_factor)
            finally:
                restored.close()
                p.store = None
        self.until(lambda: p.state == 'raise_head')
        self.assertGreater(p.needs.fullness, 157)
        self.assertLessEqual(p.needs.fullness, 150 + 25 / 3)
        self.assertAlmostEqual(p.food.amount, 2 / 3)

    def test_refused_food_stays_visible_without_interrupting_routine(self):
        p = self.pet
        p.needs.fullness = 160
        p.needs.advance = lambda dt: None
        p.drop_food(500)
        for _ in range(250):
            p.advance(.02)
            self.assertNotIn(p.state, ('walk_to_food', 'lower_head', 'eat'))
        self.assertTrue(p.food.isVisible())
        self.assertEqual(p.food.amount, 1)
        self.assertIsNotNone(p.activity)
        p.needs.fullness = 150
        p.vomit_delay_elapsed = 0
        self.until(lambda: p.state == 'eat')

    def test_sickness_meow_plays_when_due(self):
        p = self.pet
        p.needs.fullness = 125
        p.needs.meow_progress = 1
        self.until(lambda: p.state == 'meow')
        self.assertEqual(p.needs.meow_progress, 0)

    def test_remove_food_saves_without_feeding_remaining_portion(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from behaviour import SaveStore
        p = self.pet
        p.drop_food(500)
        self.until(lambda: p.state == 'eat')
        p.advance(.5)
        fullness = p.needs.fullness
        with tempfile.TemporaryDirectory() as directory:
            p.store = SaveStore(Path(directory) / 'state.json')
            QTest.mouseClick(p.food, Qt.MouseButton.LeftButton)
            data = p.store.load()
            self.assertIsNone(data['food_x'])
            self.assertEqual(data['food_amount'], 0)
            self.assertEqual(data['needs']['fullness'], fullness)
            p.store = None
        for _ in range(100):
            p.advance(.02)
        self.assertLessEqual(p.needs.fullness, fullness)

    def test_post_meal_groom_threshold_uses_resulting_fullness(self):
        p = self.pet
        p.needs.advance = lambda dt: None
        for before in (4, 5, 10, 50, 94.99, 95.01, 96):
            p.stop_interacting()
            p.post_meal_groom = False
            p.activity = None
            p.pending_action = None
            p.enter_state('idle', 50)
            p.needs.fullness = before
            p.drop_food(500)
            self.until(lambda: p.state == 'eat')
            self.until(lambda: p.state == 'raise_head')
            self.assertAlmostEqual(p.needs.fullness, min(110, before+25))
            self.assertEqual(p.post_meal_groom, before >= 5)
            self.until(lambda: p.state != 'raise_head')
            if before >= 5:
                self.until(lambda: p.state == 'groom')
                self.until(lambda: p.state != 'groom')
                self.assertFalse(p.post_meal_groom)

    def test_sickness_blocks_manual_groom_and_ends_existing_session(self):
        p = self.pet
        p.needs.fullness = 120
        p.request_groom()
        self.assertEqual(p.activity, 'groom')
        self.until(lambda: p.state == 'groom')
        p.needs.fullness = 121
        p.post_meal_groom = True
        self.until(lambda: p.state != 'groom')
        self.assertFalse(p.post_meal_groom)
        self.assertNotEqual(p.activity, 'groom')
        p.request_groom()
        self.assertNotEqual(p.activity, 'groom')

    def test_hungry_food_approach_runs_below_fifty_only(self):
        p = self.pet
        p.needs.advance = lambda dt: None
        for fullness, speed in ((49, p.height()*1.5), (50, 48), (75, 48)):
            p.needs.fullness = fullness
            p.position_x = 100
            p.direction = 1
            p.drop_food(600)
            p.start_food_walk()
            self.assertEqual(p.state, 'walk_to_food')
            before = p.position_x
            p.advance(.1)
            self.assertAlmostEqual(p.position_x-before, speed*.1)
            self.assertFalse(p.grab().isNull())
            self.until(lambda: p.state == 'eat')
            self.assertAlmostEqual(p.position_x, p.food_target_x)
            self.until(lambda: p.food_x is None)

    def test_pet_hold_loops_release_exits_and_sleep_can_be_interrupted(self):
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        p = self.pet
        p.enter_state('sleep', 500)
        QTest.mousePress(p, Qt.MouseButton.LeftButton)
        self.until(lambda: p.state == 'pet_loop')
        for _ in range(300):
            p.advance(.02)
            self.assertEqual(p.state, 'pet_loop')
        QTest.mouseRelease(p, Qt.MouseButton.LeftButton)
        self.until(lambda: p.state == 'pet_end')
        self.until(lambda: p.state == 'idle')
        self.assertIsNone(p.activity)
        p.advance(.02)
        self.assertIsNotNone(p.activity)

    def test_menu_petting_plays_once_without_mouse_hold(self):
        p = self.pet
        for state in ('walk', 'sleep'):
            p.enter_state(state, 500)
            p.request_action('pet_once')
            self.until(lambda: p.state == 'pet_once')
            self.assertFalse(p.pet_held)
            self.until(lambda: p.state == 'pet_end')
            self.until(lambda: p.state == 'idle')

    def test_play_chases_turns_paws_and_stops(self):
        p = self.pet
        p.position_x = 250
        p.direction = 1
        target = [600]
        p.cursor_position = lambda: (target[0], 10)
        p.toggle_play()
        self.until(lambda: p.state == 'run')
        before = p.position_x
        p.advance(.2)
        self.assertGreater(p.position_x, before)
        target[0] = 100
        self.until(lambda: p.state == 'turn')
        self.until(lambda: p.state == 'run')
        self.assertEqual(p.direction, -1)
        self.until(lambda: p.state == 'paw')
        self.assertEqual(p.play_toy.phase, 'landed')
        self.assertFalse(p.grab().isNull())
        self.assertTrue(p.play_toy.isVisible())
        self.until(lambda: p.state != 'paw')
        self.assertFalse(p.play_toy.isVisible())
        self.until(lambda: p.activity is not None)
        self.assertFalse(p.playing)
        for _ in range(500):
            p.advance(.02)
            self.assertNotEqual(p.state, 'paw')

    def test_nearby_ball_cannot_be_played_before_it_drops(self):
        p = self.pet
        x = p.position_x + p.width() / 2
        p.cursor_position = lambda: (round(x), 50)
        p.enter_state('walk', 10)
        p.toggle_play()
        for _ in range(145):
            p.advance(.02)
            self.assertNotEqual(p.state, 'paw')
        self.assertEqual(p.play_toy.phase, 'aiming')
        self.assertEqual(p.state, 'wait_ball')
        self.assertEqual(p.frame_index, 0)
        self.until(lambda: p.state == 'paw')
        self.assertEqual(p.play_toy.phase, 'landed')
        self.until(lambda: not p.playing)
        self.assertFalse(p.play_toy.isVisible())

    def test_waiting_for_ball_resumes_chase_and_can_be_cancelled(self):
        p = self.pet
        p.cursor_position = lambda: (round(p.position_x + p.width()/2 + 60), 50)
        p.enter_state('walk', 10)
        p.toggle_play()
        # Put the ball exactly at the reachable paw position.
        reach = 150*p.height()/440 + p.play_toy.width()/2 + 2
        p.play_toy.center_x = p.position_x + p.width()/2 + p.direction*reach
        p.enter_state('run', float('inf'))
        p.advance_interaction(.02)
        self.assertEqual(p.state, 'wait_ball')
        position = p.position_x
        p.advance_interaction(.2)
        self.assertEqual(p.position_x, position)
        self.assertEqual(p.frame_index, 0)
        p.play_toy.center_x += p.direction*30
        p.advance_interaction(.02)
        self.assertEqual(p.state, 'run')
        self.assertNotEqual(p.position_x, position)
        p.enter_state('wait_ball', float('inf'))
        p.toggle_play()
        p.advance_interaction(.02)
        self.assertEqual(p.state, 'walk')

    def test_ball_play_lasts_about_five_seconds_then_finishes(self):
        p = self.pet
        p.cursor_position = lambda: (400, 100)
        p.toggle_play()
        self.until(lambda: p.state == 'paw')
        for _ in range(225):
            p.advance(.02)
            self.assertEqual(p.state, 'paw')
            self.assertTrue(p.play_toy.isVisible())
        for _ in range(15):
            p.advance(.02)
        self.assertNotEqual(p.state, 'paw')
        self.assertFalse(p.playing)
        self.assertFalse(p.play_toy.isVisible())

    def test_petting_hold_during_ball_animation_is_not_lost(self):
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        p = self.pet
        p.cursor_position = lambda: (400, 100)
        p.toggle_play()
        self.until(lambda: p.state == 'paw')
        QTest.mousePress(p, Qt.MouseButton.LeftButton)
        self.until(lambda: p.state == 'pet_loop')
        self.assertTrue(p.pet_held)
        self.assertFalse(p.play_toy.isVisible())
        QTest.mouseRelease(p, Qt.MouseButton.LeftButton)
        self.until(lambda: p.state == 'idle')

    def test_paw_stops_outside_ball_from_both_directions(self):
        p = self.pet
        for start, direction in ((100, 1), (600, -1)):
            p.stop_interacting()
            p.position_x = start
            p.direction = direction
            p.enter_state('walk', 10)
            p.cursor_position = lambda: (400, 100)
            p.toggle_play()
            self.until(lambda: p.state == 'paw')
            self.assertEqual(p.direction, direction)
            toe = p.position_x + p.width()/2 + direction * 150 * p.height()/440
            gap = direction * (p.play_toy.center_x - toe) - p.play_toy.width()/2
            self.assertGreaterEqual(gap, 1)
            self.assertLessEqual(gap, 3)
            self.until(lambda: not p.playing)

    def test_sickness_refuses_play_and_cancels_active_chase(self):
        p = self.pet
        p.needs.fullness = 121
        p.toggle_play()
        self.assertFalse(p.playing)
        self.assertTrue(p.play_toy.isVisible())
        p.toggle_play()
        p.needs.fullness = 120
        p.cursor_position = lambda: (600, 10)
        p.toggle_play()
        self.until(lambda: p.state == 'run')
        p.needs.fullness = 121
        p.advance(.02)
        self.assertFalse(p.playing)
        self.assertNotEqual(p.state, 'run')
        p.needs.fullness = 120
        p.advance(.02)
        self.assertFalse(p.playing)
        p.toggle_play()
        p.toggle_play()
        self.until(lambda: p.state == 'run')

    def test_play_toy_follows_cursor_and_never_takes_input(self):
        from PySide6.QtCore import Qt
        p = self.pet
        pointer = [(100, 100)]
        p.cursor_position = lambda: pointer[0]
        self.assertFalse(p.play_toy.isVisible())
        p.toggle_play()
        self.assertTrue(p.play_toy.isVisible())
        self.assertTrue(p.play_toy.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        self.assertTrue(p.play_toy.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        before = p.play_toy.pos()
        pointer[0] = (200, 200)
        p.advance(.02)
        self.assertNotEqual(p.play_toy.pos(), before)
        area = self.app.primaryScreen().geometry()
        pointer[0] = (area.right(), area.bottom())
        p.advance(.02)
        self.assertTrue(area.contains(p.play_toy.geometry()))
        p.toggle_play()
        self.assertFalse(p.play_toy.isVisible())

    def test_play_toy_hides_when_play_is_interrupted(self):
        p = self.pet
        for reason in ('food', 'pause', 'pet', 'death'):
            p.remove_food()
            p.needs.fullness = 80
            p.activity_clock.paused = False
            p.stop_interacting()
            p.toggle_play()
            self.assertTrue(p.play_toy.isVisible())
            if reason == 'food':
                p.drop_food(500)
            elif reason == 'pause':
                p.activity_clock.paused = True
            elif reason == 'pet':
                p.begin_petting()
            else:
                p.die()
            p.advance(.02)
            self.assertFalse(p.play_toy.isVisible(), reason)

    def test_sick_cat_still_drops_ball_without_chasing(self):
        p = self.pet
        p.needs.fullness = 140
        p.cursor_position = lambda: (400, 100)
        p.toggle_play()
        self.assertFalse(p.playing)
        p.advance(2.99)
        self.assertEqual(p.play_toy.phase, 'aiming')
        p.advance(.02)
        self.assertEqual(p.play_toy.phase, 'falling')
        self.until(lambda: p.play_toy.phase == 'landed')
        self.assertFalse(p.playing)
        self.assertTrue(p.play_toy.isVisible())
        self.until(lambda: p.vomit_pending)
        self.assertTrue(p.play_toy.isVisible())

    def test_chase_targets_released_ball_not_cursor(self):
        p = self.pet
        p.cursor_position = lambda: (600, 100)
        p.toggle_play()
        p.advance(3.1)
        target_x = p.play_toy.center_x
        p.cursor_position = lambda: (100, 100)
        p.position_x = 200
        p.direction = 1
        p.enter_state('run', 10)
        p.advance(.1)
        self.assertGreater(p.position_x, 200)
        self.assertEqual(p.play_toy.center_x, target_x)

    def test_play_toy_closes_with_cat(self):
        p = self.pet
        p.toggle_play()
        self.assertTrue(p.play_toy.isVisible())
        p.close()
        self.assertFalse(p.play_toy.isVisible())

    def test_petting_waits_for_food_and_pause_cancels_interactions(self):
        p = self.pet
        p.drop_food(500)
        self.until(lambda: p.state == 'eat')
        p.begin_petting()
        p.advance(.1)
        self.assertEqual(p.state, 'eat')
        self.until(lambda: p.state == 'pet_loop')
        self.assertIsNone(p.food_x)
        p.activity_clock.paused = True
        self.until(lambda: p.state == 'sleep')
        self.assertFalse(p.pet_held)
        self.assertFalse(p.playing)

    def test_food_interrupts_play_and_death_blocks_interactions(self):
        p = self.pet
        p.toggle_play()
        self.until(lambda: p.state == 'run')
        p.drop_food(500)
        self.until(lambda: p.state == 'eat')
        self.assertFalse(p.playing)
        p.die()
        p.begin_petting()
        p.toggle_play()
        self.assertFalse(p.playing)
        self.assertFalse(p.pet_held)

    def test_zero_fullness_dies_and_blocks_all_care(self):
        p = self.pet
        p.needs.fullness = .00001
        p.drop_food(500)
        p.food_timer.start(3000)
        p.advance(.1)
        self.assertTrue(p.dead)
        self.assertEqual(p.state, 'dying')
        self.assertFalse(p.food_timer.isActive())
        self.assertFalse(p.food.isVisible())
        self.assertIsNone(p.food_x)
        p.drop_food(500)
        p.request_action('meow')
        p.request_sleep()
        p.request_groom()
        p.request_wake()
        p.manual_wake()
        p.enter_state('idle', 50)
        self.assertEqual(p.state, 'dying')
        self.assertIsNone(p.activity)
        p.advance(20)
        self.assertEqual(p.state, 'dead')
        self.assertEqual(p.frame_index, 31)
        self.assertFalse(p.timer.isActive())
        p.advance(3600)
        self.assertEqual(p.needs.fullness, 0)
        self.assertEqual(p.frame_index, 31)

    def test_death_saved_immediately_and_restarts_as_static_gravestone(self):
        from behaviour import SaveStore
        with tempfile.TemporaryDirectory() as directory:
            p = self.pet
            p.store = SaveStore(Path(directory) / 'state.json')
            p.die()
            self.assertTrue(p.store.load()['dead'])
            restored = GameCat(save_path=p.store.path)
            try:
                self.assertTrue(restored.dead)
                self.assertEqual(restored.state, 'dead')
                self.assertEqual(restored.frame_index, 31)
                self.assertFalse(restored.timer.isActive())
                self.assertIsNone(restored.food_x)
                # Exercise rendering as well as state, including facing left.
                restored.direction = -1
                self.assertFalse(restored.grab().isNull())
            finally:
                restored.close()

    def test_zero_fullness_legacy_save_is_terminal(self):
        import json
        from behaviour import SaveStore
        with tempfile.TemporaryDirectory() as directory:
            p = self.pet
            p.store = SaveStore(Path(directory) / 'state.json')
            p.needs.fullness = 0
            p.save_game()
            data = json.loads(p.store.path.read_text())
            data.pop('dead')
            p.store.path.write_text(json.dumps(data))
            restored = GameCat(save_path=p.store.path)
            try:
                self.assertTrue(restored.dead)
                self.assertEqual(restored.state, 'dead')
            finally:
                restored.close()

    def test_continuous_meows_wake_and_food_has_priority(self):
        p = self.pet
        p.needs.fullness = 4
        p.activity, p.activity_remaining = 'sleep', 500
        p.enter_state('sleep', 500)
        self.until(lambda: p.state == 'meow')
        starts = 0
        previous = p.state
        for _ in range(250):
            p.advance(.02)
            if p.state == 'meow' and previous != 'meow':
                starts += 1
            self.assertNotEqual(p.state, 'stand_up')
            previous = p.state
        self.assertGreaterEqual(starts, 3)
        p.drop_food(500)
        self.until(lambda: p.state == 'eat')
        self.until(lambda: p.food_x is None)
        self.assertGreater(p.needs.fullness, 28)
        self.assertFalse(p.needs.meow_due)

    def test_pause_settles_without_consuming_food(self):
        p = self.pet
        p.drop_food(500)
        self.until(lambda: p.state == 'eat')
        p.advance(.5)
        fullness, amount = p.needs.fullness, p.food.amount
        p.activity_clock.paused = True
        self.until(lambda: p.state == 'sleep')
        for _ in range(100):
            p.advance(.1)
        self.assertEqual(p.needs.fullness, fullness)
        self.assertEqual(p.food.amount, amount)
        self.assertEqual(p.state, 'sleep')
        p.activity_clock.paused = False
        self.until(lambda: p.state == 'eat')
        self.until(lambda: p.food_x is None)
        self.assertAlmostEqual(p.needs.fullness, fullness + 25 * amount, delta=.2)

    def test_partial_meal_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            p = self.pet
            from behaviour import SaveStore
            p.store = SaveStore(path)
            p.drop_food(500)
            self.until(lambda: p.state == 'eat')
            p.advance(.8)
            before, amount = p.needs.fullness, p.food.amount
            p.save_game()
            restored = GameCat(save_path=path, rng=random.Random(1))
            restored.timer.stop()
            try:
                self.assertEqual(restored.needs.fullness, before)
                self.assertEqual(restored.food.amount, amount)
                elapsed = 0
                while restored.food_x is not None and elapsed < 60:
                    restored.advance(.02)
                    elapsed += .02
                self.assertIsNone(restored.food_x)
                self.assertAlmostEqual(restored.needs.fullness, before + 25 * amount - elapsed * 10 / 3600, places=6)
            finally:
                restored.close()

    def test_hunger_boundary_wakes_sleep_without_meow_due(self):
        p = self.pet
        p.needs.fullness = 20.00001
        p.activity, p.activity_remaining = 'sleep', 500
        p.enter_state('sleep', 500)
        p.advance(.1)
        self.assertEqual(p.state, 'wake_up')

    def test_overfull_blocks_naps_and_wakes_existing_sleep(self):
        p = self.pet
        p.needs.fullness = 120.01
        p.activity = 'idle'
        p.enter_state('idle', 50)
        p.request_sleep()
        self.assertEqual(p.activity, 'idle')
        p.activity, p.activity_remaining = 'sleep', 500
        p.enter_state('sleep', 500)
        p.advance(.1)
        self.assertEqual(p.state, 'wake_up')
        self.assertNotEqual(p.activity, 'sleep')
        p.needs.fullness = 120
        p.request_sleep()
        self.assertEqual(p.activity, 'sleep')

    def test_manual_actions_return_to_gameplay(self):
        p = self.pet
        for action in ('meow', 'stretch', 'turn', 'bathroom'):
            p.enter_state('idle', 50)
            p.request_action(action)
            self.until(lambda: p.state == action)
            self.until(lambda: p.state != action)
        p.request_groom()
        self.until(lambda: p.state == 'groom')
        self.until(lambda: p.state != 'groom')
        p.request_sleep()
        self.until(lambda: p.state == 'sleep')

    def test_real_clock_pause_saves_and_resumes_without_catchup(self):
        p = self.pet
        now = [0.0]
        cursor = [(0, 0)]
        from behaviour import ActivityClock
        p.clock = lambda: now[0]
        p.cursor_position = lambda: cursor[0]
        p.activity_clock = ActivityClock(0, cursor[0])
        for second in range(1, 601):
            now[0] = second
            p.step()
        self.assertTrue(p.paused)
        self.assertAlmostEqual(p.needs.fullness, 50 - 10 / 6)
        saved = p.needs.fullness
        now[0] = 10000
        p.step()
        cursor[0] = (1, 0)
        now[0] += 1
        p.step()
        self.assertFalse(p.paused)
        self.assertEqual(p.needs.fullness, saved)

    def test_reload_promotes_queued_food_after_finished_bowl(self):
        with tempfile.TemporaryDirectory() as directory:
            from behaviour import SaveStore
            p = self.pet
            path = Path(directory) / 'state.json'
            p.store = SaveStore(path)
            p.food_x, p.food.amount, p.pending_food_x = 200, 0, 500
            p.needs.fullness = 75
            p.save_game()
            restored = GameCat(save_path=path)
            restored.timer.stop()
            try:
                self.assertEqual(restored.needs.fullness, 75)
                self.assertIsNotNone(restored.food_x)
                self.assertEqual(restored.food.amount, 1)
                self.assertIsNone(restored.pending_food_x)
            finally:
                restored.close()

    def test_groom_session_repeats_clips_but_finishes_at_twenty_seconds(self):
        p = self.pet
        p.needs.fullness = 80
        p.set_activity('groom', 20)
        p.enter_state('groom', 20)
        frames = set()
        for _ in range(999):
            p.advance(.02)
            frames.add(p.frame_index)
            self.assertEqual(p.state, 'groom')
        p.advance(.02)
        if p.state == 'groom':
            p.advance(.02)  # floating-point boundary tolerance
        self.assertNotEqual(p.state, 'groom')
        self.assertEqual(frames, set(range(8)))
        self.assertEqual(p.schedule.groom_streak, 1)

    def test_measured_runtime_shares_and_maximum_two_sessions(self):
        p = self.pet
        p.needs.fullness = 80
        p.needs.advance = lambda dt: None  # Hold fullness for a six-hour measurement.
        totals = dict.fromkeys(('sleep', 'walk', 'groom', 'idle'), 0.0)
        grooming_starts = []
        previous = p.state
        for i in range(300000):
            p.advance(.1)
            # Finish the sleep/awake budget cycle rather than truncating a
            # randomly long nap halfway through the measurement.
            if i >= 216000 and p.state == 'sleep' and previous != 'sleep':
                break
            if p.state in totals:
                totals[p.state] += .1
            if p.state == 'groom' and previous != 'groom':
                grooming_starts.append(i * .1)
            previous = p.state
        total = sum(totals.values())
        self.assertAlmostEqual(totals['sleep'] / total, .65, delta=.01)
        self.assertAlmostEqual(totals['groom'] / total, .1, delta=.01)
        self.assertGreater(len(grooming_starts), 4)
        # A third start cannot fit inside a continuous pair plus cooldown.
        for i in range(2, len(grooming_starts)):
            self.assertGreaterEqual(grooming_starts[i] - grooming_starts[i - 2], 80)

    def test_chosen_nap_survives_reload_without_resampling(self):
        from behaviour import SaveStore
        with tempfile.TemporaryDirectory() as directory:
            p = self.pet
            p.store = SaveStore(Path(directory) / 'state.json')
            p.needs.fullness = 90
            p.request_sleep()
            self.assertGreaterEqual(p.activity_remaining, 1200)
            self.assertLessEqual(p.activity_remaining, 2400)
            self.until(lambda: p.state == 'sleep')
            p.advance(1)
            remaining = p.activity_remaining
            p.save_game()
            restored = GameCat(save_path=p.store.path, rng=random.Random(999))
            restored.timer.stop()
            try:
                self.assertEqual(restored.state, 'sleep')
                self.assertEqual(restored.activity_remaining, remaining)
                restored.activity_clock.paused = True
                restored.advance(10)
                self.assertEqual(restored.activity_remaining, remaining)
            finally:
                restored.close()

    def test_scheduler_save_and_legacy_migration(self):
        import json
        from behaviour import SaveStore
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            p = self.pet
            p.store = SaveStore(path)
            p.needs.fullness = 85
            p.schedule.record('groom', 20, 85)
            p.schedule.finish_groom()
            p.schedule.finish_groom()
            p.save_game()
            restored = GameCat(save_path=path)
            restored.timer.stop()
            try:
                self.assertEqual(restored.schedule.snapshot(), p.schedule.snapshot())
                restored.activity_clock.paused = True
                restored.advance(10)
                self.assertEqual(restored.schedule.groom_cooldown, 60)
            finally:
                restored.close()
            data = json.loads(path.read_text())
            data['version'] = 1
            for key in ('schedule', 'session_duration', 'session_elapsed'):
                data.pop(key)
            path.write_text(json.dumps(data))
            legacy = GameCat(save_path=path)
            legacy.timer.stop()
            try:
                self.assertEqual(legacy.needs.fullness, 85)
                self.assertIsNone(legacy.activity)
                self.assertIsNone(legacy.save_error)
                self.assertEqual(json.loads(path.read_text())['version'], 2)
            finally:
                legacy.close()


if __name__ == '__main__':
    unittest.main()
