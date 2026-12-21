"""Paper algorithms for weaker participation-guarantee combinations."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal

import networkx as nx

from src.algorithms.algorithm1 import select_recommendations
from src.models import AllocationInstance


ParticipationGuarantee = Literal["SNH-WB", "WNH-WB"]


@dataclass(frozen=True)
class ParticipationSolution:
    assignments: dict[str, str]
    recommendations: tuple[tuple[str, str], ...]


class ParticipationMatcher:
    """Select relaxations under SNH-WB or WNH-WB using paper weights."""

    def solve(
        self,
        instance: AllocationInstance,
        budget: float,
        budget_mode: str = "size",
        guarantee: ParticipationGuarantee = "SNH-WB",
    ) -> ParticipationSolution:
        if not isfinite(budget) or budget < 0:
            raise ValueError("Relaxation budget must be non-negative")
        if budget_mode not in {"size", "discomfort"}:
            raise ValueError(f"Unsupported relaxation budget mode: {budget_mode!r}")
        if budget_mode == "size" and not float(budget).is_integer():
            raise ValueError("A size budget must be an integer")
        if guarantee not in {"SNH-WB", "WNH-WB"}:
            raise ValueError(f"Unsupported participation guarantee: {guarantee!r}")

        agents = set(instance.agents)
        compatible = set(instance.compatible_edges)
        baseline_guaranteed = (
            guaranteed_agents(
                instance.agents, instance.resources, compatible
            )
            if guarantee == "SNH-WB"
            else set()
        )
        penalties = {
            (edge.agent_id, edge.resource_id): (
                1.0 if budget_mode == "size" else float(edge.relaxation_cost)
            )
            for edge in instance.relaxable_edges
        }
        max_penalty = max(penalties.values(), default=0.0)

        agent_weight = len(instance.agents) + 1
        edge_weights = {
            pair: float(agent_weight) for pair in instance.compatible_edges
        }
        for pair, penalty in penalties.items():
            if pair[0] in baseline_guaranteed:
                continue
            normalized_penalty = penalty / max_penalty if max_penalty else 0.0
            edge_weights[pair] = agent_weight - normalized_penalty

        best_recommendations = select_recommendations(
            instance.agents, instance.resources, edge_weights, penalties, budget
        )

        allocation_graph = nx.Graph()
        allocation_graph.add_nodes_from(instance.agents, bipartite=0)
        allocation_graph.add_nodes_from(instance.resources, bipartite=1)
        allocation_graph.add_edges_from(compatible | set(best_recommendations))
        matching = (
            nx.bipartite.maximum_matching(
                allocation_graph, top_nodes=agents
            )
            if agents
            else {}
        )
        assignments = {
            agent: matching[agent]
            for agent in instance.agents
            if agent in matching
        }
        return ParticipationSolution(assignments, best_recommendations)


def guaranteed_agents(
    agents: tuple[str, ...],
    resources: tuple[str, ...],
    edges: set[tuple[str, str]],
) -> set[str]:
    agent_set = set(agents)
    graph = nx.Graph()
    graph.add_nodes_from(agents, bipartite=0)
    graph.add_nodes_from(resources, bipartite=1)
    graph.add_edges_from(edges)
    if not agent_set:
        return set()
    matching = nx.bipartite.maximum_matching(graph, top_nodes=agent_set)
    resource_match = {
        resource: agent
        for resource, agent in matching.items()
        if resource in resources and agent in agent_set
    }

    reachable_agents = agent_set - set(matching)
    queue = list(reachable_agents)
    while queue:
        agent = queue.pop()
        for resource in graph.neighbors(agent):
            if matching.get(agent) == resource:
                continue
            matched_agent = resource_match.get(resource)
            if matched_agent is not None and matched_agent not in reachable_agents:
                reachable_agents.add(matched_agent)
                queue.append(matched_agent)
    return agent_set - reachable_agents


