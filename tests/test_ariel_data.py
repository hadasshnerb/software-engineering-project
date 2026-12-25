import csv
import tempfile
import unittest
from pathlib import Path

from src.algorithms import Algorithm1Matcher, BaselineMatcher, ILPMatcher
from src.ariel_data import ArielDataLoader, _Room, fill_missing_course_schedule
from src.models import AllocationEdge, AllocationInstance
from src.validator import MatchingValidator


class ArielDataLoaderTests(unittest.TestCase):
    def test_fills_missing_schedule_with_repeatable_weekday_and_reasonable_times(self):
        with tempfile.TemporaryDirectory() as directory:
            courses_path = Path(directory) / "courses.csv"
            courses_path.write_text(
                "code,weekday,start_time,end_time\n"
                "missing,,,\n"
                "existing,Monday,9:00,11:00\n",
                encoding="utf-8",
            )

            changed_rows = fill_missing_course_schedule(courses_path, seed=7)
            with courses_path.open(newline="", encoding="utf-8-sig") as file:
                rows = list(csv.DictReader(file))
            unchanged_rows = fill_missing_course_schedule(courses_path, seed=7)

        self.assertEqual(changed_rows, 2)
        self.assertEqual(unchanged_rows, 0)
        self.assertIn(
            rows[0]["weekday"],
            {"Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"},
        )
        self.assertNotEqual(rows[0]["weekday"], "Friday")
        start_hour = int(rows[0]["start_time"][:2])
        end_hour = int(rows[0]["end_time"][:2])
        self.assertGreaterEqual(start_hour, 8)
        self.assertLessEqual(end_hour, 20)
        self.assertEqual(rows[1]["start_time"], "09:00")

    def test_builds_exact_and_costed_edges_and_scales_demand_deterministically(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            courses_path = root / "courses.csv"
            rooms_path = root / "rooms.csv"
            courses_path.write_text(
                "code,planned_registered_students,period,weekday,start_time,end_time\n"
                "A,40,Sem_A,Tuesday,09:00,11:00\n"
                "B,35,Sem_A,Tuesday,09:00,11:00\n"
                "C,40,Sem_A,Tuesday,09:00,11:00\n"
                "D,40,Sem_A,Tuesday,09:00,11:00\n",
                encoding="utf-8",
            )
            rooms_path.write_text(
                "Building,Floor,Room,Capacity\n"
                "10,1,1,40\n"
                "11,1,2,35\n"
                "20,1,3,60\n"
                "90,1,1,100\n",
                encoding="utf-8",
            )

            loader = ArielDataLoader()
            instance = loader.load(courses_path, rooms_path)
            scaled_once = loader.load(
                courses_path, rooms_path, demand_ratio=1.5, seed=7
            )
            scaled_twice = loader.load(
                courses_path, rooms_path, demand_ratio=1.5, seed=7
            )

        self.assertEqual(len(instance.resources), 4)
        self.assertEqual(len(instance.compatible_edges), 5)
        self.assertEqual(len(instance.relaxable_edges), 7)
        self.assertEqual(len(scaled_once.agents), 6)
        self.assertEqual(scaled_once, scaled_twice)
        self.assertEqual(len(scaled_once.resources), 4)

    def test_building_preference_list_is_equally_preferred_and_blank_is_neutral(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            courses_path = root / "courses.csv"
            rooms_path = root / "rooms.csv"
            courses_path.write_text(
                "code,planned_registered_students,period,weekday,start_time,"
                "end_time,preferred_buildings\n"
                "A,40,Sem_A,Tuesday,09:00,11:00,10\n"
                "B,40,Sem_A,Tuesday,09:00,11:00,\n"
                "C,40,Sem_A,Tuesday,09:00,11:00,10;11\n",
                encoding="utf-8",
            )
            rooms_path.write_text(
                "Building,Floor,Room,Capacity\n"
                "10,1,1,40\n"
                "11,1,2,40\n"
                "12,1,3,35\n",
                encoding="utf-8",
            )

            instance = ArielDataLoader().load(courses_path, rooms_path)

        agents = {agent.split("@", 1)[0]: agent for agent in instance.agents}
        course_a, course_b, course_c = (
            agents["A"],
            agents["B"],
            agents["C"],
        )
        preferred_room = "10.1.1@Sem_A|Tuesday|09:00"
        other_room = "11.1.2@Sem_A|Tuesday|09:00"
        undersized_other_room = "12.1.3@Sem_A|Tuesday|09:00"
        self.assertIn((course_a, preferred_room), instance.compatible_edges)
        self.assertIn((course_b, preferred_room), instance.compatible_edges)
        self.assertIn((course_b, other_room), instance.compatible_edges)
        self.assertIn((course_c, preferred_room), instance.compatible_edges)
        self.assertIn((course_c, other_room), instance.compatible_edges)
        self.assertEqual(
            {
                (edge.agent_id, edge.resource_id): edge.relaxation_cost
                for edge in instance.relaxable_edges
            },
            {
                (course_a, other_room): 1.0,
                (course_a, undersized_other_room): 14.0,
                (course_b, undersized_other_room): 13.0,
                (course_c, undersized_other_room): 14.0,
            },
        )

    def test_relaxation_costs_follow_the_capacity_rules(self):
        cases = {
            # Smaller rooms cost the percent of students without a seat.
            (32, 30): 7,  # 6.25% rounded up
            (40, 20): 50,
            (40, 1): 98,  # no lower limit on the room size
            # n to 1.35n seats fit with no cost.
            (40, 40): 0,
            (40, 54): 0,
            (20, 27): 0,
            # Larger rooms cost one unit per seat beyond 1.35n.
            (30, 50): 10,  # 50 - 40.5, rounded up
            (40, 55): 1,
            (40, 80): 26,
            # More than 2n seats are never allowed.
            (40, 81): None,
        }
        for (students, capacity), expected in cases.items():
            with self.subTest(students=students, capacity=capacity):
                room = _Room("10.1.1", "10", capacity)
                self.assertEqual(
                    ArielDataLoader._discomfort_cost(students, room), expected
                )

    def test_rejects_unknown_preferred_building(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            courses_path = root / "courses.csv"
            rooms_path = root / "rooms.csv"
            courses_path.write_text(
                "code,planned_registered_students,period,weekday,start_time,"
                "end_time,preferred_buildings\n"
                "A,40,Sem_A,Tuesday,09:00,11:00,99\n",
                encoding="utf-8",
            )
            rooms_path.write_text(
                "Building,Floor,Room,Capacity\n10,1,1,40\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "Unknown preferred building"):
                ArielDataLoader().load(courses_path, rooms_path)

    def test_accepts_legacy_singular_preferred_building_column(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            courses_path = root / "courses.csv"
            rooms_path = root / "rooms.csv"
            courses_path.write_text(
                "code,planned_registered_students,period,weekday,start_time,"
                "end_time,preferred_building\n"
                "A,40,Sem_A,Tuesday,09:00,11:00,10\n",
                encoding="utf-8",
            )
            rooms_path.write_text(
                "Building,Floor,Room,Capacity\n10,1,1,40\n11,1,2,40\n",
                encoding="utf-8",
            )

            instance = ArielDataLoader().load(courses_path, rooms_path)

        self.assertEqual(len(instance.compatible_edges), 1)
        self.assertEqual(len(instance.relaxable_edges), 1)

    def test_loads_the_processed_ariel_dataset(self):
        root = Path(__file__).resolve().parents[1]
        instance = ArielDataLoader().load(
            root / "data/processed/courses.csv",
            root / "data/processed/rooms.csv",
        )

        self.assertEqual(len(instance.agents), 235)
        self.assertEqual(len(instance.resources), 9020)
        self.assertGreater(len(instance.compatible_edges), 0)
        self.assertGreater(len(instance.relaxable_edges), 0)

    def test_rejects_non_finite_demand_ratio(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            courses = root / "courses.csv"
            rooms = root / "rooms.csv"
            courses.write_text(
                "code,planned_registered_students,period,weekday,"
                "start_time,end_time\n",
                encoding="utf-8",
            )
            rooms.write_text(
                "Building,Floor,Room,Capacity\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "finite and non-negative"):
                ArielDataLoader().load(courses, rooms, demand_ratio=float("inf"))


class AllocationInvariantTests(unittest.TestCase):
    def test_resource_shortage_preserves_matching_bounds_and_budget(self):
        instance = AllocationInstance(
            agents=("c1", "c2", "c3", "c4"),
            resources=("r1", "r2"),
            edges=(
                AllocationEdge("c1", "r1", "compatible"),
                AllocationEdge("c2", "r1", "compatible"),
                AllocationEdge("c2", "r2", "compatible"),
                AllocationEdge("c3", "r2", "relaxable", 1.0),
                AllocationEdge("c4", "r1", "relaxable", 1.0),
            ),
        )

        baseline = BaselineMatcher().solve(instance)
        algorithm1 = Algorithm1Matcher().solve(instance, budget=1)
        ilp = ILPMatcher().solve(instance, budget=1)
        validator = MatchingValidator()
        validator.validate_baseline(instance, baseline)
        validator.validate_algorithm1(
            instance,
            algorithm1.assignments,
            algorithm1.recommendations,
            budget=1,
        )
        validator.validate_ilp(instance, ilp, budget=1)

        self.assertLessEqual(len(baseline), len(algorithm1.assignments))
        self.assertLessEqual(len(algorithm1.assignments), len(ilp))
        self.assertLessEqual(len(set(ilp.values())), len(instance.resources))

    def test_all_solvers_handle_empty_sides_and_no_feasible_edges(self):
        instances = (
            AllocationInstance(agents=(), resources=("r1",), edges=()),
            AllocationInstance(agents=("c1",), resources=(), edges=()),
            AllocationInstance(agents=("c1",), resources=("r1",), edges=()),
        )
        for instance in instances:
            with self.subTest(instance=instance):
                baseline = BaselineMatcher().solve(instance)
                algorithm1 = Algorithm1Matcher().solve(instance, budget=0)
                ilp = ILPMatcher().solve(instance, budget=0)
                self.assertEqual(len(baseline), 0)
                self.assertEqual(len(algorithm1.assignments), 0)
                self.assertEqual(len(ilp), 0)
