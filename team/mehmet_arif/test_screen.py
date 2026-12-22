"""Tests for the Database & Integration screen. Owner: Mehmet Arif Yörük.

They create a Kivy window, so they are skipped on a machine without a display, like ``tests/test_ui.py``. The app uses
a temporary data folder, never the real one of this computer.
"""

import os
import sys
import tempfile
import time
import unittest
from contextlib import closing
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
    from team.mehmet_arif import integration, schema
    from team.mehmet_arif import screen as screen_module
    from team.mehmet_arif.assignment import ASSIGNMENT


def unfinished(*args):
    raise NotImplementedError("not built yet")


def pump(seconds):
    """Let the Kivy clock run, so scheduled work and layout happen."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        Clock.tick()


@unittest.skipUnless(HAS_DISPLAY, "needs a desktop display for the Kivy window")
class DatabaseScreenTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop(db.DB_PATH_ENV, None)
        # Every owner function is unfinished here, so the tests still hold when the team adds code.
        for name, module in integration.FEATURES.items():
            patcher = mock.patch(f"{module}.{name}", unfinished, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

        class TemporaryDataApp(RepQuestSchoolApp):
            user_data_dir = tmp.name

        self.app = TemporaryDataApp()
        self.app.root = self.app.build()
        self.screen = self.app.manager.get_screen(ASSIGNMENT.screen_name)
        self.database = Path(self.app.database_path())

    def open_screen(self):
        self.app.go_home()
        self.app.open_screen(ASSIGNMENT.screen_name)

    def lines(self, widget=None):
        """The text lines from top to bottom."""
        found = [w for w in (widget or self.screen).walk(restrict=True) if isinstance(w, Text)]
        return [w.text for w in found]

    def tap(self):
        self.screen.run_button.dispatch("on_release")

    def run_demo(self):
        self.tap()
        self.wait_for_button()

    def wait_for_button(self, screen=None):
        """Wait until the demo is finished and the button can be used again."""
        button = (screen or self.screen).run_button
        end = time.monotonic() + 10
        while button.text != screen_module.RUN_TEXT:
            self.assertLess(time.monotonic(), end, "the demo did not finish")
            pump(0.02)

    def saved_rows(self):
        with closing(db.connect(self.database)) as conn:
            return {table: [tuple(row) for row in conn.execute(f"SELECT * FROM {table}")]
                    for table in db.table_names(conn)}

    # Content ---------------------------------------------------------------------------------------------------------

    def test_sections_are_in_order_with_the_demo_first(self):
        self.open_screen()
        lines = self.lines()
        positions = [lines.index(text) for text in ("DEMO FLOW", "DATABASE", "TEAM FEATURES", "ASSIGNMENT")]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("NOT BUILT YET", lines)

    def test_tables_are_created_when_the_screen_opens_not_at_start(self):
        self.assertEqual(self.database.parent, self.folder)
        self.assertEqual(set(self.saved_rows()), {"schema_meta"})
        self.open_screen()
        self.assertEqual(set(self.saved_rows()), {*schema.TABLES, "schema_meta"})

    def test_table_counts_are_shown_and_refreshed(self):
        self.open_screen()
        lines = self.lines(self.screen.database_box)
        self.assertEqual(lines[0], "Ready · 11 tables")
        self.assertEqual([line.split(":")[0] for line in lines[1:]], list(schema.TABLES))
        self.assertIn("workouts: 0", lines)
        with integration.use_database(self.database):
            integration.complete_workout("demo_deniz", "workout_a", integration.demo_sets(), "2026-12-22")
        self.open_screen()
        lines = self.lines(self.screen.database_box)
        for expected in ("workouts: 1", "workout_sets: 9", "xp_awards: 1"):
            self.assertIn(expected, lines)
        self.assertEqual(len(lines), 12)

    def test_every_feature_shows_its_owner_and_state_as_text(self):
        self.open_screen()
        lines = self.lines(self.screen.features_box)
        self.assertEqual(lines[0], "0 ready · 8 temporary · 5 not ready")
        for item in integration.feature_status():
            self.assertIn(item["owner"], lines)
        states = [line.split("]")[1].split("[")[0] for line in lines if "[color=" in line]
        self.assertEqual((len(states), states.count("temporary"), states.count("not ready")), (13, 8, 5))
        self.assertTrue(any(line.startswith("Award workout XP: ") for line in lines))

    # Demo ------------------------------------------------------------------------------------------------------------

    def test_demo_result_is_shown_directly_under_the_button(self):
        self.open_screen()
        self.assertEqual(self.lines(self.screen.demo_box), [screen_module.DEMO_INFO])
        self.run_demo()
        lines = self.lines(self.screen.demo_box)
        self.assertEqual(lines.count("Workout A · 9 sets · +90 XP"), 2)
        for expected in ("Deniz (demo)", "Ece (demo)", "WEEKLY LEADERBOARD", "Deniz (demo): 90 XP", "Ece (demo): 90 XP",
                         "8 temporary stand-ins were used. They are not finished features.",
                         "The demo database was deleted."):
            self.assertIn(expected, lines)
        panel = self.screen.run_button.parent
        self.assertIs(panel, self.screen.demo_box.parent)
        # Kivy keeps children in reverse order: index 0 is the last one added.
        self.assertEqual(panel.children.index(self.screen.demo_box), panel.children.index(self.screen.run_button) - 1)

    def test_demo_does_not_change_the_real_database(self):
        self.open_screen()
        with integration.use_database(self.database):
            integration.complete_workout("demo_deniz", "workout_a", integration.demo_sets(), "2026-12-22")
        rows, files = self.saved_rows(), sorted(self.folder.iterdir())
        self.run_demo()
        self.assertIn("Deniz (demo): 90 XP", self.lines(self.screen.demo_box))
        self.assertEqual(self.saved_rows(), rows)
        self.assertEqual(sorted(self.folder.iterdir()), files)

    def test_extra_taps_do_not_start_a_second_demo(self):
        self.open_screen()

        def demo_with_tap(*args):
            self.tap()  # A tap while the demo is running.
            return real_demo(*args)

        real_demo = integration.run_temporary_demo
        with mock.patch.object(integration, "run_temporary_demo", side_effect=demo_with_tap) as demo:
            self.tap()
            self.tap()
            self.assertEqual(self.screen.run_button.text, screen_module.RUNNING_TEXT)
            while not demo.called:
                pump(0.01)
            self.tap()  # A tap that was waiting while the demo ran.
            self.wait_for_button()
            pump(screen_module.START_DELAY * 2)  # A second demo would start in this time.
            self.assertEqual(demo.call_count, 1)
            self.tap()
            self.wait_for_button()
            self.assertEqual(demo.call_count, 2)

    # Errors ----------------------------------------------------------------------------------------------------------

    def test_database_error_is_shown_and_the_rest_still_works(self):
        with mock.patch.object(integration, "prepare_database", side_effect=OSError("[disk] problem")):
            self.open_screen()
        self.assertEqual(self.app.current_screen, ASSIGNMENT.screen_name)
        self.assertEqual(self.lines(self.screen.database_box), [f"Error: {screen_module.DATABASE_ERROR}"])
        self.assertIn("Arda Tözün", self.lines(self.screen.features_box))
        self.open_screen()
        self.assertIn("Ready · 11 tables", self.lines(self.screen.database_box))

    def test_feature_status_error_is_shown(self):
        with mock.patch.object(integration, "feature_status", side_effect=ImportError("broken module")):
            self.open_screen()
        self.assertEqual(self.lines(self.screen.features_box), [f"Error: {screen_module.FEATURES_ERROR}"])
        self.assertIn("Ready · 11 tables", self.lines(self.screen.database_box))

    def test_demo_error_is_shown_and_the_button_works_again(self):
        self.open_screen()
        files = sorted(self.folder.iterdir())
        with mock.patch.object(integration, "complete_workout", side_effect=RuntimeError("problem")):
            self.run_demo()
        self.assertEqual(self.lines(self.screen.demo_box), [f"Error: {screen_module.DEMO_ERROR}"])
        self.assertEqual(sorted(self.folder.iterdir()), files)
        self.run_demo()
        self.assertIn("Deniz (demo): 90 XP", self.lines(self.screen.demo_box))

    # Layout ----------------------------------------------------------------------------------------------------------

    def test_narrow_screen_and_large_text_fit(self):
        old_scale = Metrics.fontscale
        self.addCleanup(setattr, Metrics, "fontscale", old_scale)
        for scale in (1.0, 2.0):
            with self.subTest(font_scale=scale):
                Metrics.fontscale = scale
                screen = screen_module.DatabaseIntegrationScreen(name=f"narrow_{scale}", size=(dp(320), dp(568)))
                screen.on_pre_enter()
                screen.run_button.dispatch("on_release")
                self.wait_for_button(screen)
                pump(0.1)
                texts = [w for w in screen.walk(restrict=True) if isinstance(w, Text)]
                self.assertGreater(len(texts), 40)
                for text in texts:
                    self.assertLessEqual(text.texture_size[0], text.width + 1, text.text)
                    self.assertLessEqual(text.texture_size[1], text.height + 2 * (text.outline_width or 0) + 1,
                                         text.text)
                    self.assertLessEqual(text.width, dp(320 - 32), text.text)

    def test_button_is_visible_without_scrolling_on_a_small_phone(self):
        old_scale = Metrics.fontscale
        self.addCleanup(setattr, Metrics, "fontscale", old_scale)
        # 320 x 568 dp is a small phone. The tab bar has one row, and two rows with large text.
        for scale, tab_bar in ((1.0, 57), (2.0, 113)):
            with self.subTest(font_scale=scale):
                Metrics.fontscale = scale
                size = (dp(320), dp(568 - tab_bar))
                screen = screen_module.DatabaseIntegrationScreen(name=f"small_{scale}", size=size)
                pump(0.2)
                content = screen.run_button.parent.parent
                self.assertLessEqual(content.top - screen.run_button.y, content.parent.height)


if __name__ == "__main__":
    unittest.main()
