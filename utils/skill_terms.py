"""
utils/skill_terms.py
Skill terms the keyword report looks for inside sentence-style JD requirements
('Hands-on proficiency with Docker, Kubernetes and AWS').

A reviewed list, not a learned model: add a term when a real JD needs it. Synonyms (for example
'Postgres' / 'PostgreSQL') come from data/keyword_synonyms.json and apply on both sides.
Terms in CASE_SENSITIVE only count as a standalone capitalised word, so 'go live' or
'go-to-market' is not the Go language and a lone 'r' is not the R language.
"""

from typing import List

SKILL_TERMS: List[str] = [
    # Languages
    "Python", "Java", "JavaScript", "TypeScript", "Go", "Rust", "C++", "C#", "C", "R", "Scala",
    "Kotlin", "Swift", "Ruby", "PHP", "SQL", "Bash", "MATLAB", "SAS",
    # Back end and APIs
    "FastAPI", "Flask", "Django", "Spring", "Spring Boot", "Node.js", "Express", "GraphQL", "gRPC",
    "REST", "RESTful APIs", "Microservices", "Starlette", ".NET",
    # Front end
    "React", "Angular", "Vue", "Next.js", "HTML", "CSS", "Tailwind", "Figma",
    # Data stores
    "PostgreSQL", "MySQL", "SQLite", "MongoDB", "Redis", "Cassandra", "DynamoDB", "Elasticsearch",
    "Snowflake", "BigQuery", "Redshift", "Oracle",
    # Data and ML
    "Spark", "Hadoop", "Kafka", "Airflow", "dbt", "Pandas", "NumPy", "scikit-learn", "TensorFlow",
    "PyTorch", "Machine Learning", "Deep Learning", "NLP", "Computer Vision", "Statistics",
    "Data Analysis", "Data Modeling", "ETL", "A/B testing", "LLM",
    # Cloud and operations
    "AWS", "Azure", "GCP", "Docker", "Kubernetes", "Terraform", "Ansible", "Linux", "CI/CD",
    "GitHub Actions", "Jenkins", "Git", "Prometheus", "Grafana", "Observability",
    # Analytics and business tools
    "Excel", "Power BI", "Tableau", "Looker", "DAX", "Power Query", "SAP", "Salesforce", "JIRA",
    "Financial Modeling", "Valuation", "Agile", "Scrum", "Product Management",
    "Stakeholder Management", "Business Analysis",
]

# Short names that are also ordinary words or letters: matched only as these standalone words.
# 'Golang' counts as Go. A neighbouring letter, digit, '+', '#' or '-' blocks the match, so C++ is
# not C, and 'Go-to-market', 'C-level' and 'R-squared' are not languages.
_EDGE = r"A-Za-z0-9+#\-"
CASE_SENSITIVE = {
    "Go": r"(?<![" + _EDGE + r"])(?:Go|Golang|golang)(?![" + _EDGE + r"])",
    "R": r"(?<![" + _EDGE + r"])R(?![" + _EDGE + r"])",
    "C": r"(?<![" + _EDGE + r"])C(?![" + _EDGE + r"])",
    # 'ability to excel' and 'excel at' are the verb, not the spreadsheet.
    "Excel": r"(?i)(?<![\w-])(?<!\bto )(?<!\bwill )(?<!\bcan )(?<!\bwho )(?<!\byou )"
             r"excel(?![\w-])(?!\s+(?:at|under)\b)",
    # The dot is part of the name: 'net promoter score' is not .NET.
    ".NET": r"(?i)(?:(?<!\w)|(?<=asp)|(?<=ado)|(?<=vb))\.net(?!\w)|\bdot ?net\b",
}
