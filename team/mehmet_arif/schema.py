"""Product tables and relations. Owner: Mehmet Arif Yörük.

Expected behavior and the acceptance example: see README.md in this folder. Plain-language guide: EXPLAINED.md.

Rules from the shared contract (repquest/contracts.py):
- IDs are TEXT: ``user_id``, ``exercise_id``, ``template_id`` and ``workout_id``. A template such as ``workout_a`` is
  not a finished workout; finishing a workout creates a new ``workout_id``.
- XP awards are unique per ``workout_id`` and keep the date they were earned.
- The setup must work on an empty database and be safe to run again.

Open the database with ``repquest.db.connect``: SQLite checks foreign keys only when the connection turns them on.
The functions here do not commit. Call them inside ``with conn:``, which commits, or rolls back after an error.

Total XP, game level, avatar stage, streak and leaderboard have no table. They are calculated from these tables.
"""

from __future__ import annotations

import sqlite3

from repquest.demo_data import DEMO_PROFILES, WORKOUT_A, WORKOUT_A_EXERCISES

# Parents come before the tables that refer to them. Primary keys say NOT NULL because SQLite allows NULL in a TEXT
# primary key otherwise. The typeof() checks are needed because SQLite would store text or 8.5 in an INTEGER column.
TABLES: dict[str, str] = {
    "profiles": """
        CREATE TABLE IF NOT EXISTS profiles (
            user_id      TEXT NOT NULL PRIMARY KEY CHECK (user_id <> ''),
            display_name TEXT NOT NULL CHECK (display_name <> ''),
            note         TEXT NOT NULL DEFAULT ''
        )""",
    "exercises": """
        CREATE TABLE IF NOT EXISTS exercises (
            exercise_id    TEXT NOT NULL PRIMARY KEY
                           CHECK (length(exercise_id) BETWEEN 1 AND 64 AND exercise_id NOT GLOB '*[^a-z0-9_]*'),
            name           TEXT NOT NULL CHECK (name <> ''),
            primary_muscle TEXT NOT NULL
                           CHECK (primary_muscle IN ('chest', 'back', 'legs', 'shoulders', 'arms', 'core'))
        )""",
    "exercise_secondary_muscles": """
        CREATE TABLE IF NOT EXISTS exercise_secondary_muscles (
            exercise_id TEXT NOT NULL REFERENCES exercises (exercise_id),
            muscle      TEXT NOT NULL CHECK (muscle IN ('chest', 'back', 'legs', 'shoulders', 'arms', 'core')),
            PRIMARY KEY (exercise_id, muscle)
        )""",
    "workout_templates": """
        CREATE TABLE IF NOT EXISTS workout_templates (
            template_id TEXT NOT NULL PRIMARY KEY CHECK (template_id <> ''),
            name        TEXT NOT NULL CHECK (name <> '')
        )""",
    # position is the order of the exercise in the template, starting at 1.
    "template_exercises": """
        CREATE TABLE IF NOT EXISTS template_exercises (
            template_id TEXT NOT NULL REFERENCES workout_templates (template_id),
            position    INTEGER NOT NULL CHECK (typeof(position) = 'integer' AND position >= 1),
            exercise_id TEXT NOT NULL REFERENCES exercises (exercise_id),
            set_count   INTEGER NOT NULL CHECK (typeof(set_count) = 'integer' AND set_count >= 1),
            PRIMARY KEY (template_id, position)
        )""",
    # The current result of the level test, one row per profile. It is not the game level.
    "fitness_levels": """
        CREATE TABLE IF NOT EXISTS fitness_levels (
            user_id       TEXT NOT NULL PRIMARY KEY REFERENCES profiles (user_id),
            fitness_level TEXT NOT NULL CHECK (fitness_level IN ('beginner', 'intermediate', 'advanced')),
            assessed_on   TEXT NOT NULL CHECK (assessed_on IS date(assessed_on))
        )""",
    # day_number is the first, second, ... training day of the week, not a weekday.
    "plan_exercises": """
        CREATE TABLE IF NOT EXISTS plan_exercises (
            user_id     TEXT NOT NULL REFERENCES profiles (user_id),
            day_number  INTEGER NOT NULL CHECK (typeof(day_number) = 'integer' AND day_number BETWEEN 1 AND 7),
            position    INTEGER NOT NULL CHECK (typeof(position) = 'integer' AND position >= 1),
            exercise_id TEXT NOT NULL REFERENCES exercises (exercise_id),
            set_count   INTEGER NOT NULL CHECK (typeof(set_count) = 'integer' AND set_count >= 1),
            PRIMARY KEY (user_id, day_number, position)
        )""",
    # Finished workouts only. template_id is NULL when the exercises were chosen freely. training_date is the local
    # day. finished_at is a UTC time, used only to order workouts of the same day.
    "workouts": """
        CREATE TABLE IF NOT EXISTS workouts (
            workout_id    TEXT NOT NULL PRIMARY KEY
                          CHECK (length(workout_id) = 32 AND workout_id NOT GLOB '*[^0-9a-f]*'),
            user_id       TEXT NOT NULL REFERENCES profiles (user_id),
            template_id   TEXT REFERENCES workout_templates (template_id),
            training_date TEXT NOT NULL CHECK (training_date IS date(training_date)),
            finished_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now'))
                          CHECK (finished_at IS strftime('%Y-%m-%d %H:%M:%f', finished_at))
        )""",
    # set_number is the order of the set in the whole workout: 1 to 9 for Workout A. 0 kg means body weight only.
    "workout_sets": """
        CREATE TABLE IF NOT EXISTS workout_sets (
            workout_id  TEXT NOT NULL REFERENCES workouts (workout_id),
            set_number  INTEGER NOT NULL CHECK (typeof(set_number) = 'integer' AND set_number >= 1),
            exercise_id TEXT NOT NULL REFERENCES exercises (exercise_id),
            weight_kg   REAL NOT NULL CHECK (typeof(weight_kg) = 'real' AND weight_kg >= 0),
            reps        INTEGER NOT NULL CHECK (typeof(reps) = 'integer' AND reps >= 1),
            PRIMARY KEY (workout_id, set_number)
        )""",
    # workout_id is the primary key, so a workout can give XP only once. Its owner is found through workouts.
    "xp_awards": """
        CREATE TABLE IF NOT EXISTS xp_awards (
            workout_id  TEXT NOT NULL PRIMARY KEY REFERENCES workouts (workout_id),
            xp          INTEGER NOT NULL CHECK (typeof(xp) = 'integer' AND xp >= 1),
            earned_date TEXT NOT NULL CHECK (earned_date IS date(earned_date))
        )""",
    "friendships": """
        CREATE TABLE IF NOT EXISTS friendships (
            requester_id TEXT NOT NULL REFERENCES profiles (user_id),
            addressee_id TEXT NOT NULL REFERENCES profiles (user_id),
            status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted')),
            PRIMARY KEY (requester_id, addressee_id),
            CHECK (requester_id <> addressee_id)
        )""",
}

