"""Deterministic workload generation and constrained policy replay."""

from dataclasses import dataclass
from math import ceil
from random import Random

POLICIES = ("always-fast", "always-strong", "adaptive")
CATEGORIES = ("classify", "extract", "reason")


@dataclass(frozen=True)
class Request:
    category: str
    tokens: int
    risk: float
    confidence: float
    fast_correct: bool
    strong_correct: bool


def clamp(p):
    return max(0.01, min(0.99, p))


def workload(count, seed):
    rng = Random(seed)
    for _ in range(count):
        category = rng.choices(CATEGORIES, (5, 3, 2))[0]
        lo, hi = dict(classify=(0.02, 0.45), extract=(0.18, 0.72), reason=(0.45, 0.98))[category]
        difficulty = rng.uniform(lo, hi)
        tokens = rng.randint(100, 1600 if category == "reason" else 900)
        risk = clamp(difficulty + rng.gauss(0, 0.13))
        fast_p = 0.99 - 0.68 * difficulty
        strong_p = 0.995 - 0.20 * difficulty
        latent = rng.random()
        fast_correct = latent < fast_p
        confidence = clamp(fast_p + (0.14 if fast_correct else -0.18) + rng.gauss(0, 0.16))
        yield Request(category, tokens, risk, confidence, fast_correct, latent < strong_p)


def quote(model, tokens):
    """Return integer microdollars and milliseconds."""
    return (70 + 2 * tokens, 35 + tokens // 10) if model == "fast" else (
        220 + 9 * tokens, 140 + tokens // 3
    )


@dataclass
class Outcome:
    category: str
    calls: list
    blocked: list
    correct: bool | None
    cost: int
    latency: int


def replay(requests, policy, budget=None, deadline=650, risk=0.67, confidence=0.55):
    if policy not in POLICIES:
        raise ValueError(f"unknown policy: {policy}")
    if (budget is not None and budget < 0) or deadline < 1:
        raise ValueError("budget must be non-negative and deadline positive")
    spend = 0
    for req in requests:
        row = Outcome(req.category, [], [], None, 0, 0)

        def call(model):
            cost, delay = quote(model, req.tokens)
            if budget is not None and spend + row.cost + cost > budget:
                row.blocked.append("budget")
                return False
            if row.latency + delay > deadline:
                row.blocked.append("deadline")
                return False
            row.cost += cost
            row.latency += delay
            row.calls.append(model)
            row.correct = req.fast_correct if model == "fast" else req.strong_correct
            return True

        if policy == "always-fast":
            call("fast")
        elif policy == "always-strong":
            call("strong")
        elif req.risk >= risk:
            if not call("strong"):
                call("fast")
        elif call("fast") and req.confidence < confidence:
            call("strong")  # If blocked, preserve the completed fast response.
        spend += row.cost
        yield row


def summarize(rows):
    n = len(rows)
    completed = sorted(row.latency for row in rows if row.correct is not None)
    correct = sum(row.correct is True for row in rows)
    cost = sum(row.cost for row in rows)
    return dict(requests=n, answered=len(completed), correct=correct,
                success_rate=correct / n, coverage=len(completed) / n,
                accuracy_when_answered=correct / len(completed) if completed else None,
                total_cost_microdollars=cost, mean_cost_microdollars=cost / n,
                p95_latency_ms=completed[ceil(.95 * len(completed)) - 1] if completed else None,
                escalations=sum(row.calls == ["fast", "strong"] for row in rows),
                strong_calls=sum("strong" in row.calls for row in rows),
                budget_blocked_requests=sum("budget" in row.blocked for row in rows),
                deadline_blocked_requests=sum("deadline" in row.blocked for row in rows))


def evaluate(count, seed, budget, deadline, risk, confidence):
    requests = list(workload(count, seed))
    policies = {}
    for name in POLICIES:
        rows = list(replay(requests, name, budget, deadline, risk, confidence))
        slices = {key: [row for row in rows if row.category == key] for key in CATEGORIES}
        policies[name] = dict(overall=summarize(rows),
                              by_category={k: summarize(v) for k, v in slices.items() if v})
    return dict(schema_version=1, config=dict(requests=count, seed=seed, budget_microdollars=budget,
                deadline_ms=deadline, risk_threshold=risk, confidence_threshold=confidence),
                policies=policies)
