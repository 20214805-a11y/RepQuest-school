"""Acceptance test: Friends and Weekly Leaderboard. Owner: Kelvin Chukwukelu.

XP rows are written directly, so the test does not depend on the workout or XP features.
"""

import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path

from repquest import db
from team.kelvin import social
from team.mehmet_arif import integration

DENIZ, ECE = "demo_deniz", "demo_ece"
LAST_SUNDAY, MONDAY, SUNDAY, NEXT_MONDAY = "2026-12-20", "2026-12-21", "2026-12-27", "2026-12-28"


class SocialAcceptance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        database = integration.use_database(Path(tmp.name) / "social.db")
        database.__enter__()
        self.addCleanup(database.__exit__, None, None, None)
        integration.prepare_database()

    def become_friends(self):
        social.send_friend_request(DENIZ, ECE)
        social.accept_friend_request(ECE, DENIZ)

    def add_xp(self, user_id, xp, day):
        workout_id = uuid.uuid4().hex
        with closing(db.connect()) as conn, conn:
            conn.execute("INSERT INTO workouts (workout_id, user_id, training_date) VALUES (?, ?, ?)",
                         (workout_id, user_id, day))
            conn.execute("INSERT INTO xp_awards (workout_id, xp, earned_date) VALUES (?, ?, ?)", (workout_id, xp, day))

    def ranking(self, user_id):
        return [(row["user_id"], row["week_xp"]) for row in social.weekly_leaderboard(user_id, MONDAY)]

    def test_demo_friends_see_each_other_on_leaderboard(self):
        """After Deniz and Ece become friends, both appear on each other's leaderboard."""
        self.become_friends()
        self.assertEqual(self.ranking(DENIZ), [(DENIZ, 0), (ECE, 0)])
        self.assertEqual(self.ranking(ECE), [(DENIZ, 0), (ECE, 0)])

    def test_previous_week_xp_does_not_count(self):
        """Only Monday to Sunday of the selected week counts."""
        self.become_friends()
        self.add_xp(DENIZ, 500, LAST_SUNDAY)
        self.add_xp(DENIZ, 10, MONDAY)
        self.add_xp(ECE, 90, SUNDAY)
        self.add_xp(DENIZ, 500, NEXT_MONDAY)
        self.assertEqual(self.ranking(DENIZ), [(ECE, 90), (DENIZ, 10)])

    def test_pending_request_is_not_a_friendship(self):
        social.send_friend_request(DENIZ, ECE)
        self.assertEqual(social.friendship_state(DENIZ, ECE), "sent")
        self.assertEqual(social.friendship_state(ECE, DENIZ), "received")
        self.assertEqual(self.ranking(DENIZ), [(DENIZ, 0)])

    def test_wrong_requests_are_rejected(self):
        with self.assertRaises(ValueError):
            social.send_friend_request(DENIZ, DENIZ)
        social.send_friend_request(DENIZ, ECE)
        for sender, receiver in ((DENIZ, ECE), (ECE, DENIZ)):
            with self.assertRaises(ValueError):
                social.send_friend_request(sender, receiver)
        with self.assertRaises(ValueError):
            social.accept_friend_request(DENIZ, ECE)  # The sender cannot accept.

    def test_week_must_start_on_monday(self):
        with self.assertRaises(ValueError):
            social.weekly_leaderboard(DENIZ, SUNDAY)


if __name__ == "__main__":
    unittest.main()
