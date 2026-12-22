"""TEMPORARY stand-ins for features their owners have not built yet. Not finished feature work.

They exist only so that the complete flow can run and be tested. Each function has the same name and parameters as the
starter function it stands in for. ``integration.feature`` stops using a stand-in as soon as the owner's function is
ready; the stand-in can then be deleted.

Like the real functions, they take no file path and open the database with ``db.connect()``.
"""

from __future__ import annotations

import uuid
from contextlib import closing
from datetime import date, timedelta

from repquest import db
from repquest.demo_data import WORKOUT_A

XP_PER_SET = 10


def assess_fitness_level(answers: dict) -> str:
    """TEMPORARY for Arda Tözün. There are no level rules here: every answer gives ``beginner``."""
    return "beginner"


def generate_plan(user_id: str, fitness_level: str, days_per_week: int) -> list:
    """TEMPORARY for Arda Tözün. The plan is not personal: Workout A on every training day."""
    return [
        {"day_number": day, "position": position, "exercise_id": item.exercise_id, "set_count": item.set_count}
        for day in range(1, days_per_week + 1)
        for position, item in enumerate(WORKOUT_A.exercises, start=1)
    ]


def finish_workout(user_id: str, template_id: str | None, sets: list, training_date: str) -> str:
    """TEMPORARY for Judith Ilunga. Save the workout with all its sets, or nothing. Return the new ``workout_id``.

    Each set is a dict with ``exercise_id``, ``weight_kg`` and ``reps``, in the order the sets were done.
    """
    if not sets:
        raise ValueError("a finished workout needs at least one set")
    workout_id = uuid.uuid4().hex
    # "conn" as a context manager is one transaction: an error in any set also removes the workout row.
    with closing(db.connect()) as conn, conn:
        conn.execute(
            "INSERT INTO workouts (workout_id, user_id, template_id, training_date) VALUES (?, ?, ?, ?)",
            (workout_id, user_id, template_id, training_date),
        )
        for set_number, item in enumerate(sets, start=1):
            conn.execute(
                "INSERT INTO workout_sets (workout_id, set_number, exercise_id, weight_kg, reps) "
                "VALUES (?, ?, ?, ?, ?)",
                (workout_id, set_number, item["exercise_id"], item["weight_kg"], item["reps"]),
            )
    return workout_id


def workout_history(user_id: str) -> list:
    """TEMPORARY for Judith Ilunga. The finished workouts of ``user_id``, newest first."""
    with closing(db.connect()) as conn:
        rows = conn.execute(
            """SELECT workout_id, template_id, training_date,
                      (SELECT COUNT(*) FROM workout_sets WHERE workout_sets.workout_id = workouts.workout_id)
                      AS set_count
               FROM workouts WHERE user_id = ? ORDER BY training_date DESC, finished_at DESC""",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def award_workout_xp(user_id: str, workout_id: str) -> int:
    """TEMPORARY for Duru Göktaş. A fixed 10 XP per set, dated on the training day. 0 when already awarded."""
    with closing(db.connect()) as conn, conn:
        workout = conn.execute(
            "SELECT training_date FROM workouts WHERE workout_id = ? AND user_id = ?", (workout_id, user_id)
        ).fetchone()
        if workout is None:
            raise ValueError(f"{user_id} has no finished workout {workout_id}")
        set_count = conn.execute("SELECT COUNT(*) FROM workout_sets WHERE workout_id = ?", (workout_id,)).fetchone()[0]
        xp = set_count * XP_PER_SET
        added = conn.execute(
            "INSERT INTO xp_awards (workout_id, xp, earned_date) VALUES (?, ?, ?) ON CONFLICT (workout_id) DO NOTHING",
            (workout_id, xp, workout["training_date"]),
        ).rowcount
    return xp if added else 0


def send_friend_request(from_user_id: str, to_user_id: str) -> None:
    """TEMPORARY for Kelvin Chukwukelu. Save a pending request."""
    with closing(db.connect()) as conn, conn:
        conn.execute("INSERT INTO friendships (requester_id, addressee_id) VALUES (?, ?)", (from_user_id, to_user_id))


def accept_friend_request(user_id: str, from_user_id: str) -> None:
    """TEMPORARY for Kelvin Chukwukelu. Only the person who was asked (``user_id``) can accept."""
    with closing(db.connect()) as conn, conn:
        accepted = conn.execute(
            """UPDATE friendships SET status = 'accepted'
               WHERE requester_id = ? AND addressee_id = ? AND status = 'pending'""",
            (from_user_id, user_id),
        ).rowcount
        if not accepted:
            raise ValueError(f"{user_id} has no pending friend request from {from_user_id}")


def weekly_leaderboard(user_id: str, week_start: str) -> list:
    """TEMPORARY for Kelvin Chukwukelu. ``user_id`` and accepted friends by XP earned from Monday to Sunday."""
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
