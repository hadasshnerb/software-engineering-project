import tempfile
import unittest
from pathlib import Path

from src.pipeline import _save_figures


class PipelineFigureTests(unittest.TestCase):
    def test_saves_original_comparisons_and_incremental_difference_figure(self):
        budget_rows = [
            {
                "budget_beta": 0,
                "baseline_percent": 50.0,
                "algorithm1_percent": 50.0,
                "snh_wb_percent": 50.0,
                "wnh_wb_percent": 50.0,
                "ilp_percent": 50.0,
                "algorithm1_matches": 5,
                "snh_wb_matches": 5,
                "wnh_wb_matches": 5,
                "ilp_matches": 5,
            },
            {
                "budget_beta": 5,
                "baseline_percent": 50.0,
                "algorithm1_percent": 60.0,
                "snh_wb_percent": 70.0,
                "wnh_wb_percent": 80.0,
                "ilp_percent": 90.0,
                "algorithm1_matches": 6,
                "snh_wb_matches": 7,
                "wnh_wb_matches": 8,
                "ilp_matches": 9,
            },
        ]
        demand_rows = [
            {**row, "demand_load": load}
            for row, load in zip(budget_rows, (0.5, 1.0))
        ]
        with tempfile.TemporaryDirectory() as output_dir:
            paths = _save_figures(budget_rows, demand_rows, Path(output_dir))

            self.assertEqual(
                [path.name for path in paths],
                ["figure1.png", "figure2.png", "figure3.png", "figure4.png"],
            )
            self.assertTrue(all(path.is_file() and path.stat().st_size for path in paths))
