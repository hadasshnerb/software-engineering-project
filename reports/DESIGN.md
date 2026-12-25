# Design and Initial Version

This document covers the design and implementation of **Facilitating Matches on Allocation Platforms**. It is separate from the topic proposal in `Proposal.pdf`. The project includes Baseline, all three one-to-one participation guarantees from the paper, and a budgeted ILP upper bound.

## 1. Model

We use the paper's **one-to-one allocation** setting: each request is an agent, each available room (or room–time-slot pair) is a resource, and each resource can be assigned to at most one agent.

- \(X\): agents (course requests).
- \(Y\): resources (classrooms; use classroom–time-slot pairs when time slots matter).
- \(E \subseteq X \times Y\): compatible agent–resource pairs that need no relaxation.
- \(E_R \subseteq (X \times Y)\setminus E\): relaxable incompatible pairs. Each pair \(e\in E_R\) has a finite discomfort cost \(\rho(e)\). Totally incompatible pairs have infinite cost and are not included in \(E_R\).
- \(\hat E \subseteq E_R\): relaxation suggestions selected by the facilitator.
- \(\beta\): maximum permitted aggregate relaxation cost.
- \(g\): the aggregation function, either **size**, \(g(\hat E)=|\hat E|\), or **total discomfort**, \(g(\hat E)=\sum_{e\in\hat E}\rho(e)\). The budget is interpreted in the corresponding units.

An allocation is a matching \(M\subseteq E\cup\hat E\). The objective is to maximize its cardinality, subject to \(g(\hat E)\leq\beta\) and the participation guarantee selected for the experiment. The experiments compare all three one-to-one guarantees: SNH-SB, SNH-WB, and WNH-WB.

For a graph \(H\), let \(\mu(H)\) be the size of a maximum matching and \(\Gamma(H)\) the agents that appear in every maximum matching of \(H\). Let \(X(F)\) denote the agents incident to at least one pair in \(F\). SNH-SB requires, for every subset \(F\subseteq\hat E\):

\[
\Gamma(E)\subseteq\Gamma(E\cup F)
\quad\text{and}\quad
X(F)\subseteq\Gamma(E\cup F).
\]

Thus, agents guaranteed an assignment before the advice remain guaranteed one, and any agent asked to relax a restriction remains guaranteed one even if only some recommendations are followed. This is stronger than checking that one particular maximum matching contains those agents.

**Data mapping assumption:** each course-table row represents one scheduled meeting and is a separate assignment request. For the Ariel pipeline, a room–semester/day/start-time tuple is a resource; requests in the same period, weekday, and start time compete for it. Partially overlapping meetings with different start times are not modeled as conflicts.

The project supports only `data/processed/courses.csv` and `data/processed/rooms.csv`. Missing course schedules are filled deterministically on weekdays with end times no later than 20:00. `ArielDataLoader` creates a resource for every room and observed period/day/start-time tuple. The optional `preferred_buildings` field accepts semicolon-separated building codes from the room inventory; codes in the list are equally preferred, while a blank field is neutral. For enrollment \(n>0\) and room capacity \(c\), a hard edge requires \(n \le c \le 1.35n\) and, if preferences are specified, a listed building. A different building makes an otherwise capacity-acceptable edge relaxable and adds 1 to its discomfort. Capacity discomfort is the percent of students without a seat, \(\lceil100(n-c)/n\rceil\), if \(c<n\) (there is no lower limit on the room size), or one unit per seat beyond the hard range, \(\lceil c-1.35n\rceil\), if \(1.35n < c \le 2n\); if both capacity and building are relaxed, their costs are added. Rooms with more than \(2n\) seats are excluded. A zero-enrollment course has no capacity discomfort, though a non-preferred building still incurs its building penalty. The loader accepts the earlier singular `preferred_building` field for compatibility.

## 2. Components and Data Flow

```mermaid
flowchart LR
    A[Ariel processed CSV files] --> B[ArielDataLoader and validation]
    B --> C[Normalized instance: X, Y, E, ER, rho, beta, g]
    C --> D[Baseline: maximum matching on E]
    C --> E[SNH-SB, SNH-WB, WNH-WB: select relaxations, then match]
    C --> F[ILP: exact comparison method]
    D --> G[Independent solution validator]
    E --> G
    F --> G
    G --> H[Validated metrics]
    H --> I[CSV summaries and saved figures]
```

| Component | Responsibility |
|---|---|
| `ArielDataLoader` and input validation | Read the Ariel course schedule and room inventory, construct room/time resources and scored edges, and report malformed input explicitly. |
| `AllocationInstance` | Provide a single validated representation of agents, resources, and compatible/relaxable edges. |
| `BaselineMatcher` | Compute a maximum-cardinality matching using only \(E\); it does not recommend relaxations. |
| `Algorithm1Matcher` | Select relaxable edges with the paper's SNH-SB weighted matching and dummy-agent procedure, then compute a maximum-cardinality allocation. |
| `ParticipationMatcher` | Select recommendations under the paper's SNH-WB or WNH-WB weights and dummy-agent procedure, then compute a maximum-cardinality allocation. |
| `ILPMatcher` | Maximize matched agents subject to one-to-one assignment and a size/discomfort budget. It intentionally imposes no participation guarantees and serves as an upper bound. |
| `MatchingValidator` | Check matching feasibility and edge eligibility without trusting the solver's reported status. |
| `compliance` | Draw which asked agents agree to relax, recompute the matching, and count broken guarantees. |
| `run_pipeline` | Run the budget, demand-load, and partial-compliance sweeps, validate results, and export CSV summaries and non-interactive figures. |

