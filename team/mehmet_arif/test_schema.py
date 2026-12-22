"""Tests for the product tables. Owner: Mehmet Arif Yörük.

Every test uses its own temporary database file, opened with the shared ``repquest.db`` helpers.
"""

import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path

from repquest import db
from repquest.contracts import FITNESS_LEVELS, MUSCLE_GROUPS
from repquest.demo_data import DEMO_PROFILES, WORKOUT_A, WORKOUT_A_EXERCISES
from team.mehmet_arif import schema

DAY = "2026-12-22"


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.conn = db.connect(db.init_db(Path(tmp.name) / "school.db"))
        self.addCleanup(self.conn.close)
        with self.conn:
            schema.create_product_tables(self.conn)

    def insert(self, table, **values):
        """Insert one row and commit it. A rejected row is rolled back."""
        columns = ", ".join(values)
        marks = ", ".join("?" * len(values))
        with self.conn:
            self.conn.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", tuple(values.values()))

    def assert_rejected(self, rule, table, **values):
        """The database refuses the row because of ``rule``: CHECK, UNIQUE, NOT NULL or FOREIGN KEY."""
        with self.assertRaisesRegex(sqlite3.IntegrityError, f"^{rule} constraint failed"):
            self.insert(table, **values)

    def add_workout(self, user_id="demo_deniz", training_date=DAY, **values):
        workout_id = uuid.uuid4().hex
        self.insert("workouts", workout_id=workout_id, user_id=user_id, training_date=training_date, **values)
        return workout_id

    def rows(self, sql, *parameters):
        return [tuple(row) for row in self.conn.execute(sql, parameters)]


