"""Connects the team features into one flow. Owner: Mehmet Arif Yörük.

Level test -> plan -> finished workout -> history -> XP -> friends -> weekly leaderboard.

Each step calls the owner's function when it is ready. Until then it calls the stand-in from ``temporary_features.py``.
Features without a stand-in are only reported as "not ready". Errors of a ready function are never hidden.
"""

from __future__ import annotations

import importlib
import os
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import date, timedelta
from pathlib import Path

from repquest import db
from repquest.demo_data import DEMO_PROFILES, WORKOUT_A
from repquest.team_registry import ASSIGNMENTS
from team.mehmet_arif import schema, temporary_features

READY = "ready"
TEMPORARY = "temporary"
NOT_READY = "not ready"

# Every feature function of the team and the module where its owner builds it.
FEATURES: dict[str, str] = {
    "assess_fitness_level": "team.arda.plan_generator",
    "generate_plan": "team.arda.plan_generator",
    "all_exercises": "team.ferhat.exercise_library",
    "search_exercises": "team.ferhat.exercise_library",
    "finish_workout": "team.judith.workout_logger",
    "workout_history": "team.judith.workout_logger",
    "current_streak": "team.judith.workout_logger",
    "award_workout_xp": "team.duru.gamification",
    "game_level": "team.duru.gamification",
    "avatar_stage": "team.duru.gamification",
    "send_friend_request": "team.kelvin.social",
    "accept_friend_request": "team.kelvin.social",
    "weekly_leaderboard": "team.kelvin.social",
}

# Example input for the demo flow. The values are made up.
DEMO_ANSWERS = {"push_ups": 20, "squats": 30, "plank_seconds": 60, "training_days": 3}
DEMO_WEIGHT_KG = 40
DEMO_REPS = 10


# Choosing the real function or the stand-in --------------------------------------------------------------------------


def is_ready(function: Callable | None) -> bool:
    """False when the function is missing or its code still mentions ``NotImplementedError``. Never calls it."""
    if function is None:
        return False
    code = getattr(function, "__code__", None)
    return code is None or "NotImplementedError" not in code.co_names


def _real_function(name: str) -> Callable | None:
    return getattr(importlib.import_module(FEATURES[name]), name, None)


def feature(name: str) -> Callable:
    """The owner's function when it is ready, otherwise its temporary stand-in."""
    real = _real_function(name)
    if is_ready(real):
        return real
    stand_in = getattr(temporary_features, name, None)
    if stand_in is None:
        raise RuntimeError(f"{name} is not ready and has no temporary stand-in")
    return stand_in


def feature_status() -> list[dict]:
    """Name, owner and state of every feature function: ``ready``, ``temporary`` or ``not ready``."""
    owners = {assignment.folder.replace("/", "."): assignment.student for assignment in ASSIGNMENTS}
    result = []
    for name, module in FEATURES.items():
        if is_ready(_real_function(name)):
            state = READY
        elif hasattr(temporary_features, name):
            state = TEMPORARY
        else:
            state = NOT_READY
        result.append({"name": name, "owner": owners[module.rpartition(".")[0]], "state": state})
    return result


# Database ------------------------------------------------------------------------------------------------------------


@contextmanager
def use_database(path: Path | str) -> Iterator[None]:
    """Make ``db.connect()`` open ``path`` inside the ``with`` block, for every feature, and then undo it."""
    previous = os.environ.get(db.DB_PATH_ENV)
    os.environ[db.DB_PATH_ENV] = str(path)
    try:
        yield
    finally:
        if previous is None:
            del os.environ[db.DB_PATH_ENV]
        else:
            os.environ[db.DB_PATH_ENV] = previous


def prepare_database() -> None:
    """Create the missing tables and starting data in the current database. Safe to run again."""
    db.init_db()
    with closing(db.connect()) as conn, conn:
        schema.create_product_tables(conn)
        schema.add_starting_data(conn)


def table_counts() -> dict[str, int]:
    """The number of rows in every product table of the current database."""
    with closing(db.connect()) as conn:
        return {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in schema.TABLES}


# Flow steps ----------------------------------------------------------------------------------------------------------


def week_start(day: str) -> str:
    """The Monday of the week that contains ``day``."""
    value = date.fromisoformat(day)
    return (value - timedelta(days=value.weekday())).isoformat()


def save_level_and_plan(user_id: str, fitness_level: str, plan: list, assessed_on: str) -> None:
    """Save the level test result and replace the old plan, both in one transaction."""
    with closing(db.connect()) as conn, conn:
        conn.execute(
            """INSERT INTO fitness_levels (user_id, fitness_level, assessed_on) VALUES (?, ?, ?)
               ON CONFLICT (user_id) DO UPDATE
               SET fitness_level = excluded.fitness_level, assessed_on = excluded.assessed_on""",
            (user_id, fitness_level, assessed_on),
        )
        conn.execute("DELETE FROM plan_exercises WHERE user_id = ?", (user_id,))
        conn.executemany(
            "INSERT INTO plan_exercises (user_id, day_number, position, exercise_id, set_count) VALUES (?, ?, ?, ?, ?)",
            [(user_id, item["day_number"], item["position"], item["exercise_id"], item["set_count"]) for item in plan],
        )


def complete_workout(user_id: str, template_id: str | None, sets: list, training_date: str) -> tuple[str, int]:
    """Finish a workout and ask for its XP. Return the new ``workout_id`` and the XP added."""
    workout_id = feature("finish_workout")(user_id, template_id, sets, training_date)
    return workout_id, feature("award_workout_xp")(user_id, workout_id)


def demo_sets() -> list[dict]:
    """The nine sets of Workout A with example weights and reps."""
    return [
        {"exercise_id": item.exercise_id, "weight_kg": DEMO_WEIGHT_KG, "reps": DEMO_REPS}
        for item in WORKOUT_A.exercises
        for _ in range(item.set_count)
    ]


def run_demo_flow(path: Path | str, training_date: str) -> dict:
    """Run the complete flow for both demo profiles in a new database file and return what happened.

    An existing file is refused, so demo workouts can never mix with saved data.
    """
    if Path(path).exists():
        raise FileExistsError(f"the demo flow needs a new database file: {path}")
    monday = week_start(training_date)
    results = {}
    with use_database(path):
        prepare_database()
        for profile in DEMO_PROFILES:
            user_id = profile.user_id
            level = feature("assess_fitness_level")(DEMO_ANSWERS)
            plan = feature("generate_plan")(user_id, level, DEMO_ANSWERS["training_days"])
            save_level_and_plan(user_id, level, plan, training_date)
            workout_id, xp = complete_workout(user_id, WORKOUT_A.template_id, demo_sets(), training_date)
            results[user_id] = {
                "fitness_level": level,
                "workout_id": workout_id,
                "xp": xp,
                "history": feature("workout_history")(user_id),
            }
        first, second = (profile.user_id for profile in DEMO_PROFILES)
        feature("send_friend_request")(first, second)
        feature("accept_friend_request")(second, first)
        for user_id, result in results.items():
            result["leaderboard"] = feature("weekly_leaderboard")(user_id, monday)
    return {"week_start": monday, "profiles": results, "features": feature_status()}


def run_temporary_demo(folder: Path | str, training_date: str) -> dict:
    """Run the demo flow in a temporary folder inside ``folder`` and delete it afterwards, also after an error."""
    with tempfile.TemporaryDirectory(prefix="demo-", dir=folder) as temporary:
        return run_demo_flow(Path(temporary) / "demo.db", training_date)
