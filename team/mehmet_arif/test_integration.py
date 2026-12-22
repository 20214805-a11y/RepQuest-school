"""Detail tests for the integration flow and the temporary stand-ins. Owner: Mehmet Arif Yörük.

The stand-in tests call ``temporary_features`` directly. Delete them together with the stand-in they test.
"""

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from repquest import db
from team.mehmet_arif import integration, schema, temporary_features

DENIZ, ECE = "demo_deniz", "demo_ece"
SUNDAY_BEFORE, MONDAY, SUNDAY, MONDAY_AFTER = "2026-12-20", "2026-12-21", "2026-12-27", "2026-12-28"


def unfinished(*args):
    raise NotImplementedError("not built yet")


class FlowTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        database = integration.use_database(self.folder / "school.db")
        database.__enter__()
        self.addCleanup(database.__exit__, None, None, None)
        integration.prepare_database()

    def rows(self, sql, *parameters):
        with closing(db.connect()) as conn:
            return [tuple(row) for row in conn.execute(sql, parameters)]

    def finish(self, user_id=DENIZ, day=MONDAY, sets=None):
        return temporary_features.finish_workout(user_id, "workout_a", sets or integration.demo_sets(), day)

    def finish_with_xp(self, user_id, day):
        return temporary_features.award_workout_xp(user_id, self.finish(user_id, day))

    def ranking(self, user_id, week_start=MONDAY):
        return [(row["user_id"], row["week_xp"])
                for row in temporary_features.weekly_leaderboard(user_id, week_start)]


class TemporaryWorkoutTest(FlowTestCase):
    def test_one_bad_set_saves_nothing(self):
        for bad in ({"exercise_id": "squat", "weight_kg": 40, "reps": 0},
                    {"exercise_id": "unknown", "weight_kg": 40, "reps": 10}):
            with self.subTest(bad=bad):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.finish(sets=[*integration.demo_sets(), bad])
                self.assertEqual(self.rows("SELECT * FROM workouts"), [])
                self.assertEqual(self.rows("SELECT * FROM workout_sets"), [])

    def test_workout_without_sets_is_rejected(self):
        with self.assertRaises(ValueError):
            temporary_features.finish_workout(DENIZ, "workout_a", [], MONDAY)
        self.assertEqual(self.rows("SELECT * FROM workouts"), [])

    def test_history_is_newest_first_and_only_your_own(self):
        older, newer = self.finish(day=MONDAY), self.finish(day=SUNDAY)
        self.finish(ECE)
        history = temporary_features.workout_history(DENIZ)
        self.assertEqual([row["workout_id"] for row in history], [newer, older])


class TemporaryXpTest(FlowTestCase):
    def test_second_request_gives_zero(self):
        workout_id = self.finish()
        self.assertEqual(temporary_features.award_workout_xp(DENIZ, workout_id), 90)
        self.assertEqual(temporary_features.award_workout_xp(DENIZ, workout_id), 0)
        self.assertEqual(self.rows("SELECT workout_id, xp, earned_date FROM xp_awards"), [(workout_id, 90, MONDAY)])

    def test_xp_for_another_persons_workout_is_rejected(self):
        with self.assertRaises(ValueError):
            temporary_features.award_workout_xp(ECE, self.finish(DENIZ))
        self.assertEqual(self.rows("SELECT * FROM xp_awards"), [])


class TemporaryLeaderboardTest(FlowTestCase):
    def become_friends(self):
        temporary_features.send_friend_request(DENIZ, ECE)
        temporary_features.accept_friend_request(ECE, DENIZ)

    def test_only_xp_from_monday_to_sunday_counts(self):
        self.become_friends()
        for user_id, day in ((DENIZ, SUNDAY_BEFORE), (DENIZ, SUNDAY_BEFORE), (DENIZ, MONDAY),
                             (ECE, MONDAY), (ECE, SUNDAY), (DENIZ, MONDAY_AFTER), (DENIZ, MONDAY_AFTER)):
            self.finish_with_xp(user_id, day)
        self.assertEqual(self.ranking(DENIZ), [(ECE, 180), (DENIZ, 90)])
        self.assertEqual(self.ranking(ECE), [(ECE, 180), (DENIZ, 90)])

    def test_friend_without_xp_is_shown_with_zero(self):
        self.become_friends()
        self.finish_with_xp(ECE, MONDAY)
        self.assertEqual(self.ranking(DENIZ), [(ECE, 90), (DENIZ, 0)])

    def test_pending_requests_and_strangers_are_not_shown(self):
        with closing(db.connect()) as conn, conn:
            conn.execute("INSERT INTO profiles (user_id, display_name) VALUES ('demo_third', 'Third (demo)')")
        self.finish_with_xp("demo_third", MONDAY)
        temporary_features.send_friend_request(DENIZ, ECE)
        self.assertEqual(self.ranking(DENIZ), [(DENIZ, 0)])
        self.assertEqual(self.ranking(ECE), [(ECE, 0)])
        temporary_features.accept_friend_request(ECE, DENIZ)
        self.assertEqual(self.ranking(DENIZ), [(DENIZ, 0), (ECE, 0)])

    def test_sender_cannot_accept_their_own_request(self):
        temporary_features.send_friend_request(DENIZ, ECE)
        with self.assertRaises(ValueError):
            temporary_features.accept_friend_request(DENIZ, ECE)
        self.assertEqual(self.rows("SELECT status FROM friendships"), [("pending",)])

    def test_week_must_start_on_monday(self):
        with self.assertRaises(ValueError):
            temporary_features.weekly_leaderboard(DENIZ, SUNDAY)


