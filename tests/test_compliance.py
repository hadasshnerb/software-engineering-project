import tempfile
import unittest
from pathlib import Path

from src.algorithms import Algorithm1Matcher, ParticipationMatcher
from src.algorithms.participation import guaranteed_agents
from src.compliance import draw_compliant, evaluate_compliance
from src.models import AllocationEdge, AllocationInstance
from src.pipeline import (
    _compliance_rows,
    _save_compliance_figure,
    _summarize_compliance,
    _validate_compliance,
)


class ComplianceTests(unittest.TestCase):
    def setUp(self):
        # b can use r1 only if a gives it up and moves to r2.
        self.instance = AllocationInstance(
            ("a", "b"),
            ("r1", "r2"),
            (
                AllocationEdge("a", "r1", "compatible"),
                AllocationEdge("a", "r2", "relaxable", 1),
                AllocationEdge("b", "r1", "relaxable", 1),
            ),
        )
        self.guaranteed = guaranteed_agents(("a", "b"), ("r1", "r2"), {("a", "r1")})

    def test_weak_recommendations_break_promises_when_one_agent_refuses(self):
        weak = ParticipationMatcher().solve(self.instance, 2, guarantee="WNH-WB")
        self.assertEqual(set(weak.recommendations), {("a", "r2"), ("b", "r1")})
        self.assertEqual(
            evaluate_compliance(self.instance, weak.recommendations, self.guaranteed),
            {"matches": 2, "unprotected_relaxers": 0, "harmed_agents": 0},
        )
        self.assertEqual(
            evaluate_compliance(self.instance, (("b", "r1"),), self.guaranteed),
            {"matches": 1, "unprotected_relaxers": 1, "harmed_agents": 1},
        )
        strong = Algorithm1Matcher().solve(self.instance, 2)
        self.assertEqual(strong.recommendations, ())

    def test_draws_are_reproducible_nested_and_sized_by_the_rate(self):
        asked = [(f"a{index}", "r") for index in range(10)]
        draws = [draw_compliant(asked, rate, 7) for rate in (0, 0.25, 0.5, 1)]
        self.assertEqual([len(draw) for draw in draws], [0, 3, 5, 10])
        self.assertTrue(set(draws[1]) < set(draws[2]) < set(draws[3]))
        self.assertEqual(draws[2], draw_compliant(asked[::-1], 0.5, 7))
        with self.assertRaises(ValueError):
            draw_compliant(asked, 1.1, 7)

    def test_broken_guarantees_are_rejected(self):
        broken = {"matches": 1, "unprotected_relaxers": 1, "harmed_agents": 1}
        for method, rate in (("SNH-SB", 0.5), ("SNH-WB", 0.5), ("WNH-WB", 1)):
            with self.subTest(method=method), self.assertRaises(ValueError):
                _validate_compliance(method, rate, broken)
        _validate_compliance("WNH-WB", 0.5, broken)
        _validate_compliance("ILP", 1, broken)

    def test_rows_summary_and_figure(self):
        rows = []
        for seed in (1, 2):
            rows += _compliance_rows(
                self.instance,
                {"SNH-SB": (), "WNH-WB": (("a", "r2"), ("b", "r1"))},
                0.1,
                seed,
            )
        summary = _summarize_compliance(rows)
        self.assertEqual(len(summary), 10)
        full = summary[-1]
        self.assertEqual((full["matches"], full["gain_per_relaxer"]), (2, 0.5))
        with tempfile.TemporaryDirectory() as folder:
            self.assertGreater(
                _save_compliance_figure(summary, Path(folder)).stat().st_size, 0
            )


if __name__ == "__main__":
    unittest.main()
