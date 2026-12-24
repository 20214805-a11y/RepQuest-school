"""Friends and weekly leaderboard. Owner: Kelvin Chukwukelu.

Rules from the shared contract:
- Friendship links two ``user_id`` values. It can be shown with the two demo profiles.
- A week runs Monday to Sunday and is identified by its Monday as ``YYYY-MM-DD``.
- The leaderboard ranks by XP earned in the selected week, not by total XP.

The tables come from team/mehmet_arif/schema.py and must exist before these functions are called. Like the rest of
the team code, they open the database with ``repquest.db.connect()``.
"""

from __future__ import annotations

from contextlib import closing
from datetime import date, timedelta

from repquest import db

_PAIR = "((requester_id = :a AND addressee_id = :b) OR (requester_id = :b AND addressee_id = :a))"


def week_start_of(day: date) -> str:
    """The Monday of the week that contains ``day``."""
    return (day - timedelta(days=day.weekday())).isoformat()


def friendship_state(user_id: str, other_id: str) -> str:
    """``none``, ``sent``, ``received`` or ``friends``, seen from ``user_id``."""
    with closing(db.connect()) as conn:
        row = conn.execute(
            f"SELECT requester_id, status FROM friendships WHERE {_PAIR}", {"a": user_id, "b": other_id}
        ).fetchone()
    if row is None:
        return "none"
    if row["status"] == "accepted":
        return "friends"
    return "sent" if row["requester_id"] == user_id else "received"


def send_friend_request(from_user_id: str, to_user_id: str) -> None:
    """Send a friend request. Raise ``ValueError`` for yourself or when the two already have a request."""
    if from_user_id == to_user_id:
        raise ValueError("you cannot send a friend request to yourself")
    state = friendship_state(from_user_id, to_user_id)
    if state != "none":
        raise ValueError(f"{from_user_id} and {to_user_id} already have a friendship or request ({state})")
    with closing(db.connect()) as conn, conn:
        conn.execute("INSERT INTO friendships (requester_id, addressee_id) VALUES (?, ?)", (from_user_id, to_user_id))


def accept_friend_request(user_id: str, from_user_id: str) -> None:
    """Accept a pending request from ``from_user_id``. Only the person who was asked can accept."""
    with closing(db.connect()) as conn, conn:
        accepted = conn.execute(
            """UPDATE friendships SET status = 'accepted'
               WHERE requester_id = ? AND addressee_id = ? AND status = 'pending'""",
            (from_user_id, user_id),
        ).rowcount
    if not accepted:
        raise ValueError(f"{user_id} has no pending friend request from {from_user_id}")


def weekly_leaderboard(user_id: str, week_start: str) -> list:
    """``user_id`` and accepted friends, ranked by XP earned from Monday ``week_start`` to Sunday.

    Each row is a dict with ``user_id``, ``display_name`` and ``week_xp``.
    """
    monday = date.fromisoformat(week_start)
    if monday.weekday() != 0:
        raise ValueError(f"week_start must be a Monday: {week_start}")
    sunday = monday + timedelta(days=6)
    with closing(db.connect()) as conn:
        rows = conn.execute(
            """SELECT profiles.user_id, profiles.display_name, COALESCE(SUM(xp_awards.xp), 0) AS week_xp
               FROM profiles
               LEFT JOIN workouts ON workouts.user_id = profiles.user_id
               LEFT JOIN xp_awards ON xp_awards.workout_id = workouts.workout_id
                                  AND xp_awards.earned_date BETWEEN :monday AND :sunday
               WHERE profiles.user_id = :user_id
                  OR profiles.user_id IN (SELECT addressee_id FROM friendships
                                          WHERE requester_id = :user_id AND status = 'accepted')
                  OR profiles.user_id IN (SELECT requester_id FROM friendships
                                          WHERE addressee_id = :user_id AND status = 'accepted')
               GROUP BY profiles.user_id
               ORDER BY week_xp DESC, profiles.display_name""",
            {"user_id": user_id, "monday": monday.isoformat(), "sunday": sunday.isoformat()},
        ).fetchall()
    return [dict(row) for row in rows]