class IntegrationTest(FlowTestCase):
    def test_week_start_is_the_monday(self):
        self.assertEqual(
            [integration.week_start(day) for day in (SUNDAY_BEFORE, MONDAY, SUNDAY, MONDAY_AFTER)],
            ["2026-12-14", MONDAY, MONDAY, MONDAY_AFTER],
        )

    def test_new_level_test_replaces_the_old_plan(self):
        for level, days in (("beginner", 3), ("intermediate", 1)):
            plan = temporary_features.generate_plan(DENIZ, level, days)
            integration.save_level_and_plan(DENIZ, level, plan, MONDAY)
        self.assertEqual(self.rows("SELECT user_id, fitness_level FROM fitness_levels"), [(DENIZ, "intermediate")])
        self.assertEqual(self.rows("SELECT DISTINCT day_number FROM plan_exercises"), [(1,)])

    def test_invalid_plan_keeps_the_old_level_and_plan(self):
        plan = temporary_features.generate_plan(DENIZ, "beginner", 1)
        integration.save_level_and_plan(DENIZ, "beginner", plan, MONDAY)
        with self.assertRaises(sqlite3.IntegrityError):
            integration.save_level_and_plan(DENIZ, "advanced", [{**plan[0], "exercise_id": "unknown"}], MONDAY)
        self.assertEqual(self.rows("SELECT fitness_level FROM fitness_levels"), [("beginner",)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM plan_exercises"), [(3,)])

    def test_owner_function_replaces_the_stand_in_when_ready(self):
        def built(user_id, workout_id):
            return 5

        with mock.patch("team.duru.gamification.award_workout_xp", unfinished):
            self.assertIs(integration.feature("award_workout_xp"), temporary_features.award_workout_xp)
        with mock.patch("team.duru.gamification.award_workout_xp", built):
            self.assertIs(integration.feature("award_workout_xp"), built)
            _, xp = integration.complete_workout(DENIZ, "workout_a", integration.demo_sets(), MONDAY)
        self.assertEqual(xp, 5)

    def test_error_in_a_ready_function_is_not_hidden(self):
        def broken(user_id, workout_id):
            raise KeyError("bug in the real feature")

        with mock.patch("team.duru.gamification.award_workout_xp", broken), self.assertRaises(KeyError):
            integration.complete_workout(DENIZ, "workout_a", integration.demo_sets(), MONDAY)

    def test_status_shows_temporary_and_missing_features(self):
        # All owner functions are replaced by unfinished ones, so this test still holds when the team adds code.
        for name, module in integration.FEATURES.items():
            patcher = mock.patch(f"{module}.{name}", unfinished, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        states = {item["name"]: item["state"] for item in integration.feature_status()}
        missing = {"game_level", "avatar_stage", "current_streak", "all_exercises", "search_exercises"}
        self.assertEqual(states, {name: "not ready" if name in missing else "temporary"
                                  for name in integration.FEATURES})
        with self.assertRaises(RuntimeError):
            integration.feature("avatar_stage")
        with mock.patch("team.duru.gamification.avatar_stage", lambda level: "stage"):
            states = {item["name"]: item["state"] for item in integration.feature_status()}
        self.assertEqual(states["avatar_stage"], "ready")

    def test_status_names_the_owner(self):
        owners = {item["name"]: item["owner"] for item in integration.feature_status()}
        self.assertEqual(owners["finish_workout"], "Judith Ilunga")
        self.assertEqual(owners["weekly_leaderboard"], "Kelvin Chukwukelu")

    def test_demo_flow_refuses_an_existing_file(self):
        self.finish()
        before = self.rows("SELECT * FROM workouts")
        with self.assertRaises(FileExistsError):
            integration.run_demo_flow(self.folder / "school.db", MONDAY)
        self.assertEqual(self.rows("SELECT * FROM workouts"), before)

    def test_table_counts_follow_the_saved_rows(self):
        counts = integration.table_counts()
        self.assertEqual(list(counts), list(schema.TABLES))
        self.assertEqual({table: count for table, count in counts.items() if count},
                         {"profiles": 2, "exercises": 3, "exercise_secondary_muscles": 4, "workout_templates": 1,
                          "template_exercises": 3})
        self.finish()
        counts = integration.table_counts()
        self.assertEqual((counts["workouts"], counts["workout_sets"]), (1, 9))

    def test_temporary_demo_leaves_no_files(self):
        before = sorted(self.folder.iterdir())
        result = integration.run_temporary_demo(self.folder, MONDAY)
        self.assertEqual([profile["xp"] > 0 for profile in result["profiles"].values()], [True, True])
        self.assertEqual(sorted(self.folder.iterdir()), before)
        self.assertEqual(self.rows("SELECT * FROM workouts"), [])

    def test_failed_temporary_demo_leaves_no_files(self):
        before = sorted(self.folder.iterdir())
        with mock.patch.object(integration, "complete_workout", side_effect=RuntimeError("demo problem")):
            with self.assertRaisesRegex(RuntimeError, "demo problem"):
                integration.run_temporary_demo(self.folder, MONDAY)
        self.assertEqual(sorted(self.folder.iterdir()), before)

    def test_use_database_restores_the_setting(self):
        for previous in ({}, {db.DB_PATH_ENV: "before.db"}):
            with self.subTest(previous=previous), mock.patch.dict(os.environ):
                os.environ.pop(db.DB_PATH_ENV, None)
                os.environ.update(previous)
                with self.assertRaises(ZeroDivisionError), integration.use_database("other.db"):
                    self.assertEqual(os.environ[db.DB_PATH_ENV], "other.db")
                    1 / 0
                self.assertEqual(os.environ.get(db.DB_PATH_ENV), previous.get(db.DB_PATH_ENV))


if __name__ == "__main__":
    unittest.main()
