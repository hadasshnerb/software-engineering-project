import unittest

from src.algorithms import BaselineMatcher
from src.models import AllocationEdge, AllocationInstance
from src.validator import MatchingValidator


class BaselineMatcherTests(unittest.TestCase):
    def setUp(self):
        self.matcher = BaselineMatcher()

    def test_reroutes_an_existing_match_to_find_maximum_cardinality(self):
        instance = AllocationInstance(
            agents=("c1", "c2"),
            resources=("r1", "r2"),
            edges=(
                AllocationEdge("c1", "r1", "compatible"),
                AllocationEdge("c1", "r2", "compatible"),
                AllocationEdge("c2", "r1", "compatible"),
            ),
        )

        matching = self.matcher.solve(instance)

        self.assertEqual(len(matching), 2)
        self.assertEqual(set(matching), {"c1", "c2"})
        self.assertEqual(set(matching.values()), {"r1", "r2"})

    def test_ignores_relaxable_edges(self):
        instance = AllocationInstance(
            agents=("c1", "c2"),
            resources=("r1", "r2"),
            edges=(
                AllocationEdge("c1", "r1", "compatible"),
                AllocationEdge("c2", "r2", "relaxable", 0.0),
            ),
        )

        self.assertEqual(self.matcher.solve(instance), {"c1": "r1"})

    def test_returns_empty_matching_without_hard_edges(self):
        instance = AllocationInstance(agents=("c1",), resources=("r1",), edges=())

        self.assertEqual(self.matcher.solve(instance), {})


class MatchingValidatorTests(unittest.TestCase):
    def test_rejects_non_compatible_baseline_assignment(self):
        instance = AllocationInstance(
            agents=("c1",),
            resources=("r1",),
            edges=(AllocationEdge("c1", "r1", "relaxable", 1.0),),
        )

        with self.assertRaisesRegex(ValueError, "non-compatible edge"):
            MatchingValidator().validate_baseline(instance, {"c1": "r1"})


if __name__ == "__main__":
    unittest.main()