### Comparison-method specifications

The **baseline** is an unweighted maximum-cardinality bipartite matching on \(E\). It provides the reference assignment count and neither reads nor optimizes relaxation costs; those costs are used by the facilitator methods and the ILP.

The implemented **Algorithm 1** selects a recommendation set from relaxable edges with an SNH-SB weighted matching and dummy agents, then runs an ordinary maximum-cardinality matching on the original edges plus the recommendations. The adapter replaces explicit dummy agents with an equivalent limit on the matching size (see Section 5). It accepts a size budget (number of recommendations) or a total-discomfort budget. The experiments and the small example use the total-discomfort budget, so \(\beta\) is the total cost of the suggested relaxations.

The **SNH-WB** method prevents baseline-guaranteed agents from being asked to relax, preserving strong no-harm; relaxers are guaranteed an assignment only when all recommendations are followed. **WNH-WB** uses the weaker weights without excluding baseline-guaranteed agents, so both no-harm and benefit are guaranteed only under full compliance. Both methods accept size and total-discomfort budgets.

The **ILP** uses a binary variable per edge, enforces at-most-one assignment per agent and resource, and limits selected relaxable edges by the configured budget. It maximizes the number of matched agents. It does not impose participation guarantees and is deliberately reported as an upper bound.

## 3. Small Ariel-Data Example

The runnable illustration selects five real courses and five rooms from `data/processed/courses.csv` and `data/processed/rooms.csv`, all at `Sem_B, Tuesday, 12:00`. Course codes identify the source records, while the example uses the display labels `databases`, `software engineer`, `data structures`, `ml and dl`, and `networks`. It reads each course's planned enrollment and each room's actual seat capacity; nodes in the generated graph display those values. Relaxable edges carry their real costs, and the budget is a total cost of \(\beta=50\). Baseline assigns three courses using only hard edges. SNH-SB recommends one relaxable edge (cost 17) and assigns four courses. The ILP uses three relaxations (total cost 45) and assigns all five. SNH-SB cannot do this because some of those relaxations help only if other courses also agree. Each eligible course-room edge is derived from the Ariel loader, and the example validates all three solutions before saving the graph to `outputs/experiments/small_example_graph.png`.

Run it with `python3 -m data.small_example`. The separate test suite checks the paper algorithms and their participation guarantees on focused and exhaustive small instances.

## 4. Correctness Checks and Experiments

Tests cover Baseline maximum-cardinality behavior, Ariel CSV loading and demand generation, the three paper algorithms and their participation guarantees, the ILP, empty inputs, zero budgets, zero feasible matches, and resource shortage. Each experiment validates one-to-one resource use, graph membership, budget compliance, and the result ordering Baseline \(\leq\) SNH-SB \(\leq\) SNH-WB \(\leq\) WNH-WB \(\leq\) ILP.

The pipeline compares results over relaxation budgets and course/resource demand loads. It also measures what happens when only part of the asked agents agree to relax. It saves CSV tables and four figures to `outputs/experiments/`. The first two compare Baseline, Algorithm 1 (SNH-SB), and ILP allocation rates over budget and demand; SNH-WB and WNH-WB are left out there because their lines nearly coincide with SNH-SB. The third shows the additional matches from SNH-WB, WNH-WB, and ILP relative to SNH-SB over demand. The fourth shows relaxers without a guaranteed room by compliance rate. Each figure includes a short explanatory caption below the chart; figures are written without opening an interactive display.

## 5. Findings from the Authors' Code Repository

The authors' [public code repository](https://github.com/yohayt/Facilitating-Matches-on-Allocation-Platforms) is a research pipeline rather than a standalone library. Its [README](https://github.com/yohayt/Facilitating-Matches-on-Allocation-Platforms/blob/main/README) directs users to run figure-specific scripts. The source is cited but not bundled: its data loaders expect preference attributes not present in Ariel's CSVs, so this project uses Ariel-specific adapters of the three one-to-one guarantee procedures.

### What transfers to this project

