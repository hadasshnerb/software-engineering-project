"""Load the processed Ariel schedule and build its room-time allocation graph."""

import csv
import math
import random
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from src.models import AllocationEdge, AllocationInstance


_WEEKDAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday")
_EARLIEST_START = 8 * 60
_LATEST_START = 18 * 60
_LATEST_END = 20 * 60
_PREFERRED_BUILDING_MISMATCH_COST = 1


def fill_missing_course_schedule(
    courses_path: str | Path, seed: int = 42
) -> int:
    """Fill missing weekday/start/end values with reproducible class times."""
    path = Path(courses_path)
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None:
            raise ValueError(f"CSV file has no header: {path}")
        required = {"weekday", "start_time", "end_time"}
        missing_columns = required - set(reader.fieldnames)
        if missing_columns:
            raise ValueError(
                f"{path} is missing schedule columns: "
                f"{', '.join(sorted(missing_columns))}"
            )
        fieldnames = reader.fieldnames
        rows = list(reader)

    durations = Counter()
    for row_number, row in enumerate(rows, start=2):
        start = _optional_time(row.get("start_time", ""))
        end = _optional_time(row.get("end_time", ""))
        if start is not None and end is not None:
            duration = end - start
            if duration <= 0:
                raise ValueError(
                    f"End time must follow start time on line {row_number}"
                )
            durations[duration] += 1
    if not durations:
        durations[120] = 1

    generator = random.Random(seed)
    changed = 0
    for row_number, row in enumerate(rows, start=2):
        day = row.get("weekday", "").strip()
        start_value = row.get("start_time", "").strip()
        end_value = row.get("end_time", "").strip()
        start = _optional_time(start_value)
        end = _optional_time(end_value)
        row_changed = False

        if not day or day == "-":
            row["weekday"] = generator.choice(_WEEKDAYS)
            row_changed = True
        if start is None and end is None:
            duration = _choose_duration(generator, durations)
            starts = [
                minute
                for minute in range(_EARLIEST_START, _LATEST_START + 1, 30)
                if minute + duration <= _LATEST_END
            ]
            if not starts:
                raise ValueError(
                    f"No reasonable time slot fits the inferred class duration "
                    f"on line {row_number}"
                )
            start = generator.choice(starts)
            end = start + duration
            row_changed = True
        elif start is None:
            valid_durations = [
                duration
                for duration in durations
                if _EARLIEST_START <= end - duration
                and end <= _LATEST_END
            ]
            if not valid_durations:
                raise ValueError(
                    f"Cannot infer a reasonable start time on line {row_number}"
                )
            duration = _choose_duration(generator, Counter(
                {value: durations[value] for value in valid_durations}
            ))
            start = end - duration
            row_changed = True
        elif end is None:
            valid_durations = [
                duration
                for duration in durations
                if _EARLIEST_START <= start
                and start + duration <= _LATEST_END
            ]
            if not valid_durations:
                raise ValueError(
                    f"Cannot infer a reasonable end time on line {row_number}"
                )
            duration = _choose_duration(generator, Counter(
                {value: durations[value] for value in valid_durations}
            ))
            end = start + duration
            row_changed = True

        if start is not None:
            formatted_start = _format_time(start)
            formatted_end = _format_time(end)
            if row["start_time"] != formatted_start:
                row["start_time"] = formatted_start
                row_changed = True
            if row["end_time"] != formatted_end:
                row["end_time"] = formatted_end
                row_changed = True
        if row_changed:
            changed += 1

    if changed:
        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    return changed


def _optional_time(value: str | None) -> int | None:
    normalized = (value or "").strip()
    if not normalized or normalized == "-" or normalized.upper() == "NULL":
        return None
    match = re.fullmatch(r"(\d{1,2}):([0-5]\d)", normalized)
    if match is None:
        raise ValueError(f"Invalid time value: {normalized!r}")
    hour, minute = map(int, match.groups())
    if hour > 23:
        raise ValueError(f"Invalid time value: {normalized!r}")
    return hour * 60 + minute


def _choose_duration(generator: random.Random, durations: Counter[int]) -> int:
    values = tuple(durations)
    weights = tuple(durations[value] for value in values)
    return generator.choices(values, weights=weights, k=1)[0]


def _format_time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


_REQUIRED_COURSE_COLUMNS = {
    "code",
    "planned_registered_students",
    "period",
    "weekday",
    "start_time",
    "end_time",
}


