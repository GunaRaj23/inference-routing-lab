import json
from pathlib import Path
import subprocess
import sys
import unittest

from routing_lab.engine import POLICIES, Request, quote, replay


ROOT = Path(__file__).resolve().parents[1]


class ReplayTests(unittest.TestCase):
    def test_high_risk_falls_back_when_strong_wont_fit(self):
        req = Request("reason", 500, .9, .4, True, True)
        row = next(replay([req], "adaptive", budget=quote("fast", 500)[0]))
        self.assertEqual(row.calls, ["fast"])
        self.assertEqual(row.blocked, ["budget"])
        self.assertTrue(row.correct)

    def test_deadline_blocks_second_call_not_first(self):
        req = Request("extract", 600, .2, .3, False, True)
        fast_ms = quote("fast", 600)[1]
        strong_ms = quote("strong", 600)[1]
        row = next(replay([req], "adaptive", deadline=fast_ms + strong_ms - 1))
        self.assertEqual(row.calls, ["fast"])
        self.assertEqual(row.blocked, ["deadline"])
        self.assertIs(row.correct, False)
        self.assertEqual(row.latency, fast_ms)

    def test_successful_escalation_replaces_result_and_charges_both(self):
        req = Request("extract", 300, .2, .3, False, True)
        fast_cost, fast_ms = quote("fast", 300)
        strong_cost, strong_ms = quote("strong", 300)
        row = next(replay([req], "adaptive", budget=fast_cost + strong_cost, deadline=fast_ms + strong_ms))
        self.assertEqual(row.calls, ["fast", "strong"])
        self.assertEqual(row.cost, fast_cost + strong_cost)
        self.assertEqual(row.latency, fast_ms + strong_ms)
        self.assertIs(row.correct, True)

    def test_budget_carries_forward(self):
        req = Request("classify", 300, .2, .9, True, True)
        amount = quote("fast", 300)[0]
        first, second = replay([req, req], "always-fast", budget=amount)
        self.assertEqual(first.cost, amount)
        self.assertEqual(second.cost, 0)
        self.assertIsNone(second.correct)


class CliTests(unittest.TestCase):
    def cli(self, *args, check=True):
        return subprocess.run([sys.executable, "-m", "routing_lab", *args], cwd=ROOT,
                              capture_output=True, text=True, check=check)

    def test_seeded_report_is_repeatable_and_has_all_policies(self):
        args = ("--requests", "100", "--seed", "12", "--format", "json")
        first = self.cli(*args).stdout
        self.assertEqual(first, self.cli(*args).stdout)
        report = json.loads(first)
        self.assertEqual(set(report["policies"]), set(POLICIES))
        self.assertEqual(report["config"]["seed"], 12)
        for stats in report["policies"].values():
            self.assertEqual(stats["overall"]["requests"], 100)
            self.assertEqual(sum(s["requests"] for s in stats["by_category"].values()), 100)

    def test_zero_budget_is_reported_safely(self):
        report = json.loads(self.cli("--requests", "10", "--budget-micros", "0", "--format", "json").stdout)
        for stats in report["policies"].values():
            m = stats["overall"]
            self.assertEqual(m["coverage"], 0)
            self.assertEqual(m["total_cost_microdollars"], 0)
            self.assertIsNone(m["p95_latency_ms"])
            self.assertIsNone(m["accuracy_when_answered"])

    def test_invalid_input_exits_with_error(self):
        result = self.cli("--requests", "0", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be positive", result.stderr)


if __name__ == "__main__":
    unittest.main()
