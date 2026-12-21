"""Paper-inspired SNH-SB matching over the project's allocation model."""

from dataclasses import dataclass
from math import inf, isfinite

import networkx as nx
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from src.models import AllocationInstance


@dataclass(frozen=True)
class Algorithm1Solution:
    assignments: dict[str, str]
    recommendations: tuple[tuple[str, str], ...]


def select_recommendations(
    agents: tuple[str, ...],
    resources: tuple[str, ...],
    edge_weights: dict[tuple[str, str], float],
    relaxation_usage: dict[tuple[str, str], float],
    budget: float,
) -> tuple[tuple[str, str], ...]:
    """Run the paper's search for the smallest sufficient number of dummy agents.

    The paper connects k dummy agents to every resource with edges heavier than
    all real edges together, so every dummy is matched and occupies a resource.
    Because a dummy accepts any resource, this is the same as a maximum-weight
    matching of the real graph with at most |Y| - k edges. That form is solved
    here, which avoids building up to |Y| * |Y| dummy edges.
    """
    if not edge_weights:
        return ()

    pairs = tuple(edge_weights)
    edge_count = len(pairs)
    agent_index = {agent: index for index, agent in enumerate(agents)}
    resource_index = {
        resource: len(agents) + index for index, resource in enumerate(resources)
    }
    size_row = len(agents) + len(resources)
    rows = (
        [agent_index[agent] for agent, _ in pairs]
        + [resource_index[resource] for _, resource in pairs]
        + [size_row] * edge_count
    )
    constraints = coo_matrix(
        (np.ones(3 * edge_count), (rows, list(range(edge_count)) * 3)),
        shape=(size_row + 1, edge_count),
    ).tocsr()
    objective = -np.fromiter(edge_weights.values(), dtype=float, count=edge_count)

    def relaxations_for(dummy_count: int) -> tuple[tuple[str, str], ...]:
        upper_bounds = np.ones(size_row + 1)
        upper_bounds[-1] = len(resources) - dummy_count
        result = milp(
            c=objective,
            integrality=np.ones(edge_count, dtype=np.int8),
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(constraints, -inf, upper_bounds),
            options={"disp": False, "mip_rel_gap": 0.0},
        )
        if not result.success or result.x is None:
            raise RuntimeError(f"Weighted matching failed: {result.message}")
        return tuple(
            sorted(
                pair
                for pair, selected in zip(pairs, result.x)
                if selected > 0.5 and pair in relaxation_usage
            )
        )

    def within_budget(chosen: tuple[tuple[str, str], ...]) -> bool:
        return sum(relaxation_usage[pair] for pair in chosen) <= budget

    recommendations = relaxations_for(0)
    if within_budget(recommendations):
        return recommendations

    # A matching has at most min(|X|, |Y|) edges, so fewer dummies change nothing.
    lower_bound = max(1, len(resources) - len(agents) + 1)
    upper_bound = len(resources)
    recommendations = ()
    while lower_bound <= upper_bound:
        dummy_count = (lower_bound + upper_bound) // 2
        chosen = relaxations_for(dummy_count)
        if within_budget(chosen):
            recommendations = chosen
            upper_bound = dummy_count - 1
        else:
            lower_bound = dummy_count + 1
    return recommendations


class Algorithm1Matcher:
    """Select SNH-SB relaxations using the paper's dummy-agent weighting."""

    def solve(
        self,
        instance: AllocationInstance,
        budget: float,
        budget_mode: str = "size",
    ) -> Algorithm1Solution:
        if not isfinite(budget) or budget < 0:
            raise ValueError("Relaxation budget must be non-negative")
        if budget_mode not in {"size", "discomfort"}:
            raise ValueError(f"Unsupported relaxation budget mode: {budget_mode!r}")
        if budget_mode == "size" and not float(budget).is_integer():
            raise ValueError("A size budget must be an integer")

        agents = set(instance.agents)
        compatible = set(instance.compatible_edges)
        penalties = {
            (edge.agent_id, edge.resource_id): (
                1.0 if budget_mode == "size" else float(edge.relaxation_cost)
            )
            for edge in instance.relaxable_edges
        }
        max_penalty = max(penalties.values(), default=0.0)

        agent_weight = len(instance.agents) + 1
        edge_weights = {
            pair: float(agent_weight**2) for pair in instance.compatible_edges
        }
        for pair, penalty in penalties.items():
            normalized_penalty = penalty / max_penalty if max_penalty else 0.0
            edge_weights[pair] = agent_weight - normalized_penalty

        recommendations = select_recommendations(
            instance.agents, instance.resources, edge_weights, penalties, budget
        )

        allowed_edges = compatible | set(recommendations)
        allocation_graph = nx.Graph()
        allocation_graph.add_nodes_from(instance.agents, bipartite=0)
        allocation_graph.add_nodes_from(instance.resources, bipartite=1)
        allocation_graph.add_edges_from(allowed_edges)
        matching = (
            nx.bipartite.maximum_matching(allocation_graph, top_nodes=agents)
            if agents
            else {}
        )
        assignments = {
            agent: matching[agent]
            for agent in instance.agents
            if agent in matching
        }
        return Algorithm1Solution(assignments, recommendations)
