"""Generated, labelled resume and job description pairs, and the offline engine's score on them.

Run: PYTHONPATH=. python scripts/benchmark.py            (open 70%)
     PYTHONPATH=. python scripts/benchmark.py --sealed   (held-back 30%, for release checks only)

The pairs are synthetic: they measure handling of known variations, not real-world accuracy.
"""
import argparse
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

FAMILIES = {
    "software": (["Software Engineer", "Backend Developer"], "B.E. Computer Engineering",
                 ["Python", "Java", "Kubernetes", "Docker", "PostgreSQL", "Kafka", "Terraform", "React", "AWS", "FastAPI"]),
    "data": (["Data Analyst", "Data Scientist"], "B.Sc Statistics",
             ["SQL", "Python", "Tableau", "Power BI", "Airflow", "Spark", "Machine Learning", "Excel", "dbt", "Snowflake"]),
    "finance": (["Financial Analyst", "Audit Associate"], "B.Com",
                ["Excel", "Financial Modeling", "Valuation", "VBA", "Reconciliation", "Variance Analysis", "Tally",
                 "GST", "IFRS", "Budgeting"]),
    "healthcare": (["Staff Nurse", "ICU Nurse"], "B.Sc Nursing",
                   ["ACLS", "BLS", "Ventilator Management", "Triage", "Patient Assessment", "Infection Control",
                    "Phlebotomy", "Electronic Health Records", "Wound Care", "IV Therapy"]),
    "law": (["Legal Associate", "Corporate Counsel"], "LLB",
            ["Contract Drafting", "Due Diligence", "Litigation", "Legal Research", "Arbitration", "Compliance",
             "Intellectual Property", "Company Law", "Negotiation", "GDPR"]),
    "hr": (["HR Executive", "HR Business Partner"], "MBA Human Resources",
           ["Talent Acquisition", "Onboarding", "Employee Relations", "Payroll", "POSH", "Darwinbox",
            "Performance Appraisal", "Campus Hiring", "Compensation", "Exit Interviews"]),
    "sales": (["Sales Executive", "Account Manager"], "BBA",
              ["Lead Generation", "Salesforce", "Cold Calling", "Negotiation", "Account Management", "HubSpot",
               "Pipeline Management", "Forecasting", "B2B Sales", "Channel Sales"]),
    "marketing": (["Marketing Specialist", "Digital Marketer"], "BBA",
                  ["SEO", "SEM", "Google Analytics", "Content Strategy", "Email Marketing", "Social Media Marketing",
                   "Copywriting", "Google Ads", "Brand Management", "Market Research"]),
    "education": (["Teacher", "Lecturer"], "B.Ed",
                  ["Lesson Planning", "Classroom Management", "Curriculum Design", "Student Assessment", "Moodle",
                   "Differentiated Instruction", "Parent Communication", "Google Classroom", "Mentoring", "Phonics"]),
    "mechanical": (["Design Engineer", "Production Engineer"], "B.E. Mechanical Engineering",
                   ["SolidWorks", "CATIA", "ANSYS", "AutoCAD", "GD&T", "DFMEA", "Lean Manufacturing", "Six Sigma",
                    "PLC", "CNC Programming"]),
}
NAMES = ["Asha Rao", "Vikram Shah", "Meera Nair", "Daniel Costa", "Fatima Khan", "José Álvarez", "Li Wei",
         "Grace Okafor", "Arjun Menon", "Sara Novak", "Omar Haddad", "Priya Das"]
HEADINGS = {"exp": ["Experience", "WORK EXPERIENCE", "Employment History", "Career History", "Professional Experience"],
            "skills": ["Skills", "TECHNICAL SKILLS", "Core Competencies", "Key Skills"],
            "edu": ["Education", "ACADEMIC BACKGROUND", "Educational Qualifications"]}
