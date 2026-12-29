"""Scores the reranker on the reworded pairs in scripts/benchmark_meaning.py (same split)."""
import time

from scripts.benchmark_meaning import PAIRS, measure
from utils import rerank


def main():
    started = time.perf_counter()
    rows = [(rerank.supports(r, line), shows) for r, line, shows in PAIRS]
    per = (time.perf_counter() - started) / len(rows)
    tune, report = rows[:16], rows[16:]
    best = max(sorted({s for s, _ in tune}), key=lambda t: (measure(tune, t)[0], -measure(tune, t)[1], t))
    print(f"threshold {best:.3f}  ({per:.2f} s per pair)")
    print("tuning half: right %.0f%%, false Met %.0f%%" % tuple(100 * x for x in measure(tune, best)))
    print("report half: right %.0f%%, false Met %.0f%%" % tuple(100 * x for x in measure(report, best)))
    print("at 0.5:      right %.0f%%, false Met %.0f%%" % tuple(100 * x for x in measure(report, 0.5)))


if __name__ == "__main__":
    main()
