"""Requirements worded differently from the resume line that proves them, and ones it does not prove.

Run: PYTHONPATH=. python scripts/benchmark_meaning.py
The first half of the pairs tunes the threshold; the second half reports on it.
"""
from utils import semantic

# (requirement, resume line, does the line show it)
PAIRS = [
    ("People management", "- Led a team of six analysts and ran their reviews", True),
    ("Cloud cost optimisation", "- Cut the monthly AWS bill by 18% through rightsizing", True),
    ("Hiring experience", "- Recruited 40 engineers across two cities", True),
    ("Patient care in intensive care", "- Nursed ventilated patients on a 12-bed ICU", True),
    ("Financial reporting", "- Prepared monthly P&L and balance sheet packs for directors", True),
    ("Container orchestration", "- Ran production workloads on a Kubernetes cluster", True),
    ("Contract negotiation", "- Agreed terms with vendors and closed supplier agreements", True),
    ("Teaching young children", "- Taught phonics and numeracy to Year 1 pupils", True),
    ("People management", "- Wrote unit tests for the billing service", False),
    ("Cloud cost optimisation", "- Built React components for the web portal", False),
    ("Hiring experience", "- Prepared monthly P&L packs for directors", False),
    ("Patient care in intensive care", "- Managed the hospital payroll run", False),
    ("Financial reporting", "- Organised the annual sports day for pupils", False),
    ("Container orchestration", "- Packed and dispatched shipping containers at the port", False),
    ("Contract negotiation", "- Drew wiring diagrams in AutoCAD", False),
    ("Teaching young children", "- Trained new sales staff on the CRM", False),
    ("Data visualisation", "- Designed Tableau dashboards used by the sales heads", True),
    ("Customer relationship management", "- Looked after 30 key accounts and kept renewals above 90%", True),
    ("Incident response", "- Took on-call shifts and restored service during outages", True),
    ("Lesson planning", "- Wrote weekly schemes of work for three classes", True),
    ("Regulatory compliance", "- Filed statutory returns and passed two labour audits", True),
    ("Mechanical design", "- Modelled chassis brackets and released drawings", True),
    ("Search engine optimisation", "- Raised organic traffic by rewriting titles and fixing crawl errors", True),
    ("Legal research", "- Found case law to support the litigation team's arguments", True),
    ("Data visualisation", "- Administered the office network and printers", False),
    ("Customer relationship management", "- Maintained the PostgreSQL backup scripts", False),
    ("Incident response", "- Designed the leaflet for the open day", False),
    ("Lesson planning", "- Planned the factory's shift rota", False),
    ("Regulatory compliance", "- Ran social media campaigns for the launch", False),
    ("Mechanical design", "- Designed the company logo and brand colours", False),
    ("Search engine optimisation", "- Optimised SQL queries for the reporting database", False),
    ("Legal research", "- Ran user research interviews for the mobile app", False),
]


def scored(pairs):
    return [(semantic.best_line(r, [line])[1], shows) for r, line, shows in pairs]


def measure(rows, threshold):
    right = sum((s >= threshold) == shows for s, shows in rows)
    false_met = sum(s >= threshold and not shows for s, shows in rows)
    return right / len(rows), false_met / max(sum(not shows for _, shows in rows), 1)


def main():
    tune, report = scored(PAIRS[:16]), scored(PAIRS[16:])
    threshold = max(sorted(s for s, _ in tune), key=lambda t: (measure(tune, t)[0], t))
    print(f"threshold {threshold:.3f}")
    print("tuning half:  right %.0f%%, false Met %.0f%%" % tuple(100 * x for x in measure(tune, threshold)))
    print("report half:  right %.0f%%, false Met %.0f%%" % tuple(100 * x for x in measure(report, threshold)))


if __name__ == "__main__":
    main()
