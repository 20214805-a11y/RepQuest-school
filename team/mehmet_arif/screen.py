"""Mehmet Arif Yörük's screen: Database and Integration.

Opened from Training → Database & Integration.
From top to bottom: the demo flow, the database status, the readiness of every team feature and the assignment.
Nothing touches the database until the screen is opened, so it does not slow down the start of the app.
"""

from __future__ import annotations

from datetime import date
from itertools import groupby

from kivy.app import App
from kivy.clock import Clock
from kivy.logger import Logger
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.utils import escape_markup, get_hex_from_color

from repquest import theme
from repquest.demo_data import DEMO_PROFILES, WORKOUT_A
from repquest.ui.student import StudentScreen
from repquest.ui.widgets import Panel, QuestButton, body, bullet_list, caption, label
from team.mehmet_arif import integration
from team.mehmet_arif.assignment import ASSIGNMENT

RUN_TEXT = "Run demo flow"
RUNNING_TEXT = "Running..."
DEMO_INFO = "Runs the full flow for Deniz and Ece in a separate temporary database."
DATABASE_ERROR = "The database could not be opened. Close the app and try again."
FEATURES_ERROR = "The feature status could not be read."
DEMO_ERROR = "The demo could not finish. Please try again."

# The status is always written as a word as well. Color only supports it.
STATE_COLORS = {
    integration.READY: theme.SUCCESS,
    integration.TEMPORARY: theme.WARNING,
    integration.NOT_READY: theme.TEXT_SECONDARY,
}

START_DELAY = 0.1  # Seconds, so that "Running..." is drawn before the demo starts.
UNLOCK_DELAY = 0.3  # Seconds, so that taps made while the demo was running are ignored.


def _column(spacing: float = 4) -> BoxLayout:
    """A column that grows to fit its lines."""
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(spacing))
    box.bind(minimum_height=box.setter("height"))
    return box


def _show(box: BoxLayout, *lines) -> None:
    """Replace the content of ``box``."""
    box.clear_widgets()
    for line in lines:
        box.add_widget(line)


def _error(text: str):
    return label(f"Error: {text}", theme.WARNING)


def _readable(function_name: str) -> str:
    """``award_workout_xp`` as ``Award workout XP``."""
    return function_name.replace("_", " ").capitalize().replace("xp", "XP")


class DatabaseIntegrationScreen(StudentScreen):
    assignment = ASSIGNMENT

    def build_body(self, body_box) -> None:
        self._running = False
        self.run_button = QuestButton(RUN_TEXT, primary=True, on_release=self.run_demo)
        self.demo_box, self.database_box, self.features_box = _column(), _column(), _column()

        demo = Panel()
        demo.add_widget(caption("DEMO FLOW"))
        demo.add_widget(self.run_button)
        demo.add_widget(self.demo_box)
        # Under the button, so the button is visible without scrolling. The result replaces this text.
        _show(self.demo_box, label(DEMO_INFO))

        database = Panel()
        database.add_widget(caption("DATABASE"))
        database.add_widget(self.database_box)

        features = Panel()
        features.add_widget(caption("TEAM FEATURES"))
        features.add_widget(self.features_box)

        for panel in (demo, database, features, self._assignment_panel()):
            body_box.add_widget(panel)

    def _assignment_panel(self) -> Panel:
        item = self.assignment
        panel = Panel()
        for widget in (
            caption("ASSIGNMENT"), body(item.summary, theme.TEXT_PRIMARY), bullet_list(item.will_build),
            caption("ACCEPTANCE EXAMPLE"), body(item.acceptance_example),
            caption("FOLDER"), label(f"{item.folder}/"),
        ):
            panel.add_widget(widget)
        return panel

    def on_pre_enter(self, *args) -> None:
        super().on_pre_enter(*args)
        self._refresh_database()
        self._refresh_features()

    # Database and features -------------------------------------------------------------------------------------------

    def _refresh_database(self) -> None:
        try:
            with integration.use_database(App.get_running_app().database_path()):
                integration.prepare_database()
                counts = integration.table_counts()
        except Exception:  # The app must stay open; the log has the details.
            Logger.exception("DatabaseIntegration: database setup failed")
            _show(self.database_box, _error(DATABASE_ERROR))
            return
        _show(self.database_box, label(f"Ready · {len(counts)} tables", theme.SUCCESS),
              *(label(f"{table}: {count}") for table, count in counts.items()))

    def _refresh_features(self) -> None:
        try:
            features = integration.feature_status()
        except Exception:
            Logger.exception("DatabaseIntegration: feature status failed")
            _show(self.features_box, _error(FEATURES_ERROR))
            return
        states = [item["state"] for item in features]
        lines = [label(" · ".join(f"{states.count(state)} {state}" for state in STATE_COLORS), theme.TEXT_PRIMARY)]
        for owner, items in groupby(features, key=lambda item: item["owner"]):
            group = _column(2)
            _show(group, label(owner, theme.TEXT_PRIMARY), *(self._feature_line(item) for item in items))
            lines.append(group)
        _show(self.features_box, *lines)

    @staticmethod
    def _feature_line(item: dict):
        color = get_hex_from_color(STATE_COLORS[item["state"]])
        return label(f"{_readable(item['name'])}: [color={color}]{item['state']}[/color]")

    # Demo flow -------------------------------------------------------------------------------------------------------

    def run_demo(self) -> None:
        """Start the demo once. More taps are ignored until it is finished."""
        if self._running:
            return
        self._running = True
        self.run_button.label.text = RUNNING_TEXT
        self.demo_box.clear_widgets()
        # Not a thread: the flow selects its database for the whole app, so nothing else may run at the same time.
        Clock.schedule_once(self._finish_demo, START_DELAY)

    def _finish_demo(self, _dt) -> None:
        try:
            folder = App.get_running_app().user_data_dir  # Private and writable, also on Android.
            result = integration.run_temporary_demo(folder, date.today().isoformat())
            lines = self._demo_lines(result)
        except Exception:
            Logger.exception("DatabaseIntegration: demo flow failed")
            lines = [_error(DEMO_ERROR)]
        _show(self.demo_box, *lines)
        Clock.schedule_once(self._unlock, UNLOCK_DELAY)

    def _unlock(self, _dt) -> None:
        self._running = False
        self.run_button.label.text = RUN_TEXT

    @staticmethod
    def _demo_lines(result: dict) -> list:
        lines = []
        for profile in DEMO_PROFILES:
            outcome = result["profiles"][profile.user_id]
            set_count = outcome["history"][0]["set_count"]
            lines.append(label(escape_markup(profile.display_name), theme.TEXT_PRIMARY))
            lines.append(label(f"{WORKOUT_A.name} · {set_count} sets · +{outcome['xp']} XP"))
        # The two demo profiles are friends, so both see the same leaderboard.
        leaderboard = result["profiles"][DEMO_PROFILES[0].user_id]["leaderboard"]
        lines += [caption("WEEKLY LEADERBOARD"), label(f"Week of Monday {result['week_start']}")]
        lines += [label(f"{escape_markup(row['display_name'])}: {row['week_xp']} XP", theme.TEXT_PRIMARY)
                  for row in leaderboard]
        temporary = sum(item["state"] == integration.TEMPORARY for item in result["features"])
        if temporary:
            lines.append(label(f"{temporary} temporary stand-ins were used. They are not finished features.",
                               theme.WARNING))
        lines.append(caption("The demo database was deleted."))
        return lines