class TableRulesTest(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.insert("profiles", user_id="demo_deniz", display_name="Deniz (demo)")
        self.insert("profiles", user_id="demo_ece", display_name="Ece (demo)")
        self.insert("exercises", exercise_id="squat", name="Squat", primary_muscle="legs")
        self.insert("workout_templates", template_id="workout_a", name="Workout A")

    def test_all_tables_exist(self):
        self.assertEqual(db.table_names(self.conn), sorted([*schema.TABLES, "schema_meta"]))
        self.assertEqual(len(schema.TABLES), 11)

    # Valid rows ------------------------------------------------------------------------------------------------------

    def test_every_contract_muscle_and_level_is_accepted(self):
        for muscle in MUSCLE_GROUPS:
            self.insert("exercises", exercise_id=f"test_{muscle}", name=muscle, primary_muscle=muscle)
            self.insert("exercise_secondary_muscles", exercise_id="squat", muscle=muscle)
        for level in FITNESS_LEVELS:
            with self.conn:
                self.conn.execute("DELETE FROM fitness_levels")
            self.insert("fitness_levels", user_id="demo_deniz", fitness_level=level, assessed_on=DAY)

    def test_workout_without_template_and_body_weight_set(self):
        workout_id = self.add_workout()
        self.insert("workout_sets", workout_id=workout_id, set_number=1, exercise_id="squat", weight_kg=0, reps=12)
        self.assertEqual(self.rows("SELECT template_id FROM workouts"), [(None,)])

    def test_plan_accepts_days_one_to_seven(self):
        for day in range(1, 8):
            self.insert("plan_exercises", user_id="demo_ece", day_number=day, position=1, exercise_id="squat",
                        set_count=3)

    def test_two_workouts_on_one_day_both_give_xp(self):
        for _ in range(2):
            self.insert("xp_awards", workout_id=self.add_workout(template_id="workout_a"), xp=90, earned_date=DAY)
        self.assertEqual(self.rows("SELECT COUNT(*), SUM(xp) FROM xp_awards"), [(2, 180)])

    def test_same_day_history_is_newest_first(self):
        # Inserted out of order, so the result cannot come from the insertion order.
        noon = self.add_workout(finished_at="2026-12-22 12:00:00.000")
        evening = self.add_workout(finished_at="2026-12-22 18:30:00.250")
        morning = self.add_workout(finished_at="2026-12-22 08:00:00.000")
        history = self.rows(
            "SELECT workout_id FROM workouts WHERE user_id = ? ORDER BY training_date DESC, finished_at DESC",
            "demo_deniz",
        )
        self.assertEqual(history, [(evening,), (noon,), (morning,)])

    def test_finished_at_is_filled_in_a_valid_format(self):
        self.add_workout()
        self.assertRegex(self.rows("SELECT finished_at FROM workouts")[0][0],
                         r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}$")

    def test_weekly_xp_splits_sunday_and_monday(self):
        for user_id, day, xp in (
            ("demo_deniz", "2026-12-20", 500),  # Sunday, the week before
            ("demo_deniz", "2026-12-21", 90),  # Monday
            ("demo_ece", "2026-12-27", 120),  # Sunday, the last day of the week
            ("demo_ece", "2026-12-28", 500),  # Monday, the week after
        ):
            self.insert("xp_awards", workout_id=self.add_workout(user_id, day), xp=xp, earned_date=day)
        ranking = self.rows(
            """SELECT workouts.user_id, SUM(xp_awards.xp) AS week_xp
               FROM xp_awards JOIN workouts ON workouts.workout_id = xp_awards.workout_id
               WHERE xp_awards.earned_date BETWEEN ? AND date(?, '+6 days')
               GROUP BY workouts.user_id ORDER BY week_xp DESC""",
            "2026-12-21", "2026-12-21",
        )
        self.assertEqual(ranking, [("demo_ece", 120), ("demo_deniz", 90)])

    # Duplicate rows --------------------------------------------------------------------------------------------------

    def test_duplicates_are_rejected(self):
        workout_id = self.add_workout()
        duplicates = {
            "profiles": {"user_id": "demo_new", "display_name": "New"},
            "exercises": {"exercise_id": "plank", "name": "Plank", "primary_muscle": "core"},
            "exercise_secondary_muscles": {"exercise_id": "squat", "muscle": "core"},
            "workout_templates": {"template_id": "workout_b", "name": "Workout B"},
            "template_exercises": {"template_id": "workout_a", "position": 1, "exercise_id": "squat", "set_count": 3},
            "fitness_levels": {"user_id": "demo_ece", "fitness_level": "beginner", "assessed_on": DAY},
            "plan_exercises": {"user_id": "demo_ece", "day_number": 1, "position": 1, "exercise_id": "squat",
                               "set_count": 3},
            "workouts": {"workout_id": uuid.uuid4().hex, "user_id": "demo_ece", "training_date": DAY},
            "workout_sets": {"workout_id": workout_id, "set_number": 1, "exercise_id": "squat", "weight_kg": 60,
                             "reps": 8},
            "xp_awards": {"workout_id": workout_id, "xp": 90, "earned_date": DAY},
            "friendships": {"requester_id": "demo_deniz", "addressee_id": "demo_ece"},
        }
        self.assertEqual(set(duplicates), set(schema.TABLES))
        for table, row in duplicates.items():
            with self.subTest(table=table):
                self.insert(table, **row)
                self.assert_rejected("UNIQUE", table, **row)

    def test_second_xp_award_with_other_values_is_rejected(self):
        workout_id = self.add_workout()
        self.insert("xp_awards", workout_id=workout_id, xp=90, earned_date=DAY)
        self.assert_rejected("UNIQUE", "xp_awards", workout_id=workout_id, xp=10, earned_date="2026-12-23")
        self.assertEqual(self.rows("SELECT xp, earned_date FROM xp_awards"), [(90, DAY)])

    def test_reverse_friend_request_is_rejected(self):
        self.insert("friendships", requester_id="demo_deniz", addressee_id="demo_ece")
        self.assert_rejected("UNIQUE", "friendships", requester_id="demo_ece", addressee_id="demo_deniz")

    # Invalid rows ----------------------------------------------------------------------------------------------------

    def assert_each_rejected(self, rule, table, valid, changes):
        """Each change alone makes the ``valid`` row invalid. The valid row itself is accepted at the end."""
        for column, values in changes.items():
            for value in values:
                with self.subTest(table=table, column=column, value=value):
                    self.assert_rejected(rule, table, **{**valid, column: value})
        self.insert(table, **valid)

    def test_invalid_ids_and_unknown_values_are_rejected(self):
        self.assert_each_rejected("CHECK", "profiles", {"user_id": "demo_new", "display_name": "New"},
                                  {"user_id": [""], "display_name": [""]})
        self.assert_each_rejected("CHECK", "exercises",
                                  {"exercise_id": "plank", "name": "Plank", "primary_muscle": "core"},
                                  {"exercise_id": ["Bench Press", "bench-press", "", "a" * 65], "name": [""],
                                   "primary_muscle": ["wings", "Core"]})
        self.assert_each_rejected("CHECK", "exercise_secondary_muscles", {"exercise_id": "squat", "muscle": "core"},
                                  {"muscle": ["wings"]})
        self.assert_each_rejected("CHECK", "workout_templates", {"template_id": "workout_b", "name": "Workout B"},
                                  {"template_id": [""], "name": [""]})

    def test_invalid_template_plan_and_level_rows_are_rejected(self):
        self.assert_each_rejected("CHECK", "template_exercises",
                                  {"template_id": "workout_a", "position": 1, "exercise_id": "squat", "set_count": 3},
                                  {"position": [0, 1.5], "set_count": [0, "three"]})
        self.assert_each_rejected("CHECK", "plan_exercises",
                                  {"user_id": "demo_ece", "day_number": 1, "position": 1, "exercise_id": "squat",
                                   "set_count": 3},
                                  {"day_number": [0, 8, "monday"], "position": [0], "set_count": [0]})
        self.assert_each_rejected("CHECK", "fitness_levels",
                                  {"user_id": "demo_ece", "fitness_level": "beginner", "assessed_on": DAY},
                                  {"fitness_level": ["expert", "1"], "assessed_on": ["2026-02-30"]})

    def test_invalid_workouts_are_rejected(self):
        self.assert_each_rejected(
            "CHECK", "workouts", {"workout_id": uuid.uuid4().hex, "user_id": "demo_ece", "training_date": DAY},
            {
                "workout_id": ["workout_a", str(uuid.uuid4()), "A" * 32],
                "training_date": ["2026-02-30", "22.12.2026", "2026-2-3", "2026-12-22 10:00", ""],
                "finished_at": ["2026-12-22", "2026-12-22 18:30", "2026-12-22 18:30:00", "2026-12-22T18:30:00.000",
                                "2026-12-22 25:00:00.000", "22.12.2026 18:30", "evening", ""],
            },
        )

    def test_invalid_sets_xp_and_friendships_are_rejected(self):
        workout_id = self.add_workout()
        self.assert_each_rejected("CHECK", "workout_sets",
                                  {"workout_id": workout_id, "set_number": 1, "exercise_id": "squat",
                                   "weight_kg": 62.5, "reps": 8},
                                  {"set_number": [0], "weight_kg": [-1, "heavy"], "reps": [0, 8.5, "many"]})
        self.assert_each_rejected("CHECK", "xp_awards", {"workout_id": workout_id, "xp": 90, "earned_date": DAY},
                                  {"xp": [0, -10, 9.5], "earned_date": ["22.12.2026"]})
        self.assert_each_rejected("CHECK", "friendships",
                                  {"requester_id": "demo_deniz", "addressee_id": "demo_ece", "status": "accepted"},
                                  {"addressee_id": ["demo_deniz"], "status": ["blocked"]})

    def test_missing_ids_are_rejected(self):
        self.assert_rejected("NOT NULL", "profiles", user_id=None, display_name="Nobody")
        self.assert_rejected("NOT NULL", "workouts", workout_id=None, user_id="demo_ece", training_date=DAY)
        self.assert_rejected("NOT NULL", "xp_awards", workout_id=None, xp=90, earned_date=DAY)

    def test_every_relation_rejects_an_unknown_parent(self):
        workout_id = self.add_workout()
        unknown = uuid.uuid4().hex
        rows = (
            ("exercise_secondary_muscles", {"exercise_id": "squat", "muscle": "core"}, ["exercise_id"]),
            ("template_exercises", {"template_id": "workout_a", "position": 1, "exercise_id": "squat", "set_count": 3},
             ["template_id", "exercise_id"]),
            ("fitness_levels", {"user_id": "demo_ece", "fitness_level": "beginner", "assessed_on": DAY}, ["user_id"]),
            ("plan_exercises", {"user_id": "demo_ece", "day_number": 1, "position": 1, "exercise_id": "squat",
                                "set_count": 3}, ["user_id", "exercise_id"]),
            ("workouts", {"workout_id": uuid.uuid4().hex, "user_id": "demo_ece", "template_id": "workout_a",
                          "training_date": DAY}, ["user_id", "template_id"]),
            ("workout_sets", {"workout_id": workout_id, "set_number": 1, "exercise_id": "squat", "weight_kg": 60,
                              "reps": 8}, ["workout_id", "exercise_id"]),
            ("xp_awards", {"workout_id": workout_id, "xp": 90, "earned_date": DAY}, ["workout_id"]),
            ("friendships", {"requester_id": "demo_deniz", "addressee_id": "demo_ece"},
             ["requester_id", "addressee_id"]),
        )
        for table, valid, columns in rows:
            self.assert_each_rejected("FOREIGN KEY", table, valid, {column: [unknown] for column in columns})

    def test_profile_with_history_cannot_be_deleted(self):
        self.add_workout()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"), self.conn:
            self.conn.execute("DELETE FROM profiles WHERE user_id = 'demo_deniz'")
        self.assertEqual(self.rows("SELECT COUNT(*) FROM profiles"), [(2,)])


class StartingDataTest(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.run_setup()

    def run_setup(self):
        """The complete setup, as it will run on every app start."""
        with self.conn:
            schema.create_product_tables(self.conn)
            schema.add_starting_data(self.conn)

    def snapshot(self):
        """Every row of every table."""
        return {table: self.rows(f"SELECT * FROM {table} ORDER BY 1, 2") for table in db.table_names(self.conn)}

    def test_new_database_matches_demo_data(self):
        self.assertEqual(self.rows("SELECT user_id, display_name, note FROM profiles ORDER BY rowid"),
                         [(p.user_id, p.display_name, p.note) for p in DEMO_PROFILES])
        self.assertEqual(self.rows("SELECT exercise_id, name, primary_muscle FROM exercises ORDER BY rowid"),
                         [(e.exercise_id, e.name, e.primary_muscle) for e in WORKOUT_A_EXERCISES])
        self.assertEqual(set(self.rows("SELECT exercise_id, muscle FROM exercise_secondary_muscles")),
                         {(e.exercise_id, muscle) for e in WORKOUT_A_EXERCISES for muscle in e.secondary_muscles})
        self.assertEqual(self.rows("SELECT template_id, name FROM workout_templates"),
                         [(WORKOUT_A.template_id, WORKOUT_A.name)])
        self.assertEqual(self.rows("SELECT exercise_id, set_count FROM template_exercises ORDER BY position"),
                         [(e.exercise_id, e.set_count) for e in WORKOUT_A.exercises])

    def test_new_database_has_no_user_activity(self):
        for table in ("fitness_levels", "plan_exercises", "workouts", "workout_sets", "xp_awards", "friendships"):
            self.assertEqual(self.rows(f"SELECT * FROM {table}"), [], table)

    def test_second_run_changes_nothing(self):
        before = self.snapshot()
        self.run_setup()
        self.assertEqual(self.snapshot(), before)

    def test_second_run_keeps_user_data(self):
        with self.conn:
            self.conn.execute("UPDATE profiles SET display_name = 'Renamed' WHERE user_id = 'demo_deniz'")
        workout_id = self.add_workout(template_id="workout_a")
        planned = [e.exercise_id for e in WORKOUT_A.exercises for _ in range(e.set_count)]
        for number, exercise_id in enumerate(planned, start=1):
            self.insert("workout_sets", workout_id=workout_id, set_number=number, exercise_id=exercise_id,
                        weight_kg=40, reps=10)
        self.insert("xp_awards", workout_id=workout_id, xp=90, earned_date=DAY)
        self.insert("fitness_levels", user_id="demo_deniz", fitness_level="beginner", assessed_on=DAY)
        self.insert("friendships", requester_id="demo_deniz", addressee_id="demo_ece")
        before = self.snapshot()
        self.run_setup()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(before["workout_sets"]), 9)
        self.assertIn(("Renamed",), self.rows("SELECT display_name FROM profiles"))

    def test_setup_completes_a_partly_created_database(self):
        with self.conn:
            self.conn.execute("DROP TABLE friendships")
            self.conn.execute("DELETE FROM template_exercises WHERE position = 2")
        self.run_setup()
        self.assertIn("friendships", db.table_names(self.conn))
        self.assertEqual(self.rows("SELECT COUNT(*) FROM template_exercises"), [(3,)])


if __name__ == "__main__":
    unittest.main()