COMPANIES = ["Nimbus", "Orbit", "Meridian", "Cobalt", "Harbor", "Keystone", "Lumen", "Vertex"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _range(rng, start, end):
    (sy, sm), (ey, em) = start, end
    style = rng.choice(["mon", "long", "num"])
    if style == "num":
        return f"{sm + 1:02d}/{sy} - {em + 1:02d}/{ey}"
    joiner = " - " if style == "mon" else " to "
    return f"{MONTHS[sm]} {sy}{joiner}{MONTHS[em]} {ey}"


def make_case(index: int) -> dict:
    rng = random.Random(9000 + index)
    family = list(FAMILIES)[index % len(FAMILIES)]
    titles, degree, pool = FAMILIES[family]
    skills = rng.sample(pool, 6)
    jobs, year = [], 2024
    for _ in range(rng.choice([1, 2, 2, 3])):
        length = rng.randint(1, 3)
        sm = rng.randrange(12)
        jobs.append(((year - length, sm), (year, sm), rng.choice(titles), rng.choice(COMPANIES) + " Group"))
        year -= length + 1
    months = sum((e[0] * 12 + e[1] + 1) - (s[0] * 12 + s[1]) for s, e, _, _ in jobs)

    in_list = skills[:4]                      # listed under skills
    in_bullets = skills[4:]                   # only mentioned inside a job
    lines = [rng.choice(NAMES), f"person{index}@example.com | (555) 010-{1000 + index}", ""]
    lines.append(rng.choice(HEADINGS["exp"]))
    layout = rng.choice(["stacked", "pipe", "comma"])
    for n, (start, end, title, company) in enumerate(jobs):
        when = _range(rng, start, end)
        if layout == "pipe":
            lines.append(f"{title} | {company} | {when}")
        elif layout == "comma":
            lines += [f"{title}, {company}", when]
        else:
            lines += [title, company, when]
        lines.append(f"- Delivered regular work for the {company} team")
        if n == 0:
            lines += [f"- Used {s} on a daily basis" for s in in_bullets]
    lines += ["", rng.choice(HEADINGS["skills"]), ", ".join(in_list),
              "", rng.choice(HEADINGS["edu"]), f"{degree}, {year}"]
    missing = rng.sample([s for s in pool if s not in skills], 3)
    if rng.random() < 0.3:
        lines.insert(4, f"No experience in {missing[0]}.")

    ask_years = rng.choice([1, 2, 6, 12])
    asked = [(s, True) for s in rng.sample(skills, 3)] + [(s, False) for s in missing[:2]]
    rng.shuffle(asked)
    requirements = [s for s, _ in asked] + [f"{ask_years}+ years of experience"]
    gold = [int(m) for _, m in asked] + [int(months / 12 >= ask_years)]
    if rng.random() < 0.3:                     # the same asks, written as prose
        names = ", ".join(s for s, _ in asked)
        jd = (f"{titles[0]}\nWe need someone with at least {ask_years} years of experience. "
              f"You must know {names}.")
        order = {s: g for (s, _), g in zip(asked, gold)}
        requirements = [f"{ask_years}+ years of experience"] + [s for s, _ in asked]
        gold = [gold[-1]] + [order[s] for s, _ in asked]
    else:
        jd = f"{titles[0]}\nRequirements\n" + "\n".join(f"- {r}" for r in requirements)
    return {"id": index, "family": family, "resume": "\n".join(lines), "jd": jd, "skills": skills,
            "jobs": [(t, c) for _, _, t, c in jobs], "years": months / 12,
            "requirements": requirements, "met": gold}


def cases(sealed: bool):
    for index in range(120):
        if (index * 7 % 10 >= 7) == sealed:
            yield make_case(index)


def score(sealed: bool = False) -> dict:
    import tests._isolation  # noqa: F401
    from agents.fit_analyzer import FitAnalyzerAgent
    from agents.jd_analyzer import JDAnalyzerAgent
    from agents.resume_reviewer import ResumeReviewerAgent
    totals = dict(cases=0, skill_hit=0, skill_all=0, jobs_ok=0, title_ok=0, title_all=0, years_ok=0,
                  verdict_ok=0, verdict_all=0, false_met=0, unmet=0)
    by_family = {}
    started = time.perf_counter()
    for case in cases(sealed):
        resume = ResumeReviewerAgent.__new__(ResumeReviewerAgent)._generate_failsafe_resume(case["resume"])
        jd = JDAnalyzerAgent.__new__(JDAnalyzerAgent)._generate_failsafe_jd(case["jd"])
        fit = FitAnalyzerAgent.__new__(FitAnalyzerAgent)._generate_failsafe_fit(resume, jd)
        got = [s.lower() for s in resume["technical_skills"]]
        totals["cases"] += 1
        totals["skill_hit"] += sum(s.lower() in got for s in case["skills"])
        totals["skill_all"] += len(case["skills"])
        jobs = resume["work_experience"]
        totals["jobs_ok"] += len(jobs) == len(case["jobs"])
        pairs = {(j.get("role"), j.get("company")) for j in jobs}
        totals["title_ok"] += sum(p in pairs for p in case["jobs"])
        totals["title_all"] += len(case["jobs"])
        totals["years_ok"] += abs((resume.get("total_experience_years") or 0) - case["years"]) <= 0.6
        rows = [r for r in fit["requirements_matrix"] if r["category"] == "Mandatory"]
        family = by_family.setdefault(case["family"], [0, 0])
        for name, gold in zip(case["requirements"], case["met"]):
            row = next((r for r in rows if name.lower() in r["requirement"].lower()
                        or r["requirement"].lower() in name.lower()), None)
            said = bool(row and row["status"] == "Matched")
            ok = row is not None and said == bool(gold)
            totals["verdict_all"] += 1
            totals["verdict_ok"] += ok
            totals["unmet"] += not gold
            totals["false_met"] += said and not gold
            family[0] += ok
            family[1] += 1
    totals["seconds_per_case"] = (time.perf_counter() - started) / max(totals["cases"], 1)
    totals["by_family"] = by_family
    return totals


def report(t: dict) -> str:
    def pct(a, b):
        return f"{100 * a / b:.0f}%" if b else "-"
    lines = [f"cases {t['cases']}", f"skill recall      {pct(t['skill_hit'], t['skill_all'])}",
             f"job count right   {pct(t['jobs_ok'], t['cases'])}",
             f"title and company {pct(t['title_ok'], t['title_all'])}",
             f"years within 0.6  {pct(t['years_ok'], t['cases'])}",
             f"verdicts right    {pct(t['verdict_ok'], t['verdict_all'])}",
             f"false Met         {pct(t['false_met'], t['unmet'])}",
             f"seconds per case  {t['seconds_per_case']:.2f}",
             "verdicts by family: " + ", ".join(f"{k} {pct(*v)}" for k, v in t["by_family"].items())]
    return "\n".join(lines)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--sealed", action="store_true")
    print(report(score(args.parse_args().sealed)))
