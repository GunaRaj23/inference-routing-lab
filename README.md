# Inference Routing Lab

**When is a stronger model worth a second call?** Replay three routing policies on the same synthetic workload and compare the cost, deadline, and quality trade-offs. This is a simulator: it does not call, train, or benchmark real models.

## Run it

From the repository root, with Python 3.10 or newer. No installation, dependencies, credentials, or network required.

```sh
python -m routing_lab
python -m routing_lab --budget-micros 2000000 --deadline-ms 650 --format json
python -m unittest discover -s tests -v
```

### Example: 1,000 requests, seed 42, 650 ms deadline

| Policy | End-to-end success | Coverage | Mean cost (µ$) | p95 completed latency |
| --- | ---: | ---: | ---: | ---: |
| Always fast | 71.9% | 100.0% | 1,210.3 | 158 ms |
| Always strong | 91.6% | 99.2% | 5,236.7 | 535 ms |
| Adaptive | 84.5% | 100.0% | 2,599.6 | 537 ms |

On this fixture, adaptive routing saves about 50% of mean cost versus always strong, at the expense of 7.1 percentage points of end-to-end success. It does **not** improve p95 latency: a sequential escalation pays for both calls. Under a total budget of 2,000,000 simulated microdollars, always fast reaches 71.9% success and adaptive reaches 67.4%. Early upgrades can exhaust the budget and leave later requests unanswered; a policy that reserves funds for future traffic might do better.

## Experiment design

```text
Seeded classify/extract/reason requests
  -> replay identical requests per policy
  -> gate each call against remaining budget and deadline
  -> aggregate overall and per-category results
```

- **Always fast / always strong** are fixed-route baselines. A blocked call leaves the request unanswered.
- **Adaptive** starts with the strong model when the request's noisy risk estimate crosses the threshold, otherwise starts fast and escalates a low-confidence result. A blocked strong-first call falls back to fast; a blocked upgrade keeps the fast answer.
- **Shared workload:** the same latent draw determines both outcomes, so if fast is correct, strong is also correct by construction. The router sees a risk estimate before dispatch and a simulated confidence signal after a fast call, not the correctness labels.
- **Accounting:** predicted call costs and latencies are exact within the simulator. The budget is reset per policy, carried forward across requests, and never exceeded. Sequential calls add their latency and both count toward spend.
- **Metrics:** success = correct / all requests, while coverage = answered / all requests. Accuracy among answered requests and p95 completed latency are also reported, but can conceal rejection under tight constraints. JSON includes category slices, block counts, escalation counts, assumptions, and schema version. Absent categories are omitted for small runs.

Compare thresholds without changing the workload:

```sh
python -m routing_lab --risk-threshold 0.50 --confidence-threshold 0.65
python -m routing_lab --risk-threshold 0.80 --confidence-threshold 0.40
```

## Limits

Correctness, prices, confidence, and latency are generated from explicit assumptions, not observed model behavior. The stronger route never makes an otherwise correct answer wrong, and the simulated confidence is intentionally informative: correct fast answers receive a positive shift and wrong ones a negative shift before noise. These assumptions can make escalation look better than it would with imperfect model ordering and calibration. The simulator has no queueing or outages and uses deterministic duration quotes. Treat the result as evidence about this policy **under this model**, not about real providers. Before deployment, replay held-out traffic with observed costs, calibrated confidence, quality labels, and measured service times.
