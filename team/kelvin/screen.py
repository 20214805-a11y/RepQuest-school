"""Kelvin Chukwukelu's screen: Friends and Weekly Leaderboard.

Opened from Progress → Friends & Weekly Leaderboard. Switch the demo profile on Home to accept a request.
"""

from __future__ import annotations

from datetime import date, timedelta

from kivy.app import App
from kivy.logger import Logger
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.utils import escape_markup

from repquest import theme
from repquest.demo_data import DEMO_PROFILES, profile_by_id
from repquest.ui.student import StudentScreen
from repquest.ui.widgets import Panel, QuestButton, body, bullet_list, caption, label
from team.kelvin import social
from team.kelvin.assignment import ASSIGNMENT
from team.mehmet_arif import integration

ERROR = "Something went wrong. Please try again."


def _column() -> BoxLayout:
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
    box.bind(minimum_height=box.setter("height"))
    return box


class FriendsLeaderboardScreen(StudentScreen):
    assignment = ASSIGNMENT

    def build_body(self, body_box) -> None:
        self.week_offset = 0  # 0 is this week, -1 is last week.
        self.friends_box, self.board_box = _column(), _column()
        for title, box in (("FRIENDS", self.friends_box), ("WEEKLY LEADERBOARD", self.board_box)):
            panel = Panel()
            panel.add_widget(caption(title))
            panel.add_widget(box)
            body_box.add_widget(panel)

        item = self.assignment
        about = Panel()
        for widget in (
            caption("ASSIGNMENT"), body(item.summary, theme.TEXT_PRIMARY), bullet_list(item.will_build),
            caption("ACCEPTANCE EXAMPLE"), body(item.acceptance_example),
            caption("FOLDER"), label(f"{item.folder}/"),
        ):
            about.add_widget(widget)
        body_box.add_widget(about)

    def on_pre_enter(self, *args) -> None:
        self.week_offset = 0
        self.refresh()

    def _database(self):
        return integration.use_database(App.get_running_app().database_path())

    def refresh(self) -> None:
        self.friends_box.clear_widgets()
        self.board_box.clear_widgets()
        try:
            with self._database():
                integration.prepare_database()
                self._show_friends()
                self._show_board()
        except Exception:  # The app must stay open; the log has the details.
            Logger.exception("Friends: could not load")
            self.friends_box.add_widget(label(ERROR, theme.WARNING))

    def _show_friends(self) -> None:
        me = App.get_running_app().active_user_id
        box = self.friends_box
        box.add_widget(label(f"You are {escape_markup(profile_by_id(me).display_name)}", theme.TEXT_PRIMARY))
        for other in DEMO_PROFILES:
            if other.user_id == me:
                continue
            name = escape_markup(other.display_name)
            state = social.friendship_state(me, other.user_id)
            if state == "friends":
                box.add_widget(label(f"{name}: friends", theme.SUCCESS))
            elif state == "sent":
                box.add_widget(label(f"Request sent to {name}. Switch to that profile on Home to accept it."))
            elif state == "received":
                box.add_widget(label(f"{name} sent you a friend request."))
                box.add_widget(QuestButton("Accept request", primary=True,
                                           on_release=lambda o=other.user_id: self._act(social.accept_friend_request, me, o)))
            else:
                box.add_widget(QuestButton(f"Add {other.display_name}", primary=True,
                                           on_release=lambda o=other.user_id: self._act(social.send_friend_request, me, o)))

    def _show_board(self) -> None:
        me = App.get_running_app().active_user_id
        monday = date.fromisoformat(social.week_start_of(date.today())) + timedelta(weeks=self.week_offset)
        sunday = monday + timedelta(days=6)
        box = self.board_box
        box.add_widget(label(f"{monday:%d %b} to {sunday:%d %b %Y}", theme.TEXT_PRIMARY))
        for rank, row in enumerate(social.weekly_leaderboard(me, monday.isoformat()), start=1):
            you = " (you)" if row["user_id"] == me else ""
            box.add_widget(label(f"{rank}. {escape_markup(row['display_name'])}{you}: {row['week_xp']} XP",
                                 theme.TEXT_PRIMARY))
        box.add_widget(QuestButton("Previous week", on_release=lambda: self.change_week(-1)))
        if self.week_offset < 0:
            box.add_widget(QuestButton("Next week", on_release=lambda: self.change_week(1)))

    def _act(self, action, me: str, other: str) -> None:
        try:
            with self._database():
                action(me, other)
        except Exception:  # For example a second tap. refresh() shows the real state.
            Logger.exception("Friends: action failed")
        self.refresh()

    def change_week(self, step: int) -> None:
        self.week_offset = min(0, self.week_offset + step)
        self.refresh()