# One row per pair of people: after A asks B, B cannot also ask A.
FRIENDSHIP_PAIR_INDEX = """
    CREATE UNIQUE INDEX IF NOT EXISTS friendships_one_per_pair
    ON friendships (min(requester_id, addressee_id), max(requester_id, addressee_id))"""


def create_product_tables(conn: sqlite3.Connection) -> None:
    """Create the product tables and their relations if they are missing."""
    for statement in TABLES.values():
        conn.execute(statement)
    conn.execute(FRIENDSHIP_PAIR_INDEX)


def add_starting_data(conn: sqlite3.Connection) -> None:
    """Add the demo profiles and Workout A if they are missing. Existing rows are never changed.

    ``ON CONFLICT ... DO NOTHING`` skips only rows whose key already exists. ``INSERT OR IGNORE`` would also hide rows
    that break a CHECK rule.
    """
    conn.executemany(
        "INSERT INTO profiles (user_id, display_name, note) VALUES (?, ?, ?) ON CONFLICT (user_id) DO NOTHING",
        [(p.user_id, p.display_name, p.note) for p in DEMO_PROFILES],
    )
    conn.executemany(
        "INSERT INTO exercises (exercise_id, name, primary_muscle) VALUES (?, ?, ?) "
        "ON CONFLICT (exercise_id) DO NOTHING",
        [(e.exercise_id, e.name, e.primary_muscle) for e in WORKOUT_A_EXERCISES],
    )
    conn.executemany(
        "INSERT INTO exercise_secondary_muscles (exercise_id, muscle) VALUES (?, ?) "
        "ON CONFLICT (exercise_id, muscle) DO NOTHING",
        [(e.exercise_id, muscle) for e in WORKOUT_A_EXERCISES for muscle in e.secondary_muscles],
    )
    conn.execute(
        "INSERT INTO workout_templates (template_id, name) VALUES (?, ?) ON CONFLICT (template_id) DO NOTHING",
        (WORKOUT_A.template_id, WORKOUT_A.name),
    )
    conn.executemany(
        "INSERT INTO template_exercises (template_id, position, exercise_id, set_count) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (template_id, position) DO NOTHING",
        [
            (WORKOUT_A.template_id, position, item.exercise_id, item.set_count)
            for position, item in enumerate(WORKOUT_A.exercises, start=1)
        ],
    )
