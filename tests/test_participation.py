import itertools
import unittest

import networkx as nx

from src.algorithms import ParticipationMatcher
from src.models import AllocationEdge, AllocationInstance
from src.validator import MatchingValidator


class ParticipationMatcherTests(unittest.TestCase):
    def setUp(self):
        self.matcher = ParticipationMatcher()
        self.validator = MatchingValidator()

    def test_wnh_wb_can_allocate_more_than_snh_wb(self):
        instance = AllocationInstance(
            agents=("a", "b"),
            resources=("r1", "r2", "r3"),
            edges=(
                AllocationEdge("a", "r3", "relaxable", 1.0),
                AllocationEdge("b", "r2", "relaxable", 1.0),
                AllocationEdge("b", "r3", "compatible"),
            ),
        )

        snh_wb = self.matcher.solve(instance, 2, guarantee="SNH-WB")
        wnh_wb = self.matcher.solve(instance, 2, guarantee="WNH-WB")

        self.validator.validate_participation_solution(
            instance,
            snh_wb.assignments,
            snh_wb.recommendations,
            2,
            "size",
            "SNH-WB",
        )
        self.validator.validate_participation_solution(
            instance,
            wnh_wb.assignments,
            wnh_wb.recommendations,
            2,
            "size",
            "WNH-WB",
        )
        self.assertEqual(len(snh_wb.assignments), 1)
        self.assertEqual(len(wnh_wb.assignments), 2)

    def test_snh_wb_preserves_guaranteed_agents_under_partial_compliance(self):
        instance = AllocationInstance(
            agents=("a", "b", "c"),
            resources=("r1", "r2", "r3"),
            edges=(
                AllocationEdge("a", "r1", "compatible"),
                AllocationEdge("b", "r1", "compatible"),
                AllocationEdge("b", "r2", "compatible"),
                AllocationEdge("c", "r3", "relaxable", 1.0),
                AllocationEdge("b", "r3", "relaxable", 1.0),
            ),
        )
        solution = self.matcher.solve(instance, 2, guarantee="SNH-WB")
        base_edges = set(instance.compatible_edges)
        originally_guaranteed = _guaranteed_agents(
            instance.agents, instance.resources, base_edges
        )

        for count in range(len(solution.recommendations) + 1):
            for subset in itertools.combinations(solution.recommendations, count):
                graph_edges = base_edges | set(subset)
                self.assertTrue(
                    originally_guaranteed
                    <= _guaranteed_agents(
                        instance.agents, instance.resources, graph_edges
                    )
                )

    def test_validator_rejects_weak_no_harm_violation(self):
        instance = AllocationInstance(
            agents=("a", "b"),
            resources=("r1",),
            edges=(
                AllocationEdge("a", "r1", "compatible"),
                AllocationEdge("b", "r1", "relaxable", 1.0),
            ),
        )

        with self.assertRaisesRegex(ValueError, "participation guarantee"):
            self.validator.validate_participation_solution(
                instance,
                {"b": "r1"},
                (("b", "r1"),),
                1,
                "size",
                "WNH-WB",
            )

    def test_zero_budget_and_empty_instances(self):
        instance = AllocationInstance(
            agents=("a",),
            resources=("r1",),
            edges=(AllocationEdge("a", "r1", "relaxable", 1.0),),
        )

        for guarantee in ("SNH-WB", "WNH-WB"):
            solution = self.matcher.solve(instance, 0, guarantee=guarantee)
            self.assertEqual(solution.recommendations, ())
            self.assertEqual(solution.assignments, {})

        empty = AllocationInstance(agents=(), resources=(), edges=())
        self.assertEqual(
            self.matcher.solve(empty, 0, guarantee="WNH-WB").assignments, {}
        )

    def test_discomfort_budget_prefers_lower_cost_relaxation(self):
        instance = AllocationInstance(
            agents=("a",),
            resources=("r1", "r2"),
            edges=(
                AllocationEdge("a", "r1", "relaxable", 1.0),
                AllocationEdge("a", "r2", "relaxable", 2.0),
            ),
        )

        solution = self.matcher.solve(
            instance, 1, budget_mode="discomfort", guarantee="WNH-WB"
        )

        self.assertEqual(solution.recommendations, (("a", "r1"),))
        self.validator.validate_participation_solution(
            instance,
            solution.assignments,
            solution.recommendations,
            1,
            "discomfort",
            "WNH-WB",
        )

    def test_guarantees_hold_on_all_two_agent_three_resource_graphs(self):
        agents = ("a", "b")
        resources = ("r1", "r2", "r3")
        pairs = tuple(itertools.product(agents, resources))

        for statuses in itertools.product(range(3), repeat=len(pairs)):
            edges = tuple(
                AllocationEdge(agent, resource, "compatible")
                if status == 1
                else AllocationEdge(agent, resource, "relaxable", 1.0)
                for (agent, resource), status in zip(pairs, statuses)
                if status
            )
            instance = AllocationInstance(agents, resources, edges)
            for guarantee in ("SNH-WB", "WNH-WB"):
                solution = self.matcher.solve(instance, 2, guarantee=guarantee)
                self.validator.validate_participation_solution(
                    instance,
                    solution.assignments,
                    solution.recommendations,
                    2,
                    "size",
                    guarantee,
                )
                if guarantee == "SNH-WB":
                    base_guaranteed = _guaranteed_agents(
                        agents, resources, set(instance.compatible_edges)
                    )
                    for count in range(len(solution.recommendations) + 1):
                        for subset in itertools.combinations(
                            solution.recommendations, count
                        ):
                            self.assertTrue(
                                base_guaranteed
                                <= _guaranteed_agents(
                                    agents,
                                    resources,
                                    set(instance.compatible_edges) | set(subset),
                                )
                            )


def _guaranteed_agents(agents, resources, edges):
    graph = nx.Graph()
    graph.add_nodes_from(agents, bipartite=0)
    graph.add_nodes_from(resources, bipartite=1)
    graph.add_edges_from(edges)
    maximum_size = _matching_size(graph, set(agents))
    guaranteed = set()
    for agent in agents:
        reduced = graph.copy()
        reduced.remove_node(agent)
        if _matching_size(reduced, set(agents) - {agent}) < maximum_size:
            guaranteed.add(agent)
    return guaranteed


def _matching_size(graph, agents):
    if not agents:
        return 0
    matching = nx.bipartite.maximum_matching(graph, top_nodes=agents)
    return sum(agent in matching for agent in agents)


if __name__ == "__main__":
    unittest.main()
