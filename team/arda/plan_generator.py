"""Fitness level test and personal workout plan. Owner: Arda Tözün.

Expected behavior and the acceptance example: see README.md in this folder.

Rules from the shared contract:
- The fitness level is one of ``repquest.contracts.FITNESS_LEVELS``. It is separate from the game level that XP gives.
- Plans refer to exercises only by ``exercise_id`` from the exercise library.

The library is read from the ``exercises`` table, because a saved plan may only use exercises that are in that table.
When more exercises are added to it, the plans use them without a change here.

Like the other features, the functions open the database with ``db.connect()``. Nothing here is random, so the same
answers and the same library always give the same level and the same plan.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass

from repquest import db
from repquest.contracts import FITNESS_LEVELS, MUSCLE_GROUPS

MIN_TRAINING_DAYS, MAX_TRAINING_DAYS = 1, 7


@dataclass(frozen=True)
class Question:
    """One question of the test. ``step`` is how much one tap on the screen changes the answer."""

    key: str
    text: str
    unit: str
    step: int
    minimum: int
    maximum: int
    start: int


QUESTIONS: tuple[Question, ...] = (
    Question("push_ups", "Push-ups without a break", "reps", 5, 0, 100, 0),
    Question("squats", "Squats without a break", "reps", 5, 0, 200, 0),
    Question("plank_seconds", "Longest plank", "seconds", 10, 0, 600, 0),
    Question("training_days", "Training days per week", "days", 1, MIN_TRAINING_DAYS, MAX_TRAINING_DAYS, 3),
)

# Reaching the first limit gives 1 point and reaching the second gives 2, so the test gives 0 to 6 points. The limits
# are simple values chosen for this project, not a medical or sports science standard.
POINT_LIMITS: dict[str, tuple[int, int]] = {
    "push_ups": (10, 25),
    "squats": (20, 40),
    "plank_seconds": (30, 90),
}
INTERMEDIATE_POINTS = 2
ADVANCED_POINTS = 5


@dataclass(frozen=True)
class Training:
    """How much a fitness level trains. ``reps`` is advice on the screen; the plan table saves only the sets."""

    exercises_per_day: int
    sets: int
    reps: int


TRAINING_BY_LEVEL: dict[str, Training] = {
    "beginner": Training(exercises_per_day=3, sets=2, reps=12),
    "intermediate": Training(exercises_per_day=4, sets=3, reps=10),
    "advanced": Training(exercises_per_day=5, sets=4, reps=8),
}


def _whole_number(value: object, name: str, minimum: int) -> int:
    # bool is a kind of int in Python, but True is not a number of push-ups.
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be a whole number of {minimum} or more, got {value!r}")
    return value


def strength_points(answers: dict) -> int:
    """The points of the strength answers, from 0 to 6. Training days give no points."""
    return sum(
        _whole_number(answers.get(key), key, 0) >= limit for key, limits in POINT_LIMITS.items() for limit in limits
    )


def assess_fitness_level(answers: dict) -> str:
    """Return the fitness level (``"beginner"``, ``"intermediate"`` or ``"advanced"``) for the test answers."""
    points = strength_points(answers)
    if points >= ADVANCED_POINTS:
        return "advanced"
    if points >= INTERMEDIATE_POINTS:
        return "intermediate"
    return "beginner"


def _exercises_by_muscle(conn) -> list[list[str]]:
    """The exercise ids of every trained muscle group, in product order. Groups without an exercise are left out."""
    groups: dict[str, list[str]] = {muscle: [] for muscle in MUSCLE_GROUPS}
    for row in conn.execute("SELECT exercise_id, primary_muscle FROM exercises ORDER BY exercise_id"):
        groups[row["primary_muscle"]].append(row["exercise_id"])
    return [ids for ids in groups.values() if ids]


def generate_plan(user_id: str, fitness_level: str, days_per_week: int) -> list:
    """Return a personal weekly plan for ``user_id`` built from library ``exercise_id`` values.

    The plan is a list of dicts with ``day_number``, ``position``, ``exercise_id`` and ``set_count``, the columns of
    the ``plan_exercises`` table. It goes round the muscle groups and continues on the next day where it stopped, so
    the week is balanced. Each time a group comes up again, its next exercise is used. An exercise is never repeated
    on the same day, so a small library gives shorter days.
    """
    if fitness_level not in FITNESS_LEVELS:
        raise ValueError(f"unknown fitness level: {fitness_level!r}")
    _whole_number(days_per_week, "days_per_week", MIN_TRAINING_DAYS)
    if days_per_week > MAX_TRAINING_DAYS:
        raise ValueError(f"days_per_week must be {MAX_TRAINING_DAYS} or less, got {days_per_week}")
    with closing(db.connect()) as conn:
        if conn.execute("SELECT 1 FROM profiles WHERE user_id = ?", (user_id,)).fetchone() is None:
            raise ValueError(f"unknown profile: {user_id!r}")
        groups = _exercises_by_muscle(conn)
    if not groups:
        raise ValueError("the exercise library is empty")

    training = TRAINING_BY_LEVEL[fitness_level]
    per_day = min(training.exercises_per_day, sum(len(ids) for ids in groups))
    turn = 0  # Counts the muscle groups visited in the whole week.
    used = [0] * len(groups)  # How many exercises of each group the week already has.
    plan = []
    for day_number in range(1, days_per_week + 1):
        today: list[str] = []
        while len(today) < per_day:
            index = turn % len(groups)
            turn += 1
            ids = groups[index]
            options = [ids[(used[index] + offset) % len(ids)] for offset in range(len(ids))]
            exercise_id = next((option for option in options if option not in today), None)
            if exercise_id is None:  # Every exercise of this group is already in today's plan.
                continue
            used[index] += 1
            today.append(exercise_id)
        plan += [
            {"day_number": day_number, "position": position, "exercise_id": exercise_id, "set_count": training.sets}
            for position, exercise_id in enumerate(today, start=1)
        ]
    return plan


def saved_level(user_id: str) -> str | None:
    """The saved fitness level of ``user_id``, or None before the first test."""
    with closing(db.connect()) as conn:
        row = conn.execute("SELECT fitness_level FROM fitness_levels WHERE user_id = ?", (user_id,)).fetchone()
    return row["fitness_level"] if row else None


def saved_plan(user_id: str) -> list[dict]:
    """The saved plan of ``user_id`` in training order, with the exercise names. Empty before the first test."""
    with closing(db.connect()) as conn:
        rows = conn.execute(
            """SELECT day_number, position, exercise_id, exercises.name, set_count
               FROM plan_exercises JOIN exercises USING (exercise_id)
               WHERE user_id = ? ORDER BY day_number, position""",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]
