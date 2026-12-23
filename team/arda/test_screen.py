"""Tests for the level test and plan screen. Owner: Arda Tözün.

They create a Kivy window, so they are skipped on a machine without a display, like ``tests/test_ui.py``. The app uses
a temporary data folder, never the real one of this computer.
"""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HAS_DISPLAY = sys.platform in ("win32", "darwin") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))

if HAS_DISPLAY:
    os.environ.setdefault("KIVY_NO_ARGS", "1")
    os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")
    os.environ.setdefault("KIVY_HOME", tempfile.mkdtemp(prefix="kivy-home-"))

    from kivy.clock import Clock
    from kivy.metrics import Metrics, dp

    from repquest import db
    from repquest.app import RepQuestSchoolApp
    from repquest.ui.widgets import Text
    from team.arda import plan_generator
    from team.arda import screen as screen_module
    from team.arda.assignment import ASSIGNMENT
    from team.mehmet_arif import integration

DENIZ, ECE = "demo_deniz", "demo_ece"


def settle(screen):
    """Let the Kivy clock run until the layout has stopped changing. A fixed wait is too short on a busy computer."""
    start, frames_without_change, last = time.monotonic(), 0, None
    while frames_without_change < 20 or time.monotonic() - start < 0.3:  # The scroll starts after 0.1 seconds.
        if time.monotonic() - start > 20:
            raise AssertionError("the layout did not settle")
        Clock.tick()
        now = [(tuple(w.pos), tuple(w.size)) for w in screen.walk(restrict=True)]
        frames_without_change = frames_without_change + 1 if now == last else 0
        last = now


@unittest.skipUnless(HAS_DISPLAY, "needs a desktop display for the Kivy window")
class FitnessPlanScreenTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop(db.DB_PATH_ENV, None)

        class TemporaryDataApp(RepQuestSchoolApp):
            user_data_dir = tmp.name

        self.app = TemporaryDataApp()
        self.app.root = self.app.build()
        self.screen = self.app.manager.get_screen(ASSIGNMENT.screen_name)
        self.open_screen()

    def open_screen(self):
        self.app.go_home()
        self.app.open_screen(ASSIGNMENT.screen_name)

    def lines(self, widget=None):
        """The text lines from top to bottom."""
        return [w.text for w in (widget or self.screen).walk(restrict=True) if isinstance(w, Text)]

    def plan_text(self):
        return "\n".join(self.lines(self.screen.plan_box))

    def enter(self, **answers):
        """Tap + until every answer is reached."""
        for key, value in answers.items():
            stepper = self.screen.steppers[key]
            while stepper.value < value:
                stepper.plus.dispatch("on_release")
            self.assertEqual(stepper.value, value)

    def create(self):
        self.screen.create_button.dispatch("on_release")

    def saved(self, user_id):
        with integration.use_database(Path(self.app.database_path())):
            return plan_generator.saved_level(user_id), plan_generator.saved_plan(user_id)

    def test_starts_with_the_test_and_no_plan(self):
        lines = self.lines()
        self.assertNotIn("NOT BUILT YET", lines)
        positions = [lines.index(text) for text in ("FITNESS LEVEL TEST", "YOUR WEEKLY PLAN", "ASSIGNMENT")]
        self.assertEqual(positions, sorted(positions))
        self.assertIn(screen_module.NO_PLAN, lines)
        self.assertEqual(self.saved(DENIZ), (None, []))

    def test_acceptance_example_with_taps(self):
        """20 push-ups, 30 squats, a 60-second plank and 3 days, entered twice, give the same saved plan."""
        self.enter(push_ups=20, squats=30, plank_seconds=60, training_days=3)
        self.create()
        first, text = self.saved(DENIZ), self.plan_text()
        self.assertEqual(first[0], "intermediate")
        for expected in ("Fitness level: Intermediate", "Training day 1", "Training day 3",
                         "Bench Press: 3 sets × 10 reps"):
            self.assertIn(expected, text)
        self.assertNotIn("Training day 4", text)
        self.create()
        self.assertEqual((self.saved(DENIZ), self.plan_text()), (first, text))

    def test_answers_stay_between_their_limits(self):
        for stepper in self.screen.steppers.values():
            for button, limit in ((stepper.minus, stepper.question.minimum), (stepper.plus, stepper.question.maximum)):
                for _ in range(120):
                    button.dispatch("on_release")
                with self.subTest(question=stepper.question.key, limit=limit):
                    self.assertEqual(stepper.value, limit)
        self.screen.steppers["training_days"].set_value(1)
        self.assertEqual(self.screen.steppers["training_days"].answer.text, "1 day")

    def test_plan_is_still_there_after_opening_the_screen_again(self):
        self.enter(training_days=5)
        self.create()
        text = self.plan_text()
        self.open_screen()
        self.assertEqual(self.plan_text(), text)
        self.assertEqual(self.screen.steppers["training_days"].value, 5)

    def test_every_profile_has_its_own_plan(self):
        self.enter(push_ups=30, squats=40, plank_seconds=90)
        self.create()
        self.app.active_user_id = ECE
        self.open_screen()
        self.assertIn("Ece (demo)", self.plan_text())
        self.assertIn(screen_module.NO_PLAN, self.plan_text())
        self.assertEqual(self.screen.answers(), {question.key: question.start for question in plan_generator.QUESTIONS})
        self.create()
        self.assertEqual((self.saved(DENIZ)[0], self.saved(ECE)[0]), ("advanced", "beginner"))

    def test_failed_save_shows_a_message_and_keeps_the_old_plan(self):
        self.create()
        before = self.saved(DENIZ)
        with mock.patch.object(integration, "save_level_and_plan", side_effect=RuntimeError("disk problem")):
            self.create()
        self.assertIn(screen_module.SAVE_ERROR, self.plan_text())
        self.assertEqual(self.saved(DENIZ), before)

    def test_unreadable_database_shows_a_message(self):
        with mock.patch.object(integration, "prepare_database", side_effect=RuntimeError("broken file")):
            self.open_screen()
        self.assertIn(screen_module.LOAD_ERROR, self.plan_text())

    def test_nothing_is_cut_off_on_a_small_phone(self):
        previous = Metrics.fontscale
        self.addCleanup(setattr, Metrics, "fontscale", previous)
        for scale in (1.0, 2.0):
            with self.subTest(font_scale=scale):
                Metrics.fontscale = scale
                screen = screen_module.FitnessPlanScreen(name=f"small_{scale}", size=(dp(320), dp(500)))
                screen.on_pre_enter()
                settle(screen)  # A person sees the finished screen before tapping the button.
                screen.create_plan()
                settle(screen)
                for text in (w for w in screen.walk(restrict=True) if isinstance(w, Text)):
                    self.assertLessEqual(text.texture_size[0], text.width + 1, text.text)
                    self.assertLessEqual(text.texture_size[1], text.height + 2 * (text.outline_width or 0) + 1,
                                         text.text)
                # The start of the plan is at the top of the view.
                top = screen.plan_panel.to_window(screen.plan_panel.x, screen.plan_panel.top)[1]
                view = screen._scroll
                self.assertAlmostEqual(top, view.to_window(view.x, view.top)[1], delta=2)


if __name__ == "__main__":
    unittest.main()
