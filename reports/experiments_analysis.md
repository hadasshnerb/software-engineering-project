# Experiments and Analysis

<p class="subtitle">Ariel course-to-classroom allocation · Results generated with Python 3.12.10</p>

## Experimental setup

The observed instance contains 235 course meetings, 82 rooms, 110 observed period/day/start-time slots, 9,020 room-time resources, 3,820 hard edges, and 6,039 relaxable edges. Its demand ratio is \(235/9{,}020 \approx 0.026\).

| Parameter | Values / interpretation |
|---|---|
| Budget sweep | \(\beta=(0,5,10,15,20,25,30,35)\); size budget counts relaxations |
| Demand sweep | 0.01, 0.02, 0.03, 0.05, 0.08, 0.10 courses per room-time resource |
| Generated courses | 90, 180, 271, 451, 722, 902; resources remain 9,020 |
| Demand generator | Seed 42; shuffled repetitions of existing course-meeting templates |
| Demand-sweep budget | \(\min(|X|,|Y|)\), the largest useful size budget per load |
| Methods | Hard-edge Baseline, SNH-SB, and size-budget ILP |

Each plotted value is one deterministic run. Solver runtimes are measured around the solver call only; loading, validation, and plotting are excluded. Results and parameters are in `outputs/experiments/`.

<div class="page-break"></div>

## Budget experiment

![Matched courses by relaxation budget](outputs/experiments/figure1.png)

| \(\beta\) | Baseline | SNH-SB | ILP |
|---:|---:|---:|---:|
| 0 | 87.2% | 87.2% | 87.2% |
| 5 | 87.2% | 87.2% | 89.4% |
| 10 | 87.2% | 87.2% | 91.5% |
| 15 | 87.2% | 87.2% | 93.6% |
| 20 | 87.2% | 87.2% | 95.7% |
| 25 | 87.2% | 97.0% | 97.0% |
| 30 | 87.2% | 97.0% | 97.0% |
| 35 | 87.2% | 97.0% | 97.0% |

At \(\beta=0\), all methods match 205 of 235 meetings. SNH-SB remains at the Baseline result through \(\beta=20\), then selects 23 recommendations at \(\beta=25\), increasing the assignment to 228 meetings. Further budget increases do not improve this instance. The ILP improves gradually through \(\beta=20\), then reaches the same 228-course result as SNH-SB. The plateau is an instance-specific outcome, not evidence that larger budgets never help.

<div class="page-break"></div>

## Demand-load experiment

![Matched courses by demand load](outputs/experiments/figure2.png)

| Requested load | Courses | Baseline | SNH-SB | ILP |
|---:|---:|---:|---:|---:|
| 0.01 | 90 | 90.0% | 96.7% | 96.7% |
| 0.02 | 180 | 87.2% | 97.2% | 97.2% |
| 0.03 | 271 | 87.1% | 95.9% | 97.0% |
| 0.05 | 451 | 83.6% | 95.6% | 97.1% |
| 0.08 | 722 | 78.1% | 93.6% | 94.9% |
| 0.10 | 902 | 75.9% | 92.2% | 93.3% |

As demand rises from 0.01 to 0.10, the hard-edge Baseline falls from 90.0% to 75.9%. SNH-SB and ILP remain above 92% at the highest tested load. The ILP is equal to or above SNH-SB at each point, consistent with its larger feasible set because it does not enforce the participation guarantee.

<div class="page-break"></div>

## Runtime, validation, and interpretation

At the highest tested demand (902 agents; 37,803 total edges), this run measured approximately **0.003 s** for Baseline, **5.92 s** for SNH-SB, and **0.98 s** for ILP. These figures are solver-call times on one machine and one run; they are not portable performance guarantees. SNH-SB's weighted-matching recommendation step is the main measured cost at this load.

All experiment outputs passed independent checks for edge eligibility, one-to-one resource use, budget compliance, and the ordering Baseline \(\leq\) SNH-SB \(\leq\) ILP. The test suite also covers empty sides, no feasible edges, zero budget, resource shortage, the three-course example, and exhaustive small SNH-SB guarantee checks.

### Limitations

- All rooms are treated as available in every observed time slot; the room file has no occupancy calendar.
- The resource key uses start time, so partial overlap between different start times is not detected.
- Demand growth repeats observed schedules and enrollments. It is a controlled stress test, not a forecast of future course demand.
- The capacity discomfort scale is a project heuristic and has not been calibrated by Ariel University. Location preferences are unavailable and omitted.
- There is one deterministic seed and no repeated-trial confidence intervals. Runtime values vary by machine and load.
- ILP maximizes matches under a relaxation count but has no SNH-SB participation guarantee; interpret it as an upper-bound comparison rather than an equivalent guarantee policy.

The full results are saved as `budget_experiment.csv` and `demand_experiment.csv`. The budget sequence, demand ratios, seed, and runtime-measurement scope are stated in this report; per-setting values are also recorded in the CSV tables.
