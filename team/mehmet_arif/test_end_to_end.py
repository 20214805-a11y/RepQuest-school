"""Acceptance test: Database and Integration. Owner: Mehmet Arif Yörük.

This test uses TEMPORARY stand-ins (``temporary_features.py``) for every team feature that is not ready. A pass shows
that the tables and the connected flow work. It does not show that the teammates' features are finished. When an owner's
function is ready, the same test runs with that function instead.
"""

import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from repquest import db
from team.mehmet_arif import integration

DENIZ, ECE = "demo_deniz", "demo_ece"
TRAINING_DATE = "2026-12-22"  # A Tuesday.
MONDAY = "2026-12-21"


class EndToEndAcceptance(unittest.TestCase):
    def test_full_flow_with_two_demo_profiles(self):
        """Fresh database: both demo profiles go from level test to weekly leaderboard."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "fresh.db"

        result = integration.run_demo_flow(path, TRAINING_DATE)

        self.assertEqual(result["week_start"], MONDAY)
        self.assertEqual(set(result["profiles"]), {DENIZ, ECE})
        self.assertNotEqual(result["profiles"][DENIZ]["workout_id"], result["profiles"][ECE]["workout_id"])
        for user_id, profile in result["profiles"].items():
            with self.subTest(user_id=user_id):
                # The workout appears once in the profile's own history, with the nine sets of Workout A.
                self.assertEqual([(row["workout_id"], row["template_id"], row["set_count"])
                                  for row in profile["history"]], [(profile["workout_id"], "workout_a", 9)])
                self.assertGreater(profile["xp"], 0)
                # Both friends are on the leaderboard of this week with the XP of their workout.
                self.assertEqual({row["user_id"]: row["week_xp"] for row in profile["leaderboard"]},
                                 {name: other["xp"] for name, other in result["profiles"].items()})
                # Asking for XP again gives nothing.
                with integration.use_database(path):
                    self.assertEqual(integration.feature("award_workout_xp")(user_id, profile["workout_id"]), 0)

        # The saved rows agree with the results: one workout, one XP award, a level and a plan for each profile.
        with closing(db.connect(path)) as conn:
            saved = conn.execute(
                """SELECT workouts.user_id, workouts.workout_id, xp_awards.xp, xp_awards.earned_date
                   FROM workouts JOIN xp_awards ON xp_awards.workout_id = workouts.workout_id"""
            ).fetchall()
            self.assertEqual({tuple(row) for row in saved},
                             {(user_id, profile["workout_id"], profile["xp"], TRAINING_DATE)
                              for user_id, profile in result["profiles"].items()})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM workouts").fetchone()[0], 2)
            for table in ("fitness_levels", "plan_exercises"):
                users = conn.execute(f"SELECT DISTINCT user_id FROM {table}").fetchall()
                self.assertEqual({row["user_id"] for row in users}, {DENIZ, ECE}, table)


if __name__ == "__main__":
    unittest.main()
