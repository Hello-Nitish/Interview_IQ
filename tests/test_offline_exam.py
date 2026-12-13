"""The exam built without a Gemini key.

It used to be four finance questions repeated to make thirty, shown to every role.
"""
import unittest

import tests._isolation  # noqa: F401
from agents.online_test_agent import OnlineTestAgent

FINANCE_ONLY = ("liquidity", "solvency", "revolving credit", "covenant", "balance sheet", "var 99")

CHECKLIST = [
    {"topic": "Go or Python in production environments", "weight": 1.0},
    {"topic": "Relational databases (PostgreSQL, Redis)", "weight": 2.0},
    {"topic": "Kubernetes", "weight": 1.5},
]


class OfflineExamTests(unittest.TestCase):
    def setUp(self):
        self.test = OnlineTestAgent()._generate_failsafe_test(CHECKLIST, "Senior Distributed Systems Engineer")
        self.questions = self.test["questions"]

    def test_thirty_distinct_questions(self):
        self.assertEqual(len(self.questions), 30)
        scenarios = {q["question"].split(": ", 1)[1] for q in self.questions}
        self.assertEqual(len(scenarios), 30)

    def test_no_finance_wording_for_an_engineering_role(self):
        text = " ".join(q["question"] + " ".join(q["options"].values()) + q["explanation"]
                        for q in self.questions).lower()
        self.assertEqual([w for w in FINANCE_ONLY if w in text], [])

    def test_answer_position_and_length_give_nothing_away(self):
        letters = [q["correct_option"] for q in self.questions]
        self.assertEqual(set(letters), {"A", "B", "C", "D"})
        self.assertNotEqual(letters[:12], letters[12:24])
        longest = sum(
            len(q["options"][q["correct_option"]]) == max(len(o) for o in q["options"].values())
            for q in self.questions
        )
        self.assertLess(longest, 18)

    def test_options_are_distinct_and_the_result_is_marked_offline(self):
        for q in self.questions:
            self.assertEqual(len(set(q["options"].values())), 4, q["question"])
        self.assertTrue(self.test["is_failsafe"])


if __name__ == "__main__":
    unittest.main()
