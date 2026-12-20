import unittest

from data.small_example import run_example


class SmallExampleTests(unittest.TestCase):
    def test_ariel_sample_runs_and_validates_expected_assignments(self):
        result = run_example()

        self.assertEqual(
            result["source"],
            "data/processed/courses.csv and data/processed/rooms.csv",
        )
        self.assertEqual(
            result["course_codes"],
            ["7015721-05", "7020211-01", "7023121-03"],
        )
        self.assertEqual(result["room_ids"], ["51.4.55", "53.3.52", "58.2.12"])
        self.assertEqual(len(result["baseline"]), 2)
        self.assertEqual(
            result["algorithm1_recommendations"],
            [("7023121-03", "53.3.52")],
        )
        self.assertEqual(len(result["algorithm1_assignments"]), 3)
        self.assertEqual(len(result["snh_wb_assignments"]), 3)
        self.assertEqual(len(result["wnh_wb_assignments"]), 3)
        self.assertEqual(len(result["ilp_assignments"]), 3)
        self.assertEqual(result["validation"], "passed")


if __name__ == "__main__":
    unittest.main()
