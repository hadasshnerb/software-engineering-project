import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from data.small_example import (
    _print_example,
    _relevant_graph_edges,
    _save_example_graph,
    run_example,
)


class SmallExampleTests(unittest.TestCase):
    def test_real_ariel_sample_separates_method_match_counts_within_budget(self):
        result = run_example()

        self.assertEqual(
            result["course_codes"],
            [
                "7015721-05",
                "7029210-01",
                "7029221-02",
                "7064210-01",
                "7092910-01",
            ],
        )
        self.assertEqual(
            result["course_enrollments"],
            {
                "7015721-05": 32,
                "7029210-01": 32,
                "7029221-02": 17,
                "7064210-01": 5,
                "7092910-01": 30,
            },
        )
        self.assertEqual(
            result["room_capacities"],
            {
                "60.3.12": 5,
                "20.2.10": 40,
                "01.2.01": 60,
                "09.3.06": 30,
                "58.1.3": 60,
            },
        )
        self.assertEqual(result["relaxation_budget"], 50)
        self.assertEqual(len(result["baseline"]), 3)
        self.assertEqual(
            result["algorithm1_recommendations"],
            [("7015721-05", "01.2.01")],
        )
        self.assertEqual(result["algorithm1_relaxations"], 1)
        self.assertEqual(result["ilp_relaxations"], 3)
        self.assertEqual(result["algorithm1_cost"], 17)
        self.assertEqual(result["ilp_cost"], 45)
        self.assertEqual(len(result["algorithm1_assignments"]), 4)
        self.assertEqual(len(result["ilp_assignments"]), 5)
        self.assertLess(
            len(result["baseline"]),
            len(result["algorithm1_assignments"]),
        )
        self.assertLess(
            len(result["algorithm1_assignments"]),
            len(result["ilp_assignments"]),
        )
        self.assertEqual(result["validation"], "passed")

    def test_terminal_output_only_summarizes_requested_methods(self):
        result = run_example()
        output = io.StringIO()

        with redirect_stdout(output):
            _print_example(result)

        text = output.getvalue()
        self.assertIn("Relaxation budget: total cost up to 50", text)
        self.assertIn(
            "7015721-05 | databases (32 students)",
            text,
        )
        for label in (
            "software engineer",
            "data structures",
            "ml and dl",
            "networks",
        ):
            self.assertIn(label, text)
        self.assertIn("20.2.10: 40 seats, hard", text)
        self.assertIn("01.2.01: 60 seats, relaxable, cost 17", text)
        self.assertIn("60.3.12: 5 seats", text)
        self.assertIn("Baseline (3/5 assigned)", text)
        self.assertIn("Algorithm 1 (SNH-SB, 4/5 assigned, cost 17/50)", text)
        self.assertIn("ILP (linear programming, 5/5 assigned, cost 45/50)", text)
        self.assertIn(
            "Recommendation: 7015721-05 -> 01.2.01 (cost 17)",
            text,
        )
        self.assertNotIn("WNH-WB", text)
        self.assertNotIn("{", text)

    def test_saves_bipartite_course_room_graph(self):
        result = run_example()
        edges = _relevant_graph_edges(result)

        self.assertEqual(
            {(course, room) for course, room, _, _ in edges},
            {
                ("7015721-05", "20.2.10"),
                ("7015721-05", "01.2.01"),
                ("7029210-01", "20.2.10"),
                ("7029210-01", "58.1.3"),
                ("7029221-02", "09.3.06"),
                ("7064210-01", "60.3.12"),
                ("7092910-01", "09.3.06"),
                ("7092910-01", "01.2.01"),
            },
        )
        self.assertEqual(
            [
                (course, room, cost)
                for course, room, is_recommendation, cost in edges
                if is_recommendation
            ],
            [("7015721-05", "01.2.01", 17.0)],
        )

        with tempfile.TemporaryDirectory() as output_dir:
            graph_path = Path(output_dir) / "small_example_graph.png"
            _save_example_graph(result, graph_path)

            self.assertTrue(graph_path.is_file())
            self.assertGreater(graph_path.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