1. **Separate feasible and relaxable pairs.** The preprocessing pipeline first constructs the original compatibility graph from agent preferences and resource attributes, then adds candidate edges only when the corresponding preference relaxation permits them. A candidate edge also stores its discomfort cost.
2. **Costs come from preference changes.** In the course loader, requests and rooms have multiple attributes (capacity range, region, accessibility equipment). The utility code scores each attribute value and calculates the relaxation discomfort as the sum of positive score losses from the original preference. Our project needs its own documented mapping from course/room data to \(E\), \(E_R\), and \(\rho\); the paper's repository does not define that mapping for our data.
3. **The bound has units.** The paper considers either a bound on the number of proposed relaxations or a bound on the sum of their discomforts. In the repository's experiment scripts, `budge` controls how far preference thresholds can be relaxed, while a separate `threshold` argument limits how many matched pairs use relaxed edges. The project adapter exposes a single explicit budget mode so these units are not conflated.
4. **Matching is weighted only to choose advice.** For the paper's SNH-SB Algorithm 1, each original edge receives weight \((|X|+1)^2\); a relaxable edge \(e\) receives weight \(|X|+1-u(e)/\max_{e'\in E_R}u(e')\). Added dummy agents/resources encode the candidate relaxation bound. The selected advice consists of the relaxable edges in the computed weighted matching after dummy edges and original edges are removed. The allocation platform then runs a cardinality maximum matching on the expanded compatibility graph without those facilitator weights.
5. **The paper supports two aggregation modes.** For size, the relaxation penalty term uses \(u(e)=1\); for total discomfort, it uses \(u(e)=\rho(e)\). The adapter implements these weighting modes. A zero maximum discomfort is handled explicitly.
6. **Different guarantees use different algorithms/weights.** The repository has separate graph setups and paths for SNH-SB, SNH-WB, and WNH-WB. The project adapts all three to the Ariel graph and its edge-specific discomfort costs.

### Repository limitations for reuse

- The repository does not contain an ILP implementation. The ILP is our independent comparison method.
- Its data loaders are tailored to the included datasets and introduce random choices during preprocessing (for example, room sampling and preference generation). They are not a deterministic loader for Ariel's processed CSVs.
- It includes several preference-relaxation and allocation variants beyond our initial one-to-one course/room model. We should reuse the mathematical behavior and test ideas, not import the entire experimental pipeline.
- Its helper for identifying agents in every maximum matching removes an agent and recomputes matching, which is a useful small-instance oracle. Its partial-compliance experiment samples subsets; that experiment is not a substitute for checking every relevant subset when validating SNH-SB on small tests.
- Dependencies named in the repository README include NetworkX, pandas, seaborn, and matplotlib. We should add only dependencies actually needed by our implementation and experiments.

### Project adaptation of the one-to-one algorithms

The input model already contains compatible edges \(E\) and relaxable pairs \(E_R\) with costs \(\rho\). The adapter in `src/algorithms/algorithm1.py`:

1. Sets \(u(e)=1\) in size mode or \(u(e)=\rho(e)\) in discomfort mode.
2. Gives original edges weight \((|X|+1)^2\) and relaxable edges weight \(|X|+1-u(e)/\max_{e'\in E_R}u(e')\), with explicit handling for an empty/zero-cost candidate set.
3. Binary-searches the smallest number k of dummy agents whose advice satisfies the budget, with k up to \(|Y|\) as in the paper. Since every dummy occupies one arbitrary resource, k dummies are equivalent to limiting the real matching to \(|Y|-k\) edges; `select_recommendations` solves that equivalent problem with SciPy's HiGHS solver.
4. Computes the final allocation using ordinary maximum-cardinality bipartite matching over \(E\cup\hat E\).

The matching weights select advice; they are not utility values for the final room assignment. The upstream `relax_all` and `relax_with_bound` helpers operate on its own multidimensional preference dictionaries and cannot consume our per-pair edge costs directly, so this is a project-specific adapter of their SNH-SB weighted-matching/dummy-agent procedure, using the repository's NetworkX dependency rather than importing those helpers. Its guarantee is checked exhaustively for every two-agent/three-resource graph and all recommendation subsets, and `tests/bruteforce_check.py` compares all three methods with exhaustive search on random small graphs under both budget modes. The capacity costs are a project decision, not an institutional scale; the experiments use them as the budget units.

`src/algorithms/participation.py` implements the other two paper variants. SNH-WB assigns negative weight to all edges of agents guaranteed in the base graph and excludes them from recommendations, retaining strong no-harm. WNH-WB uses the paper's \(n+1\) hard-edge and normalized relaxable-edge weights without that exclusion. Both use the same size/discomfort penalty normalization as SNH-SB and return an ordinary maximum-cardinality allocation on the hard edges plus recommendations.

## Sources

- Trabelsi, Y., Adiga, A., Aumann, Y., Kraus, S., & Ravi, S. S. *Facilitating Matches on Allocation Platforms*. arXiv:2508.18325, 2025. [Paper](https://arxiv.org/abs/2508.18325).
- Authors' [source repository](https://github.com/yohayt/Facilitating-Matches-on-Allocation-Platforms), especially [`util.py`](https://github.com/yohayt/Facilitating-Matches-on-Allocation-Platforms/blob/main/util.py), [`preprocess_data.py`](https://github.com/yohayt/Facilitating-Matches-on-Allocation-Platforms/blob/main/preprocess/preprocess_data.py), and [`prepare_data_courses.py`](https://github.com/yohayt/Facilitating-Matches-on-Allocation-Platforms/blob/main/preprocess/prepare_data_courses.py).