@dataclass(frozen=True)
class _Meeting:
    source_id: str
    semester: str
    day: str
    start_time: str
    students: int
    preferred_buildings: frozenset[str]

    @property
    def slot(self) -> tuple[str, str, str]:
        return (self.semester, self.day, self.start_time)


@dataclass(frozen=True)
class _Room:
    room_id: str
    building_id: str
    capacity: int


class ArielDataLoader:
    """Build hard and relaxable edges from the processed Ariel CSV files."""

    def load(
        self,
        courses_path: str | Path,
        rooms_path: str | Path,
        demand_ratio: float | None = None,
        seed: int = 42,
    ) -> AllocationInstance:
        meetings = self._load_meetings(courses_path)
        rooms = tuple(self._load_rooms(rooms_path).values())
        available_buildings = {room.building_id for room in rooms}
        unknown_buildings = sorted(
            {
                building_id
                for meeting in meetings
                for building_id in meeting.preferred_buildings
                if building_id not in available_buildings
            }
        )
        if unknown_buildings:
            raise ValueError(
                "Unknown preferred building(s): " + ", ".join(unknown_buildings)
            )
        slots = tuple(dict.fromkeys(meeting.slot for meeting in meetings))
        resources_by_slot = {slot: rooms for slot in slots}
        resource_ids = {
            (*slot, room.room_id): self._resource_id(slot, room.room_id)
            for slot in slots
            for room in rooms
        }

        if demand_ratio is not None:
            if not math.isfinite(demand_ratio) or demand_ratio < 0:
                raise ValueError("Demand ratio must be finite and non-negative")
            demand_count = round(demand_ratio * len(resource_ids))
            meetings = self._scale_demand(meetings, demand_count, seed)

        agents = tuple(meeting.source_id for meeting in meetings)
        resources = tuple(resource_ids.values())
        edges: list[AllocationEdge] = []

        for meeting in meetings:
            for room in resources_by_slot.get(meeting.slot, ()):
                resource_id = resource_ids[(*meeting.slot, room.room_id)]
                capacity_cost = self._discomfort_cost(meeting.students, room)
                if capacity_cost is None:
                    continue
                building_cost = (
                    _PREFERRED_BUILDING_MISMATCH_COST
                    if meeting.preferred_buildings
                    and room.building_id not in meeting.preferred_buildings
                    else 0
                )
                cost = capacity_cost + building_cost
                edges.append(
                    AllocationEdge(
                        meeting.source_id,
                        resource_id,
                        "compatible" if cost == 0 else "relaxable",
                        None if cost == 0 else float(cost),
                    )
                )

        return AllocationInstance(
            agents=agents,
            resources=resources,
            edges=tuple(edges),
        )

    @classmethod
    def _load_meetings(cls, path: str | Path) -> list[_Meeting]:
        rows = cls._read_rows(path, _REQUIRED_COURSE_COLUMNS)
        meetings = []
        for row_number, row in enumerate(rows, start=2):
            start_time = cls._required(row, "start_time", row_number)
            end_time = cls._required(row, "end_time", row_number)
            start_minutes = _optional_time(start_time)
            end_minutes = _optional_time(end_time)
            if start_minutes is None or end_minutes is None:
                raise ValueError(
                    f"Missing schedule time on line {row_number}"
                )
            if start_minutes >= end_minutes:
                raise ValueError(
                    f"Start time must precede end time on line {row_number}"
                )

            course_code = cls._required(row, "code", row_number)
            meetings.append(
                _Meeting(
                    source_id=f"{course_code}@{row_number}",
                    semester=cls._required(row, "period", row_number),
                    day=cls._required(row, "weekday", row_number),
                    start_time=_format_time(start_minutes),
                    students=cls._nonnegative_int(
                        row, "planned_registered_students", row_number
                    ),
                    preferred_buildings=cls._preferred_buildings(row, row_number),
                )
            )
        return meetings

    @classmethod
    def _load_rooms(cls, path: str | Path) -> dict[str, _Room]:
        rows = cls._read_rows(path, {"Building", "Floor", "Room", "Capacity"})
        rooms: dict[str, _Room] = {}
        for row_number, row in enumerate(rows, start=2):
            building_id = cls._required(row, "Building", row_number)
            room_id = cls._normalize_room_id(
                ".".join(
                    cls._required(row, column, row_number)
                    for column in ("Building", "Floor", "Room")
                )
            )
            if room_id in rooms:
                raise ValueError(f"Duplicate room ID on line {row_number}: {room_id}")
            rooms[room_id] = _Room(
                room_id=room_id,
                building_id=building_id,
                capacity=cls._positive_int(row, "Capacity", row_number),
            )
        return rooms

    @staticmethod
    def _read_rows(
        path: str | Path, required_columns: set[str]
    ) -> list[dict[str, str]]:
        csv_path = Path(path)
        with csv_path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames is None:
                raise ValueError(f"CSV file has no header: {csv_path}")
            missing = required_columns - set(reader.fieldnames)
            if missing:
                raise ValueError(
                    f"{csv_path} is missing required columns: "
                    f"{', '.join(sorted(missing))}"
                )
            return [
                row
                for row in reader
                if any(value and value.strip() for value in row.values())
            ]

    @staticmethod
    def _required(row: dict[str, str], column: str, line_number: int) -> str:
        value = row.get(column, "").strip()
        if not value or value.upper() == "NULL" or value == "-":
            raise ValueError(f"Empty {column} on line {line_number}")
        return value

    @staticmethod
    def _optional(row: dict[str, str], column: str) -> str:
        value = row.get(column, "").strip()
        return "" if value.upper() == "NULL" or value == "-" else value

    @classmethod
    def _preferred_buildings(
        cls, row: dict[str, str], line_number: int
    ) -> frozenset[str]:
        plural_value = cls._optional(row, "preferred_buildings")
        singular_value = cls._optional(row, "preferred_building")
        if plural_value and singular_value:
            raise ValueError(
                f"Use only one preferred-building column on line {line_number}"
            )
        value = plural_value or singular_value
        if not value:
            return frozenset()

        building_ids = [building.strip() for building in value.split(";")]
        if any(not building_id for building_id in building_ids):
            raise ValueError(
                f"Empty preferred building in list on line {line_number}"
            )
        if len(set(building_ids)) != len(building_ids):
            raise ValueError(
                f"Duplicate preferred building on line {line_number}"
            )
        return frozenset(building_ids)

    @classmethod
    def _nonnegative_int(
        cls, row: dict[str, str], column: str, line_number: int
    ) -> int:
        value = cls._required(row, column, line_number)
        try:
            parsed = float(value)
        except ValueError as error:
            raise ValueError(
                f"Expected a non-negative integer for {column} on line {line_number}"
            ) from error
        if not math.isfinite(parsed) or parsed < 0 or not parsed.is_integer():
            raise ValueError(
                f"Expected a non-negative integer for {column} on line {line_number}"
            )
        return int(parsed)

    @classmethod
    def _positive_int(
        cls, row: dict[str, str], column: str, line_number: int
    ) -> int:
        value = cls._nonnegative_int(row, column, line_number)
        if value == 0:
            raise ValueError(f"{column} must be positive on line {line_number}")
        return value

    @staticmethod
    def _normalize_room_id(room_id: str) -> str:
        return room_id.strip().replace("-", ".")

    @staticmethod
    @staticmethod
    def _resource_id(slot: tuple[str, str, str], room_id: str) -> str:
        period, day, start_time = slot
        return f"{room_id}@{period}|{day}|{start_time}"

    @staticmethod
    def _discomfort_cost(students: int, room: _Room) -> int | None:
        """Cost of seating a meeting in a room, or None if the room is not allowed.

        A room for n students fits with no cost when n <= capacity <= 1.35n.
        A smaller room costs the share of students without a seat, in percent.
        A larger room costs one unit per seat beyond 1.35n, up to 2n seats.
        Both costs are rounded up to whole units.
        """
        capacity = room.capacity
        if students == 0:
            return 0
        if capacity > 2 * students:
            return None
        # Integer arithmetic keeps the rounding exact (1.35n is 135n / 100).
        if capacity < students:
            return -(-100 * (students - capacity) // students)
        if 100 * capacity <= 135 * students:
            return 0
        return -(-(100 * capacity - 135 * students) // 100)

    @staticmethod
    def _scale_demand(
        meetings: list[_Meeting], target_count: int, seed: int
    ) -> list[_Meeting]:
        if target_count == 0 or not meetings:
            return []

        generator = random.Random(seed)
        demand: list[_Meeting] = []
        while len(demand) < target_count:
            template = list(meetings)
            generator.shuffle(template)
            for meeting in template:
                if len(demand) == target_count:
                    break
                demand.append(
                    _Meeting(
                        source_id=f"{meeting.source_id}#d{len(demand) + 1}",
                        semester=meeting.semester,
                        day=meeting.day,
                        start_time=meeting.start_time,
                        students=meeting.students,
                        preferred_buildings=meeting.preferred_buildings,
                    )
                )
        return demand
