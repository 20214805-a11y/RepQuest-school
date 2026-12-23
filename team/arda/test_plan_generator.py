"""Acceptance and detail tests: Fitness Level Test and Personal Workout Plan. Owner: Arda Tözün."""

import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from repquest import db
from repquest.contracts import FITNESS_LEVELS, MUSCLE_GROUPS
from team.arda.plan_generator import (
    POINT_LIMITS,
    QUESTIONS,
    TRAINING_BY_LEVEL,
    assess_fitness_level,
    generate_plan,
    saved_level,
    saved_plan,
    strength_points,
)
from team.mehmet_arif import integration

DENIZ, ECE = "demo_deniz", "demo_ece"
ANSWERS = {"push_ups": 20, "squats": 30, "plank_seconds": 60, "training_days": 3}
TODAY = "2026-12-23"


def answers(push_ups=0, squats=0, plank_seconds=0, training_days=3):
    return {"push_ups": push_ups, "squats": squats, "plank_seconds": plank_seconds, "training_days": training_days}


class PlanTestCase(unittest.TestCase):
    """Every test gets its own new database with the starting data."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        database = integration.use_database(Path(tmp.name) / "school.db")
        database.__enter__()
        self.addCleanup(database.__exit__, None, None, None)
        integration.prepare_database()

    def library(self):
        with closing(db.connect()) as conn:
            return {row["exercise_id"]: row["primary_muscle"] for row in conn.execute("SELECT * FROM exercises")}

    def fill_library(self, per_muscle=3):
        """Add made-up exercises, so that every muscle group has at least ``per_muscle``."""
        with closing(db.connect()) as conn, conn:
            conn.executemany(
                "INSERT INTO exercises (exercise_id, name, primary_muscle) VALUES (?, ?, ?)",
                [(f"test_{muscle}_{n}", f"Test {muscle} {n}", muscle)
                 for muscle in MUSCLE_GROUPS for n in range(per_muscle)],
            )


class PlanGeneratorAcceptance(PlanTestCase):
    def take_test(self):
        level = assess_fitness_level(ANSWERS)
        return level, generate_plan(DENIZ, level, ANSWERS["training_days"])

    def test_same_answers_give_same_fitness_level(self):
        """20 push-ups, 30 squats and a 60-second plank twice give the same fitness level."""
        self.assertEqual(self.take_test()[0], self.take_test()[0])
        self.assertEqual(self.take_test()[0], "intermediate")

    def test_same_answers_give_same_plan(self):
        """The same answers twice give the same plan with three training days."""
        first, second = self.take_test()[1], self.take_test()[1]
        self.assertEqual(first, second)
        self.assertEqual({item["day_number"] for item in first}, {1, 2, 3})

    def test_plan_uses_only_library_exercise_ids(self):
        """Every exercise_id in the plan exists in the exercise library, whatever the level and the days."""
        for filled in (False, True):
            if filled:
                self.fill_library()
            library = self.library()
            for level in FITNESS_LEVELS:
                for days in range(1, 8):
                    with self.subTest(filled=filled, level=level, days=days):
                        plan = generate_plan(DENIZ, level, days)
                        self.assertTrue(plan)
                        self.assertLessEqual({item["exercise_id"] for item in plan}, set(library))


class FitnessLevelTest(unittest.TestCase):
    def test_every_limit_counts_from_exactly_that_value(self):
        for key, (first, second) in POINT_LIMITS.items():
            for value, points in ((0, 0), (first - 1, 0), (first, 1), (second - 1, 1), (second, 2)):
                with self.subTest(key=key, value=value):
                    self.assertEqual(strength_points(answers(**{key: value})), points)

    def test_points_decide_the_level(self):
        cases = (
            (answers(), 0, "beginner"),
            (answers(push_ups=10), 1, "beginner"),
            (answers(push_ups=10, squats=20), 2, "intermediate"),
            (answers(push_ups=25, squats=40), 4, "intermediate"),
            (answers(push_ups=25, squats=40, plank_seconds=30), 5, "advanced"),
            (answers(push_ups=25, squats=40, plank_seconds=90), 6, "advanced"),
        )
        for given, points, level in cases:
            with self.subTest(points=points):
                self.assertEqual((strength_points(given), assess_fitness_level(given)), (points, level))

    def test_training_days_do_not_change_the_level(self):
        self.assertEqual({assess_fitness_level({**ANSWERS, "training_days": days}) for days in range(1, 8)},
                         {"intermediate"})

    def test_wrong_answers_are_rejected(self):
        for bad in (-1, 2.5, "20", None, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                assess_fitness_level({**ANSWERS, "push_ups": bad})
        with self.assertRaises(ValueError):
            assess_fitness_level({"push_ups": 20})

    def test_every_limit_can_be_reached_on_the_screen(self):
        questions = {question.key: question for question in QUESTIONS}
        self.assertEqual(set(questions), set(ANSWERS))
        for key, limits in POINT_LIMITS.items():
            for limit in limits:
                with self.subTest(key=key, limit=limit):
                    self.assertEqual((limit - questions[key].start) % questions[key].step, 0)
                    self.assertLessEqual(limit, questions[key].maximum)


class PlanRulesTest(PlanTestCase):
    def test_level_sets_the_amount_of_training(self):
        self.fill_library()
        for level, training in TRAINING_BY_LEVEL.items():
            with self.subTest(level=level):
                plan = generate_plan(DENIZ, level, 3)
                self.assertEqual({item["set_count"] for item in plan}, {training.sets})
                for day in (1, 2, 3):
                    positions = [item["position"] for item in plan if item["day_number"] == day]
                    self.assertEqual(positions, list(range(1, training.exercises_per_day + 1)))

    def test_exercise_is_never_repeated_on_the_same_day(self):
        with closing(db.connect()) as conn, conn:  # An unbalanced library: four for the chest, one back, one legs.
            conn.executemany("INSERT INTO exercises (exercise_id, name, primary_muscle) VALUES (?, ?, 'chest')",
                             [(f"test_chest_{n}", f"Test chest {n}") for n in range(3)])
        for level in FITNESS_LEVELS:
            plan = generate_plan(DENIZ, level, 7)
            for day in range(1, 8):
                ids = [item["exercise_id"] for item in plan if item["day_number"] == day]
                with self.subTest(level=level, day=day):
                    self.assertEqual(len(ids), TRAINING_BY_LEVEL[level].exercises_per_day)
                    self.assertEqual(len(ids), len(set(ids)))

    def test_small_library_gives_shorter_days(self):
        """The starting library has only the three exercises of Workout A."""
        plan = generate_plan(DENIZ, "advanced", 2)
        self.assertEqual([item["exercise_id"] for item in plan], ["bench_press", "dumbbell_row", "squat"] * 2)

    def test_week_is_balanced_between_muscle_groups(self):
        self.fill_library()
        library = self.library()
        for level in FITNESS_LEVELS:
            for days in range(2, 8):
                muscles = [library[item["exercise_id"]] for item in generate_plan(DENIZ, level, days)]
                counts = [muscles.count(muscle) for muscle in MUSCLE_GROUPS]
                with self.subTest(level=level, days=days):
                    self.assertGreaterEqual(min(counts), 1)
                    self.assertLessEqual(max(counts) - min(counts), 1)

    def test_next_exercise_of_a_group_is_used_when_it_comes_up_again(self):
        self.fill_library(per_muscle=2)
        plan = generate_plan(DENIZ, "beginner", 4)  # 12 exercises: every one of the 6 groups twice.
        self.assertEqual(len({item["exercise_id"] for item in plan}), 12)

    def test_wrong_input_is_rejected(self):
        for user_id, level, days in ((DENIZ, "expert", 3), (DENIZ, "beginner", 0), (DENIZ, "beginner", 8),
                                     (DENIZ, "beginner", "3"), ("nobody", "beginner", 3)):
            with self.subTest(user_id=user_id, level=level, days=days), self.assertRaises(ValueError):
                generate_plan(user_id, level, days)

    def test_empty_library_is_rejected(self):
        with closing(db.connect()) as conn, conn:
            for table in ("template_exercises", "exercise_secondary_muscles", "exercises"):
                conn.execute(f"DELETE FROM {table}")
        with self.assertRaisesRegex(ValueError, "library is empty"):
            generate_plan(DENIZ, "beginner", 3)


class SavedPlanTest(PlanTestCase):
    def test_nothing_is_saved_before_the_first_test(self):
        self.assertIsNone(saved_level(DENIZ))
        self.assertEqual(saved_plan(DENIZ), [])

    def test_saved_plan_is_the_generated_plan_with_names(self):
        plan = generate_plan(DENIZ, "intermediate", 3)
        integration.save_level_and_plan(DENIZ, "intermediate", plan, TODAY)
        self.assertEqual(saved_level(DENIZ), "intermediate")
        saved = saved_plan(DENIZ)
        self.assertEqual([{key: item[key] for key in plan[0]} for item in saved], plan)
        self.assertEqual([item["name"] for item in saved[:3]], ["Bench Press", "Dumbbell Row", "Squat"])
        self.assertIsNone(saved_level(ECE))
        self.assertEqual(saved_plan(ECE), [])

    def test_team_flow_uses_these_functions(self):
        """Mehmet Arif's flow no longer needs its stand-ins for the level test and the plan."""
        states = {item["name"]: item["state"] for item in integration.feature_status()}
        self.assertEqual((states["assess_fitness_level"], states["generate_plan"]), ("ready", "ready"))


if __name__ == "__main__":
    unittest.main()
