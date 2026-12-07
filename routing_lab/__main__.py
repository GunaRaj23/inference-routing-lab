"""Compare inference routing policies on a reproducible simulated workload."""

import argparse
import json

from .engine import evaluate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--budget-micros", type=int, help="Total microdollars for each policy")
    parser.add_argument("--deadline-ms", type=int, default=650)
    parser.add_argument("--risk-threshold", type=float, default=0.67)
    parser.add_argument("--confidence-threshold", type=float, default=0.55)
    parser.add_argument("--format", choices=("table", "json"), default="table")
    a = parser.parse_args()
    if a.requests < 1 or a.deadline_ms < 1:
        parser.error("--requests and --deadline-ms must be positive")
    if a.budget_micros is not None and a.budget_micros < 0:
        parser.error("--budget-micros must be non-negative")
    if not (0 <= a.risk_threshold <= 1 and 0 <= a.confidence_threshold <= 1):
        parser.error("thresholds must be between 0 and 1")
    report = evaluate(a.requests, a.seed, a.budget_micros, a.deadline_ms,
                      a.risk_threshold, a.confidence_threshold)
    if a.format == "json":
        print(json.dumps(report, indent=2, sort_keys=True))
        return
    budget = "unlimited" if a.budget_micros is None else str(a.budget_micros)
    print(f"Simulation: n={a.requests}, seed={a.seed}, deadline={a.deadline_ms} ms, budget={budget}")
    print(f"{'Policy':<16} {'Success':>8} {'Coverage':>9} {'Mean cost (micros)':>19} {'p95 (ms)':>9} {'Escalated':>10}")
    for name, stats in report["policies"].items():
        m = stats["overall"]
        p95 = "-" if m["p95_latency_ms"] is None else str(m["p95_latency_ms"])
        print(f"{name:<16} {m['success_rate']:>8.1%} {m['coverage']:>9.1%} "
              f"{m['mean_cost_microdollars']:>19.1f} {p95:>9} {m['escalations']:>10}")


if __name__ == "__main__":
    main()
