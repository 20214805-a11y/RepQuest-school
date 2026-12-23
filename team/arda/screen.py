"""Arda Tözün's screen: Fitness Level Test and Personal Workout Plan.

Opened from Training → Fitness Level Test and Training → Programs.
From top to bottom: the test, the saved plan of the active profile and the assignment.
The answers are changed with - and + buttons, so the phone keyboard never covers the screen.
"""

from __future__ import annotations

from datetime import date
from itertools import groupby

from kivy.app import App
from kivy.clock import Clock
from kivy.logger import Logger
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.utils import escape_markup

from repquest import theme
from repquest.demo_data import profile_by_id
from repquest.ui.student import StudentScreen
from repquest.ui.widgets import Panel, QuestButton, body, bullet_list, caption, label, title
from team.arda import plan_generator
from team.arda.assignment import ASSIGNMENT
from team.mehmet_arif import integration

CREATE_TEXT = "Create my plan"
NO_PLAN = "No plan yet. Answer the questions and tap the button."
LOAD_ERROR = "Error: The saved plan could not be read. Close the app and try again."
SAVE_ERROR = "Error: The plan could not be saved. Please try again."


def _column(*widgets, spacing: float = 4) -> BoxLayout:
    """A column that grows to fit its widgets."""
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(spacing))
    box.bind(minimum_height=box.setter("height"))
    for widget in widgets:
        box.add_widget(widget)
    return box


class Stepper(BoxLayout):
    """One question with its answer between a - and a + button."""

    def __init__(self, question: plan_generator.Question, **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(4), **kwargs)
        self.bind(minimum_height=self.setter("height"))
        self.question = question
        self.answer = label("", theme.TEXT_PRIMARY, halign="center", pos_hint={"center_y": 0.5})
        self.minus = self._button("-", -question.step)
        self.plus = self._button("+", question.step)
        row = BoxLayout(size_hint_y=None, spacing=dp(8))
        row.bind(minimum_height=row.setter("height"))
        for widget in (self.minus, self.answer, self.plus):
            row.add_widget(widget)
        self.add_widget(label(question.text))
        self.add_widget(row)
        self.set_value(question.start)

    def _button(self, text: str, change: int) -> QuestButton:
        return QuestButton(text, on_release=lambda: self.set_value(self.value + change), size_hint_x=None,
                           width=dp(64), pos_hint={"center_y": 0.5})

    def set_value(self, value: int) -> None:
        """Show ``value``, kept between the smallest and the largest answer."""
        self.value = max(self.question.minimum, min(self.question.maximum, value))
        unit = self.question.unit[:-1] if self.value == 1 else self.question.unit
        self.answer.text = f"{self.value} {unit}"


class FitnessPlanScreen(StudentScreen):
    assignment = ASSIGNMENT

    def build_body(self, body_box) -> None:
        self._shown_user_id: str | None = None
        self.steppers = {question.key: Stepper(question) for question in plan_generator.QUESTIONS}
        self.create_button = QuestButton(CREATE_TEXT, primary=True, on_release=self.create_plan)

        test = Panel(spacing=dp(12))
        test.add_widget(caption("FITNESS LEVEL TEST"))
        for stepper in self.steppers.values():
            test.add_widget(stepper)
        test.add_widget(self.create_button)

        self.plan_box = _column(spacing=12)
        self.plan_panel = Panel()
        self.plan_panel.add_widget(caption("YOUR WEEKLY PLAN"))
        self.plan_panel.add_widget(self.plan_box)

        for panel in (test, self.plan_panel, self._assignment_panel()):
            body_box.add_widget(panel)
        self._scroll = body_box.parent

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
        self.refresh()

    # Actions ---------------------------------------------------------------------------------------------------------

    def answers(self) -> dict:
        return {key: stepper.value for key, stepper in self.steppers.items()}

    def refresh(self) -> None:
        """Show the saved plan of the active profile. Another profile also starts the test again."""
        user_id = App.get_running_app().active_user_id
        try:
            with integration.use_database(App.get_running_app().database_path()):
                integration.prepare_database()
                level, plan = plan_generator.saved_level(user_id), plan_generator.saved_plan(user_id)
        except Exception:  # The app must stay open; the log has the details.
            Logger.exception("FitnessPlan: the saved plan could not be read")
            self._show_plan(label(LOAD_ERROR, theme.WARNING))
            return
        if user_id != self._shown_user_id:
            self._shown_user_id = user_id
            for stepper in self.steppers.values():
                stepper.set_value(stepper.question.start)
            if plan:
                self.steppers["training_days"].set_value(plan[-1]["day_number"])
        self._show_plan(*self._plan_lines(user_id, level, plan))

    def create_plan(self) -> None:
        """Rate the answers, build the plan and save both. An older plan of this profile is replaced."""
        user_id, answers = App.get_running_app().active_user_id, self.answers()
        try:
            with integration.use_database(App.get_running_app().database_path()):
                integration.prepare_database()
                level = plan_generator.assess_fitness_level(answers)
                plan = plan_generator.generate_plan(user_id, level, answers["training_days"])
                integration.save_level_and_plan(user_id, level, plan, date.today().isoformat())
        except Exception:
            Logger.exception("FitnessPlan: the plan could not be saved")
            self._show_plan(label(SAVE_ERROR, theme.WARNING))
        else:
            self.refresh()
        # After the new lines have their size, so the result is on the screen without scrolling by hand.
        Clock.schedule_once(self._scroll_to_plan, 0.1)

    def _scroll_to_plan(self, _dt) -> None:
        """Put the top of the plan at the top of the view. ``ScrollView.scroll_to`` shows the end of a long plan."""
        content = self._scroll.children[0]
        hidden = content.height - self._scroll.height
        if hidden > 0:
            below = self.plan_panel.top - content.y - self._scroll.height
            self._scroll.scroll_y = max(0.0, min(1.0, below / hidden))

    # Plan ------------------------------------------------------------------------------------------------------------

    def _show_plan(self, *widgets) -> None:
        self.plan_box.clear_widgets()
        for widget in widgets:
            self.plan_box.add_widget(widget)

    @staticmethod
    def _plan_lines(user_id: str, level: str | None, plan: list[dict]) -> list:
        profile = profile_by_id(user_id)
        name = label(escape_markup(profile.display_name if profile else user_id))
        if level is None or not plan:
            return [name, label(NO_PLAN, theme.TEXT_PRIMARY)]
        reps = plan_generator.TRAINING_BY_LEVEL[level].reps
        lines = [name, title(f"Fitness level: {level.capitalize()}")]
        for day_number, items in groupby(plan, key=lambda item: item["day_number"]):
            lines.append(_column(
                body(f"Training day {day_number}", theme.TEXT_PRIMARY),
                *(label(f"{escape_markup(item['name'])}: {item['set_count']} sets × {reps} reps") for item in items),
            ))
        lines.append(caption("Rest between training days when you can. Your fitness level is not your game level."))
        return lines
