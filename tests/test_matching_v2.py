"""Work history, skill aliases, negation, prose job descriptions and years requirements."""
import unittest

import tests._isolation  # noqa: F401
from agents.jd_analyzer import JDAnalyzerAgent
from utils.requirements_extra import other_evidence
from utils.skill_terms import find_terms
from utils.work_history import parse_jobs, total_years


class WorkHistoryTests(unittest.TestCase):
    def test_title_company_and_dates_on_separate_lines(self):
        jobs = parse_jobs(["Software Engineer", "Nimbus Labs, Pune", "Jan 2021 - Dec 2022", "- Built APIs",
                           "Junior Developer, Orbit Soft", "Jun 2018 - Dec 2020", "- Built front ends"])
        self.assertEqual([j["role"] for j in jobs], ["Software Engineer", "Junior Developer"])
        self.assertEqual(jobs[1]["company"], "Orbit Soft")
        self.assertEqual(jobs[0]["achievements"], ["Built APIs"])

    def test_one_line_headers_and_overlapping_jobs(self):
        jobs = parse_jobs(["HR Partner | Meridian | 2019 - 2024", "- x", "HR Executive | Cobalt | 2016 - 2020", "- y"])
        self.assertEqual(len(jobs), 2)
        self.assertEqual(total_years(jobs), 8.0)

    def test_no_dates_gives_no_years(self):
        self.assertIsNone(total_years(parse_jobs(["Intern at Acme", "- helped"])))


class MatchingTests(unittest.TestCase):
    def test_aliases_count_and_negated_lines_do_not(self):
        terms = find_terms("Ran k8s and Postgres\nNo exposure to Embedded Software")
        self.assertIn("Kubernetes", terms)
        self.assertIn("PostgreSQL", terms)
        self.assertNotIn("Embedded Software", terms)

    def test_prose_job_description_yields_requirements(self):
        jd = JDAnalyzerAgent.__new__(JDAnalyzerAgent)._generate_failsafe_jd(
            "HR Manager\nYou have at least 6 years in human resources and know payroll well.")
        names = [m["requirement"] for m in jd["mandatory_skills"]]
        self.assertIn("6+ years of experience", names)
        self.assertIn("Payroll", names)

    def test_years_requirement_is_decided_by_dates(self):
        ask = {"requirement": "software development experience", "min_years": 4}
        self.assertIsNotNone(other_evidence(ask, ask["requirement"], {"total_experience_years": 6.0}))
        self.assertIsNone(other_evidence(ask, ask["requirement"], {"total_experience_years": 2.0}))


class EvidenceTests(unittest.TestCase):
    RESUME = {"evidence_lines": ["Skills", "Python, Docker", "- Built services in Python"],
              "technical_skills": ["Python", "Docker"]}

    def test_a_met_verdict_quotes_the_work_line(self):
        from utils.requirements_extra import cite
        self.assertEqual(cite("Python", self.RESUME)["line"], 3)

    def test_some_of_several_skills_is_partly(self):
        from agents.fit_analyzer import FitAnalyzerAgent
        jd = {"mandatory_skills": [{"requirement": "Docker and Kubernetes"}, {"requirement": "Python"}]}
        rows = FitAnalyzerAgent.__new__(FitAnalyzerAgent)._generate_failsafe_fit(self.RESUME, jd)["requirements_matrix"]
        self.assertEqual([r["verdict"] for r in rows], ["Partly", "Met"])
        self.assertIn("line 3", rows[1]["evidence_or_gap"])


if __name__ == "__main__":
    unittest.main()
